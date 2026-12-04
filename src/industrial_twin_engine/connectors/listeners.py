"""Live Runtime Background Listeners (`listeners.py` — Stage 5 / Slide 2 Layer 4).

Provides industry-agnostic, zero-hardcoding runtime ingestion daemons that automatically
discover MQTT topics and Thing specs from the onboarded plant catalog (`SQLCatalogConnector`):
  1. ``MQTTTelemetryListener``: Subscribes to every onboarded asset's concrete MQTT topic
     (whether 5 warehouses x 2 bins OR an Aluminium Foundry), validates every incoming
     message through **Runtime SHACL Gate 2** (`RuntimeTelemetryGuard`), and stores valid
     readings into SQL (`SQLCatalogConnector.record_telemetry`).
  2. ``DittoSSEListener``: Connects to Eclipse Ditto's `/api/2/things` Server-Sent Events
     stream, extracts feature updates (`load`, `thermal`, `rolling`, `telemetry`), runs
     **Runtime SHACL Gate 2**, and stores valid readings into SQL.
  3. ``build_ditto_mqtt_connection_config()``: Dynamically generates Eclipse Ditto native
     MQTT connection JSON from whatever plant is currently onboarded (zero hardcoded topics!).
"""

from __future__ import annotations

import argparse
import base64
from dataclasses import asdict, dataclass, field
from datetime import datetime, timezone
import http.client
import json
import os
import ssl
import threading
import time
from typing import Any
from urllib.parse import urlencode, urlsplit

import paho.mqtt.client as mqtt

from industrial_twin_engine.connectors.runtime_guard import RuntimeGuardDecision, RuntimeTelemetryGuard
from industrial_twin_engine.connectors.sql_connector import DEFAULT_SQLITE_PATH, SQLCatalogConnector


@dataclass
class ListenerStats:
    mode: str
    running: bool = False
    subscribed_topics: list[str] = field(default_factory=list)
    received_count: int = 0
    accepted_count: int = 0
    rejected_count: int = 0
    alert_count: int = 0
    last_event_at: str | None = None
    last_error: str | None = None

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


def _infer_metric_from_topic(topic: str, primary_category: str) -> tuple[str, str | None]:
    low = topic.lower()
    if "temp" in low or "thermal" in low:
        return "temperatureC", "degC"
    if "gauge" in low or "thickness" in low:
        return "gaugeMm", "mm"
    if "power" in low or "energy" in low:
        return "powerKw", "kW"
    if "weight" in low or "load" in low or primary_category == "StorageUnit":
        return "load", "kg"
    return "value", None


def build_ditto_mqtt_connection_config(
    twins: list[dict[str, Any]],
    *,
    connection_id: str = "ite-native-mqtt",
    broker_uri: str = "tcp://ite-mqtt:1883",
    namespace: str | None = None,
    max_sources: int = 4,
) -> dict[str, Any]:
    """Dynamically build an Eclipse Ditto native MQTT 3.1.1 connection payload for ANY onboarded fleet.

    Automatically groups concrete MQTT topics into at most ``max_sources`` sources (matching
    Ditto's default 4-source connection limit) so 5 warehouses x 2 bins OR 100 Aluminium
    assets configure cleanly with zero hardcoded topics.
    """
    routed_twins = [t for t in twins if t.get("mqtt_topic")]
    topics = sorted({str(t["mqtt_topic"]) for t in routed_twins})
    ns = namespace or (
        str(routed_twins[0]["thing_id"]).split(":")[0]
        if routed_twins and ":" in str(routed_twins[0].get("thing_id", ""))
        else "industrial"
    )

    if not topics:
        sources: list[dict[str, Any]] = []
    else:
        bucket_count = max(1, min(max_sources, len(topics)))
        buckets: list[list[str]] = [[] for _ in range(bucket_count)]
        for idx, topic in enumerate(topics):
            buckets[idx % bucket_count].append(topic)

        sources = []
        for idx, addresses in enumerate(buckets, start=1):
            sources.append(
                {
                    "addresses": addresses,
                    "authorizationContext": [f"nginx:ditto"],
                    "qos": 1,
                    "enforcement": {
                        "input": "{{ source:address }}",
                        "filters": addresses,
                    },
                    "headerMapping": {
                        "mqtt.topic": "{{ header:mqtt.topic }}",
                    },
                    "payloadMapping": ["javascript"],
                }
            )

    return {
        "id": connection_id,
        "name": f"Industrial Twin Engine Native MQTT ({ns})",
        "connectionType": "mqtt",
        "connectionStatus": "open",
        "failoverEnabled": True,
        "uri": broker_uri,
        "clientCount": 1,
        "sources": sources,
        "targets": [],
        "specificConfig": {
            "cleanSession": "false",
            "reconnectForRedelivery": "true",
        },
        "metadata": {
            "namespace": ns,
            "topicCount": len(topics),
            "sourceCount": len(sources),
        },
    }


