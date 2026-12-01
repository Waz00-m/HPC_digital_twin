# Aluminium plant ontology — version 0.1 review draft

This is the first ontology for the aluminium foundry digital twin discussed on **30 November 2026**. It covers concepts across the foundry, hot rolling, subsequent rolling and finishing, with particular attention to fixed bins and material logistics. It is a model for review, not a verified engineering description of a specific plant.

## Open the ontology

Open **`aluminium-foundry.owl`** in Protégé using **File > Open**. It contains the schema and vocabulary values such as material types, units and planning objectives. There are no invented physical plant assets in this file.

To explore an example with assets and relationships, open **`example-plant.owl`**. It is self-contained and includes the schema plus a fictional plant. Every example individual has a visible **DEMO** label and `evidenceStatus = illustrative`. All capacities, stock quantities, readings, asset counts, devices, times, routes and schedules in that file are demonstration values. They are not measurements or confirmed facts about your plant.

Neither file requires external ontology imports. They have different ontology IRIs and can be inspected separately. The `example.org` IRIs are placeholders, not a claim of institutional ownership or a live service.

In the example, start with **Individuals by class > Smart bin > DEMO milling scrap bin**. Its object properties show its installed location, scrap batch, permitted material type and example sensors. Data properties show its ID, fixed status, load capacity, threshold and inventory timestamp. Select the example collection task to follow the material movement.

## Files

| File | Purpose |
| --- | --- |
| `aluminium-foundry.owl` | Main ontology in RDF/XML, for Protégé and OWL tooling. |
| `aluminium-foundry.ttl` | Editable Turtle source of the main ontology. |
| `example-plant.owl` | Self-contained schema plus clearly labelled demonstration individuals. |
| `example-plant.ttl` | Editable example data; combine with the main schema when using Turtle. |
| `constraints.shacl.ttl` | Proposed checks for operational configuration and observation data. |
| `validate.py` | Local export, validation, example questions and regression checks. |
| `requirements.txt` | Versions of the three direct validation dependencies. |
| `validation-report.json` | Results from the most recent successful validation run, including example question answers and the limits of those checks. |

## What the model distinguishes

- **Places:** plant, foundry, scrap collection, remelting, milling/sawing, hot rolling, spooling, rolling operations, cold rolling, finishing and storage locations.
- **Equipment:** bins, furnace, mills, milling machine, saw, spooler and sensors.
- **Bin capability and purpose:** a `SmartBin` can also be a `ScrapBin`, `MaterialInputBin`, `ConsumableBin` or `PackagingBin`. These categories are not mutually exclusive.
- **Materials:** identifiable scrap, molten aluminium, ingot, rolled material, consumable and packaging batches; material type and optional alloy grade specifications are separate.
- **Activities:** remelting, casting, milling/sawing, preheating, rolling, spooling, finishing, packaging, maintenance, collection and replenishment occurrences.
- **Controls:** AGC and AFC are control functions connected to equipment rather than assumed material-processing steps.
- **Observations:** time, observed entity/property, result, unit, source and mode: measured, manual, simulated or forecast. Numeric, machine-state and reported-location observations have different result structures.
- **Planning:** production orders, material requirements, schedules, ordered route legs, handling resources, objectives, scenario assumptions, disruptions and optional energy tariffs.

Physical containment is expressed with relationships. For example, a foundry area is **part of** a plant; it is not a subclass of Plant. An ingot batch is a MaterialBatch; it is not a plant section. The class hierarchy describes kinds of things, while example individuals describe particular things or jobs.

## The milling-scrap example

This diagram describes only the fictional example supplied with the ontology:

```mermaid
flowchart LR
    Milling[DEMO milling job] -->|producesBatch| Scrap[DEMO scrap batch 17]
    Source[DEMO milling scrap bin] -->|containsBatch at snapshot| Scrap
    Source -->|locatedIn| MillingArea[DEMO milling area]
    Collection[DEMO planned collection] -->|fromBin| Source
    Collection -->|transfersBatch| Scrap
    Collection -->|toBin| Input[DEMO remelting input bin]
    Input -->|locatedIn| RemeltArea[DEMO remelting area]
    Remelt[DEMO planned remelting] -->|plannedInputBatch| Scrap
    Collection -->|directlyPrecedes| Remelt
```

