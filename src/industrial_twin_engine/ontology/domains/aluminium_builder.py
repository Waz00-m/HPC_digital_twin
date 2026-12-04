"""Layer 2A Aluminium Foundry & Rolling Domain Ontology Builder.

Extends the frozen Layer 1 v1.0.0 Universal Industrial Core Ontology
(`industrial_ontology.owl`) via `OntologyManager` WITHOUT modifying Layer 1.

Models the complete Aluminium Plant hierarchy (Foundry, Scrap collection area,
ReMelting, MillingAndSawing, IngotLocation, HotRolling, Spooling, RollingOperations,
StableRolling, ColdRolling, AGC/AFC, FinishingSection, WasteCollection) plus
executable Pellet SWRL rules and OWL restrictions.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any

from rdflib import Graph

from industrial_twin_engine.config import CORE_NAMESPACE, DOMAINS_ONTOLOGY_DIR
from industrial_twin_engine.ontology.manager import OntologyManager

ALUMINIUM_DOMAIN_DIR: Path = DOMAINS_ONTOLOGY_DIR / "aluminium"
ALUMINIUM_ONTOLOGY_IRI: str = "http://industrial-twin.org/ontology/domains/aluminium"
ALUMINIUM_NAMESPACE: str = f"{ALUMINIUM_ONTOLOGY_IRI}#"
ALUMINIUM_SCHEMA_OWL_PATH: Path = ALUMINIUM_DOMAIN_DIR / "aluminium_schema.owl"
ALUMINIUM_SCHEMA_TTL_PATH: Path = ALUMINIUM_DOMAIN_DIR / "aluminium_schema.ttl"
ALUMINIUM_SHAPES_PATH: Path = ALUMINIUM_DOMAIN_DIR / "shapes.ttl"
ALUMINIUM_VERSION: str = "1.0.0"


def build_aluminium_domain_manager() -> OntologyManager:
    """Build Layer 2A Aluminium Foundry & Rolling schema on top of frozen Layer 1."""
    mgr = OntologyManager()
    mgr.create_domain_ontology(
        ALUMINIUM_ONTOLOGY_IRI,
        label="Aluminium Foundry & Rolling Domain Ontology (Layer 2A)",
        comment=(
            "Industry-specific Layer 2A domain extension for Aluminium Foundry, ReMelting, "
            "Ingot Casting, Hot/Cold Rolling, AGC/AFC Gauge & Flatness Control, Finishing, "
            "and Smart/Scrap/Consumable/Packaging Bins. Imports frozen Layer 1 v1.0.0."
        ),
        version=ALUMINIUM_VERSION,
    )

    # -------------------------------------------------------------------------
    # 1. Domain Section Subclasses (Optional semantic specialization of Layer 1 Section)
    # -------------------------------------------------------------------------
    mgr.define_subclass("FoundrySection", "Section", label="Foundry Section", comment="Casting, remelting, scrap collection, or sawing bay.")
    mgr.define_subclass("RollingSection", "Section", label="Rolling Section", comment="Hot rolling, cold rolling, stable rolling, or spooling shop.")
    mgr.define_subclass("FinishingSection", "Section", label="Finishing Section", comment="Packaging, inspection, dispatch, or waste collection area.")
    mgr.define_subclass("StorageArea", "Section", label="Storage Area", comment="Dedicated material/ingot/scrap/waste staging zone (e.g., IngotLocation, ScrapCollectionArea).")

    # -------------------------------------------------------------------------
    # 2. Domain Storage Units / Bins (Defined ONCE, instantiated in ANY Section!)
    # -------------------------------------------------------------------------
    mgr.define_subclass("SmartBin", "StorageUnit", label="Smart Bin", comment="Sensor- and MQTT-equipped industrial bin tracking weight/fill level in real time.")
    mgr.define_subclass("ScrapBin", "StorageUnit", label="Scrap Bin", comment="Container collecting aluminium trimmings, sawing swarf, or rolling scrap.")
    mgr.define_subclass("MaterialInputBin", "StorageUnit", label="Material Input Bin", comment="Charge/feedstock bin supplying raw alloy or scrap into remelting.")
    mgr.define_subclass("ConsumableBin", "StorageUnit", label="Consumable Bin", comment="Bin storing process consumables (lubricants, rolls, spooling supplies, flux).")
    mgr.define_subclass("PackagingBin", "StorageUnit", label="Packaging Bin", comment="Bin holding packaging consumables (straps, stretch film, interleaving paper, pallets).")

    # -------------------------------------------------------------------------
    # 3. Domain Equipment & Hybrid Assets (Leveraging Layer 1 non-disjoint Asset roles)
    # -------------------------------------------------------------------------
    mgr.define_subclass("MeltingFurnace", "Equipment", label="Melting Furnace", comment="Primary or remelting aluminium furnace.")
    mgr.define_subclass(
        "HoldingFurnace",
        "Equipment",
        extra_parents=["StorageUnit"],
        label="Holding Furnace",
        comment="Heated molten-aluminium holding vessel (hybrid Equipment + StorageUnit).",
    )
    mgr.define_subclass("MillingAndSawingMachine", "Equipment", label="Milling & Sawing Machine", comment="Scalping, milling, or ingot/slab sawing equipment.")
    mgr.define_subclass("HotRollingMill", "Equipment", label="Hot Rolling Mill", comment="Hot breakdown or finishing rolling mill stand.")
    mgr.define_subclass("ColdRollingMill", "Equipment", label="Cold Rolling Mill", comment="Cold reduction mill achieving final strip gauge and surface finish.")
    mgr.define_subclass("StableRollingMill", "Equipment", label="Stable Rolling Mill", comment="Stabilizing/temper rolling stand.")
    mgr.define_subclass(
        "SpoolingMachine",
        "Equipment",
        extra_parents=["MaterialHandlingAsset"],
        label="Spooling Machine",
        comment="Coil winding/spooling machine (hybrid Equipment + MaterialHandlingAsset).",
    )
    mgr.define_subclass("DieCastingMachine", "Equipment", label="Die Casting Machine", comment="High-pressure or gravity aluminium casting machine.")

    # -------------------------------------------------------------------------
    # 4. Domain Control Systems & Sensors
    # -------------------------------------------------------------------------
    mgr.define_subclass(
        "AGCAFCController",
        "ControlSystem",
        label="AGC/AFC Controller",
        comment="Automatic Gauge Control (AGC) and Automatic Flatness Control (AFC) closed-loop rolling mill controller.",
    )
    mgr.define_subclass("Thermocouple", "Sensor", label="Thermocouple", comment="High-temperature molten metal or furnace thermocouple sensor.")
    mgr.define_subclass("LoadCell", "Sensor", label="Load Cell", comment="Weight/load measurement sensor mounted on bins, cranes, or furnaces.")
    mgr.define_subclass("ThicknessGauge", "Sensor", label="Thickness Gauge", comment="X-ray/laser strip thickness gauge for hot and cold rolling.")
    mgr.define_subclass("PowerMeter", "Sensor", label="Power Meter", comment="Electrical energy and power demand sensor.")

    # -------------------------------------------------------------------------
    # 5. Domain Processes & Materials
    # -------------------------------------------------------------------------
    mgr.define_subclass("ReMeltingProcess", "ProductionProcess", label="Re-Melting Process", comment="Remelting scrap and alloy charge into molten aluminium.")
    mgr.define_subclass("MillingAndSawingProcess", "ProductionProcess", label="Milling & Sawing Process", comment="Slab scalping, edge trimming, and ingot sawing.")
    mgr.define_subclass("HotRollingProcess", "ProductionProcess", label="Hot Rolling Process", comment="High-temperature slab rolling into transfer coil.")
    mgr.define_subclass("ColdRollingProcess", "ProductionProcess", label="Cold Rolling Process", comment="Ambient-temperature precision gauge reduction.")
    mgr.define_subclass("SpoolingProcess", "LogisticsProcess", label="Spooling Process", comment="Winding rolled strip onto spools/coils.")
    mgr.define_subclass("FinishingProcess", "LogisticsProcess", label="Finishing & Packaging Process", comment="Final slitting, inspection, and packaging.")
    mgr.define_subclass("WasteCollectionProcess", "WasteManagementProcess", label="Waste Collection Process", comment="Plant scrap and industrial waste segregation/collection.")

    mgr.define_subclass("AluminiumIngot", "WorkInProgress", label="Aluminium Ingot", comment="Cast aluminium ingot/slab awaiting hot rolling or remelt.")
    mgr.define_subclass("AluminiumCoil", "FinishedProduct", label="Aluminium Coil", comment="Finished rolled aluminium strip wound into coil.")
    mgr.define_subclass("AluminiumScrap", "ScrapMaterial", label="Aluminium Scrap", comment="Recyclable aluminium edge trim, swarf, or process scrap.")
    mgr.define_subclass("PackagingConsumable", "ConsumableMaterial", label="Packaging Consumable", comment="Packaging straps, interleaving paper, stretch film, and pallets.")

    # -------------------------------------------------------------------------
    # 6. Domain Data Properties
    # -------------------------------------------------------------------------
    mgr.define_data_property("alloyGrade", "IndustrialEntity", datatype="xsd:string", label="alloy grade", comment="Aluminium alloy designation (e.g., AA1050, AA5052, AA6061, AA8011).")
    mgr.define_data_property("targetMeltTempC", "Equipment", datatype="xsd:double", functional=True, label="target melt temp (°C)", comment="Configured nominal melting/holding temperature in degrees Celsius.")
    mgr.define_data_property("maxTempC", "Equipment", datatype="xsd:double", functional=True, label="max operating temp (°C)", comment="Upper safe equipment temperature in degrees Celsius.")
    mgr.define_data_property("moltenCapacityKg", "Equipment", datatype="xsd:double", functional=True, label="molten capacity (kg)", comment="Rated molten aluminium holding/melting capacity in kilograms.")
    mgr.define_data_property("targetGaugeMm", "Equipment", datatype="xsd:double", functional=True, label="target gauge (mm)", comment="Target exit strip thickness in millimeters.")
    mgr.define_data_property("rollForceKn", "Equipment", datatype="xsd:double", functional=True, label="roll force (kN)", comment="Nominal rolling separating force in kilonewtons.")
    mgr.define_data_property("scrapCategory", "IndustrialEntity", datatype="xsd:string", label="scrap category", comment="Scrap classification (e.g., clean_trim, swarf, dross, mixed_alloy).")

    # -------------------------------------------------------------------------
    # 7. OWL Restrictions & Defined Classes (Inferred by BOTH HermiT & Pellet)
    # -------------------------------------------------------------------------
    mgr.add_class_restriction("MeltingFurnace", "locatedInSection", kind="some", target="Section")
    mgr.add_class_restriction("AGCAFCController", "controlsAsset", kind="some", target="Equipment")

    equip_cls = mgr.get_class("Equipment")
    ctrl_by = mgr.get_property("controlledBy")
    agc_cls = mgr.get_class("AGCAFCController")
    mgr.define_defined_class(
        "AGCControlledMill",
        "Equipment",
        equip_cls & ctrl_by.some(agc_cls),
        label="AGC/AFC Controlled Mill",
        comment="Inferred class: any rolling Equipment governed by an AGCAFCController.",
    )

    # -------------------------------------------------------------------------
    # 8. Target Classes & Executable Pellet SWRL Rules
    # -------------------------------------------------------------------------
    mgr.define_subclass(
        "HighTempCriticalEquipment",
        "Equipment",
        label="High-Temperature Critical Equipment",
        comment="Classified automatically by Pellet SWRL rule when targetMeltTempC > 700 °C.",
    )
    mgr.define_subclass(
        "HighCapacityBin",
        "StorageUnit",
        label="High-Capacity Bin",
        comment="Classified automatically by Pellet SWRL rule when ratedCapacity > 300 kg.",
    )

    mgr.add_swrl_rule(
        "MeltingFurnace(?f), targetMeltTempC(?f, ?t), greaterThan(?t, 700.0) -> HighTempCriticalEquipment(?f)",
        label="Aluminium High-Temp Furnace Criticality Rule",
        comment="Flags any MeltingFurnace operating above 700 °C as HighTempCriticalEquipment.",
    )
    mgr.add_swrl_rule(
        "StorageUnit(?b), ratedCapacity(?b, ?c), greaterThan(?c, 300.0) -> HighCapacityBin(?b)",
        label="High-Capacity Storage Bin Rule",
        comment="Classifies any StorageUnit with ratedCapacity > 300 as HighCapacityBin.",
    )

    return mgr


def save_aluminium_domain_schema(
    owl_path: Path = ALUMINIUM_SCHEMA_OWL_PATH,
    ttl_path: Path | None = ALUMINIUM_SCHEMA_TTL_PATH,
) -> dict[str, Any]:
    """Generate and save Layer 2A Aluminium Foundry schema (.owl and .ttl)."""
    mgr = build_aluminium_domain_manager()
    saved_owl = mgr.save_ontology(owl_path, onto=mgr.domain_onto, rdf_format="rdfxml")

    rdf_graph = Graph()
    rdf_graph.parse(str(saved_owl), format="xml")
    rdf_graph.bind("ind", CORE_NAMESPACE)
    rdf_graph.bind("al", ALUMINIUM_NAMESPACE)

    saved_ttl: Path | None = None
    if ttl_path is not None:
        saved_ttl = Path(ttl_path).resolve()
        saved_ttl.parent.mkdir(parents=True, exist_ok=True)
        rdf_graph.serialize(destination=str(saved_ttl), format="turtle")

    domain_classes = list(mgr.domain_onto.classes())
    domain_data_props = list(mgr.domain_onto.data_properties())
    domain_rules = list(mgr.domain_onto.rules())

    return {
        "domain": "aluminium",
        "iri": ALUMINIUM_ONTOLOGY_IRI,
        "version": ALUMINIUM_VERSION,
        "owl_path": str(saved_owl),
        "ttl_path": str(saved_ttl) if saved_ttl else None,
        "domain_classes": len(domain_classes),
        "domain_data_properties": len(domain_data_props),
        "swrl_rules": len(domain_rules),
        "triples": len(rdf_graph),
    }


def main() -> None:
    summary = save_aluminium_domain_schema()
    print(
        f"Built Layer 2A Aluminium Domain Schema v{summary['version']} -> "
        f"{summary['owl_path']} ({summary['domain_classes']} domain classes, "
        f"{summary['domain_data_properties']} domain data properties, "
        f"{summary['swrl_rules']} SWRL rules, {summary['triples']} RDF triples)."
    )


if __name__ == "__main__":
    main()
