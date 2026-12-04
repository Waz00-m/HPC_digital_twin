"""Pillar 3 (Lifecycle) — Operational State, State Machine & Maintenance Lifecycle Model.

Initializes each entity's operational state, valid state-transition graph,
asset lifecycle phase, and maintenance metadata.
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

STATE_TRANSITIONS: dict[str, list[str]] = {
    "commissioned": ["standby", "active", "maintenance"],
    "standby": ["active", "maintenance", "offline"],
    "active": ["standby", "warning", "fault", "maintenance", "offline"],
    "warning": ["active", "fault", "maintenance", "standby"],
    "fault": ["maintenance", "offline"],
    "maintenance": ["standby", "active", "decommissioned"],
    "offline": ["standby", "maintenance", "decommissioned"],
    "decommissioned": [],
}


class StateLifecycleModel(TwinModel):
    model_id = "state_lifecycle"
    model_name = "Operational State & Asset Lifecycle Model"
    pillar = ModelPillar.LIFECYCLE
    stage = ModelStage.BOTH
    order = 60
    description = "Assigns discrete operational states, valid transition rules, lifecycle phases, and maintenance schedules."

    def execute(self, context: ModelContext) -> ModelOutput:
        raw_individuals: dict[str, dict[str, Any]] = context.artifacts.get("_raw_individuals", {})
        state_counts: dict[str, int] = {}

        for name, twin in context.twins.items():
            info = raw_individuals.get(name, {})
            dp = info.get("data_properties", {})
            op = info.get("object_properties", {})

            linked_state = (op.get("hasOperationalState") or [None])[0]
            op_state = str(dp.get("operationalStatus") or linked_state or "active").strip().lower()
            if op_state not in STATE_TRANSITIONS:
                op_state = "active"
            lifecycle_phase = str(dp.get("lifecyclePhase") or "operational").strip().lower()

            state_counts[op_state] = state_counts.get(op_state, 0) + 1

            twin["lifecycle"] = {
                "operationalState": op_state,
                "lifecyclePhase": lifecycle_phase,
                "validNextStates": STATE_TRANSITIONS[op_state],
                "installDate": dp.get("installDate"),
                "lastMaintenanceAt": dp.get("lastMaintenanceAt"),
                "nextMaintenanceDueAt": dp.get("nextMaintenanceDueAt"),
            }

        return ModelOutput(
            model_id=self.model_id,
            model_name=self.model_name,
            pillar=self.pillar.value,
            stage=self.stage.value,
            summary={"state_distribution": dict(sorted(state_counts.items()))},
        )
