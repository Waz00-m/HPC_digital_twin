"""Central configuration and path constants for industrial_twin_engine."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

PACKAGE_ROOT: Path = Path(__file__).resolve().parents[2]
ONTOLOGIES_DIR: Path = PACKAGE_ROOT / "ontologies"
CORE_ONTOLOGY_DIR: Path = ONTOLOGIES_DIR / "core"
DOMAINS_ONTOLOGY_DIR: Path = ONTOLOGIES_DIR / "domains"
INSTANCES_ONTOLOGY_DIR: Path = ONTOLOGIES_DIR / "instances"
SHAPES_DIR: Path = PACKAGE_ROOT / "shapes"

CORE_ONTOLOGY_IRI: str = "http://industrial-twin.org/ontology/core"
CORE_NAMESPACE: str = f"{CORE_ONTOLOGY_IRI}#"
CORE_ONTOLOGY_OWL_PATH: Path = CORE_ONTOLOGY_DIR / "industrial_ontology.owl"
CORE_ONTOLOGY_TTL_PATH: Path = CORE_ONTOLOGY_DIR / "industrial_ontology.ttl"
CORE_SHAPES_PATH: Path = SHAPES_DIR / "core_shapes.ttl"
CORE_ONTOLOGY_VERSION: str = "1.0.0"


@dataclass(frozen=True)
class ReasonerConfig:
    """Configuration for OWL 2 DL reasoning via HermiT and/or Pellet."""

    engine: str = "pellet"  # "pellet" | "hermit" | "both" | "none"
    mode: str = "full"  # "full" | "tbox_only"
    infer_property_values: bool = True
    infer_data_property_values: bool = True
    java_memory_mb: int = 2048
    java_exe: str | None = None
    debug: int = 0
