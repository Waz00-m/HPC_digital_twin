"""Semantic Knowledge Graph Connector (`graph_connector.py` — Stage 5, Layer 5b).

Projects Stage 4's enriched Digital Twin intelligence (risk scores, criticality tiers,
maturity scores, Ditto Thing IDs, simulated KPIs) back into RDF triples, merges them
with Stage 3's `.ttl` graph, archives versioned `.ttl` files locally, supports SPARQL
queries, and pushes graphs to live GraphDB / Apache Jena Fuseki servers via the W3C
SPARQL 1.1 Graph Store HTTP Protocol.
"""

from __future__ import annotations

import argparse
import base64
from datetime import datetime, timezone
import http.client
from pathlib import Path
import ssl
from typing import TYPE_CHECKING, Any
from urllib.parse import urlencode, urlsplit

from rdflib import Graph, Literal, Namespace, URIRef
from rdflib.namespace import RDF, RDFS, XSD

from industrial_twin_engine.config import CORE_NAMESPACE, INSTANCES_ONTOLOGY_DIR
from industrial_twin_engine.ontology.rdf_bridge import RDFBridge

if TYPE_CHECKING:
    from industrial_twin_engine.connectors.sql_connector import SQLCatalogConnector

IND = Namespace(CORE_NAMESPACE)


