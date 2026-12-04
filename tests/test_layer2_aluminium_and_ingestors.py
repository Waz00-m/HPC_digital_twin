"""End-to-end tests for Layer 2A (Aluminium Domain Schema + SWRL + SHACL) and Layer 2B (Excel/CSV/JSON Ingestors + Pipeline + FastAPI Upload)."""

from __future__ import annotations

from pathlib import Path

from fastapi.testclient import TestClient
import pytest

from industrial_twin_engine.api import create_app
from industrial_twin_engine.config import PACKAGE_ROOT, ReasonerConfig
from industrial_twin_engine.ingestors import InstantiationPipeline
from industrial_twin_engine.ontology import check_java_runtime
from industrial_twin_engine.ontology.domains import discover_domains, get_domain_spec

SAMPLES_DIR = PACKAGE_ROOT / "samples" / "aluminium_foundry"


def test_domain_registry_discovers_aluminium_layer2a() -> None:
    domains = discover_domains()
    assert "aluminium" in domains
    spec = get_domain_spec("aluminium")
    assert spec.schema_owl_path.is_file()
    assert spec.schema_ttl_path is not None and spec.schema_ttl_path.is_file()
    assert spec.shapes_path is not None and spec.shapes_path.is_file()


def test_layer2b_excel_multisheet_pellet_swrl_and_shacl_gate1(tmp_path: Path) -> None:
    """Full end-to-end test: multi-sheet aluminium_plant.xlsx -> Layer 2B -> Pellet SWRL -> .owl/.ttl/.jsonld -> pySHACL Gate 1."""
    if not check_java_runtime().available:
        pytest.skip("Java runtime unavailable")

    xlsx_path = SAMPLES_DIR / "aluminium_plant.xlsx"
    assert xlsx_path.is_file()

    pipeline = InstantiationPipeline()
    result, mgr = pipeline.run_file(
        xlsx_path,
        domain="aluminium",
        output_dir=tmp_path,
        output_stem="Aluminium_from_xlsx",
        reasoner_config=ReasonerConfig(engine="pellet"),
    )

    assert result.source_format == "xlsx"
    assert result.ingested_record_count == 45
    assert result.unmapped_columns == []
    assert result.instantiation["success"] is True
    assert result.instantiation["created_count"] == 45
    assert result.reasoning["consistent"] is True, result.reasoning.get("error")
    assert result.validation["conforms"] is True, result.validation.get("results_text")
    assert result.ready_for_business_logic is True

    # Verify Pellet SWRL Rule 1: targetMeltTempC > 700 -> HighTempCriticalEquipment
    inferred_types = result.reasoning["inferred_types"]
    assert "HighTempCriticalEquipment" in inferred_types.get("furnace_remelt_01", [])
    assert "HighTempCriticalEquipment" not in inferred_types.get("furnace_remelt_02", [])

    # Verify Pellet SWRL Rule 2: ratedCapacity > 300 -> HighCapacityBin
    assert "HighCapacityBin" in inferred_types.get("smart_bin_01", [])
    assert "HighCapacityBin" not in inferred_types.get("smart_bin_02", [])

    # Verify OWL 2 DL defined classes (AGCControlledMill, SmartAsset, TwinReadyAsset)
    assert "AGCControlledMill" in inferred_types.get("hot_rolling_mill_01", [])
    assert "AGCControlledMill" in inferred_types.get("cold_rolling_mill_01", [])
    assert "SmartAsset" in inferred_types.get("smart_bin_01", [])
    assert "TwinReadyAsset" in inferred_types.get("smart_bin_01", [])

    # Verify transitive containment roll-up through nested Sub-Sections
    inferred_obj = {
        (t["subject"], t["predicate"], t["object"])
        for t in result.reasoning["inferred_object_properties"]
    }
    assert ("scrap_bin_milling_01", "locatedIn", "sec_foundry") in inferred_obj
    assert ("scrap_bin_milling_01", "locatedIn", "aluminum_plant_01") in inferred_obj
    assert ("scrap_bin_coldroll_01", "locatedIn", "sec_rolling_ops") in inferred_obj
    assert ("lc_smartbin_01", "locatedIn", "ind_aluminium") in inferred_obj

    # Verify generated files (.owl, asserted_owl, .ttl, .jsonld)
    for key in ("asserted_owl", "owl", "ttl", "jsonld"):
        assert Path(result.artifacts[key]).is_file(), f"Missing artifact: {key}"

    # Verify OntologyManager individual discovery sees our 2 MeltingFurnaces and 2 ScrapBins
    assert len(mgr.discover_individuals("MeltingFurnace")) == 2
    assert len(mgr.discover_individuals("ScrapBin")) == 2


