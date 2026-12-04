"""Base contracts and 4-Pillar taxonomy for the extensible Digital Twin Business Logic Engine.

Models are organized into 4 extensible Pillars (supporting 10, 19, or 50+ pluggable models):
  1. ``REPRESENTATION`` — Digital Representation & Structure (Identity, Topology, Material/Storage)
  2. ``DATA_FLOW``      — Data Flow & Connectivity (MQTT/OPC-UA Routing, Telemetry Feature Schemas)
  3. ``LIFECYCLE``      — Lifecycle & Governance (Operational State, Safe Envelopes & Constraints)
  4. ``INTELLIGENCE``   — Intelligence & Simulation (Criticality/Risk, Multi-Step Physical Simulator, KPIs/Readiness)
"""

from __future__ import annotations

from abc import ABC, abstractmethod
from dataclasses import asdict, dataclass, field
from enum import Enum
from typing import Any

from rdflib import Graph, Literal, URIRef
from rdflib.namespace import OWL, RDF, RDFS

from industrial_twin_engine.config import CORE_NAMESPACE


class ModelPillar(str, Enum):
    """High-level functional pillar categorizing every Digital Twin model."""

    REPRESENTATION = "representation"
    DATA_FLOW = "data_flow"
    LIFECYCLE = "lifecycle"
    INTELLIGENCE = "intelligence"


class ModelStage(str, Enum):
    """Execution phase of a Digital Twin Business Logic model."""

    PROVISIONING = "provisioning"  # Loop A: runs on validated Stage 3 graph before Ditto/SQL/GraphDB
    RUNTIME = "runtime"            # Loop B: runs in Layer 4 Python Backend on live Ditto events/telemetry
    BOTH = "both"


@dataclass
class SimulationOptions:
    """Parameters controlling deterministic Digital Twin simulation in Stage 4."""

    steps: int = 12
    step_minutes: float = 15.0
    seed: int = 42
    ambient_temp_c: float = 28.0


@dataclass
class ModelContext:
    """Shared execution context passed through the ordered Business Logic model pipeline."""

    industry: str
    namespace: str
    rdf_graph: Graph
    jsonld_graph: dict[str, Any] = field(default_factory=dict)
    reasoning_summary: dict[str, Any] = field(default_factory=dict)
    validation_summary: dict[str, Any] = field(default_factory=dict)
    simulation_options: SimulationOptions = field(default_factory=SimulationOptions)
    # Per-entity enriched twin dictionary keyed by individual local name
    twins: dict[str, dict[str, Any]] = field(default_factory=dict)
    # Shared cross-model artifacts (e.g., plantTopologyGraph, mqttRoutingManifest, simulationRun)
    artifacts: dict[str, Any] = field(default_factory=dict)


@dataclass
class ModelOutput:
    """Standardized output returned by each individual model in the Business Logic pipeline."""

    model_id: str
    model_name: str
    pillar: str
    stage: str
    status: str = "completed"
    summary: dict[str, Any] = field(default_factory=dict)
    warnings: list[str] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


class TwinModel(ABC):
    """Abstract base class implemented by every pluggable Digital Twin model."""

    model_id: str
    model_name: str
    pillar: ModelPillar = ModelPillar.REPRESENTATION
    stage: ModelStage = ModelStage.PROVISIONING
    order: int = 100
    description: str = ""

    @abstractmethod
    def execute(self, context: ModelContext) -> ModelOutput:
        """Read ``context.rdf_graph`` / ``context.twins``, enrich twin state, and return ``ModelOutput``."""


# =============================================================================
# Shared rdflib Graph Extraction Helpers (Industry-Agnostic)
# =============================================================================
def local_name(uri: Any) -> str:
    text = str(uri)
    idx = max(text.rfind("#"), text.rfind("/"))
    return text[idx + 1 :] if idx >= 0 else text


def coerce_rdflib_literal(lit: Literal) -> Any:
    """Convert an rdflib Literal into a clean JSON-serializable Python primitive."""
    py_val = lit.toPython()
    if isinstance(py_val, (bool, int, float, str)):
        return py_val
    return str(py_val)


