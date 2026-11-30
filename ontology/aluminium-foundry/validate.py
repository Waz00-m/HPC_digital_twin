"""Export and validate the foundry draft locally; never contact a twin or broker.

Run: .venv/Scripts/python.exe validate.py --export --self-test
OWL RL checks are useful sanity checks, not a complete OWL 2 DL reasoner.
"""

from __future__ import annotations

import argparse
from datetime import datetime, timezone
from decimal import Decimal
from importlib.metadata import version
import json
from pathlib import Path

from owlrl import DeductiveClosure, OWLRL_Semantics
from pyshacl import validate
from rdflib import BNode, Graph, Literal, Namespace, RDF, RDFS, OWL, XSD, URIRef
from rdflib.collection import Collection
from rdflib.compare import isomorphic


ROOT = Path(__file__).resolve().parent
AF = Namespace("https://example.org/aluminium-foundry#")
EX = Namespace("https://example.org/aluminium-foundry/demo#")
ONTOLOGY = URIRef("https://example.org/aluminium-foundry")
DEMO_ONTOLOGY = URIRef("https://example.org/aluminium-foundry/demo")
PREFIXES = f"PREFIX af: <{AF}> PREFIX ex: <{EX}> "


def require(condition, message):
    if not condition:
        raise AssertionError(message)


def clone(graph):
    result = Graph()
    for prefix, namespace in graph.namespaces():
        result.bind(prefix, namespace)
    result += graph
    return result


def schema_checks(schema, example):
    """Catch undeclared vocabulary, class/containment confusion and lost provenance."""
    kinds = {OWL.Class, OWL.ObjectProperty, OWL.DatatypeProperty, OWL.AnnotationProperty, OWL.NamedIndividual}
    declarations = {s for s, _, t in schema.triples((None, RDF.type, None))
                    if t in kinds and isinstance(s, URIRef)}
    properties = set().union(*(set(schema.subjects(RDF.type, t)) for t in (
        OWL.ObjectProperty, OWL.DatatypeProperty, OWL.AnnotationProperty)))
    for graph in (schema, example):
        for subject, predicate, obj in graph:
            if str(predicate).startswith(str(AF)):
                require(predicate in properties, f"Undeclared predicate: {predicate}")
            if isinstance(obj, URIRef) and str(obj).startswith(str(AF)):
                require(obj in declarations, f"Undeclared vocabulary object: {obj}")
    for term in declarations:
        require(schema.value(term, RDFS.label) is not None, f"Missing label: {term}")
        # Annotation properties define the evidence mechanism rather than using it.
        if (term, RDF.type, OWL.AnnotationProperty) not in schema:
            require(schema.value(term, AF.evidenceStatus) is not None, f"Missing evidence status: {term}")
    for individual in example.subjects(RDF.type, OWL.NamedIndividual):
        require((individual, AF.evidenceStatus, Literal("illustrative")) in example,
                f"Example is not marked illustrative: {individual}")
        require(str(example.value(individual, RDFS.label)).startswith("DEMO"),
                f"Example lacks a visible DEMO label: {individual}")
    require(not list(schema.objects(ONTOLOGY, OWL.imports)), "Unexpected external ontology import")
    for cls in schema.subjects(RDF.type, OWL.Class):
        if isinstance(cls, URIRef):
            require(not list(schema.query(
                "ASK { ?cls <http://www.w3.org/2000/01/rdf-schema#subClassOf>+ ?cls }",
                initBindings={"cls": cls}))[0], f"Cyclic class hierarchy: {cls}")
    for cls in (AF.Equipment, AF.MaterialBatch, AF.Activity):
        require((cls, RDFS.subClassOf, AF.Plant) not in schema,
                f"Physical containment incorrectly represented as subclassing: {cls}")


