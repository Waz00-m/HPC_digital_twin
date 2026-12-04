"""End-to-end lifecycle tests for OntologyManager (Layer 1 -> Layer 2A save/reload -> Layer 2B two-pass batch -> Pellet SWRL & HermiT -> Export & pySHACL)."""

from __future__ import annotations

from pathlib import Path

from fastapi.testclient import TestClient
import pytest

from industrial_twin_engine.api import create_app
from industrial_twin_engine.config import ReasonerConfig
from industrial_twin_engine.ontology import check_java_runtime
from industrial_twin_engine.ontology.ontology_manager import OntologyManager


def test_hierarchy_tree_and_inherited_class_profile() -> None:
    mgr = OntologyManager()
    tree = mgr.get_class_hierarchy_tree()
    assert len(tree) == 1
    assert tree[0]["name"] == "IndustrialEntity"
    child_names = {c["name"] for c in tree[0]["children"]}
    assert child_names == {
        "StructuralHierarchyEntity",
        "PhysicalEntity",
        "OperationalEntity",
        "DigitalTwinEntity",
    }

    profile = mgr.discover_class_profile("StorageUnit")
    assert "Asset" in profile["ancestors"]
    assert "PhysicalEntity" in profile["ancestors"]
    data_prop_names = {p["name"] for p in profile["data_properties"]}
    obj_prop_names = {p["name"] for p in profile["object_properties"]}
    # Inherits from IndustrialEntity, PhysicalEntity, and Asset!
    assert {"entityId", "displayName", "ratedCapacity", "alertThresholdPercent", "assetTag"}.issubset(data_prop_names)
    assert {"locatedInSection", "hasSensor", "hasEndpoint", "storesMaterial"}.issubset(obj_prop_names)
    assert "Device" in profile["disjoint_with"]


