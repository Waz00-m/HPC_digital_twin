"""Shared state, service adapters, and UI helpers for the Stage 6 Streamlit Suite.

Talks directly to the ``industrial_twin_engine`` Python package — no separate
FastAPI server is required to run the dashboards.
"""

from __future__ import annotations

from datetime import datetime, timezone
import json
import os
from pathlib import Path
import random
from typing import Any

import streamlit as st

from industrial_twin_engine import __version__
from industrial_twin_engine.business_logic import BusinessLogicEngine, SimulationOptions
from industrial_twin_engine.config import (
    CORE_ONTOLOGY_OWL_PATH,
    INSTANCES_ONTOLOGY_DIR,
    PACKAGE_ROOT,
    ReasonerConfig,
)
from industrial_twin_engine.connectors import (
    DEFAULT_SQLITE_PATH,
    DittoConnector,
    GraphStoreConnector,
    RuntimeTelemetryGuard,
    SQLCatalogConnector,
    build_ditto_mqtt_connection_config,
)
from industrial_twin_engine.ingestors import InstantiationPipeline, preview_file_mapping
from industrial_twin_engine.ontology import OntologyManager, check_java_runtime
from industrial_twin_engine.ontology.domains import discover_domains, get_domain_spec


def get_sqlite_path() -> Path:
    env_path = os.getenv("ITE_SQLITE_PATH")
    if env_path:
        return Path(env_path).resolve()
    return DEFAULT_SQLITE_PATH


def get_sql_connector() -> SQLCatalogConnector:
    return SQLCatalogConnector(get_sqlite_path())


@st.cache_resource(show_spinner=False)
def get_runtime_guard() -> RuntimeTelemetryGuard:
    return RuntimeTelemetryGuard()


@st.cache_resource(show_spinner=False)
def load_schema_manager(domain: str | None) -> OntologyManager:
    """Load frozen Layer 1 (+ optional Layer 2A domain) for fast read-only schema exploration."""
    mgr = OntologyManager(core_owl_path=CORE_ONTOLOGY_OWL_PATH)
    if domain and domain != "_core":
        spec = get_domain_spec(domain)
        mgr.load_domain_ontology(spec.schema_owl_path)
    return mgr


def get_system_preflight() -> dict[str, Any]:
    java = check_java_runtime()
    java_first_line = (java.version_output or "").splitlines()[0] if java.version_output else None
    domains = [d.to_dict() for d in discover_domains().values()]
    sql_store = get_sql_connector()
    overview = compute_dashboard_overview(sql_store)
    return {
        "version": __version__,
        "core_ontology_exists": CORE_ONTOLOGY_OWL_PATH.exists(),
        "java_available": java.available,
        "java_version": java_first_line,
        "domains": domains,
        "overview": overview,
    }


def compute_dashboard_overview(
    sql_store: SQLCatalogConnector | None = None,
    *,
    industry: str | None = None,
) -> dict[str, Any]:
    store = sql_store or get_sql_connector()
    twins = store.list_twins(industry=industry)
    latest_by_thing = store.get_latest_telemetry_by_thing()
    edges = store.get_topology_edges(industry=industry)
    runs = store.list_runs(industry=industry)
    recent_telemetry = store.get_telemetry(limit=60)

    critical_count = sum(1 for t in twins if t.get("criticality_tier") == "critical")
    high_count = sum(1 for t in twins if t.get("criticality_tier") == "high")
    maturities = [t["maturity_score"] for t in twins if t.get("maturity_score") is not None]
    avg_maturity = round(sum(maturities) / len(maturities), 1) if maturities else 0.0

    twin_ids = {t["thing_id"] for t in twins}
    active_alerts = 0
    for tid, metrics in latest_by_thing.items():
        if industry and tid not in twin_ids:
            continue
        for reading in metrics.values():
            if reading.get("alert_active"):
                active_alerts += 1

    all_twins = twins if industry is None else store.list_twins()
    industries = sorted({t["industry"] for t in all_twins})

    return {
        "summary": {
            "total_twins": len(twins),
            "critical_count": critical_count,
            "high_count": high_count,
            "avg_maturity_score": avg_maturity,
            "active_alert_count": active_alerts,
            "edge_count": len(edges),
            "run_count": len(runs),
            "industries": industries,
        },
        "twins": twins,
        "latest_telemetry": latest_by_thing,
        "recent_telemetry": recent_telemetry,
        "edges": edges,
        "runs": runs[:15],
    }


