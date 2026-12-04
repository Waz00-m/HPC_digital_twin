"""Convenience module alias matching the architecture diagram (`OntologyManager.py`)."""

from industrial_twin_engine.ontology.manager import (
    BatchInstantiationReport,
    DiscoveredClass,
    DiscoveredProperty,
    OntologyManager,
)

__all__ = [
    "OntologyManager",
    "BatchInstantiationReport",
    "DiscoveredClass",
    "DiscoveredProperty",
]
