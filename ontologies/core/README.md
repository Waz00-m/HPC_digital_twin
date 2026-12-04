# Layer 1 Universal Industrial Core Ontology — Frozen v1.0.0 Contract

This folder contains the **locked, industry-agnostic Layer 1 upper ontology**:

- `industrial_ontology.owl` — Canonical OWL 2 DL file (RDF/XML, Protégé & `owlready2` compatible)
- `industrial_ontology.ttl` — Identical Turtle projection for human review and SPARQL/SHACL inspection
- `layer1_manifest.json` — SHA-256 freeze checksums and entity counts verified by automated tests

## Rules of the Freeze Contract

1. **Do not edit `industrial_ontology.owl` directly in Protégé or for any single industry.**
2. **All industry-specific classes, properties, and SWRL rules belong in Layer 2A** (`ontologies/domains/<industry>/<industry>_schema.owl`), which imports Layer 1 via `OntologyManager`.
3. **All plant/factory individuals belong in Layer 2B** (`ontologies/instances/`), populated from `.xlsx`, `.csv`, `.json`, or the Mini-Dashboard.
4. **Core 6-level containment ladder** (recursive at `Section` and `Asset`):
   ```text
   Industry
     └─ Site
         └─ ManufacturingUnit
             └─ Section  (supports nested Sub-Sections via partOfSection / hasSubSection)
                 └─ Asset  (supports nested Sub-Assets via partOfAsset / hasComponent)
                     └─ Device  (Sensor | Actuator | ControlSystem | EdgeGateway)
   ```
5. **Anti-rigidity guarantees:**
   - Asset role subclasses (`Equipment`, `StorageUnit`, `UtilitySystem`, `MaterialHandlingAsset`, `SafetyAsset`) are intentionally **non-disjoint**, allowing hybrid industrial assets (e.g., heated holding furnaces or cooling conveyors) to inherit multiple roles cleanly in Layer 2A.
   - Sensors and ControlSystems can bind to either an `Asset` **or** a `Section` (`monitorsAsset` / `monitorsSection`, `controlsAsset` / `controlsSection`).
   - Material storage (`storesMaterial` / `storedIn`) and batch genealogy (`derivedFromBatch`) work across bins, tanks, silos, and storage zones in any industry.
