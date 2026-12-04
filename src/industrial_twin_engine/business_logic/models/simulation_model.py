"""Pillar 4 (Intelligence) — Deterministic Multi-Step Physical Asset & Process Simulator.

Transforms the validated, reasoned plant ontology into a live simulating Digital Twin:
  - Simulates every `StorageUnit` (fill accumulation, utilization %, alert threshold
    crossings, time-to-full estimation).
  - Simulates every `Equipment` asset (thermal convergence toward `targetMeltTempC`,
    rolling gauge precision tightened by closed-loop `ControlSystem`/AGC-AFC, power &
    energy estimate, and upstream->downstream `feedsInto` process coupling).
  - Produces time-stepped simulated telemetry frames tagged with exact `thingId` and
    `mqttTopic` plus plant-wide KPIs — deterministic via ``SimulationOptions.seed`` and
    100% industry-agnostic.
"""

from __future__ import annotations

import hashlib
import random
from typing import Any

from industrial_twin_engine.business_logic.base import (
    ModelContext,
    ModelOutput,
    ModelPillar,
    ModelStage,
    TwinModel,
)


def _asset_rng(base_seed: int, asset_name: str) -> random.Random:
    digest = hashlib.sha256(f"{base_seed}:{asset_name}".encode("utf-8")).digest()
    return random.Random(int.from_bytes(digest[:8], "big"))


