"""Tests for Phase 2 completion: smart column mapper (`mapper.py`), SQL DB ingestor (`db_ingestor.py`), and FastAPI preview endpoint."""

from __future__ import annotations

from pathlib import Path
import sqlite3

from fastapi.testclient import TestClient
import pytest

from industrial_twin_engine.api import create_app
from industrial_twin_engine.config import ReasonerConfig
from industrial_twin_engine.ingestors import InstantiationPipeline, preview_file_mapping
from industrial_twin_engine.ontology import OntologyManager, check_java_runtime
from industrial_twin_engine.ontology.domains import get_domain_spec


def _messy_aluminium_csv_bytes() -> bytes:
    """Realistic messy plant CSV with non-standard headers that mapper.py should auto-map."""
    return (
        "Asset Type,Equipment Code,Parent Unit,Plant Bay,Max Load (kg),Furnace Temp (C),Alert Threshold (%),MQTT Topic,Endpoint,Monitors,Random Notes\n"
        "ManufacturingUnit,al_plant_messy,,,,,,,,,\n"
        "FoundrySection,bay_remelt,al_plant_messy,,,,,,,,\n"
        "MQTTEndpoint,ep_bin_m1,,,,,,aluminium/messy/bin-1/weight,,,\n"
        "MeltingFurnace,furnace_m1,,bay_remelt,4500,765,,,,,Check refractory\n"
        "SmartBin,bin_m1,,bay_remelt,420,,85,,ep_bin_m1,,Near gate\n"
        "LoadCell,lc_m1,,,,,,,,bin_m1,Calibrated\n"
    ).encode("utf-8")


def test_mapper_preview_and_auto_map_end_to_end(tmp_path: Path) -> None:
    if not check_java_runtime().available:
        pytest.skip("Java runtime unavailable")

    spec = get_domain_spec("aluminium")
    mgr = OntologyManager()
    mgr.load_domain_ontology(spec.schema_owl_path)

    raw_csv = _messy_aluminium_csv_bytes()
    preview = preview_file_mapping(raw_csv, mgr, filename="messy_foundry.csv")

    assert preview.source_format == "csv"
    assert preview.auto_column_map["Asset Type"] == "class"
    assert preview.auto_column_map["Equipment Code"] == "entityId"
    assert preview.auto_column_map["Parent Unit"] == "partOfUnit"
    assert preview.auto_column_map["Plant Bay"] == "locatedInSection"
    assert preview.auto_column_map["Max Load (kg)"] == "ratedCapacity"
    assert preview.auto_column_map["Furnace Temp (C)"] == "targetMeltTempC"
    assert preview.auto_column_map["Alert Threshold (%)"] == "alertThresholdPercent"
    assert preview.auto_column_map["MQTT Topic"] == "mqttTopic"
    assert preview.auto_column_map["Endpoint"] == "hasEndpoint"
    assert preview.auto_column_map["Monitors"] == "monitorsAsset"
    assert "Random Notes" in preview.unmapped_columns

    # Now feed the exact messy CSV straight into InstantiationPipeline with auto_map=True!
    pipeline = InstantiationPipeline()
    result, _ = pipeline.run_file(
        raw_csv,
        domain="aluminium",
        filename="messy_foundry.csv",
        output_dir=tmp_path,
        output_stem="messy_auto",
        reasoner_config=ReasonerConfig(engine="pellet"),
        auto_map=True,
    )
    assert result.ready_for_business_logic is True, f"Validation/Reasoning failed: {result.to_dict()}"
    assert result.ingested_record_count == 6
    assert "Random Notes" in result.unmapped_columns

    # Pellet SWRL & OWL 2 DL inferences fired on the auto-mapped messy CSV!
    inferred = result.reasoning["inferred_types"]
    assert "HighTempCriticalEquipment" in inferred.get("furnace_m1", [])
    assert "HighCapacityBin" in inferred.get("bin_m1", [])
    assert "SmartAsset" in inferred.get("bin_m1", [])
    assert Path(result.artifacts["owl"]).is_file()
    assert Path(result.artifacts["ttl"]).is_file()
    assert Path(result.artifacts["jsonld"]).is_file()


