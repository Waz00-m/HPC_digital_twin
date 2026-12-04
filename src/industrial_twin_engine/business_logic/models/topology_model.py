"""Pillar 1 (Representation) — Spatial Hierarchy, Process Flow & Control Topology Model.

Builds each twin's full hierarchical breadcrumb (`Industry -> Site -> ManufacturingUnit
-> Section -> SubSection -> Asset -> Device`), upstream/downstream process flow edges
(`feedsInto` / `fedBy` / `connectedTo`), utility links, and a plant-wide graph
(`plantTopologyGraph`) ready for interactive frontend visualization.
"""

from __future__ import annotations

from typing import Any

from industrial_twin_engine.business_logic.base import (
    ModelContext,
    ModelOutput,
    ModelPillar,
    ModelStage,
    TwinModel,
)

DIRECT_PARENT_PROPS = (
    "monitorsAsset",
    "monitorsSection",
    "actuatesAsset",
    "controlsAsset",
    "controlsSection",
    "attachedToAsset",
    "partOfAsset",
    "locatedInSection",
    "partOfSection",
    "partOfUnit",
    "partOfSite",
    "belongsToIndustry",
)

TOPOLOGY_EDGE_PROPS = (
    "belongsToIndustry",
    "partOfSite",
    "partOfUnit",
    "partOfSection",
    "locatedInSection",
    "partOfAsset",
    "monitorsAsset",
    "monitorsSection",
    "controlsAsset",
    "controlsSection",
    "feedsInto",
    "connectedTo",
    "suppliesUtility",
)


class TopologyModel(TwinModel):
    model_id = "topology"
    model_name = "Spatial Hierarchy & Process Topology Model"
    pillar = ModelPillar.REPRESENTATION
    stage = ModelStage.PROVISIONING
    order = 20
    description = "Reconstructs multi-level containment paths, process flow chains (feedsInto), control loops, and frontend graph nodes/edges."

    def execute(self, context: ModelContext) -> ModelOutput:
        raw_individuals: dict[str, dict[str, Any]] = context.artifacts.get("_raw_individuals", {})

        # Resolve immediate direct parent for each individual
        direct_parent: dict[str, str | None] = {}
        children_map: dict[str, list[str]] = {name: [] for name in context.twins}

        for name, info in raw_individuals.items():
            op = info["object_properties"]
            parent: str | None = None
            for prop in DIRECT_PARENT_PROPS:
                targets = op.get(prop)
                if targets:
                    parent = targets[0]
                    break
            direct_parent[name] = parent
            if parent and parent in children_map and name not in children_map[parent]:
                children_map[parent].append(name)

        def _build_breadcrumb(start: str) -> list[str]:
            chain: list[str] = []
            visited: set[str] = set()
            cur: str | None = start
            while cur is not None and cur not in visited:
                visited.add(cur)
                chain.append(cur)
                cur = direct_parent.get(cur)
            chain.reverse()
            return chain

        nodes: list[dict[str, Any]] = []
        edges: list[dict[str, str]] = []
        seen_edges: set[tuple[str, str, str]] = set()
        flow_edge_count = 0

        for name, twin in context.twins.items():
            info = raw_individuals.get(name, {})
            op = info.get("object_properties", {})
            breadcrumb = _build_breadcrumb(name)

            feeds_into = list(op.get("feedsInto") or [])
            fed_by = list(op.get("fedBy") or [])
            connected_to = list(op.get("connectedTo") or [])
            controlled_by = list(op.get("controlledBy") or op.get("sectionControlledBy") or [])
            controls = list(op.get("controlsAsset") or []) + list(op.get("controlsSection") or [])
            monitored_by = list(op.get("hasSensor") or op.get("monitoredBySensor") or [])
            monitors = list(op.get("monitorsAsset") or []) + list(op.get("monitorsSection") or [])
            supplied_by = list(op.get("suppliedByUtility") or [])
            supplies = list(op.get("suppliesUtility") or [])
            ancestors_transitive = list(op.get("locatedIn") or [])

            twin["topology"] = {
                "directParent": direct_parent.get(name),
                "children": sorted(children_map.get(name, [])),
                "hierarchyPath": breadcrumb,
                "hierarchyDepth": max(0, len(breadcrumb) - 1),
                "transitiveAncestors": ancestors_transitive,
                "feedsInto": feeds_into,
                "fedBy": fed_by,
                "connectedTo": connected_to,
                "controlledBy": controlled_by,
                "controls": sorted(set(controls)),
                "monitoredBy": monitored_by,
                "monitors": sorted(set(monitors)),
                "suppliedByUtility": supplied_by,
                "suppliesUtility": supplies,
            }

            ident = twin["identity"]
            if ident["primaryCategory"] not in ("TelemetryEndpoint", "TwinMetadata"):
                nodes.append(
                    {
                        "id": name,
                        "entityId": ident["entityId"],
                        "label": ident["displayName"],
                        "category": ident["primaryCategory"],
                        "classes": ident["assertedClasses"],
                        "inferredClasses": ident["inferredClasses"],
                        "depth": max(0, len(breadcrumb) - 1),
                    }
                )

            for pred in TOPOLOGY_EDGE_PROPS:
                for tgt in op.get(pred) or []:
                    key = (name, pred, tgt)
                    if key not in seen_edges:
                        seen_edges.add(key)
                        edges.append({"source": name, "relation": pred, "target": tgt})
                        if pred == "feedsInto":
                            flow_edge_count += 1

        context.artifacts["plantTopologyGraph"] = {
            "node_count": len(nodes),
            "edge_count": len(edges),
            "nodes": nodes,
            "edges": edges,
        }

        return ModelOutput(
            model_id=self.model_id,
            model_name=self.model_name,
            pillar=self.pillar.value,
            stage=self.stage.value,
            summary={
                "topology_nodes": len(nodes),
                "topology_edges": len(edges),
                "process_flow_edges": flow_edge_count,
                "max_hierarchy_depth": max((t["topology"]["hierarchyDepth"] for t in context.twins.values()), default=0),
            },
        )
