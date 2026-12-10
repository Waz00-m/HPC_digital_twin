from __future__ import annotations

import asyncio
import ipaddress
import json
import logging
import os
import re
import socket
import sqlite3
import ssl
import time
from contextlib import asynccontextmanager, contextmanager, suppress
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, NamedTuple, Optional

import aiomqtt
import yaml
from fastapi import FastAPI, HTTPException
from pydantic import BaseModel, Field, ValidationError

ROOT = Path(__file__).resolve().parent
CONFIG_PATH = Path(os.getenv("SMARTBIN_CONFIG", ROOT / "bins.yaml"))
DB_PATH = Path(os.getenv("SMARTBIN_DB", ROOT / ".data/smartbin.sqlite3"))
MQTT_HOST = os.getenv("MQTT_HOST", "127.0.0.1")
MQTT_PORT = int(os.getenv("MQTT_PORT", "1884"))
MQTT_ENABLED = os.getenv("SMARTBIN_MQTT_ENABLED", "1") != "0"
MQTT_USERNAME = os.getenv("MQTT_USERNAME")
MQTT_PASSWORD = os.getenv("MQTT_PASSWORD")
MQTT_TLS = os.getenv("MQTT_TLS") == "1"
UDP_BIND = os.getenv("SMARTBIN_UDP_BIND", "127.0.0.1")
UDP_PORT = int(os.getenv("SMARTBIN_UDP_PORT") or "0") or None
UDP_GATEWAY = os.getenv("SMARTBIN_UDP_GATEWAY") or None
TELEMETRY_VERBOSE = os.getenv("SMARTBIN_TELEMETRY_VERBOSE") == "1"
INDUSTRIAL_WAREHOUSE = "warehouse-demo-150"
LIVE_SOURCES = {"mqtt-python", "udp-python"}
MAX_DATAGRAM_BYTES = 4096
IDENTITY = re.compile(r"[A-Za-z0-9_.-]{1,100}")
BIN_NUMBER = re.compile(r"(?:bin-)?([0-9]{1,3})", re.IGNORECASE)
FIELD_COMPONENT = re.compile(r"[A-Za-z0-9_-]{1,60}")
GRAM_LINE = re.compile(
    r"(?:\[UDP\]\s*(?:📦\s*)?)?Bin\s*#([0-9]{1,3})\s*\|\s*"
    r"Weight\s*:\s*([+-]?[0-9]+(?:\.[0-9]+)?)\s*g"
    r"(?:\s*\|\s*Timestamp\s*:\s*([^\r\n]{1,40}))?",
    re.IGNORECASE,
)
TELEMETRY_LOG = logging.getLogger("uvicorn.error")


class Reading(NamedTuple):
    warehouse_id: str
    bin_id: str
    weight_kg: float
    observed_at: str | None = None


class UdpFields(NamedTuple):
    bin_path: tuple[str, ...]
    weight_path: tuple[str, ...]
    unit: str


def udp_field_mapping() -> UdpFields | None:
    bin_field = os.getenv("SMARTBIN_UDP_BIN_FIELD", "")
    weight_field = os.getenv("SMARTBIN_UDP_WEIGHT_FIELD", "")
    unit = os.getenv("SMARTBIN_UDP_WEIGHT_UNIT", "")
    if not (bin_field or weight_field or unit):
        return None
    bin_path, weight_path = tuple(bin_field.split(".")), tuple(weight_field.split("."))
    if (unit not in ("g", "kg") or bin_path == weight_path
            or not all(len(path) <= 8 and all(FIELD_COMPONENT.fullmatch(key) for key in path)
                       for path in (bin_path, weight_path))):
        raise ValueError("Set SMARTBIN_UDP_BIN_FIELD and SMARTBIN_UDP_WEIGHT_FIELD to different JSON keys "
                         "or dotted paths, together with SMARTBIN_UDP_WEIGHT_UNIT=g or kg.")
    return UdpFields(bin_path, weight_path, unit)


MISSING_FIELD = object()


