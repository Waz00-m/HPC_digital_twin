"""Universal data ingestors (.xlsx, .csv, .json, SQLite/SQL DB), smart mapper, and Layer 2B InstantiationPipeline."""

from industrial_twin_engine.ingestors.base import NormalizedDataset, normalize_flat_rows, sanitize_individual_name
from industrial_twin_engine.ingestors.csv_ingestor import ingest_csv
from industrial_twin_engine.ingestors.db_ingestor import ingest_db_connection, ingest_sqlite
from industrial_twin_engine.ingestors.excel_ingestor import ingest_excel
from industrial_twin_engine.ingestors.json_ingestor import ingest_json
from industrial_twin_engine.ingestors.mapper import (
    ColumnSuggestion,
    MappingPreview,
    preview_file_mapping,
    suggest_column_mapping,
)
from industrial_twin_engine.ingestors.pipeline import InstantiationPipeline, PipelineRunResult

__all__ = [
    "NormalizedDataset",
    "normalize_flat_rows",
    "sanitize_individual_name",
    "ColumnSuggestion",
    "MappingPreview",
    "suggest_column_mapping",
    "preview_file_mapping",
    "ingest_excel",
    "ingest_csv",
    "ingest_json",
    "ingest_sqlite",
    "ingest_db_connection",
    "InstantiationPipeline",
    "PipelineRunResult",
]
