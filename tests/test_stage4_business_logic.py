"""End-to-end tests for Stage 4 Business Logic (4-Pillar Models, Physical Simulator, Enriched JSON-LD, Extensibility & FastAPI)."""

from __future__ import annotations

import json
from pathlib import Path

from fastapi.testclient import TestClient
import pytest

from industrial_twin_engine.api import create_app
from industrial_twin_engine.business_logic import (
    BusinessLogicEngine,
    ModelContext,
    ModelOutput,
    ModelPillar,
    ModelStage,
    SimulationOptions,
    TwinModel,
)
from industrial_twin_engine.config import PACKAGE_ROOT, ReasonerConfig
from industrial_twin_engine.ingestors import InstantiationPipeline
from industrial_twin_engine.ontology import check_java_runtime

SAMPLES_DIR = PACKAGE_ROOT / "samples" / "aluminium_foundry"


def test_stage4_business_logic_4_pillars_and_physical_simulation(tmp_path: Path) -> None:
    """Full Stage 3 -> Stage 4 verification on the 45-entity Aluminium Foundry & Rolling Plant."""
    if not check_java_runtime().available:
        pytest.skip("Java runtime unavailable")

    # Stage 3: onboard aluminium_plant.xlsx with Pellet SWRL + pySHACL Gate 1
    pipeline = InstantiationPipeline()
    stage3_res, mgr = pipeline.run_file(
        SAMPLES_DIR / "aluminium_plant.xlsx",
        domain="aluminium",
        output_dir=tmp_path,
        output_stem="al_stage3",
        reasoner_config=ReasonerConfig(engine="pellet"),
    )
    assert stage3_res.ready_for_business_logic is True

    # Stage 4a: run from active OntologyManager
    engine = BusinessLogicEngine()
    catalog = engine.describe_catalog()
    assert catalog["total_models"] == 10
    assert set(catalog["pillars"].keys()) == {"representation", "data_flow", "lifecycle", "intelligence"}

    enriched_path = tmp_path / "al_enriched_twin.jsonld"
    bundle = engine.run_from_manager(
        mgr,
        industry="aluminium",
        namespace="aluminium",
        validation_summary=stage3_res.validation,
        simulation_options=SimulationOptions(steps=12, step_minutes=15.0, seed=42),
        output_jsonld_path=enriched_path,
    )
    assert enriched_path.is_file()
    assert "@context" in bundle
    assert bundle["metadata"]["modelsExecuted"] == 10
    assert bundle["metadata"]["twinCount"] == 45

    twins_by_name = {t["name"]: t for t in bundle["twins"]}

    # Pillar 1 (Representation): Identity, 6-level Topology breadcrumb, Material/Storage
    furnace = twins_by_name["furnace_remelt_01"]
    assert furnace["identity"]["thingId"] == "aluminium:furnace-01"
    assert "HighTempCriticalEquipment" in furnace["identity"]["inferredClasses"]
    assert "holding_furnace_01" in furnace["topology"]["feedsInto"]
    assert furnace["topology"]["hierarchyPath"] == [
        "ind_aluminium",
        "site_west_india",
        "aluminum_plant_01",
        "sec_foundry",
        "sec_remelting",
        "furnace_remelt_01",
    ]

    smart_bin = twins_by_name["smart_bin_01"]
    assert smart_bin["identity"]["thingId"] == "aluminium:smartbin-01"
    assert {"HighCapacityBin", "SmartAsset", "TwinReadyAsset"}.issubset(set(smart_bin["identity"]["inferredClasses"]))
    assert "mat_al_scrap" in smart_bin["materialStorage"]["storesMaterial"]

    # Pillar 2 (Data Flow): MQTT routing manifest + Ditto telemetry features
    routes = bundle["mqttRoutingManifest"]["routes"]
    assert len(routes) == 4
    topics = {r["mqttTopic"] for r in routes}
    assert "aluminium/foundry/scrap/smartbin-01/weight" in topics
    assert "load" in smart_bin["dataFlow"]["telemetryFeatures"]
    assert "thermal" in furnace["dataFlow"]["telemetryFeatures"]

    # Pillar 3 (Lifecycle): Operational states & executable constraint rules
    assert furnace["lifecycle"]["operationalState"] == "active"
    assert any(r["metric"] == "temperatureC" for r in furnace["constraints"]["executableRules"])
    assert any(r["metric"] == "load" for r in smart_bin["constraints"]["executableRules"])

    # Pillar 4 (Intelligence): Criticality risk scoring, deterministic simulation, Ditto payloads & HPC features
    assert furnace["intelligence"]["criticality"]["tier"] == "critical"
    assert furnace["intelligence"]["criticality"]["riskScore"] >= 75

    sim = bundle["simulationRun"]
    assert sim["summary"]["steps"] == 12
    assert sim["summary"]["simulatedStorageUnits"] >= 8
    assert sim["summary"]["simulatedEquipment"] >= 6
    assert sim["summary"]["totalEnergyKwh"] > 0
    assert sim["summary"]["telemetryFrameCount"] > 0
    assert len(sim["timeline"]) == 12
    assert furnace["intelligence"]["simulation"]["finalTempC"] is not None
    assert smart_bin["intelligence"]["simulation"]["finalUtilizationPercent"] > 0

    # Closed-loop AGC/AFC controlled rolling mill simulated with tight gauge deviation (< 1%)
    hot_mill = twins_by_name["hot_rolling_mill_01"]
    assert hot_mill["intelligence"]["simulation"]["closedLoopControlled"] is True
    assert hot_mill["intelligence"]["simulation"]["avgGaugeDeviationPercent"] < 1.0

    # Ditto payloads & HPC feature rows generated cleanly
    assert len(bundle["dittoPayloads"]) >= 35
    assert len(bundle["hpcFeatureTable"]) >= 12

    # Stage 4b: prove Stage 4 ALSO runs directly from Stage 3's exported .ttl and .owl files!
    from_ttl = engine.run_from_file(stage3_res.artifacts["ttl"], industry="aluminium")
    from_owl = engine.run_from_file(stage3_res.artifacts["owl"], industry="aluminium")
    assert from_ttl["metadata"]["twinCount"] == 45
    assert from_owl["metadata"]["twinCount"] == 45
    # Deterministic simulation with default seed produces identical totalEnergyKwh across .ttl and .owl!
    assert from_ttl["simulationRun"]["summary"]["totalEnergyKwh"] == from_owl["simulationRun"]["summary"]["totalEnergyKwh"]


