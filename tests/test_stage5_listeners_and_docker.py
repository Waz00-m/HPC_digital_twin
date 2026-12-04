"""Tests for Live Runtime Listeners (MQTT + Ditto SSE), Dynamic 5x2 Fleet Onboarding, and Docker Infrastructure."""

from __future__ import annotations

import json
from pathlib import Path

from fastapi.testclient import TestClient
import yaml

from industrial_twin_engine.api import create_app
from industrial_twin_engine.business_logic import BusinessLogicEngine, SimulationOptions
from industrial_twin_engine.config import PACKAGE_ROOT, ReasonerConfig
from industrial_twin_engine.connectors import (
    DittoSSEListener,
    MQTTTelemetryListener,
    SQLCatalogConnector,
    build_ditto_mqtt_connection_config,
)
from industrial_twin_engine.ingestors import InstantiationPipeline, ingest_json
from industrial_twin_engine.ontology import OntologyManager

SAMPLES_DIR = PACKAGE_ROOT / "samples" / "aluminium_foundry"


def test_dynamic_5_warehouses_x_2_bins_zero_code_change_and_mqtt_listener(tmp_path: Path) -> None:
    """Proves the user's exact use-case:
    Upload a 5-warehouse x 2-bin (10 bins total) JSON directly on top of frozen Layer 1
    with ZERO code changes -> Stage 4 Business Logic -> SQL -> Dynamic 10-topic Ditto MQTT
    config -> Live MQTTTelemetryListener feeding Gate 2 SHACL -> SQL!
    """
    # Build a 5-warehouse x 2-bin dataset (10 bins + 10 endpoints + 5 warehouses + 5 sections = 30 entities)
    records: list[dict[str, object]] = []
    for w in range(1, 6):
        wh_name = f"wh_{w}"
        sec_name = f"zone_{w}"
        records.append({"class": "ManufacturingUnit", "name": wh_name, "entityId": f"warehouse-{w}"})
        records.append({"class": "Section", "name": sec_name, "entityId": f"zone-{w}", "partOfUnit": wh_name})
        for b in range(1, 3):
            bin_code = f"wh{w}-bin-{b:02d}"
            ep_name = f"ep_{w}_{b}"
            records.append(
                {
                    "class": "MQTTEndpoint",
                    "name": ep_name,
                    "mqttTopic": f"logistics/warehouse-{w}/{bin_code}/weight",
                    "qosLevel": 1,
                }
            )
            records.append(
                {
                    "class": "StorageUnit",
                    "name": f"bin_{w}_{b}",
                    "entityId": bin_code,
                    "ratedCapacity": 100.0,
                    "capacityUnit": "kg",
                    "alertThresholdPercent": 85.0,
                    "locatedInSection": sec_name,
                    "hasEndpoint": ep_name,
                }
            )

    # Onboard directly on frozen Layer 1 via ingest_json (no custom Layer 2A or code changes needed!)
    mgr = OntologyManager()
    mgr.create_instance_ontology("http://industrial-twin.org/ontology/instances/logistics-5x2")
    dataset = ingest_json(records, mgr, source_name="fleet_5x2.json")
    batch_res = mgr.instantiate_batch(dataset.records, strict=True)
    assert batch_res.success is True
    assert batch_res.created_count == 30
    assert mgr.validate_shacl().conforms is True

    # Run Stage 4 Business Logic & persist to SQL
    bundle = BusinessLogicEngine().run_from_manager(
        mgr,
        industry="logistics",
        namespace="logistics-5x2",
        simulation_options=SimulationOptions(steps=4, seed=7),
    )
    sql = SQLCatalogConnector(db_path=tmp_path / "fleet_5x2.sqlite3")
    sql.persist_bundle(bundle, include_simulated_telemetry=False)

    # Dynamic Ditto MQTT connection config automatically discovers all 10 topics and buckets into <=4 sources!
    twins = sql.list_twins(industry="logistics")
    mqtt_cfg = build_ditto_mqtt_connection_config(twins)
    assert mqtt_cfg["metadata"]["topicCount"] == 10
    assert 1 <= mqtt_cfg["metadata"]["sourceCount"] <= 4

    # Live MQTTTelemetryListener automatically discovers all 10 topics from SQL!
    listener = MQTTTelemetryListener(sql, industry="logistics")
    assert len(listener.stats.subscribed_topics) == 10

    # 1. Plain numeric MQTT reading (valid, below alert threshold)
    d1 = listener.process_raw_message("logistics/warehouse-3/wh3-bin-02/weight", b"42.5")
    assert d1.accepted is True
    assert d1.rule_alerts == []

    # 2. JSON MQTT reading breaching 85% threshold (91 kg / 100 kg) -> accepted + warning alert!
    d2 = listener.process_raw_message(
        "logistics/warehouse-5/wh5-bin-01/weight",
        json.dumps({"value": 91.0, "unit": "kg", "qualityFlag": "valid"}).encode("utf-8"),
    )
    assert d2.accepted is True
    assert len(d2.rule_alerts) == 1
    assert d2.rule_alerts[0]["severity"] == "warning"

    # 3. Corrupt negative reading (-12 kg) -> REJECTED by SHACL Gate 2 / plausibility guard!
    d3 = listener.process_raw_message("logistics/warehouse-1/wh1-bin-01/weight", b"-12.0")
    assert d3.accepted is False

    assert listener.stats.received_count == 3
    assert listener.stats.accepted_count == 2
    assert listener.stats.rejected_count == 1
    assert listener.stats.alert_count == 1
    assert len(sql.get_telemetry(thing_id="logistics-5x2:wh3-bin-02")) == 1


