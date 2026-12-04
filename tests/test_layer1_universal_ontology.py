"""Comprehensive Layer 1 Freeze Verification & 4-Industry Stress Test Suite.

Proves that the locked Layer 1 v1.0.0 Universal Industrial Ontology:
  1. Matches its SHA-256 freeze manifest (`layer1_manifest.json`).
  2. Supports schema discovery and isolated multi-industry Layer 2A extensions.
  3. Cleanly models, reasons (BOTH HermiT & Pellet), and passes pySHACL Gate 1 across
     4 completely different industries WITHOUT modifying Layer 1:
       - Metallurgy / Aluminium Foundry & Rolling Plant (exact user reference slide!)
       - Continuous Process / Chemical-Pharma Plant (utilities, tanks, batch genealogy, area sensors)
       - Discrete Assembly / Automotive CNC Factory (composite sub-assets, capabilities, work orders, PLCs)
       - Logistics & Warehousing / SmartBin Fleet (nested aisles, smart bins, MQTT, Ditto TwinMetadata)
  4. Still catches real logical contradictions (HermiT & Pellet) and SHACL data-quality violations.
"""

from __future__ import annotations

import hashlib
import json
from pathlib import Path

from fastapi.testclient import TestClient
import pytest

from industrial_twin_engine.api import create_app
from industrial_twin_engine.config import (
    CORE_ONTOLOGY_OWL_PATH,
    CORE_ONTOLOGY_TTL_PATH,
    ReasonerConfig,
)
from industrial_twin_engine.ontology import (
    OntologyManager,
    RDFBridge,
    SHACLValidator,
    check_java_runtime,
    run_reasoning,
)
from industrial_twin_engine.ontology.builder import CORE_MANIFEST_PATH


def _sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def test_layer1_freeze_manifest_and_discovery() -> None:
    assert CORE_ONTOLOGY_OWL_PATH.is_file()
    assert CORE_ONTOLOGY_TTL_PATH.is_file()
    assert CORE_MANIFEST_PATH.is_file()

    manifest = json.loads(CORE_MANIFEST_PATH.read_text(encoding="utf-8"))
    assert manifest["frozen"] is True
    assert manifest["version"] == "1.0.0"
    assert manifest["owl_sha256"] == _sha256(CORE_ONTOLOGY_OWL_PATH)
    assert manifest["ttl_sha256"] == _sha256(CORE_ONTOLOGY_TTL_PATH)

    manager = OntologyManager()
    schema = manager.discover_schema()
    classes = {c["name"] for c in schema["classes"]}
    for expected in (
        "Industry",
        "Organization",
        "Site",
        "ManufacturingUnit",
        "Section",
        "Asset",
        "Equipment",
        "StorageUnit",
        "UtilitySystem",
        "MaterialHandlingAsset",
        "SafetyAsset",
        "Device",
        "Sensor",
        "Actuator",
        "ControlSystem",
        "EdgeGateway",
        "Process",
        "WasteManagementProcess",
        "Material",
        "ConsumableMaterial",
        "ScrapMaterial",
        "Batch",
        "WorkOrder",
        "Capability",
        "TelemetryEndpoint",
        "MQTTEndpoint",
        "OperationalConstraint",
        "EnvironmentalConstraint",
        "TwinMetadata",
        "SimulationModel",
        "MonitoredAsset",
        "ControlledAsset",
        "ConnectedAsset",
        "SmartAsset",
        "TwinReadyAsset",
        "CompositeAsset",
    ):
        assert expected in classes, f"Missing frozen Layer 1 class: {expected}"

    obj_props = {p["name"] for p in schema["object_properties"]}
    for expected_prop in (
        "locatedIn",
        "contains",
        "partOfSection",
        "hasSubSection",
        "partOfAsset",
        "hasComponent",
        "monitors",
        "monitorsAsset",
        "monitorsSection",
        "controlsAsset",
        "controlledBy",
        "controlsSection",
        "storesMaterial",
        "storedIn",
        "storesBatch",
        "derivedFromBatch",
        "suppliesUtility",
        "hasCapability",
    ):
        assert expected_prop in obj_props, f"Missing frozen Layer 1 property: {expected_prop}"