def example_document(schema, example):
    """A separate, self-contained ontology IRI avoids import/network dependencies."""
    graph = clone(schema + example)
    for _, predicate, obj in list(graph.triples((ONTOLOGY, None, None))):
        graph.remove((ONTOLOGY, predicate, obj))
    graph.add((DEMO_ONTOLOGY, RDF.type, OWL.Ontology))
    graph.add((DEMO_ONTOLOGY, OWL.versionIRI, URIRef(f"{DEMO_ONTOLOGY}/0.1.0")))
    graph.add((DEMO_ONTOLOGY, OWL.versionInfo, Literal("0.1.0-illustrative")))
    graph.add((DEMO_ONTOLOGY, RDFS.label, Literal("Aluminium plant — ILLUSTRATIVE EXAMPLE ONLY", lang="en")))
    graph.add((DEMO_ONTOLOGY, AF.evidenceStatus, Literal("illustrative")))
    graph.add((DEMO_ONTOLOGY, RDFS.comment, Literal(
        "Self-contained copy of the review schema plus fictional demonstration individuals. "
        "No names, quantities, capacities, devices, dates, statuses or routes are real plant data. "
        "No external imports; no live connections. Edit the Turtle source files and re-export.", lang="en")))
    return graph


def owl_rl_checks(graph):
    closure = clone(graph)
    DeductiveClosure(OWLRL_Semantics).expand(closure)
    require(not list(closure.subjects(RDF.type, OWL.Nothing)), "OWL RL inferred an instance of owl:Nothing")
    disjoint_sets = []
    for declaration in graph.subjects(RDF.type, OWL.AllDisjointClasses):
        disjoint_sets.append(list(Collection(graph, graph.value(declaration, OWL.members))))
    for classes in disjoint_sets:
        for subject in set(closure.subjects(RDF.type, None)):
            present = [cls for cls in classes if (subject, RDF.type, cls) in closure]
            require(len(present) < 2, f"Disjoint type conflict for {subject}: {present}")
    return closure


def shacl_result(graph, shapes, *, meta=False):
    conforms, report, report_text = validate(
        data_graph=clone(graph), shacl_graph=shapes, inference="rdfs",
        meta_shacl=meta, advanced=False, do_owl_imports=False,
        allow_infos=False, allow_warnings=False,
    )
    require(isinstance(conforms, bool), f"SHACL validation failure: {report_text}")
    return conforms, report, report_text


def question_results(graph):
    """Executable examples of questions the first ontology must be able to answer."""
    queries = {
        "bins_and_installed_locations": """
            SELECT ?bin ?area ?capacity WHERE {
                ?bin a af:Bin ; af:locatedIn ?area ; af:capacityKg ?capacity .
                ?area af:partOf+ ex:Plant01 .
            } ORDER BY ?bin
        """,
        "milling_scrap_to_planned_remelting": """
            SELECT ?milling ?batch ?source ?transfer ?destination ?remelting WHERE {
                ?milling a af:MillingAndSawingOperation ; af:producesBatch ?batch .
                ?source af:containsBatch ?batch .
                ?transfer a af:CollectionTask ; af:transfersBatch ?batch ; af:fromBin ?source ; af:toBin ?destination .
                ?remelting a af:RemeltingOperation ; af:plannedInputBatch ?batch .
            }
        """,
        "bins_with_overlapping_capability_and_purpose": """
            SELECT ?bin WHERE { ?bin a af:SmartBin, af:ScrapBin } ORDER BY ?bin
        """,
        "readings_with_time_units_and_provenance": """
            SELECT ?reading ?entity ?property ?time ?mode ?value ?unit ?state ?location WHERE {
                ?reading a af:Observation ; af:observedEntity ?entity ; af:observedProperty ?property ;
                    af:observedAt ?time ; af:observationMode ?mode .
                OPTIONAL { ?reading af:hasResult ?q . ?q af:numericValue ?value ; af:unit ?unit }
                OPTIONAL { ?reading af:stateValue ?state }
                OPTIONAL { ?reading af:reportedLocation ?location }
            } ORDER BY ?reading
        """,
        "weight_utilization_separate_from_volume_fill": """
            SELECT (?mass / ?capacity * 100 AS ?weightPercent) ?volumePercent WHERE {
                ex:WeightObservation af:hasResult/af:numericValue ?mass .
                ex:MillingScrapBin af:capacityKg ?capacity .
                ex:FillObservation af:hasResult/af:numericValue ?volumePercent .
            }
        """,
        "consumable_shortfall_in_same_unit": """
            SELECT ?required ?available (?required - ?available AS ?shortfall) WHERE {
                ex:ConsumableRequirement af:requiredQuantity ?requirement .
                ?requirement af:numericValue ?required ; af:unit ?unit .
                ex:SpoolingConsumableBin af:containsBatch/af:nominalQuantity ?stock .
                ?stock af:numericValue ?available ; af:unit ?unit .
            }
        """,
        "control_functions_on_cold_mill": """
            SELECT ?function WHERE { ?function a af:ControlFunction ; af:controlsEquipment ex:ColdMill01 }
        """,
        "planned_activities_and_times": """
            SELECT ?activity ?start ?end WHERE {
                ex:Schedule01 af:hasEntry ?entry .
                ?entry af:forActivity ?activity ; af:plannedStart ?start ; af:plannedEnd ?end .
            } ORDER BY ?start
        """,
        "scenario_objectives": """
            SELECT ?objective WHERE { ex:Scenario01 af:hasObjective ?objective } ORDER BY ?objective
        """,
    }
    results = {}
    for name, query in queries.items():
        result = graph.query(PREFIXES + query)
        results[name] = [{str(key): str(value) for key, value in row.asdict().items()} for row in result]
    expected_counts = {
        "bins_and_installed_locations": 6, "milling_scrap_to_planned_remelting": 1,
        "bins_with_overlapping_capability_and_purpose": 3, "readings_with_time_units_and_provenance": 5,
        "weight_utilization_separate_from_volume_fill": 1, "consumable_shortfall_in_same_unit": 1,
        "control_functions_on_cold_mill": 2, "planned_activities_and_times": 2, "scenario_objectives": 7,
    }
    for name, count in expected_counts.items():
        require(len(results[name]) == count, f"Question {name}: expected {count} results, got {len(results[name])}")
    quantities = results["weight_utilization_separate_from_volume_fill"][0]
    require(abs(Decimal(quantities["weightPercent"]) - Decimal("74.6666666667")) < Decimal("0.000001"),
            "Weight utilization calculation is incorrect")
    require(Decimal(quantities["volumePercent"]) == 82, "Volume fill was confused with weight utilization")
    require(Decimal(results["consumable_shortfall_in_same_unit"][0]["shortfall"]) == 10,
            "Expected illustrative shortfall of 10 items")
    return results