def summarize_onboarded_sources(overview: dict[str, Any]) -> list[dict[str, Any]]:
    """Summarize the active onboarded source/layout for each industry currently in the catalog."""
    twins = overview.get("twins") or []
    runs = overview.get("runs") or []
    industries = (overview.get("summary") or {}).get("industries") or []

    latest_run_by_ind: dict[str, dict[str, Any]] = {}
    for run in runs:
        ind = run.get("industry")
        if ind and ind not in latest_run_by_ind:
            latest_run_by_ind[str(ind)] = run

    sources: list[dict[str, Any]] = []
    for ind in industries:
        ind_twins = [t for t in twins if t.get("industry") == ind]
        phys_count = sum(1 for t in ind_twins if t.get("primary_category") in ("Equipment", "StorageUnit"))
        run = latest_run_by_ind.get(ind) or {}
        meta = run.get("metadata") or {}
        source_label = meta.get("sourceLabel")
        if not source_label:
            # Fallback for rows persisted before sourceLabel metadata was added
            site_twin = next((t for t in ind_twins if t.get("primary_category") == "Site"), None)
            if site_twin and site_twin.get("display_name"):
                source_label = str(site_twin["display_name"])
            else:
                source_label = f"{phys_count} physical asset(s)"
        sources.append(
            {
                "industry": ind,
                "source": str(source_label),
                "source_type": meta.get("sourceType") or "catalog",
                "asset_count": phys_count,
                "twin_count": len(ind_twins),
                "onboarded_at": run.get("created_at"),
            }
        )
    return sources


def run_full_onboarding_from_bytes(
    *,
    domain: str,
    file_bytes: bytes,
    filename: str,
    reasoner: str = "pellet",
    sim_steps: int = 8,
    auto_map: bool = True,
    persist_sql: bool = True,
    persist_graph: bool = True,
    default_class: str | None = None,
    source_type: str = "upload",
    replace_all: bool = False,
) -> dict[str, Any]:
    """Run Stage 3 (Ingest + Reason + SHACL Gate 1) -> Stage 4 (4-Pillar + Sim) -> Stage 5 (SQL + .ttl + Ditto Preview)."""
    pipeline = InstantiationPipeline(core_owl_path=CORE_ONTOLOGY_OWL_PATH)
    stem = f"{domain}_{Path(filename).stem}_live"
    stage3_result, mgr = pipeline.run_file(
        file_bytes,
        domain=domain,
        filename=filename,
        default_class=default_class,
        auto_map=auto_map,
        output_dir=INSTANCES_ONTOLOGY_DIR,
        output_stem=stem,
        reasoner_config=ReasonerConfig(engine=reasoner),
    )

    enriched_path = INSTANCES_ONTOLOGY_DIR / f"{stem}_enriched_twin.jsonld"
    enriched = BusinessLogicEngine().run_from_manager(
        mgr,
        industry=domain,
        namespace=domain,
        validation_summary=stage3_result.validation,
        simulation_options=SimulationOptions(steps=sim_steps, step_minutes=15.0, seed=42),
        output_jsonld_path=enriched_path,
    )
    enriched.setdefault("metadata", {}).update(
        {
            "sourceLabel": filename,
            "sourceType": source_type,
        }
    )

    sql_res = None
    if persist_sql:
        sql_res = get_sql_connector().persist_bundle(
            enriched,
            include_simulated_telemetry=True,
            replace_industry=True,
            replace_all=replace_all,
        )

    graph_res = None
    if persist_graph:
        graph_res = GraphStoreConnector().save_enriched_turtle(
            enriched,
            INSTANCES_ONTOLOGY_DIR / f"{stem}_enriched.ttl",
            base_rdf_path=stage3_result.artifacts.get("ttl"),
        )

    ditto_preview = DittoConnector().sync_bundle(enriched, preview=True).to_dict()
    return {
        "source_file": filename,
        "domain": domain,
        "enriched_jsonld_path": str(enriched_path),
        "stage3": stage3_result.to_dict(),
        "stage4": enriched,
        "stage5": {
            "sql": sql_res,
            "graph": graph_res,
            "ditto_preview": ditto_preview,
        },
    }