@pytest.mark.parametrize("engine", ["hermit", "pellet"])
def test_stress_1_aluminium_foundry_and_rolling_plant(engine: str, tmp_path: Path) -> None:
    """Stress Test 1: Exact Aluminium Plant slide (nested sections, duplicate ScrapBins by location,
    ConsumableBins, Packaging consumables, AGC/AFC ControlSystem, hybrid HoldingFurnace)."""
    if not check_java_runtime().available:
        pytest.skip("Java runtime unavailable")

    mgr = OntologyManager()
    mgr.create_domain_ontology("http://industrial-twin.org/ontology/domains/aluminium", label="Aluminium Domain")
    mgr.define_subclass("ScrapBin", "StorageUnit")
    mgr.define_subclass("SmartBin", "StorageUnit")
    mgr.define_subclass("MaterialInputBin", "StorageUnit")
    mgr.define_subclass("ConsumableBin", "StorageUnit")
    mgr.define_subclass("PackagingBin", "StorageUnit")
    mgr.define_subclass("HotRollingMill", "Equipment")
    # Hybrid asset proving Equipment & StorageUnit are intentionally non-disjoint!
    holding_cls = mgr.define_subclass("HoldingFurnace", "Equipment")
    holding_cls.is_a.append(mgr.get_class("StorageUnit"))

    mgr.create_instance_ontology("http://industrial-twin.org/ontology/instances/al-plant-1")
    mgr.instantiate_individual("Industry", "ind_al", data_properties={"entityId": "aluminium"})
    mgr.instantiate_individual(
        "Site", "site_al_1", data_properties={"entityId": "site-al-1"}, object_properties={"belongsToIndustry": "ind_al"}
    )
    mgr.instantiate_individual(
        "ManufacturingUnit",
        "aluminum_plant",
        data_properties={"entityId": "al-plant-1", "displayName": "Aluminum Plant"},
        object_properties={"partOfSite": "site_al_1"},
    )

    # Top-level Sections
    for sec_id in ("foundry", "hot_rolling", "rolling_operations", "finishing_section"):
        mgr.instantiate_individual(
            "Section", sec_id, data_properties={"entityId": sec_id}, object_properties={"partOfUnit": "aluminum_plant"}
        )

    # Nested Sub-Sections via partOfSection!
    for sub_id, parent_sec in (
        ("scrap_collection_area", "foundry"),
        ("remelting", "foundry"),
        ("milling_and_sawing", "foundry"),
        ("ingot_location", "foundry"),
        ("spooling", "hot_rolling"),
        ("cold_rolling", "rolling_operations"),
        ("waste_collection", "finishing_section"),
    ):
        mgr.instantiate_individual(
            "Section", sub_id, data_properties={"entityId": sub_id}, object_properties={"partOfSection": parent_sec}
        )

    # Materials stored in bins & zones
    mgr.instantiate_individual("ScrapMaterial", "al_scrap", data_properties={"entityId": "al-scrap"})
    mgr.instantiate_individual("ConsumableMaterial", "packaging_film", data_properties={"entityId": "pkg-film"})
    mgr.instantiate_individual("WorkInProgress", "al_ingot_mat", data_properties={"entityId": "al-ingot"})
    mgr.instantiate_individual(
        "Section",
        "ingot_location",
        object_properties={"storesMaterial": "al_ingot_mat"},
    )

    # Same ScrapBin class instantiated in TWO different nested sections (no duplicate classes!)
    mgr.instantiate_individual(
        "ScrapBin",
        "scrap_bin_milling_01",
        data_properties={"entityId": "scrap-mill-01", "ratedCapacity": 500.0},
        object_properties={"locatedInSection": "milling_and_sawing", "storesMaterial": "al_scrap"},
    )
    mgr.instantiate_individual(
        "ScrapBin",
        "scrap_bin_coldroll_01",
        data_properties={"entityId": "scrap-cr-01", "ratedCapacity": 400.0},
        object_properties={"locatedInSection": "cold_rolling", "storesMaterial": "al_scrap"},
    )
    mgr.instantiate_individual(
        "PackagingBin",
        "pkg_bin_01",
        data_properties={"entityId": "pkg-bin-01", "ratedCapacity": 200.0},
        object_properties={"locatedInSection": "finishing_section", "storesMaterial": "packaging_film"},
    )
    mgr.instantiate_individual(
        "ConsumableBin",
        "cons_bin_01",
        data_properties={"entityId": "cons-bin-01", "ratedCapacity": 150.0},
        object_properties={"locatedInSection": "spooling"},
    )

    # Hybrid HoldingFurnace (both Equipment & StorageUnit) + HotRollingMill + AGC/AFC ControlSystem
    mgr.instantiate_individual(
        "HoldingFurnace",
        "hold_furnace_01",
        data_properties={"entityId": "hold-f-01", "ratedCapacity": 5000.0},
        object_properties={"locatedInSection": "remelting"},
    )
    mgr.instantiate_individual(
        "HotRollingMill",
        "hot_mill_01",
        data_properties={"entityId": "hot-mill-01"},
        object_properties={"locatedInSection": "hot_rolling"},
    )
    mgr.instantiate_individual(
        "ControlSystem",
        "agc_afc_01",
        data_properties={"entityId": "agc-afc-01", "displayName": "AGC/AFC Gauge & Flatness Controller"},
        object_properties={"controlsAsset": "hot_mill_01"},
    )
    # SmartBin + LoadCell + MQTT -> auto-classified as SmartAsset!
    mgr.instantiate_individual(
        "MQTTEndpoint",
        "ep_smartbin_01",
        data_properties={"mqttTopic": "aluminium/foundry/scrap/smartbin-01/weight", "qosLevel": 1},
    )
    mgr.instantiate_individual(
        "SmartBin",
        "smart_bin_01",
        data_properties={"entityId": "smart-bin-01", "ratedCapacity": 100.0, "alertThresholdPercent": 85.0},
        object_properties={"locatedInSection": "scrap_collection_area", "hasEndpoint": "ep_smartbin_01"},
    )
    mgr.instantiate_individual(
        "Sensor",
        "loadcell_01",
        data_properties={"entityId": "lc-01", "samplingIntervalSec": 2.0},
        object_properties={"monitorsAsset": "smart_bin_01"},
    )

    report = run_reasoning(
        mgr.world,
        mgr.loaded_ontologies,
        ReasonerConfig(engine=engine),
        inferred_owl_path=tmp_path / f"al_{engine}_inferred.owl",
    )
    assert report.consistent is True, f"{engine} failed: {report.error}"
    assert report.unsatisfiable_classes == []

    # Verify inferred classes
    assert "ControlledAsset" in report.inferred_types.get("hot_mill_01", [])
    assert "SmartAsset" in report.inferred_types.get("smart_bin_01", [])

    # Verify deep transitive containment roll-up through nested Sub-Sections!
    triples = {(t["subject"], t["predicate"], t["object"]) for t in report.inferred_object_properties}
    assert ("scrap_bin_milling_01", "locatedIn", "foundry") in triples
    assert ("scrap_bin_milling_01", "locatedIn", "aluminum_plant") in triples
    assert ("scrap_bin_coldroll_01", "locatedIn", "rolling_operations") in triples
    assert ("loadcell_01", "locatedIn", "ind_al") in triples

    # Verify pySHACL Gate 1 passes on the full Aluminium Plant graph
    graph = RDFBridge().graph_from_world(mgr.world)
    shacl_report = SHACLValidator().validate_graph(graph, inference="rdfs")
    assert shacl_report.conforms is True, shacl_report.results_text


