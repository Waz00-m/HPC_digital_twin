"""OWL 2 DL Reasoning Engine powered by HermiT and Pellet (via owlready2).

Runs AFTER Layer 2B instantiation (`Aluminium.owl`) and BEFORE `rdflib` export
and `pyshacl` Gate 1 validation so that:
  1. Logical contradictions (unsatisfiable classes, disjoint violations,
     functional conflicts) are caught cleanly with actionable diagnostics.
  2. Automatic OWL 2 DL classification (`MonitoredAsset`, `SmartAsset`,
     domain defined classes), transitive containment (`locatedIn` / `contains`),
     inverse links (`hasSensor`, `fedBy`), and Pellet SWRL datatype rules are
     materialized into an auditable asserted-vs-inferred diff report.
"""

from __future__ import annotations

from dataclasses import asdict, dataclass, field
from pathlib import Path
import shutil
import subprocess
import time
from typing import Any

import owlready2
from owlready2 import (
    Nothing,
    OwlReadyInconsistentOntologyError,
    OwlReadyJavaError,
    Thing,
    World,
    sync_reasoner_hermit,
    sync_reasoner_pellet,
)

from industrial_twin_engine.config import ReasonerConfig


@dataclass
class JavaPreflightResult:
    available: bool
    java_exe: str | None
    version_output: str
    error: str | None = None

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass
class ReasoningReport:
    engine: str
    mode: str
    consistent: bool
    elapsed_seconds: float
    engines_executed: list[str] = field(default_factory=list)
    unsatisfiable_classes: list[str] = field(default_factory=list)
    inferred_types: dict[str, list[str]] = field(default_factory=dict)
    inferred_object_properties: list[dict[str, str]] = field(default_factory=list)
    inferred_data_properties: list[dict[str, Any]] = field(default_factory=list)
    inferred_owl_path: str | None = None
    warnings: list[str] = field(default_factory=list)
    error: str | None = None

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


def check_java_runtime(java_exe: str | None = None) -> JavaPreflightResult:
    """Check whether Java is available to execute owlready2's bundled HermiT and Pellet JARs."""
    exe = java_exe or shutil.which("java")
    if not exe:
        return JavaPreflightResult(
            available=False,
            java_exe=None,
            version_output="",
            error="Java executable not found on PATH. Install a JRE/JDK or set ReasonerConfig.java_exe.",
        )
    try:
        proc = subprocess.run(
            [exe, "-version"],
            capture_output=True,
            text=True,
            timeout=10,
            check=False,
        )
        output = (proc.stderr or proc.stdout or "").strip()
        first_line = output.splitlines()[0] if output else ""
        if proc.returncode == 0 or "version" in output.lower():
            return JavaPreflightResult(available=True, java_exe=exe, version_output=first_line)
        return JavaPreflightResult(
            available=False,
            java_exe=exe,
            version_output=first_line,
            error=f"Java returned exit code {proc.returncode}: {first_line}",
        )
    except Exception as exc:
        return JavaPreflightResult(
            available=False,
            java_exe=exe,
            version_output="",
            error=f"Failed invoking Java: {exc}",
        )


def _snapshot_assertions(
    world: World,
) -> tuple[
    dict[str, set[str]],
    set[tuple[str, str, str]],
    set[tuple[str, str, str]],
]:
    """Capture current individual types, object-property triples, and data-property triples."""
    types_map: dict[str, set[str]] = {}
    obj_triples: set[tuple[str, str, str]] = set()
    data_triples: set[tuple[str, str, str]] = set()

    for ind in world.individuals():
        ind_name = ind.name
        cls_names = {
            c.name
            for c in ind.is_a
            if isinstance(c, type) and c is not Thing and hasattr(c, "name")
        }
        # Include indirect (inherited + inferred) classes for full visibility
        for anc in ind.INDIRECT_is_a:
            if isinstance(anc, type) and anc is not Thing and hasattr(anc, "name"):
                cls_names.add(anc.name)
        types_map[ind_name] = cls_names

        for prop in ind.get_properties():
            vals = prop[ind]
            if not isinstance(vals, list):
                vals = [vals]
            if issubclass(prop, owlready2.ObjectProperty):
                for v in vals:
                    if hasattr(v, "name"):
                        obj_triples.add((ind_name, prop.name, v.name))
            elif issubclass(prop, owlready2.DataProperty):
                for v in vals:
                    data_triples.add((ind_name, prop.name, repr(v)))

    return types_map, obj_triples, data_triples


def _run_single_engine(
    engine: str,
    world: World,
    ontologies: list[Any],
    config: ReasonerConfig,
) -> None:
    if config.java_exe:
        owlready2.JAVA_EXE = config.java_exe
    owlready2.JAVA_MEMORY = config.java_memory_mb

    if engine == "hermit":
        sync_reasoner_hermit(
            ontologies,
            infer_property_values=config.infer_property_values,
            debug=config.debug,
        )
    elif engine == "pellet":
        sync_reasoner_pellet(
            ontologies,
            infer_property_values=config.infer_property_values,
            infer_data_property_values=config.infer_data_property_values,
            debug=config.debug,
        )
    else:
        raise ValueError(f"Unsupported reasoner engine '{engine}'. Expected 'pellet', 'hermit', 'both', or 'none'.")


