"""SQL Catalog & Time-Series Connector (`sql_connector.py` — Stage 5, Layer 5a).

Persists Stage 4 Enriched Digital Twin JSON-LD bundles and Stage 5 validated live
telemetry into indexed relational tables (`pipeline_runs`, `twins`, `topology_edges`,
`telemetry_readings`). Uses zero-setup SQLite locally and exposes clean PostgreSQL /
TimescaleDB DDL for production & HPC deployments.
"""

from __future__ import annotations

from datetime import datetime, timedelta, timezone
import json
from pathlib import Path
import sqlite3
from typing import Any

from industrial_twin_engine.config import PACKAGE_ROOT

DEFAULT_SQLITE_PATH: Path = PACKAGE_ROOT / ".runtime" / "industrial_twins.sqlite3"

SQLITE_SCHEMA_DDL = """
CREATE TABLE IF NOT EXISTS pipeline_runs (
    run_id              INTEGER PRIMARY KEY AUTOINCREMENT,
    industry            TEXT NOT NULL,
    namespace           TEXT NOT NULL,
    created_at          TEXT NOT NULL,
    twin_count          INTEGER NOT NULL,
    models_executed     INTEGER NOT NULL,
    total_energy_kwh    REAL,
    projected_alerts    INTEGER,
    metadata_json       TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS twins (
    thing_id                TEXT PRIMARY KEY,
    entity_name             TEXT NOT NULL,
    entity_id               TEXT NOT NULL,
    display_name            TEXT NOT NULL,
    industry                TEXT NOT NULL,
    primary_category        TEXT NOT NULL,
    asserted_classes_json   TEXT NOT NULL,
    inferred_classes_json   TEXT NOT NULL,
    direct_parent           TEXT,
    hierarchy_path_json     TEXT NOT NULL,
    mqtt_topic              TEXT,
    operational_state       TEXT,
    criticality_tier        TEXT,
    risk_score              INTEGER,
    maturity_score          INTEGER,
    rated_capacity          REAL,
    alert_threshold_percent REAL,
    payload_json            TEXT NOT NULL,
    updated_at              TEXT NOT NULL
);

CREATE INDEX IF NOT EXISTS idx_twins_industry_tier ON twins(industry, criticality_tier);
CREATE INDEX IF NOT EXISTS idx_twins_category ON twins(industry, primary_category);

CREATE TABLE IF NOT EXISTS topology_edges (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    industry    TEXT NOT NULL,
    source_name TEXT NOT NULL,
    relation    TEXT NOT NULL,
    target_name TEXT NOT NULL,
    UNIQUE(industry, source_name, relation, target_name)
);

CREATE INDEX IF NOT EXISTS idx_edges_industry ON topology_edges(industry, relation);

CREATE TABLE IF NOT EXISTS telemetry_readings (
    id              INTEGER PRIMARY KEY AUTOINCREMENT,
    thing_id        TEXT NOT NULL,
    entity_name     TEXT,
    metric          TEXT NOT NULL,
    numeric_value   REAL NOT NULL,
    unit            TEXT,
    quality_flag    TEXT NOT NULL,
    alert_active    INTEGER NOT NULL DEFAULT 0,
    source          TEXT NOT NULL,
    recorded_at     TEXT NOT NULL,
    raw_json        TEXT NOT NULL
);

CREATE INDEX IF NOT EXISTS idx_telemetry_thing_time ON telemetry_readings(thing_id, recorded_at DESC);
CREATE INDEX IF NOT EXISTS idx_telemetry_metric_time ON telemetry_readings(metric, recorded_at DESC);
"""