def json_field(data: Any, path: tuple[str, ...]) -> Any:
    for key in path:
        data = data.get(key, MISSING_FIELD) if isinstance(data, dict) else MISSING_FIELD
    return data


class BinConfig(BaseModel):
    binId: str = Field(pattern=r"^[A-Za-z0-9_.-]{1,100}$")
    warehouseId: str = Field(pattern=r"^[A-Za-z0-9_.-]{1,100}$")
    capacityKg: float = Field(gt=0)
    alertThresholdPercent: Optional[float] = Field(default=None, gt=0, le=100)
    mqttTopic: str
    initialWeightKg: Optional[float] = Field(default=None, ge=0, le=2_000_000)


class ConfigFile(BaseModel):
    bins: list[BinConfig]


def utc_now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="milliseconds").replace("+00:00", "Z")


@contextmanager
def database():
    DB_PATH.parent.mkdir(parents=True, exist_ok=True)
    con = sqlite3.connect(DB_PATH, timeout=10)
    con.row_factory = sqlite3.Row
    con.execute("PRAGMA journal_mode=WAL")
    con.execute("PRAGMA foreign_keys=ON")
    try:
        yield con
        con.commit()
    except Exception:
        con.rollback()
        raise
    finally:
        con.close()


def load_config() -> list[BinConfig]:
    try:
        document = yaml.safe_load(CONFIG_PATH.read_text(encoding="utf-8"))
        config = ConfigFile.model_validate(document)
    except (OSError, yaml.YAMLError, ValidationError) as exc:
        raise RuntimeError(f"Could not load bin configuration {CONFIG_PATH}: {exc}") from exc
    ids = [item.binId for item in config.bins]
    topics = [item.mqttTopic for item in config.bins]
    if not config.bins or len(ids) != len(set(ids)) or len(topics) != len(set(topics)):
        raise RuntimeError("Bin configuration must contain bins with unique IDs and MQTT topics.")
    for item in config.bins:
        expected = f"smartbin/{item.warehouseId}/{item.binId}/weight"
        if item.mqttTopic != expected:
            raise RuntimeError(f"{item.binId}: topic must match {expected}.")
    return config.bins


def initialize(config: list[BinConfig]) -> None:
    with database() as con:
        con.execute("""CREATE TABLE IF NOT EXISTS bins (
            bin_id TEXT PRIMARY KEY, warehouse_id TEXT NOT NULL, capacity_kg REAL NOT NULL,
            alert_threshold_percent REAL, mqtt_topic TEXT NOT NULL UNIQUE)""")
        con.execute("""CREATE TABLE IF NOT EXISTS readings (
            bin_id TEXT PRIMARY KEY REFERENCES bins(bin_id) ON DELETE CASCADE,
            weight_kg REAL NOT NULL, received_at TEXT NOT NULL, source TEXT NOT NULL)""")
        con.executemany("""INSERT INTO bins VALUES (?, ?, ?, ?, ?)
            ON CONFLICT(bin_id) DO UPDATE SET warehouse_id=excluded.warehouse_id,
            capacity_kg=excluded.capacity_kg, alert_threshold_percent=excluded.alert_threshold_percent,
            mqtt_topic=excluded.mqtt_topic""",
            [(b.binId, b.warehouseId, b.capacityKg, b.alertThresholdPercent, b.mqttTopic) for b in config])
        configured = {b.binId for b in config}
        current = {row[0] for row in con.execute("SELECT bin_id FROM bins")}
        removed = current - configured
        if removed:
            con.executemany("DELETE FROM bins WHERE bin_id=?", [(x,) for x in removed])
        sample_time = utc_now()
        con.executemany("""INSERT OR IGNORE INTO readings (bin_id, weight_kg, received_at, source)
            VALUES (?, ?, ?, 'demo-seed')""",
            [(b.binId, b.initialWeightKg, sample_time) for b in config
             if b.warehouseId != INDUSTRIAL_WAREHOUSE and b.initialWeightKg is not None])


def valid_weight(weight: Any, *, signed: bool = False, grams: bool = False) -> bool:
    limit = 2_000_000_000 if grams else 2_000_000
    return (isinstance(weight, (int, float)) and not isinstance(weight, bool)
            and (-limit if signed else 0) <= weight <= limit)


