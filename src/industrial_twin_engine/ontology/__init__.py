"""OWL 2 DL handling subpackage (Layer 1/2A/2B, HermiT & Pellet reasoning, rdflib, pySHACL)."""

from industrial_twin_engine.ontology.builder import build_core_ontology_world, save_core_ontology
from industrial_twin_engine.ontology.manager import BatchInstantiationReport, OntologyManager
from industrial_twin_engine.ontology.rdf_bridge import RDFBridge
from industrial_twin_engine.ontology.reasoner import (
    JavaPreflightResult,
    ReasoningReport,
    check_java_runtime,
    run_reasoning,
)
from industrial_twin_engine.ontology.shacl_validator import (
    SHACLValidator,
    SHACLViolation,
    ValidationReport,
)

__all__ = [
    "OntologyManager",
    "BatchInstantiationReport",
    "RDFBridge",
    "SHACLValidator",
    "SHACLViolation",
    "ValidationReport",
    "JavaPreflightResult",
    "ReasoningReport",
    "build_core_ontology_world",
    "save_core_ontology",
    "check_java_runtime",
    "run_reasoning",
]
