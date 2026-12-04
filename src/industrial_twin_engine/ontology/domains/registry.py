"""Domain registry discovering available Layer 2A industry schemas under ontologies/domains/."""

from __future__ import annotations

from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Any

from industrial_twin_engine.config import DOMAINS_ONTOLOGY_DIR


@dataclass(frozen=True)
class DomainSpec:
    name: str
    schema_owl_path: Path
    schema_ttl_path: Path | None
    shapes_path: Path | None

    def to_dict(self) -> dict[str, Any]:
        return {
            "name": self.name,
            "schema_owl_path": str(self.schema_owl_path),
            "schema_ttl_path": str(self.schema_ttl_path) if self.schema_ttl_path else None,
            "shapes_path": str(self.shapes_path) if self.shapes_path else None,
        }


def discover_domains(domains_root: Path = DOMAINS_ONTOLOGY_DIR) -> dict[str, DomainSpec]:
    """Scan `ontologies/domains/<name>/` for `<name>_schema.owl` (or any `*.owl`) and optional `shapes.ttl`."""
    specs: dict[str, DomainSpec] = {}
    root = Path(domains_root)
    if not root.is_dir():
        return specs

    for entry in sorted(root.iterdir()):
        if not entry.is_dir():
            continue
        preferred = entry / f"{entry.name}_schema.owl"
        if preferred.is_file():
            owl_path = preferred
        else:
            candidates = sorted(entry.glob("*.owl"))
            if not candidates:
                continue
            owl_path = candidates[0]

        ttl_candidate = owl_path.with_suffix(".ttl")
        shapes_candidate = entry / "shapes.ttl"
        specs[entry.name] = DomainSpec(
            name=entry.name,
            schema_owl_path=owl_path.resolve(),
            schema_ttl_path=ttl_candidate.resolve() if ttl_candidate.is_file() else None,
            shapes_path=shapes_candidate.resolve() if shapes_candidate.is_file() else None,
        )
    return specs


def get_domain_spec(domain_name: str, domains_root: Path = DOMAINS_ONTOLOGY_DIR) -> DomainSpec:
    """Look up a registered Layer 2A industry domain by name."""
    domains = discover_domains(domains_root)
    key = domain_name.strip().lower()
    if key not in domains:
        available = ", ".join(sorted(domains)) or "none"
        raise KeyError(f"Unknown domain '{domain_name}'. Available domains: {available}.")
    return domains[key]
