import json
from pathlib import Path

from map_view import inside_india, make_deck
from model import load_catalogue

ROOT = Path(__file__).resolve().parents[1]


def test_map_is_local_and_heatmap_preserves_the_same_source_weights():
    boundary = json.loads((ROOT / "data" / "india.geojson").read_text())
    records = load_catalogue(ROOT / "data" / "published-records.json")[1]
    data = json.loads(make_deck(boundary, records, view="Heatmap").to_json())
    assert data.get("mapStyle") is None
    assert data.get("mapProvider") is None
    heat = next(layer for layer in data["layers"] if layer["id"] == "reported-generation-heat")
    assert sorted(point["weight"] for point in heat["data"]) == sorted(r.quantity_tonnes for r in records)
    assert not any("http" in str(layer.get("data", "")) for layer in data["layers"])


def test_coordinate_placement_and_empty_map():
    boundary = json.loads((ROOT / "data" / "india.geojson").read_text())
    assert inside_india(boundary, 21.1458, 79.0882)
    assert not inside_india(boundary, 0, 0)
    assert not inside_india(boundary, 20, 70)  # Arabian Sea within the bounding box.
    data = json.loads(make_deck(boundary, [], view="Heatmap").to_json())
    assert any(layer["id"] == "india-boundary" for layer in data["layers"])
    assert not any(layer["id"] == "reported-generation-heat" for layer in data["layers"])
