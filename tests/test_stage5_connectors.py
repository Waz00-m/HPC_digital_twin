"""Comprehensive Stage 5 Connector & Runtime SHACL Gate 2 test suite.

Verifies all 4 Stage 5 components strictly inside `industrial_twin_engine/`:
  1. `DittoConnector` against a real in-process local HTTP Ditto v2 mock server
     (preview, initial PUT creation, and attribute-only PATCH preserving live features & policies).
  2. `SQLCatalogConnector` (SQLite persistence, twin catalog queries, time-series telemetry & upsert).
  3. `GraphStoreConnector` (Stage 4 RDF enrichment -> `.ttl`, SPARQL query over enriched risk/maturity,
     and W3C SPARQL 1.1 Graph Store HTTP PUT push against a local mock GraphDB server).
  4. `RuntimeTelemetryGuard` (SHACL Gate 2 + physical plausibility + Stage 4 executable rule alerts).
  5. FastAPI Stage 5 endpoints (`/simulate/upload` with `persist_sql=true`, `/sql/twins`, `/sql/telemetry`,
     `/ditto/preview`, and `/runtime/validate-telemetry`).
"""

from __future__ import annotations

from http.server import BaseHTTPRequestHandler, HTTPServer
import json
from pathlib import Path
import threading
from typing import Any
from urllib.parse import parse_qs, unquote, urlsplit

from fastapi.testclient import TestClient
import pytest

from industrial_twin_engine.api import create_app
from industrial_twin_engine.business_logic import BusinessLogicEngine, SimulationOptions
from industrial_twin_engine.config import PACKAGE_ROOT, ReasonerConfig
from industrial_twin_engine.connectors import (
    DittoConnector,
    GraphStoreConnector,
    RuntimeTelemetryGuard,
    SQLCatalogConnector,
)
from industrial_twin_engine.ingestors import InstantiationPipeline
from industrial_twin_engine.ontology import check_java_runtime

SAMPLES_DIR = PACKAGE_ROOT / "samples" / "aluminium_foundry"


def _build_aluminium_stage3_and_stage4(tmp_path: Path) -> tuple[Any, dict[str, Any]]:
    pipeline = InstantiationPipeline()
    stage3_res, mgr = pipeline.run_file(
        SAMPLES_DIR / "aluminium_plant.xlsx",
        domain="aluminium",
        output_dir=tmp_path,
        output_stem="al_s5",
        reasoner_config=ReasonerConfig(engine="pellet" if check_java_runtime().available else "none"),
    )
    assert stage3_res.ready_for_business_logic is True
    engine = BusinessLogicEngine()
    bundle = engine.run_from_manager(
        mgr,
        industry="aluminium",
        namespace="aluminium",
        simulation_options=SimulationOptions(steps=6, step_minutes=15.0, seed=42),
    )
    return stage3_res, bundle


def _start_mock_ditto_server() -> tuple[HTTPServer, str, dict[str, dict[str, Any]]]:
    store: dict[str, dict[str, Any]] = {}
    revisions: dict[str, int] = {}

    class Handler(BaseHTTPRequestHandler):
        def log_message(self, format: str, *args: Any) -> None:
            return

        def _send_json(self, code: int, payload: Any, etag: str | None = None) -> None:
            raw = json.dumps(payload).encode("utf-8") if payload is not None else b""
            self.send_response(code)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(raw)))
            if etag:
                self.send_header("ETag", etag)
            self.end_headers()
            if raw:
                self.wfile.write(raw)

        def do_GET(self) -> None:
            parsed = urlsplit(self.path)
            if parsed.path == "/api/2/search/things":
                qs = parse_qs(parsed.query)
                ns = (qs.get("namespaces") or [""])[0]
                items = [v for tid, v in store.items() if not ns or tid.startswith(f"{ns}:")]
                self._send_json(200, {"items": items})
                return
            if parsed.path.startswith("/api/2/things/"):
                tid = unquote(parsed.path.removeprefix("/api/2/things/"))
                if tid not in store:
                    self._send_json(404, {"error": "not_found"})
                    return
                self._send_json(200, store[tid], etag=f'"rev:{revisions[tid]}"')
                return
            self._send_json(404, {"error": "unknown"})

        def do_PUT(self) -> None:
            tid = unquote(urlsplit(self.path).path.removeprefix("/api/2/things/"))
            length = int(self.headers.get("Content-Length", "0"))
            body = json.loads(self.rfile.read(length).decode("utf-8"))
            if self.headers.get("If-None-Match") == "*" and tid in store:
                self._send_json(412, {"error": "precondition_failed"})
                return
            rev = revisions.get(tid, 0) + 1
            revisions[tid] = rev
            store[tid] = {"thingId": tid, "policyId": body.get("policyId", tid), **body}
            self._send_json(201, store[tid], etag=f'"rev:{rev}"')

        def do_PATCH(self) -> None:
            tid = unquote(urlsplit(self.path).path.removeprefix("/api/2/things/"))
            if tid not in store:
                self._send_json(404, {"error": "not_found"})
                return
            length = int(self.headers.get("Content-Length", "0"))
            patch = json.loads(self.rfile.read(length).decode("utf-8"))
            store[tid].setdefault("attributes", {}).update(patch.get("attributes") or {})
            revisions[tid] = revisions.get(tid, 1) + 1
            self._send_json(204, None, etag=f'"rev:{revisions[tid]}"')

    server = HTTPServer(("127.0.0.1", 0), Handler)
    port = server.server_address[1]
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    return server, f"http://127.0.0.1:{port}", store