def test_sqlite_database_ingestor_end_to_end(tmp_path: Path) -> None:
    """Create a realistic multi-table SQLite plant database and onboard directly into Layer 2B -> Pellet -> .ttl -> pySHACL."""
    if not check_java_runtime().available:
        pytest.skip("Java runtime unavailable")

    db_path = tmp_path / "legacy_plant_erp.sqlite3"
    conn = sqlite3.connect(str(db_path))
    try:
        conn.executescript(
            """
            CREATE TABLE manufacturing_units (
                entityId TEXT, displayName TEXT
            );
            CREATE TABLE foundry_sections (
                entityId TEXT, displayName TEXT, partOfUnit TEXT
            );
            CREATE TABLE mqtt_endpoints (
                name TEXT, mqttTopic TEXT, qosLevel INTEGER
            );
            CREATE TABLE melting_furnaces (
                asset_code TEXT, displayName TEXT, plant_bay TEXT, max_load_kg REAL, melt_temp_c REAL, alloy TEXT
            );
            CREATE TABLE smart_bins (
                bin_id TEXT, displayName TEXT, section TEXT, capacity_kg REAL, alert_pct REAL, endpoint TEXT
            );
            CREATE TABLE load_cells (
                sensor_id TEXT, monitors TEXT, samplingIntervalSec REAL
            );

            INSERT INTO manufacturing_units VALUES ('al_db_plant', 'ERP Aluminium Plant');
            INSERT INTO foundry_sections VALUES ('sec_db_melt', 'ERP Melt Bay', 'al_db_plant');
            INSERT INTO mqtt_endpoints VALUES ('ep_db_bin1', 'aluminium/erp/bin-1/weight', 1);
            INSERT INTO melting_furnaces VALUES ('furnace_db_1', 'ERP Furnace 1', 'sec_db_melt', 6000.0, 755.0, 'AA6061');
            INSERT INTO smart_bins VALUES ('bin_db_1', 'ERP SmartBin 1', 'sec_db_melt', 500.0, 85.0, 'ep_db_bin1');
            INSERT INTO load_cells VALUES ('lc_db_1', 'bin_db_1', 5.0);
            """
        )
        conn.commit()
    finally:
        conn.close()

    pipeline = InstantiationPipeline()
    result, _ = pipeline.run_sqlite(
        db_path,
        domain="aluminium",
        output_dir=tmp_path / "db_out",
        output_stem="Aluminium_from_sqlite",
        reasoner_config=ReasonerConfig(engine="pellet"),
        auto_map=True,
    )
    assert result.source_format == "sql"
    assert result.ingested_record_count == 6
    assert result.ready_for_business_logic is True, f"SQLite pipeline failed: {result.to_dict()}"

    inferred = result.reasoning["inferred_types"]
    assert "HighTempCriticalEquipment" in inferred.get("furnace_db_1", [])
    assert "HighCapacityBin" in inferred.get("bin_db_1", [])
    assert "SmartAsset" in inferred.get("bin_db_1", [])
    assert Path(result.artifacts["ttl"]).is_file()
    assert Path(result.artifacts["jsonld"]).is_file()


def test_db_ingestor_rejects_non_select_sql(tmp_path: Path) -> None:
    db_path = tmp_path / "guard.sqlite3"
    conn = sqlite3.connect(str(db_path))
    conn.execute("CREATE TABLE t (entityId TEXT)")
    conn.commit()
    conn.close()

    pipeline = InstantiationPipeline()
    with pytest.raises(ValueError, match="read-only SELECT"):
        pipeline.run_sqlite(
            db_path,
            domain="aluminium",
            sql_queries=[{"sql": "DROP TABLE t", "default_class": "Equipment"}],
            output_dir=tmp_path,
        )


def test_fastapi_preview_mapping_and_auto_map_upload() -> None:
    if not check_java_runtime().available:
        pytest.skip("Java runtime unavailable")

    client = TestClient(create_app())
    raw_csv = _messy_aluminium_csv_bytes()

    r_prev = client.post(
        "/api/domains/aluminium/instantiate/preview-mapping",
        files={"file": ("messy_foundry.csv", raw_csv, "text/csv")},
    )
    assert r_prev.status_code == 200, r_prev.text
    prev = r_prev.json()
    assert prev["auto_column_map"]["Furnace Temp (C)"] == "targetMeltTempC"
    assert prev["auto_column_map"]["Max Load (kg)"] == "ratedCapacity"
    assert len(prev["sample_rows"]) == 3

    r_up = client.post(
        "/api/domains/aluminium/instantiate/upload",
        files={"file": ("messy_foundry.csv", raw_csv, "text/csv")},
        data={"reasoner": "pellet", "output_stem": "api_messy_auto", "auto_map": "true"},
    )
    assert r_up.status_code == 200, r_up.text
    payload = r_up.json()
    assert payload["ready_for_business_logic"] is True
    assert "HighTempCriticalEquipment" in payload["reasoning"]["inferred_types"].get("furnace_m1", [])