def load_aluminium_sample(
    *,
    reasoner: str = "pellet",
    sim_steps: int = 8,
    persist_sql: bool = True,
    persist_graph: bool = True,
    replace_all: bool = False,
) -> dict[str, Any]:
    sample_path = PACKAGE_ROOT / "samples" / "aluminium_foundry" / "aluminium_plant.xlsx"
    if not sample_path.exists():
        raise FileNotFoundError(f"Aluminium sample workbook not found at {sample_path}")
    return run_full_onboarding_from_bytes(
        domain="aluminium",
        file_bytes=sample_path.read_bytes(),
        filename=sample_path.name,
        reasoner=reasoner,
        sim_steps=sim_steps,
        auto_map=True,
        persist_sql=persist_sql,
        persist_graph=persist_graph,
        source_type="sample",
        replace_all=replace_all,
    )


def build_dynamic_warehouse_records(
    *,
    num_warehouses: int = 5,
    bins_per_warehouse: int = 2,
    bin_capacity_kg: float = 1500.0,
    alert_threshold_pct: float = 85.0,
    industry_name: str = "smart_logistics",
) -> list[dict[str, Any]]:
    """Build an arbitrary N-warehouse x M-bin plant dataset using ONLY Layer 1 Universal Core classes."""
    records: list[dict[str, Any]] = [
        {
            "class": "Industry",
            "name": f"{industry_name}_sector",
            "entityId": f"IND-{industry_name.upper()}",
            "displayName": f"{industry_name.replace('_', ' ').title()} Operations",
        },
        {
            "class": "Site",
            "name": f"{industry_name}_hub_01",
            "entityId": "SITE-LOG-01",
            "displayName": f"Regional Distribution Hub ({num_warehouses}W x {bins_per_warehouse}B)",
            "belongsToIndustry": f"{industry_name}_sector",
        },
    ]

    for w_idx in range(1, num_warehouses + 1):
        wh_name = f"warehouse_{w_idx:02d}"
        sec_name = f"zone_{w_idx:02d}"
        records.append(
            {
                "class": "ManufacturingUnit",
                "name": wh_name,
                "entityId": f"warehouse-{w_idx:02d}",
                "displayName": f"Warehouse {w_idx:02d}",
                "partOfSite": f"{industry_name}_hub_01",
            }
        )
        records.append(
            {
                "class": "Section",
                "name": sec_name,
                "entityId": f"zone-{w_idx:02d}",
                "displayName": f"Warehouse {w_idx:02d} Storage Zone",
                "partOfUnit": wh_name,
            }
        )
        for b_idx in range(1, bins_per_warehouse + 1):
            bin_code = f"wh{w_idx:02d}-bin-{b_idx:02d}"
            bin_name = f"wh{w_idx:02d}_bin_{b_idx:02d}"
            ep_name = f"ep_wh{w_idx:02d}_b{b_idx:02d}"
            sensor_name = f"loadcell_wh{w_idx:02d}_b{b_idx:02d}"
            topic = f"{industry_name}/warehouse-{w_idx:02d}/{bin_code}/load"
            records.append(
                {
                    "class": "MQTTEndpoint",
                    "name": ep_name,
                    "mqttTopic": topic,
                    "qosLevel": 1,
                }
            )
            records.append(
                {
                    "class": "StorageUnit",
                    "name": bin_name,
                    "entityId": bin_code,
                    "displayName": f"Warehouse {w_idx:02d} Bin {b_idx:02d}",
                    "locatedInSection": sec_name,
                    "hasEndpoint": ep_name,
                    "ratedCapacity": float(bin_capacity_kg),
                    "capacityUnit": "kg",
                    "alertThresholdPercent": float(alert_threshold_pct),
                    "operationalStatus": "active",
                }
            )
            records.append(
                {
                    "class": "Sensor",
                    "name": sensor_name,
                    "entityId": f"sns-{bin_code}",
                    "displayName": f"Load Cell W{w_idx:02d}-B{b_idx:02d}",
                    "monitorsAsset": bin_name,
                    "samplingIntervalSec": 5.0,
                }
            )
    return records


