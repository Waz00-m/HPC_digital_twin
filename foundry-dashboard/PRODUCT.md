# Aluminium foundry experience-centre simulator

<!-- impeccable:product-schema 1 -->

## Platform

Web, using Streamlit and a locally bundled Leaflet interface.

## Users

Experience-centre visitors and demonstrators exploring scrap collection, foundry siting and daily operating costs in a simplified scenario.

## Product purpose

Let a visitor place scrapyards and aluminium foundries on an India map, connect a finite scrap flow, edit scenario properties and watch a deterministic one-day cost ledger accumulate. The local map is a geographic adapter and evidence view. Node identity, grid positions, ports and network behaviour are represented independently from basemap tiles.

## Product rules

- Exactly two active site types: aluminium foundry and scrapyard.
- Foundries accept compatible aluminium scrap grades only. No bauxite, alumina refining, primary smelting or ore-mine feed route is active.
- Up to 50 foundries per scenario; no product count limit on scrapyards or total nodes.
- Site positions snap to integer logical grid cells that remain stable across zoom, pan, resize and reload. Connections use directed scrapyard-output to foundry-input ports.
- Foundry and scrapyard properties differ. Foundries model capacity, utilisation, compatible grades, yield, energy, process rate, employees, skill share and overhead. Yards model finite opening stock/arrivals, grade, sorting retention, handling, storage, dispatch, energy, employees and overhead.
- Evidence markers, their legend and Evidence/Reports icon controls are revealed with a short fade only after a simulation completes. Initial load, input changes and a new run keep source markings hidden. Searchable named-place source popups remain available after the reveal. Categorical activity evidence is never turned into inventory, city waste quantities, collection multipliers, a ranking or an assumed cost advantage.
- The operational hardware/software dashboard is future work and is outside this experience-centre simulator.

## Factual evidence

The map separates named recycling-activity anchors, mixed-material vehicle-scrapping references, Hyderabad non-ferrous stakeholder activity, urban sample-study sites and company-reported industrial annual generation. The user must be able to distinguish a publication's period, scope, metric, material and coordinate precision. GeoNames anchors represent approximate settlements, not specific facilities. Uttarakhand is drawn as a state-level evidence locator; NCR is labelled as an approximate regional anchor.

Urban evidence currently includes Ujjain's small household/two-ward composition sample and an older Bengaluru generic-metal study. Neither establishes city-wide aluminium tonnes. Historic industrial generation is not currently available stock. Dross remains a specialist recovery residue separate from normal prepared scrap. Unobserved places remain unknown, not zero.

## Scenario assumptions and accounting

Yard inventory, arrivals, prices/rates, scrap grade, capacities, yield, distance, staffing, power and overhead are editable assumptions. Public evidence does not fill them automatically. A scrapyard introduces finite user-entered arrivals and opening stock, not infinite material. Collection/handling, sorting losses, storage overflow, edge capacity, yard dispatch capacity, foundry capacity/utilisation and accepted grades constrain the flow.

The deterministic backend calculates once, then the frontend only plays the returned ledger. It charges collection/yard handling, transport, foundry processing, energy, general and skilled daily wages, and overhead at the responsible stage. Internal shipments are not charged twice as purchases. Wages and fixed overhead accrue for idle sites. Yard stock, dispatched scrap, foundry input, modelled metal output and process loss reconcile separately.

Map-edge distance is straight-line distance from snapped site pins, adjusted by an editable scenario factor. This is not road routing. The logical backend accepts scenes with grid positions and edge distances without requiring map coordinates, Leaflet or India geometry.

## Limits

City scrap supply, material availability, market prices, road routes, land suitability, permits, labour availability, power reliability, taxes, finance, customers, quality/alloy outcomes, shift patterns and production scheduling are not calibrated. All default amounts and rates are illustrative. The daily cost total is not a profit estimate and excludes capital expenditure, tax and financing. These later factors require separate planning.

## Interaction and accessibility

The India map fills the experience. A glass sidebar has two facility tools, foundry count, evidence legend and run controls. Tool drag uses pointer capture and a drop preview; click-to-place, keyboard grid movement, keyboard connection controls, readable focus rings and reduced-motion styling are supported. Existing nodes snap to the invisible grid when moved. Compatible ports connect by drag target or an inspector control. Dense low-zoom scenes aggregate visually without limiting their stored node count.

The Geography toggle removes basemap/evidence context while retaining the same logical grid and node network. Browser session storage persists schema-v3 scenarios. Older scrap plants are migrated to foundries while retired types are held in a recoverable archive for explicit review and conversion.