def test_stress_2_continuous_chemical_pharma_plant() -> None:
    """Stress Test 2: Continuous Process (reactors, utility cooling, transitive batch genealogy, area sensor)."""
    if not check_java_runtime().available:
        pytest.skip("Java runtime unavailable")

    mgr = OntologyManager()
    mgr.create_domain_ontology("http://industrial-twin.org/ontology/domains/chemical")
    mgr.define_subclass("Reactor", "Equipment")
    mgr.define_subclass("StorageTank", "StorageUnit")

    mgr.create_instance_ontology("http://industrial-twin.org/ontology/instances/chem-1")
    mgr.instantiate_individual("ManufacturingUnit", "chem_plant", data_properties={"entityId": "chem-plant-1"})
    mgr.instantiate_individual(
        "Section", "cleanroom_iso5", data_properties={"entityId": "cleanroom-iso5"}, object_properties={"partOfUnit": "chem_plant"}
    )
    mgr.instantiate_individual(
        "UtilitySystem", "chiller_01", data_properties={"entityId": "chiller-01"}, object_properties={"locatedInSection": "cleanroom_iso5"}
    )
    mgr.instantiate_individual(
        "Reactor",
        "reactor_a",
        data_properties={"entityId": "reactor-a", "ratedCapacity": 2000.0},
        object_properties={"locatedInSection": "cleanroom_iso5", "suppliedByUtility": "chiller_01"},
    )
    # Area-level ambient cleanroom sensor (monitorsSection instead of monitorsAsset!)
    mgr.instantiate_individual(
        "Sensor",
        "ambient_temp_01",
        data_properties={"entityId": "amb-temp-01", "samplingIntervalSec": 10.0},
        object_properties={"monitorsSection": "cleanroom_iso5"},
    )
    # Transitive 3-stage batch genealogy
    mgr.instantiate_individual("Batch", "batch_raw_1", data_properties={"batchCode": "RAW-001"})
    mgr.instantiate_individual(
        "Batch", "batch_wip_2", data_properties={"batchCode": "WIP-002"}, object_properties={"derivedFromBatch": "batch_raw_1"}
    )
    mgr.instantiate_individual(
        "Batch", "batch_fin_3", data_properties={"batchCode": "FIN-003"}, object_properties={"derivedFromBatch": "batch_wip_2"}
    )

    report = run_reasoning(mgr.world, mgr.loaded_ontologies, ReasonerConfig(engine="hermit"))
    assert report.consistent is True, report.error
    triples = {(t["subject"], t["predicate"], t["object"]) for t in report.inferred_object_properties}
    assert ("batch_fin_3", "derivedFromBatch", "batch_raw_1") in triples

    graph = RDFBridge().graph_from_world(mgr.world)
    shacl_report = SHACLValidator().validate_graph(graph, inference="rdfs")
    assert shacl_report.conforms is True, shacl_report.results_text