def load_dynamic_warehouses_demo(
    *,
    num_warehouses: int = 5,
    bins_per_warehouse: int = 2,
    bin_capacity_kg: float = 1500.0,
    alert_threshold_pct: float = 85.0,
    reasoner: str = "pellet",
    sim_steps: int = 8,
    persist_sql: bool = True,
    persist_graph: bool = True,
    replace_all: bool = False,
) -> dict[str, Any]:
    """Onboard an arbitrary N-warehouse x M-bin fleet with ZERO ontology code changes."""
    from industrial_twin_engine.ingestors import ingest_json

    industry = "smart_logistics"
    records = build_dynamic_warehouse_records(
        num_warehouses=num_warehouses,
        bins_per_warehouse=bins_per_warehouse,
        bin_capacity_kg=bin_capacity_kg,
        alert_threshold_pct=alert_threshold_pct,
        industry_name=industry,
    )
    stem = f"{industry}_{num_warehouses}w_{bins_per_warehouse}b_live"
    mgr = OntologyManager(core_owl_path=CORE_ONTOLOGY_OWL_PATH)
    mgr.create_instance_ontology(
        f"http://industrial-twin.org/ontology/instances/{stem}",
        label=f"Smart Logistics {num_warehouses}W x {bins_per_warehouse}B Demo",
    )
    dataset = ingest_json(records, mgr, source_name=f"{stem}.json")
    batch_report = mgr.instantiate_batch(dataset.records, strict=False)
    INSTANCES_ONTOLOGY_DIR.mkdir(parents=True, exist_ok=True)
    asserted_path = mgr.save_ontology(INSTANCES_ONTOLOGY_DIR / f"{stem}_asserted.owl", onto=mgr.instance_onto)
    reason_report = mgr.run_reasoner(ReasonerConfig(engine=reasoner))
    exported = mgr.export_artifacts(INSTANCES_ONTOLOGY_DIR, stem=stem)
    exported["asserted_owl"] = str(asserted_path)
    shacl_report = mgr.validate_shacl(include_core_shapes=True, inference="rdfs")

    stage3_dict = {
        "domain": industry,
        "source_format": "dynamic_generator",
        "source_name": f"{num_warehouses}_warehouses_x_{bins_per_warehouse}_bins",
        "instance_iri": f"http://industrial-twin.org/ontology/instances/{stem}",
        "ingested_record_count": len(records),
        "unmapped_columns": [],
        "ingest_warnings": [],
        "instantiation": batch_report.to_dict(),
        "reasoning": reason_report.to_dict(),
        "validation": shacl_report.to_dict(),
        "artifacts": exported,
        "ready_for_business_logic": (
            bool(batch_report.success) and bool(reason_report.consistent) and bool(shacl_report.conforms)
        ),
    }

    enriched_path = INSTANCES_ONTOLOGY_DIR / f"{stem}_enriched_twin.jsonld"
    enriched = BusinessLogicEngine().run_from_manager(
        mgr,
        industry=industry,
        namespace=industry,
        validation_summary=shacl_report.to_dict(),
        simulation_options=SimulationOptions(steps=sim_steps, step_minutes=15.0, seed=42),
        output_jsonld_path=enriched_path,
    )
    enriched.setdefault("metadata", {}).update(
        {
            "sourceLabel": f"{num_warehouses} × {bins_per_warehouse} warehouse fleet",
            "sourceType": "warehouse_generator",
            "layout": f"{num_warehouses} × {bins_per_warehouse}",
            "numWarehouses": int(num_warehouses),
            "binsPerWarehouse": int(bins_per_warehouse),
        }
    )

    sql_res = None
    if persist_sql:
        sql_res = get_sql_connector().persist_bundle(
            enriched,
            include_simulated_telemetry=True,
            replace_industry=True,
            replace_all=replace_all,
        )

    graph_res = None
    if persist_graph:
        graph_res = GraphStoreConnector().save_enriched_turtle(
            enriched,
            INSTANCES_ONTOLOGY_DIR / f"{stem}_enriched.ttl",
            base_rdf_path=exported.get("ttl"),
        )

    ditto_preview = DittoConnector().sync_bundle(enriched, preview=True).to_dict()
    return {
        "source_file": f"Dynamic {num_warehouses}W x {bins_per_warehouse}B Fleet",
        "domain": industry,
        "enriched_jsonld_path": str(enriched_path),
        "stage3": stage3_dict,
        "stage4": enriched,
        "stage5": {
            "sql": sql_res,
            "graph": graph_res,
            "ditto_preview": ditto_preview,
        },
    }