The source and destination bins remain fixed. Their **contents** are transported. At the illustrated inventory snapshot, the scrap is still in the milling bin; a planned transfer does not assert that it has already arrived at the remelting bin.

Actual transformations use `consumesBatch` and `producesBatch`. Planned remelting uses `plannedInputBatch`. Scheduled times belong to a `ScheduleEntry` in a particular schedule so alternatives can have different proposed timings. Only the example collection/remelting branch is timed; the example is not a complete feasible plant schedule.

## Evidence and decisions to review

All schema classes and properties carry an evidence status. **Source-backed** means that the term or requirement appears in the supplied evidence; it does not mean that every modelling detail has been verified. **Proposed** marks additions or interpretation. **Unresolved** preserves unclear terminology. **Illustrative** marks invented example data.

| Evidence | Established scope or terms | Remaining uncertainty |
| --- | --- | --- |
| P1: process and energy screenshot | Foundry/rolling/finishing concepts, preheating, maintenance, energy-aware scheduling. | Exact plant route, equipment, temperatures, timings and tariff data. The diagram compresses operations. |
| P2: boss's plant/bin sketch | Plant sections, ingots, bin purposes, hot mill, spooling, AGC/AFC and rolling terms. | Whether each branch denotes a place, operation or equipment group. Individual asset counts and location boundaries are not given. |
| P3: requirements screenshot | Allocation, replenishment, collection/routing, material flow, production demand synchronization and resilience. | Objective priorities, mathematical constraints, handling resources, distances and uncertainty models. |
| U1: user's answers | Whole-plant scope; bins are fixed; bin quantities differ; milling scrap is collected for remelting; listed data fields are desired. | Whether “different quantity each” means capacity, stock or both. No numeric values or units were supplied. Desired data does not establish which physical sensors exist. |

The ontology-level `sourceNote` records the original screenshot filenames. The images are not embedded in this package.

Review these items with the boss before using the model for real operations:

1. **“Stablerolling” / “Stable rolling”:** retained as `UnresolvedRollingOperation`. It has not been silently mapped to another technical process or inserted into a route.
2. **Two “ColdRolling” labels:** one class represents the shared concept. The model does not invent two distinct real stages or machines from the repeated label.
3. **Casting and area boundaries:** making casting explicit is a proposed addition. Several area classes are inferred from process names, so actual layout needs confirmation.
4. **Bins:** IDs, locations, rated loads, volume capacities, thresholds, material permissions and the meaning of differing quantities need real values. Nine example bins do not imply the real plant has nine bins.
5. **Materials and compatibility:** actual alloy grades, contamination rules and whether materials may mix have not been supplied. An absent compatibility list means **unknown**. It does not mean all materials are allowed.
6. **Collection/replenishment:** actual collection destinations, transport methods, service times and handling limits remain unknown. The vehicle concept does not commit the project to drones or any other technology.
7. **Signals:** clarify how bin contents and machine states are identified. A fixed location or material type may be configuration or manual input, not a sensor measurement.
8. **Plant routing and decisions:** dependencies, production recipes, yields, resource conflicts, demand priorities and the exact expected simulator behaviour remain to be specified.

## Quantities, observations and constraints

`capacityKg` is a bin's **rated load**, while a mass observation is its reported load at a particular time. A volume fill percentage is a separate observation. In the example, a simulated load of 560 kg in a 750 kg bin gives approximately **74.67% weight utilization**, while its separately simulated volume fill is **82%**. The ontology does not equate those figures or automatically calculate them.

Capacities and other unknown real values are absent from the main schema. Example values are provided only for demonstrating queries and validation. Requirements and nominal inventory use quantities with explicit units, including counted items. No conversion between item counts, mass and volume is assumed. `containsBatch` is an inventory snapshot qualified by `inventoryAsOf`; it is not a permanent allocation rule or a full inventory ledger.

