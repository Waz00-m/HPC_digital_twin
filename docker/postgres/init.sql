-- PostgreSQL + TimescaleDB initialization schema for Industrial Twin Engine (Layer 5a)
CREATE EXTENSION IF NOT EXISTS timescaledb;

CREATE TABLE IF NOT EXISTS pipeline_runs (
    run_id              BIGSERIAL PRIMARY KEY,
    industry            TEXT NOT NULL,
    namespace           TEXT NOT NULL,
    created_at          TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    twin_count          INTEGER NOT NULL,
    models_executed     INTEGER NOT NULL,
    total_energy_kwh    DOUBLE PRECISION,
    projected_alerts    INTEGER,
    metadata_json       JSONB NOT NULL
);

CREATE TABLE IF NOT EXISTS twins (
    thing_id                TEXT PRIMARY KEY,
    entity_name             TEXT NOT NULL,
    entity_id               TEXT NOT NULL,
    display_name            TEXT NOT NULL,
    industry                TEXT NOT NULL,
    primary_category        TEXT NOT NULL,
    asserted_classes_json   JSONB NOT NULL,
    inferred_classes_json   JSONB NOT NULL,
    direct_parent           TEXT,
    hierarchy_path_json     JSONB NOT NULL,
    mqtt_topic              TEXT,
    operational_state       TEXT,
    criticality_tier        TEXT,
    risk_score              INTEGER,
    maturity_score          INTEGER,
    rated_capacity          DOUBLE PRECISION,
    alert_threshold_percent DOUBLE PRECISION,
    payload_json            JSONB NOT NULL,
    updated_at              TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE INDEX IF NOT EXISTS idx_twins_industry_tier ON twins(industry, criticality_tier);
CREATE INDEX IF NOT EXISTS idx_twins_category ON twins(industry, primary_category);

CREATE TABLE IF NOT EXISTS topology_edges (
    id          BIGSERIAL PRIMARY KEY,
    industry    TEXT NOT NULL,
    source_name TEXT NOT NULL,
    relation    TEXT NOT NULL,
    target_name TEXT NOT NULL,
    UNIQUE(industry, source_name, relation, target_name)
);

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
CREATE INDEX IF NOT EXISTS idx_ts_metric_time ON telemetry_readings(metric, recorded_at DESC);