def infer_simulator_metric_spec(
    twin_row: dict[str, Any],
    twin_full: dict[str, Any] | None = None,
    latest_metrics: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Dynamically determine metric name, unit, slider bounds, threshold, and corrupt test value for ANY asset."""
    latest_metrics = latest_metrics or {}
    category = str(twin_row.get("primary_category") or "")
    classes = " ".join(twin_row.get("asserted_classes") or []).lower()
    inferred = " ".join(twin_row.get("inferred_classes") or []).lower()
    topic = str(twin_row.get("mqtt_topic") or "").lower()
    capacity = twin_row.get("rated_capacity")
    alert_pct = twin_row.get("alert_threshold_percent") or 85.0

    # Check Stage 4 executable rules first for exact metric + threshold
    rule_metric = None
    rule_threshold = None
    if twin_full:
        rules = (twin_full.get("lifecycle") or {}).get("constraints", {}).get("executableRules") or []
        for rule in rules:
            if rule.get("metric") and rule.get("threshold") is not None:
                rule_metric = str(rule["metric"])
                try:
                    rule_threshold = float(rule["threshold"])
                except (TypeError, ValueError):
                    pass
                break

    if rule_metric == "temperatureC" or any(k in classes or k in inferred or k in topic for k in ("furnace", "thermal", "temp", "heat", "anneal", "melt", "caster")):
        metric = "temperatureC"
        unit = "degC"
        min_v, max_v = 0.0, 1400.0
        threshold = rule_threshold if rule_threshold is not None else 850.0
        default_v = float(latest_metrics.get(metric, {}).get("numeric_value", min(threshold * 0.85, 720.0)))
        breach_v = round(threshold + 95.0, 1)
        corrupt_v = -999.0
    elif rule_metric == "gaugeMm" or any(k in classes or k in topic for k in ("mill", "roll", "gauge", "thickness")):
        metric = "gaugeMm"
        unit = "mm"
        min_v, max_v = 0.0, 50.0
        threshold = rule_threshold if rule_threshold is not None else 12.0
        default_v = float(latest_metrics.get(metric, {}).get("numeric_value", 6.5))
        breach_v = round(threshold * 1.35, 2)
        corrupt_v = -15.0
    elif category == "StorageUnit" or any(k in classes or k in topic for k in ("bin", "silo", "tank", "storage", "load", "weight")):
        metric = "load"
        unit = "kg"
        cap = float(capacity) if capacity and float(capacity) > 0 else 1000.0
        min_v, max_v = 0.0, round(cap * 1.25, 1)
        threshold = rule_threshold if rule_threshold is not None else round(cap * (float(alert_pct) / 100.0), 1)
        default_v = float(latest_metrics.get(metric, {}).get("numeric_value", round(cap * 0.55, 1)))
        breach_v = round(min(cap * 0.98, threshold + cap * 0.12), 1)
        corrupt_v = -250.0
    elif any(k in classes or k in topic for k in ("power", "energy", "motor", "drive")):
        metric = "powerKw"
        unit = "kW"
        min_v, max_v = 0.0, 2500.0
        threshold = rule_threshold if rule_threshold is not None else 1200.0
        default_v = float(latest_metrics.get(metric, {}).get("numeric_value", 480.0))
        breach_v = round(threshold + 250.0, 1)
        corrupt_v = -50.0
    else:
        metric = rule_metric or (next(iter(latest_metrics.keys())) if latest_metrics else "powerKw")
        unit = latest_metrics.get(metric, {}).get("unit") or ("kW" if metric == "powerKw" else "units")
        min_v, max_v = 0.0, 1500.0
        threshold = rule_threshold if rule_threshold is not None else 900.0
        default_v = float(latest_metrics.get(metric, {}).get("numeric_value", 250.0))
        breach_v = round(threshold + 150.0, 1)
        corrupt_v = -99.0

    default_v = max(min_v, min(max_v, default_v))
    return {
        "metric": metric,
        "unit": unit,
        "min": min_v,
        "max": max_v,
        "threshold": threshold,
        "default": round(default_v, 2),
        "breach": breach_v,
        "corrupt": corrupt_v,
    }


def submit_telemetry_reading(
    *,
    thing_id: str,
    metric: str,
    value: float,
    unit: str | None = None,
    quality_flag: str = "valid",
    source: str = "streamlit_simulator",
    mqtt_publish: bool = False,
    mqtt_host: str = "127.0.0.1",
    mqtt_port: int = 1885,
) -> dict[str, Any]:
    """Validate a live reading through Runtime SHACL Gate 2 and persist accepted readings to SQL."""
    sql_store = get_sql_connector()
    guard = get_runtime_guard()
    twin_spec = sql_store.get_twin(thing_id)
    mqtt_topic = None
    entity_name = None
    if twin_spec:
        entity_name = twin_spec.get("name")
        df_conn = (twin_spec.get("dataFlow") or {})
        mqtt_topics = df_conn.get("mqttTopics") or []
        mqtt_topic = (
            (df_conn.get("connectivity") or {}).get("primaryMqttTopic")
            or (mqtt_topics[0] if mqtt_topics else None)
        )

    event = {
        "thingId": thing_id,
        "entityName": entity_name,
        "metric": metric,
        "value": value,
        "unit": unit,
        "qualityFlag": quality_flag,
        "mqttTopic": mqtt_topic,
        "source": source,
        "timestamp": datetime.now(timezone.utc).isoformat(),
    }
    decision = guard.evaluate(event, twin_spec=twin_spec)

    row_id = None
    if decision.accepted:
        row_id = sql_store.record_telemetry(decision.normalized_event)

    mqtt_status = None
    if mqtt_publish and mqtt_topic:
        try:
            import paho.mqtt.publish as mqtt_pub  # type: ignore

            mqtt_pub.single(
                topic=mqtt_topic,
                payload=json.dumps({metric: value, "unit": unit, "qualityFlag": quality_flag}),
                hostname=mqtt_host,
                port=int(mqtt_port),
            )
            mqtt_status = f"Published to {mqtt_host}:{mqtt_port} ({mqtt_topic})"
        except Exception as exc:
            mqtt_status = f"MQTT publish skipped/failed: {exc}"

    return {
        "thingId": thing_id,
        "entityName": entity_name or thing_id,
        "metric": metric,
        "value": value,
        "unit": unit,
        "decision": decision.to_dict(),
        "persisted_row_id": row_id,
        "mqtt_status": mqtt_status,
        "timestamp": event["timestamp"],
    }


def simulate_fleet_burst(
    twins: list[dict[str, Any]],
    *,
    ticks: int = 1,
    mqtt_publish: bool = False,
    mqtt_host: str = "127.0.0.1",
    mqtt_port: int = 1885,
) -> list[dict[str, Any]]:
    """Send realistic jittered telemetry across a list of physical assets through Gate 2 -> SQL."""
    sql_store = get_sql_connector()
    latest = sql_store.get_latest_telemetry_by_thing()
    results: list[dict[str, Any]] = []
    rng = random.Random()
    for _ in range(ticks):
        for twin in twins:
            tid = twin["thing_id"]
            full = sql_store.get_twin(tid)
            spec = infer_simulator_metric_spec(twin, full, latest.get(tid))
            base = spec["default"]
            jitter = rng.uniform(-0.08, 0.12) * max(abs(base), 10.0)
            val = round(max(spec["min"], min(spec["max"], base + jitter)), 2)
            res = submit_telemetry_reading(
                thing_id=tid,
                metric=spec["metric"],
                value=val,
                unit=spec["unit"],
                source="streamlit_burst_sim",
                mqtt_publish=mqtt_publish,
                mqtt_host=mqtt_host,
                mqtt_port=mqtt_port,
            )
            results.append(res)
            # update latest in-memory so subsequent ticks evolve smoothly
            if res["decision"]["accepted"]:
                latest.setdefault(tid, {})[spec["metric"]] = {"numeric_value": val, "unit": spec["unit"]}
    return results


def build_ditto_payloads_from_sql(
    sql_store: SQLCatalogConnector,
    twins: list[dict[str, Any]],
) -> list[dict[str, Any]]:
    """Build valid Eclipse Ditto Thing payloads from persisted SQL twins."""
    payloads: list[dict[str, Any]] = []
    for row in twins:
        tid = row["thing_id"]
        full = sql_store.get_twin(tid) or {}
        ident = full.get("identity") or {}
        topo = full.get("topology") or {}
        life = full.get("lifecycle") or {}
        intel = full.get("intelligence") or {}
        crit = intel.get("criticality") or {}
        mat = intel.get("maturity") or {}
        payloads.append(
            {
                "thingId": tid,
                "attributes": {
                    "displayName": ident.get("displayName") or row.get("display_name") or tid,
                    "entityId": ident.get("entityId") or row.get("entity_id"),
                    "industry": row.get("industry"),
                    "primaryCategory": row.get("primary_category"),
                    "assertedClasses": row.get("asserted_classes") or [],
                    "inferredClasses": row.get("inferred_classes") or [],
                    "hierarchyPath": topo.get("hierarchyPath") or row.get("hierarchy_path") or [],
                    "mqttTopic": row.get("mqtt_topic"),
                    "operationalState": life.get("operationalState") or row.get("operational_state"),
                    "criticalityTier": crit.get("tier") or row.get("criticality_tier"),
                    "riskScore": crit.get("riskScore", row.get("risk_score")),
                    "maturityScore": mat.get("score", row.get("maturity_score")),
                    "ratedCapacity": row.get("rated_capacity"),
                    "alertThresholdPercent": row.get("alert_threshold_percent"),
                },
                "features": {},
            }
        )
    return payloads


def find_latest_enriched_ttl() -> Path | None:
    if not INSTANCES_ONTOLOGY_DIR.exists():
        return None
    candidates = sorted(
        INSTANCES_ONTOLOGY_DIR.glob("*_enriched.ttl"),
        key=lambda p: p.stat().st_mtime,
        reverse=True,
    )
    return candidates[0] if candidates else None