def test_stage4_custom_model_pluggability_beyond_10_models(tmp_path: Path) -> None:
    """Prove any additional model (model #11, #19, #30...) plugs into BusinessLogicEngine with zero core changes."""

    class CarbonFootprintModel(TwinModel):
        model_id = "carbon_footprint"
        model_name = "Estimated CO2 Emissions Model"
        pillar = ModelPillar.INTELLIGENCE
        stage = ModelStage.PROVISIONING
        order = 110
        description = "Estimates Scope-2 CO2 emissions (kg) from simulated equipment energy."

        def execute(self, context: ModelContext) -> ModelOutput:
            total_kwh = context.artifacts.get("simulationRun", {}).get("summary", {}).get("totalEnergyKwh", 0.0)
            co2_kg = round(total_kwh * 0.71, 3)  # Grid emission factor kg CO2 / kWh
            context.artifacts["carbonEstimateKg"] = co2_kg
            return ModelOutput(
                model_id=self.model_id,
                model_name=self.model_name,
                pillar=self.pillar.value,
                stage=self.stage.value,
                summary={"estimated_co2_kg": co2_kg},
            )

    pipeline = InstantiationPipeline()
    stage3_res, mgr = pipeline.run_file(
        SAMPLES_DIR / "aluminium_plant.json",
        domain="aluminium",
        output_dir=tmp_path,
        output_stem="al_ext",
        reasoner_config=ReasonerConfig(engine="none"),
    )
    assert stage3_res.ready_for_business_logic is True

    engine = BusinessLogicEngine()
    engine.register_model(CarbonFootprintModel())
    assert engine.describe_catalog()["total_models"] == 11

    bundle = engine.run_from_manager(mgr, industry="aluminium")
    assert bundle["metadata"]["modelsExecuted"] == 11
    co2_out = next(r for r in bundle["pipelineSummary"]["results"] if r["model_id"] == "carbon_footprint")
    assert co2_out["summary"]["estimated_co2_kg"] > 0


def test_fastapi_stage4_models_and_one_shot_simulate_upload() -> None:
    if not check_java_runtime().available:
        pytest.skip("Java runtime unavailable")

    client = TestClient(create_app())

    r_models = client.get("/api/business-logic/models")
    assert r_models.status_code == 200
    assert r_models.json()["total_models"] == 10

    xlsx_bytes = (SAMPLES_DIR / "aluminium_plant.xlsx").read_bytes()
    r_sim = client.post(
        "/api/domains/aluminium/simulate/upload",
        files={
            "file": (
                "aluminium_plant.xlsx",
                xlsx_bytes,
                "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
            )
        },
        data={"reasoner": "pellet", "output_stem": "api_sim_aluminium", "sim_steps": "8"},
    )
    assert r_sim.status_code == 200, r_sim.text
    body = r_sim.json()
    assert body["stage3"]["ready_for_business_logic"] is True
    assert body["stage4"]["metadata"]["modelsExecuted"] == 10
    assert body["stage4"]["simulationRun"]["summary"]["steps"] == 8

    # Also test direct Stage 4 execution from an uploaded .ttl file!
    ttl_path = Path(body["stage3"]["artifacts"]["ttl"])
    r_rdf = client.post(
        "/api/business-logic/run-from-rdf",
        files={"file": ("plant.ttl", ttl_path.read_bytes(), "text/turtle")},
        data={"industry": "aluminium", "sim_steps": "6"},
    )
    assert r_rdf.status_code == 200, r_rdf.text
    assert r_rdf.json()["simulationRun"]["summary"]["steps"] == 6
    assert r_rdf.json()["metadata"]["twinCount"] == 45