def _strip_ditto_metadata(connection_cfg: dict[str, Any]) -> dict[str, Any]:
    """Remove local-only `metadata` helper block before sending to Ditto Connectivity API."""
    return {k: v for k, v in connection_cfg.items() if k != "metadata"}


def push_ditto_mqtt_connection(
    twins: list[dict[str, Any]],
    *,
    ditto_base_url: str = "http://127.0.0.1:8095",
    devops_username: str = "devops",
    devops_password: str = "foobar",
    broker_uri: str = "tcp://ite-mqtt:1883",
    connection_id: str = "ite-native-mqtt",
    namespace: str | None = None,
    max_sources: int = 4,
    preview: bool = False,
    timeout: int = 15,
) -> dict[str, Any]:
    """Push the dynamically generated MQTT connection config directly to Eclipse Ditto's Connectivity API.

    Replaces hardcoded `configure-ditto.mjs` scripts: idempotently tries `modifyConnection`
    and automatically falls back to `createConnection` when the connection does not yet exist.
    """
    full_cfg = build_ditto_mqtt_connection_config(
        twins,
        connection_id=connection_id,
        broker_uri=broker_uri,
        namespace=namespace,
        max_sources=max_sources,
    )
    connection_payload = _strip_ditto_metadata(full_cfg)
    if preview:
        return {
            "success": True,
            "preview": True,
            "action": "preview",
            "ditto_url": ditto_base_url,
            "connection_id": connection_id,
            "topic_count": full_cfg["metadata"]["topicCount"],
            "source_count": full_cfg["metadata"]["sourceCount"],
            "connection": full_cfg,
        }

    parsed = urlsplit(ditto_base_url.rstrip("/"))
    if parsed.scheme not in ("http", "https") or not parsed.hostname:
        raise ValueError(f"Invalid Ditto base URL: {ditto_base_url!r}")
    if parsed.scheme == "http" and parsed.hostname not in ("localhost", "127.0.0.1", "::1"):
        raise ValueError("Remote Eclipse Ditto endpoints require HTTPS. Plain HTTP is allowed only for loopback.")

    port = parsed.port or (443 if parsed.scheme == "https" else 80)
    token = base64.b64encode(f"{devops_username}:{devops_password}".encode("utf-8")).decode("ascii")
    headers = {
        "Authorization": f"Basic {token}",
        "Content-Type": "application/json",
    }

    def _send_command(cmd_type: str) -> tuple[int, dict[str, Any] | str]:
        envelope = {
            "targetActorSelection": "/system/sharding/connection",
            "headers": {"aggregate": False},
            "piggybackCommand": {
                "type": cmd_type,
                "connection": connection_payload,
            },
        }
        body = json.dumps(envelope).encode("utf-8")
        if parsed.scheme == "https":
            conn: http.client.HTTPConnection = http.client.HTTPSConnection(
                parsed.hostname, port, timeout=timeout, context=ssl.create_default_context()
            )
        else:
            conn = http.client.HTTPConnection(parsed.hostname, port, timeout=timeout)
        try:
            conn.request("POST", "/devops/piggyback/connectivity?timeout=10s", body=body, headers=headers)
            resp = conn.getresponse()
            raw = resp.read().decode("utf-8", errors="replace").strip()
            try:
                parsed_body: dict[str, Any] | str = json.loads(raw) if raw else {}
            except json.JSONDecodeError:
                parsed_body = raw
            return resp.status, parsed_body
        finally:
            conn.close()

    def _inner_status(outer_status: int, resp_body: dict[str, Any] | str) -> int:
        if isinstance(resp_body, dict):
            # Ditto piggyback responses wrap inner status under `?/?` or top-level `status`
            if "status" in resp_body and isinstance(resp_body["status"], int):
                return int(resp_body["status"])
            inner = resp_body.get("?")
            if isinstance(inner, dict):
                inner2 = inner.get("?")
                if isinstance(inner2, dict) and isinstance(inner2.get("status"), int):
                    return int(inner2["status"])
        return outer_status

    action = "modifyConnection"
    outer_status, resp_body = _send_command("connectivity.commands:modifyConnection")
    effective_status = _inner_status(outer_status, resp_body)

    if effective_status == 404 or (
        isinstance(resp_body, dict) and "notfound" in json.dumps(resp_body).lower()
    ):
        action = "createConnection"
        outer_status, resp_body = _send_command("connectivity.commands:createConnection")
        effective_status = _inner_status(outer_status, resp_body)

    ok = 200 <= outer_status < 300 and 200 <= effective_status < 300
    return {
        "success": ok,
        "preview": False,
        "action": action,
        "http_status": outer_status,
        "ditto_status": effective_status,
        "ditto_url": ditto_base_url,
        "connection_id": connection_id,
        "topic_count": full_cfg["metadata"]["topicCount"],
        "source_count": full_cfg["metadata"]["sourceCount"],
        "response": resp_body,
    }


