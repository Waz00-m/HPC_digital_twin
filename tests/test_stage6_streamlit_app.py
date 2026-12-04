"""Stage 6 Tests: Unified 3-Screen Streamlit Digital Twin Suite."""

from __future__ import annotations

from pathlib import Path
import sys

import pytest
from streamlit.testing.v1 import AppTest

from industrial_twin_engine.config import PACKAGE_ROOT

STREAMLIT_DIR = PACKAGE_ROOT / "streamlit_app"
PAGES_DIR = STREAMLIT_DIR / "pages"


@pytest.fixture()
def isolated_sqlite(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    db_path = tmp_path / "test_streamlit_twins.sqlite3"
    monkeypatch.setenv("ITE_SQLITE_PATH", str(db_path))
    if str(STREAMLIT_DIR) not in sys.path:
        sys.path.insert(0, str(STREAMLIT_DIR))
    return db_path


def test_streamlit_pages_render_cleanly_on_empty_db(isolated_sqlite: Path) -> None:
    """All standalone Streamlit apps and the single-port router render cleanly on an empty DB."""
    for script_path in [
        STREAMLIT_DIR / "app.py",
        STREAMLIT_DIR / "views" / "overview.py",
        PAGES_DIR / "1_Onboarding_Studio.py",
        PAGES_DIR / "2_Telemetry_Simulator.py",
        PAGES_DIR / "3_Live_Operations_Dashboard.py",
    ]:
        at = AppTest.from_file(str(script_path), default_timeout=30)
        at.run()
        assert not at.exception, f"Exception in {script_path.name}: {at.exception}"


def test_onboarding_helpers_and_gate2_telemetry_flow(isolated_sqlite: Path) -> None:
    """Verify Aluminium sample + 5x2 Warehouse zero-hardcoding demo + Gate 2 accept/reject + SQL persistence."""
    import helpers

    # 1. Load Aluminium Foundry Sample (Stages 3 -> 4 -> 5)
    al_res = helpers.load_aluminium_sample(reasoner="pellet", sim_steps=4, persist_sql=True, persist_graph=True)
    assert al_res["stage3"]["ready_for_business_logic"] is True
    assert al_res["stage3"]["validation"]["conforms"] is True
    assert al_res["stage5"]["sql"]["twins_upserted"] >= 35

    # 2. Load Dynamic 5 Warehouses x 2 Bins Fleet (zero ontology/code changes!)
    wh_res = helpers.load_dynamic_warehouses_demo(
        num_warehouses=5,
        bins_per_warehouse=2,
        bin_capacity_kg=1500.0,
        alert_threshold_pct=85.0,
        reasoner="pellet",
        sim_steps=4,
        persist_sql=True,
        persist_graph=True,
    )
    assert wh_res["stage3"]["ready_for_business_logic"] is True
    assert wh_res["stage5"]["sql"]["twins_upserted"] >= 20

    # 3. Verify SQL catalog holds BOTH industries simultaneously
    overview = helpers.compute_dashboard_overview()
    assert "aluminium" in overview["summary"]["industries"]
    assert "smart_logistics" in overview["summary"]["industries"]
    assert overview["summary"]["total_twins"] >= 55

    # 4. Valid telemetry reading clears Gate 2 and writes to SQL
    valid_res = helpers.submit_telemetry_reading(
        thing_id="smart_logistics:wh01-bin-01",
        metric="load",
        value=720.0,
        unit="kg",
    )
    assert valid_res["decision"]["accepted"] is True
    assert valid_res["decision"]["shacl_conforms"] is True
    assert valid_res["persisted_row_id"] is not None

    # 5. Corrupt negative load reading is BLOCKED by Runtime SHACL Gate 2 and NEVER written to SQL
    corrupt_res = helpers.submit_telemetry_reading(
        thing_id="smart_logistics:wh01-bin-01",
        metric="load",
        value=-250.0,
        unit="kg",
    )
    assert corrupt_res["decision"]["accepted"] is False
    assert corrupt_res["persisted_row_id"] is None
    assert len(corrupt_res["decision"]["rejection_reasons"]) >= 1

    # 6. Verify all 4 standalone dashboard apps + router render cleanly WITH live SQL data populated!
    for script_path in [
        STREAMLIT_DIR / "app.py",
        STREAMLIT_DIR / "views" / "overview.py",
        PAGES_DIR / "1_Onboarding_Studio.py",
        PAGES_DIR / "2_Telemetry_Simulator.py",
        PAGES_DIR / "3_Live_Operations_Dashboard.py",
    ]:
        at = AppTest.from_file(str(script_path), default_timeout=30)
        at.run()
        assert not at.exception, f"Exception with populated DB in {script_path.name}: {at.exception}"


def test_docker_compose_includes_streamlit_ui() -> None:
    compose_text = (PACKAGE_ROOT / "docker" / "docker-compose.yml").read_text(encoding="utf-8")
    for expected in (
        "ite-ui:",
        "ite-ui-onboarding:",
        "ite-ui-telemetry:",
        "ite-ui-operations:",
        "streamlit_app/views/overview.py",
        "streamlit_app/pages/1_Onboarding_Studio.py",
        "streamlit_app/pages/2_Telemetry_Simulator.py",
        "streamlit_app/pages/3_Live_Operations_Dashboard.py",
        "8501",
        "8502",
        "8503",
        "8504",
    ):
        assert expected in compose_text


def test_push_ditto_mqtt_connection_idempotent_modify_and_create_fallback() -> None:
    """Verify push_ditto_mqtt_connection sends Basic Auth, strips metadata, and falls back from modify to create on 404."""
    from http.server import BaseHTTPRequestHandler, HTTPServer
    import json
    import threading

    from industrial_twin_engine.connectors import push_ditto_mqtt_connection

    received_commands: list[dict] = []
    connection_exists = {"flag": False}

    class MockDittoDevOpsHandler(BaseHTTPRequestHandler):
        def do_POST(self) -> None:
            length = int(self.headers.get("Content-Length", "0"))
            body = json.loads(self.rfile.read(length).decode("utf-8"))
            cmd = body.get("piggybackCommand", {})
            received_commands.append({"path": self.path, "auth": self.headers.get("Authorization"), "cmd": cmd})

            if cmd.get("type") == "connectivity.commands:modifyConnection" and not connection_exists["flag"]:
                resp = {"?": {"?": {"status": 404, "error": "connectivity:connection.notfound"}}}
                payload = json.dumps(resp).encode("utf-8")
                self.send_response(200)
                self.send_header("Content-Type", "application/json")
                self.send_header("Content-Length", str(len(payload)))
                self.end_headers()
                self.wfile.write(payload)
                return

            if cmd.get("type") == "connectivity.commands:createConnection":
                connection_exists["flag"] = True

            resp = {"?": {"?": {"status": 201 if cmd.get("type", "").endswith("createConnection") else 204}}}
            payload = json.dumps(resp).encode("utf-8")
            self.send_response(200)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(payload)))
            self.end_headers()
            self.wfile.write(payload)

        def log_message(self, format: str, *args: object) -> None:  # noqa: A002
            return

    server = HTTPServer(("127.0.0.1", 0), MockDittoDevOpsHandler)
    port = server.server_address[1]
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        sample_twins = [
            {"thing_id": "logistics:wh01-bin-01", "mqtt_topic": "logistics/wh01/bin01/load"},
            {"thing_id": "logistics:wh01-bin-02", "mqtt_topic": "logistics/wh01/bin02/load"},
        ]

        # 1st push: modify returns inner 404 -> auto-falls back to createConnection
        r1 = push_ditto_mqtt_connection(
            sample_twins,
            ditto_base_url=f"http://127.0.0.1:{port}",
            devops_username="devops",
            devops_password="secret",
            broker_uri="tcp://ite-mqtt:1883",
        )
        assert r1["success"] is True
        assert r1["action"] == "createConnection"
        assert r1["topic_count"] == 2
        assert "metadata" not in received_commands[-1]["cmd"]["connection"]
        assert received_commands[-1]["auth"].startswith("Basic ")

        # 2nd push: connection now exists -> succeeds on modifyConnection
        r2 = push_ditto_mqtt_connection(
            sample_twins,
            ditto_base_url=f"http://127.0.0.1:{port}",
            devops_username="devops",
            devops_password="secret",
            broker_uri="tcp://ite-mqtt:1883",
        )
        assert r2["success"] is True
        assert r2["action"] == "modifyConnection"
    finally:
        server.shutdown()
        server.server_close()