def regression_checks(graph, shapes):
    """Deliberately invalid data must be rejected; useful anomalies remain recordable."""
    cases = [
        ("negative_capacity", EX.MillingScrapBin, AF.capacityKg, Literal("-1", datatype=XSD.decimal)),
        ("mobile_bin_in_fixed_scope", EX.MillingScrapBin, AF.isFixed, Literal(False)),
        ("incorrect_weight_unit", EX.WeightResult, AF.unit, AF.Percent),
        ("volume_fill_above_100", EX.FillResult, AF.numericValue, Literal("120", datatype=XSD.decimal)),
        ("missing_observation_time", EX.WeightObservation, AF.observedAt, None),
        ("incompatible_destination_material", EX.RemeltInputBin, AF.acceptsMaterialType, AF.PackagingMaterial),
        ("reversed_schedule", EX.CollectionEntry, AF.plannedEnd, Literal("2026-11-30T04:00:00Z", datatype=XSD.dateTime)),
        ("fractional_item_count", EX.ConsumableQuantity, AF.numericValue, Literal("1.5", datatype=XSD.decimal)),
        ("missing_inventory_time", EX.MillingScrapBin, AF.inventoryAsOf, None),
        ("timezone_missing", EX.WeightObservation, AF.observedAt, Literal("2026-11-30T04:00:00", datatype=XSD.dateTime)),
    ]
    outcomes = {}
    for name, subject, predicate, value in cases:
        mutated = clone(graph)
        mutated.remove((subject, predicate, None))
        if value is not None:
            mutated.add((subject, predicate, value))
        conforms, _, _ = shacl_result(mutated, shapes)
        require(not conforms, f"Invalid case was accepted: {name}")
        outcomes[name] = "rejected as expected"

    extra = {
        "multiple_bin_locations": [(EX.MillingScrapBin, AF.locatedIn, EX.Remelting)],
        "containment_cycle": [(EX.Plant01, AF.partOf, EX.Foundry)],
        "process_dependency_cycle": [(EX.RemeltJob, AF.directlyPrecedes, EX.MillingJob)],
        "planned_operation_claiming_consumption": [(EX.RemeltJob, AF.consumesBatch, EX.ScrapBatch17)],
    }
    for name, triples in extra.items():
        mutated = clone(graph)
        for triple in triples:
            mutated.add(triple)
        conforms, _, _ = shacl_result(mutated, shapes)
        require(not conforms, f"Invalid case was accepted: {name}")
        outcomes[name] = "rejected as expected"

    measured = clone(graph)
    measured.set((EX.TemperatureObservation, AF.observationMode, Literal("measured")))
    conforms, _, _ = shacl_result(measured, shapes)
    require(not conforms, "Measured observation without sensor was accepted")
    outcomes["measured_reading_without_sensor"] = "rejected as expected"

    # A real overload must be representable; capacity is not a sensor clamp.
    for name, subject, predicate, value in [
        ("overload_remains_recordable", EX.WeightResult, AF.numericValue, Literal("900", datatype=XSD.decimal)),
        ("negative_celsius_is_valid", EX.TemperatureResult, AF.numericValue, Literal("-20", datatype=XSD.decimal)),
    ]:
        mutated = clone(graph)
        mutated.set((subject, predicate, value))
        conforms, _, details = shacl_result(mutated, shapes)
        require(conforms, f"Valid case rejected: {name}\n{details}")
        outcomes[name] = "accepted as expected"
    return outcomes


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--export", action="store_true", help="Regenerate both RDF/XML .owl files from Turtle sources")
    parser.add_argument("--self-test", action="store_true", help="Exercise domain-error and valid-anomaly regression cases")
    args = parser.parse_args()
    schema = Graph().parse(ROOT / "aluminium-foundry.ttl", format="turtle")
    example = Graph().parse(ROOT / "example-plant.ttl", format="turtle")
    shapes = Graph().parse(ROOT / "constraints.shacl.ttl", format="turtle")
    schema_checks(schema, example)
    combined = schema + example
    documents = {"aluminium-foundry.owl": schema, "example-plant.owl": example_document(schema, example)}
    for filename, expected in documents.items():
        path = ROOT / filename
        if args.export:
            expected.serialize(path, format="xml", encoding="utf-8")
        actual = Graph().parse(path, format="xml")
        require(isomorphic(expected, actual), f"RDF/XML differs from its source: {filename}; run --export")

    conforms, _, details = shacl_result(combined, shapes, meta=True)
    require(conforms, f"Example data violates the SHACL profile:\n{details}")
    closure = owl_rl_checks(combined)
    questions = question_results(closure)
    regressions = regression_checks(combined, shapes) if args.self_test else {}
    report = {
        "status": "passed", "ontology_version": "0.1.0-draft",
        "validated_at_utc": datetime.now(timezone.utc).isoformat(),
        "libraries": {name: version(name) for name in ("rdflib", "pyshacl", "owlrl")},
        "counts": {
            "classes": len({s for s in schema.subjects(RDF.type, OWL.Class) if isinstance(s, URIRef)}),
            "object_properties": len(set(schema.subjects(RDF.type, OWL.ObjectProperty))),
            "data_properties": len(set(schema.subjects(RDF.type, OWL.DatatypeProperty))),
            "vocabulary_individuals": len(set(schema.subjects(RDF.type, OWL.NamedIndividual))),
            "illustrative_individuals": len(set(example.subjects(RDF.type, OWL.NamedIndividual))),
            "schema_triples": len(schema), "example_triples": len(example),
        },
        "checks": {
            "declared_vocabulary_and_evidence": "passed",
            "rdf_xml_turtle_equivalence": "passed for both .owl files",
            "shacl_shape_well_formedness_and_example_conformance": "passed",
            "owl_rl_and_declared_disjoint_categories": "passed",
            "competency_questions": len(questions),
            "regression_cases": len(regressions),
        },
        "competency_question_results": questions,
        "regression_results": regressions,
        "limits": [
            "OWL RL plus explicit disjoint-category checks is not complete OWL 2 DL consistency verification.",
            "No GUI verification in Protege and no verification against a physical plant.",
            "All example individuals and operational values are illustrative.",
            "SHACL checks selected configuration/data rules, not complete process, route or schedule feasibility.",
            "No simulation, solver, live telemetry ingestion or Ditto integration was executed.",
        ],
    }
    report_path = ROOT / "validation-report.json"
    report_path.write_text(json.dumps(report, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    print(json.dumps({"status": report["status"], "counts": report["counts"], "checks": report["checks"],
                      "report": str(report_path)}, indent=2))


if __name__ == "__main__":
    main()
