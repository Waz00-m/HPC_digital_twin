"""Layer 1 Universal Industrial Ontology builder (OWL 2 DL via owlready2 — Frozen v1.0.0 Contract).

Generates the industry-agnostic upper ontology (`industrial_ontology.owl` and
`industrial_ontology.ttl`) rooted on the 6-level industrial containment ladder:

    Industry -> Site -> ManufacturingUnit -> Section (recursive) -> Asset (recursive) -> Device (Sensor / Actuator / ControlSystem / EdgeGateway)

Designed and stress-tested to serve ANY industrial vertical without ever needing
to edit Layer 1 or reopen Protégé:
  - Metallurgy & Foundry (Aluminium / Iron plants, nested shops, scrap/consumable bins, AGC/AFC controls)
  - Continuous Process (Chemical / Pharma / Energy — reactors, pipelines, utilities, batches, genealogy)
  - Discrete Manufacturing (Automotive / Electronics / CNC — lines, work cells, robots, sub-assemblies, capabilities)
  - Logistics & Warehousing (SmartBin — warehouses, aisles, racks, bins, AGVs/forklifts, area & load sensors)
"""

from __future__ import annotations

import hashlib
import json
from pathlib import Path
import types
from typing import Any

from owlready2 import (
    AllDisjoint,
    DataProperty,
    FunctionalProperty,
    ObjectProperty,
    SymmetricProperty,
    Thing,
    TransitiveProperty,
    World,
)
from rdflib import Graph

from industrial_twin_engine.config import (
    CORE_NAMESPACE,
    CORE_ONTOLOGY_DIR,
    CORE_ONTOLOGY_IRI,
    CORE_ONTOLOGY_OWL_PATH,
    CORE_ONTOLOGY_TTL_PATH,
    CORE_ONTOLOGY_VERSION,
)

CORE_MANIFEST_PATH: Path = CORE_ONTOLOGY_DIR / "layer1_manifest.json"


def _annotate(entity: Any, lbl: str, desc: str) -> None:
    """Attach clean rdfs:label and rdfs:comment metadata to an OWL entity."""
    entity.label = [lbl]
    entity.comment = [desc]


def _sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as fh:
        for chunk in iter(lambda: fh.read(65536), b""):
            digest.update(chunk)
    return digest.hexdigest()