def test_export_live_runtime_snapshot_with_readings_ttl_and_owl(isolated_sqlite: Path, tmp_path: Path) -> None:
    """Verify GraphStoreConnector.export_live_snapshot stamps live SQL readings into valid .ttl and .owl graphs."""
    import helpers
    from rdflib import Graph, Namespace

    from industrial_twin_engine.config import CORE_NAMESPACE
    from industrial_twin_engine.connectors import GraphStoreConnector, SQLCatalogConnector

    IND = Namespace(CORE_NAMESPACE)

    helpers.load_dynamic_warehouses_demo(
        num_warehouses=2,
        bins_per_warehouse=1,
        bin_capacity_kg=1000.0,
        alert_threshold_pct=80.0,
        reasoner="pellet",
        sim_steps=2,
        persist_sql=True,
        persist_graph=False,
    )
    helpers.submit_telemetry_reading(
        thing_id="smart_logistics:wh01-bin-01",
        metric="load",
        value=885.5,
        unit="kg",
    )

    sql = SQLCatalogConnector(isolated_sqlite)
    ttl_out = tmp_path / "live_snapshot.ttl"
    owl_out = tmp_path / "live_snapshot.owl"
    report = GraphStoreConnector().export_live_snapshot(
        sql,
        ttl_out,
        output_owl_path=owl_out,
        include_readings=True,
    )

    assert report["twins_stamped"] >= 6
    assert report["readings_stamped"] >= 1
    assert ttl_out.is_file() and owl_out.is_file()

    # Re-parse both .ttl and .owl to verify live reading triples round-trip cleanly
    for path, fmt in [(ttl_out, "turtle"), (owl_out, "xml")]:
        g = Graph()
        g.parse(str(path), format=fmt)
        vals = [float(o) for _, _, o in g.triples((None, IND.lastNumericValue, None))]
        assert 885.5 in vals
        timestamps = list(g.triples((None, IND.lastReadingAt, None)))
        assert len(timestamps) >= 1


