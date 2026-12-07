# Scrap foundry sandbox — implementation plan for Luna

Status: core factual map, scrap-only scene editor and finite network simulator implemented on the `aluminum-foundry` branch. Phases 1–4 are complete. Factual activity context is source-linked and revealed only after simulation completion, as requested in the latest UI revision. The map opens without an automatically expanded legacy-review panel; any retired saved record stays recoverable behind the review control. Scenario defaults and edits have per-property provenance. City-derived supply, regional cost factors and other advanced economics remain deliberately uncalibrated for later planning.
User direction recorded: 1 December 2026. This file supersedes the earlier five-facility concept. Do not revive the old concept.

## Offline deployment requirement

Recorded 2 December 2026: ALUMINA, the India simulator and the SmartBin suite must run without internet on PARAM Shavak. The map now uses stored vector geometry instead of OpenTopoMap tiles, and source actions use a prepared local document library. See ../deploy/hpc/OFFLINE.md for the deployment contract and remaining Linux runtime/hardware checks. Do not reintroduce CDNs, live tiles, online geocoding or runtime installers.

## Confirmed product rules

- Exactly two placeable types: **aluminium foundry** and **scrapyard**.
- Foundries process aluminium scrap only. No bauxite, alumina refining or primary smelting. No ore plant, integrated plant, supplier or warehouse tools.
- A scenario permits **at most 50 foundries**. Scrapyards have **no product count limit**. Unlimited placement does not mean unlimited material, money or throughput.
- Use an invisible, stable grid for placement and compatible connection points. Show a target or port preview during a drag, not a permanent visible lattice.
- The simulation owns the network and its properties. India is an optional geographic context and view adapter. A map library must not own business rules or node identity.
- iOS-inspired glass surfaces, restrained depth and responsive drag/drop motion are the requested direction. Retain readable text, keyboard access, touch support and reduced-motion behaviour.
- Cities and industrial locations influence a scenario through external context. Evidence does not automatically prove available aluminium stock, cheaper prices or a supply advantage.
- The factual map and base scrap-network sandbox are complete. Keep advanced assumptions out of the factual layer; plan them separately before adding them.

## Factual map and evidence foundation delivered

`data/scrap-context.json` and `scrap_context.py` add 15 locality/regional anchors, one state-level locator and 18 source observations. These anchors and two clearly labelled urban study markers fade in with their legend only after a simulation finishes. Evidence and Reports use icon controls that are hidden before completion; other top-bar controls use icons with accessible names and tooltips. Separate layer controls, responsive locality labels, place search and source popups explain evidence periods and scope. Uttarakhand stays a state outline; NCR is an explicitly approximate regional anchor. Context markers have uniform sizes and supply no heat weights.

`scrap_evidence.py` is the Reports route and provides searchable text equivalents and a source catalogue download. The simulator does not send bauxite/mine evidence or historical report locations as supply origins to the active component. Industrial process scrap is the default report stream; dross remains a separately labelled specialist-recovery residue.

Source boundaries:

- Aluminium cluster names: Jain Resource Recycling RHP dated 18 September 2025, SEBI-hosted, PDF p.191 / printed p.186, map for FY2023–24. The underlying map is Industry/Crisil Intelligence research, not a government scrap census. Regional percentages in the adjacent discussion describe secondary-aluminium **demand**, not city scrap generation. Do not turn them into supply weights.
- Vehicle context: Ministry of Steel/PIB, 10 December 2024; six named cities reported operational then. This is mixed-material infrastructure, not aluminium quantities or a live operational guarantee.
- Hyderabad: Ministry of Mines/PIB, 2 June 2025; local non-ferrous stakeholder activity. A meeting is not a plant count or capacity measurement.
- Existing Ujjain and Bengaluru composition studies retain sample scope and their original fieldwork/report periods. Neither establishes city-wide aluminium tonnes.
- GeoNames anchors locate named places approximately, not individual recycling facilities. The raw downloads and verified page render are in ignored `../.runtime/scrap-research/` on the current machine; source URLs, hash and identifiers are in the JSON.

## Working files and guardrails

App: `app.py`; portable scene schema and validation: `scene.py`; current calculation: `simulation.py`; UI sources: `ui/world.js`, `ui/world.html`, `ui/world.css`; build: `node ui/build.mjs`; bundled output: `ui/dist/`. Edit source files and rebuild; never edit generated bundles alone. Python requirements stay in `requirements.txt`; Node dependencies and lockfile stay under `ui/`.

Evidence: `data/scrap-context.json`, `scrap_context.py`, `scrap_evidence.py`, `data/urban-waste-evidence.json`, `model.py`, `data/published-records.json`. Preserve provenance and dates. The old `evidence.py`, `bauxite.py` and bauxite datasets are historical implementation references, not the new product's processing route.

Work in the existing `aluminum-foundry` branch. Preserve unrelated files, especially `../the_oldest_deployment/`. No push or deployment is implied by this handoff. Do not add a global 30/50-node cap. Do not invent city supply quantities to fill gaps.

