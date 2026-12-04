"""SHACL Validator (pySHACL) for Gate 1 (static asset graph) and Gate 2 (runtime telemetry/outputs)."""

from __future__ import annotations

from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Any

from pyshacl import validate as pyshacl_validate
from rdflib import Graph, Namespace
from rdflib.namespace import RDF

from industrial_twin_engine.config import CORE_SHAPES_PATH

SH = Namespace("http://www.w3.org/ns/shacl#")


@dataclass
class SHACLViolation:
    focus_node: str
    path: str | None
    value: str | None
    severity: str
    message: str
    source_shape: str | None = None

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass
class ValidationReport:
    conforms: bool
    violation_count: int
    violations: list[SHACLViolation] = field(default_factory=list)
    results_text: str = ""

    def to_dict(self) -> dict[str, Any]:
        return {
            "conforms": self.conforms,
            "violation_count": self.violation_count,
            "violations": [v.to_dict() for v in self.violations],
            "results_text": self.results_text,
        }


class SHACLValidator:
    """Runs pySHACL against Layer 1 core shapes plus any Layer 2A domain shapes."""

    def __init__(
        self,
        shape_paths: list[Path | str] | None = None,
        *,
        include_core_shapes: bool = True,
    ) -> None:
        self.shapes_graph = Graph()
        paths: list[Path] = []
        if include_core_shapes and CORE_SHAPES_PATH.is_file():
            paths.append(CORE_SHAPES_PATH)
        for p in shape_paths or []:
            paths.append(Path(p).resolve())

        for shape_file in paths:
            if not shape_file.is_file():
                raise FileNotFoundError(f"SHACL shapes file not found: {shape_file}")
            self.shapes_graph.parse(str(shape_file), format="turtle")

    def validate_graph(
        self,
        data_graph: Graph,
        *,
        ont_graph: Graph | None = None,
        inference: str = "rdfs",
    ) -> ValidationReport:
        """Validate an rdflib data graph and parse structured per-node SHACL violations."""
        conforms, results_graph, results_text = pyshacl_validate(
            data_graph=data_graph,
            shacl_graph=self.shapes_graph,
            ont_graph=ont_graph,
            inference=inference,
            abort_on_first=False,
            allow_infos=True,
            allow_warnings=True,
            meta_shacl=False,
            advanced=True,
        )

        violations: list[SHACLViolation] = []
        for result_node in results_graph.subjects(RDF.type, SH.ValidationResult):
            focus = results_graph.value(result_node, SH.focusNode)
            path = results_graph.value(result_node, SH.resultPath)
            val = results_graph.value(result_node, SH.value)
            sev = results_graph.value(result_node, SH.resultSeverity)
            msg = results_graph.value(result_node, SH.resultMessage)
            shape = results_graph.value(result_node, SH.sourceShape)

            sev_str = str(sev).split("#")[-1] if sev else "Violation"
            violations.append(
                SHACLViolation(
                    focus_node=str(focus) if focus else "",
                    path=str(path) if path else None,
                    value=str(val) if val is not None else None,
                    severity=sev_str,
                    message=str(msg) if msg else "SHACL constraint violated.",
                    source_shape=str(shape) if shape else None,
                )
            )

        violations.sort(key=lambda v: (v.focus_node, v.path or "", v.message))
        return ValidationReport(
            conforms=bool(conforms),
            violation_count=len(violations),
            violations=violations,
            results_text=str(results_text),
        )