def test_re_onboarding_replaces_stale_twins_for_same_industry(isolated_sqlite: Path) -> None:
    """Re-onboarding smart_logistics from 4W x 4B -> 4W x 3B must remove stale bin-04 twins (no ghosts)."""
    import helpers

    helpers.load_dynamic_warehouses_demo(
        num_warehouses=4,
        bins_per_warehouse=4,
        reasoner="none",
        sim_steps=2,
        persist_sql=True,
        persist_graph=False,
    )
    ov1 = helpers.compute_dashboard_overview(industry="smart_logistics")
    bins1 = [t for t in ov1["twins"] if t["primary_category"] == "StorageUnit"]
    assert len(bins1) == 16

    # Now re-onboard as 4W x 3B -> must cleanly replace to 12 bins (no stale bin-04 left behind!)
    helpers.load_dynamic_warehouses_demo(
        num_warehouses=4,
        bins_per_warehouse=3,
        reasoner="none",
        sim_steps=2,
        persist_sql=True,
        persist_graph=False,
    )
    ov2 = helpers.compute_dashboard_overview(industry="smart_logistics")
    bins2 = [t for t in ov2["twins"] if t["primary_category"] == "StorageUnit"]
    assert len(bins2) == 12
    assert all("bin-04" not in b["thing_id"] for b in bins2)


