"""FastAPI application entrypoint for Industrial Twin Engine."""

from __future__ import annotations

import json
from pathlib import Path
import tempfile
from typing import Any

from fastapi import Body, FastAPI, File, Form, HTTPException, Query, UploadFile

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


def _load_domain_manager(core_owl_path: Path | str, domain: str) -> OntologyManager:
    try:
        spec = get_domain_spec(domain)
    except KeyError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from None
    mgr = OntologyManager(core_owl_path=core_owl_path)
    mgr.load_domain_ontology(spec.schema_owl_path)
    return mgr


def create_app(
    core_owl_path: Path | str = CORE_ONTOLOGY_OWL_PATH,
    sqlite_path: Path | str = DEFAULT_SQLITE_PATH,
) -> FastAPI:
    """Create and configure the FastAPI application."""
    app = FastAPI(
        title="Industrial Twin Engine API",
        version=__version__,
        description=(
            "Universal OWL 2 DL ontology discovery (Stage 1 & Stage 2), automated plant onboarding "
            "(Stage 3: .xlsx / .csv / .json / SQL + Pellet/HermiT + rdflib + pySHACL), "
            "4-Pillar Business Logic & Simulation (Stage 4), and Eclipse Ditto / SQL / GraphDB "
            "Connectors + Runtime SHACL Gate 2 (Stage 5)."
        ),
    )

    sql_store = SQLCatalogConnector(db_path=sqlite_path)
    runtime_guard = RuntimeTelemetryGuard()
    graph_connector = GraphStoreConnector()

    @app.get("/api/health")
    def health() -> dict[str, Any]:
        return {"status": "ok", "version": __version__}

    @app.get("/api/system/preflight")
    def system_preflight() -> dict[str, Any]:
        java = check_java_runtime()
        domains = discover_domains()
        bl_catalog = BusinessLogicEngine().describe_catalog()
        return {
            "version": __version__,
            "core_ontology_exists": Path(core_owl_path).is_file(),
            "domains_available": sorted(domains.keys()),
            "java_for_reasoners": java.to_dict(),
            "supported_reasoners": ["pellet", "hermit", "both", "none"],
            "supported_upload_formats": [".xlsx", ".csv", ".json"],
            "supports_sql_db_ingestion": True,
            "business_logic_model_count": bl_catalog["total_models"],
            "connectors_ready": ["ditto", "sql_sqlite", "graph_ttl_sparql", "runtime_shacl_gate2"],
        }

    # -------------------------------------------------------------------------
    # Stage 1: Layer 1 Core Ontology Discovery
    # -------------------------------------------------------------------------
    @app.get("/api/ontology/core/schema")
    def get_core_schema() -> dict[str, Any]:
        manager = OntologyManager(core_owl_path=core_owl_path)
        return manager.discover_schema()

    @app.get("/api/ontology/core/tree")
    def get_core_hierarchy_tree() -> list[dict[str, Any]]:
        manager = OntologyManager(core_owl_path=core_owl_path)
        return manager.get_class_hierarchy_tree()

    @app.get("/api/ontology/core/classes/{class_name}")
    def get_core_class_profile(class_name: str) -> dict[str, Any]:
        manager = OntologyManager(core_owl_path=core_owl_path)
        try:
            return manager.discover_class_profile(class_name)
        except KeyError as exc:
            raise HTTPException(status_code=404, detail=str(exc)) from None

    # -------------------------------------------------------------------------
    # Stage 2: Layer 2A Industry Domain Discovery
    # -------------------------------------------------------------------------
    @app.get("/api/domains")
    def list_domains() -> dict[str, Any]:
        domains = discover_domains()
        return {
            "count": len(domains),
            "domains": [spec.to_dict() for spec in domains.values()],
        }

    @app.get("/api/domains/{domain}/schema")
    def get_domain_schema(domain: str) -> dict[str, Any]:
        mgr = _load_domain_manager(core_owl_path, domain)
        return mgr.discover_schema()

    @app.get("/api/domains/{domain}/tree")
    def get_domain_tree(domain: str) -> list[dict[str, Any]]:
        mgr = _load_domain_manager(core_owl_path, domain)
        return mgr.get_class_hierarchy_tree()

    @app.get("/api/domains/{domain}/classes/{class_name}")
    def get_domain_class_profile(domain: str, class_name: str) -> dict[str, Any]:
        mgr = _load_domain_manager(core_owl_path, domain)
        try:
            return mgr.discover_class_profile(class_name)
        except KeyError as exc:
            raise HTTPException(status_code=404, detail=str(exc)) from None

    # -------------------------------------------------------------------------
    # Stage 3: Layer 2B Smart Mapping Preview & Automated Plant Onboarding
    # -------------------------------------------------------------------------
    @app.post("/api/domains/{domain}/instantiate/preview-mapping")
    async def preview_upload_mapping(
        domain: str,
        file: UploadFile = File(...),
        min_confidence: float = Form(0.75),
    ) -> dict[str, Any]:
        mgr = _load_domain_manager(core_owl_path, domain)
        raw_bytes = await file.read()
        if not raw_bytes:
            raise HTTPException(status_code=400, detail="Uploaded file is empty.")
        try:
            preview = preview_file_mapping(
                raw_bytes,
                mgr,
                filename=file.filename or "upload.csv",
                min_confidence=min_confidence,
            )
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from None
        return preview.to_dict()

    @app.post("/api/domains/{domain}/instantiate/upload")
    async def instantiate_from_upload(
        domain: str,
        file: UploadFile = File(...),
        reasoner: str = Form("pellet"),
        output_stem: str | None = Form(None),
        column_map_json: str | None = Form(None),
        auto_map: bool = Form(False),
    ) -> dict[str, Any]:
        try:
            get_domain_spec(domain)
        except KeyError as exc:
            raise HTTPException(status_code=404, detail=str(exc)) from None

        if reasoner.strip().lower() not in ("pellet", "hermit", "both", "none"):
            raise HTTPException(status_code=400, detail=f"Invalid reasoner '{reasoner}'. Choose pellet, hermit, both, or none.")

        col_map: dict[str, str] | None = None
        if column_map_json:
            try:
                parsed = json.loads(column_map_json)
                if not isinstance(parsed, dict):
                    raise ValueError("column_map_json must be a JSON object.")
                col_map = {str(k): str(v) for k, v in parsed.items()}
            except Exception as exc:
                raise HTTPException(status_code=400, detail=f"Invalid column_map_json: {exc}") from None

        raw_bytes = await file.read()
        if not raw_bytes:
            raise HTTPException(status_code=400, detail="Uploaded file is empty.")

        pipeline = InstantiationPipeline(core_owl_path=core_owl_path)
        try:
            result, _ = pipeline.run_file(
                raw_bytes,
                domain=domain,
                filename=file.filename or "upload.json",
                output_stem=output_stem,
                reasoner_config=ReasonerConfig(engine=reasoner),
                column_map=col_map,
                auto_map=auto_map,
            )
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from None

        return result.to_dict()

    # -------------------------------------------------------------------------
    # Stage 4: Business Logic (4-Pillar Models & Physical Simulation)
    # -------------------------------------------------------------------------
    @app.get("/api/business-logic/models")
    def list_business_logic_models() -> dict[str, Any]:
        return BusinessLogicEngine().describe_catalog()

    @app.post("/api/business-logic/run-from-rdf")
    async def run_business_logic_from_rdf(
        file: UploadFile = File(...),
        industry: str = Form("aluminium"),
        namespace: str | None = Form(None),
        sim_steps: int = Form(12),
        sim_step_minutes: float = Form(15.0),
        sim_seed: int = Form(42),
    ) -> dict[str, Any]:
        raw_bytes = await file.read()
        if not raw_bytes:
            raise HTTPException(status_code=400, detail="Uploaded RDF/OWL file is empty.")
        suffix = Path(file.filename or "graph.ttl").suffix.lower()
        if suffix not in (".ttl", ".owl", ".rdf", ".xml", ".jsonld", ".json", ".nt"):
            raise HTTPException(status_code=400, detail=f"Unsupported RDF format '{suffix}'.")

        with tempfile.NamedTemporaryFile(suffix=suffix, delete=False) as tmp:
            tmp.write(raw_bytes)
            tmp_path = Path(tmp.name)
        try:
            engine = BusinessLogicEngine()
            return engine.run_from_file(
                tmp_path,
                industry=industry,
                namespace=namespace,
                simulation_options=SimulationOptions(
                    steps=sim_steps,
                    step_minutes=sim_step_minutes,
                    seed=sim_seed,
                ),
            )
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from None
        finally:
            tmp_path.unlink(missing_ok=True)

    @app.post("/api/domains/{domain}/simulate/upload")
    async def onboard_and_simulate_from_upload(
        domain: str,
        file: UploadFile = File(...),
        reasoner: str = Form("pellet"),
        output_stem: str | None = Form(None),
        auto_map: bool = Form(False),
        sim_steps: int = Form(12),
        sim_step_minutes: float = Form(15.0),
        sim_seed: int = Form(42),
        persist_sql: bool = Form(False),
        save_enriched_ttl: bool = Form(False),
    ) -> dict[str, Any]:
        """One-shot Stage 3 + Stage 4 (+ optional Stage 5 SQL & Enriched TTL) pipeline."""
        try:
            get_domain_spec(domain)
        except KeyError as exc:
            raise HTTPException(status_code=404, detail=str(exc)) from None

        raw_bytes = await file.read()
        if not raw_bytes:
            raise HTTPException(status_code=400, detail="Uploaded file is empty.")

        pipeline = InstantiationPipeline(core_owl_path=core_owl_path)
        stage3_result, mgr = pipeline.run_file(
            raw_bytes,
            domain=domain,
            filename=file.filename or "upload.xlsx",
            output_stem=output_stem,
            reasoner_config=ReasonerConfig(engine=reasoner),
            auto_map=auto_map,
        )
        if not stage3_result.ready_for_business_logic:
            raise HTTPException(
                status_code=422,
                detail={
                    "message": "Stage 3 Gate 1 failed (reasoning inconsistency or SHACL validation violations); Business Logic blocked.",
                    "stage3": stage3_result.to_dict(),
                },
            )

        stem = output_stem or f"{domain}_{Path(file.filename or 'upload').stem}"
        enriched_path = INSTANCES_ONTOLOGY_DIR / f"{stem}_enriched_twin.jsonld"
        engine = BusinessLogicEngine()
        enriched = engine.run_from_manager(
            mgr,
            industry=domain,
            namespace=domain,
            validation_summary=stage3_result.validation,
            simulation_options=SimulationOptions(
                steps=sim_steps,
                step_minutes=sim_step_minutes,
                seed=sim_seed,
            ),
            output_jsonld_path=enriched_path,
        )

        stage5_info: dict[str, Any] = {}
        if persist_sql:
            stage5_info["sql"] = sql_store.persist_bundle(enriched, include_simulated_telemetry=True)
        if save_enriched_ttl:
            enriched_ttl_path = INSTANCES_ONTOLOGY_DIR / f"{stem}_enriched.ttl"
            stage5_info["graph"] = graph_connector.save_enriched_turtle(
                enriched,
                enriched_ttl_path,
                base_rdf_path=stage3_result.artifacts.get("ttl"),
            )

        response: dict[str, Any] = {
            "stage3": stage3_result.to_dict(),
            "stage4": enriched,
        }
        if stage5_info:
            response["stage5"] = stage5_info
        return response

    # -------------------------------------------------------------------------
    # Stage 5: Connectors (SQL Catalog, Ditto Preview, Runtime SHACL Gate 2)
    # -------------------------------------------------------------------------
    @app.post("/api/connectors/sql/persist")
    def persist_bundle_to_sql(
        bundle: dict[str, Any] = Body(...),
        include_simulated_telemetry: bool = Query(True),
    ) -> dict[str, Any]:
        return sql_store.persist_bundle(bundle, include_simulated_telemetry=include_simulated_telemetry)

    @app.get("/api/connectors/sql/twins")
    def list_sql_twins(
        industry: str | None = Query(None),
        criticality_tier: str | None = Query(None),
        primary_category: str | None = Query(None),
    ) -> dict[str, Any]:
        items = sql_store.list_twins(
            industry=industry,
            criticality_tier=criticality_tier,
            primary_category=primary_category,
        )
        return {"count": len(items), "twins": items}

    @app.get("/api/connectors/sql/telemetry")
    def list_sql_telemetry(
        thing_id: str | None = Query(None),
        metric: str | None = Query(None),
        limit: int = Query(100, ge=1, le=5000),
    ) -> dict[str, Any]:
        rows = sql_store.get_telemetry(thing_id=thing_id, metric=metric, limit=limit)
        return {"count": len(rows), "readings": rows}

    @app.post("/api/connectors/ditto/preview")
    def preview_ditto_sync(bundle: dict[str, Any] = Body(...)) -> dict[str, Any]:
        report = DittoConnector().sync_bundle(bundle, preview=True)
        return report.to_dict()

    @app.get("/api/connectors/mqtt/ditto-connection-config")
    def get_dynamic_ditto_mqtt_config(
        industry: str | None = Query(None),
        broker_uri: str = Query("tcp://ite-mqtt:1883"),
    ) -> dict[str, Any]:
        twins = sql_store.list_twins(industry=industry)
        return build_ditto_mqtt_connection_config(twins, broker_uri=broker_uri)

    @app.post("/api/connectors/runtime/validate-telemetry")
    def validate_runtime_telemetry(
        event: dict[str, Any] = Body(...),
        persist_if_valid: bool = Query(False),
    ) -> dict[str, Any]:
        thing_id = str(event.get("thingId") or "")
        twin_spec = sql_store.get_twin(thing_id) if thing_id else None
        decision = runtime_guard.evaluate(event, twin_spec=twin_spec)
        payload = decision.to_dict()
        if persist_if_valid and decision.accepted:
            row_id = sql_store.record_telemetry(decision.normalized_event)
            payload["persisted_row_id"] = row_id
        return payload

    # -------------------------------------------------------------------------
    # Stage 6: Unified 3-Screen Dashboard Helpers & Web UI Routes
    # -------------------------------------------------------------------------
    @app.post("/api/domains/{domain}/load-sample")
    def load_builtin_sample(
        domain: str,
        reasoner: str = Query("pellet"),
        sim_steps: int = Query(10, ge=1, le=96),
    ) -> dict[str, Any]:
        """1-click onboarding of built-in domain sample dataset (Stages 3 -> 4 -> 5 SQL & Enriched TTL)."""
        try:
            get_domain_spec(domain)
        except KeyError as exc:
            raise HTTPException(status_code=404, detail=str(exc)) from None

        sample_candidates = [
            PACKAGE_ROOT / "samples" / f"{domain}_foundry" / f"{domain}_plant.xlsx",
            PACKAGE_ROOT / "samples" / domain / f"{domain}_plant.xlsx",
            PACKAGE_ROOT / "samples" / f"{domain}_foundry" / f"{domain}_plant.json",
        ]
        sample_path = next((p for p in sample_candidates if p.is_file()), None)
        if sample_path is None:
            raise HTTPException(status_code=404, detail=f"No built-in sample dataset found for domain '{domain}'.")

        pipeline = InstantiationPipeline(core_owl_path=core_owl_path)
        stage3_result, mgr = pipeline.run_file(
            sample_path,
            domain=domain,
            output_stem=f"{domain}_sample_live",
            reasoner_config=ReasonerConfig(engine=reasoner),
        )
        if not stage3_result.ready_for_business_logic:
            raise HTTPException(status_code=422, detail=stage3_result.to_dict())

        enriched_path = INSTANCES_ONTOLOGY_DIR / f"{domain}_sample_live_enriched_twin.jsonld"
        enriched = BusinessLogicEngine().run_from_manager(
            mgr,
            industry=domain,
            namespace=domain,
            validation_summary=stage3_result.validation,
            simulation_options=SimulationOptions(steps=sim_steps, step_minutes=15.0, seed=42),
            output_jsonld_path=enriched_path,
        )
        sql_res = sql_store.persist_bundle(enriched, include_simulated_telemetry=True)
        graph_res = graph_connector.save_enriched_turtle(
            enriched,
            INSTANCES_ONTOLOGY_DIR / f"{domain}_sample_live_enriched.ttl",
            base_rdf_path=stage3_result.artifacts.get("ttl"),
        )
        ditto_prev = DittoConnector().sync_bundle(enriched, preview=True).to_dict()
        return {
            "sample_file": sample_path.name,
            "stage3": stage3_result.to_dict(),
            "stage4": enriched,
            "stage5": {"sql": sql_res, "graph": graph_res, "ditto_preview": ditto_prev},
        }

    @app.get("/api/connectors/sql/twins/{thing_id:path}")
    def get_sql_twin_detail(thing_id: str) -> dict[str, Any]:
        twin = sql_store.get_twin(thing_id)
        if twin is None:
            raise HTTPException(status_code=404, detail=f"Twin '{thing_id}' not found in SQL catalog.")
        telemetry = sql_store.get_telemetry(thing_id=thing_id, limit=50)
        return {"twin": twin, "telemetry": telemetry}

    @app.get("/api/connectors/sql/overview")
    def get_sql_dashboard_overview(industry: str | None = Query(None)) -> dict[str, Any]:
        twins = sql_store.list_twins(industry=industry)
        latest_by_thing = sql_store.get_latest_telemetry_by_thing()
        edges = sql_store.get_topology_edges(industry=industry)
        runs = sql_store.list_runs(industry=industry)
        recent_telemetry = sql_store.get_telemetry(limit=40)

        critical_count = sum(1 for t in twins if t.get("criticality_tier") == "critical")
        high_count = sum(1 for t in twins if t.get("criticality_tier") == "high")
        maturities = [t["maturity_score"] for t in twins if t.get("maturity_score") is not None]
        avg_maturity = round(sum(maturities) / len(maturities), 1) if maturities else 0.0

        active_alerts = 0
        for tid, metrics in latest_by_thing.items():
            for reading in metrics.values():
                if reading.get("alert_active"):
                    active_alerts += 1

        industries = sorted({t["industry"] for t in twins})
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
            "runs": runs[:10],
        }

    return app


app = create_app()
