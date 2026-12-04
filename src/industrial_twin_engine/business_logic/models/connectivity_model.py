"""Pillar 2 (Data Flow) — MQTT & Industrial Protocol Connectivity Model.

Resolves every `TelemetryEndpoint` (MQTT, OPC-UA, Modbus, HTTP) attached to assets
or sensors, builds concrete per-twin endpoint profiles, and emits a plant-wide
`mqttRoutingManifest` ready for Eclipse Ditto native MQTT connectivity and brokers.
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


class ConnectivityModel(TwinModel):
    model_id = "connectivity"
    model_name = "MQTT & Industrial Protocol Connectivity Model"
    pillar = ModelPillar.DATA_FLOW
    stage = ModelStage.PROVISIONING
    order = 40
    description = "Extracts MQTT/OPC-UA/Modbus/HTTP endpoints and generates a concrete Eclipse Ditto MQTT routing manifest."

    def execute(self, context: ModelContext) -> ModelOutput:
        raw_individuals: dict[str, dict[str, Any]] = context.artifacts.get("_raw_individuals", {})
        mqtt_routes: list[dict[str, Any]] = []
        connected_count = 0

        for name, twin in context.twins.items():
            info = raw_individuals.get(name, {})
            op = info.get("object_properties", {})
            dp = info.get("data_properties", {})

            endpoints: list[dict[str, Any]] = []
            mqtt_topics: list[str] = []

            # Direct inline mqttTopic on the entity itself
            if dp.get("mqttTopic"):
                topic = str(dp["mqttTopic"])
                mqtt_topics.append(topic)
                endpoints.append(
                    {
                        "endpointName": f"{name}_inline_mqtt",
                        "protocol": str(dp.get("protocol") or "MQTT"),
                        "mqttTopic": topic,
                        "brokerUrl": dp.get("brokerUrl"),
                        "qosLevel": int(dp["qosLevel"]) if dp.get("qosLevel") is not None else 1,
                        "payloadFormat": str(dp.get("payloadFormat") or "json"),
                    }
                )

            # Linked TelemetryEndpoint individuals via hasEndpoint
            for ep_name in op.get("hasEndpoint") or []:
                ep_info = raw_individuals.get(ep_name, {})
                ep_dp = ep_info.get("data_properties", {})
                ep_classes = ep_info.get("all_classes", [])
                protocol = str(
                    ep_dp.get("protocol")
                    or ("MQTT" if "MQTTEndpoint" in ep_classes else "OPC-UA" if "OPCUAEndpoint" in ep_classes else "Modbus" if "ModbusEndpoint" in ep_classes else "HTTP")
                )
                topic = ep_dp.get("mqttTopic")
                if topic:
                    mqtt_topics.append(str(topic))
                endpoints.append(
                    {
                        "endpointName": ep_name,
                        "protocol": protocol,
                        "mqttTopic": str(topic) if topic else None,
                        "brokerUrl": ep_dp.get("brokerUrl"),
                        "qosLevel": int(ep_dp["qosLevel"]) if ep_dp.get("qosLevel") is not None else 1,
                        "payloadFormat": str(ep_dp.get("payloadFormat") or "json"),
                    }
                )

            # Compute effective sampling cadence (entity or attached sensors)
            sampling_sec = dp.get("samplingIntervalSec")
            if sampling_sec is None:
                sensor_intervals = [
                    float(raw_individuals[s]["data_properties"]["samplingIntervalSec"])
                    for s in twin.get("topology", {}).get("monitoredBy", [])
                    if s in raw_individuals and raw_individuals[s]["data_properties"].get("samplingIntervalSec") is not None
                ]
                if sensor_intervals:
                    sampling_sec = min(sensor_intervals)

            is_connected = len(endpoints) > 0
            if is_connected:
                connected_count += 1
                for ep in endpoints:
                    if ep.get("mqttTopic") and twin["identity"]["primaryCategory"] != "TelemetryEndpoint":
                        mqtt_routes.append(
                            {
                                "entityName": name,
                                "thingId": twin["identity"]["thingId"],
                                "category": twin["identity"]["primaryCategory"],
                                "mqttTopic": ep["mqttTopic"],
                                "qosLevel": ep["qosLevel"],
                                "payloadFormat": ep["payloadFormat"],
                                "samplingIntervalSec": sampling_sec,
                            }
                        )

            twin["dataFlow"] = {
                "connected": is_connected,
                "endpoints": endpoints,
                "mqttTopics": sorted(set(mqtt_topics)),
                "samplingIntervalSec": float(sampling_sec) if sampling_sec is not None else None,
                "gateway": (op.get("managedByGateway") or [None])[0],
            }

        context.artifacts["mqttRoutingManifest"] = {
            "route_count": len(mqtt_routes),
            "routes": sorted(mqtt_routes, key=lambda r: r["mqttTopic"]),
        }

        return ModelOutput(
            model_id=self.model_id,
            model_name=self.model_name,
            pillar=self.pillar.value,
            stage=self.stage.value,
            summary={
                "connected_entities": connected_count,
                "mqtt_route_count": len(mqtt_routes),
            },
        )
