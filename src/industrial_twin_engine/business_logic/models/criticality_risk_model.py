"""Pillar 4 (Intelligence) — Semantic Criticality & Risk Scoring Model.

Combines HermiT/Pellet-inferred semantic classes (`HighTempCriticalEquipment`,
`HighCapacityBin`, `AGCControlledMill`, `SmartAsset`, `ControlledAsset`),
downstream dependency fan-out (`feedsInto`), and monitoring/telemetry coverage
to assign every asset an explainable risk score (0-100) and criticality tier.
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


class CriticalityRiskModel(TwinModel):
    model_id = "criticality_risk"
    model_name = "Semantic Criticality & Risk Scoring Model"
    pillar = ModelPillar.INTELLIGENCE
    stage = ModelStage.BOTH
    order = 80
    description = "Scores operational criticality and risk using Pellet/HermiT inferences, process dependencies, and sensing coverage."

    def execute(self, context: ModelContext) -> ModelOutput:
        tier_counts = {"critical": 0, "high": 0, "medium": 0, "low": 0}
        critical_assets: list[str] = []

        for name, twin in context.twins.items():
            ident = twin["identity"]
            topo = twin.get("topology", {})
            df = twin.get("dataFlow", {})
            all_classes = set(ident["allClasses"])
            inferred = set(ident["inferredClasses"])

            score = 15
            reasons: list[str] = []

            if "HighTempCriticalEquipment" in all_classes or "HighTempCriticalEquipment" in inferred:
                score += 55
                reasons.append("Pellet SWRL inferred HighTempCriticalEquipment (>700 °C thermal hazard)")

            if "HighCapacityBin" in all_classes or "HighCapacityBin" in inferred:
                score += 20
                reasons.append("Pellet SWRL inferred HighCapacityBin (>300 kg load)")

            if "AGCControlledMill" in all_classes or "ControlledAsset" in all_classes:
                score += 20
                reasons.append("Closed-loop controlled asset (ControlSystem / AGC-AFC dependency)")

            downstream_count = len(topo.get("feedsInto", []))
            if downstream_count > 0:
                score += min(20, downstream_count * 12)
                reasons.append(f"Upstream bottleneck feeding {downstream_count} downstream asset(s)")

            if "Equipment" in all_classes and not topo.get("monitoredBy"):
                score += 10
                reasons.append("Equipment lacks direct Sensor monitoring (blind-spot risk)")

            if "SmartAsset" in all_classes:
                score = max(10, score - 5)
                reasons.append("Risk mitigated by live Sensor + TelemetryEndpoint coverage (SmartAsset)")

            score = max(0, min(100, score))
            if score >= 75:
                tier = "critical"
                critical_assets.append(name)
            elif score >= 50:
                tier = "high"
            elif score >= 30:
                tier = "medium"
            else:
                tier = "low"

            tier_counts[tier] += 1
            twin.setdefault("intelligence", {})["criticality"] = {
                "tier": tier,
                "riskScore": score,
                "reasons": reasons or ["Standard nominal asset risk profile"],
            }

        return ModelOutput(
            model_id=self.model_id,
            model_name=self.model_name,
            pillar=self.pillar.value,
            stage=self.stage.value,
            summary={
                "tier_distribution": tier_counts,
                "critical_assets": sorted(critical_assets),
            },
        )