def record_reading(bin_id: str, warehouse_id: str, weight: float, source: str,
                   received_at: str | None = None) -> bool:
    if not valid_weight(weight, signed=source in LIVE_SOURCES):
        return False
    with database() as con:
        match = con.execute("SELECT warehouse_id FROM bins WHERE bin_id=?", (bin_id,)).fetchone()
        if not match or match["warehouse_id"] != warehouse_id:
            return False
        con.execute("""INSERT INTO readings VALUES (?, ?, ?, ?)
            ON CONFLICT(bin_id) DO UPDATE SET weight_kg=excluded.weight_kg,
            received_at=excluded.received_at, source=excluded.source""",
            (bin_id, weight, received_at or utc_now(), source))
    return True


def source_timestamp(value: Any) -> str | None:
    if not isinstance(value, str) or len(value) > 40:
        return None
    try:
        return datetime.fromisoformat(value).isoformat()
    except ValueError:
        return None


def industrial_bin_id(value: Any) -> str | None:
    if isinstance(value, int) and not isinstance(value, bool):
        number = value
    elif isinstance(value, str) and (match := BIN_NUMBER.fullmatch(value)):
        number = int(match[1])
    else:
        return None
    return f"bin-{number:03}" if 1 <= number <= 150 else None


def json_weight(data: dict[str, Any]) -> float | None:
    fields = [key for key in ("weightKg", "weightGrams", "weightG", "weight_g", "weight") if key in data]
    if len(fields) != 1:
        return None
    field = fields[0]
    unit = data.get("unit")
    expected_unit = ("kg" if field == "weightKg" else "g") if field != "weight" else unit
    if expected_unit not in ("g", "kg") or (unit is not None and unit != expected_unit):
        return None
    weight = data[field]
    grams = expected_unit == "g"
    if not valid_weight(weight, signed=True, grams=grams):
        return None
    return float(weight) / (1000 if grams else 1)


def parse_payload(topic: str, payload: bytes) -> Reading | None:
    match = re.fullmatch(r"smartbin/([A-Za-z0-9_.-]+)/([A-Za-z0-9_.-]+)/weight", topic)
    if not match or len(payload) > MAX_DATAGRAM_BYTES:
        return None
    warehouse_id, bin_id = match.groups()
    try:
        raw = payload.decode("utf-8").strip()
        if raw.startswith("{"):
            data = json.loads(raw)
            if not isinstance(data, dict):
                return None
            bin_fields = [data[key] for key in ("binId", "bin_id", "bin") if key in data]
            if len(bin_fields) > 1:
                return None
            supplied_bin = bin_fields[0] if bin_fields else bin_id
            if warehouse_id == INDUSTRIAL_WAREHOUSE:
                if data.get("simulated") is True:
                    return None
                supplied_bin = industrial_bin_id(supplied_bin)
            if supplied_bin != bin_id or data.get("warehouseId", warehouse_id) != warehouse_id:
                return None
            weight = json_weight(data)
            observed_at = source_timestamp(data.get("timestamp"))
        else:
            weight = float(raw)
            observed_at = None
        if not valid_weight(weight, signed=True):
            return None
        return Reading(warehouse_id, bin_id, float(weight), observed_at)
    except (ValueError, RecursionError):
        return None