def test_launcher_script_exists_and_has_valid_structure() -> None:
    launcher = PACKAGE_ROOT / "Start-IndustrialTwin.ps1"
    assert launcher.is_file()
    text = launcher.read_text(encoding="utf-8")
    assert "param(" in text
    assert "-Docker" in text or "$Docker" in text
    assert "$WithDitto" in text
    assert "streamlit_app\\app.py" in text
    assert "streamlit_app\\views\\overview.py" in text
    assert "streamlit_app\\pages\\1_Onboarding_Studio.py" in text
    assert "streamlit_app\\pages\\2_Telemetry_Simulator.py" in text
    assert "streamlit_app\\pages\\3_Live_Operations_Dashboard.py" in text


def test_telemetry_live_catalog_sync_and_refresh_flow(isolated_sqlite: Path) -> None:
    """Telemetry detects onboarding changes (2x4 -> 5x5 -> uploaded xlsx -> clear) and exposes Auto-refresh + Refresh."""
    import helpers

    sql = helpers.get_sql_connector()

    # 1. Empty DB: Telemetry still renders Auto-refresh + Refresh controls cleanly
    empty_state = sql.get_catalog_state()
    assert empty_state["twin_count"] == 0
    assert empty_state["industries"] == []

    at_empty = AppTest.from_file(str(PAGES_DIR / "2_Telemetry_Simulator.py"), default_timeout=30)
    at_empty.run()
    assert not at_empty.exception, f"Empty Telemetry error: {at_empty.exception}"
    assert any(b.label == "Refresh" for b in at_empty.button)
    assert any(sb.label == "Auto-refresh" for sb in at_empty.selectbox)

    # 2. Onboard 2x4 warehouse fleet -> catalog state changes and source summary reflects 2 x 4
    helpers.load_dynamic_warehouses_demo(
        num_warehouses=2,
        bins_per_warehouse=4,
        reasoner="none",
        sim_steps=2,
        persist_sql=True,
        persist_graph=False,
    )
    state_2x4 = sql.get_catalog_state()
    assert state_2x4 != empty_state
    assert state_2x4["twin_count"] > 0

    ov_2x4 = helpers.compute_dashboard_overview(sql)
    sources_2x4 = helpers.summarize_onboarded_sources(ov_2x4)
    assert len(sources_2x4) == 1
    assert sources_2x4[0]["industry"] == "smart_logistics"
    assert "2 × 4" in sources_2x4[0]["source"]

    # Recording live telemetry must NOT perturb catalog_state (so sliders aren't disrupted mid-edit)
    helpers.submit_telemetry_reading(
        thing_id="smart_logistics:wh01-bin-01",
        metric="load",
        value=640.0,
        unit="kg",
    )
    assert sql.get_catalog_state() == state_2x4

    # 3. Single-industry DB (2x4 only): Industry dropdown is hidden (no redundant filter) and 8 bins render
    at = AppTest.from_file(str(PAGES_DIR / "2_Telemetry_Simulator.py"), default_timeout=30)
    at.run()
    assert not at.exception, f"Populated Telemetry error: {at.exception}"
    assert any(b.label == "Refresh" for b in at.button)
    assert any(sb.label == "Auto-refresh" for sb in at.selectbox)
    assert not any(sb.label == "Industry" for sb in at.selectbox)
    assert not any(ni.label == "Max cards" for ni in at.number_input)
    assert len(at.slider) == 8
    rendered_md = "\n".join(m.value for m in at.markdown)
    assert "2 × 4 warehouse fleet" in rendered_md

    # Onboard 5x5 warehouse fleet externally with replace_all=True (default UI behavior) -> cleanly replaces catalog
    helpers.load_dynamic_warehouses_demo(
        num_warehouses=5,
        bins_per_warehouse=5,
        reasoner="none",
        sim_steps=2,
        persist_sql=True,
        persist_graph=False,
        replace_all=True,
    )
    state_5x5 = sql.get_catalog_state()
    assert state_5x5 != state_2x4

    refresh_btn = next(b for b in at.button if b.label == "Refresh")
    refresh_btn.click().run()
    assert not at.exception, f"After 5x5 Refresh error: {at.exception}"
    # All 25 bins of 5x5 render without any Max cards cutoff, still no Industry dropdown
    assert not any(sb.label == "Industry" for sb in at.selectbox)
    assert len(at.slider) == 25
    assert "5 × 5 warehouse fleet" in "\n".join(m.value for m in at.markdown)

    # Filtering by Unit / Warehouse = "Warehouse 03" narrows cards to ONLY Warehouse 03's 5 bins
    unit_sb = next(sb for sb in at.selectbox if sb.label == "Unit / Warehouse")
    assert "Warehouse 03" in unit_sb.options
    unit_sb.select("Warehouse 03").run()
    assert not at.exception, f"Warehouse filter error: {at.exception}"
    assert len(at.slider) == 5
    wh3_md = "\n".join(m.value for m in at.markdown)
    assert "Warehouse 03 Bin 01" in wh3_md
    assert "Warehouse 03 Bin 05" in wh3_md
    assert "Warehouse 01 Bin 01" not in wh3_md

    # Onboard uploaded Excel file WITH replace_all=True -> replaces 5x5 warehouses completely (no leftover bins!)
    sample_xlsx = (PACKAGE_ROOT / "samples" / "aluminium_foundry" / "aluminium_plant.xlsx").read_bytes()
    helpers.run_full_onboarding_from_bytes(
        domain="aluminium",
        file_bytes=sample_xlsx,
        filename="custom_foundry_upload.xlsx",
        reasoner="none",
        sim_steps=2,
        persist_sql=True,
        persist_graph=False,
        replace_all=True,
    )
    state_after_upload = sql.get_catalog_state()
    assert state_after_upload != state_5x5
    assert [ind for ind, _ in state_after_upload["industries"]] == ["aluminium"]

    refresh_btn = next(b for b in at.button if b.label == "Refresh")
    refresh_btn.click().run()
    assert not at.exception, f"After upload Refresh error: {at.exception}"
    upload_md = "\n".join(m.value for m in at.markdown)
    assert "custom_foundry_upload.xlsx" in upload_md
    assert "Warehouse 01 Bin 01" not in upload_md
    assert not any(sb.label == "Industry" for sb in at.selectbox)

    # Section / Zone filter works for Aluminium (e.g. Foundry)
    sec_sb = next(sb for sb in at.selectbox if sb.label == "Section / Zone")
    assert "Foundry" in sec_sb.options
    sec_sb.select("Foundry").run()
    assert not at.exception, f"Foundry section filter error: {at.exception}"
    foundry_md = "\n".join(m.value for m in at.markdown)
    assert "ReMelt Furnace 01" in foundry_md
    assert "Cold Rolling Mill 01" not in foundry_md

    # Opt-in multi-industry mode (replace_all=False): Industry dropdown appears and focuses latest onboarded industry
    helpers.load_dynamic_warehouses_demo(
        num_warehouses=2,
        bins_per_warehouse=2,
        reasoner="none",
        sim_steps=2,
        persist_sql=True,
        persist_graph=False,
        replace_all=False,
    )
    refresh_btn = next(b for b in at.button if b.label == "Refresh")
    refresh_btn.click().run()
    assert not at.exception
    ind_sb = next(sb for sb in at.selectbox if sb.label == "Industry")
    assert ind_sb.value == "smart_logistics"
    assert len(at.slider) == 4

    # 4. Operations dashboard Unit / Warehouse filter isolates a single warehouse cleanly
    at_ops = AppTest.from_file(str(PAGES_DIR / "3_Live_Operations_Dashboard.py"), default_timeout=30)
    at_ops.run()
    assert not at_ops.exception, f"Operations error: {at_ops.exception}"
    ops_unit = next(sb for sb in at_ops.selectbox if sb.label == "Unit / Warehouse")
    assert "Warehouse 02" in ops_unit.options
    ops_unit.select("Warehouse 02").run()
    assert not at_ops.exception, f"Operations Warehouse filter error: {at_ops.exception}"
    ops_md = "\n".join(m.value for m in at_ops.markdown)
    assert "Warehouse 02 Bin 01" in ops_md
    assert "Warehouse 01 Bin 01" not in ops_md

    # 5. Clearing catalog flips catalog_state back to empty
    sql.clear_all()
    assert sql.get_catalog_state()["twin_count"] == 0