def _start_mock_graphdb_server() -> tuple[HTTPServer, str, list[dict[str, Any]]]:
    received: list[dict[str, Any]] = []

    class Handler(BaseHTTPRequestHandler):
        def log_message(self, format: str, *args: Any) -> None:
            return

        def do_PUT(self) -> None:
            length = int(self.headers.get("Content-Length", "0"))
            body = self.rfile.read(length).decode("utf-8")
            received.append({"method": "PUT", "path": self.path, "content_type": self.headers.get("Content-Type"), "body": body})
            self.send_response(204)
            self.end_headers()

    server = HTTPServer(("127.0.0.1", 0), Handler)
    port = server.server_address[1]
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    return server, f"http://127.0.0.1:{port}/repositories/twin/statements", received


def test_stage5_ditto_connector_preview_create_and_feature_preserving_patch(tmp_path: Path) -> None:
    _, bundle = _build_aluminium_stage3_and_stage4(tmp_path)
    server, origin, store = _start_mock_ditto_server()
    try:
        connector = DittoConnector.from_credentials(origin, "ditto", "ditto")

        # 1. Dry-run preview writes nothing to Ditto
        preview = connector.sync_bundle(bundle, preview=True)
        assert preview.success is True
        assert preview.preview is True
        assert preview.plan["create_count"] == len(bundle["dittoPayloads"])
        assert len(store) == 0

        # 2. First sync creates all Things
        sync1 = connector.sync_bundle(bundle, preview=False)
        assert sync1.success is True
        assert len(sync1.created) == len(bundle["dittoPayloads"])
        assert len(sync1.updated) == 0
        assert "aluminium:smartbin-01" in store

        # Simulate live sensor reading & custom policy on aluminium:smartbin-01 inside Ditto!
        store["aluminium:smartbin-01"]["policyId"] = "custom:live-policy"
        store["aluminium:smartbin-01"]["features"]["load"]["properties"]["value"] = 312.5

        # Mutate desired capacity attribute in bundle & re-sync -> must PATCH attributes ONLY, preserving live load & policy!
        for p in bundle["dittoPayloads"]:
            if p["thingId"] == "aluminium:smartbin-01":
                p["attributes"]["ratedCapacity"] = 500.0

        sync2 = connector.sync_bundle(bundle, preview=False)
        assert sync2.success is True
        assert sync2.created == []
        assert sync2.updated == ["aluminium:smartbin-01"]
        assert store["aluminium:smartbin-01"]["attributes"]["ratedCapacity"] == 500.0
        assert store["aluminium:smartbin-01"]["features"]["load"]["properties"]["value"] == 312.5
        assert store["aluminium:smartbin-01"]["policyId"] == "custom:live-policy"
    finally:
        server.shutdown()