def build_core_ontology_world(
    iri: str = CORE_ONTOLOGY_IRI,
    version: str = CORE_ONTOLOGY_VERSION,
) -> tuple[World, Any]:
    """Construct the frozen Layer 1 Universal Industrial Ontology in an isolated owlready2 World."""
    world = World()
    onto = world.get_ontology(iri)

    with onto:
        onto.metadata.label.append("Universal Industrial Digital Twin Core Ontology (Layer 1)")
        onto.metadata.comment.append(
            "Frozen industry-agnostic OWL 2 DL upper ontology (Layer 1 universal template) "
            "built on the 6-level industrial containment ladder (Industry -> Site -> "
            "ManufacturingUnit -> Section [recursive] -> Asset [recursive] -> Device "
            "[Sensor / Actuator / ControlSystem / EdgeGateway]) together with universal "
            "Operational, Material/Storage, Capability, Batch Genealogy, Telemetry, "
            "Constraint, Event, and Digital Twin concepts. All industry-specific classes "
            "extend this template in Layer 2A without modifying Layer 1."
        )
        onto.metadata.versionInfo.append(version)

        # =====================================================================
        # 1. TOP-LEVEL ABSTRACT BRANCHES (Clean Modular Taxonomy)
        # =====================================================================
        class IndustrialEntity(Thing):
            pass

        _annotate(
            IndustrialEntity,
            "Industrial Entity",
            "Root class for all domain concepts in the universal industrial ontology.",
        )

        class StructuralHierarchyEntity(IndustrialEntity):
            pass

        _annotate(
            StructuralHierarchyEntity,
            "Structural Hierarchy Entity",
            "Organizational and spatial containment levels (Industry, Organization, Site, ManufacturingUnit, Section).",
        )

        class PhysicalEntity(IndustrialEntity):
            pass

        _annotate(
            PhysicalEntity,
            "Physical Entity",
            "Tangible industrial assets and field/edge devices (Assets, Sensors, Actuators, ControlSystems, EdgeGateways).",
        )

        class OperationalEntity(IndustrialEntity):
            pass

        _annotate(
            OperationalEntity,
            "Operational Entity",
            "Manufacturing/logistics processes, materials, batches, work orders, capabilities, and personnel roles.",
        )

        class DigitalTwinEntity(IndustrialEntity):
            pass

        _annotate(
            DigitalTwinEntity,
            "Digital Twin Entity",
            "Cyber-physical metadata, telemetry endpoints, observable properties, units, states, constraints, events, and simulation models.",
        )

        # =====================================================================
        # 2. STRUCTURAL HIERARCHY (Levels 1-4; Section supports recursive nesting)
        # =====================================================================
        class Industry(StructuralHierarchyEntity):
            pass

        _annotate(
            Industry,
            "Industry",
            "Level 1: Industry vertical or sector (e.g., Aluminium Metallurgy, Iron & Steel, Automotive, Chemical, Pharma, Smart Logistics, Energy).",
        )

        class Organization(StructuralHierarchyEntity):
            pass

        _annotate(
            Organization,
            "Organization",
            "Enterprise, company, or business division operating sites within an Industry.",
        )

        class Site(StructuralHierarchyEntity):
            pass

        _annotate(
            Site,
            "Site",
            "Level 2: Physical geographic location, campus, or industrial complex belonging to an Industry/Organization.",
        )

        class ManufacturingUnit(StructuralHierarchyEntity):
            pass

        _annotate(
            ManufacturingUnit,
            "Manufacturing Unit",
            "Level 3: Factory building, plant, foundry, mill, refinery, substation, or warehouse within a Site.",
        )

        class Section(StructuralHierarchyEntity):
            pass

        _annotate(
            Section,
            "Section",
            "Level 4: Shop floor, department, bay, production line, work cell, process zone, or storage area inside a ManufacturingUnit. Supports recursive nesting via partOfSection / hasSubSection.",
        )

        # =====================================================================
        # 3. PHYSICAL ENTITIES (Levels 5-6; Asset role-subclasses intentionally non-disjoint)
        # =====================================================================
        class Asset(PhysicalEntity):
            pass

        _annotate(
            Asset,
            "Asset",
            "Level 5: Physical industrial asset located in a Section or nested inside a parent Asset via partOfAsset / hasComponent.",
        )

        class Equipment(Asset):
            pass

        _annotate(
            Equipment,
            "Equipment",
            "Production, transformation, or processing machinery (e.g., furnace, rolling mill, casting machine, press, reactor, CNC, turbine).",
        )

        class StorageUnit(Asset):
            pass

        _annotate(
            StorageUnit,
            "Storage Unit",
            "Physical container or buffer holding materials/batches (e.g., smart bin, scrap bin, consumable bin, silo, tank, hopper, rack, ladle).",
        )

        class UtilitySystem(Asset):
            pass

        _annotate(
            UtilitySystem,
            "Utility System",
            "Plant-supporting infrastructure (e.g., transformer, cooling tower, compressor, boiler, HVAC, water treatment, dust collector).",
        )

        class MaterialHandlingAsset(Asset):
            pass

        _annotate(
            MaterialHandlingAsset,
            "Material Handling Asset",
            "Asset that moves materials or workpieces (e.g., crane, conveyor, forklift, AGV, hoist, spooler).",
        )

        class SafetyAsset(Asset):
            pass

        _annotate(
            SafetyAsset,
            "Safety Asset",
            "Industrial safety or environmental protection equipment (e.g., emergency interlock, fire suppression, gas scrubber).",
        )

        class Device(PhysicalEntity):
            pass

        _annotate(
            Device,
            "Device",
            "Level 6 parent: Electronic, sensing, actuation, control, or edge-gateway instrumentation.",
        )

        class Sensor(Device):
            pass

        _annotate(
            Sensor,
            "Sensor",
            "Level 6: Measurement device observing a physical ObservableProperty on an Asset or Section (e.g., thermocouple, load cell, vibration probe, power meter, ambient sensor).",
        )

        class Actuator(Device):
            pass

        _annotate(
            Actuator,
            "Actuator",
            "Control element executing physical commands or setpoints on an Asset (e.g., valve, VFD drive, heater relay, damper).",
        )

        class ControlSystem(Device):
            pass

        _annotate(
            ControlSystem,
            "Control System",
            "Closed-loop automation controller or PLC/DCS subsystem governing an Asset or Section (e.g., AGC/AFC gauge/flatness control, PLC, PID controller, DCS).",
        )

        class EdgeGateway(Device):
            pass

        _annotate(
            EdgeGateway,
            "Edge Gateway",
            "Industrial IoT gateway or SCADA concentrator bridging field devices to MQTT/OPC-UA/Modbus/HTTP brokers.",
        )

        # =====================================================================
        # 4. OPERATIONAL ENTITIES (Processes, Materials, Batches, Orders, Capabilities, Roles)
        # =====================================================================
        class Process(OperationalEntity):
            pass

        _annotate(
            Process,
            "Process",
            "An industrial, manufacturing, logistics, inspection, maintenance, or waste-handling activity executed on Assets or Sections.",
        )

        class ProductionProcess(Process):
            pass

        _annotate(ProductionProcess, "Production Process", "Value-adding transformation, melting, rolling, machining, or assembly process.")

        class LogisticsProcess(Process):
            pass

        _annotate(LogisticsProcess, "Logistics Process", "Material transport, storage, picking, packaging, or dispatch process.")

        class QualityInspection(Process):
            pass

        _annotate(QualityInspection, "Quality Inspection", "Measurement, laboratory testing, or compliance verification activity.")

        class MaintenanceProcess(Process):
            pass

        _annotate(MaintenanceProcess, "Maintenance Process", "Preventive, predictive, or corrective maintenance activity.")

        class WasteManagementProcess(Process):
            pass

        _annotate(WasteManagementProcess, "Waste Management Process", "Scrap collection, recycling, segregation, or waste/effluent handling process.")

        class Material(OperationalEntity):
            pass

        _annotate(
            Material,
            "Material",
            "Physical substance, feedstock, intermediate WIP, consumable, scrap, finished good, or utility medium.",
        )

        class RawMaterial(Material):
            pass

        _annotate(RawMaterial, "Raw Material", "Unprocessed input feedstock, alloy, ore, or chemical precursor.")

        class WorkInProgress(Material):
            pass

        _annotate(WorkInProgress, "Work In Progress", "Partially processed intermediate material (e.g., molten metal, ingot, coil, sub-assembly).")

        class FinishedProduct(Material):
            pass

        _annotate(FinishedProduct, "Finished Product", "Completed sellable product or final packaged assembly.")

        class ConsumableMaterial(Material):
            pass

        _annotate(ConsumableMaterial, "Consumable Material", "Process or packaging consumables (e.g., packaging film, straps, pallets, lubricants, flux, filters).")

        class ScrapMaterial(Material):
            pass

        _annotate(ScrapMaterial, "Scrap Material", "Recyclable scrap, trimmings, runner/riser metal, or rejected material.")

        class UtilityResource(Material):
            pass

        _annotate(UtilityResource, "Utility Resource", "Consumed energy or utility medium (electricity, natural gas, compressed air, steam, cooling water).")

        class Batch(OperationalEntity):
            pass

        _annotate(Batch, "Batch", "Traceable lot, melt/heat number, coil ID, or production batch supporting genealogy via derivedFromBatch.")

        class WorkOrder(OperationalEntity):
            pass

        _annotate(WorkOrder, "Work Order", "Scheduled production, logistics, or maintenance job assigned to assets.")

        class Capability(OperationalEntity):
            pass

        _annotate(Capability, "Capability", "Functional skill or operational capability provided by an Asset or Process (used by scheduling/optimization models).")

        class PersonnelRole(OperationalEntity):
            pass

        _annotate(PersonnelRole, "Personnel Role", "Operational role responsible for an asset, section, or process (e.g., Operator, PlantEngineer, SafetyOfficer).")

        # =====================================================================
        # 5. DIGITAL TWIN, TELEMETRY, STATE, CONSTRAINTS, EVENTS & SIMULATION MODELS
        # =====================================================================
        class TelemetryEndpoint(DigitalTwinEntity):
            pass

        _annotate(
            TelemetryEndpoint,
            "Telemetry Endpoint",
            "Communication endpoint binding a physical entity or device to a messaging/telemetry protocol.",
        )

        class MQTTEndpoint(TelemetryEndpoint):
            pass

        _annotate(MQTTEndpoint, "MQTT Endpoint", "Concrete MQTT topic and broker endpoint for live telemetry/commands.")

        class OPCUAEndpoint(TelemetryEndpoint):
            pass

        _annotate(OPCUAEndpoint, "OPC-UA Endpoint", "OPC-UA server and NodeId binding.")

        class ModbusEndpoint(TelemetryEndpoint):
            pass

        _annotate(ModbusEndpoint, "Modbus Endpoint", "Modbus TCP/RTU register binding.")

        class HTTPWebhookEndpoint(TelemetryEndpoint):
            pass

        _annotate(HTTPWebhookEndpoint, "HTTP Webhook Endpoint", "REST/HTTP telemetry or event webhook endpoint.")

        class ObservableProperty(DigitalTwinEntity):
            pass

        _annotate(
            ObservableProperty,
            "Observable Property",
            "Physical quantity or quality metric observed by a Sensor (e.g., Temperature, Weight, GaugeThickness, Flatness, Pressure, Power, Vibration).",
        )

        class MeasurementUnit(DigitalTwinEntity):
            pass

        _annotate(
            MeasurementUnit,
            "Measurement Unit",
            "Engineering unit of measurement (e.g., degC, kg, mm, bar, kW, rpm, percent).",
        )

        class OperationalState(DigitalTwinEntity):
            pass

        _annotate(
            OperationalState,
            "Operational State",
            "Discrete lifecycle or runtime operating mode (e.g., Running, Idle, Standby, Maintenance, Fault, Offline).",
        )

        class OperationalConstraint(DigitalTwinEntity):
            pass

        _annotate(
            OperationalConstraint,
            "Operational Constraint",
            "Safe operating envelope, capacity bound, tolerance, threshold, or SLA rule governing an asset, section, or process.",
        )

        class SafetyConstraint(OperationalConstraint):
            pass

        _annotate(SafetyConstraint, "Safety Constraint", "Safety limit whose breach requires immediate intervention or interlock trip.")

        class CapacityConstraint(OperationalConstraint):
            pass

        _annotate(CapacityConstraint, "Capacity Constraint", "Maximum or minimum load, volume, throughput, or storage limit.")

        class QualityConstraint(OperationalConstraint):
            pass

        _annotate(QualityConstraint, "Quality Constraint", "Process or product tolerance required to meet quality specification.")

        class EnergyConstraint(OperationalConstraint):
            pass

        _annotate(EnergyConstraint, "Energy Constraint", "Power demand cap or energy efficiency target.")

        class EnvironmentalConstraint(OperationalConstraint):
            pass

        _annotate(EnvironmentalConstraint, "Environmental Constraint", "Emissions, ambient, noise, waste, or environmental compliance limit.")

        class TwinMetadata(DigitalTwinEntity):
            pass

        _annotate(
            TwinMetadata,
            "Twin Metadata",
            "Digital Twin identity, Eclipse Ditto Thing binding, policy reference, and synchronization provenance.",
        )

        class Event(DigitalTwinEntity):
            pass

        _annotate(Event, "Event", "Timestamped runtime occurrence associated with a physical entity, section, or twin.")

        class TelemetryEvent(Event):
            pass

        _annotate(TelemetryEvent, "Telemetry Event", "Periodic or change-driven sensor observation event.")

        class AlertEvent(Event):
            pass

        _annotate(AlertEvent, "Alert Event", "Threshold breach or operational warning/alarm event.")

        class AnomalyEvent(Event):
            pass

        _annotate(AnomalyEvent, "Anomaly Event", "AI/ML or rule-detected deviation from nominal behavior.")

        class MaintenanceEvent(Event):
            pass

        _annotate(MaintenanceEvent, "Maintenance Event", "Recorded inspection, repair, calibration, or part replacement.")

        class SimulationModel(DigitalTwinEntity):
            pass

        _annotate(
            SimulationModel,
            "Simulation Model",
            "Reference to an analytical, physics, discrete-event, ML, or HPC model bound to an entity (19-model catalog).",
        )

        # =====================================================================
        # 6. OBJECT PROPERTIES (Transitive Ladder, Storage, Control, Flow, Sensing & Twin)
        # =====================================================================
        class locatedIn(ObjectProperty, TransitiveProperty):
            domain = [IndustrialEntity]
            range = [IndustrialEntity]

        _annotate(
            locatedIn,
            "located in",
            "Universal transitive containment relation rolling up Device -> Asset -> SubSection -> Section -> ManufacturingUnit -> Site -> Industry.",
        )

        class contains(ObjectProperty, TransitiveProperty):
            domain = [IndustrialEntity]
            range = [IndustrialEntity]
            inverse_property = locatedIn

        _annotate(contains, "contains", "Inverse transitive containment relation (Industry -> Site -> ManufacturingUnit -> Section -> SubSection -> Asset -> Device).")

        # Level 2 -> Level 1
        class belongsToIndustry(locatedIn):
            domain = [Site]
            range = [Industry]

        _annotate(belongsToIndustry, "belongs to industry", "Links a Site to its parent Industry vertical.")

        class hasSite(contains):
            domain = [Industry]
            range = [Site]
            inverse_property = belongsToIndustry

        _annotate(hasSite, "has site", "Links an Industry vertical to a Site operating within it.")

        class operatedBy(ObjectProperty):
            domain = [Site]
            range = [Organization]

        _annotate(operatedBy, "operated by", "Links a Site to the Organization/Enterprise that operates it.")

        class operatesSite(ObjectProperty):
            domain = [Organization]
            range = [Site]
            inverse_property = operatedBy

        _annotate(operatesSite, "operates site", "Links an Organization to a Site it operates.")

        class operatesInIndustry(ObjectProperty):
            domain = [Organization]
            range = [Industry]

        _annotate(operatesInIndustry, "operates in industry", "Links an Organization to an Industry sector.")

        # Level 3 -> Level 2
        class partOfSite(locatedIn):
            domain = [ManufacturingUnit]
            range = [Site]

        _annotate(partOfSite, "part of site", "Links a ManufacturingUnit (plant/foundry/mill/warehouse) to its parent Site.")

        class hasManufacturingUnit(contains):
            domain = [Site]
            range = [ManufacturingUnit]
            inverse_property = partOfSite

        _annotate(hasManufacturingUnit, "has manufacturing unit", "Links a Site to a ManufacturingUnit located on it.")

        # Level 4 -> Level 3 & Recursive Section -> SubSection
        class partOfUnit(locatedIn):
            domain = [Section]
            range = [ManufacturingUnit]

        _annotate(partOfUnit, "part of manufacturing unit", "Links a top-level Section (department/shop/bay) to its parent ManufacturingUnit.")

        class hasSection(contains):
            domain = [ManufacturingUnit]
            range = [Section]
            inverse_property = partOfUnit

        _annotate(hasSection, "has section", "Links a ManufacturingUnit to a Section inside it.")

        class partOfSection(locatedIn):
            domain = [Section]
            range = [Section]

        _annotate(partOfSection, "part of section", "Links a nested Sub-Section (bay/zone/cell/aisle/area) to its parent Section.")

        class hasSubSection(contains):
            domain = [Section]
            range = [Section]
            inverse_property = partOfSection

        _annotate(hasSubSection, "has sub-section", "Links a parent Section to a nested Sub-Section inside it.")

        # Level 5 -> Level 4 & Recursive Asset -> Sub-Asset (widened to PhysicalEntity for standalone devices too)
        class locatedInSection(locatedIn):
            domain = [PhysicalEntity]
            range = [Section]

        _annotate(locatedInSection, "located in section", "Links an Asset or standalone Device (e.g., area sensor, PLC cabinet, gateway) to the Section where it is installed.")

        class hasAsset(contains):
            domain = [Section]
            range = [PhysicalEntity]
            inverse_property = locatedInSection

        _annotate(hasAsset, "has physical entity", "Links a Section to an Asset or standalone Device located inside it.")

        class partOfAsset(locatedIn):
            domain = [Asset]
            range = [Asset]

        _annotate(partOfAsset, "part of asset", "Links a sub-asset or sub-assembly to its parent composite Asset.")

        class hasComponent(contains):
            domain = [Asset]
            range = [Asset]
            inverse_property = partOfAsset

        _annotate(hasComponent, "has component", "Links a composite Asset to a constituent sub-asset.")

        # Level 6 -> Level 5 & Area-Level Sensing / Control
        class attachedToAsset(locatedIn):
            domain = [Device]
            range = [Asset]

        _annotate(attachedToAsset, "attached to asset", "Links a field Device (Sensor/Actuator/ControlSystem/Gateway) to its host Asset.")

        class hasDevice(contains):
            domain = [Asset]
            range = [Device]
            inverse_property = attachedToAsset

        _annotate(hasDevice, "has device", "Links an Asset to an attached Device.")

        class monitors(ObjectProperty):
            domain = [Sensor]
            range = [IndustrialEntity]

        _annotate(monitors, "monitors", "General observation link from a Sensor to either an Asset or a Section.")

        class monitorsAsset(attachedToAsset, monitors):
            domain = [Sensor]
            range = [Asset]

        _annotate(monitorsAsset, "monitors asset", "Links a Sensor to the specific Asset it monitors.")

        class hasSensor(hasDevice):
            domain = [Asset]
            range = [Sensor]
            inverse_property = monitorsAsset

        _annotate(hasSensor, "has sensor", "Links an Asset to a Sensor monitoring it.")

        class monitorsSection(locatedInSection, monitors):
            domain = [Sensor]
            range = [Section]

        _annotate(monitorsSection, "monitors section", "Links an ambient/area Sensor to the Section or zone it monitors.")

        class monitoredBySensor(hasAsset):
            domain = [Section]
            range = [Sensor]
            inverse_property = monitorsSection

        _annotate(monitoredBySensor, "monitored by sensor", "Links a Section to an area/environmental Sensor monitoring it.")

        class actuatesAsset(attachedToAsset):
            domain = [Actuator]
            range = [Asset]

        _annotate(actuatesAsset, "actuates asset", "Links an Actuator to the Asset it drives.")

        class hasActuator(hasDevice):
            domain = [Asset]
            range = [Actuator]
            inverse_property = actuatesAsset

        _annotate(hasActuator, "has actuator", "Links an Asset to an Actuator controlling it.")

        class controlsAsset(attachedToAsset):
            domain = [ControlSystem]
            range = [Asset]

        _annotate(controlsAsset, "controls asset", "Links a ControlSystem (e.g., PLC, AGC/AFC, PID loop) to the Asset it governs.")

        class controlledBy(hasDevice):
            domain = [Asset]
            range = [ControlSystem]
            inverse_property = controlsAsset

        _annotate(controlledBy, "controlled by", "Links an Asset to a ControlSystem governing it.")

        class controlsSection(locatedInSection):
            domain = [ControlSystem]
            range = [Section]

        _annotate(controlsSection, "controls section", "Links a line/zone ControlSystem (e.g., DCS, SCADA controller) to the Section it governs.")

        class sectionControlledBy(hasAsset):
            domain = [Section]
            range = [ControlSystem]
            inverse_property = controlsSection

        _annotate(sectionControlledBy, "section controlled by", "Links a Section to a ControlSystem governing it.")

        class managedByGateway(ObjectProperty):
            domain = [PhysicalEntity]
            range = [EdgeGateway]

        _annotate(managedByGateway, "managed by gateway", "Links a Device or Asset to its EdgeGateway.")

        class managesDevice(ObjectProperty):
            domain = [EdgeGateway]
            range = [PhysicalEntity]
            inverse_property = managedByGateway

        _annotate(managesDevice, "manages device", "Links an EdgeGateway to the devices or assets it aggregates.")

        # Topology, Utility Supply, Material Storage, Material Flow & Batch Genealogy
        class connectedTo(ObjectProperty, SymmetricProperty):
            domain = [Asset]
            range = [Asset]

        _annotate(connectedTo, "connected to", "Symmetric physical, electrical, piping, or network connection between two Assets.")

        class feedsInto(ObjectProperty):
            domain = [Asset]
            range = [Asset]

        _annotate(feedsInto, "feeds into", "Directional material, thermal, or workflow transfer from one Asset to the next downstream Asset.")

        class fedBy(ObjectProperty):
            domain = [Asset]
            range = [Asset]
            inverse_property = feedsInto

        _annotate(fedBy, "fed by", "Inverse of feedsInto: links a downstream Asset to its upstream feeder Asset.")

        class suppliesUtility(ObjectProperty):
            domain = [Asset]
            range = [IndustrialEntity]

        _annotate(suppliesUtility, "supplies utility", "Links a UtilitySystem (power, cooling, gas, air) to an Asset or Section it serves.")

        class suppliedByUtility(ObjectProperty):
            domain = [IndustrialEntity]
            range = [Asset]
            inverse_property = suppliesUtility

        _annotate(suppliedByUtility, "supplied by utility", "Inverse of suppliesUtility.")

        class executesProcess(ObjectProperty):
            domain = [IndustrialEntity]
            range = [Process]

        _annotate(executesProcess, "executes process", "Links an Asset or Section to an industrial Process performed there.")

        class executedByEntity(ObjectProperty):
            domain = [Process]
            range = [IndustrialEntity]
            inverse_property = executesProcess

        _annotate(executedByEntity, "executed by entity", "Links a Process to the Asset or Section executing it.")

        class storesMaterial(ObjectProperty):
            domain = [IndustrialEntity]
            range = [Material]

        _annotate(storesMaterial, "stores material", "Links a StorageUnit (bin, silo, tank) or storage Section (e.g., IngotLocation) to the Material it holds.")

        class storedIn(ObjectProperty):
            domain = [Material]
            range = [IndustrialEntity]
            inverse_property = storesMaterial

        _annotate(storedIn, "stored in", "Inverse of storesMaterial.")

        class storesBatch(ObjectProperty):
            domain = [IndustrialEntity]
            range = [Batch]

        _annotate(storesBatch, "stores batch", "Links a StorageUnit or Section to a specific traceable Batch stored inside it.")

        class batchStoredIn(ObjectProperty):
            domain = [Batch]
            range = [IndustrialEntity]
            inverse_property = storesBatch

        _annotate(batchStoredIn, "batch stored in", "Inverse of storesBatch.")

        class consumesMaterial(ObjectProperty):
            domain = [IndustrialEntity]
            range = [Material]

        _annotate(consumesMaterial, "consumes material", "Links a Process or Asset to an input Material or UtilityResource.")

        class producesMaterial(ObjectProperty):
            domain = [IndustrialEntity]
            range = [Material]

        _annotate(producesMaterial, "produces material", "Links a Process or Asset to an output Material.")

        class processesBatch(ObjectProperty):
            domain = [IndustrialEntity]
            range = [Batch]

        _annotate(processesBatch, "processes batch", "Links an Asset or Process to a traceable Batch being processed.")

        class derivedFromBatch(ObjectProperty, TransitiveProperty):
            domain = [Batch]
            range = [Batch]

        _annotate(derivedFromBatch, "derived from batch", "Transitive lot/batch genealogy link tracing downstream coils/parts back to upstream melts/raw lots.")

        class assignedToAsset(ObjectProperty):
            domain = [WorkOrder]
            range = [Asset]

        _annotate(assignedToAsset, "assigned to asset", "Links a WorkOrder to the target Asset.")

        class hasCapability(ObjectProperty):
            domain = [PhysicalEntity]
            range = [Capability]

        _annotate(hasCapability, "has capability", "Links an Asset or Device to an operational Capability it provides.")

        class capabilityOf(ObjectProperty):
            domain = [Capability]
            range = [PhysicalEntity]
            inverse_property = hasCapability

        _annotate(capabilityOf, "capability of", "Inverse of hasCapability.")

        class responsibleFor(ObjectProperty):
            domain = [PersonnelRole]
            range = [IndustrialEntity]

        _annotate(responsibleFor, "responsible for", "Links a PersonnelRole to a Section, Asset, or Process it oversees.")

        # Sensing, Telemetry, Constraints, Twin & Simulation Bindings
        class observesProperty(ObjectProperty):
            domain = [Sensor]
            range = [ObservableProperty]

        _annotate(observesProperty, "observes property", "Links a Sensor to the ObservableProperty it measures.")

        class hasUnit(ObjectProperty):
            domain = [IndustrialEntity]
            range = [MeasurementUnit]

        _annotate(hasUnit, "has unit", "Links a Sensor or OperationalConstraint to its MeasurementUnit.")

        class hasEndpoint(ObjectProperty):
            domain = [PhysicalEntity]
            range = [TelemetryEndpoint]

        _annotate(hasEndpoint, "has telemetry endpoint", "Links an Asset or Device to its MQTT/OPC-UA/Modbus/HTTP TelemetryEndpoint.")

        class endpointOf(ObjectProperty):
            domain = [TelemetryEndpoint]
            range = [PhysicalEntity]
            inverse_property = hasEndpoint

        _annotate(endpointOf, "endpoint of", "Inverse of hasEndpoint.")

        class hasOperationalState(ObjectProperty):
            domain = [PhysicalEntity]
            range = [OperationalState]

        _annotate(hasOperationalState, "has operational state", "Links an Asset or Device to its current or nominal OperationalState.")

        class hasConstraint(ObjectProperty):
            domain = [IndustrialEntity]
            range = [OperationalConstraint]

        _annotate(hasConstraint, "has constraint", "Links an Asset, Section, Sensor, or Process to an OperationalConstraint.")

        class constrainsEntity(ObjectProperty):
            domain = [OperationalConstraint]
            range = [IndustrialEntity]
            inverse_property = hasConstraint

        _annotate(constrainsEntity, "constrains entity", "Inverse of hasConstraint.")

        class hasTwinMetadata(ObjectProperty):
            domain = [IndustrialEntity]
            range = [TwinMetadata]

        _annotate(hasTwinMetadata, "has twin metadata", "Links an IndustrialEntity to its Digital Twin (Eclipse Ditto) synchronization descriptor.")

        class hasSimulationModel(ObjectProperty):
            domain = [IndustrialEntity]
            range = [SimulationModel]

        _annotate(hasSimulationModel, "has simulation model", "Links an Asset, Section, or Process to a registered Business Logic / HPC SimulationModel.")

        class generatesEvent(ObjectProperty):
            domain = [IndustrialEntity]
            range = [Event]

        _annotate(generatesEvent, "generates event", "Links an Asset, Device, or Section to a runtime Event it emitted.")

        class eventForEntity(ObjectProperty):
            domain = [Event]
            range = [IndustrialEntity]
            inverse_property = generatesEvent

        _annotate(eventForEntity, "event for entity", "Inverse of generatesEvent.")

        # =====================================================================
        # 7. DATA PROPERTIES (Identity, Geo, Specs, Lifecycle, Batch, Telemetry, Thresholds, Ditto)
        # =====================================================================
        def _dp(name: str, rng: type, lbl: str, desc: str, domain_cls: Any = IndustrialEntity, functional: bool = False) -> Any:
            bases = (DataProperty, FunctionalProperty) if functional else (DataProperty,)
            prop = types.new_class(name, bases)
            prop.domain = [domain_cls]
            prop.range = [rng]
            _annotate(prop, lbl, desc)
            return prop

        # Identity & Provenance
        _dp("entityId", str, "entity ID", "Unique stable business identifier (used for Thing IDs, URLs, and MQTT paths).", IndustrialEntity, functional=True)
        _dp("displayName", str, "display name", "Human-readable name shown in dashboards and reports.", IndustrialEntity, functional=True)
        _dp("description", str, "description", "Free-text engineering or operational description.", IndustrialEntity)
        _dp("assetTag", str, "asset tag", "Plant P&ID or ERP asset tag code.", PhysicalEntity)
        _dp("serialNumber", str, "serial number", "OEM hardware serial number.", PhysicalEntity)
        _dp("manufacturer", str, "manufacturer", "Equipment or device manufacturer/OEM.", PhysicalEntity)
        _dp("modelNumber", str, "model number", "Equipment or device catalog model identifier.", PhysicalEntity)
        _dp("installDate", str, "install date", "ISO-8601 installation or commissioning date.", PhysicalEntity)
        _dp("lifecyclePhase", str, "lifecycle phase", "Asset lifecycle stage (commissioned, operational, degraded, decommissioned).", PhysicalEntity)
        _dp("lastMaintenanceAt", str, "last maintenance at", "ISO-8601 timestamp of the last maintenance action.", PhysicalEntity)
        _dp("nextMaintenanceDueAt", str, "next maintenance due at", "ISO-8601 timestamp of the next scheduled maintenance.", PhysicalEntity)
        _dp("ontologyVersion", str, "ontology version", "Semantic schema version string.", IndustrialEntity)
        _dp("isSynthetic", bool, "is synthetic", "True when the record is generated for simulation or scale benchmarking.", IndustrialEntity, functional=True)
        _dp("sourceSystem", str, "source system", "Originating data source (e.g., Excel, SAP, ERP, SCADA, MES).", IndustrialEntity)
        _dp("sourceRecordId", str, "source record ID", "Row ID or external key in the source system for traceability.", IndustrialEntity)
        _dp("customTags", str, "custom tags", "Optional comma-separated metadata tags for filtering without schema edits.", IndustrialEntity)

        # Spatial & Geo Metadata
        _dp("siteAddress", str, "site address", "Postal or campus address of a Site.", Site)
        _dp("timezone", str, "timezone", "IANA timezone identifier (e.g., Asia/Kolkata, UTC).", Site, functional=True)
        _dp("latitude", float, "latitude", "WGS84 geographic latitude in decimal degrees.", StructuralHierarchyEntity, functional=True)
        _dp("longitude", float, "longitude", "WGS84 geographic longitude in decimal degrees.", StructuralHierarchyEntity, functional=True)
        _dp("floorAreaSqm", float, "floor area (sqm)", "Usable floor area in square meters.", StructuralHierarchyEntity)

        # Engineering Specs, Capacity, Quantity & Batch
        _dp("ratedCapacity", float, "rated capacity", "Configured maximum operating capacity (weight, volume, throughput, or energy).", Asset)
        _dp("capacityUnit", str, "capacity unit", "Engineering unit for ratedCapacity (e.g., kg, ton, L, units/hr).", Asset)
        _dp("ratedPowerKw", float, "rated power (kW)", "Nominal electrical power rating in kilowatts.", Asset)
        _dp("nominalCycleTimeSec", float, "nominal cycle time (s)", "Expected standard cycle time in seconds.", IndustrialEntity)
        _dp("criticalityLevel", str, "criticality level", "Operational criticality tier (low, medium, high, critical).", PhysicalEntity)
        _dp("operationalStatus", str, "operational status", "Current or default textual operating status (active, standby, maintenance, fault).", PhysicalEntity)
        _dp("batchCode", str, "batch code", "Unique lot, melt, heat, or coil identifier.", Batch, functional=True)
        _dp("quantityValue", float, "quantity value", "Numeric quantity for a Material, Batch, or WorkOrder.", IndustrialEntity)
        _dp("quantityUnit", str, "quantity unit", "Unit for quantityValue (e.g., kg, ton, pcs, m).", IndustrialEntity)

        # Constraints, Bounds & Thresholds
        _dp("minSafeValue", float, "min safe value", "Lower safe operating limit.", IndustrialEntity)
        _dp("maxSafeValue", float, "max safe value", "Upper safe operating limit.", IndustrialEntity)
        _dp("warningThreshold", float, "warning threshold", "Numeric value triggering a warning/attention state.", IndustrialEntity)
        _dp("criticalThreshold", float, "critical threshold", "Numeric value triggering a critical alarm.", IndustrialEntity)
        _dp("alertThresholdPercent", float, "alert threshold (%)", "Percentage of rated capacity (0-100) triggering an alert.", IndustrialEntity)
        _dp("targetSetpoint", float, "target setpoint", "Desired nominal operating target value.", IndustrialEntity)
        _dp("unitSymbol", str, "unit symbol", "Standard engineering unit symbol (e.g., °C, kg, mm, bar, kW).", IndustrialEntity)

        # Telemetry & Connectivity (MQTT / OPC-UA / Modbus / HTTP)
        _dp("mqttTopic", str, "MQTT topic", "Concrete MQTT publish/subscribe topic without wildcards (+ or #).", IndustrialEntity)
        _dp("brokerUrl", str, "broker URL", "Telemetry broker or server URL (e.g., mqtt://broker:1883).", TelemetryEndpoint)
        _dp("protocol", str, "protocol", "Transport protocol identifier (MQTT, OPC-UA, Modbus, HTTP).", TelemetryEndpoint)
        _dp("payloadFormat", str, "payload format", "Expected telemetry payload format (json, numeric, sparkplug-b).", TelemetryEndpoint)
        _dp("samplingIntervalSec", float, "sampling interval (s)", "Nominal telemetry acquisition or publish interval in seconds.", IndustrialEntity)
        _dp("qosLevel", int, "MQTT QoS level", "MQTT Quality of Service level (0, 1, or 2).", TelemetryEndpoint)

        # Digital Twin / Eclipse Ditto & Model Integration
        _dp("dittoThingId", str, "Ditto Thing ID", "Canonical Eclipse Ditto Thing identifier (<namespace>:<entityId>).", IndustrialEntity, functional=True)
        _dp("dittoNamespace", str, "Ditto namespace", "Eclipse Ditto namespace for grouping twins.", IndustrialEntity)
        _dp("dittoPolicyId", str, "Ditto policy ID", "Eclipse Ditto access control policy identifier.", IndustrialEntity)
        _dp("modelIdentifier", str, "model identifier", "Registered identifier of a Business Logic / Simulation model (19-model catalog).", SimulationModel)
        _dp("modelVersion", str, "model version", "Semantic version of the bound SimulationModel.", SimulationModel)

        # Optional Runtime Snapshot Fields (for exported Ditto snapshots)
        _dp("lastNumericValue", float, "last numeric value", "Most recent observed numeric reading (snapshot export only).", PhysicalEntity)
        _dp("lastReadingAt", str, "last reading at", "ISO-8601 UTC timestamp of the last observed reading.", PhysicalEntity)
        _dp("qualityFlag", str, "quality flag", "Data quality status (valid, stale, out_of_range, missing).", PhysicalEntity)

        # =====================================================================
        # 8. DEFINED (EQUIVALENT) CLASSES FOR AUTOMATIC HERMIT / PELLET INFERENCE
        # =====================================================================
        class MonitoredAsset(Asset):
            equivalent_to = [Asset & hasSensor.some(Sensor)]

        _annotate(MonitoredAsset, "Monitored Asset", "Inferred class: any Asset monitored by at least one Sensor.")

        class ActuatedAsset(Asset):
            equivalent_to = [Asset & hasActuator.some(Actuator)]

        _annotate(ActuatedAsset, "Actuated Asset", "Inferred class: any Asset driven by at least one Actuator.")

        class ControlledAsset(Asset):
            equivalent_to = [Asset & controlledBy.some(ControlSystem)]

        _annotate(ControlledAsset, "Controlled Asset", "Inferred class: any Asset governed by a closed-loop ControlSystem (e.g., PLC, AGC/AFC).")

        class ConnectedAsset(Asset):
            equivalent_to = [Asset & hasEndpoint.some(TelemetryEndpoint)]

        _annotate(ConnectedAsset, "Connected Asset", "Inferred class: any Asset directly bound to a TelemetryEndpoint.")

        class SmartAsset(Asset):
            equivalent_to = [MonitoredAsset & ConnectedAsset]

        _annotate(
            SmartAsset,
            "Smart Asset",
            "Inferred intersection class (MonitoredAsset and ConnectedAsset): any Asset that has both a Sensor and a TelemetryEndpoint.",
        )

        class TelemetryEnabledSensor(Sensor):
            equivalent_to = [Sensor & hasEndpoint.some(TelemetryEndpoint)]

        _annotate(TelemetryEnabledSensor, "Telemetry-Enabled Sensor", "Inferred class: any Sensor bound to a TelemetryEndpoint.")

        class ConstrainedAsset(Asset):
            equivalent_to = [Asset & hasConstraint.some(OperationalConstraint)]

        _annotate(ConstrainedAsset, "Constrained Asset", "Inferred class: any Asset governed by at least one OperationalConstraint.")

        class TwinReadyAsset(Asset):
            equivalent_to = [Asset & hasTwinMetadata.some(TwinMetadata)]

        _annotate(TwinReadyAsset, "Twin-Ready Asset", "Inferred class: any Asset linked to Digital Twin (Ditto) TwinMetadata.")

        class CompositeAsset(Asset):
            equivalent_to = [Asset & hasComponent.some(Asset)]

        _annotate(CompositeAsset, "Composite Asset", "Inferred class: any Asset containing at least one sub-asset via hasComponent.")

        # =====================================================================
        # 9. OWL 2 DL DISJOINTNESS AXIOMS (Strict on core categories, flexible on Asset roles)
        # Note: Equipment, StorageUnit, UtilitySystem, MaterialHandlingAsset, and SafetyAsset
        # are intentionally NOT marked pairwise disjoint so hybrid industrial assets (e.g.,
        # heated holding furnaces or cooling conveyors) can safely subclass more than one role
        # in Layer 2A without ever hitting a Layer 1 contradiction.
        # =====================================================================
        AllDisjoint([StructuralHierarchyEntity, PhysicalEntity, OperationalEntity, DigitalTwinEntity])
        AllDisjoint([Industry, Organization, Site, ManufacturingUnit, Section])
        AllDisjoint([Asset, Device])
        AllDisjoint([Sensor, Actuator, ControlSystem, EdgeGateway])
        AllDisjoint([Process, Material, Batch, WorkOrder, Capability, PersonnelRole])
        AllDisjoint(
            [
                TelemetryEndpoint,
                ObservableProperty,
                MeasurementUnit,
                OperationalState,
                OperationalConstraint,
                TwinMetadata,
                Event,
                SimulationModel,
            ]
        )

    return world, onto


