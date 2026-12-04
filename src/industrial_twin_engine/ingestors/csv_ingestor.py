"""CSV (.csv) universal ingestor with schema-guided property classification."""

from __future__ import annotations

import csv
from io import StringIO
from pathlib import Path

from industrial_twin_engine.ingestors.base import NormalizedDataset, normalize_flat_rows
from industrial_twin_engine.ontology.manager import OntologyManager


def ingest_csv(
    source: Path | str | bytes,
    manager: OntologyManager,
    *,
    source_name: str | None = None,
    default_class: str | None = None,
    column_map: dict[str, str] | None = None,
) -> NormalizedDataset:
    """Read a `.csv` file or bytes buffer into a NormalizedDataset."""
    if isinstance(source, (bytes, bytearray)):
        text = source.decode("utf-8-sig")
        label = source_name or "uploaded.csv"
    else:
        path = Path(source).resolve()
        if not path.is_file():
            raise FileNotFoundError(f"CSV file not found: {path}")
        text = path.read_text(encoding="utf-8-sig")
        label = source_name or path.name

    reader = csv.DictReader(StringIO(text))
    rows = [dict(row) for row in reader]
    return normalize_flat_rows(
        rows,
        manager,
        source_format="csv",
        source_name=label,
        default_class=default_class,
        column_map=column_map,
    )
