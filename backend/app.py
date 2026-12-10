from __future__ import annotations

import asyncio
import ipaddress
import json
import os
import re
import socket
import sqlite3
import ssl
from contextlib import asynccontextmanager, contextmanager, suppress
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Optional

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
MAX_DATAGRAM_BYTES = 4096
IDENTITY = re.compile(r"[A-Za-z0-9_.-]{1,100}")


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
            [(b.binId, b.initialWeightKg, sample_time) for b in config if b.initialWeightKg is not None])


def valid_weight(weight: Any) -> bool:
    return (isinstance(weight, (int, float)) and not isinstance(weight, bool)
            and 0 <= weight <= 2_000_000)


def record_reading(bin_id: str, warehouse_id: str, weight: float, source: str) -> bool:
    if not valid_weight(weight):
        return False
    with database() as con:
        match = con.execute("SELECT warehouse_id FROM bins WHERE bin_id=?", (bin_id,)).fetchone()
        if not match or match["warehouse_id"] != warehouse_id:
            return False
        con.execute("""INSERT INTO readings VALUES (?, ?, ?, ?)
            ON CONFLICT(bin_id) DO UPDATE SET weight_kg=excluded.weight_kg,
            received_at=excluded.received_at, source=excluded.source""",
            (bin_id, weight, utc_now(), source))
    return True


def parse_payload(topic: str, payload: bytes) -> Optional[tuple[str, str, float]]:
    match = re.fullmatch(r"smartbin/([A-Za-z0-9_.-]+)/([A-Za-z0-9_.-]+)/weight", topic)
    if not match:
        return None
    warehouse_id, bin_id = match.groups()
    try:
        raw = payload.decode("utf-8").strip()
        if raw.startswith("{"):
            data = json.loads(raw)
            if not isinstance(data, dict) or data.get("binId") != bin_id or data.get("warehouseId") != warehouse_id:
                return None
            weight = data.get("weightKg")
        else:
            weight = float(raw)
        if not valid_weight(weight):
            return None
        return warehouse_id, bin_id, float(weight)
    except (ValueError, RecursionError):
        return None


def parse_udp_payload(payload: bytes) -> Optional[tuple[str, str, float]]:
    if len(payload) > MAX_DATAGRAM_BYTES:
        return None
    try:
        data = json.loads(payload.decode("utf-8"))
    except (ValueError, RecursionError):
        return None
    if not isinstance(data, dict):
        return None
    warehouse_id, bin_id, weight = data.get("warehouseId"), data.get("binId"), data.get("weightKg")
    if (not isinstance(warehouse_id, str) or not IDENTITY.fullmatch(warehouse_id)
            or not isinstance(bin_id, str) or not IDENTITY.fullmatch(bin_id)
            or not valid_weight(weight)):
        return None
    return warehouse_id, bin_id, float(weight)


class GatewayReceiver(asyncio.DatagramProtocol):
    def __init__(self, gateway: str | None):
        self.gateway = gateway

    def datagram_received(self, data: bytes, address: tuple[str, int]) -> None:
        if self.gateway is not None and address[0] != self.gateway:
            return
        reading = parse_udp_payload(data)
        if reading is not None:
            warehouse_id, bin_id, weight = reading
            record_reading(bin_id, warehouse_id, weight, "udp-python")


async def mqtt_worker() -> None:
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
                    async for message in client.messages:
                        parsed = parse_payload(str(message.topic), message.payload)
                        if parsed:
                            warehouse_id, bin_id, weight = parsed
                            record_reading(bin_id, warehouse_id, weight, "mqtt-python")
                finally:
                    mqtt_connected = False
        except asyncio.CancelledError:
            raise
        except (aiomqtt.MqttError, OSError):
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
        reading = row["weight_kg"] is not None
        weight = row["weight_kg"]
        percent = weight / capacity * 100 if reading else None
        limit = capacity * threshold / 100 if threshold is not None else None
        active = weight >= limit if reading and limit is not None else None
        status = ("over-capacity" if weight > capacity else "unconfigured" if threshold is None
                  else "attention" if active else "normal") if reading else "awaiting-reading"
        bins.append({"id": row["bin_id"], "thingId": f"smartbin:{row['bin_id']}",
            "warehouseId": row["warehouse_id"], "capacityKg": capacity,
            "alertThresholdPercent": threshold, "mqttTopic": row["mqtt_topic"],
            "receivedAt": row["received_at"], "source": row["source"], "revision": None,
            "raw": {"weightKg": weight, "receivedAt": row["received_at"], "source": row["source"]} if reading else None,
            "hasReading": reading, "status": status,
            **({"weightKg": weight, "weightPercent": percent, "alertThresholdKg": limit,
                "alertActive": active, "unit": "kg"} if reading else {})})
    return {"readAt": utc_now(), "warehouses": warehouses, "bins": bins,
        "derivedFrom": "SQLite readings and bins.yaml model configuration",
        "transport": {"available": True, "status": {
            "connected": mqtt_connected, "broker": f"{MQTT_HOST}:{MQTT_PORT}"}}}


mqtt_task: asyncio.Task | None = None
mqtt_connected = False
udp_transport: asyncio.DatagramTransport | None = None


def ingestion_status() -> dict[str, Any]:
    return {
        "mqtt": {
            "enabled": MQTT_ENABLED, "connected": mqtt_connected,
            "host": MQTT_HOST if MQTT_ENABLED else None, "port": MQTT_PORT if MQTT_ENABLED else None,
            "tls": MQTT_ENABLED and MQTT_TLS,
        },
        "udp": {
            "enabled": UDP_PORT is not None, "listening": udp_transport is not None,
            "bind": UDP_BIND if UDP_PORT is not None else None, "port": UDP_PORT, "gateway": UDP_GATEWAY,
        },
    }


@asynccontextmanager
async def lifespan(_: FastAPI):
    global mqtt_task, udp_transport
    initialize(load_config())
    if UDP_PORT is not None:
        if not 1 <= UDP_PORT <= 65535:
            raise ValueError("SMARTBIN_UDP_PORT must be between 1 and 65535.")
        bind = str(ipaddress.IPv4Address(UDP_BIND))
        gateway = str(ipaddress.IPv4Address(UDP_GATEWAY)) if UDP_GATEWAY else None
        udp_transport, _ = await asyncio.get_running_loop().create_datagram_endpoint(
            lambda: GatewayReceiver(gateway), local_addr=(bind, UDP_PORT), family=socket.AF_INET,
        )
    if MQTT_ENABLED:
        mqtt_task = asyncio.create_task(mqtt_worker(), name="smartbin-mqtt-subscriber")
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