## Phase 1 — complete: two node types and explicit migration

1. Replace `FACILITY_PROFILES` with `foundry` and `scrapyard`. A foundry sorts/prepares suitable scrap, remelts and casts. A scrapyard collects, sorts and holds scrap; it does not manufacture aluminium.
2. Remove ore/primary-route stages, bauxite material choices and retired toolbar icons from the active UI and backend. Remove old source compatibility logic that assumes suppliers/warehouses.
3. Add a versioned scenario schema, for example `schemaVersion: 3`, with unique node IDs, node type, layout position, optional geographic context, typed input/output ports and editable properties. Return explicit validation errors for unsupported types/materials and duplicate IDs.
4. Enforce the foundry count in both client placement and server validation: `count(type == foundry) <= 50`. Permit any count of scrapyards; resource/performance behaviour is a separate concern. Batch/virtualise large scenes instead of silently adding a product limit.
5. Migrate saved `scrap` plants to foundries with preserved settings. Retired ore/integrated nodes must be offered for explicit conversion or removal; never silently convert an ore plant into a scrap foundry. Supplier/warehouse nodes also need explicit review, not automatic semantic reassignment. Keep an export/recovery copy and show a plain migration message. Do not clear user work without a recovery path.

Verified: server tests accept 50 and reject 51 foundries; 75 yards plus 50 foundries run in one 125-node scene. Client placement disables the 51st foundry. No active control or simulation route accepts ore. Legacy scrap plants retain compatible settings; retired records are shown with explicit conversion/archive choices and remain in a downloadable recovery archive. The original v2 browser record remains intact.

## Phase 2 — complete: map-independent layout and invisible snapping

`scene.py` defines the portable schema-v3 scene, node assumptions, ports and validation. Authoritative positions are logical grid coordinates; pointer pixels and latitude/longitude are adapters. The canonical grid stays stable across zoom, pan, resize, reload and map removal.

Suggested schema:

```text
scenario.layout = { gridPitch, origin, nodes, edges }
node.position = { cellX: integer, cellY: integer }
node.geoContext = { latitude?, longitude?, evidencePlaceIds: [] }
edge = { id, fromNodeId, fromPortId, toNodeId, toPortId }
```

`gridPitch` is a schematic display setting, not a factual plant footprint or road distance. UI conversion uses one named base zoom and grid pitch. Operational transport distance is stored per edge with its straight-line or user-assumption basis. The core simulator runs logical scenes without Leaflet, India geometry or map tiles. The Geography toggle verifies the same saved topology with the basemap hidden.

- Convert pointer screen coordinates to stable scene coordinates, then round to a legal grid cell. Never round raw latitude/longitude or use CSS screen pixels as saved positions.
- Define footprints and reserved port cells. Reject occupied/illegal placements deterministically; return the node to its previous legal cell.
- During drag, preview the nearest legal cell. For connections, snap a compatible scrapyard output to a foundry input port. A reasonable initial screen-space target radius is 18px with a slightly larger release threshold; keep these named tuning constants, not geographic distances.
- Grid snapping aligns the object. Port snapping creates a candidate connection. These are separate operations. Only commit an edge on a valid release with visible preview; proximity alone must not silently transfer material.
- Persist edges by IDs/ports so moving a node redraws its connection. Validate dangling edges, duplicates, wrong directions and self-loops on the server. Deleting a node removes/reviews its incident edges.
- Provide select/place and keyboard move/connect alternatives. Use a unified pointer-event path with pointer capture for mouse, pen and touch; HTML drag events alone are insufficient.

Verified in the live preview: grid cells persist through reload and a site move; port targets connect directed yard-to-foundry edges; edges redraw after movement and survive reload; exact keyboard grid movement and dropdown connection are available; the Geography-off canvas keeps nodes and routes active. Backend tests reject duplicate occupancy, wrong ports, dangling/self edges and retired node types.

## Phase 3 — complete: iOS-inspired glass and motion

Use the current daisyUI 5 / Tailwind 4 setup and the UI skill instructions. Preserve the user's requested material direction: layered translucent surfaces, a subtle edge highlight, backdrop blur and soft downward shadows. Use a system sans stack and consistent authored stroke icons; do not bundle unlicensed Apple assets or SF Symbols.

Replace the five-item rail with two clear controls: Foundry (count out of 50) and Scrapyard. Keep the map/canvas dominant. Put node properties in one contextual inspector; keep Layers, assumptions and the run action easy to find. Distinguish scenario nodes from published evidence markers in shape and text as well as colour.

Motion states to implement and inspect:

- Tool pickup: lift and drag ghost, with the originating control still identifiable.
- Drag: follow the pointer using transforms; show a legal cell/compatible port target.
- Valid drop: short spring settlement into the cell; avoid a long oscillation.
- Rejected drop: return to the previous legal position and explain why.
- Connect: port highlight and a preview line that settles into the committed edge.
- Selection/inspector: a short positional transition that does not move the underlying scene.
- Run: node/process state and cost events remain tied to the calculation ledger.

