from dataclasses import replace
from pathlib import Path
import copy

import pytest

from model import comparable_total, haversine_km, load_catalogue, select_records, transport_estimate, validate_record

ROOT = Path(__file__).resolve().parents[1]


@pytest.fixture
def records():
    return load_catalogue(ROOT / "data" / "published-records.json")[1]


def test_distance_identity_symmetry_and_known_scale():
    assert haversine_km(21, 79, 21, 79) == 0
    assert haversine_km(0, 0, 0, 1) == pytest.approx(111.195, abs=0.01)
    assert haversine_km(12.97, 77.59, 21.14, 79.08) == pytest.approx(haversine_km(21.14, 79.08, 12.97, 77.59))
    with pytest.raises(ValueError):
        haversine_km(100, 0, 0, 0)


def test_nearer_foundry_reduces_same_shipment_cost(records):
    source = records[0]
    near = transport_estimate(source, source.latitude, source.longitude, 100, 4, 1.25, 500)
    far = transport_estimate(source, 12.9716, 77.5946, 100, 4, 1.25, 500)
    assert near["haulage_rupees"] == 0
    assert near["collection_rupees"] == 50_000
    assert far["total_rupees"] > near["total_rupees"]
    assert far["modelled_distance_km"] == pytest.approx(far["straight_line_km"] * 1.25)
    assert source.quantity_tonnes == records[0].quantity_tonnes  # Scenario never changes published facts.


def test_transport_rejects_invalid_assumptions(records):
    for shipment, rate, factor in [(-1, 4, 1.25), (100, float("nan"), 1.25), (100, 4, 0.8)]:
        with pytest.raises(ValueError):
            transport_estimate(records[0], 21, 79, shipment, rate, factor, 500)


def test_mixed_reporting_periods_are_not_summed(records):
    first = records[0]
    other_year = replace(first, id="earlier", financial_year="2024-25")
    assert comparable_total([first, other_year]) is None
    other_material = replace(first, id="different-material", material="aluminium_scrap")
    assert comparable_total([first, other_material]) is None
    assert comparable_total([first]) == first.quantity_tonnes
    assert comparable_total([]) is None


def test_latest_is_per_facility_and_material(records):
    first = records[0]
    earlier = replace(first, id="earlier", financial_year="2024-25")
    other_stream = replace(first, id="other-stream", material="aluminium_scrap")
    selected = select_records([earlier, first, other_stream])
    assert {r.id for r in selected} == {first.id, other_stream.id}
    assert select_records([earlier, first], period="2024-25") == (earlier,)


def test_empty_filter_is_unknown_coverage_not_generated_zero(records):
    assert select_records(records, search="no-source-for-this-place-123") == ()
    assert comparable_total(select_records(records, search="no-source-for-this-place-123")) is None


def test_only_source_backed_annual_generation_enters_layer(records):
    raw = copy.deepcopy(records[0].__dict__)
    raw["metric"] = "permitted_capacity"
    with pytest.raises(ValueError, match="annual generation"):
        validate_record(raw)
    raw["metric"] = "annual_generation"
    raw["source"].pop("page")
    with pytest.raises(ValueError, match="page"):
        validate_record(raw)


def test_curated_records_have_source_hashes_and_explicit_coordinate_precision(records):
    assert len({r.facility_id for r in records}) >= 5
    for record in records:
        assert len(record.source["sha256"]) == 64
        assert record.coordinate_precision
        assert record.availability_note
        assert record.material_detail


def test_no_duplicates_can_double_count_generation(records, tmp_path):
    import json
    path = tmp_path / "bad.json"
    path.write_text(json.dumps({"records": [records[0].__dict__, records[0].__dict__]}))
    with pytest.raises(ValueError, match="Duplicate"):
        load_catalogue(path)
