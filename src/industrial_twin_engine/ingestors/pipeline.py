"""End-to-end Layer 2B InstantiationPipeline:
Data Upload (.xlsx / .csv / .json) OR SQL Database (SQLite / DB-API 2.0)
-> Smart Column Mapping (mapper.py)
-> OntologyManager (Layer 1 + Layer 2A + Layer 2B)
-> OWL 2 DL Reasoning (HermiT / Pellet)
-> rdflib (.owl / .ttl / .jsonld)
-> pySHACL Gate 1.
"""

from __future__ import annotations

from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Any

from industrial_twin_engine.config import (
    CORE_ONTOLOGY_OWL_PATH,
    INSTANCES_ONTOLOGY_DIR,
    ReasonerConfig,
)
from industrial_twin_engine.ingestors.base import NormalizedDataset
from industrial_twin_engine.ingestors.csv_ingestor import ingest_csv
from industrial_twin_engine.ingestors.db_ingestor import ingest_db_connection, ingest_sqlite
from industrial_twin_engine.ingestors.excel_ingestor import ingest_excel
from industrial_twin_engine.ingestors.json_ingestor import ingest_json
from industrial_twin_engine.ingestors.mapper import preview_file_mapping
from industrial_twin_engine.ontology.domains.registry import get_domain_spec
from industrial_twin_engine.ontology.manager import BatchInstantiationReport, OntologyManager
from industrial_twin_engine.ontology.reasoner import ReasoningReport
from industrial_twin_engine.ontology.shacl_validator import ValidationReport


@dataclass
class PipelineRunResult:
    domain: str
    source_format: str
    source_name: str
    instance_iri: str
    ingested_record_count: int
    unmapped_columns: list[str]
    ingest_warnings: list[str]
    instantiation: dict[str, Any]
    reasoning: dict[str, Any]
    validation: dict[str, Any]
    artifacts: dict[str, str] = field(default_factory=dict)
    applied_column_map: dict[str, str] = field(default_factory=dict)

    @property
    def ready_for_business_logic(self) -> bool:
        return (
            bool(self.instantiation.get("success"))
            and bool(self.reasoning.get("consistent"))
            and bool(self.validation.get("conforms"))
        )

    def to_dict(self) -> dict[str, Any]:
        out = asdict(self)
        out["ready_for_business_logic"] = self.ready_for_business_logic
        return out


def _ingest_by_suffix(
    source: Path | str | bytes,
    filename: str,
    manager: OntologyManager,
    *,
    column_map: dict[str, str] | None = None,
    default_class: str | None = None,
) -> NormalizedDataset:
    suffix = Path(filename).suffix.lower()
    if suffix in (".xlsx", ".xlsm"):
        return ingest_excel(source, manager, source_name=filename, column_map=column_map)
    if suffix == ".csv":
        return ingest_csv(
            source,
            manager,
            source_name=filename,
            default_class=default_class,
            column_map=column_map,
        )
    if suffix in (".json", ".jsonld"):
        return ingest_json(
            source,
            manager,
            source_name=filename,
            default_class=default_class,
            column_map=column_map,
        )
    raise ValueError(f"Unsupported upload format '{suffix}'. Supported formats: .xlsx, .csv, .json.")


