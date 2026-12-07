"""Portable schema-v3 scene types, assumptions and map-independent validation."""
from __future__ import annotations

import math


GRADES = ("mixed", "sorted", "clean")
PORTS = {"scrapyard": {"scrap-output"}, "foundry": {"scrap-input"}}
PROVENANCE_CLASSES = {"scenario_assumption", "illustrative_default", "reported_fact", "derived_value"}
DEFAULT_PROVENANCE = {"class": "scenario_assumption", "basis": "user-provided or illustrative scenario value", "source_ids": []}

# Illustrative defaults, clearly labelled as scenario settings in the UI.
FACILITY_PROFILES = {
    "foundry": {
        "label": "Aluminium foundry",
        "description": "Prepares, remelts and casts compatible aluminium scrap",
        "capacity_tpd": 25,
        "utilisation": 80,
        "workers": 20,
        "skilled_share": 40,
        "yield_pct": 90,
        "energy_kwh_t": 650,
        "process_rate": 2800,
        "rent": 4500,
        "accepted_grades": list(GRADES),
    },
    "scrapyard": {
        "label": "Scrapyard",
        "description": "Collects, sorts and stores a finite assumed scrap inflow",
        "opening_stock_t": 0,
        "arrivals_t": 20,
        "grade": "sorted",
        "sorting_yield_pct": 92,
        "handling_capacity_tpd": 40,
        "storage_capacity_t": 100,
        "dispatch_capacity_tpd": 40,
        "purchase_rate": 0,
        "workers": 8,
        "skilled_share": 20,
        "energy_kwh_t": 35,
        "process_rate": 500,
        "rent": 2500,
    },
}

DEFAULT_ASSUMPTIONS = {
    "wage": 600,
    "skilled_wage": 1200,
    "power_rate": 8,
    "haul_rate": 4,
    "distance_factor": 1.25,
    "collection_rate": 500,
}


def number(value, name="Scenario input", low=0, high=1_000_000):
    if isinstance(value, bool):
        raise ValueError(f"{name} must be a finite number")
    try:
        result = float(value)
    except (TypeError, ValueError):
        raise ValueError(f"{name} must be a finite number") from None
    if not math.isfinite(result) or not low <= result <= high:
        raise ValueError(f"{name} must be between {low:g} and {high:g}")
    return result


def _integer(value, name):
    if isinstance(value, bool) or not isinstance(value, int):
        raise ValueError(f"{name} must be an integer grid coordinate")
    if abs(value) > 10_000_000:
        raise ValueError(f"{name} is outside the supported scene range")
    return value


def _node_properties(raw):
    kind = raw["type"]
    defaults = FACILITY_PROFILES[kind]
    properties = dict(defaults)
    supplied = raw.get("properties", {})
    # Transitional clients sent node values beside `type`; honour only known keys.
    for key in defaults:
        if key in raw:
            properties[key] = raw[key]
    properties.update({key: value for key, value in supplied.items() if key in defaults})
    return properties


def _property_provenance(raw, keys, label):
    if raw is None:
        raw = {}
    if not isinstance(raw, dict):
        raise ValueError(f"{label} provenance must be an object")
    unknown = set(raw) - set(keys)
    if unknown:
        raise ValueError(f"{label} provenance has unknown property names")
    normalized = {}
    for key in keys:
        item = raw.get(key, DEFAULT_PROVENANCE)
        if not isinstance(item, dict) or item.get("class", "scenario_assumption") not in PROVENANCE_CLASSES:
            raise ValueError(f"{label} {key} has an unsupported provenance class")
        source_ids = item.get("source_ids", [])
        if not isinstance(source_ids, list) or any(not isinstance(source_id, str) for source_id in source_ids):
            raise ValueError(f"{label} {key} source_ids must be a list of identifiers")
        basis = item.get("basis", DEFAULT_PROVENANCE["basis"])
        if not isinstance(basis, str) or len(basis) > 200:
            raise ValueError(f"{label} {key} provenance basis must be short text")
        normalized[key] = {"class": item.get("class", "scenario_assumption"),
                            "basis": basis, "source_ids": list(source_ids)}
    return normalized