class GraphStoreConnector:
    """Enriches, archives, queries, and pushes Digital Twin RDF graphs (`.ttl` / GraphDB)."""

    def enrich_graph_from_bundle(
        self,
        enriched_bundle: dict[str, Any],
        *,
        base_graph: Graph | None = None,
        base_rdf_path: Path | str | None = None,
    ) -> Graph:
        """Merge Stage 4 intelligence triples onto Stage 3's RDF graph (or create a fresh graph)."""
        industry = str((enriched_bundle.get("metadata") or {}).get("industry") or "industrial")
        twin_ns_uri = f"http://industrial-twin.org/twins/{industry}#"
        TWIN = Namespace(twin_ns_uri)

        bridge = RDFBridge(extra_namespaces={"twin": twin_ns_uri})
        if base_graph is not None:
            graph = Graph()
            for triple in base_graph:
                graph.add(triple)
            bridge._bind_prefixes(graph)
        elif base_rdf_path is not None:
            graph = bridge.load_graph(base_rdf_path)
        else:
            graph = Graph()
            bridge._bind_prefixes(graph)

        for twin in enriched_bundle.get("twins") or []:
            iri = twin.get("@id")
            if not iri:
                continue
            subj = URIRef(str(iri))
            ident = twin.get("identity") or {}
            life = twin.get("lifecycle") or {}
            intel = twin.get("intelligence") or {}
            crit = intel.get("criticality") or {}
            mat = intel.get("maturity") or {}
            sim = intel.get("simulation") or {}

            if ident.get("thingId"):
                graph.set((subj, IND.dittoThingId, Literal(str(ident["thingId"]), datatype=XSD.string)))
            if life.get("operationalState"):
                graph.set((subj, IND.operationalStatus, Literal(str(life["operationalState"]), datatype=XSD.string)))
            if crit.get("tier"):
                graph.set((subj, IND.criticalityLevel, Literal(str(crit["tier"]), datatype=XSD.string)))
            if crit.get("riskScore") is not None:
                graph.set((subj, TWIN.riskScore, Literal(int(crit["riskScore"]), datatype=XSD.integer)))
            if mat.get("score") is not None:
                graph.set((subj, TWIN.maturityScore, Literal(int(mat["score"]), datatype=XSD.integer)))
            if mat.get("level"):
                graph.set((subj, TWIN.maturityLevel, Literal(str(mat["level"]), datatype=XSD.string)))
            if sim.get("simulatedEnergyKwh") is not None:
                graph.set((subj, TWIN.simulatedEnergyKwh, Literal(float(sim["simulatedEnergyKwh"]), datatype=XSD.double)))
            if sim.get("finalUtilizationPercent") is not None:
                graph.set((subj, TWIN.finalUtilizationPercent, Literal(float(sim["finalUtilizationPercent"]), datatype=XSD.double)))
            if sim.get("finalTempC") is not None:
                graph.set((subj, TWIN.finalTempC, Literal(float(sim["finalTempC"]), datatype=XSD.double)))

        return graph

    def save_enriched_turtle(
        self,
        enriched_bundle: dict[str, Any],
        output_ttl_path: Path | str,
        *,
        base_graph: Graph | None = None,
        base_rdf_path: Path | str | None = None,
    ) -> dict[str, Any]:
        """Build enriched RDF graph and serialize it as a canonical `.ttl` snapshot."""
        graph = self.enrich_graph_from_bundle(
            enriched_bundle,
            base_graph=base_graph,
            base_rdf_path=base_rdf_path,
        )
        dest = Path(output_ttl_path).resolve()
        dest.parent.mkdir(parents=True, exist_ok=True)
        ttl_text = graph.serialize(format="turtle")
        dest.write_text(ttl_text, encoding="utf-8")
        return {
            "ttl_path": str(dest),
            "triples": len(graph),
            "bytes": len(ttl_text.encode("utf-8")),
        }

    def query_sparql(self, graph: Graph, sparql_query: str) -> list[dict[str, Any]]:
        """Run a read-only SPARQL SELECT query over an enriched RDF graph."""
        return RDFBridge().query_sparql(graph, sparql_query)

    def push_to_graphdb(
        self,
        ttl_text: str,
        endpoint_url: str,
        *,
        named_graph_iri: str | None = None,
        method: str = "PUT",
        username: str | None = None,
        password: str | None = None,
        timeout: int = 20,
    ) -> dict[str, Any]:
        """Push Turtle data to a GraphDB / Fuseki endpoint via W3C SPARQL 1.1 Graph Store HTTP Protocol."""
        parsed = urlsplit(endpoint_url)
        if parsed.scheme not in ("http", "https") or not parsed.hostname:
            raise ValueError(f"Invalid GraphDB endpoint URL: {endpoint_url!r}")
        if parsed.scheme == "http" and parsed.hostname not in ("localhost", "127.0.0.1", "::1"):
            raise ValueError("Remote GraphDB endpoints require HTTPS. Plain HTTP is allowed only for loopback.")

        verb = method.strip().upper()
        if verb not in ("PUT", "POST"):
            raise ValueError("Graph Store HTTP method must be 'PUT' (replace graph) or 'POST' (append triples).")

        path = parsed.path or "/rdf-graphs/service"
        query = parsed.query
        if named_graph_iri:
            qs = urlencode({"graph": named_graph_iri})
            query = f"{query}&{qs}" if query else qs
        full_path = f"{path}?{query}" if query else path

        body = ttl_text.encode("utf-8")
        headers = {
            "Content-Type": "text/turtle; charset=utf-8",
            "Content-Length": str(len(body)),
        }
        if username is not None and password is not None:
            token = base64.b64encode(f"{username}:{password}".encode("utf-8")).decode("ascii")
            headers["Authorization"] = f"Basic {token}"

        port = parsed.port or (443 if parsed.scheme == "https" else 80)
        if parsed.scheme == "https":
            conn: http.client.HTTPConnection = http.client.HTTPSConnection(
                parsed.hostname, port, timeout=timeout, context=ssl.create_default_context()
            )
        else:
            conn = http.client.HTTPConnection(parsed.hostname, port, timeout=timeout)

        try:
            conn.request(verb, full_path, body=body, headers=headers)
            resp = conn.getresponse()
            detail = resp.read().decode("utf-8", errors="replace").strip()
            if resp.status >= 400:
                raise RuntimeError(f"GraphDB HTTP {resp.status} for {verb} {full_path}: {detail}")
            return {
                "status": resp.status,
                "endpoint": endpoint_url,
                "named_graph_iri": named_graph_iri,
                "bytes_sent": len(body),
            }
        finally:
            conn.close()

    def build_live_snapshot_graph(
        self,
        sql_store: SQLCatalogConnector,
        *,
        base_rdf_path: Path | str | None = None,
        industry: str | None = None,
        include_readings: bool = True,
    ) -> tuple[Graph, dict[str, Any]]:
        """Stamp current SQL twin state & latest live telemetry readings onto an RDF knowledge graph.

        Mirrors `rdflib_bridge.py export --include-readings`: overlays `ind:lastNumericValue`,
        `ind:lastReadingAt`, `ind:qualityFlag`, plus `twin:latestMetric`, `twin:latestUnit`, and
        `twin:alertActive` directly onto every Digital Twin individual in the graph.
        """
        twins = sql_store.list_twins(industry=industry)
        latest_by_thing = sql_store.get_latest_telemetry_by_thing() if include_readings else {}
        eff_industry = industry or (twins[0]["industry"] if twins else "industrial")
        twin_ns_uri = f"http://industrial-twin.org/twins/{eff_industry}#"
        TWIN = Namespace(twin_ns_uri)

        bridge = RDFBridge(extra_namespaces={"twin": twin_ns_uri})
        if base_rdf_path is not None and Path(base_rdf_path).is_file():
            graph = bridge.load_graph(base_rdf_path)
            bridge._bind_prefixes(graph)
        else:
            graph = Graph()
            bridge._bind_prefixes(graph)

        # Map existing subjects by dittoThingId if already present in base_rdf_path
        iri_by_thing_id: dict[str, URIRef] = {}
        for s, _, o in graph.triples((None, IND.dittoThingId, None)):
            if isinstance(s, URIRef):
                iri_by_thing_id[str(o)] = s

        stamped_twins = 0
        stamped_readings = 0
        for row in twins:
            tid = str(row["thing_id"])
            full = sql_store.get_twin(tid) or {}
            subj = iri_by_thing_id.get(tid)
            if subj is None:
                raw_iri = full.get("@id")
                subj = URIRef(str(raw_iri)) if raw_iri else URIRef(f"{twin_ns_uri}{row['entity_name']}")

            # Ensure core catalog metadata & asserted/inferred types exist
            for cls_name in row.get("asserted_classes") or []:
                graph.add((subj, RDF.type, IND[str(cls_name)]))
            for cls_name in row.get("inferred_classes") or []:
                graph.add((subj, RDF.type, IND[str(cls_name)]))
            graph.set((subj, IND.dittoThingId, Literal(tid, datatype=XSD.string)))
            if row.get("display_name"):
                graph.set((subj, RDFS.label, Literal(str(row["display_name"]), datatype=XSD.string)))
            if row.get("mqtt_topic"):
                graph.set((subj, IND.mqttTopic, Literal(str(row["mqtt_topic"]), datatype=XSD.string)))
            if row.get("operational_state"):
                graph.set((subj, IND.operationalStatus, Literal(str(row["operational_state"]), datatype=XSD.string)))
            if row.get("criticality_tier"):
                graph.set((subj, IND.criticalityLevel, Literal(str(row["criticality_tier"]), datatype=XSD.string)))
            if row.get("risk_score") is not None:
                graph.set((subj, TWIN.riskScore, Literal(int(row["risk_score"]), datatype=XSD.integer)))
            if row.get("maturity_score") is not None:
                graph.set((subj, TWIN.maturityScore, Literal(int(row["maturity_score"]), datatype=XSD.integer)))
            stamped_twins += 1

            # Stamp latest live SQL telemetry reading onto the twin individual
            if include_readings and tid in latest_by_thing:
                metrics_map = latest_by_thing[tid]
                if metrics_map:
                    # Pick most recently recorded metric for the canonical scalar properties
                    newest_metric, newest = max(
                        metrics_map.items(),
                        key=lambda kv: str(kv[1].get("recorded_at") or ""),
                    )
                    graph.set((subj, IND.lastNumericValue, Literal(float(newest["numeric_value"]), datatype=XSD.double)))
                    if newest.get("recorded_at"):
                        graph.set((subj, IND.lastReadingAt, Literal(str(newest["recorded_at"]), datatype=XSD.string)))
                    if newest.get("quality_flag"):
                        graph.set((subj, IND.qualityFlag, Literal(str(newest["quality_flag"]), datatype=XSD.string)))
                    graph.set((subj, TWIN.latestMetric, Literal(str(newest_metric), datatype=XSD.string)))
                    if newest.get("unit"):
                        graph.set((subj, TWIN.latestUnit, Literal(str(newest["unit"]), datatype=XSD.string)))
                    graph.set((subj, TWIN.alertActive, Literal(bool(newest.get("alert_active")), datatype=XSD.boolean)))
                    stamped_readings += 1

        stats = {
            "industry": industry or "all",
            "twins_stamped": stamped_twins,
            "readings_stamped": stamped_readings,
            "include_readings": include_readings,
            "triples": len(graph),
            "exported_at": datetime.now(timezone.utc).isoformat(),
        }
        return graph, stats

    def export_live_snapshot(
        self,
        sql_store: SQLCatalogConnector,
        output_ttl_path: Path | str,
        *,
        output_owl_path: Path | str | None = None,
        base_rdf_path: Path | str | None = None,
        industry: str | None = None,
        include_readings: bool = True,
    ) -> dict[str, Any]:
        """Export a live runtime snapshot from SQL (optionally merged with base `.ttl`) to `.ttl` and `.owl`."""
        graph, stats = self.build_live_snapshot_graph(
            sql_store,
            base_rdf_path=base_rdf_path,
            industry=industry,
            include_readings=include_readings,
        )
        ttl_dest = Path(output_ttl_path).resolve()
        ttl_dest.parent.mkdir(parents=True, exist_ok=True)
        ttl_text = graph.serialize(format="turtle")
        ttl_dest.write_text(ttl_text, encoding="utf-8")

        result: dict[str, Any] = {
            **stats,
            "ttl_path": str(ttl_dest),
            "ttl_bytes": len(ttl_text.encode("utf-8")),
        }

        if output_owl_path is not None:
            owl_dest = Path(output_owl_path).resolve()
            owl_dest.parent.mkdir(parents=True, exist_ok=True)
            owl_text = graph.serialize(format="xml")
            owl_dest.write_text(owl_text, encoding="utf-8")
            result["owl_path"] = str(owl_dest)
            result["owl_bytes"] = len(owl_text.encode("utf-8"))

        return result