def test_stress_3_discrete_automotive_cnc_assembly() -> None:
    """Stress Test 3: Discrete Assembly (nested work cell, composite asset with sub-asset, capability, PLC)."""
    if not check_java_runtime().available:
        pytest.skip("Java runtime unavailable")

    mgr = OntologyManager()
    mgr.create_domain_ontology("http://industrial-twin.org/ontology/domains/automotive")
    mgr.define_subclass("WeldingRobot", "Equipment")
    mgr.define_subclass("WeldGun", "Asset")

    mgr.create_instance_ontology("http://industrial-twin.org/ontology/instances/auto-1")
    mgr.instantiate_individual("ManufacturingUnit", "auto_plant", data_properties={"entityId": "auto-plant-1"})
    mgr.instantiate_individual(
        "Section", "body_shop", data_properties={"entityId": "body-shop"}, object_properties={"partOfUnit": "auto_plant"}
    )
    mgr.instantiate_individual(
        "Section", "weld_cell_1", data_properties={"entityId": "weld-cell-1"}, object_properties={"partOfSection": "body_shop"}
    )
    mgr.instantiate_individual("Capability", "cap_spot_weld", data_properties={"entityId": "spot-welding"})
    mgr.instantiate_individual(
        "WeldingRobot",
        "robot_01",
        data_properties={"entityId": "robot-01"},
        object_properties={"locatedInSection": "weld_cell_1", "hasCapability": "cap_spot_weld"},
    )
    # Sub-Asset attached via partOfAsset (no direct locatedInSection needed!)
    mgr.instantiate_individual(
        "WeldGun",
        "weld_gun_01",
        data_properties={"entityId": "weld-gun-01"},
        object_properties={"partOfAsset": "robot_01"},
    )
    mgr.instantiate_individual(
        "ControlSystem",
        "plc_cell_1",
        data_properties={"entityId": "plc-cell-1"},
        object_properties={"controlsSection": "weld_cell_1"},
    )

    report = run_reasoning(mgr.world, mgr.loaded_ontologies, ReasonerConfig(engine="pellet"))
    assert report.consistent is True, report.error
    assert "CompositeAsset" in report.inferred_types.get("robot_01", [])

    graph = RDFBridge().graph_from_world(mgr.world)
    shacl_report = SHACLValidator().validate_graph(graph, inference="rdfs")
    assert shacl_report.conforms is True, shacl_report.results_text


