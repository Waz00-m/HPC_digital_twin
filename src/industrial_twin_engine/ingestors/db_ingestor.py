"""SQL Database Ingestor (`db_ingestor.py`) supporting SQLite and any PEP 249 DB-API 2.0 connection.

Allows existing plant databases (SQLite, PostgreSQL, TimescaleDB, MySQL, ERP exports)
to feed directly into Layer 2B OWL instantiation, HermiT/Pellet reasoning, `.ttl`/`.jsonld`
projection, and `pyshacl` Gate 1 validation using the exact same normalized pipeline as
Excel, CSV, and JSON uploads.
"""

from __future__ import annotations

from pathlib import Path
import re
import sqlite3
from typing import Any

from industrial_twin_engine.ingestors.base import NormalizedDataset, normalize_flat_rows
from industrial_twin_engine.ingestors.mapper import suggest_column_mapping
from industrial_twin_engine.ontology.manager import OntologyManager

SAFE_SQL_IDENT_RE = re.compile(r"^[A-Za-z_][A-Za-z0-9_]*$")


def _validate_sql_identifier(ident: str) -> str:
    if not SAFE_SQL_IDENT_RE.fullmatch(ident):
        raise ValueError(f"Unsafe SQL table identifier: {ident!r}")
    return ident


def _cursor_rows_to_dicts(cursor: Any) -> list[dict[str, Any]]:
    columns = [desc[0] for desc in (cursor.description or [])]
    if not columns:
        return []
    return [dict(zip(columns, row)) for row in cursor.fetchall()]


def ingest_db_connection(
    conn: Any,
    manager: OntologyManager,
    *,
    queries: list[dict[str, Any]],
    source_name: str = "sql_database",
    column_map: dict[str, str] | None = None,
    auto_map: bool = False,
    min_confidence: float = 0.75,
) -> NormalizedDataset:
    """Ingest rows from ANY PEP 249 DB-API 2.0 connection (SQLite, PostgreSQL, MySQL, etc.).

    Args:
        conn: Open DB-API 2.0 connection supporting ``conn.cursor()``.
        manager: Loaded ``OntologyManager`` (Layer 1 + Layer 2A).
        queries: List of dicts, each containing:
            - ``sql``: read-only SELECT statement (e.g. ``SELECT * FROM melting_furnaces``)
            - ``default_class`` (optional): OWL class name for rows returned by this query
            - ``params`` (optional): query parameters tuple/list
            - ``label`` (optional): friendly source tag for warnings
    """
    all_records: list[dict[str, Any]] = []
    all_unmapped: set[str] = set()
    all_warnings: list[str] = []

    for idx, qspec in enumerate(queries):
        sql = str(qspec["sql"]).strip()
        if not sql.lower().startswith("select "):
            raise ValueError(f"Only read-only SELECT queries are allowed in db_ingestor (query #{idx}).")
        params = qspec.get("params") or ()
        default_cls = qspec.get("default_class")
        tag = qspec.get("label") or default_cls or f"query_{idx}"

        cursor = conn.cursor()
        try:
            cursor.execute(sql, params)
            rows = _cursor_rows_to_dicts(cursor)
        finally:
            cursor.close()

        if not rows:
            continue

        effective_map = dict(column_map or {})
        if auto_map:
            headers = list(rows[0].keys())
            _, suggested_map, _ = suggest_column_mapping(headers, manager, min_confidence=min_confidence)
            # Explicit column_map overrides auto-suggested entries
            merged = dict(suggested_map)
            merged.update(effective_map)
            effective_map = merged

        ds = normalize_flat_rows(
            rows,
            manager,
            source_format="sql",
            source_name=f"{source_name}::{tag}",
            default_class=default_cls,
            column_map=effective_map,
        )
        all_records.extend(ds.records)
        all_unmapped.update(ds.unmapped_columns)
        all_warnings.extend(f"[{tag}] {w}" for w in ds.warnings)

    return NormalizedDataset(
        source_format="sql",
        source_name=source_name,
        records=all_records,
        unmapped_columns=sorted(all_unmapped),
        warnings=all_warnings,
    )


def ingest_sqlite(
    db_path: Path | str,
    manager: OntologyManager,
    *,
    tables: list[str] | None = None,
    table_class_map: dict[str, str] | None = None,
    sql_queries: list[dict[str, Any]] | None = None,
    column_map: dict[str, str] | None = None,
    auto_map: bool = False,
    min_confidence: float = 0.75,
) -> NormalizedDataset:
    """Ingest plant records directly from a local SQLite database file (read-only mode)."""
    resolved = Path(db_path).resolve()
    if not resolved.is_file():
        raise FileNotFoundError(f"SQLite database not found: {resolved}")

    schema = manager.discover_schema()
    class_lower = {c["name"].lower(): c["name"] for c in schema["classes"]}
    explicit_class_map = {k.strip(): v.strip() for k, v in (table_class_map or {}).items()}

    conn = sqlite3.connect(f"file:{resolved}?mode=ro", uri=True)
    try:
        queries: list[dict[str, Any]] = list(sql_queries or [])
        if not queries:
            if tables is None:
                cur = conn.cursor()
                cur.execute(
                    "SELECT name FROM sqlite_master WHERE type='table' AND name NOT LIKE 'sqlite_%' ORDER BY name"
                )
                selected_tables = [r[0] for r in cur.fetchall()]
                cur.close()
            else:
                selected_tables = list(tables)

            for tbl in selected_tables:
                safe_tbl = _validate_sql_identifier(tbl)
                # Resolve OWL class: explicit map -> exact/lowercase match -> singularized match
                default_cls = explicit_class_map.get(safe_tbl)
                if default_cls is None:
                    low = safe_tbl.lower()
                    no_under = low.replace("_", "")
                    singular = no_under[:-1] if no_under.endswith("s") else no_under
                    default_cls = (
                        class_lower.get(low)
                        or class_lower.get(no_under)
                        or class_lower.get(singular)
                    )
                queries.append(
                    {
                        "sql": f'SELECT * FROM "{safe_tbl}"',
                        "default_class": default_cls,
                        "label": safe_tbl,
                    }
                )

        return ingest_db_connection(
            conn,
            manager,
            queries=queries,
            source_name=resolved.name,
            column_map=column_map,
            auto_map=auto_map,
            min_confidence=min_confidence,
        )
    finally:
        conn.close()