def main() -> None:
    """CLI entrypoint (`ite-export-snapshot`) mirroring `rdflib_bridge.py export --include-readings`."""
    from industrial_twin_engine.connectors.sql_connector import DEFAULT_SQLITE_PATH, SQLCatalogConnector

    parser = argparse.ArgumentParser(description="Export live Digital Twin runtime snapshot (.ttl and .owl) from SQL.")
    parser.add_argument("--db-path", default=str(DEFAULT_SQLITE_PATH), help="SQLite catalog path")
    parser.add_argument("--industry", default=None, help="Optional industry filter")
    parser.add_argument("--base-ttl", default=None, help="Optional base enriched .ttl to merge onto")
    parser.add_argument(
        "--output-ttl",
        default=str(INSTANCES_ONTOLOGY_DIR / "live_runtime_snapshot.ttl"),
        help="Destination Turtle (.ttl) path",
    )
    parser.add_argument(
        "--output-owl",
        default=str(INSTANCES_ONTOLOGY_DIR / "live_runtime_snapshot.owl"),
        help="Destination RDF/XML (.owl) path",
    )
    parser.add_argument("--no-readings", action="store_true", help="Export catalog metadata only (omit live readings)")
    args = parser.parse_args()

    sql = SQLCatalogConnector(args.db_path)
    report = GraphStoreConnector().export_live_snapshot(
        sql,
        args.output_ttl,
        output_owl_path=args.output_owl,
        base_rdf_path=args.base_ttl,
        industry=args.industry,
        include_readings=not args.no_readings,
    )
    import json

    print(json.dumps(report, indent=2))


if __name__ == "__main__":
    main()