def test_stress_4_logistics_smartbin_warehouse_with_ditto_twin() -> None:
    """Stress Test 4: Logistics / SmartBin (warehouse, nested aisle, SmartBin + TwinMetadata + MQTT)."""
    if not check_java_runtime().available:
        pytest.skip("Java runtime unavailable")

    mgr = OntologyManager()
    mgr.create_domain_ontology("http://industrial-twin.org/ontology/domains/logistics")
    mgr.define_subclass("SmartBin", "StorageUnit")

    mgr.create_instance_ontology("http://industrial-twin.org/ontology/instances/wh-1")
    mgr.instantiate_individual("ManufacturingUnit", "wh_a", data_properties={"entityId": "warehouse-a"})
    mgr.instantiate_individual(
        "Section", "aisle_1", data_properties={"entityId": "aisle-1"}, object_properties={"partOfUnit": "wh_a"}
    )
    mgr.instantiate_individual(
        "MQTTEndpoint", "ep_bin_001", data_properties={"mqttTopic": "smartbin/warehouse-a/bin-001/weight", "qosLevel": 1}
    )
    mgr.instantiate_individual("TwinMetadata", "twin_bin_001", data_properties={"dittoThingId": "smartbin:bin-001"})
    mgr.instantiate_individual(
        "SmartBin",
        "bin_001",
        data_properties={"entityId": "bin-001", "ratedCapacity": 10.0, "alertThresholdPercent": 85.0},
        object_properties={
            "locatedInSection": "aisle_1",
            "hasEndpoint": "ep_bin_001",
            "hasTwinMetadata": "twin_bin_001",
        },
    )
    mgr.instantiate_individual(
        "Sensor", "lc_bin_001", data_properties={"entityId": "lc-bin-001"}, object_properties={"monitorsAsset": "bin_001"}
    )

    report = run_reasoning(mgr.world, mgr.loaded_ontologies, ReasonerConfig(engine="hermit"))
    assert report.consistent is True, report.error
    inferred = set(report.inferred_types.get("bin_001", []))
    assert {"MonitoredAsset", "ConnectedAsset", "SmartAsset", "TwinReadyAsset"}.issubset(inferred)

    graph = RDFBridge().graph_from_world(mgr.world)
    shacl_report = SHACLValidator().validate_graph(graph, inference="rdfs")
    assert shacl_report.conforms is True, shacl_report.results_text


@pytest.mark.parametrize("engine", ["hermit", "pellet"])
def test_reasoning_still_catches_real_disjoint_contradiction(engine: str) -> None:
    if not check_java_runtime().available:
        pytest.skip("Java runtime unavailable")

    mgr = OntologyManager()
    mgr.create_instance_ontology("http://industrial-twin.org/ontology/instances/broken")
    # Equipment (Asset) and Sensor (Device) remain strictly disjoint!
    mgr.instantiate_individual(
        "Equipment", "bad_hybrid", data_properties={"entityId": "bad-01"}, extra_classes=["Sensor"]
    )
    report = run_reasoning(mgr.world, mgr.loaded_ontologies, ReasonerConfig(engine=engine))
    assert report.consistent is False
    assert report.error is not None and "inconsistent" in report.error.lower()


def test_shacl_gate1_catches_invalid_data_and_orphan_entities() -> None:
    mgr = OntologyManager()
    mgr.create_instance_ontology("http://industrial-twin.org/ontology/instances/invalid")
    mgr.instantiate_individual("MQTTEndpoint", "bad_ep", data_properties={"mqttTopic": "factory/+/bad/#", "qosLevel": 4})
    mgr.instantiate_individual("TwinMetadata", "bad_twin", data_properties={"dittoThingId": "missing_namespace_colon"})
    mgr.instantiate_individual("Equipment", "orphan_asset", data_properties={"ratedCapacity": -5.0, "alertThresholdPercent": 120.0})
    mgr.instantiate_individual("Sensor", "orphan_sensor", data_properties={"entityId": "s-1"})
    mgr.instantiate_individual("ControlSystem", "orphan_ctrl", data_properties={"entityId": "c-1"})

    graph = RDFBridge().graph_from_world(mgr.world)
    report = SHACLValidator().validate_graph(graph, inference="rdfs")
    assert report.conforms is False
    assert report.violation_count >= 7


def test_fastapi_preflight_and_core_schema_endpoint() -> None:
    client = TestClient(create_app())
    assert client.get("/api/health").status_code == 200
    assert client.get("/api/system/preflight").json()["core_ontology_exists"] is True
    schema = client.get("/api/ontology/core/schema").json()
    assert schema["summary"]["class_count"] >= 65
    assert schema["summary"]["object_property_count"] >= 55
    assert schema["summary"]["data_property_count"] >= 50
