"""Deterministic, finite one-day scrap-network simulation."""
from __future__ import annotations

import math

from scene import number, validate_scenario

def _salary(node, assumptions):
    workers = int(number(node.get("workers"), "Workers", 0, 100_000))
    skilled_share = number(node.get("skilled_share"), "Skilled share", 0, 100) / 100
    skilled = round(workers * skilled_share)
    salary = (workers - skilled) * assumptions["wage"] + skilled * assumptions["skilled_wage"]
    return workers, skilled, salary


def simulate_network(scenario):
    """Calculate finite inventories, process output, wages and edge transport."""
    scene = validate_scenario(scenario)
    nodes, edges, assumptions = scene["nodes"], scene["edges"], scene["assumptions"]
    ledger = []
    costs = {node_id: 0.0 for node_id in nodes}
    state = {}
    warnings = []
    edge_flows = []

    def event(node_id, stage, cost, detail, *, edge_id=None):
        cost = round(float(cost), 2)
        ledger.append({"node_id": node_id, "node_name": nodes[node_id]["name"],
                      "stage": stage, "cost_rupees": cost, "detail": detail,
                      **({"edge_id": edge_id} if edge_id else {})})
        costs[node_id] += cost

    # Yards introduce only user-entered, finite scenario arrivals and opening stock.
    for node_id, node in nodes.items():
        p = node["properties"]
        workers, skilled, salary = _salary(p, assumptions)
        common = {"workers": workers, "skilled_workers": skilled, "salary": salary,
                  "input_tonnes": 0.0, "output_tonnes": None, "handled_tonnes": None}
        if node["type"] == "scrapyard":
            available = p["arrivals_t"]
            collected = min(available, p["handling_capacity_tpd"])
            uncollected = available - collected
            sorted_t = collected * p["sorting_yield_pct"] / 100
            sorting_loss = collected - sorted_t
            opening = p["opening_stock_t"]
            storage_room = max(0.0, p["storage_capacity_t"] - opening)
            accepted = min(sorted_t, storage_room)
            overflow = sorted_t - accepted
            state[node_id] = {"opening": opening, "available": available, "collected": collected,
                              "uncollected": uncollected, "sorting_loss": sorting_loss,
                              "overflow": overflow, "stock": opening + accepted,
                              "dispatch_remaining": p["dispatch_capacity_tpd"], **common}
            event(node_id, "Scrap collection and loading", collected * assumptions["collection_rate"],
                  f"{collected:,.2f} t collected from {available:,.2f} t assumed local availability; {uncollected:,.2f} t exceeds handling capacity. User scenario assumption.")
            event(node_id, "Scrap procurement", collected * p["purchase_rate"],
                  f"{collected:,.2f} t acquired at ₹{p['purchase_rate']:,.2f}/raw t. Zero means no vendor payment is assumed; collection/loading is charged separately.")
            event(node_id, "Sorting and handling", collected * p["process_rate"],
                  f"{collected:,.2f} t handled at ₹{p['process_rate']:,.2f}/t; {sorting_loss:,.2f} t sorting loss, {overflow:,.2f} t storage overflow.")
            event(node_id, "Energy", collected * p["energy_kwh_t"] * assumptions["power_rate"],
                  f"{collected * p['energy_kwh_t']:,.0f} kWh × ₹{assumptions['power_rate']:,.2f}/kWh.")
            event(node_id, "Workforce salaries", salary,
                  f"{workers-skilled} general × ₹{assumptions['wage']:,.2f} + {skilled} skilled × ₹{assumptions['skilled_wage']:,.2f} per worker-day; paid for the full day.")
            event(node_id, "Land / facility overhead", p["rent"], "Illustrative daily overhead; excludes capital expenditure.")
            if uncollected or overflow:
                warnings.append(f"{node['name']}: some available scrap was uncollected or could not fit in storage.")
        else:
            state[node_id] = {"remaining_capacity": p["capacity_tpd"] * p["utilisation"] / 100,
                              "input": 0.0, **common}

    # Stable input order makes the same saved scene produce the same result.
    for edge in edges:
        yard = nodes[edge["fromNodeId"]]
        foundry = nodes[edge["toNodeId"]]
        yard_state, foundry_state = state[yard["id"]], state[foundry["id"]]
        yard_p, foundry_p = yard["properties"], foundry["properties"]
        if yard_p["grade"] not in foundry_p["accepted_grades"]:
            warnings.append(f"{yard['name']} → {foundry['name']}: {yard_p['grade']} scrap is not accepted by this foundry.")
            continue
        shipment = min(yard_state["stock"], yard_state["dispatch_remaining"], edge["capacity_tpd"], foundry_state["remaining_capacity"])
        if shipment <= 0:
            continue
        yard_state["stock"] -= shipment
        yard_state["dispatch_remaining"] -= shipment
        foundry_state["remaining_capacity"] -= shipment
        foundry_state["input"] += shipment
        distance = edge["distance_km"] * assumptions["distance_factor"]
        transport = shipment * distance * assumptions["haul_rate"]
        event(yard["id"], f"Transport to {foundry['name']}", transport,
              f"{shipment:,.2f} t × {distance:,.2f} adjusted km × ₹{assumptions['haul_rate']:,.2f}/t-km; {edge['distance_basis']}.",
              edge_id=edge["id"])
        edge_flows.append({"edge_id": edge["id"], "scrapyard_id": yard["id"],
                           "foundry_id": foundry["id"], "grade": yard_p["grade"],
                           "tonnes": round(shipment, 4), "adjusted_distance_km": round(distance, 2),
                           "transport_cost_rupees": round(transport, 2)})

    summaries = []
    yard_balances = []
    for node_id, node in nodes.items():
        p, current = node["properties"], state[node_id]
        if node["type"] == "scrapyard":
            dispatched = current["opening"] + current["collected"] - current["sorting_loss"] - current["overflow"] - current["stock"]
            # Algebraically this is the shipped quantity. Keep rounding at display only.
            yard_balances.append({
                "node_id": node_id, "opening_stock_t": current["opening"],
                "available_arrivals_t": current["available"], "collected_t": current["collected"],
                "uncollected_t": current["uncollected"], "sorting_loss_t": current["sorting_loss"],
                "storage_overflow_t": current["overflow"], "dispatched_t": dispatched,
                "closing_stock_t": current["stock"], "grade": p["grade"],
            })
            summary = {"id": node_id, "name": node["name"], "type": node["type"],
                       "cost_rupees": round(costs[node_id], 2), "input_tonnes": 0.0,
                       "output_tonnes": None, "handled_tonnes": current["collected"],
                       "workers": current["workers"], "skilled_workers": current["skilled_workers"],
                       "stock_tonnes": round(current["stock"], 4), "dispatched_tonnes": round(dispatched, 4),
                       "cost_per_output_tonne": None}
        else:
            input_t = current["input"]
            output = input_t * p["yield_pct"] / 100
            process_loss = input_t - output
            event(node_id, "Scrap preparation, remelting and casting", input_t * p["process_rate"],
                  f"{input_t:,.2f} t compatible scrap processed at ₹{p['process_rate']:,.2f}/t.")
            event(node_id, "Energy", input_t * p["energy_kwh_t"] * assumptions["power_rate"],
                  f"{input_t * p['energy_kwh_t']:,.0f} kWh × ₹{assumptions['power_rate']:,.2f}/kWh.")
            event(node_id, "Workforce salaries", current["salary"],
                  f"{current['workers']-current['skilled_workers']} general × ₹{assumptions['wage']:,.2f} + {current['skilled_workers']} skilled × ₹{assumptions['skilled_wage']:,.2f} per worker-day; paid for the full day.")
            event(node_id, "Land / facility overhead", p["rent"], "Illustrative daily overhead; excludes capital expenditure.")
            if input_t == 0:
                warnings.append(f"{node['name']}: no compatible scrap reached this foundry; it still incurs wages and overhead.")
            summary = {"id": node_id, "name": node["name"], "type": node["type"],
                       "cost_rupees": round(costs[node_id], 2), "input_tonnes": round(input_t, 4),
                       "output_tonnes": round(output, 4), "handled_tonnes": None,
                       "workers": current["workers"], "skilled_workers": current["skilled_workers"],
                       "process_loss_tonnes": round(process_loss, 4),
                       "cost_per_output_tonne": round(costs[node_id] / output, 2) if output else None}
        summaries.append(summary)

    total = round(sum(row["cost_rupees"] for row in summaries), 2)
    ledger_total = round(sum(row["cost_rupees"] for row in ledger), 2)
    assert math.isclose(total, ledger_total, abs_tol=0.01)
    yard_dispatched = sum(row["dispatched_t"] for row in yard_balances)
    foundry_input = sum(row["input_tonnes"] for row in summaries if row["type"] == "foundry")
    assert math.isclose(yard_dispatched, foundry_input, abs_tol=0.01)
    for balance in yard_balances:
        accepted_inflow = (balance["opening_stock_t"] + balance["available_arrivals_t"]
                           - balance["uncollected_t"] - balance["sorting_loss_t"]
                           - balance["storage_overflow_t"])
        assert math.isclose(accepted_inflow, balance["dispatched_t"] + balance["closing_stock_t"], abs_tol=0.01)
    for node in summaries:
        if node["type"] == "foundry":
            assert math.isclose(node["input_tonnes"], node["output_tonnes"] + node["process_loss_tonnes"], abs_tol=0.01)
    return {
        "period": "One operating day",
        "ledger": ledger,
        "nodes": summaries,
        "total_rupees": total,
        "assumptions": assumptions,
        "provenance": {
            "assumptions": scene["provenance"]["assumptions"],
            "nodes": {node_id: node["provenance"]["properties"] for node_id, node in nodes.items()},
            "edges": {edge["id"]: edge["provenance"] for edge in edges},
        },
        "edges": edges,
        "edge_flows": edge_flows,
        "yard_balances": yard_balances,
        "warnings": list(dict.fromkeys(warnings)),
        "mass_balance": {
            "yard_opening_plus_accepted_sorted_arrivals_t": round(sum(b["opening_stock_t"] + b["available_arrivals_t"] - b["uncollected_t"] - b["sorting_loss_t"] - b["storage_overflow_t"] for b in yard_balances), 4),
            "yard_dispatched_plus_closing_t": round(sum(b["dispatched_t"] + b["closing_stock_t"] for b in yard_balances), 4),
            "foundry_scrap_input_t": round(sum(f["input_tonnes"] for f in summaries if f["type"] == "foundry"), 4),
            "modelled_metal_output_t": round(sum(f["output_tonnes"] or 0 for f in summaries if f["type"] == "foundry"), 4),
            "foundry_process_loss_t": round(sum(f.get("process_loss_tonnes", 0) for f in summaries), 4),
        },
        "note": "Finite illustrative scrap flows. Yard arrivals, inventory, prices, rates and distance adjustments are user assumptions; published evidence supplies no inventory. Internal transfers are not charged as purchases. Wages and fixed overhead accrue for the full day, including idle nodes. Excludes tax, capital and financing costs.",
    }
