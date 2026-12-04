"""Pillar 2 (Data Flow) — Telemetry Feature & Ditto Schema Contract Model.

Derives standardized Eclipse Ditto `features` definitions (e.g., `load`, `thermal`,
`rolling`, `telemetry`) for each PhysicalEntity based on its OWL class lineage,
attached Sensors, and engineering properties — completely industry-agnostic.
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


class TelemetrySchemaModel(TwinModel):
    model_id = "telemetry_schema"
    model_name = "Telemetry Feature & Ditto Data Contract Model"
    pillar = ModelPillar.DATA_FLOW
    stage = ModelStage.PROVISIONING
    order = 50
    description = "Generates Eclipse Ditto feature contracts (load, thermal, gauge, sensor telemetry) per physical asset."

    def execute(self, context: ModelContext) -> ModelOutput:
        raw_individuals: dict[str, dict[str, Any]] = context.artifacts.get("_raw_individuals", {})
        features_generated = 0

        for name, twin in context.twins.items():
            info = raw_individuals.get(name, {})
            dp = info.get("data_properties", {})
            all_classes = set(twin["identity"]["allClasses"])
            primary = twin["identity"]["primaryCategory"]

            features: dict[str, dict[str, Any]] = {}

            if "StorageUnit" in all_classes:
                unit = str(dp.get("capacityUnit") or "kg")
                features["load"] = {
                    "properties": {
                        "value": None,
                        "unit": unit,
                        "utilizationPercent": None,
                        "quality": "awaiting_reading",
                    }
                }

            if dp.get("targetMeltTempC") is not None or dp.get("maxTempC") is not None or "Thermocouple" in all_classes:
                features["thermal"] = {
                    "properties": {
                        "temperatureC": None,
                        "targetTempC": dp.get("targetMeltTempC"),
                        "maxSafeTempC": dp.get("maxTempC"),
                        "unit": "degC",
                        "quality": "awaiting_reading",
                    }
                }

            if dp.get("targetGaugeMm") is not None or dp.get("rollForceKn") is not None or "ThicknessGauge" in all_classes:
                features["rolling"] = {
                    "properties": {
                        "gaugeMm": None,
                        "targetGaugeMm": dp.get("targetGaugeMm"),
                        "rollForceKn": dp.get("rollForceKn"),
                        "quality": "awaiting_reading",
                    }
                }

            if "Sensor" in all_classes or "PowerMeter" in all_classes or dp.get("ratedPowerKw") is not None:
                features["telemetry"] = {
                    "properties": {
                        "lastNumericValue": dp.get("lastNumericValue"),
                        "lastReadingAt": dp.get("lastReadingAt"),
                        "quality": str(dp.get("qualityFlag") or "awaiting_reading"),
                    }
                }

            if primary in ("Equipment", "StorageUnit", "UtilitySystem", "MaterialHandlingAsset", "SafetyAsset", "Asset"):
                features.setdefault(
                    "status",
                    {
                        "properties": {
                            "operationalState": str(dp.get("operationalStatus") or "active"),
                            "alertActive": False,
                        }
                    },
                )

            features_generated += len(features)
            twin.setdefault("dataFlow", {})["telemetryFeatures"] = features

        return ModelOutput(
            model_id=self.model_id,
            model_name=self.model_name,
            pillar=self.pillar.value,
            stage=self.stage.value,
            summary={"total_ditto_features_defined": features_generated},
        )