def test_stage5_sql_connector_and_graph_connector_with_sparql_and_graphdb(tmp_path: Path) -> None:
    stage3_res, bundle = _build_aluminium_stage3_and_stage4(tmp_path)

    # 1. SQLCatalogConnector (SQLite) — persists all 38 real Digital Twins (excluding helper TelemetryEndpoint/TwinMetadata nodes)
    sql = SQLCatalogConnector(db_path=tmp_path / "twins_test.sqlite3")
    persist_res = sql.persist_bundle(bundle, include_simulated_telemetry=True)
    assert persist_res["twins_upserted"] == len(bundle["dittoPayloads"])
    assert persist_res["telemetry_rows_inserted"] > 0

    all_twins = sql.list_twins(industry="aluminium")
    assert len(all_twins) == len(bundle["dittoPayloads"])
    furnace_doc = sql.get_twin("aluminium:furnace-01")
    assert furnace_doc is not None
    assert furnace_doc["identity"]["entityId"] == "furnace-01"

    sim_readings = sql.get_telemetry(thing_id="aluminium:smartbin-01", metric="load")
    assert len(sim_readings) == 6
    assert len(sql.list_runs(industry="aluminium")) == 1

    # 2. GraphStoreConnector (enriched .ttl + SPARQL + GraphDB HTTP PUT)
    graph_conn = GraphStoreConnector()
    enriched_ttl = tmp_path / "aluminium_enriched.ttl"
    save_info = graph_conn.save_enriched_turtle(
        bundle,
        enriched_ttl,
        base_rdf_path=stage3_res.artifacts["ttl"],
    )
    assert enriched_ttl.is_file()
    assert save_info["triples"] > 1500

    enriched_graph = graph_conn.enrich_graph_from_bundle(bundle, base_rdf_path=stage3_res.artifacts["ttl"])
    sparql_rows = graph_conn.query_sparql(
        enriched_graph,
        """
        PREFIX ind:  <http://industrial-twin.org/ontology/core#>
        PREFIX twin: <http://industrial-twin.org/twins/aluminium#>
        SELECT ?thingId ?tier ?risk ?maturity WHERE {
            ?s ind:dittoThingId ?thingId ;
               ind:criticalityLevel ?tier ;
               twin:riskScore ?risk ;
               twin:maturityScore ?maturity .
        } ORDER BY DESC(?risk)
        """,
    )
    assert len(sparql_rows) >= 35
    assert any(r["thingId"] == "aluminium:furnace-01" for r in sparql_rows)

    gdb_server, gdb_url, received = _start_mock_graphdb_server()
    try:
        push_res = graph_conn.push_to_graphdb(
            enriched_ttl.read_text(encoding="utf-8"),
            gdb_url,
            named_graph_iri="http://industrial-twin.org/graphs/aluminium-plant-01",
        )
        assert push_res["status"] == 204
        assert len(received) == 1
        assert "aluminium-plant-01" in received[0]["path"]
        assert "dittoThingId" in received[0]["body"]
    finally:
        gdb_server.shutdown()


def test_stage5_runtime_shacl_gate2_accepts_valid_alerts_breach_and_rejects_corrupt(tmp_path: Path) -> None:
    _, bundle = _build_aluminium_stage3_and_stage4(tmp_path)
    furnace_spec = next(t for t in bundle["twins"] if t["name"] == "furnace_remelt_01")
    bin_spec = next(t for t in bundle["twins"] if t["name"] == "smart_bin_01")
    guard = RuntimeTelemetryGuard()

    # 1. Nominal valid reading -> accepted, zero alerts
    ok = guard.evaluate(
        {
            "thingId": "aluminium:furnace-01",
            "metric": "temperatureC",
            "value": 745.0,
            "unit": "degC",
            "timestamp": "2026-12-02T10:00:00Z",
            "qualityFlag": "valid",
            "mqttTopic": "aluminium/foundry/remelting/furnace-01/temp",
        },
        twin_spec=furnace_spec,
    )
    assert ok.accepted is True
    assert ok.shacl_conforms is True
    assert ok.rule_alerts == []

    # 2. Valid high reading (810 °C, above warning threshold 779 °C) -> accepted AND triggers thermal warning alert!
    hot = guard.evaluate(
        {
            "thingId": "aluminium:furnace-01",
            "metric": "temperatureC",
            "value": 810.0,
            "unit": "degC",
            "timestamp": "2026-12-02T10:05:00Z",
            "qualityFlag": "valid",
        },
        twin_spec=furnace_spec,
    )
    assert hot.accepted is True
    assert len(hot.rule_alerts) == 1
    assert hot.rule_alerts[0]["severity"] == "warning"

    # 3. Physically impossible negative load (-15 kg) -> REJECTED by Gate 2 plausibility check!
    neg_load = guard.evaluate(
        {
            "thingId": "aluminium:smartbin-01",
            "metric": "load",
            "value": -15.0,
            "timestamp": "2026-12-02T10:05:00Z",
            "qualityFlag": "valid",
        },
        twin_spec=bin_spec,
    )
    assert neg_load.accepted is False
    assert neg_load.plausibility_ok is False

    # 4. Malformed Ditto Thing ID + wildcard MQTT topic -> REJECTED by pySHACL Gate 2!
    bad_shacl = guard.evaluate(
        {
            "thingId": "invalid_no_colon",
            "metric": "load",
            "value": 100.0,
            "timestamp": "not-an-iso-timestamp",
            "qualityFlag": "unknown_flag",
            "mqttTopic": "aluminium/+/bad/#",
        },
        twin_spec=bin_spec,
    )
    assert bad_shacl.accepted is False
    assert bad_shacl.shacl_conforms is False
    assert len(bad_shacl.shacl_violations) >= 3


