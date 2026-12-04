"""BusinessLogicEngine: Stage 4 orchestrator transforming Stage 3 RDF graphs (.owl / .ttl / .jsonld)
into a complete, simulating, enriched, intelligent Digital Twin JSON-LD bundle.
"""

from __future__ import annotations

from datetime import datetime, timezone
import json
from pathlib import Path
from typing import Any

from rdflib import Graph

from industrial_twin_engine.business_logic.base import (
    ModelContext,
    ModelPillar,
    ModelStage,
    SimulationOptions,
    TwinModel,
)
from industrial_twin_engine.business_logic.models import DEFAULT_MODELS
from industrial_twin_engine.business_logic.registry import ModelRegistry
from industrial_twin_engine.config import CORE_NAMESPACE
from industrial_twin_engine.ontology.manager import OntologyManager
from industrial_twin_engine.ontology.rdf_bridge import RDFBridge


class BusinessLogicEngine:
    """Extensible 4-Pillar Digital Twin Business Logic & Simulation Engine."""

    def __init__(self, *, load_default_models: bool = True) -> None:
        self.registry = ModelRegistry()
        if load_default_models:
            for model_cls in DEFAULT_MODELS:
                self.registry.register(model_cls())

    def register_model(self, model: TwinModel) -> None:
        """Plug in any additional custom TwinModel (scales seamlessly to 19, 30, or 50+ models)."""
        self.registry.register(model)

    def describe_catalog(self) -> dict[str, Any]:
        """Return registered models grouped by Pillar (Representation, Data Flow, Lifecycle, Intelligence)."""
        by_pillar = self.registry.list_by_pillar()
        return {
            "total_models": sum(len(v) for v in by_pillar.values()),
            "pillars": by_pillar,
        }

    def run_from_graph(
        self,
        rdf_graph: Graph,
        *,
        industry: str,
        namespace: str | None = None,
        reasoning_summary: dict[str, Any] | None = None,
        validation_summary: dict[str, Any] | None = None,
        simulation_options: SimulationOptions | None = None,
        stage: ModelStage = ModelStage.PROVISIONING,
        selected_pillars: list[ModelPillar] | None = None,
        selected_model_ids: list[str] | None = None,
        output_jsonld_path: Path | str | None = None,
    ) -> dict[str, Any]:
        """Execute all matching models over an rdflib Graph and return Enriched Digital Twin JSON-LD."""
        ns = (namespace or industry).strip().lower()
        context = ModelContext(
            industry=industry,
            namespace=ns,
            rdf_graph=rdf_graph,
            reasoning_summary=dict(reasoning_summary or {}),
            validation_summary=dict(validation_summary or {}),
            simulation_options=simulation_options or SimulationOptions(),
        )

        pipeline_summary = self.registry.run_pipeline(
            context,
            stage=stage,
            selected_model_ids=selected_model_ids,
            selected_pillars=selected_pillars,
        )

        enriched_bundle: dict[str, Any] = {
            "@context": {
                "ind": CORE_NAMESPACE,
                "twin": f"http://industrial-twin.org/twins/{industry}#",
                "xsd": "http://www.w3.org/2001/XMLSchema#",
                "twins": "@graph",
            },
            "metadata": {
                "schemaVersion": "1.0.0",
                "industry": industry,
                "namespace": ns,
                "generatedAt": datetime.now(timezone.utc).isoformat(),
                "sourceTripleCount": len(rdf_graph),
                "twinCount": len(context.twins),
                "modelsExecuted": pipeline_summary["executed_count"],
                "pillarCounts": pipeline_summary["pillar_counts"],
            },
            "pipelineSummary": pipeline_summary,
            "twins": list(context.twins.values()),
            "plantTopologyGraph": context.artifacts.get("plantTopologyGraph", {}),
            "mqttRoutingManifest": context.artifacts.get("mqttRoutingManifest", {}),
            "simulationRun": context.artifacts.get("simulationRun", {}),
            "dittoPayloads": context.artifacts.get("dittoPayloads", []),
            "hpcFeatureTable": context.artifacts.get("hpcFeatureTable", []),
        }

        if output_jsonld_path is not None:
            dest = Path(output_jsonld_path).resolve()
            dest.parent.mkdir(parents=True, exist_ok=True)
            dest.write_text(json.dumps(enriched_bundle, indent=2) + "\n", encoding="utf-8")
            enriched_bundle["metadata"]["savedJsonLdPath"] = str(dest)

        return enriched_bundle

    def run_from_file(
        self,
        rdf_path: Path | str,
        *,
        industry: str,
        namespace: str | None = None,
        reasoning_summary: dict[str, Any] | None = None,
        validation_summary: dict[str, Any] | None = None,
        simulation_options: SimulationOptions | None = None,
        stage: ModelStage = ModelStage.PROVISIONING,
        selected_pillars: list[ModelPillar] | None = None,
        selected_model_ids: list[str] | None = None,
        output_jsonld_path: Path | str | None = None,
    ) -> dict[str, Any]:
        """Load any Stage 3 output file (`.ttl`, `.owl`, `.jsonld`, `.nt`) via rdflib and run Stage 4."""
        graph = RDFBridge().load_graph(rdf_path)
        return self.run_from_graph(
            graph,
            industry=industry,
            namespace=namespace,
            reasoning_summary=reasoning_summary,
            validation_summary=validation_summary,
            simulation_options=simulation_options,
            stage=stage,
            selected_pillars=selected_pillars,
            selected_model_ids=selected_model_ids,
            output_jsonld_path=output_jsonld_path,
        )

    def run_from_manager(
        self,
        manager: OntologyManager,
        *,
        industry: str,
        namespace: str | None = None,
        validation_summary: dict[str, Any] | None = None,
        simulation_options: SimulationOptions | None = None,
        stage: ModelStage = ModelStage.PROVISIONING,
        selected_pillars: list[ModelPillar] | None = None,
        selected_model_ids: list[str] | None = None,
        output_jsonld_path: Path | str | None = None,
    ) -> dict[str, Any]:
        """Run Stage 4 directly from an active, reasoned OntologyManager instance."""
        graph = manager.to_rdf_graph()
        reasoning_summary = (
            manager.last_reasoning_report.to_dict()
            if manager.last_reasoning_report is not None
            else {}
        )
        return self.run_from_graph(
            graph,
            industry=industry,
            namespace=namespace,
            reasoning_summary=reasoning_summary,
            validation_summary=validation_summary,
            simulation_options=simulation_options,
            stage=stage,
            selected_pillars=selected_pillars,
            selected_model_ids=selected_model_ids,
            output_jsonld_path=output_jsonld_path,
        )
