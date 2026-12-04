"""Pillar 1 (Representation) — Identity & Semantic Provenance Model.

Discovers every NamedIndividual from the Stage 3 rdflib Graph, resolves canonical
Digital Twin IDs (`<namespace>:<entityId>`), preserves explicit Ditto TwinMetadata
overrides, separates asserted vs. reasoner-inferred OWL classes, and initializes
each entity's structured entry in ``context.twins``.
"""

from __future__ import annotations

from typing import Any

from industrial_twin_engine.business_logic.base import (
    ModelContext,
    ModelOutput,
    ModelPillar,
    ModelStage,
    TwinModel,
    discover_graph_individuals,
)

PRIMARY_ROLE_ORDER = (
    "Industry",
    "Organization",
    "Site",
    "ManufacturingUnit",
    "Section",
    "Equipment",
    "StorageUnit",
    "UtilitySystem",
    "MaterialHandlingAsset",
    "SafetyAsset",
    "Asset",
    "Sensor",
    "Actuator",
    "ControlSystem",
    "EdgeGateway",
    "Device",
    "Process",
    "Material",
    "Batch",
    "WorkOrder",
    "Capability",
    "TelemetryEndpoint",
    "TwinMetadata",
    "OperationalConstraint",
    "Event",
    "SimulationModel",
)


class IdentityModel(TwinModel):
    model_id = "identity"
    model_name = "Asset Identity & Semantic Provenance Model"
    pillar = ModelPillar.REPRESENTATION
    stage = ModelStage.PROVISIONING
    order = 10
    description = "Assigns canonical Twin IDs, URNs, OWL class lineage (asserted + inferred), and provenance metadata."

    def execute(self, context: ModelContext) -> ModelOutput:
        raw_individuals = discover_graph_individuals(context.rdf_graph)
        context.artifacts["_raw_individuals"] = raw_individuals

        inferred_map: dict[str, list[str]] = (
            context.reasoning_summary.get("inferred_types") or {}
        )

        role_counts: dict[str, int] = {}
        for name, info in raw_individuals.items():
            dp = info["data_properties"]
            op = info["object_properties"]
            all_classes = info["all_classes"]
            direct_classes = info["direct_classes"]

            # Resolve explicit TwinMetadata overrides if linked
            linked_twins = op.get("hasTwinMetadata") or []
            explicit_thing_id = dp.get("dittoThingId")
            explicit_ns = dp.get("dittoNamespace")
            explicit_policy = dp.get("dittoPolicyId")
            if linked_twins and linked_twins[0] in raw_individuals:
                tm_dp = raw_individuals[linked_twins[0]]["data_properties"]
                explicit_thing_id = explicit_thing_id or tm_dp.get("dittoThingId")
                explicit_ns = explicit_ns or tm_dp.get("dittoNamespace")
                explicit_policy = explicit_policy or tm_dp.get("dittoPolicyId")

            entity_id = str(dp.get("entityId") or dp.get("batchCode") or name)
            namespace = str(explicit_ns or context.namespace)
            thing_id = str(explicit_thing_id or f"{namespace}:{entity_id}")

            # Determine clean primary Layer 1 category
            primary_category = "IndustrialEntity"
            for candidate in PRIMARY_ROLE_ORDER:
                if candidate in all_classes:
                    primary_category = candidate
                    break
            role_counts[primary_category] = role_counts.get(primary_category, 0) + 1

            # Most specific domain class(es) = direct classes minus inferred-only classes
            inferred_only = sorted(set(inferred_map.get(name, [])))
            asserted_classes = sorted(set(direct_classes) - set(inferred_only)) or direct_classes

            context.twins[name] = {
                "@id": info["iri"],
                "@type": direct_classes,
                "name": name,
                "identity": {
                    "entityId": entity_id,
                    "displayName": str(dp.get("displayName") or entity_id),
                    "thingId": thing_id,
                    "namespace": namespace,
                    "policyId": explicit_policy,
                    "urn": f"urn:industrial-twin:{context.industry}:{entity_id}",
                    "primaryCategory": primary_category,
                    "assertedClasses": asserted_classes,
                    "inferredClasses": inferred_only,
                    "allClasses": all_classes,
                    "assetTag": dp.get("assetTag"),
                    "serialNumber": dp.get("serialNumber"),
                    "manufacturer": dp.get("manufacturer"),
                    "modelNumber": dp.get("modelNumber"),
                    "sourceSystem": dp.get("sourceSystem"),
                    "isSynthetic": bool(dp.get("isSynthetic", False)),
                },
            }

        return ModelOutput(
            model_id=self.model_id,
            model_name=self.model_name,
            pillar=self.pillar.value,
            stage=self.stage.value,
            summary={
                "total_entities": len(context.twins),
                "by_primary_category": dict(sorted(role_counts.items())),
            },
        )