def parse_udp_payload(payload: bytes, fields: UdpFields | None = None) -> Reading | None:
    if len(payload) > MAX_DATAGRAM_BYTES:
        return None
    try:
        raw = payload.decode("utf-8").strip()
        if match := GRAM_LINE.fullmatch(raw):
            bin_id = industrial_bin_id(match[1])
            weight = float(match[2])
            if bin_id and valid_weight(weight, signed=True, grams=True):
                return Reading(INDUSTRIAL_WAREHOUSE, bin_id, weight / 1000, source_timestamp(match[3]))
            return None
        data = json.loads(raw)
    except (ValueError, RecursionError):
        return None
    if not isinstance(data, dict):
        return None
    warehouse_id = data.get("warehouseId", INDUSTRIAL_WAREHOUSE)
    if warehouse_id == INDUSTRIAL_WAREHOUSE and data.get("simulated") is True:
        return None
    if fields is not None and warehouse_id == INDUSTRIAL_WAREHOUSE:
        bin_value = json_field(data, fields.bin_path)
        weight = json_field(data, fields.weight_path)
        if bin_value is not MISSING_FIELD and weight is not MISSING_FIELD:
            bin_id = industrial_bin_id(bin_value)
            grams = fields.unit == "g"
            if bin_id is None or not valid_weight(weight, signed=True, grams=grams):
                return None
            return Reading(warehouse_id, bin_id, float(weight) / (1000 if grams else 1),
                           source_timestamp(data.get("timestamp")))
    # The Bangalore gateway's two-field UDP message reports grams.
    if data.keys() == {"id", "weight"}:
        bin_id = industrial_bin_id(data["id"])
        weight = data["weight"]
        if bin_id is None or not valid_weight(weight, signed=True, grams=True):
            return None
        return Reading(INDUSTRIAL_WAREHOUSE, bin_id, float(weight) / 1000)
    bin_fields = [data[key] for key in ("binId", "bin_id", "bin") if key in data]
    if len(bin_fields) != 1:
        return None
    bin_id = industrial_bin_id(bin_fields[0]) if warehouse_id == INDUSTRIAL_WAREHOUSE else bin_fields[0]
    weight = json_weight(data)
    if (not isinstance(warehouse_id, str) or not IDENTITY.fullmatch(warehouse_id)
            or not isinstance(bin_id, str) or not IDENTITY.fullmatch(bin_id)
            or weight is None):
        return None
    return Reading(warehouse_id, bin_id, weight, source_timestamp(data.get("timestamp")))


class IngestionMetrics:
    def __init__(self, transport: str):
        self.transport = transport
        self.accepted = 0
        self.rejected = 0
        self.last_reading_at: str | None = None
        self.last_error_at: dict[str, float] = {}

    def warn(self, reason: str, detail: str) -> None:
        now = time.monotonic()
        if now - self.last_error_at.get(reason, float("-inf")) >= 10:
            self.last_error_at[reason] = now
            TELEMETRY_LOG.warning("[%s] %s (%s)", self.transport, reason, detail)

    def reject(self, reason: str, detail: str) -> None:
        self.rejected += 1
        self.warn(reason, detail)

    def receive(self, reading: Reading | None, peer: str) -> None:
        if reading is None:
            self.reject("Unrecognized reading or missing bin ID or weight unit", peer)
            return
        received_at = utc_now()
        try:
            if not record_reading(reading.bin_id, reading.warehouse_id, reading.weight_kg,
                                  self.transport.lower() + "-python", received_at):
                self.reject("Unknown bin or warehouse", f"{reading.warehouse_id}/{reading.bin_id}")
                return
        except sqlite3.Error as exc:
            self.reject("Could not save telemetry", str(exc))
            return
        self.accepted += 1
        self.last_reading_at = received_at
        if TELEMETRY_VERBOSE or self.accepted == 1:
            TELEMETRY_LOG.info("[%s] %s | Weight: %.2f g | Received: %s%s",
                               self.transport, reading.bin_id, reading.weight_kg * 1000, received_at,
                               f" | Gateway timestamp: {reading.observed_at}" if reading.observed_at else "")

    def snapshot(self) -> dict[str, Any]:
        return {"accepted": self.accepted, "rejected": self.rejected, "lastReadingAt": self.last_reading_at}


class GatewayReceiver(asyncio.DatagramProtocol):
    def __init__(self, gateway: str | None, metrics: IngestionMetrics, fields: UdpFields | None):
        self.gateway = gateway
        self.metrics = metrics
        self.fields = fields

    def datagram_received(self, data: bytes, address: tuple[str, int]) -> None:
        peer = f"{address[0]}:{address[1]}"
        if self.gateway is not None and address[0] != self.gateway:
            self.metrics.reject("Packet from a different gateway address", peer)
            return
        reading = parse_udp_payload(data, self.fields)
        if reading is None and TELEMETRY_VERBOSE:
            peer += f", {len(data)} bytes, starts with {data[:96]!r}"
        self.metrics.receive(reading, peer)