def test_fastapi_stage5_persist_query_ditto_preview_and_gate2(tmp_path: Path) -> None:
    if not check_java_runtime().available:
        pytest.skip("Java runtime unavailable")

    client = TestClient(create_app(sqlite_path=tmp_path / "api_twins.sqlite3"))

    # One-shot Stage 3 + Stage 4 + Stage 5 (SQL + enriched .ttl)
    xlsx_bytes = (SAMPLES_DIR / "aluminium_plant.xlsx").read_bytes()
    r_sim = client.post(
        "/api/domains/aluminium/simulate/upload",
        files={"file": ("aluminium_plant.xlsx", xlsx_bytes, "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")},
        data={
            "reasoner": "pellet",
            "output_stem": "api_s5_al",
            "sim_steps": "4",
            "persist_sql": "true",
            "save_enriched_ttl": "true",
        },
    )
    assert r_sim.status_code == 200, r_sim.text
    body = r_sim.json()
    assert body["stage5"]["sql"]["twins_upserted"] == len(body["stage4"]["dittoPayloads"])
    assert Path(body["stage5"]["graph"]["ttl_path"]).is_file()

    # Query SQL catalog for critical assets
    r_crit = client.get("/api/connectors/sql/twins?industry=aluminium&criticality_tier=critical")
    assert r_crit.status_code == 200
    assert any(t["thing_id"] == "aluminium:furnace-01" for t in r_crit.json()["twins"])

    # Ditto dry-run preview
    r_prev = client.post("/api/connectors/ditto/preview", json=body["stage4"])
    assert r_prev.status_code == 200
    assert r_prev.json()["preview"] is True
    assert r_prev.json()["plan"]["create_count"] >= 35

    # Runtime SHACL Gate 2 endpoint (valid alert + persist to SQL)
    r_gate_ok = client.post(
        "/api/connectors/runtime/validate-telemetry?persist_if_valid=true",
        json={
            "thingId": "aluminium:smartbin-01",
            "metric": "load",
            "value": 410.0,
            "unit": "kg",
            "timestamp": "2026-12-02T12:00:00Z",
            "qualityFlag": "valid",
        },
    )
    assert r_gate_ok.status_code == 200
    g_ok = r_gate_ok.json()
    assert g_ok["accepted"] is True
    assert len(g_ok["rule_alerts"]) == 1
    assert g_ok["persisted_row_id"] >= 1

    # Verify telemetry reading was stored in SQL
    r_tel = client.get("/api/connectors/sql/telemetry?thing_id=aluminium:smartbin-01&metric=load")
    assert r_tel.status_code == 200
    assert r_tel.json()["count"] >= 5

    # Runtime SHACL Gate 2 rejects corrupt sensor reading without persisting
    r_gate_bad = client.post(
        "/api/connectors/runtime/validate-telemetry?persist_if_valid=true",
        json={
            "thingId": "aluminium:furnace-01",
            "metric": "temperatureC",
            "value": -999.0,
            "timestamp": "2026-12-02T12:01:00Z",
            "qualityFlag": "valid",
        },
    )
    assert r_gate_bad.status_code == 200
    assert r_gate_bad.json()["accepted"] is False
    assert "persisted_row_id" not in r_gate_bad.json()