def validate_scenario(scenario):
    """Validate and normalize a portable schema-v3 logical scene.

    Geo coordinates are optional adapters. Grid positions and the network are
    sufficient to calculate a scenario without a map, tiles or India geometry.
    """
    if not isinstance(scenario, dict) or scenario.get("schemaVersion") != 3:
        raise ValueError("Scenario schema version 3 is required")
    layout = scenario.get("layout")
    if not isinstance(layout, dict):
        raise ValueError("Scenario layout is missing")
    raw_nodes, raw_edges = layout.get("nodes"), layout.get("edges")
    if not isinstance(raw_nodes, list) or not raw_nodes:
        raise ValueError("Place at least one foundry or scrapyard before running")
    if not isinstance(raw_edges, list):
        raise ValueError("Scenario connections must be a list")

    scenario_provenance = scenario.get("provenance") or {}
    if not isinstance(scenario_provenance, dict):
        raise ValueError("Scenario provenance must be an object")
    assumptions_in = scenario.get("assumptions") or {}
    if not isinstance(assumptions_in, dict):
        raise ValueError("Scenario assumptions must be an object")
    assumptions = {
        key: number(assumptions_in.get(key, default), key.replace("_", " "))
        for key, default in DEFAULT_ASSUMPTIONS.items()
    }
    assumptions["distance_factor"] = number(
        assumptions["distance_factor"], "Distance adjustment", 1, 3
    )
    assumptions_provenance = _property_provenance(
        scenario_provenance.get("assumptions"), DEFAULT_ASSUMPTIONS.keys(), "Scenario assumption"
    )

    nodes = {}
    cells = set()
    foundry_count = 0
    for raw in raw_nodes:
        if not isinstance(raw, dict):
            raise ValueError("Each scenario node must be an object")
        node_id = raw.get("id")
        kind = raw.get("type")
        if not isinstance(node_id, str) or not node_id.strip() or len(node_id) > 120:
            raise ValueError("Each node needs a unique identifier")
        if node_id in nodes:
            raise ValueError("Node identifiers must be unique")
        if kind not in FACILITY_PROFILES:
            raise ValueError("Only foundry and scrapyard nodes are supported; retired facility types need review")
        if kind == "foundry":
            foundry_count += 1
        position = raw.get("position")
        if not isinstance(position, dict):
            raise ValueError(f"{node_id}: logical grid position is missing")
        cell = (_integer(position.get("cellX"), "cellX"), _integer(position.get("cellY"), "cellY"))
        if cell in cells:
            raise ValueError("Two nodes cannot occupy the same logical grid cell")
        cells.add(cell)

        properties = _node_properties(raw)
        node_provenance = raw.get("provenance") or {}
        if not isinstance(node_provenance, dict):
            raise ValueError(f"{node_id}: provenance must be an object")
        operational_keys = [key for key in properties if key not in {"label", "description"}]
        property_provenance = _property_provenance(
            node_provenance.get("properties"), operational_keys, node_id
        )
        # Validate every editable numerical property once before operating costs.
        if kind == "foundry":
            numeric = {
                "capacity_tpd": (0, 1_000_000), "utilisation": (0, 100),
                "workers": (0, 100_000), "skilled_share": (0, 100),
                "yield_pct": (0, 100), "energy_kwh_t": (0, 1_000_000),
                "process_rate": (0, 1_000_000), "rent": (0, 1_000_000),
            }
            accepted = properties.get("accepted_grades")
            if not isinstance(accepted, list) or not accepted or any(g not in GRADES for g in accepted) or len(set(accepted)) != len(accepted):
                raise ValueError(f"{node_id}: choose at least one supported scrap grade")
            properties["accepted_grades"] = list(accepted)
        else:
            numeric = {
                "opening_stock_t": (0, 1_000_000), "arrivals_t": (0, 1_000_000),
                "sorting_yield_pct": (0, 100), "handling_capacity_tpd": (0, 1_000_000),
                "storage_capacity_t": (0, 1_000_000), "dispatch_capacity_tpd": (0, 1_000_000),
                "purchase_rate": (0, 1_000_000),
                "workers": (0, 100_000), "skilled_share": (0, 100),
                "energy_kwh_t": (0, 1_000_000), "process_rate": (0, 1_000_000),
                "rent": (0, 1_000_000),
            }
            if properties.get("grade") not in GRADES:
                raise ValueError(f"{node_id}: unsupported scrapyard scrap grade")
            if number(properties["opening_stock_t"], "Opening stock") > number(properties["storage_capacity_t"], "Storage capacity"):
                raise ValueError(f"{node_id}: opening stock cannot exceed storage capacity")
        for key, (low, high) in numeric.items():
            properties[key] = number(properties.get(key), f"{node_id} {key.replace('_', ' ')}", low, high)
        properties["workers"] = int(properties["workers"])
        if "geoContext" in raw and raw["geoContext"] is not None:
            geo = raw["geoContext"]
            if not isinstance(geo, dict) or ("latitude" in geo) != ("longitude" in geo):
                raise ValueError(f"{node_id}: geographic context needs both coordinates or neither")
            if "latitude" in geo:
                geo = dict(latitude=number(geo["latitude"], "Latitude", -90, 90),
                           longitude=number(geo["longitude"], "Longitude", -180, 180),
                           evidencePlaceIds=list(geo.get("evidencePlaceIds", [])))
            else:
                geo = None
        else:
            geo = None
        nodes[node_id] = {
            "id": node_id, "type": kind, "name": str(raw.get("name") or FACILITY_PROFILES[kind]["label"])[:80],
            "position": {"cellX": cell[0], "cellY": cell[1]}, "geoContext": geo,
            "properties": properties, "provenance": {"properties": property_provenance},
        }
    if foundry_count > 50:
        raise ValueError("A scenario can contain at most 50 aluminium foundries")

    edges = []
    edge_ids, endpoint_pairs = set(), set()
    for raw in raw_edges:
        if not isinstance(raw, dict):
            raise ValueError("Each connection must be an object")
        edge_id = raw.get("id")
        source_id, source_port = raw.get("fromNodeId"), raw.get("fromPortId")
        target_id, target_port = raw.get("toNodeId"), raw.get("toPortId")
        if not isinstance(edge_id, str) or not edge_id or edge_id in edge_ids:
            raise ValueError("Connection identifiers must be unique")
        if source_id not in nodes or target_id not in nodes:
            raise ValueError("A connection references a missing node")
        if source_id == target_id:
            raise ValueError("A node cannot connect to itself")
        if source_port not in PORTS[nodes[source_id]["type"]] or target_port not in PORTS[nodes[target_id]["type"]]:
            raise ValueError("Connections must run from a scrapyard output to a foundry input")
        pair = (source_id, source_port, target_id, target_port)
        if pair in endpoint_pairs:
            raise ValueError("Duplicate scrapyard-to-foundry connection")
        raw_provenance = raw.get("provenance") or {}
        if not isinstance(raw_provenance, dict):
            raise ValueError(f"{edge_id}: provenance must be an object")
        edge_provenance = _property_provenance(
            raw_provenance, ("capacity_tpd", "distance_km"), edge_id
        )
        edge_ids.add(edge_id)
        endpoint_pairs.add(pair)
        edges.append({
            "id": edge_id, "fromNodeId": source_id, "fromPortId": source_port,
            "toNodeId": target_id, "toPortId": target_port,
            "capacity_tpd": number(raw.get("capacity_tpd", 25), "Connection capacity", 0, 1_000_000),
            "distance_km": number(raw.get("distance_km", 80), "Connection distance", 0, 50_000),
            "distance_basis": str(raw.get("distance_basis", "user assumption"))[:100],
            "provenance": edge_provenance,
        })
    return {"nodes": nodes, "edges": edges, "assumptions": assumptions,
            "provenance": {"assumptions": assumptions_provenance}}