def test_layer2b_json_with_hermit_and_csv_with_column_map(tmp_path: Path) -> None:
    if not check_java_runtime().available:
        pytest.skip("Java runtime unavailable")

    pipeline = InstantiationPipeline()

    # 1. Grouped JSON with HermiT
    json_res, _ = pipeline.run_file(
        SAMPLES_DIR / "aluminium_plant.json",
        domain="aluminium",
        output_dir=tmp_path / "json_out",
        output_stem="Aluminium_from_json",
        reasoner_config=ReasonerConfig(engine="hermit"),
    )
    assert json_res.ingested_record_count == 45
    assert json_res.ready_for_business_logic is True
    assert "AGCControlledMill" in json_res.reasoning["inferred_types"].get("hot_rolling_mill_01", [])

    # 2. Unified flat CSV with Pellet
    csv_res, _ = pipeline.run_file(
        SAMPLES_DIR / "aluminium_plant.csv",
        domain="aluminium",
        output_dir=tmp_path / "csv_out",
        output_stem="Aluminium_from_csv",
        reasoner_config=ReasonerConfig(engine="pellet"),
    )
    assert csv_res.ingested_record_count == 45
    assert csv_res.ready_for_business_logic is True

    # 3. Custom messy plant CSV headers mapped cleanly via column_map
    custom_csv_clean = (
        "Asset_Type,Asset_Code,Unit_Link,Bay_Link,Max_Kg,Melt_Temp\n"
        "ManufacturingUnit,plant_custom,,,,\n"
        "FoundrySection,bay_custom,plant_custom,,,\n"
        "MeltingFurnace,furnace_custom,,bay_custom,4000,780\n"
    ).encode("utf-8")
    mapped_res, _ = pipeline.run_file(
        custom_csv_clean,
        domain="aluminium",
        filename="custom_plant.csv",
        output_dir=tmp_path / "mapped_out",
        output_stem="Aluminium_mapped",
        reasoner_config=ReasonerConfig(engine="pellet"),
        column_map={
            "Asset_Type": "class",
            "Asset_Code": "entityId",
            "Unit_Link": "partOfUnit",
            "Bay_Link": "locatedInSection",
            "Max_Kg": "ratedCapacity",
            "Melt_Temp": "targetMeltTempC",
        },
    )
    assert mapped_res.ready_for_business_logic is True
    assert "HighTempCriticalEquipment" in mapped_res.reasoning["inferred_types"].get("furnace_custom", [])


def test_layer2a_aluminium_shacl_rejects_out_of_range_furnace_and_unconnected_smartbin(tmp_path: Path) -> None:
    bad_json = {
        "ManufacturingUnit": [{"name": "p1", "entityId": "p1"}],
        "FoundrySection": [{"name": "s1", "entityId": "s1", "partOfUnit": "p1"}],
        "MeltingFurnace": [
            {
                "name": "bad_furnace",
                "entityId": "bad-f1",
                "targetMeltTempC": 1850.0,  # Exceeds 1200 °C Aluminium SHACL limit!
                "locatedInSection": "s1",
            }
        ],
        "SmartBin": [
            {
                "name": "unconnected_bin",
                "entityId": "bad-bin-1",
                "ratedCapacity": 50.0,
                # Missing required hasEndpoint for al:SmartBin!
                "locatedInSection": "s1",
            }
        ],
    }
    import json

    pipeline = InstantiationPipeline()
    res, _ = pipeline.run_file(
        json.dumps(bad_json).encode("utf-8"),
        domain="aluminium",
        filename="bad_aluminium.json",
        output_dir=tmp_path,
        output_stem="bad_al",
        reasoner_config=ReasonerConfig(engine="none"),
    )
    assert res.validation["conforms"] is False
    assert res.validation["violation_count"] >= 2
    assert res.ready_for_business_logic is False


def test_fastapi_domain_discovery_and_excel_upload_endpoint() -> None:
    if not check_java_runtime().available:
        pytest.skip("Java runtime unavailable")

    client = TestClient(create_app())

    r_domains = client.get("/api/domains")
    assert r_domains.status_code == 200
    assert any(d["name"] == "aluminium" for d in r_domains.json()["domains"])

    r_schema = client.get("/api/domains/aluminium/schema")
    assert r_schema.status_code == 200
    schema = r_schema.json()
    assert schema["summary"]["swrl_rule_count"] >= 2
    assert any(c["name"] == "AGCAFCController" for c in schema["classes"])

    r_prof = client.get("/api/domains/aluminium/classes/MeltingFurnace")
    assert r_prof.status_code == 200
    assert any(p["name"] == "targetMeltTempC" for p in r_prof.json()["data_properties"])

    xlsx_bytes = (SAMPLES_DIR / "aluminium_plant.xlsx").read_bytes()
    r_upload = client.post(
        "/api/domains/aluminium/instantiate/upload",
        files={
            "file": (
                "aluminium_plant.xlsx",
                xlsx_bytes,
                "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
            )
        },
        data={"reasoner": "pellet", "output_stem": "api_test_aluminium"},
    )
    assert r_upload.status_code == 200, r_upload.text
    payload = r_upload.json()
    assert payload["ready_for_business_logic"] is True
    assert payload["ingested_record_count"] == 45
    assert "HighTempCriticalEquipment" in payload["reasoning"]["inferred_types"].get("furnace_remelt_01", [])