async def mqtt_worker(metrics: IngestionMetrics) -> None:
    global mqtt_connected
    tls_context = ssl.create_default_context() if MQTT_TLS else None
    while True:
        try:
            async with aiomqtt.Client(
                MQTT_HOST, MQTT_PORT, username=MQTT_USERNAME, password=MQTT_PASSWORD, tls_context=tls_context,
            ) as client:
                try:
                    await client.subscribe("smartbin/+/+/weight", qos=1)
                    mqtt_connected = True
                    TELEMETRY_LOG.info("[MQTT] Subscribed to smartbin/+/+/weight at %s:%d", MQTT_HOST, MQTT_PORT)
                    async for message in client.messages:
                        topic = str(message.topic)
                        reading = parse_payload(topic, message.payload)
                        if reading and reading.warehouse_id == INDUSTRIAL_WAREHOUSE and message.retain:
                            metrics.reject("Ignored retained reading while waiting for live input", repr(topic[:160]))
                            continue
                        metrics.receive(reading, repr(topic[:160]))
                finally:
                    mqtt_connected = False
        except asyncio.CancelledError:
            raise
        except (aiomqtt.MqttError, OSError) as exc:
            metrics.warn("Broker unavailable, retrying", f"{MQTT_HOST}:{MQTT_PORT}: {exc}")
            await asyncio.sleep(2)


def fleet_snapshot() -> dict[str, Any]:
    with database() as con:
        rows = con.execute("""SELECT b.*, r.weight_kg, r.received_at, r.source
            FROM bins b LEFT JOIN readings r USING(bin_id)
            ORDER BY b.warehouse_id, b.bin_id""").fetchall()
    warehouse_ids = sorted({row["warehouse_id"] for row in rows})
    warehouses = [{"id": wid, "thingId": f"smartbin:{wid}",
        "name": "Warehouse " + wid.removeprefix("warehouse-").upper()} for wid in warehouse_ids]
    bins = []
    for row in rows:
        capacity, threshold = row["capacity_kg"], row["alert_threshold_percent"]
        reading = row["weight_kg"] is not None and (
            row["warehouse_id"] != INDUSTRIAL_WAREHOUSE or
            (row["source"] in LIVE_SOURCES and
             (ingestion_started_at is None or row["received_at"] >= ingestion_started_at))
        )
        weight = row["weight_kg"] if reading else None
        received_at = row["received_at"] if reading else None
        source = row["source"] if reading else None
        percent = weight / capacity * 100 if reading else None
        limit = capacity * threshold / 100 if threshold is not None else None
        active = (
            weight < 0 or weight >= limit if reading and limit is not None
            else True if reading and weight < 0 else None
        )
        status = ("over-capacity" if weight > capacity else "attention" if active
                  else "unconfigured" if threshold is None else "normal") if reading else "awaiting-reading"
        bins.append({"id": row["bin_id"], "thingId": f"smartbin:{row['bin_id']}",
            "warehouseId": row["warehouse_id"], "capacityKg": capacity,
            "alertThresholdPercent": threshold, "mqttTopic": row["mqtt_topic"],
            "receivedAt": received_at, "source": source, "revision": None,
            "raw": {"weightKg": weight, "receivedAt": received_at, "source": source} if reading else None,
            "hasReading": reading, "status": status,
            **({"weightKg": weight, "weightPercent": percent, "alertThresholdKg": limit,
                "alertActive": active, "unit": "kg"} if reading else {})})
    return {"readAt": utc_now(), "ingestionStartedAt": ingestion_started_at, "warehouses": warehouses, "bins": bins,
        "derivedFrom": "SQLite readings and bins.yaml model configuration",
        "transport": {"available": True, "status": {
            "connected": mqtt_connected, "broker": f"{MQTT_HOST}:{MQTT_PORT}"}}}