class MQTTTelemetryListener:
    """Dynamic MQTT subscriber that validates every message via SHACL Gate 2 and stores it in SQL."""

    def __init__(
        self,
        sql_store: SQLCatalogConnector,
        guard: RuntimeTelemetryGuard | None = None,
        *,
        broker_host: str = "127.0.0.1",
        broker_port: int = 1885,
        username: str | None = None,
        password: str | None = None,
        industry: str | None = None,
        client_id: str = "ite-mqtt-listener",
    ) -> None:
        self.sql_store = sql_store
        self.guard = guard or RuntimeTelemetryGuard()
        self.broker_host = broker_host
        self.broker_port = int(broker_port)
        self.username = username
        self.password = password
        self.industry = industry
        self.client_id = client_id

        self.topic_routes: dict[str, dict[str, Any]] = {}
        self.stats = ListenerStats(mode="mqtt")
        self._client: mqtt.Client | None = None
        self._lock = threading.Lock()
        self.refresh_routes()

    def refresh_routes(self) -> dict[str, dict[str, Any]]:
        """Reload concrete (mqttTopic -> thingId) routes dynamically from the SQL catalog."""
        twins = self.sql_store.list_twins(industry=self.industry)
        routes: dict[str, dict[str, Any]] = {}
        for t in twins:
            topic = t.get("mqtt_topic")
            if topic:
                routes[str(topic)] = {
                    "thingId": t["thing_id"],
                    "entityName": t["entity_name"],
                    "primaryCategory": t["primary_category"],
                }
        with self._lock:
            self.topic_routes = routes
            self.stats.subscribed_topics = sorted(routes.keys())
        return routes

    def process_raw_message(self, topic: str, payload: bytes | str) -> RuntimeGuardDecision:
        """Parse one MQTT message, run Runtime SHACL Gate 2 + Stage 4 rules, and store if valid."""
        now_iso = datetime.now(timezone.utc).isoformat()
        text = payload.decode("utf-8", errors="replace").strip() if isinstance(payload, (bytes, bytearray)) else str(payload).strip()

        with self._lock:
            route = self.topic_routes.get(topic)
            self.stats.received_count += 1
            self.stats.last_event_at = now_iso

        if route is None:
            # Auto-refresh once in case a new plant was just onboarded!
            self.refresh_routes()
            with self._lock:
                route = self.topic_routes.get(topic)

        default_metric, default_unit = _infer_metric_from_topic(
            topic, route["primaryCategory"] if route else "IndustrialEntity"
        )

        # Parse JSON or plain numeric UTF-8 payload
        event: dict[str, Any] = {
            "thingId": route["thingId"] if route else "",
            "entityName": route["entityName"] if route else None,
            "metric": default_metric,
            "unit": default_unit,
            "timestamp": now_iso,
            "qualityFlag": "valid",
            "mqttTopic": topic,
            "source": "mqtt_listener",
        }
        try:
            parsed_json = json.loads(text)
            if isinstance(parsed_json, dict):
                event["value"] = parsed_json.get("value", parsed_json.get("reading", parsed_json.get("weight")))
                if parsed_json.get("metric"):
                    event["metric"] = str(parsed_json["metric"])
                if parsed_json.get("unit"):
                    event["unit"] = str(parsed_json["unit"])
                if parsed_json.get("timestamp"):
                    event["timestamp"] = str(parsed_json["timestamp"])
                if parsed_json.get("qualityFlag"):
                    event["qualityFlag"] = str(parsed_json["qualityFlag"])
                if parsed_json.get("thingId") and not event["thingId"]:
                    event["thingId"] = str(parsed_json["thingId"])
            elif isinstance(parsed_json, (int, float)) and not isinstance(parsed_json, bool):
                event["value"] = float(parsed_json)
            else:
                event["value"] = parsed_json
        except json.JSONDecodeError:
            event["value"] = text

        twin_spec = self.sql_store.get_twin(event["thingId"]) if event["thingId"] else None
        decision = self.guard.evaluate(event, twin_spec=twin_spec)

        with self._lock:
            if decision.accepted:
                self.sql_store.record_telemetry(decision.normalized_event)
                self.stats.accepted_count += 1
                if decision.rule_alerts:
                    self.stats.alert_count += len(decision.rule_alerts)
            else:
                self.stats.rejected_count += 1

        return decision

    def start(self) -> None:
        """Start the paho-mqtt background network loop subscribed to all discovered topics."""
        self.refresh_routes()
        client = mqtt.Client(mqtt.CallbackAPIVersion.VERSION2, client_id=self.client_id)
        if self.username is not None:
            client.username_pw_set(self.username, self.password)

        def _on_connect(cl: Any, _userdata: Any, _flags: Any, reason_code: Any, _props: Any = None) -> None:
            if reason_code == 0:
                self.refresh_routes()
                for t in self.stats.subscribed_topics:
                    cl.subscribe(t, qos=1)
                with self._lock:
                    self.stats.running = True
                    self.stats.last_error = None
            else:
                with self._lock:
                    self.stats.last_error = f"MQTT connect failed: {reason_code}"

        def _on_message(_cl: Any, _userdata: Any, msg: Any) -> None:
            try:
                self.process_raw_message(msg.topic, msg.payload)
            except Exception as exc:
                with self._lock:
                    self.stats.last_error = str(exc)

        client.on_connect = _on_connect
        client.on_message = _on_message
        client.connect(self.broker_host, self.broker_port, keepalive=60)
        client.loop_start()
        self._client = client
        with self._lock:
            self.stats.running = True

    def stop(self) -> None:
        if self._client is not None:
            try:
                self._client.loop_stop()
                self._client.disconnect()
            finally:
                self._client = None
        with self._lock:
            self.stats.running = False


