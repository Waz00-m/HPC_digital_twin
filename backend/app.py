from __future__ import annotations

import asyncio
import json
import math
import os
import re
import sqlite3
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


def record_reading(bin_id: str, warehouse_id: str, weight: float, source: str) -> bool:
    if not math.isfinite(weight) or weight < 0 or weight > 2_000_000:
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
            if data.get("binId") != bin_id or data.get("warehouseId") != warehouse_id:
                return None
            weight = data.get("weightKg")
        else:
            weight = float(raw)
        if isinstance(weight, bool) or not isinstance(weight, (int, float)) or not math.isfinite(weight):
            return None
        return warehouse_id, bin_id, float(weight)
    except (UnicodeDecodeError, ValueError, TypeError, json.JSONDecodeError):
        return None


async def mqtt_worker() -> None:
    global mqtt_connected
    while True:
        try:
            async with aiomqtt.Client(MQTT_HOST, MQTT_PORT) as client:
                mqtt_connected = True
                try:
                    await client.subscribe("smartbin/+/+/weight", qos=1)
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


@asynccontextmanager
async def lifespan(_: FastAPI):
    global mqtt_task
    initialize(load_config())
    mqtt_task = asyncio.create_task(mqtt_worker(), name="smartbin-mqtt-subscriber")
    try:
        yield
    finally:
        mqtt_task.cancel()
        with suppress(asyncio.CancelledError):
            await mqtt_task
        mqtt_task = None


app = FastAPI(title="SmartBin API", version="1.0.0", lifespan=lifespan)


@app.get("/health")
def health() -> dict[str, str]:
    return {"status": "ok"}


@app.get("/api/fleet")
def get_fleet() -> dict[str, Any]:
    return fleet_snapshot()


@app.post("/api/readings/{bin_id}")
def post_reading(bin_id: str, body: dict[str, Any]) -> dict[str, Any]:
    weight = body.get("weightKg")
    warehouse = body.get("warehouseId")
    if isinstance(weight, bool) or not isinstance(weight, (int, float)) or not math.isfinite(weight) or weight < 0 or weight > 2_000_000:
        raise HTTPException(400, "weightKg must be a number from 0 to 2,000,000.")
    if not isinstance(warehouse, str) or not record_reading(bin_id, warehouse, float(weight), "http"):
        raise HTTPException(404, "Unknown bin or warehouse does not match configuration.")
    return {"accepted": True}
