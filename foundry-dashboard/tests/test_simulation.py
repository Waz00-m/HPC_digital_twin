import copy

import pytest

from scene import FACILITY_PROFILES
from simulation import simulate_network


def node(kind, node_id, cell, name=None, **properties):
    defaults = {key: value for key, value in FACILITY_PROFILES[kind].items()
                if key not in {"label", "description"}}
    defaults.update(properties)
    return {"id": node_id, "name": name or node_id, "type": kind,
            "position": {"cellX": cell, "cellY": 2},
            "properties": defaults}


def scene(nodes, edges=(), assumptions=None):
    return {"schemaVersion": 3,
            "layout": {"gridPitch": 36, "gridZoom": 8, "nodes": nodes, "edges": list(edges)},
            "assumptions": assumptions or {}}


def edge(source, target, *, edge_id="edge-1", capacity=25, distance=10):
    return {"id": edge_id, "fromNodeId": source, "fromPortId": "scrap-output",
            "toNodeId": target, "toPortId": "scrap-input", "capacity_tpd": capacity,
            "distance_km": distance, "distance_basis": "test assumption"}


def test_connected_scrap_flow_is_finite_and_reconciles():
    yard = node("scrapyard", "yard", 0, opening_stock_t=2, arrivals_t=20,
                sorting_yield_pct=90, storage_capacity_t=100, dispatch_capacity_tpd=40)
    foundry = node("foundry", "foundry", 1, capacity_tpd=10, utilisation=100,
                   workers=10, skilled_share=40, yield_pct=90)
    result = simulate_network(scene([yard, foundry], [edge("yard", "foundry", capacity=8, distance=10)],
                                    {"wage": 500, "skilled_wage": 1000, "haul_rate": 4,
                                     "distance_factor": 1.25, "power_rate": 8,
                                     "collection_rate": 500}))

    yard_result, foundry_result = result["nodes"]
    assert yard_result["dispatched_tonnes"] == 8
    assert yard_result["stock_tonnes"] == 12
    assert foundry_result["input_tonnes"] == 8
    assert foundry_result["output_tonnes"] == 7.2
    assert foundry_result["process_loss_tonnes"] == 0.8
    assert result["mass_balance"]["yard_opening_plus_accepted_sorted_arrivals_t"] == 20
    assert result["mass_balance"]["yard_dispatched_plus_closing_t"] == 20
    salary = next(row for row in result["ledger"] if row["node_id"] == "foundry" and row["stage"] == "Workforce salaries")
    assert salary["cost_rupees"] == 7000
    transport = next(row for row in result["ledger"] if row["stage"].startswith("Transport"))
    assert transport["cost_rupees"] == 400
    assert result["total_rupees"] == sum(row["cost_rupees"] for row in result["ledger"])


def test_finite_yard_handling_storage_and_stock_balance():
    yard = node("scrapyard", "yard", 0, opening_stock_t=2, arrivals_t=30,
                handling_capacity_tpd=10, sorting_yield_pct=80, storage_capacity_t=4,
                dispatch_capacity_tpd=0)
    result = simulate_network(scene([yard]))
    balance = result["yard_balances"][0]
    assert balance["uncollected_t"] == 20
    assert balance["sorting_loss_t"] == 2
    assert balance["storage_overflow_t"] == 6
    assert balance["closing_stock_t"] == 4
    assert balance["dispatched_t"] == 0
    assert result["mass_balance"]["yard_opening_plus_accepted_sorted_arrivals_t"] == 4
    assert result["mass_balance"]["yard_dispatched_plus_closing_t"] == 4
    assert result["warnings"]


def test_scrap_acquisition_is_separate_from_collection_and_counted_once():
    yard = node("scrapyard", "yard", 0, arrivals_t=10, sorting_yield_pct=100,
                purchase_rate=800, handling_capacity_tpd=10)
    result = simulate_network(scene([yard]))
    purchase = next(row for row in result["ledger"] if row["stage"] == "Scrap procurement")
    collection = next(row for row in result["ledger"] if row["stage"] == "Scrap collection and loading")
    assert purchase["cost_rupees"] == 8000
    assert collection["cost_rupees"] == 5000
    assert result["total_rupees"] == sum(row["cost_rupees"] for row in result["ledger"])


def test_reported_and_derived_provenance_survives_into_the_run_result():
    yard = node("scrapyard", "yard", 0, arrivals_t=0)
    foundry = node("foundry", "foundry", 1)
    yard["provenance"] = {"properties": {"arrivals_t": {
        "class": "scenario_assumption", "basis": "Entered for this scenario", "source_ids": []}}}
    connection = edge("yard", "foundry")
    connection["provenance"] = {
        "capacity_tpd": {"class": "illustrative_default", "basis": "Example route capacity", "source_ids": []},
        "distance_km": {"class": "derived_value", "basis": "Straight-line map-pin separation", "source_ids": []},
    }
    scenario_input = scene([yard, foundry], [connection])
    scenario_input["provenance"] = {"assumptions": {"haul_rate": {
        "class": "scenario_assumption", "basis": "Entered by the operator", "source_ids": []}}}

    provenance = simulate_network(scenario_input)["provenance"]
    assert provenance["nodes"]["yard"]["arrivals_t"]["class"] == "scenario_assumption"
    assert provenance["edges"]["edge-1"]["distance_km"]["class"] == "derived_value"
    assert provenance["assumptions"]["haul_rate"]["basis"] == "Entered by the operator"