class DittoSSEListener:
    """Eclipse Ditto `/api/2/things` Server-Sent Events (SSE) listener feeding Gate 2 -> SQL."""

    FEATURE_METRIC_MAP: tuple[tuple[str, str, str, str | None], ...] = (
        ("load", "value", "load", "kg"),
        ("thermal", "temperatureC", "temperatureC", "degC"),
        ("rolling", "gaugeMm", "gaugeMm", "mm"),
        ("telemetry", "lastNumericValue", "value", None),
    )

    def __init__(
        self,
        sql_store: SQLCatalogConnector,
        guard: RuntimeTelemetryGuard | None = None,
        *,
        ditto_origin: str = "http://127.0.0.1:8095",
        username: str = "ditto",
        password: str = "ditto",
        namespace: str | None = None,
    ) -> None:
        parsed = urlsplit(ditto_origin)
        if parsed.scheme not in ("http", "https") or not parsed.hostname:
            raise ValueError(f"Invalid Ditto origin: {ditto_origin!r}")
        if parsed.scheme == "http" and parsed.hostname not in ("localhost", "127.0.0.1", "::1"):
            raise ValueError("Remote Ditto SSE endpoints require HTTPS.")

        self.sql_store = sql_store
        self.guard = guard or RuntimeTelemetryGuard()
        self.ditto_origin = ditto_origin.rstrip("/")
        self._scheme = parsed.scheme
        self._host = parsed.hostname
        self._port = parsed.port or (443 if parsed.scheme == "https" else 80)
        token = base64.b64encode(f"{username}:{password}".encode("utf-8")).decode("ascii")
        self._auth = f"Basic {token}"
        self.namespace = namespace

        self.stats = ListenerStats(mode="ditto_sse")
        self._stop_event = threading.Event()
        self._thread: threading.Thread | None = None
        self._lock = threading.Lock()

    def process_sse_data_line(self, line: str) -> list[RuntimeGuardDecision]:
        """Parse one Ditto SSE `data: {...}` Thing JSON line, validate all numeric features, and store."""
        text = line.strip()
        if text.startswith("data:"):
            text = text[5:].strip()
        if not text or not text.startswith("{"):
            return []

        thing = json.loads(text)
        thing_id = str(thing.get("thingId") or "")
        if not thing_id:
            return []
        if self.namespace and not thing_id.startswith(f"{self.namespace}:"):
            return []

        features = thing.get("features") or {}
        modified = str(thing.get("_modified") or datetime.now(timezone.utc).isoformat())
        twin_spec = self.sql_store.get_twin(thing_id)
        decisions: list[RuntimeGuardDecision] = []

        for feat_name, prop_name, metric_name, default_unit in self.FEATURE_METRIC_MAP:
            feat = features.get(feat_name)
            if not isinstance(feat, dict):
                continue
            props = feat.get("properties") or {}
            if prop_name not in props or props[prop_name] is None:
                continue

            event = {
                "thingId": thing_id,
                "entityName": (twin_spec or {}).get("name"),
                "metric": metric_name,
                "value": props[prop_name],
                "unit": props.get("unit") or default_unit,
                "timestamp": str(props.get("lastReadingAt") or modified),
                "qualityFlag": str(props.get("quality") or "valid"),
                "source": "ditto_sse",
            }
            with self._lock:
                self.stats.received_count += 1
                self.stats.last_event_at = event["timestamp"]

            decision = self.guard.evaluate(event, twin_spec=twin_spec)
            with self._lock:
                if decision.accepted:
                    self.sql_store.record_telemetry(decision.normalized_event)
                    self.stats.accepted_count += 1
                    if decision.rule_alerts:
                        self.stats.alert_count += len(decision.rule_alerts)
                else:
                    self.stats.rejected_count += 1
            decisions.append(decision)

        return decisions

    def _run_loop(self) -> None:
        qs = urlencode({"namespaces": self.namespace}) if self.namespace else ""
        path = f"/api/2/things?{qs}" if qs else "/api/2/things"
        headers = {"Authorization": self._auth, "Accept": "text/event-stream"}

        while not self._stop_event.is_set():
            conn: http.client.HTTPConnection | None = None
            try:
                if self._scheme == "https":
                    conn = http.client.HTTPSConnection(
                        self._host, self._port, timeout=30, context=ssl.create_default_context()
                    )
                else:
                    conn = http.client.HTTPConnection(self._host, self._port, timeout=30)
                conn.request("GET", path, headers=headers)
                resp = conn.getresponse()
                if resp.status >= 400:
                    raise RuntimeError(f"Ditto SSE HTTP {resp.status}")
                with self._lock:
                    self.stats.running = True
                    self.stats.last_error = None
                while not self._stop_event.is_set():
                    raw_line = resp.readline()
                    if not raw_line:
                        break
                    line = raw_line.decode("utf-8", errors="replace")
                    if line.startswith("data:"):
                        self.process_sse_data_line(line)
            except Exception as exc:
                with self._lock:
                    self.stats.last_error = str(exc)
                self._stop_event.wait(3.0)
            finally:
                if conn is not None:
                    conn.close()
        with self._lock:
            self.stats.running = False

    def start(self) -> None:
        self._stop_event.clear()
        self._thread = threading.Thread(target=self._run_loop, name="ite-ditto-sse", daemon=True)
        self._thread.start()

    def stop(self) -> None:
        self._stop_event.set()
        if self._thread is not None:
            self._thread.join(timeout=5.0)
            self._thread = None


