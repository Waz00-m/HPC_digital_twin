import json
from pathlib import Path

import pytest

from bauxite import load_bauxite, route_sources, state_features
from model import load_catalogue

ROOT = Path(__file__).resolve().parents[1]


@pytest.fixture
def bauxite_data():
    return load_bauxite(ROOT / "data" / "bauxite-regions.json")


def test_bauxite_totals_reconcile_and_keep_associated_mines_separate(bauxite_data):
    data, sites = bauxite_data
    assert len(data["states"]) == 6
    assert sum(row["reporting_mines"] for row in data["states"]) == 160
    assert sum(row["associated_mines"] for row in data["states"]) == 8
    assert sum(row["production_tonnes"] for row in data["states"]) == 23_967_866
    assert data["national_reporting_mines"] == 160  # Does not add the associated eight.
    assert all(row["bauxite_production_tonnes"] is None or isinstance(row["bauxite_production_tonnes"], int)
               for row in data["districts"])
    assert any(row["production_source_value"] == "-" and row["bauxite_production_tonnes"] is None
               for row in data["districts"])
    assert len(sites) == 1
    assert sites[0].facility == "Panchpatmali Bauxite Mine"
    assert "not surveyed mine gate" in sites[0].coordinate_precision


def test_bauxite_invalid_reconciliation_is_rejected(tmp_path, bauxite_data):
    data, _ = bauxite_data
    changed = dict(data)
    changed["states"] = [dict(row) for row in data["states"]]
    changed["states"][0]["reporting_mines"] += 1
    path = tmp_path / "bad-bauxite.json"
    path.write_text(json.dumps(changed), encoding="utf-8")
    with pytest.raises(ValueError, match="do not reconcile"):
        load_bauxite(path)


def test_routes_select_only_compatible_published_sources(bauxite_data):
    _, sites = bauxite_data
    waste = load_catalogue(ROOT / "data" / "published-records.json")[1]
    assert len(route_sources("Ore-based", waste, sites)) == 1
    assert {row.id for row in route_sources("Scrap-based", waste, sites)} == {row.id for row in waste}
    assert len(route_sources("Integrated (ore + scrap)", waste, sites)) == len(waste) + 1


def test_only_published_state_polygons_receive_bauxite_values(bauxite_data):
    data, _ = bauxite_data
    boundaries = json.loads((ROOT / "data" / "india-states.geojson").read_text(encoding="utf-8"))
    result = state_features(boundaries, data)
    features = {row["properties"]["name"]: row["properties"] for row in result["features"]}
    assert "Reporting bauxite mines: 75" in features["Gujarat"]["tooltip"]
    assert "17,591,967 t" in features["Odisha"]["tooltip"]
    assert "Not listed" in features["Karnataka"]["tooltip"]
    assert "Reporting bauxite mines: 0" not in features["Karnataka"]["tooltip"]
