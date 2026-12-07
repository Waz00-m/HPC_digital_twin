import copy
import json
from pathlib import Path
import pytest
from scrap_context import load_scrap_context, context_table
from map_view import inside_india

ROOT = Path(__file__).resolve().parents[1]


def test_context_preserves_scope_period_and_missing_quantities():
    data = load_scrap_context(ROOT / "data/scrap-context.json")
    assert len(data["places"]) == 15
    assert len(data["regions"]) == 1
    rows = context_table(data)
    assert len(rows) == 18
    assert all(row["Period"] and row["Source"].startswith("https://") for row in rows)
    bengaluru = next(r for r in data["places"] if r["id"] == "bengaluru")
    assert {r["kind"] for r in bengaluru["evidence"]} == {"aluminium_recycling_cluster", "vehicle_scrapping"}
    assert all("quantity_tonnes" not in row for row in [*data["places"], *data["regions"]])
    assert "latitude" not in data["regions"][0]


def test_city_anchors_are_on_the_bundled_india_map():
    data = load_scrap_context(ROOT / "data/scrap-context.json")
    boundary = json.loads((ROOT / "data/india.geojson").read_text())
    assert all(inside_india(boundary, r["latitude"], r["longitude"]) for r in data["places"])
    # Disambiguates the Maharashtra cluster from the other Aurangabad in Bihar.
    aurangabad = next(r for r in data["places"] if r["id"] == "aurangabad")
    assert aurangabad["state"] == "Maharashtra" and aurangabad["geonames_id"] == 1278149


@pytest.mark.parametrize("invalid", ["quantity", "source", "regional_point", "duplicate"])
def test_inferred_quantities_and_broken_provenance_are_rejected(tmp_path, invalid):
    data = copy.deepcopy(load_scrap_context(ROOT / "data/scrap-context.json"))
    if invalid == "quantity": data["places"][0]["quantity_tonnes"] = 1000
    if invalid == "source": data["places"][0]["evidence"][0]["source_id"] = "unreviewed"
    if invalid == "regional_point": data["regions"][0]["latitude"] = 30
    if invalid == "duplicate": data["places"][1]["id"] = data["places"][0]["id"]
    path = tmp_path / "bad-context.json"
    path.write_text(json.dumps(data))
    with pytest.raises(ValueError): load_scrap_context(path)


def test_scrap_map_does_not_offer_ore_or_legacy_supply_origins():
    from app import world_data
    data = world_data()
    assert "bauxite" not in data and "mines" not in data
    assert "references" not in data
    assert set(data["profiles"]) == {"foundry", "scrapyard"}


def test_new_evidence_browser_search_and_unknown_coverage():
    from streamlit.testing.v1 import AppTest
    page = AppTest.from_file(str(ROOT / "scrap_evidence.py"), default_timeout=30).run()
    assert not page.exception
    page.text_input(key="scrap_evidence_search").set_value("Bengaluru").run()
    assert len(page.dataframe[0].value) == 2  # Two sources for one locality, not two facilities.
    page.text_input(key="scrap_evidence_search").set_value("unknown-place-test").run()
    assert not page.exception
    assert any("unknown" in item.value for item in page.info)
