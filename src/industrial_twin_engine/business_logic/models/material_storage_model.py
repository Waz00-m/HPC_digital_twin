"""Pillar 1 (Representation) — Material, Storage, Batch Genealogy & Capability Model.

Maps which materials/batches each StorageUnit or StorageArea holds (`storesMaterial`,
`storesBatch`), input/output materials (`consumesMaterial`, `producesMaterial`),
transitive batch lineage (`derivedFromBatch`), and operational capabilities (`hasCapability`).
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


class MaterialStorageModel(TwinModel):
    model_id = "material_storage"
    model_name = "Material, Storage & Capability Model"
    pillar = ModelPillar.REPRESENTATION
    stage = ModelStage.PROVISIONING
    order = 30
    description = "Links bins, furnaces, and storage zones to stored/consumed/produced materials, batches, and capabilities."

    def execute(self, context: ModelContext) -> ModelOutput:
        raw_individuals: dict[str, dict[str, Any]] = context.artifacts.get("_raw_individuals", {})
        storage_links = 0
        capability_links = 0

        for name, twin in context.twins.items():
            info = raw_individuals.get(name, {})
            op = info.get("object_properties", {})
            dp = info.get("data_properties", {})

            stores_mat = list(op.get("storesMaterial") or [])
            stores_batch = list(op.get("storesBatch") or [])
            consumes = list(op.get("consumesMaterial") or [])
            produces = list(op.get("producesMaterial") or [])
            derived_from = list(op.get("derivedFromBatch") or [])
            capabilities = list(op.get("hasCapability") or [])

            storage_links += len(stores_mat) + len(stores_batch)
            capability_links += len(capabilities)

            twin["materialStorage"] = {
                "storesMaterial": stores_mat,
                "storesBatch": stores_batch,
                "consumesMaterial": consumes,
                "producesMaterial": produces,
                "derivedFromBatch": derived_from,
                "capabilities": capabilities,
                "alloyGrade": dp.get("alloyGrade"),
                "scrapCategory": dp.get("scrapCategory"),
                "quantityValue": dp.get("quantityValue"),
                "quantityUnit": dp.get("quantityUnit"),
            }

        return ModelOutput(
            model_id=self.model_id,
            model_name=self.model_name,
            pillar=self.pillar.value,
            stage=self.stage.value,
            summary={
                "storage_material_links": storage_links,
                "capability_links": capability_links,
            },
        )