def test_full_layer2a_save_reload_swrl_and_two_pass_batch_instantiation(tmp_path: Path) -> None:
    """Proves the complete Slide 1 OntologyManager lifecycle:
      1) Load Layer 1 -> Author Layer 2A classes, properties, OWL restriction, and Pellet SWRL rule -> Save schema.owl
      2) Open a brand-new OntologyManager -> Load Layer 1 + saved Layer 2A schema.owl -> Discover everything!
      3) Run order-independent two-pass batch instantiation (children BEFORE parents!) -> Save & reason with Pellet!
      4) Verify SWRL rule fires (`targetMeltTempC > 700` -> `HighTempCriticalAsset`) + exports .owl/.ttl/.jsonld + passes pySHACL Gate 1!
    """
    if not check_java_runtime().available:
        pytest.skip("Java runtime unavailable")

    # Step 1: Author Layer 2A domain schema & save it to disk
    author_mgr = OntologyManager()
    domain_onto = author_mgr.create_domain_ontology(
        "http://industrial-twin.org/ontology/domains/test-foundry",
        label="Test Foundry Schema",
    )
    author_mgr.define_subclass("MeltingFurnace", "Equipment", label="Melting Furnace")
    author_mgr.define_subclass("HoldingFurnace", "Equipment", extra_parents=["StorageUnit"], label="Holding Furnace")
    author_mgr.define_subclass("HighTempCriticalAsset", "Equipment", label="High-Temp Critical Asset")
    author_mgr.define_data_property("targetMeltTempC", "MeltingFurnace", datatype="xsd:double", functional=True)
    author_mgr.add_class_restriction("MeltingFurnace", "locatedInSection", kind="some", target="Section")
    author_mgr.add_swrl_rule(
        "MeltingFurnace(?f), targetMeltTempC(?f, ?t), greaterThan(?t, 700.0) -> HighTempCriticalAsset(?f)",
        label="High Temperature Criticality Rule",
    )

    domain_owl_path = tmp_path / "test_foundry_schema.owl"
    author_mgr.save_ontology(domain_owl_path, onto=domain_onto)
    assert domain_owl_path.is_file()

    # Step 2: Brand-new isolated OntologyManager loads Layer 1 + saved Layer 2A schema
    runtime_mgr = OntologyManager()
    runtime_mgr.load_domain_ontology(domain_owl_path)
    schema = runtime_mgr.discover_schema()

    class_names = {c["name"] for c in schema["classes"]}
    assert {"MeltingFurnace", "HoldingFurnace", "HighTempCriticalAsset"}.issubset(class_names)
    assert schema["summary"]["swrl_rule_count"] >= 1
    assert schema["summary"]["restriction_count"] >= 1

    mf_profile = runtime_mgr.discover_class_profile("MeltingFurnace")
    assert any(p["name"] == "targetMeltTempC" for p in mf_profile["data_properties"])
    assert any(r["property"] == "locatedInSection" and r["kind"] == "some" for r in mf_profile["restrictions"])

    # Step 3: Layer 2B two-pass batch instantiation in REVERSE dependency order (Sensors & Furnaces BEFORE Sections & Plant!)
    runtime_mgr.create_instance_ontology("http://industrial-twin.org/ontology/instances/test-foundry-plant")
    records = [
        {
            "class": "Sensor",
            "name": "tc_furnace_1",
            "data_properties": {"entityId": "tc-f1", "samplingIntervalSec": 2.0},
            "object_properties": {"monitorsAsset": "furnace_hot_1"},
        },
        {
            "class": "MeltingFurnace",
            "name": "furnace_hot_1",
            "data_properties": {"entityId": "f-hot-1", "ratedCapacity": 3000.0, "targetMeltTempC": 760.0},
            "object_properties": {"locatedInSection": "sec_remelt"},
        },
        {
            "class": "MeltingFurnace",
            "name": "furnace_warm_2",
            "data_properties": {"entityId": "f-warm-2", "ratedCapacity": 1500.0, "targetMeltTempC": 620.0},
            "object_properties": {"locatedInSection": "sec_remelt"},
        },
        {
            "class": "Section",
            "name": "sec_remelt",
            "data_properties": {"entityId": "sec-remelt"},
            "object_properties": {"partOfUnit": "plant_1"},
        },
        {
            "class": "ManufacturingUnit",
            "name": "plant_1",
            "data_properties": {"entityId": "foundry-plant-1"},
        },
    ]
    batch_report = runtime_mgr.instantiate_batch(records, strict=True)
    assert batch_report.success is True
    assert batch_report.created_count == 5
    assert batch_report.object_links_created == 4

    # Step 4: Run Pellet reasoning (SWRL + OWL 2 DL classification + transitive containment)
    reason_report = runtime_mgr.run_reasoner(ReasonerConfig(engine="pellet"))
    assert reason_report.consistent is True, reason_report.error
    # SWRL rule fired ONLY for furnace_hot_1 (760 > 700), NOT for furnace_warm_2 (620 <= 700)!
    assert "HighTempCriticalAsset" in reason_report.inferred_types.get("furnace_hot_1", [])
    assert "HighTempCriticalAsset" not in reason_report.inferred_types.get("furnace_warm_2", [])
    assert "MonitoredAsset" in reason_report.inferred_types.get("furnace_hot_1", [])

    # Step 5: Discover individuals, export .owl/.ttl/.jsonld, and validate pySHACL Gate 1
    individuals = runtime_mgr.discover_individuals("MeltingFurnace")
    assert len(individuals) == 2

    exported = runtime_mgr.export_artifacts(tmp_path / "out", stem="test_foundry_final")
    assert Path(exported["owl"]).is_file()
    assert Path(exported["ttl"]).is_file()
    assert Path(exported["jsonld"]).is_file()

    shacl_report = runtime_mgr.validate_shacl()
    assert shacl_report.conforms is True, shacl_report.results_text


def test_fastapi_tree_and_class_profile_endpoints() -> None:
    client = TestClient(create_app())

    r_tree = client.get("/api/ontology/core/tree")
    assert r_tree.status_code == 200
    assert r_tree.json()[0]["name"] == "IndustrialEntity"

    r_profile = client.get("/api/ontology/core/classes/StorageUnit")
    assert r_profile.status_code == 200
    assert "Asset" in r_profile.json()["ancestors"]

    r_missing = client.get("/api/ontology/core/classes/NonExistentClassXYZ")
    assert r_missing.status_code == 404