def save_core_ontology(
    owl_path: Path = CORE_ONTOLOGY_OWL_PATH,
    ttl_path: Path | None = CORE_ONTOLOGY_TTL_PATH,
    manifest_path: Path | None = CORE_MANIFEST_PATH,
    iri: str = CORE_ONTOLOGY_IRI,
    version: str = CORE_ONTOLOGY_VERSION,
) -> dict[str, Any]:
    """Generate and persist frozen Layer 1 universal ontology (.owl, .ttl, and freeze manifest)."""
    world, onto = build_core_ontology_world(iri=iri, version=version)

    owl_path = Path(owl_path)
    owl_path.parent.mkdir(parents=True, exist_ok=True)
    onto.save(file=str(owl_path), format="rdfxml")

    rdf_graph = Graph()
    rdf_graph.parse(str(owl_path), format="xml")
    rdf_graph.bind("ind", CORE_NAMESPACE)

    result: dict[str, Any] = {
        "iri": iri,
        "version": version,
        "frozen": True,
        "owl_path": str(owl_path),
        "owl_sha256": _sha256_file(owl_path),
        "ttl_path": None,
        "ttl_sha256": None,
        "classes": len(list(onto.classes())),
        "object_properties": len(list(onto.object_properties())),
        "data_properties": len(list(onto.data_properties())),
        "triples": len(rdf_graph),
    }

    if ttl_path is not None:
        ttl_path = Path(ttl_path)
        ttl_path.parent.mkdir(parents=True, exist_ok=True)
        rdf_graph.serialize(destination=str(ttl_path), format="turtle")
        result["ttl_path"] = str(ttl_path)
        result["ttl_sha256"] = _sha256_file(ttl_path)

    if manifest_path is not None:
        manifest_path = Path(manifest_path)
        manifest_path.parent.mkdir(parents=True, exist_ok=True)
        manifest_payload = {
            "contract": "Layer 1 Universal Industrial Core Ontology",
            "iri": iri,
            "version": version,
            "frozen": True,
            "owl_file": owl_path.name,
            "owl_sha256": result["owl_sha256"],
            "ttl_file": ttl_path.name if ttl_path is not None else None,
            "ttl_sha256": result["ttl_sha256"],
            "counts": {
                "classes": result["classes"],
                "object_properties": result["object_properties"],
                "data_properties": result["data_properties"],
                "triples": result["triples"],
            },
        }
        manifest_path.write_text(json.dumps(manifest_payload, indent=2) + "\n", encoding="utf-8")
        result["manifest_path"] = str(manifest_path)

    return result


def main() -> None:
    summary = save_core_ontology()
    print(
        f"Built & locked Layer 1 Universal Ontology v{summary['version']} -> "
        f"{summary['owl_path']} ({summary['classes']} classes, "
        f"{summary['object_properties']} object properties, "
        f"{summary['data_properties']} data properties, "
        f"{summary['triples']} RDF triples)."
    )
    if summary["ttl_path"]:
        print(f"Exported Turtle view -> {summary['ttl_path']}")
    if summary.get("manifest_path"):
        print(f"Wrote freeze manifest -> {summary['manifest_path']} (owl_sha256={summary['owl_sha256'][:16]}...)")


if __name__ == "__main__":
    main()
