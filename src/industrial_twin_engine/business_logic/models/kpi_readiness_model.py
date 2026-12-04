"""Pillar 4 (Intelligence) — Digital Twin Maturity, KPIs & Eclipse Ditto Payload Builder.

Computes a 0-100 Digital Twin Readiness/Maturity score for every physical asset
(Identity + Topology + Sensors + Telemetry/MQTT + Constraints + Simulation + Ditto
Metadata) and generates preview-ready Eclipse Ditto Thing JSON payloads for Stage 5.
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


class KPIReadinessModel(TwinModel):
    model_id = "kpi_readiness"
    model_name = "Twin Maturity, KPIs & Ditto Payload Synthesizer"
    pillar = ModelPillar.INTELLIGENCE
    stage = ModelStage.PROVISIONING
    order = 100
    description = "Scores Digital Twin maturity (0-100), prepares ML/HPC feature rows, and emits Ditto-ready Thing payloads."

    def execute(self, context: ModelContext) -> ModelOutput:
        maturity_scores: list[int] = []
        ditto_payloads: list[dict[str, Any]] = []
        hpc_feature_rows: list[dict[str, Any]] = []

        for name, twin in context.twins.items():
            ident = twin["identity"]
            topo = twin.get("topology", {})
            df = twin.get("dataFlow", {})
            life = twin.get("lifecycle", {})
            cons = twin.get("constraints", {})
            intel = twin.get("intelligence", {})
            primary = ident["primaryCategory"]

            if primary in ("TelemetryEndpoint", "TwinMetadata"):
                continue

            checks = {
                "hasIdentity": bool(ident.get("entityId")),
                "hasTopology": bool(topo.get("directParent") or topo.get("children")),
                "hasSensorCoverage": bool(topo.get("monitoredBy") or primary == "Sensor"),
                "hasTelemetryEndpoint": bool(df.get("connected")),
                "hasConstraints": bool(cons.get("executableRules")),
                "hasSimulation": "simulation" in intel,
                "hasExplicitDittoMeta": "TwinReadyAsset" in ident["allClasses"],
            }
            score = round(sum(1 for ok in checks.values() if ok) / len(checks) * 100)
            maturity_scores.append(score)

            intel["maturity"] = {
                "score": score,
                "level": (
                    "autonomous_ready"
                    if score >= 85
                    else "connected_twin"
                    if score >= 60
                    else "monitored_twin"
                    if score >= 40
                    else "descriptive_twin"
                ),
                "checks": checks,
            }

            # Build Eclipse Ditto Thing JSON payload (ready for Stage 5 ditto_connector.py!)
            attributes: dict[str, Any] = {
                "entityId": ident["entityId"],
                "displayName": ident["displayName"],
                "industry": context.industry,
                "primaryCategory": primary,
                "owlClasses": ident["assertedClasses"],
                "inferredClasses": ident["inferredClasses"],
                "ontologyIndividualIri": twin["@id"],
                "hierarchyPath": topo.get("hierarchyPath", []),
                "directParent": topo.get("directParent"),
                "operationalState": life.get("operationalState"),
                "criticalityTier": intel.get("criticality", {}).get("tier"),
                "riskScore": intel.get("criticality", {}).get("riskScore"),
                "maturityScore": score,
            }
            if df.get("mqttTopics"):
                attributes["mqttTopic"] = df["mqttTopics"][0]
                attributes["mqttTopics"] = df["mqttTopics"]
            if cons.get("ratedCapacity") is not None:
                attributes["ratedCapacity"] = cons["ratedCapacity"]
                attributes["capacityUnit"] = cons["capacityUnit"]
            if cons.get("alertThresholdPercent") is not None:
                attributes["alertThresholdPercent"] = cons["alertThresholdPercent"]
            if cons.get("domainEngineeringSpecs"):
                attributes["engineeringSpecs"] = cons["domainEngineeringSpecs"]

            thing_doc: dict[str, Any] = {
                "thingId": ident["thingId"],
                "attributes": attributes,
            }
            if ident.get("policyId"):
                thing_doc["policyId"] = ident["policyId"]
            if df.get("telemetryFeatures"):
                thing_doc["features"] = df["telemetryFeatures"]
            ditto_payloads.append(thing_doc)

            if primary in ("Equipment", "StorageUnit", "UtilitySystem", "MaterialHandlingAsset", "SafetyAsset"):
                sim = intel.get("simulation", {})
                hpc_feature_rows.append(
                    {
                        "entityName": name,
                        "thingId": ident["thingId"],
                        "primaryCategory": primary,
                        "assertedClass": ident["assertedClasses"][0] if ident["assertedClasses"] else primary,
                        "isSmartAsset": "SmartAsset" in ident["allClasses"],
                        "isHighTempCritical": "HighTempCriticalEquipment" in ident["allClasses"],
                        "isHighCapacityBin": "HighCapacityBin" in ident["allClasses"],
                        "criticalityTier": intel.get("criticality", {}).get("tier"),
                        "riskScore": intel.get("criticality", {}).get("riskScore"),
                        "maturityScore": score,
                        "ratedCapacity": cons.get("ratedCapacity"),
                        "simulatedEnergyKwh": sim.get("simulatedEnergyKwh"),
                        "finalUtilizationPercent": sim.get("finalUtilizationPercent"),
                        "finalTempC": sim.get("finalTempC"),
                    }
                )

        avg_maturity = round(sum(maturity_scores) / len(maturity_scores), 2) if maturity_scores else 0.0
        context.artifacts["dittoPayloads"] = ditto_payloads
        context.artifacts["hpcFeatureTable"] = hpc_feature_rows

        return ModelOutput(
            model_id=self.model_id,
            model_name=self.model_name,
            pillar=self.pillar.value,
            stage=self.stage.value,
            summary={
                "avg_maturity_score": avg_maturity,
                "ditto_thing_payload_count": len(ditto_payloads),
                "hpc_feature_row_count": len(hpc_feature_rows),
            },
        )
