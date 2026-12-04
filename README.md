# Industrial Twin Engine (`industrial_twin_engine`)

A standalone, industry-agnostic **OWL 2 DL → HermiT/Pellet Reasoning → rdflib → pySHACL → 19-Model Business Logic → Eclipse Ditto / SQL / GraphDB** package.

> This package lives in its own isolated folder and does not modify any files in the existing SmartBin Digital Twin stack.

## Architecture Overview

```text
Layer 1: Universal Core Ontology (ontologies/core/industrial_ontology.owl)
         [Industry → Site → ManufacturingUnit → Section → Asset → Sensor + Operational & Twin Core]
    │
    ▼
Layer 2A: Industry Domain Extension (ontologies/domains/<industry>/<industry>_schema.owl)
         [e.g., Aluminium Foundry, Iron Manufacturing, Smart Logistics — imports Layer 1]
    │
    ▼
Layer 2B: Plant Data Instantiation (.xlsx / .csv / .json / API → owlready2)
         [Asserted <industry>.owl]
    │
    ▼
OWL 2 DL Reasoning (HermiT & Pellet via owlready2)
         [Consistency check, automatic classification, transitive/inverse inference, SWRL rules]
         [Materialized <industry>_inferred.owl + Asserted-vs-Inferred diff report]
    │
    ▼
rdflib Graph Projection (.ttl / .jsonld / SPARQL)
    │
    ▼
SHACL Gate 1 (pyshacl)
         [Closed-world data completeness, IDs, MQTT topic & constraint validation]
    │
    ▼
Business Logic (Pluggable 19-Model Digital Twin Pipeline) → Enriched JSON-LD
    │
    ├──► Eclipse Ditto (Things, Attributes, Policies, MQTT Bindings)
    ├──► SQL / PostgreSQL + TimescaleDB (Asset Catalog & Time-Series)
    └──► GraphDB / .ttl Archive (Canonical Knowledge Graph)
```

## Package Layout

- `ontologies/core/` — Locked Layer 1 `v1.0.0` universal template (`industrial_ontology.owl`, `industrial_ontology.ttl`, `layer1_manifest.json`)
- `ontologies/domains/` — Layer 2A industry-specific domain schemas (`aluminium/aluminium_schema.owl`, `aluminium_schema.ttl`, `shapes.ttl`)
- `ontologies/instances/` — Layer 2B generated asserted & materialized plant ontologies (`.owl`, `.ttl`, `.jsonld`)
- `shapes/` — Universal (`core_shapes.ttl`), domain, and Runtime Gate 2 (`runtime_shapes.ttl`) SHACL shapes
- `samples/` — Realistic Aluminium Foundry & Rolling Plant sample datasets (`.xlsx`, `.json`, `.csv`)
- `src/industrial_twin_engine/ontology/` — `builder.py`, `manager.py` (`ontology_manager.py`), `reasoner.py`, `rdf_bridge.py`, `shacl_validator.py`, `domains/`
- `src/industrial_twin_engine/ingestors/` — `excel_ingestor.py`, `csv_ingestor.py`, `json_ingestor.py`, `db_ingestor.py` (SQLite / DB-API 2.0), `mapper.py` (smart column-mapping preview), `pipeline.py`
- `src/industrial_twin_engine/business_logic/` — Extensible 4-Pillar Digital Twin engine (`Representation`, `Data Flow`, `Lifecycle`, `Intelligence`) with 10 built-in models, deterministic multi-step Physical Simulator, Ditto payloads & HPC feature export (`base.py`, `registry.py`, `engine.py`, `models/`)
- `src/industrial_twin_engine/connectors/` — Eclipse Ditto HTTP API v2 (`ditto_connector.py`), SQLite / TimescaleDB catalog & telemetry (`sql_connector.py`), enriched `.ttl` / GraphDB SPARQL push (`graph_connector.py`), Runtime SHACL Gate 2 (`runtime_guard.py`), and live MQTT / Ditto SSE background listeners (`listeners.py`)
- `docker/` & `Dockerfile` — Self-contained Docker Compose stack (Streamlit UI on `:8501`, Mosquitto MQTT, TimescaleDB/PostgreSQL, Jena Fuseki/GraphDB, Java 21 + Python API, live MQTT listener, plus optional `--profile ditto` Eclipse Ditto microservices)
- `streamlit_app/` — Unified 3-screen Streamlit suite (`app.py`, `pages/1_Onboarding_Studio.py`, `pages/2_Telemetry_Simulator.py`, `pages/3_Live_Operations_Dashboard.py`)
- `src/industrial_twin_engine/api/` — Optional headless FastAPI REST API (discovery, mapping preview, upload, simulation, SQL queries, Ditto preview, Runtime SHACL Gate 2)

## Quickstart

```powershell
cd industrial_twin_engine

# Option A: 1-Command Local Launcher (Streamlit 3-screen suite on http://127.0.0.1:8501 — zero Docker needed!)
.\Start-IndustrialTwin.ps1

# Option B: 1-Command Full 7-Layer Docker Stack (Mosquitto + TimescaleDB + GraphDB + Ditto + Listener + Streamlit)
.\Start-IndustrialTwin.ps1 -Docker -WithDitto

# Export live runtime snapshot (.ttl + .owl with latest SQL readings)
.\.venv\Scripts\python.exe -m industrial_twin_engine.connectors.graph_connector

# Run full test suite (HermiT & Pellet reasoning, pySHACL Gates 1 & 2, Connectors, Streamlit AppTests)
.\.venv\Scripts\pytest.exe
```