def main() -> None:
    parser = argparse.ArgumentParser(description="Industrial Twin Engine live runtime listener daemon.")
    parser.add_argument("--mode", choices=["mqtt", "sse"], default=os.getenv("ITE_LISTENER_MODE", "mqtt"))
    parser.add_argument("--db-path", default=os.getenv("ITE_SQLITE_PATH", str(DEFAULT_SQLITE_PATH)))
    parser.add_argument("--mqtt-host", default=os.getenv("ITE_MQTT_HOST", "127.0.0.1"))
    parser.add_argument("--mqtt-port", type=int, default=int(os.getenv("ITE_MQTT_PORT", "1885")))
    parser.add_argument("--ditto-url", default=os.getenv("ITE_DITTO_URL", "http://127.0.0.1:8095"))
    parser.add_argument("--ditto-user", default=os.getenv("ITE_DITTO_USERNAME", "ditto"))
    parser.add_argument("--ditto-pass", default=os.getenv("ITE_DITTO_PASSWORD", "ditto"))
    parser.add_argument("--industry", default=os.getenv("ITE_INDUSTRY") or None)
    parser.add_argument("--namespace", default=os.getenv("ITE_NAMESPACE") or None)
    args = parser.parse_args()

    sql = SQLCatalogConnector(db_path=args.db_path)
    if args.mode == "mqtt":
        listener: Any = MQTTTelemetryListener(
            sql,
            broker_host=args.mqtt_host,
            broker_port=args.mqtt_port,
            industry=args.industry,
        )
    else:
        listener = DittoSSEListener(
            sql,
            ditto_origin=args.ditto_url,
            username=args.ditto_user,
            password=args.ditto_pass,
            namespace=args.namespace,
        )

    print(f"Starting Industrial Twin Engine {args.mode} listener (db={args.db_path})...")
    listener.start()
    try:
        while True:
            time.sleep(5)
    except KeyboardInterrupt:
        print("Stopping listener...")
        listener.stop()


if __name__ == "__main__":
    main()