Start with named 160–260ms timings for inspector/drop transitions, then tune in the rendered app. Use `requestAnimationFrame` for pointer updates, not a Streamlit rerun on every move. Avoid animating backdrop blur across the entire viewport. Under `prefers-reduced-motion`, preserve all feedback with minimal/no travel. Recheck touch scrolling, focus rings and contrast over both busy terrain and plain backgrounds.

## Phase 4 — complete: finite scrap flow and cost accounting

Replace the current independent-facility cost summation with an explicit connected-network model. Keep backend economics authoritative; the frontend only plays returned events.

- Scrapyards have finite opening stock, scenario arrivals by scrap grade, handling capacity, sorting losses, storage and dispatch. Unlimited scrapyard placement creates no material by itself.
- Foundries have finite processing capacity, utilisation, staffing, energy, suitable scrap grades, recovery yield and output constraints. Do not equate input tonnes with saleable aluminium tonnes.
- Dispatch cannot exceed available stock, edge transport capacity or receiving capacity. Preserve mass balance: opening stock + received = processed/dispatched + rejects/losses + closing stock, with transformations explicitly accounted for.
- Charge collection, sorting, procurement, transport, energy, wages and overhead once at the correct owner/stage. Internal purchase/sale transfers must not inflate consolidated network cost. Preserve separate per-site and whole-network results.
- Continue wages for employed staff and fixed overhead on an idle day, unless a clearly labelled staffing rule changes that. Do not invent layoffs or unpaid work as an efficiency shortcut.
- Use reproducible seeds for any illustrative arrivals/failures. Separate simulation time from animation time; pause/skip/replay must not change the economic result.

Add alloy/quality, labour availability, power reliability, land, taxes, customers, financing and other advanced factors only after their assumptions and intended behaviour are settled. The user explicitly deferred these factors for further planning.

## Phase 5 — factual context complete; calibration remains future work

Keep immutable evidence catalogues separate from editable scenario parameters. Attach source IDs and a provenance label to each property: reported fact, user assumption or derived value. Geographic proximity can select relevant context, but categorical evidence is not a calibrated supply coefficient.

For now, an external context lookup may return: documented activity kinds, their sources/periods, geographic scope and unknown supply/price. It must not return invented city tonnes or label absent records as zero scrap. A new scrapyard anywhere is a user-created collection site, not a new factual observation.

Before implementing city-dependent scrap arrivals, collection cost or availability multipliers, settle the assumed supply model with the user. Label any synthetic city influence as a simulation assumption and keep it out of factual maps. Do not infer a collection radius, decay function or multipliers from this catalogue. Keep industrial dross separate from prepared scrap feed and reject unsupported material routes.

## Validation completed and remaining planning

Latest UI revision verified: toolbar icons retain names/tooltips; the initial map and paused rerun have no source markers, legend or Evidence/Reports controls. Completion activates the evidence fade and reveals all three. The completion summary stays compact so it does not cover the source legend. Checked the live compact, 390px mobile and 1440px desktop layouts, map toggle and Evidence icon access. JavaScript syntax check and UI build pass. Refreshing the page returns to the pre-run evidence state while retaining placed sites.

Completed on 1 December 2026: Python suite passes (41 tests); Node syntax check/build pass; Python modules compile; live Streamlit preview exercised for site placement, logical-grid movement, connection, simulation playback, ledger, geography off/on, locality search, evidence popups, place-label toggling and visible anchors. After restarting the local server, `/_stcore/health` returned 200; the browser briefly reported a health-check failure during the restart, then the app and simulation interactions loaded normally.

Automated coverage now checks:

- 50/51 foundry boundary, many scrapyards, mixed totals over 50, unsupported retired types and migration recovery.
- Grid stability under zoom/pan/resize, occupancy, rejected-drop restoration, compatible ports, graph persistence and deletion.
- Material mass balance, finite inventory, no production at scrapyards, no ore acceptance, no duplicated transfer costs, wages and ledger reconciliation.
- Context absent/unknown, study scope, source periods, regional records without fake points, and context never becoming heat weights or stock.
- Playback pause/skip/replay determinism and reduced-motion feedback.

Rebuild `ui/dist` after source edits. Restart the local Streamlit server after backend changes if imported modules remain stale; use loopback only. Dense low-zoom scenes aggregate visually with no global node count limit.

Future planning only: decide how city-context evidence may inform user-entered scrap arrival, acquisition price, collection radius/cost or reliability assumptions. Do not infer tonnes or multipliers from the categorical evidence. Any later locality factor must be editable, labelled as a simulation assumption and remain outside the published factual data. Other deferred factors include labour availability, power reliability, land/permits, customers, taxes, financing and production scheduling.

This file now serves as the implementation record and scope guide for any later Luna work. The operational hardware/software dashboard is a separate future product surface.