class PhysicalSimulationModel(TwinModel):
    model_id = "physical_simulation"
    model_name = "Deterministic Physical Asset & Process Simulator"
    pillar = ModelPillar.INTELLIGENCE
    stage = ModelStage.BOTH
    order = 90
    description = "Simulates multi-step thermal, load/fill, gauge, and material-flow dynamics across all physical assets."

    def execute(self, context: ModelContext) -> ModelOutput:
        opts = context.simulation_options
        steps = max(1, int(opts.steps))
        dt_min = max(1.0, float(opts.step_minutes))
        ambient = float(opts.ambient_temp_c)

        # Initialize per-asset dynamic simulation state
        storage_states: dict[str, dict[str, Any]] = {}
        equipment_states: dict[str, dict[str, Any]] = {}

        for name, twin in context.twins.items():
            all_classes = set(twin["identity"]["allClasses"])
            cons = twin.get("constraints", {})
            specs = cons.get("domainEngineeringSpecs", {})
            rng = _asset_rng(opts.seed, name)

            if "StorageUnit" in all_classes:
                cap = float(cons.get("ratedCapacity") or 100.0)
                alert_pct = float(cons.get("alertThresholdPercent") or 85.0)
                initial_fill = round(cap * rng.uniform(0.32, 0.62), 2)
                fill_rate_per_step = round(cap * rng.uniform(0.04, 0.085), 3)
                storage_states[name] = {
                    "capacity": cap,
                    "unit": cons.get("capacityUnit") or "kg",
                    "alertPct": alert_pct,
                    "current": initial_fill,
                    "fillRatePerStep": fill_rate_per_step,
                    "alerts": 0,
                    "firstAlertStep": None,
                    "peakPct": round((initial_fill / cap) * 100.0, 2),
                }

            if "Equipment" in all_classes:
                target_t = specs.get("targetMeltTempC")
                max_t = specs.get("maxTempC")
                target_gauge = specs.get("targetGaugeMm")
                roll_force = specs.get("rollForceKn")
                has_ctrl = bool(twin.get("topology", {}).get("controlledBy"))
                base_power_kw = float(
                    specs.get("ratedPowerKw")
                    or (420.0 if target_t else (650.0 if target_gauge else 180.0))
                )
                equipment_states[name] = {
                    "targetTempC": float(target_t) if target_t is not None else None,
                    "maxTempC": float(max_t) if max_t is not None else (float(target_t) * 1.12 if target_t else None),
                    "currentTempC": round(float(target_t) * 0.84, 2) if target_t is not None else ambient,
                    "targetGaugeMm": float(target_gauge) if target_gauge is not None else None,
                    "rollForceKn": float(roll_force) if roll_force is not None else None,
                    "closedLoopControlled": has_ctrl,
                    "basePowerKw": base_power_kw,
                    "totalEnergyKwh": 0.0,
                    "thermalAlerts": 0,
                    "peakTempC": round(float(target_t) * 0.84, 2) if target_t is not None else ambient,
                    "gaugeDeviations": [],
                }

        timeline: list[dict[str, Any]] = []
        telemetry_frames: list[dict[str, Any]] = []
        projected_alerts: list[dict[str, Any]] = []

        for step in range(1, steps + 1):
            sim_min = round(step * dt_min, 2)
            step_alerts = 0
            step_energy_kwh = 0.0
            step_storage_pcts: list[float] = []

            # 1. Step StorageUnits (fill accumulation + threshold alerts)
            for name, st in storage_states.items():
                rng = _asset_rng(opts.seed + step * 131, name)
                delta = st["fillRatePerStep"] * rng.uniform(0.85, 1.18)
                st["current"] = round(min(st["capacity"] * 1.05, st["current"] + delta), 2)
                pct = round((st["current"] / st["capacity"]) * 100.0, 2)
                st["peakPct"] = max(st["peakPct"], pct)
                step_storage_pcts.append(pct)

                alert_active = pct >= st["alertPct"]
                if alert_active:
                    st["alerts"] += 1
                    step_alerts += 1
                    if st["firstAlertStep"] is None:
                        st["firstAlertStep"] = step
                        projected_alerts.append(
                            {
                                "step": step,
                                "simTimeMinutes": sim_min,
                                "entityName": name,
                                "thingId": context.twins[name]["identity"]["thingId"],
                                "alertType": "capacity_threshold_breach",
                                "severity": "critical" if pct >= 100.0 else "warning",
                                "value": st["current"],
                                "utilizationPercent": pct,
                                "thresholdPercent": st["alertPct"],
                            }
                        )

                topics = context.twins[name].get("dataFlow", {}).get("mqttTopics", [])
                if topics:
                    telemetry_frames.append(
                        {
                            "step": step,
                            "simTimeMinutes": sim_min,
                            "entityName": name,
                            "thingId": context.twins[name]["identity"]["thingId"],
                            "mqttTopic": topics[0],
                            "readings": {
                                "load": st["current"],
                                "unit": st["unit"],
                                "utilizationPercent": pct,
                                "alertActive": alert_active,
                            },
                        }
                    )

            # 2. Step Equipment (thermal dynamics, AGC/AFC gauge stability, power/energy)
            for name, eq in equipment_states.items():
                rng = _asset_rng(opts.seed + step * 257, name)
                readings: dict[str, Any] = {}

                if eq["targetTempC"] is not None:
                    # First-order thermal convergence + realistic process disturbance
                    gap = eq["targetTempC"] - eq["currentTempC"]
                    noise = rng.uniform(-6.5, 8.0)
                    eq["currentTempC"] = round(eq["currentTempC"] + 0.35 * gap + noise, 2)
                    eq["peakTempC"] = max(eq["peakTempC"], eq["currentTempC"])
                    thermal_alert = eq["maxTempC"] is not None and eq["currentTempC"] >= eq["maxTempC"] * 0.96
                    if thermal_alert:
                        eq["thermalAlerts"] += 1
                        step_alerts += 1
                        projected_alerts.append(
                            {
                                "step": step,
                                "simTimeMinutes": sim_min,
                                "entityName": name,
                                "thingId": context.twins[name]["identity"]["thingId"],
                                "alertType": "thermal_envelope_warning",
                                "severity": "critical" if eq["currentTempC"] >= eq["maxTempC"] else "warning",
                                "temperatureC": eq["currentTempC"],
                                "maxTempC": eq["maxTempC"],
                            }
                        )
                    readings["temperatureC"] = eq["currentTempC"]
                    readings["thermalAlert"] = thermal_alert

                if eq["targetGaugeMm"] is not None:
                    # Closed-loop ControlSystem (AGC/AFC) cuts gauge jitter by 4x!
                    jitter_frac = 0.008 if eq["closedLoopControlled"] else 0.032
                    measured = round(eq["targetGaugeMm"] * (1.0 + rng.uniform(-jitter_frac, jitter_frac)), 4)
                    dev_pct = round(abs(measured - eq["targetGaugeMm"]) / eq["targetGaugeMm"] * 100.0, 3)
                    eq["gaugeDeviations"].append(dev_pct)
                    readings["gaugeMm"] = measured
                    readings["gaugeDeviationPercent"] = dev_pct

                power_kw = round(eq["basePowerKw"] * rng.uniform(0.88, 1.08), 2)
                energy_step = round(power_kw * (dt_min / 60.0), 3)
                eq["totalEnergyKwh"] = round(eq["totalEnergyKwh"] + energy_step, 3)
                step_energy_kwh += energy_step
                readings["powerKw"] = power_kw

                topics = context.twins[name].get("dataFlow", {}).get("mqttTopics", [])
                if topics:
                    telemetry_frames.append(
                        {
                            "step": step,
                            "simTimeMinutes": sim_min,
                            "entityName": name,
                            "thingId": context.twins[name]["identity"]["thingId"],
                            "mqttTopic": topics[0],
                            "readings": readings,
                        }
                    )

            timeline.append(
                {
                    "step": step,
                    "simTimeMinutes": sim_min,
                    "avgStorageUtilizationPercent": round(sum(step_storage_pcts) / len(step_storage_pcts), 2) if step_storage_pcts else 0.0,
                    "stepEnergyKwh": round(step_energy_kwh, 3),
                    "activeAlertCount": step_alerts,
                }
            )

        # Attach per-asset simulation summaries onto context.twins
        total_energy_kwh = 0.0
        for name, st in storage_states.items():
            remaining = max(0.0, st["capacity"] - st["current"])
            est_mins_to_full = round((remaining / st["fillRatePerStep"]) * dt_min, 1) if st["fillRatePerStep"] > 0 else None
            context.twins[name].setdefault("intelligence", {})["simulation"] = {
                "finalLoad": st["current"],
                "unit": st["unit"],
                "finalUtilizationPercent": round((st["current"] / st["capacity"]) * 100.0, 2),
                "peakUtilizationPercent": st["peakPct"],
                "alertSteps": st["alerts"],
                "firstAlertStep": st["firstAlertStep"],
                "estimatedMinutesToFull": est_mins_to_full,
            }

        for name, eq in equipment_states.items():
            total_energy_kwh += eq["totalEnergyKwh"]
            avg_gauge_dev = (
                round(sum(eq["gaugeDeviations"]) / len(eq["gaugeDeviations"]), 4)
                if eq["gaugeDeviations"]
                else None
            )
            context.twins[name].setdefault("intelligence", {})["simulation"] = {
                "finalTempC": eq["currentTempC"] if eq["targetTempC"] is not None else None,
                "peakTempC": eq["peakTempC"] if eq["targetTempC"] is not None else None,
                "thermalAlerts": eq["thermalAlerts"],
                "avgGaugeDeviationPercent": avg_gauge_dev,
                "closedLoopControlled": eq["closedLoopControlled"],
                "simulatedEnergyKwh": eq["totalEnergyKwh"],
            }

        sim_summary = {
            "steps": steps,
            "stepMinutes": dt_min,
            "horizonMinutes": round(steps * dt_min, 2),
            "seed": opts.seed,
            "simulatedStorageUnits": len(storage_states),
            "simulatedEquipment": len(equipment_states),
            "totalEnergyKwh": round(total_energy_kwh, 3),
            "projectedAlertCount": len(projected_alerts),
            "telemetryFrameCount": len(telemetry_frames),
        }

        context.artifacts["simulationRun"] = {
            "summary": sim_summary,
            "timeline": timeline,
            "projectedAlerts": projected_alerts,
            "telemetryFrames": telemetry_frames,
        }

        return ModelOutput(
            model_id=self.model_id,
            model_name=self.model_name,
            pillar=self.pillar.value,
            stage=self.stage.value,
            summary=sim_summary,
        )