def test_ditto_sse_listener_processes_aluminium_feature_updates(tmp_path: Path) -> None:
    pipeline = InstantiationPipeline()
    stage3_res, mgr = pipeline.run_file(
        SAMPLES_DIR / "aluminium_plant.json",
        domain="aluminium",
        output_dir=tmp_path,
        output_stem="al_sse",
        reasoner_config=ReasonerConfig(engine="none"),
    )
    assert stage3_res.ready_for_business_logic is True

    bundle = BusinessLogicEngine().run_from_manager(mgr, industry="aluminium", namespace="aluminium")
    sql = SQLCatalogConnector(db_path=tmp_path / "al_sse.sqlite3")
    sql.persist_bundle(bundle, include_simulated_telemetry=False)

    sse = DittoSSEListener(sql, namespace="aluminium")
    sse_line = "data: " + json.dumps(
        {
            "thingId": "aluminium:furnace-01",
            "_modified": "2026-12-02T11:00:00Z",
            "features": {
                "thermal": {
                    "properties": {
                        "temperatureC": 805.0,
                        "unit": "degC",
                        "quality": "valid",
                    }
                }
            },
        }
    )
    decisions = sse.process_sse_data_line(sse_line)
    assert len(decisions) == 1
    assert decisions[0].accepted is True
    assert len(decisions[0].rule_alerts) == 1  # Exceeded thermal warning threshold!
    assert sse.stats.accepted_count == 1
    assert len(sql.get_telemetry(thing_id="aluminium:furnace-01", metric="temperatureC")) == 1

    # Corrupt SSE reading (-500 °C) rejected
    bad_line = "data: " + json.dumps(
        {
            "thingId": "aluminium:furnace-01",
            "_modified": "2026-12-02T11:01:00Z",
            "features": {"thermal": {"properties": {"temperatureC": -500.0, "quality": "valid"}}},
        }
    )
    bad_decisions = sse.process_sse_data_line(bad_line)
    assert len(bad_decisions) == 1
    assert bad_decisions[0].accepted is False
    assert sse.stats.rejected_count == 1


def test_docker_infrastructure_files_valid_and_isolated() -> None:
    dockerfile = PACKAGE_ROOT / "Dockerfile"
    compose_path = PACKAGE_ROOT / "docker" / "docker-compose.yml"
    mosquitto_conf = PACKAGE_ROOT / "docker" / "mosquitto" / "mosquitto.conf"
    init_sql = PACKAGE_ROOT / "docker" / "postgres" / "init.sql"

    assert dockerfile.is_file()
    assert "openjdk-21-jre-headless" in dockerfile.read_text(encoding="utf-8")
    assert mosquitto_conf.is_file()
    assert "create_hypertable('telemetry_readings'" in init_sql.read_text(encoding="utf-8")

    compose = yaml.safe_load(compose_path.read_text(encoding="utf-8"))
    assert compose["name"] == "industrial-twin-engine"
    services = compose["services"]
    for svc in ("ite-mqtt", "ite-timescaledb", "ite-graphdb", "ite-api", "ite-listener", "ite-ditto-gateway"):
        assert svc in services, f"Missing Docker service: {svc}"

    # Verify all published host ports are loopback-only (127.0.0.1)
    for svc_name, svc_cfg in services.items():
        for port_mapping in svc_cfg.get("ports", []):
            assert str(port_mapping).startswith("127.0.0.1:"), f"Non-loopback port on {svc_name}: {port_mapping}"


def test_fastapi_dynamic_ditto_mqtt_config_endpoint(tmp_path: Path) -> None:
    client = TestClient(create_app(sqlite_path=tmp_path / "api_mqtt.sqlite3"))
    json_bytes = (SAMPLES_DIR / "aluminium_plant.json").read_bytes()
    r_sim = client.post(
        "/api/domains/aluminium/simulate/upload",
        files={"file": ("aluminium_plant.json", json_bytes, "application/json")},
        data={"reasoner": "none", "persist_sql": "true", "sim_steps": "2"},
    )
    assert r_sim.status_code == 200, r_sim.text

    r_cfg = client.get("/api/connectors/mqtt/ditto-connection-config?industry=aluminium")
    assert r_cfg.status_code == 200
    cfg = r_cfg.json()
    assert cfg["connectionType"] == "mqtt"
    assert cfg["metadata"]["topicCount"] == 4
    assert len(cfg["sources"]) == 4