def run_reasoning(
    world: World,
    ontologies: list[Any],
    config: ReasonerConfig | None = None,
    *,
    inferred_owl_path: Path | str | None = None,
) -> ReasoningReport:
    """Execute HermiT and/or Pellet reasoning over an isolated owlready2 World.

    Args:
        world: The isolated ``owlready2.World`` containing Layer 1/2A/2B ontologies.
        ontologies: List of loaded ontologies in ``world`` to reason over.
        config: ``ReasonerConfig`` specifying engine (``pellet``, ``hermit``, ``both``, ``none``)
            and inference flags.
        inferred_owl_path: Optional path where the materialized inferred ontology
            will be saved as RDF/XML (e.g., ``Aluminium_inferred.owl``).
    """
    cfg = config or ReasonerConfig()
    engine = cfg.engine.strip().lower()
    started = time.perf_counter()

    if engine == "none":
        return ReasoningReport(
            engine="none",
            mode=cfg.mode,
            consistent=True,
            elapsed_seconds=round(time.perf_counter() - started, 4),
            warnings=["Reasoning skipped because engine='none' was explicitly requested."],
        )

    if engine not in ("pellet", "hermit", "both"):
        raise ValueError(f"Invalid reasoner engine {cfg.engine!r}. Choose 'pellet', 'hermit', 'both', or 'none'.")

    preflight = check_java_runtime(cfg.java_exe)
    if not preflight.available:
        return ReasoningReport(
            engine=engine,
            mode=cfg.mode,
            consistent=False,
            elapsed_seconds=round(time.perf_counter() - started, 4),
            error=preflight.error,
        )

    before_types, before_obj, before_data = _snapshot_assertions(world)
    engines_to_run = ["hermit", "pellet"] if engine == "both" else [engine]
    executed: list[str] = []
    warnings: list[str] = []

    try:
        for eng in engines_to_run:
            try:
                _run_single_engine(eng, world, ontologies, cfg)
                executed.append(eng)
            except OwlReadyJavaError as exc:
                msg = str(exc)
                if eng == "hermit" and "SWRL rule uses a built-in atom" in msg:
                    warnings.append(
                        "HermiT does not support SWRL built-in atoms (e.g., greaterThan/lessThan); "
                        "automatically fell back to Pellet for OWL 2 DL + SWRL reasoning."
                    )
                    if "pellet" not in executed:
                        _run_single_engine("pellet", world, ontologies, cfg)
                        executed.append("pellet")
                else:
                    raise
    except OwlReadyInconsistentOntologyError as exc:
        inconsistent_classes = sorted(c.name for c in world.inconsistent_classes() if hasattr(c, "name"))
        return ReasoningReport(
            engine=engine,
            mode=cfg.mode,
            consistent=False,
            elapsed_seconds=round(time.perf_counter() - started, 4),
            engines_executed=executed,
            unsatisfiable_classes=inconsistent_classes,
            error=f"Ontology is logically inconsistent ({exc}). Check disjointness axioms, functional properties, or conflicting class assertions.",
        )
    except OwlReadyJavaError as exc:
        return ReasoningReport(
            engine=engine,
            mode=cfg.mode,
            consistent=False,
            elapsed_seconds=round(time.perf_counter() - started, 4),
            engines_executed=executed,
            error=f"Reasoner JVM execution error: {exc}",
        )

    unsatisfiable = sorted(
        c.name
        for c in world.inconsistent_classes()
        if hasattr(c, "name") and c is not Nothing
    )

    after_types, after_obj, after_data = _snapshot_assertions(world)

    inferred_types: dict[str, list[str]] = {}
    for ind_name, after_cls in after_types.items():
        diff = sorted(after_cls - before_types.get(ind_name, set()))
        if diff:
            inferred_types[ind_name] = diff

    inferred_obj = [
        {"subject": s, "predicate": p, "object": o}
        for s, p, o in sorted(after_obj - before_obj)
    ]
    inferred_data = [
        {"subject": s, "predicate": p, "value": v}
        for s, p, v in sorted(after_data - before_data)
    ]

    saved_path_str: str | None = None
    if inferred_owl_path is not None:
        out_path = Path(inferred_owl_path).resolve()
        out_path.parent.mkdir(parents=True, exist_ok=True)
        # Serialize the full world (asserted + inferred triples) via rdflib for a clean self-contained OWL file.
        rdf_graph = world.as_rdflib_graph()
        rdf_graph.serialize(destination=str(out_path), format="pretty-xml")
        saved_path_str = str(out_path)

    is_consistent = len(unsatisfiable) == 0
    if unsatisfiable:
        warnings.append(f"Unsatisfiable classes detected: {', '.join(unsatisfiable)}")

    return ReasoningReport(
        engine=engine,
        mode=cfg.mode,
        consistent=is_consistent,
        elapsed_seconds=round(time.perf_counter() - started, 4),
        engines_executed=executed,
        unsatisfiable_classes=unsatisfiable,
        inferred_types=inferred_types,
        inferred_object_properties=inferred_obj,
        inferred_data_properties=inferred_data,
        inferred_owl_path=saved_path_str,
        warnings=warnings,
    )
