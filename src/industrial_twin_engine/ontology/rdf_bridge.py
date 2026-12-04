"""rdflib Bridge: projects owlready2 worlds and OWL files into Graph, Turtle (.ttl), JSON-LD, and SPARQL."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from owlready2 import World
from rdflib import BNode, Graph, Namespace
from rdflib.namespace import OWL, RDF, RDFS, XSD

from industrial_twin_engine.config import CORE_NAMESPACE

FORMAT_BY_SUFFIX: dict[str, str] = {
    ".owl": "xml",
    ".rdf": "xml",
    ".xml": "xml",
    ".ttl": "turtle",
    ".turtle": "turtle",
    ".jsonld": "json-ld",
    ".json": "json-ld",
    ".nt": "nt",
}


class RDFBridge:
    """Converts between owlready2 Worlds, rdflib Graphs, Turtle (.ttl), and JSON-LD."""

    def __init__(self, extra_namespaces: dict[str, str] | None = None) -> None:
        self.namespaces: dict[str, str] = {
            "ind": CORE_NAMESPACE,
            "owl": str(OWL),
            "rdf": str(RDF),
            "rdfs": str(RDFS),
            "xsd": str(XSD),
        }
        if extra_namespaces:
            self.namespaces.update(extra_namespaces)

    def _bind_prefixes(self, graph: Graph) -> Graph:
        for prefix, uri in self.namespaces.items():
            graph.bind(prefix, Namespace(uri), override=True)
        return graph

    def graph_from_world(self, world: World) -> Graph:
        """Materialize an owlready2 World (including reasoner inferences) into a standalone rdflib Graph.

        Remaps numeric owlready2 blank-node IDs (e.g., ``BNode('57')`` -> ``BNode('bn_57')``)
        so serialized RDF/XML (``.owl``) files are 100% valid XML NCNames for rdflib and Protégé.
        """
        src = world.as_rdflib_graph()
        out = Graph()
        self._bind_prefixes(out)
        bnode_map: dict[BNode, BNode] = {}

        def _safe_term(term: Any) -> Any:
            if isinstance(term, BNode):
                mapped = bnode_map.get(term)
                if mapped is None:
                    raw = str(term)
                    safe_id = raw if (raw and raw[0].isalpha()) else f"bn_{raw}"
                    mapped = BNode(safe_id)
                    bnode_map[term] = mapped
                return mapped
            return term

        for s, p, o in src:
            out.add((_safe_term(s), _safe_term(p), _safe_term(o)))
        return out

    def load_graph(self, path: Path | str, rdf_format: str | None = None) -> Graph:
        """Load an .owl, .ttl, .jsonld, or .nt file into an rdflib Graph with XXE/DTD protection."""
        resolved = Path(path).resolve()
        if not resolved.is_file():
            raise FileNotFoundError(f"RDF/OWL file not found: {resolved}")
        fmt = rdf_format or FORMAT_BY_SUFFIX.get(resolved.suffix.lower())
        if not fmt:
            raise ValueError(f"Cannot infer RDF format from suffix '{resolved.suffix}'.")

        graph = Graph()
        self._bind_prefixes(graph)
        if fmt == "xml":
            text = resolved.read_text(encoding="utf-8-sig")
            upper = text.upper()
            if "<!DOCTYPE" in upper or "<!ENTITY" in upper:
                raise ValueError("DTD/ENTITY declarations in RDF/XML are prohibited for security.")
            graph.parse(data=text, format="xml", publicID=resolved.as_uri())
        else:
            graph.parse(source=str(resolved), format=fmt, publicID=resolved.as_uri())
        return graph

    def to_turtle(self, graph: Graph, output_path: Path | str | None = None) -> str:
        """Serialize an rdflib Graph to Turtle (.ttl) and optionally save to disk."""
        self._bind_prefixes(graph)
        ttl_text = graph.serialize(format="turtle")
        if output_path is not None:
            dest = Path(output_path).resolve()
            dest.parent.mkdir(parents=True, exist_ok=True)
            dest.write_text(ttl_text, encoding="utf-8")
        return ttl_text

    def to_jsonld(self, graph: Graph, output_path: Path | str | None = None) -> dict[str, Any]:
        """Serialize an rdflib Graph to JSON-LD with clean @context bindings."""
        self._bind_prefixes(graph)
        context = {prefix: uri for prefix, uri in self.namespaces.items()}
        raw = graph.serialize(format="json-ld", context=context, indent=2)
        parsed = json.loads(raw)
        if output_path is not None:
            dest = Path(output_path).resolve()
            dest.parent.mkdir(parents=True, exist_ok=True)
            dest.write_text(json.dumps(parsed, indent=2) + "\n", encoding="utf-8")
        return parsed

    def to_owl(self, graph: Graph, output_path: Path | str) -> Path:
        """Serialize an rdflib Graph to Protégé-compatible RDF/XML (.owl)."""
        self._bind_prefixes(graph)
        dest = Path(output_path).resolve()
        dest.parent.mkdir(parents=True, exist_ok=True)
        graph.serialize(destination=str(dest), format="pretty-xml")
        return dest

    def query_sparql(self, graph: Graph, query: str) -> list[dict[str, Any]]:
        """Execute a read-only SPARQL SELECT query and return JSON-serializable rows."""
        results = graph.query(query)
        vars_list = [str(v) for v in results.vars]
        rows: list[dict[str, Any]] = []
        for row in results:
            rows.append({col: (str(val) if val is not None else None) for col, val in zip(vars_list, row)})
        return rows