TIMESCALEDB_DDL = """
-- Production PostgreSQL + TimescaleDB hypertable DDL matching SQLCatalogConnector
CREATE TABLE IF NOT EXISTS telemetry_readings (
    recorded_at     TIMESTAMPTZ NOT NULL,
    thing_id        TEXT NOT NULL,
    entity_name     TEXT,
    metric          TEXT NOT NULL,
    numeric_value   DOUBLE PRECISION NOT NULL,
    unit            TEXT,
    quality_flag    TEXT NOT NULL,
    alert_active    BOOLEAN NOT NULL DEFAULT FALSE,
    source          TEXT NOT NULL,
    raw_json        JSONB NOT NULL
);
SELECT create_hypertable('telemetry_readings', 'recorded_at', if_not_exists => TRUE);
CREATE INDEX IF NOT EXISTS idx_ts_thing_time ON telemetry_readings(thing_id, recorded_at DESC);
"""


class SQLCatalogConnector:
    """SQLite-backed (and TimescaleDB-compatible) asset catalog and telemetry store."""

    def __init__(self, db_path: Path | str = DEFAULT_SQLITE_PATH) -> None:
        self.db_path = Path(db_path).resolve()
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self._init_schema()

    def _connect(self) -> sqlite3.Connection:
        conn = sqlite3.connect(str(self.db_path), timeout=30.0)
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA busy_timeout = 30000")
        return conn

    def _init_schema(self) -> None:
        conn = self._connect()
        try:
            conn.execute("PRAGMA journal_mode = WAL")
            conn.executescript(SQLITE_SCHEMA_DDL)
            conn.commit()
        finally:
            conn.close()

    def clear_industry(self, industry: str) -> dict[str, int]:
        """Remove all twins, topology edges, and telemetry readings for a single industry."""
        conn = self._connect()
        try:
            cur = conn.cursor()
            cur.execute(
                "DELETE FROM telemetry_readings WHERE thing_id IN (SELECT thing_id FROM twins WHERE industry = ?)",
                (industry,),
            )
            telemetry_deleted = cur.rowcount
            cur.execute("DELETE FROM twins WHERE industry = ?", (industry,))
            twins_deleted = cur.rowcount
            cur.execute("DELETE FROM topology_edges WHERE industry = ?", (industry,))
            edges_deleted = cur.rowcount
            conn.commit()
            return {
                "twins_deleted": twins_deleted,
                "edges_deleted": edges_deleted,
                "telemetry_deleted": telemetry_deleted,
            }
        finally:
            conn.close()

    def clear_all(self) -> dict[str, int]:
        """Clear all twins, topology edges, telemetry readings, and pipeline runs from SQL."""
        conn = self._connect()
        try:
            cur = conn.cursor()
            counts = {}
            for table in ("telemetry_readings", "topology_edges", "twins", "pipeline_runs"):
                cur.execute(f"DELETE FROM {table}")
                counts[table] = cur.rowcount
            conn.commit()
            return counts
        finally:
            conn.close()

    def persist_bundle(
        self,
        enriched_bundle: dict[str, Any],
        *,
        include_simulated_telemetry: bool = True,
        replace_industry: bool = False,
        replace_all: bool = False,
    ) -> dict[str, Any]:
        """Persist a Stage 4 Enriched Digital Twin bundle into `pipeline_runs`, `twins`, `topology_edges`, and `telemetry_readings`."""
        meta = enriched_bundle.get("metadata") or {}
        industry = str(meta.get("industry") or "unknown")
        namespace = str(meta.get("namespace") or industry)
        now_dt = datetime.now(timezone.utc)
        now_iso = now_dt.isoformat()

        sim_run = enriched_bundle.get("simulationRun") or {}
        sim_summary = sim_run.get("summary") or {}
        twins_list = enriched_bundle.get("twins") or []
        edges = (enriched_bundle.get("plantTopologyGraph") or {}).get("edges") or []
        sim_frames = sim_run.get("telemetryFrames") or []

        twins_upserted = 0
        edges_upserted = 0
        telemetry_inserted = 0

        if replace_all:
            self.clear_all()
        elif replace_industry:
            self.clear_industry(industry)

        conn = self._connect()
        try:
            cur = conn.cursor()
            cur.execute(
                """
                INSERT INTO pipeline_runs (
                    industry, namespace, created_at, twin_count, models_executed,
                    total_energy_kwh, projected_alerts, metadata_json
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    industry,
                    namespace,
                    now_iso,
                    int(meta.get("twinCount") or len(twins_list)),
                    int(meta.get("modelsExecuted") or 0),
                    sim_summary.get("totalEnergyKwh"),
                    sim_summary.get("projectedAlertCount"),
                    json.dumps(meta),
                ),
            )
            run_id = cur.lastrowid

            for twin in twins_list:
                ident = twin.get("identity") or {}
                topo = twin.get("topology") or {}
                df = twin.get("dataFlow") or {}
                life = twin.get("lifecycle") or {}
                cons = twin.get("constraints") or {}
                intel = twin.get("intelligence") or {}
                crit = intel.get("criticality") or {}
                mat = intel.get("maturity") or {}

                thing_id = ident.get("thingId")
                primary_cat = ident.get("primaryCategory") or "IndustrialEntity"
                # Skip helper metadata nodes (TelemetryEndpoint / TwinMetadata) so they never collide with real asset thing_ids
                if not thing_id or primary_cat in ("TelemetryEndpoint", "TwinMetadata"):
                    continue
                topics = df.get("mqttTopics") or []
                cur.execute(
                    """
                    INSERT INTO twins (
                        thing_id, entity_name, entity_id, display_name, industry,
                        primary_category, asserted_classes_json, inferred_classes_json,
                        direct_parent, hierarchy_path_json, mqtt_topic, operational_state,
                        criticality_tier, risk_score, maturity_score, rated_capacity,
                        alert_threshold_percent, payload_json, updated_at
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                    ON CONFLICT(thing_id) DO UPDATE SET
                        entity_name=excluded.entity_name,
                        display_name=excluded.display_name,
                        primary_category=excluded.primary_category,
                        asserted_classes_json=excluded.asserted_classes_json,
                        inferred_classes_json=excluded.inferred_classes_json,
                        direct_parent=excluded.direct_parent,
                        hierarchy_path_json=excluded.hierarchy_path_json,
                        mqtt_topic=excluded.mqtt_topic,
                        operational_state=excluded.operational_state,
                        criticality_tier=excluded.criticality_tier,
                        risk_score=excluded.risk_score,
                        maturity_score=excluded.maturity_score,
                        rated_capacity=excluded.rated_capacity,
                        alert_threshold_percent=excluded.alert_threshold_percent,
                        payload_json=excluded.payload_json,
                        updated_at=excluded.updated_at
                    """,
                    (
                        thing_id,
                        twin.get("name") or ident.get("entityId") or thing_id,
                        ident.get("entityId") or thing_id,
                        ident.get("displayName") or thing_id,
                        industry,
                        ident.get("primaryCategory") or "IndustrialEntity",
                        json.dumps(ident.get("assertedClasses") or []),
                        json.dumps(ident.get("inferredClasses") or []),
                        topo.get("directParent"),
                        json.dumps(topo.get("hierarchyPath") or []),
                        topics[0] if topics else None,
                        life.get("operationalState"),
                        crit.get("tier"),
                        crit.get("riskScore"),
                        mat.get("score"),
                        cons.get("ratedCapacity"),
                        cons.get("alertThresholdPercent"),
                        json.dumps(twin),
                        now_iso,
                    ),
                )
                twins_upserted += 1

            for edge in edges:
                cur.execute(
                    """
                    INSERT OR IGNORE INTO topology_edges (industry, source_name, relation, target_name)
                    VALUES (?, ?, ?, ?)
                    """,
                    (industry, edge["source"], edge["relation"], edge["target"]),
                )
                edges_upserted += 1

            if include_simulated_telemetry:
                for frame in sim_frames:
                    tid = frame.get("thingId")
                    ename = frame.get("entityName")
                    sim_min = float(frame.get("simTimeMinutes") or 0.0)
                    ts = (now_dt + timedelta(minutes=sim_min)).isoformat()
                    readings = frame.get("readings") or {}
                    unit = readings.get("unit")
                    alert_flag = 1 if (readings.get("alertActive") or readings.get("thermalAlert")) else 0
                    for metric_key in ("load", "temperatureC", "gaugeMm", "powerKw"):
                        val = readings.get(metric_key)
                        if isinstance(val, (int, float)) and not isinstance(val, bool):
                            metric_unit = (
                                unit
                                if metric_key == "load"
                                else "degC"
                                if metric_key == "temperatureC"
                                else "mm"
                                if metric_key == "gaugeMm"
                                else "kW"
                            )
                            cur.execute(
                                """
                                INSERT INTO telemetry_readings (
                                    thing_id, entity_name, metric, numeric_value, unit,
                                    quality_flag, alert_active, source, recorded_at, raw_json
                                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                                """,
                                (
                                    tid,
                                    ename,
                                    metric_key,
                                    float(val),
                                    metric_unit,
                                    "simulated",
                                    alert_flag,
                                    "stage4_simulator",
                                    ts,
                                    json.dumps(frame),
                                ),
                            )
                            telemetry_inserted += 1

            conn.commit()
            return {
                "db_path": str(self.db_path),
                "run_id": run_id,
                "industry": industry,
                "twins_upserted": twins_upserted,
                "edges_processed": edges_upserted,
                "telemetry_rows_inserted": telemetry_inserted,
            }
        finally:
            conn.close()

    def record_telemetry(self, event: dict[str, Any]) -> int:
        """Persist a single runtime-validated telemetry reading into `telemetry_readings`."""
        conn = self._connect()
        try:
            cur = conn.cursor()
            cur.execute(
                """
                INSERT INTO telemetry_readings (
                    thing_id, entity_name, metric, numeric_value, unit,
                    quality_flag, alert_active, source, recorded_at, raw_json
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    str(event["thingId"]),
                    event.get("entityName"),
                    str(event["metric"]),
                    float(event["value"]),
                    event.get("unit"),
                    str(event.get("qualityFlag") or "valid"),
                    1 if event.get("alertActive") else 0,
                    str(event.get("source") or "runtime_mqtt"),
                    str(event["timestamp"]),
                    json.dumps(event),
                ),
            )
            conn.commit()
            return int(cur.lastrowid)
        finally:
            conn.close()

    def list_twins(
        self,
        *,
        industry: str | None = None,
        criticality_tier: str | None = None,
        primary_category: str | None = None,
    ) -> list[dict[str, Any]]:
        clauses: list[str] = []
        params: list[Any] = []
        if industry:
            clauses.append("industry = ?")
            params.append(industry)
        if criticality_tier:
            clauses.append("criticality_tier = ?")
            params.append(criticality_tier)
        if primary_category:
            clauses.append("primary_category = ?")
            params.append(primary_category)
        where = f"WHERE {' AND '.join(clauses)}" if clauses else ""

        conn = self._connect()
        try:
            rows = conn.execute(
                f"SELECT * FROM twins {where} ORDER BY risk_score DESC, thing_id ASC",
                params,
            ).fetchall()
            out: list[dict[str, Any]] = []
            for r in rows:
                d = dict(r)
                d["asserted_classes"] = json.loads(d.pop("asserted_classes_json"))
                d["inferred_classes"] = json.loads(d.pop("inferred_classes_json"))
                d["hierarchy_path"] = json.loads(d.pop("hierarchy_path_json"))
                d.pop("payload_json", None)
                out.append(d)
            return out
        finally:
            conn.close()

    def get_twin(self, thing_id: str) -> dict[str, Any] | None:
        conn = self._connect()
        try:
            row = conn.execute("SELECT payload_json FROM twins WHERE thing_id = ?", (thing_id,)).fetchone()
            return json.loads(row["payload_json"]) if row else None
        finally:
            conn.close()

    def get_telemetry(
        self,
        *,
        thing_id: str | None = None,
        metric: str | None = None,
        limit: int = 200,
    ) -> list[dict[str, Any]]:
        clauses: list[str] = []
        params: list[Any] = []
        if thing_id:
            clauses.append("thing_id = ?")
            params.append(thing_id)
        if metric:
            clauses.append("metric = ?")
            params.append(metric)
        where = f"WHERE {' AND '.join(clauses)}" if clauses else ""
        params.append(max(1, min(10000, int(limit))))

        conn = self._connect()
        try:
            rows = conn.execute(
                f"SELECT id, thing_id, entity_name, metric, numeric_value, unit, quality_flag, alert_active, source, recorded_at "
                f"FROM telemetry_readings {where} ORDER BY recorded_at DESC, id DESC LIMIT ?",
                params,
            ).fetchall()
            return [dict(r) for r in rows]
        finally:
            conn.close()

    def get_topology_edges(self, *, industry: str | None = None) -> list[dict[str, Any]]:
        conn = self._connect()
        try:
            if industry:
                rows = conn.execute(
                    "SELECT industry, source_name, relation, target_name FROM topology_edges WHERE industry = ?",
                    (industry,),
                ).fetchall()
            else:
                rows = conn.execute(
                    "SELECT industry, source_name, relation, target_name FROM topology_edges"
                ).fetchall()
            return [dict(r) for r in rows]
        finally:
            conn.close()

    def get_latest_telemetry_by_thing(self) -> dict[str, dict[str, Any]]:
        """Return the most recent telemetry reading per (thing_id, metric) keyed by thing_id."""
        conn = self._connect()
        try:
            rows = conn.execute(
                """
                SELECT t.thing_id, t.entity_name, t.metric, t.numeric_value, t.unit,
                       t.quality_flag, t.alert_active, t.source, t.recorded_at
                FROM telemetry_readings t
                INNER JOIN (
                    SELECT thing_id, metric, MAX(id) AS max_id
                    FROM telemetry_readings
                    GROUP BY thing_id, metric
                ) latest ON t.id = latest.max_id
                ORDER BY t.thing_id ASC, t.metric ASC
                """
            ).fetchall()
            grouped: dict[str, dict[str, Any]] = {}
            for r in rows:
                d = dict(r)
                grouped.setdefault(d["thing_id"], {})[d["metric"]] = d
            return grouped
        finally:
            conn.close()

    def list_runs(self, *, industry: str | None = None) -> list[dict[str, Any]]:
        conn = self._connect()
        try:
            if industry:
                rows = conn.execute(
                    "SELECT * FROM pipeline_runs WHERE industry = ? ORDER BY run_id DESC",
                    (industry,),
                ).fetchall()
            else:
                rows = conn.execute("SELECT * FROM pipeline_runs ORDER BY run_id DESC").fetchall()
            out: list[dict[str, Any]] = []
            for r in rows:
                d = dict(r)
                d["metadata"] = json.loads(d.pop("metadata_json"))
                out.append(d)
            return out
        finally:
            conn.close()

    def get_catalog_state(self) -> dict[str, Any]:
        """Return a lightweight fingerprint of the onboarded catalog for fast live-sync polling."""
        conn = self._connect()
        try:
            twin_row = conn.execute(
                "SELECT COUNT(*) AS twin_count, MAX(updated_at) AS max_updated_at FROM twins"
            ).fetchone()
            ind_rows = conn.execute(
                "SELECT industry, COUNT(*) AS cnt FROM twins GROUP BY industry ORDER BY industry ASC"
            ).fetchall()
            run_row = conn.execute(
                "SELECT MAX(run_id) AS latest_run_id, MAX(created_at) AS latest_run_at FROM pipeline_runs"
            ).fetchone()
            return {
                "twin_count": int(twin_row["twin_count"] or 0),
                "max_updated_at": twin_row["max_updated_at"],
                "latest_run_id": run_row["latest_run_id"],
                "latest_run_at": run_row["latest_run_at"],
                "industries": [(str(r["industry"]), int(r["cnt"])) for r in ind_rows],
            }
        finally:
            conn.close()
