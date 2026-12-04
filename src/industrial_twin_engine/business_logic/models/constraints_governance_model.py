"""Pillar 3 (Lifecycle) — Operational Constraints, Safe Envelopes & Threshold Governance Model.

Consolidates Layer 1 universal bounds (`ratedCapacity`, `alertThresholdPercent`,
`minSafeValue`, `maxSafeValue`, `warningThreshold`, `criticalThreshold`) together with
any Layer 2A domain engineering limits (e.g., `targetMeltTempC`, `maxTempC`,
`moltenCapacityKg`, `targetGaugeMm`, `rollForceKn`) into executable runtime rules.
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


class ConstraintsGovernanceModel(TwinModel):
    model_id = "constraints_governance"
    model_name = "Constraints, Thresholds & Safe Envelope Model"
    pillar = ModelPillar.LIFECYCLE
    stage = ModelStage.BOTH
    order = 70
    description = "Extracts capacity bounds, alert thresholds, thermal/mechanical limits, and executable runtime guardrails."

    def execute(self, context: ModelContext) -> ModelOutput:
        raw_individuals: dict[str, dict[str, Any]] = context.artifacts.get("_raw_individuals", {})
        constrained_entities = 0
        rule_count = 0

        for name, twin in context.twins.items():
            info = raw_individuals.get(name, {})
            dp = info.get("data_properties", {})
            op = info.get("object_properties", {})

            rated_capacity = float(dp["ratedCapacity"]) if dp.get("ratedCapacity") is not None else None
            capacity_unit = str(dp.get("capacityUnit") or "kg") if rated_capacity is not None else None
            alert_pct = float(dp["alertThresholdPercent"]) if dp.get("alertThresholdPercent") is not None else None
            if alert_pct is None and rated_capacity is not None and "StorageUnit" in twin["identity"]["allClasses"]:
                alert_pct = 85.0  # Safe default capacity warning threshold for storage units

            alert_abs = round(rated_capacity * (alert_pct / 100.0), 3) if (rated_capacity and alert_pct) else None

            rules: list[dict[str, Any]] = []
            if rated_capacity is not None:
                rules.append(
                    {
                        "ruleId": f"{name}:capacity_limit",
                        "metric": "load",
                        "unit": capacity_unit,
                        "warningAt": alert_abs,
                        "criticalAt": rated_capacity,
                        "warningPercent": alert_pct,
                    }
                )

            if dp.get("targetMeltTempC") is not None or dp.get("maxTempC") is not None:
                target_t = float(dp["targetMeltTempC"]) if dp.get("targetMeltTempC") is not None else None
                max_t = float(dp["maxTempC"]) if dp.get("maxTempC") is not None else (round(target_t * 1.12, 1) if target_t else None)
                warn_t = round(max_t * 0.95, 1) if max_t else None
                rules.append(
                    {
                        "ruleId": f"{name}:thermal_envelope",
                        "metric": "temperatureC",
                        "unit": "degC",
                        "target": target_t,
                        "warningAt": warn_t,
                        "criticalAt": max_t,
                    }
                )

            if dp.get("targetGaugeMm") is not None:
                tg = float(dp["targetGaugeMm"])
                rules.append(
                    {
                        "ruleId": f"{name}:gauge_tolerance",
                        "metric": "gaugeMm",
                        "unit": "mm",
                        "target": tg,
                        "minSafe": round(tg * 0.96, 4),
                        "maxSafe": round(tg * 1.04, 4),
                    }
                )

            if dp.get("minSafeValue") is not None or dp.get("maxSafeValue") is not None:
                rules.append(
                    {
                        "ruleId": f"{name}:generic_envelope",
                        "metric": "value",
                        "minSafe": dp.get("minSafeValue"),
                        "maxSafe": dp.get("maxSafeValue"),
                        "warningAt": dp.get("warningThreshold"),
                        "criticalAt": dp.get("criticalThreshold"),
                    }
                )

            if rules or op.get("hasConstraint"):
                constrained_entities += 1
                rule_count += len(rules)

            # Capture any additional domain engineering specs transparently
            domain_specs = {
                k: dp[k]
                for k in ("moltenCapacityKg", "targetMeltTempC", "maxTempC", "targetGaugeMm", "rollForceKn", "ratedPowerKw")
                if dp.get(k) is not None
            }

            twin["constraints"] = {
                "ratedCapacity": rated_capacity,
                "capacityUnit": capacity_unit,
                "alertThresholdPercent": alert_pct,
                "alertThresholdAbsolute": alert_abs,
                "linkedConstraintEntities": list(op.get("hasConstraint") or []),
                "domainEngineeringSpecs": domain_specs,
                "executableRules": rules,
            }

        return ModelOutput(
            model_id=self.model_id,
            model_name=self.model_name,
            pillar=self.pillar.value,
            stage=self.stage.value,
            summary={
                "constrained_entities": constrained_entities,
                "executable_rule_count": rule_count,
            },
        )
