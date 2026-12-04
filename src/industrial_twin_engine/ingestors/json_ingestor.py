"""JSON (.json) universal ingestor supporting flat arrays, `{"records": [...]}`, and grouped-by-class objects."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from industrial_twin_engine.ingestors.base import NormalizedDataset, normalize_flat_rows
from industrial_twin_engine.ontology.manager import OntologyManager


def ingest_json(
    source: Path | str | bytes | dict[str, Any] | list[dict[str, Any]],
    manager: OntologyManager,
    *,
    source_name: str | None = None,
    default_class: str | None = None,
    column_map: dict[str, str] | None = None,
) -> NormalizedDataset:
    """Read a `.json` file, bytes buffer, or Python payload into a NormalizedDataset."""
    if isinstance(source, (dict, list)):
        payload = source
        label = source_name or "payload.json"
    elif isinstance(source, (bytes, bytearray)):
        payload = json.loads(source.decode("utf-8-sig"))
        label = source_name or "uploaded.json"
    else:
        path = Path(source).resolve()
        if not path.is_file():
            raise FileNotFoundError(f"JSON file not found: {path}")
        payload = json.loads(path.read_text(encoding="utf-8-sig"))
        label = source_name or path.name

    if isinstance(payload, list):
        return normalize_flat_rows(
            payload,
            manager,
            source_format="json",
            source_name=label,
            default_class=default_class,
            column_map=column_map,
        )

    if isinstance(payload, dict):
        if "records" in payload and isinstance(payload["records"], list):
            return normalize_flat_rows(
                payload["records"],
                manager,
                source_format="json",
                source_name=label,
                default_class=default_class,
                column_map=column_map,
            )

        # Grouped-by-class format: {"MeltingFurnace": [...], "SmartBin": [...], ...}
        schema = manager.discover_schema()
        class_lower = {c["name"].lower(): c["name"] for c in schema["classes"]}
        all_records: list[dict[str, Any]] = []
        all_unmapped: set[str] = set()
        all_warnings: list[str] = []

        for key, value in payload.items():
            if key.startswith("$") or key.startswith("_") or key in ("metadata", "version", "domain"):
                continue
            if not isinstance(value, list):
                continue
            cls_name = class_lower.get(key.strip().lower(), key)
            ds = normalize_flat_rows(
                value,
                manager,
                source_format="json",
                source_name=f"{label}::{key}",
                default_class=cls_name,
                column_map=column_map,
            )
            all_records.extend(ds.records)
            all_unmapped.update(ds.unmapped_columns)
            all_warnings.extend(f"[{key}] {w}" for w in ds.warnings)

        return NormalizedDataset(
            source_format="json",
            source_name=label,
            records=all_records,
            unmapped_columns=sorted(all_unmapped),
            warnings=all_warnings,
        )

    raise ValueError(f"Unsupported JSON root type: {type(payload).__name__}.")
