"""Excel (.xlsx) universal ingestor powered by openpyxl.

Supports BOTH workbook layouts automatically:
  1. Single-sheet unified table (columns include `class` / `type` + `name` / `entityId` + properties).
  2. Multi-sheet workbook where each tab name matches an OWL class (e.g., `ManufacturingUnit`,
     `Section`, `MeltingFurnace`, `ScrapBin`, `SmartBin`, `Sensor`, `MQTTEndpoint`).
"""

from __future__ import annotations

from io import BytesIO
from pathlib import Path
from typing import Any

from openpyxl import load_workbook

from industrial_twin_engine.ingestors.base import NormalizedDataset, normalize_flat_rows
from industrial_twin_engine.ontology.manager import OntologyManager


def _sheet_to_dicts(ws: Any) -> list[dict[str, Any]]:
    rows_iter = ws.iter_rows(values_only=True)
    header_row = next(rows_iter, None)
    if not header_row:
        return []
    headers = [str(h).strip() if h is not None else "" for h in header_row]
    if not any(headers):
        return []

    records: list[dict[str, Any]] = []
    for row in rows_iter:
        if row is None or all(cell is None or str(cell).strip() == "" for cell in row):
            continue
        item = {headers[i]: row[i] for i in range(min(len(headers), len(row))) if headers[i]}
        records.append(item)
    return records


def ingest_excel(
    source: Path | str | bytes,
    manager: OntologyManager,
    *,
    source_name: str | None = None,
    column_map: dict[str, str] | None = None,
    sheet_names: list[str] | None = None,
) -> NormalizedDataset:
    """Read an `.xlsx` file or bytes buffer into a NormalizedDataset guided by ``manager``."""
    if isinstance(source, (bytes, bytearray)):
        wb = load_workbook(filename=BytesIO(source), data_only=True, read_only=True)
        label = source_name or "uploaded.xlsx"
    else:
        path = Path(source).resolve()
        if not path.is_file():
            raise FileNotFoundError(f"Excel file not found: {path}")
        wb = load_workbook(filename=str(path), data_only=True, read_only=True)
        label = source_name or path.name

    schema = manager.discover_schema()
    class_lower = {c["name"].lower(): c["name"] for c in schema["classes"]}

    all_records: list[dict[str, Any]] = []
    all_unmapped: set[str] = set()
    all_warnings: list[str] = []

    try:
        selected_sheets = sheet_names or list(wb.sheetnames)
        for sname in selected_sheets:
            if sname.startswith("_") or sname.lower() in ("readme", "notes", "instructions"):
                continue
            ws = wb[sname]
            raw_rows = _sheet_to_dicts(ws)
            if not raw_rows:
                continue

            # If the sheet tab name matches a known OWL class (case-insensitive), use it as default_class!
            default_cls = class_lower.get(sname.strip().lower())
            ds = normalize_flat_rows(
                raw_rows,
                manager,
                source_format="xlsx",
                source_name=f"{label}::{sname}",
                default_class=default_cls,
                column_map=column_map,
            )
            all_records.extend(ds.records)
            all_unmapped.update(ds.unmapped_columns)
            all_warnings.extend(f"[{sname}] {w}" for w in ds.warnings)
    finally:
        wb.close()

    return NormalizedDataset(
        source_format="xlsx",
        source_name=label,
        records=all_records,
        unmapped_columns=sorted(all_unmapped),
        warnings=all_warnings,
    )
