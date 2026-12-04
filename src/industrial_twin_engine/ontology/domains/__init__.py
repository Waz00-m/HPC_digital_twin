"""Layer 2A industry domain schemas and discovery registry."""

from industrial_twin_engine.ontology.domains.aluminium_builder import (
    ALUMINIUM_NAMESPACE,
    ALUMINIUM_ONTOLOGY_IRI,
    ALUMINIUM_SCHEMA_OWL_PATH,
    ALUMINIUM_SCHEMA_TTL_PATH,
    ALUMINIUM_SHAPES_PATH,
    build_aluminium_domain_manager,
    save_aluminium_domain_schema,
)
from industrial_twin_engine.ontology.domains.registry import (
    DomainSpec,
    discover_domains,
    get_domain_spec,
)

__all__ = [
    "ALUMINIUM_ONTOLOGY_IRI",
    "ALUMINIUM_NAMESPACE",
    "ALUMINIUM_SCHEMA_OWL_PATH",
    "ALUMINIUM_SCHEMA_TTL_PATH",
    "ALUMINIUM_SHAPES_PATH",
    "build_aluminium_domain_manager",
    "save_aluminium_domain_schema",
    "DomainSpec",
    "discover_domains",
    "get_domain_spec",
]