The SHACL file is a **proposed operational-data profile**. It requires a supplied bin record to have an ID, one installed location, positive rated load and fixed status. These requirements help check a configured dataset; they do not invent missing real configuration or make incomplete OWL knowledge logically inconsistent.

The checks cover selected material-policy conflicts, timestamped/provenanced observations, canonical units, volume fill bounds, nonnegative stock quantities, whole item counts, different transfer endpoints, route sequence uniqueness, interval ordering and cycles in location/dependency links. Unknown alloy compatibility remains unresolved. Overload readings remain representable: a real 900 kg reading against a 750 kg rating is an operational anomaly to report, not a reason to erase the reading. Negative Celsius temperatures are also allowed.

## Questions demonstrated by the model

The validation script executes nine competency questions and writes their answers to the report:

| Question | Illustrative answer |
| --- | --- |
| Which bins are installed within this plant, and what are their configured capacities? | Nine example bins, reached through their areas and spatial containment links. |
| Which milling scrap batch is planned for collection and remelting? | Scrap batch 17, from the milling bin to the remelting input bin. |
| Can a bin be both smart and used for scrap? | Three example bins have both types. |
| What readings exist, when, in which units and from what mode? | Five readings: mass, volume fill, temperature, machine state and reported location; all simulated. |
| How does weight utilization differ from volume fill? | About 74.67% versus 82%. |
| Is enough of the example spooling consumable available in the same unit? | 25 items required, 15 available: a simple illustrative shortfall of 10 items. |
| Which control functions are attached to the cold mill? | Example AGC and AFC functions. |
| Which activities have proposed times in the partial schedule? | Collection followed by remelting. |
| Which objectives does the scenario represent? | Six visible P3 objectives plus P1 energy-aware scheduling. |

These demonstrate information retrieval and a small same-unit comparison, not a complete replenishment or routing optimizer.

## Rebuild and validate

Python 3.11 or newer is sufficient. From this directory in PowerShell, using a working Python installation:

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe validate.py --export --self-test
```

If using `uv`, `uv venv .venv` and `uv pip install --python .venv/Scripts/python.exe -r requirements.txt` provide the same isolated setup. On macOS/Linux, use `.venv/bin/python` instead of the Windows interpreter path.

The Turtle files are the editable sources. `--export` regenerates both RDF/XML OWL files. To retain edits made in Protégé, save the corresponding source in Turtle before exporting again; changing only a generated `.owl` file will cause the equivalence check to fail, and re-exporting replaces that file.

Validation checks declared vocabulary and evidence annotations, class hierarchy cycles, equivalence of each OWL export with its source graph, SHACL shape well-formedness and example conformance, OWL RL inference plus declared disjoint categories, the nine questions, and intentionally invalid/valid example mutations. It does **not** provide a complete OWL 2 DL consistency proof or verify the physical plant. The report explicitly records those limits. No Protégé GUI check has been claimed.

## Relation to the existing project and future simulator

This ontology remains the source for the aluminium demo. The Mac setup maps only its nine illustrative SmartBin individuals and their seven plant areas into the existing Ditto SmartBin API, then sends the separate fictional readings in `demo-readings.json` over MQTT. MQTT payloads carry `simulated: true`; the Ditto mapper stores the demo source and mode with each load reading. Other ontology individuals and process relationships are not yet imported into Ditto. No real plant telemetry or measurements are included.

An optional `externalTwinId` property is available for a later mapping. The schema can provide shared names and relationships for a future plant simulator, optimizer or game-like interface. It does not implement process physics, mass balance, forecast models, machine control, route selection, schedule feasibility, dispatch or a simulator game. The next concrete step is to review this vocabulary and one real plant example, then supply confirmed inventory and rules.

References for the modelling approach: [W3C OWL 2 Primer](https://www.w3.org/TR/owl2-primer/), [W3C SHACL](https://www.w3.org/TR/shacl/) and [Stanford Ontology Development 101](https://protege.stanford.edu/publications/ontology_development/ontology101-noy-mcguinness.html). These describe the standards and development method; they do not validate this plant-specific draft.