mqtt_task: asyncio.Task | None = None
mqtt_connected = False
udp_transport: asyncio.DatagramTransport | None = None
udp_error: str | None = None
ingestion_started_at: str | None = None
mqtt_metrics = IngestionMetrics("MQTT")
udp_metrics = IngestionMetrics("UDP")


def ingestion_status() -> dict[str, Any]:
    return {
        "mqtt": {
            "enabled": MQTT_ENABLED, "connected": mqtt_connected,
            "host": MQTT_HOST if MQTT_ENABLED else None, "port": MQTT_PORT if MQTT_ENABLED else None,
            "tls": MQTT_ENABLED and MQTT_TLS,
            **mqtt_metrics.snapshot(),
        },
        "udp": {
            "enabled": UDP_PORT is not None, "listening": udp_transport is not None,
            "bind": UDP_BIND if UDP_PORT is not None else None, "port": UDP_PORT, "gateway": UDP_GATEWAY,
            "error": udp_error, **udp_metrics.snapshot(),
        },
    }


@asynccontextmanager
async def lifespan(_: FastAPI):
    global mqtt_task, udp_transport, udp_error, ingestion_started_at, mqtt_metrics, udp_metrics
    fields = udp_field_mapping()
    initialize(load_config())
    ingestion_started_at = utc_now()
    mqtt_metrics = IngestionMetrics("MQTT")
    udp_metrics = IngestionMetrics("UDP")
    udp_error = None
    if UDP_PORT is not None:
        if not 1 <= UDP_PORT <= 65535:
            raise ValueError("SMARTBIN_UDP_PORT must be between 1 and 65535.")
        bind = str(ipaddress.IPv4Address(UDP_BIND))
        gateway = str(ipaddress.IPv4Address(UDP_GATEWAY)) if UDP_GATEWAY else None
        try:
            udp_transport, _ = await asyncio.get_running_loop().create_datagram_endpoint(
                lambda: GatewayReceiver(gateway, udp_metrics, fields),
                local_addr=(bind, UDP_PORT), family=socket.AF_INET,
            )
        except OSError as exc:
            udp_error = f"Cannot listen at {bind}:{UDP_PORT}: {exc}"
            TELEMETRY_LOG.error("[UDP] %s. Check whether the old gateway receiver already owns this port.",
                                udp_error)
        else:
            TELEMETRY_LOG.info("[UDP] Listening on %s:%d%s", bind, UDP_PORT,
                               f" for gateway {gateway}" if gateway else "")
            if fields is not None:
                TELEMETRY_LOG.info("[UDP] JSON mapping for Warehouse 1: bin=%s, weight=%s (%s)",
                                   ".".join(fields.bin_path), ".".join(fields.weight_path), fields.unit)
    else:
        TELEMETRY_LOG.info("[UDP] Disabled. Set SMARTBIN_UDP_PORT to the gateway's destination port.")
    if MQTT_ENABLED:
        mqtt_task = asyncio.create_task(mqtt_worker(mqtt_metrics), name="smartbin-mqtt-subscriber")
    try:
        yield
    finally:
        if udp_transport is not None:
            udp_transport.close()
            udp_transport = None
        if mqtt_task is not None:
            mqtt_task.cancel()
            with suppress(asyncio.CancelledError):
                await mqtt_task
            mqtt_task = None


app = FastAPI(title="SmartBin API", version="1.0.0", lifespan=lifespan)


@app.get("/health")
def health() -> dict[str, Any]:
    return {"status": "ok", "ingestion": ingestion_status()}


@app.get("/api/fleet")
def get_fleet() -> dict[str, Any]:
    return fleet_snapshot()


@app.post("/api/readings/{bin_id}")
def post_reading(bin_id: str, body: dict[str, Any]) -> dict[str, Any]:
    weight = body.get("weightKg")
    warehouse = body.get("warehouseId")
    if not valid_weight(weight):
        raise HTTPException(400, "weightKg must be a number from 0 to 2,000,000.")
    if not isinstance(warehouse, str) or not record_reading(bin_id, warehouse, float(weight), "http"):
        raise HTTPException(404, "Unknown bin or warehouse does not match configuration.")
    return {"accepted": True}