class InstantiationPipeline:
    """Orchestrates Layer 1 + Layer 2A + Layer 2B ingestion, reasoning, RDF export, and SHACL Gate 1."""

    def __init__(self, core_owl_path: Path | str = CORE_ONTOLOGY_OWL_PATH) -> None:
        self.core_owl_path = Path(core_owl_path).resolve()

    def _prepare_manager(
        self,
        *,
        domain: str,
        domain_owl_override: Path | str | None = None,
        domain_shapes_override: list[Path | str] | None = None,
    ) -> tuple[OntologyManager, list[Path | str]]:
        mgr = OntologyManager(core_owl_path=self.core_owl_path)
        domain_shapes: list[Path | str] = []
        if domain_owl_override is not None:
            mgr.load_domain_ontology(domain_owl_override)
            if domain_shapes_override:
                domain_shapes.extend(domain_shapes_override)
        else:
            spec = get_domain_spec(domain)
            mgr.load_domain_ontology(spec.schema_owl_path)
            if spec.shapes_path is not None:
                domain_shapes.append(spec.shapes_path)
            if domain_shapes_override:
                domain_shapes.extend(domain_shapes_override)
        return mgr, domain_shapes

    def _execute_dataset(
        self,
        mgr: OntologyManager,
        dataset: NormalizedDataset,
        *,
        domain: str,
        domain_shapes: list[Path | str],
        output_dir: Path | str | None,
        stem: str,
        instance_iri: str | None,
        reasoner_config: ReasonerConfig | None,
        applied_column_map: dict[str, str] | None = None,
    ) -> tuple[PipelineRunResult, OntologyManager]:
        iri = instance_iri or f"http://industrial-twin.org/ontology/instances/{stem}"
        mgr.create_instance_ontology(
            iri,
            label=f"{domain.title()} Plant Instances ({dataset.source_name})",
        )
        batch_report: BatchInstantiationReport = mgr.instantiate_batch(dataset.records, strict=False)

        artifacts: dict[str, str] = {}
        out_root = Path(output_dir).resolve() if output_dir is not None else INSTANCES_ONTOLOGY_DIR
        out_root.mkdir(parents=True, exist_ok=True)
        asserted_path = mgr.save_ontology(out_root / f"{stem}_asserted.owl", onto=mgr.instance_onto)
        artifacts["asserted_owl"] = str(asserted_path)

        reason_cfg = reasoner_config or ReasonerConfig(engine="pellet")
        reason_report: ReasoningReport = mgr.run_reasoner(reason_cfg)

        extra_ns: dict[str, str] = {}
        if mgr.domain_onto is not None:
            extra_ns[domain[:4].lower()] = mgr.domain_onto.base_iri
        exported = mgr.export_artifacts(out_root, stem=stem, extra_namespaces=extra_ns)
        artifacts.update(exported)

        shacl_report: ValidationReport = mgr.validate_shacl(
            domain_shape_paths=domain_shapes,
            include_core_shapes=True,
            inference="rdfs",
        )

        result = PipelineRunResult(
            domain=domain,
            source_format=dataset.source_format,
            source_name=dataset.source_name,
            instance_iri=iri,
            ingested_record_count=len(dataset.records),
            unmapped_columns=dataset.unmapped_columns,
            ingest_warnings=dataset.warnings,
            instantiation=batch_report.to_dict(),
            reasoning=reason_report.to_dict(),
            validation=shacl_report.to_dict(),
            artifacts=artifacts,
            applied_column_map=dict(applied_column_map or {}),
        )
        return result, mgr

    def run_file(
        self,
        source: Path | str | bytes,
        *,
        domain: str,
        filename: str | None = None,
        output_dir: Path | str | None = None,
        output_stem: str | None = None,
        instance_iri: str | None = None,
        reasoner_config: ReasonerConfig | None = None,
        column_map: dict[str, str] | None = None,
        auto_map: bool = False,
        min_confidence: float = 0.75,
        default_class: str | None = None,
        domain_owl_override: Path | str | None = None,
        domain_shapes_override: list[Path | str] | None = None,
    ) -> tuple[PipelineRunResult, OntologyManager]:
        """Run the full Layer 2B pipeline from an `.xlsx`, `.csv`, or `.json` file or bytes."""
        if isinstance(source, (bytes, bytearray)):
            if not filename:
                raise ValueError("`filename` must be provided when ingesting raw bytes.")
            resolved_name = filename
        else:
            path = Path(source).resolve()
            resolved_name = filename or path.name

        mgr, domain_shapes = self._prepare_manager(
            domain=domain,
            domain_owl_override=domain_owl_override,
            domain_shapes_override=domain_shapes_override,
        )

        effective_map: dict[str, str] = {}
        if auto_map:
            preview = preview_file_mapping(
                source,
                mgr,
                filename=resolved_name,
                min_confidence=min_confidence,
            )
            effective_map.update(preview.auto_column_map)
        if column_map:
            effective_map.update(column_map)

        dataset = _ingest_by_suffix(
            source,
            resolved_name,
            mgr,
            column_map=effective_map or None,
            default_class=default_class,
        )
        stem = output_stem or f"{domain}_{Path(resolved_name).stem}"
        return self._execute_dataset(
            mgr,
            dataset,
            domain=domain,
            domain_shapes=domain_shapes,
            output_dir=output_dir,
            stem=stem,
            instance_iri=instance_iri,
            reasoner_config=reasoner_config,
            applied_column_map=effective_map,
        )

    def run_sqlite(
        self,
        db_path: Path | str,
        *,
        domain: str,
        tables: list[str] | None = None,
        table_class_map: dict[str, str] | None = None,
        sql_queries: list[dict[str, Any]] | None = None,
        output_dir: Path | str | None = None,
        output_stem: str | None = None,
        instance_iri: str | None = None,
        reasoner_config: ReasonerConfig | None = None,
        column_map: dict[str, str] | None = None,
        auto_map: bool = False,
        min_confidence: float = 0.75,
        domain_owl_override: Path | str | None = None,
        domain_shapes_override: list[Path | str] | None = None,
    ) -> tuple[PipelineRunResult, OntologyManager]:
        """Run the full Layer 2B pipeline directly from an existing SQLite plant database."""
        resolved = Path(db_path).resolve()
        mgr, domain_shapes = self._prepare_manager(
            domain=domain,
            domain_owl_override=domain_owl_override,
            domain_shapes_override=domain_shapes_override,
        )
        dataset = ingest_sqlite(
            resolved,
            mgr,
            tables=tables,
            table_class_map=table_class_map,
            sql_queries=sql_queries,
            column_map=column_map,
            auto_map=auto_map,
            min_confidence=min_confidence,
        )
        stem = output_stem or f"{domain}_{resolved.stem}"
        return self._execute_dataset(
            mgr,
            dataset,
            domain=domain,
            domain_shapes=domain_shapes,
            output_dir=output_dir,
            stem=stem,
            instance_iri=instance_iri,
            reasoner_config=reasoner_config,
            applied_column_map=column_map,
        )

    def run_db_connection(
        self,
        conn: Any,
        *,
        queries: list[dict[str, Any]],
        domain: str,
        source_name: str = "sql_database",
        output_dir: Path | str | None = None,
        output_stem: str | None = None,
        instance_iri: str | None = None,
        reasoner_config: ReasonerConfig | None = None,
        column_map: dict[str, str] | None = None,
        auto_map: bool = False,
        min_confidence: float = 0.75,
        domain_owl_override: Path | str | None = None,
        domain_shapes_override: list[Path | str] | None = None,
    ) -> tuple[PipelineRunResult, OntologyManager]:
        """Run the full Layer 2B pipeline from ANY PEP 249 DB-API 2.0 connection (Postgres, MySQL, etc.)."""
        mgr, domain_shapes = self._prepare_manager(
            domain=domain,
            domain_owl_override=domain_owl_override,
            domain_shapes_override=domain_shapes_override,
        )
        dataset = ingest_db_connection(
            conn,
            mgr,
            queries=queries,
            source_name=source_name,
            column_map=column_map,
            auto_map=auto_map,
            min_confidence=min_confidence,
        )
        stem = output_stem or f"{domain}_{Path(source_name).stem}"
        return self._execute_dataset(
            mgr,
            dataset,
            domain=domain,
            domain_shapes=domain_shapes,
            output_dir=output_dir,
            stem=stem,
            instance_iri=instance_iri,
            reasoner_config=reasoner_config,
            applied_column_map=column_map,
        )