def test_yards_do_not_create_stock_and_idle_sites_still_pay_people_and_overhead():
    yard = node("scrapyard", "yard", 0, arrivals_t=0, opening_stock_t=0)
    foundry = node("foundry", "foundry", 1, workers=10, skilled_share=40, rent=4500)
    result = simulate_network(scene([yard, foundry], assumptions={"wage": 500, "skilled_wage": 1000}))
    foundry_result = next(row for row in result["nodes"] if row["id"] == "foundry")
    assert foundry_result["input_tonnes"] == 0
    assert foundry_result["output_tonnes"] == 0
    assert foundry_result["cost_per_output_tonne"] is None
    salary = next(row for row in result["ledger"] if row["node_id"] == "foundry" and row["stage"] == "Workforce salaries")
    assert salary["cost_rupees"] == 7000
    assert foundry_result["cost_rupees"] == 11500


def test_unlimited_scrapyards_and_more_than_50_total_nodes_are_supported():
    yards = [node("scrapyard", f"yard-{i}", i) for i in range(75)]
    foundries = [node("foundry", f"foundry-{i}", 100+i) for i in range(50)]
    result = simulate_network(scene(yards + foundries))
    assert len(result["nodes"]) == 125


def test_50_foundries_are_allowed_and_51_are_rejected():
    foundries = [node("foundry", f"foundry-{i}", i) for i in range(50)]
    assert len(simulate_network(scene(foundries))["nodes"]) == 50
    foundries.append(node("foundry", "foundry-50", 50))
    with pytest.raises(ValueError, match="50 aluminium foundries"):
        simulate_network(scene(foundries))


def test_only_scrapyard_output_can_feed_foundry_input():
    yard = node("scrapyard", "yard", 0)
    foundry = node("foundry", "foundry", 1)
    wrong = edge("foundry", "yard")
    with pytest.raises(ValueError, match="scrapyard output"):
        simulate_network(scene([yard, foundry], [wrong]))


@pytest.mark.parametrize("change", [
    lambda nodes: nodes.append(node("foundry", "yard", 1)),
    lambda nodes: nodes.append({**copy.deepcopy(nodes[0]), "position": {"cellX": 0, "cellY": 2}}),
    lambda nodes: nodes.append({"id":"ore","name":"ore","type":"ore","position":{"cellX":1,"cellY":2},"properties":{}}),
    lambda nodes: nodes[0]["properties"].update(grade="bauxite"),
    lambda nodes: nodes[0]["properties"].update(arrivals_t=float("nan")),
])
def test_invalid_node_type_cell_and_material_assumptions_are_rejected(change):
    nodes = [node("scrapyard", "yard", 0)]
    change(nodes)
    with pytest.raises(ValueError):
        simulate_network(scene(nodes))


def test_dangling_duplicate_self_and_wrong_port_edges_are_rejected():
    yard, foundry = node("scrapyard", "yard", 0), node("foundry", "foundry", 1)
    cases = [edge("yard", "missing"), edge("yard", "yard"),
             {**edge("yard", "foundry"), "fromPortId": "input"},
             [edge("yard", "foundry"), edge("yard", "foundry", edge_id="edge-2")]]
    for edges in cases:
        with pytest.raises(ValueError):
            simulate_network(scene([yard, foundry], edges if isinstance(edges, list) else [edges]))


def test_grade_mismatch_stops_flow_but_preserves_idle_costs():
    yard = node("scrapyard", "yard", 0, arrivals_t=10, sorting_yield_pct=100, grade="mixed")
    foundry = node("foundry", "foundry", 1, accepted_grades=["clean"])
    result = simulate_network(scene([yard, foundry], [edge("yard", "foundry")]))
    assert result["nodes"][1]["input_tonnes"] == 0
    assert result["yard_balances"][0]["closing_stock_t"] == 10
    assert any("not accepted" in warning for warning in result["warnings"])
    assert result["nodes"][1]["cost_rupees"] > 0


def test_scene_without_geography_is_deterministic():
    yard=node("scrapyard","yard",0,arrivals_t=20)
    foundry=node("foundry","foundry",1)
    source=scene([yard,foundry],[edge("yard","foundry")])
    first=simulate_network(source)
    second=simulate_network(source)
    assert first==second
    assert "connections" not in first  # Geometry is not a simulator dependency.