def discover_graph_individuals(graph: Graph) -> dict[str, dict[str, Any]]:
    """Extract all NamedIndividuals, their RDF types, data properties, and object properties from any rdflib Graph."""
    # Identify schema resources (Classes, Properties, Ontologies, SWRL rules) so we only pick ABox individuals
    schema_types = {
        OWL.Class,
        OWL.ObjectProperty,
        OWL.DatatypeProperty,
        OWL.AnnotationProperty,
        OWL.Ontology,
        OWL.FunctionalProperty,
        OWL.TransitiveProperty,
        OWL.SymmetricProperty,
        OWL.AllDisjointClasses,
        RDFS.Class,
        RDF.Property,
    }

    # Build subclass closure map so every individual knows both direct types and ancestor types
    parents_by_cls: dict[str, set[str]] = {}
    for sub, _, sup in graph.triples((None, RDFS.subClassOf, None)):
        if isinstance(sub, URIRef) and isinstance(sup, URIRef):
            parents_by_cls.setdefault(local_name(sub), set()).add(local_name(sup))

    def _expand_ancestors(cls_names: set[str]) -> set[str]:
        expanded = set(cls_names)
        queue = list(cls_names)
        while queue:
            cur = queue.pop()
            for p in parents_by_cls.get(cur, ()):
                if p not in expanded and p != "Thing":
                    expanded.add(p)
                    queue.append(p)
        return expanded

    # Find all subjects typed as owl:NamedIndividual or typed with a domain/core class
    candidate_subjects: set[URIRef] = set()
    for subj, _, obj in graph.triples((None, RDF.type, None)):
        if not isinstance(subj, URIRef):
            continue
        if obj == OWL.NamedIndividual:
            candidate_subjects.add(subj)
        elif isinstance(obj, URIRef) and obj not in schema_types:
            # Exclude SWRL/OWL/RDF meta-nodes
            obj_str = str(obj)
            if not obj_str.startswith(str(OWL)) and not obj_str.startswith(str(RDF)) and not obj_str.startswith(str(RDFS)) and "swrl" not in obj_str.lower():
                candidate_subjects.add(subj)

    # Filter out any subject that is itself a class/property/ontology
    individuals: dict[str, dict[str, Any]] = {}
    for subj in sorted(candidate_subjects, key=lambda u: local_name(u)):
        raw_types = {obj for obj in graph.objects(subj, RDF.type) if isinstance(obj, URIRef)}
        if raw_types & schema_types:
            continue
        direct_classes = sorted(
            {
                local_name(t)
                for t in raw_types
                if t != OWL.NamedIndividual and not str(t).startswith(str(OWL)) and not str(t).startswith(str(RDFS))
            }
        )
        if not direct_classes:
            continue

        all_classes = sorted(_expand_ancestors(set(direct_classes)))
        name = local_name(subj)
        data_props: dict[str, Any] = {}
        obj_props: dict[str, list[str]] = {}

        for pred, obj in graph.predicate_objects(subj):
            if pred in (RDF.type, RDFS.label, RDFS.comment):
                continue
            pname = local_name(pred)
            if isinstance(obj, Literal):
                val = coerce_rdflib_literal(obj)
                if pname in data_props:
                    existing = data_props[pname]
                    if isinstance(existing, list):
                        if val not in existing:
                            existing.append(val)
                    elif existing != val:
                        data_props[pname] = [existing, val]
                else:
                    data_props[pname] = val
            elif isinstance(obj, URIRef):
                target_name = local_name(obj)
                obj_props.setdefault(pname, [])
                if target_name not in obj_props[pname]:
                    obj_props[pname].append(target_name)

        for k in obj_props:
            obj_props[k].sort()

        individuals[name] = {
            "name": name,
            "iri": str(subj),
            "direct_classes": direct_classes,
            "all_classes": all_classes,
            "data_properties": data_props,
            "object_properties": obj_props,
        }

    return individuals
