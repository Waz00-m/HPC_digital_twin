# Aluminium foundry simulator

A local Streamlit experience-centre sandbox for exploring a scrap-only aluminium network on an India map. It has two placeable site types: aluminium foundries and scrapyards. Foundries are capped at 50 per scenario; scrapyards have no product count cap. The scene persists as a portable logical grid/network, and the geographic basemap can be switched off without changing that scene.

The map opens without published activity markers. When an operating day finishes, activity locations, two urban sample-study markers, the legend and the Evidence/Reports icons fade in. They describe the scope of named evidence; they are not city scrap tonnes, available stock, supply rankings or cost multipliers. Scenario arrivals and operating rates remain editable assumptions.

## Run

From this directory:

```powershell
.\.venv\Scripts\python.exe -m streamlit run app.py --server.address 127.0.0.1 --server.port 8502
```

Open <http://127.0.0.1:8502>. Python dependencies are pinned in `requirements.txt`. The interface ships compiled MapLibre GL 5.24.1, Leaflet fallback, Tailwind 4 and daisyUI 5 assets, so Node is not required to run it. All map tiles, vectors, labels and source documents are local. Streamlit static serving must remain enabled in `.streamlit/config.toml`.

The globe uses NASA Blue Marble Next Generation imagery from December 2004, prepared at 2 km/pixel, with Natural Earth 1:10m regional road links and GeoNames settlement labels. It is an India overview, not live imagery, elevation terrain, building models, a complete street map or a routing engine. Higher zoom enlarges the same imagery. Open **India overview** for top/3D viewing, roads, names and settlement search. Ordinary place names are geography; published scrap evidence still appears only after a simulation.

`static/geography/manifest.json` records source URLs, attribution, dates, resolution, extent and hashes. It covers 487 local image tiles, 1,859 regional road segments and 3,788 Indian settlement records. `scripts/prepare_atlas.py` is a connected preparation tool; startup never invokes it. Saved source documents remain under `../shared/offline-sources/`. Copy that directory and the complete `static/geography` directory for deployment. A browser without WebGL 2 receives the flat vector fallback.

## Build a scenario

1. Select or drag an aluminium foundry or scrapyard to an open India grid cell. Mouse, pen and touch pointer dragging are supported; selecting a tool and clicking the map is the keyboard-friendly placement path.
2. Drag a site marker to move it. Positions snap to a stable invisible grid. The inspector also accepts exact grid column and row values for keyboard movement.
3. Set a scrapyard's opening stock, raw arrivals, handling/storage/dispatch capacity, sorting retention and scrap grade. Defaults are illustrative scenario values; the map never supplies inventory.
4. Set each foundry's processing capacity, utilisation, accepted scrap grades, recovery yield, staffing, energy, processing rate and overhead.
5. Connect scrapyard output to a foundry input using the inspector or by dragging one site marker onto a compatible site. Edit the connection's shipment capacity and straight-line distance assumption.
6. Run one operating day. Playback reveals costs event by event; the breakdown shows costs by site, salaries, finite yard stock, shipments, process output, losses and a downloadable run JSON.

After a run completes, the Evidence icon opens the cited public context and locality search. The top bar uses labelled icon controls for assumptions, geography and saved-site recovery; Evidence and Reports appear only after completion. Search a named place to zoom to its marker and source popup. The map labels locality names when zoomed in. Reports provides text equivalents and downloadable source data. The Geography on/off control hides or restores basemap context while leaving logical site positions and connections intact.

## Scenario and simulation rules

- Saved scenarios use schema version 3: node IDs/types, integer grid cells, optional geographic context, typed ports, directed edges and editable assumptions. The server validates counts, unique IDs/cells, connection direction and values. Inputs carry property-level provenance in saved scenarios and downloaded run results: illustrative defaults, user assumptions or derived values.
- A scenario supports up to 50 foundries and unlimited scrapyards. There is no overall facility count cap. Low-zoom display clusters dense scenes; the simulation still includes every site.
- Scrapyards contain finite opening stock and user-entered raw arrivals. Handling, sorting, storage and dispatch capacities constrain the material sent onward. Sorting losses and unsent stock remain visible in the balance.
- Foundries receive only connected, compatible scrap grades. Processing, output yield, energy and capacity apply to the material actually received. No ore, bauxite, primary route or bauxite data feeds the active simulator.
- Collection, yard sorting, line-haul, foundry processing, electricity, general/skilled salaries and daily overhead are charged once at the responsible site/stage. Internal shipments are not counted again as purchases. Employees and fixed overhead remain costed for idle sites.
- A connected map distance starts from straight-line pin separation; the editable adjustment is a scenario assumption, not road routing. Without a map, the backend still validates and calculates logical cells and explicit edge distances.
- Editing operational inputs or starting another run hides the source layer and its tools until the next completion. City, recycling-cluster and vehicle-scrapping context does not generate arrivals or change the cost model. City-level supply amounts, rates, land suitability, permits, regional hiring and power reliability are not calibrated in this version.
- All operating defaults are illustrative, not plant benchmarks. The one-day operating subtotal excludes tax, capital and financing. This is not a profit forecast or a full metallurgical/production scheduling model.

## Public evidence shown on the map

- `data/scrap-context.json` includes 15 named locality/regional anchors in an FY2023–24 published aluminium recycling-cluster map, six cities with vehicle-scrapping infrastructure reported operational in December 2024, Hyderabad non-ferrous stakeholder activity reported in June 2025, and one Uttarakhand state-level locator. Evidence kinds overlap at places; marker sizes do not encode quantity.
- Two urban sample studies (Ujjain and Bengaluru) are visible as study-site markers. They have different material detail and study periods; neither gives city-wide aluminium tonnes.
- Industrial report points and their optional heat layer include reported annual generation only. Heat colours never use city activity anchors or urban composition samples as weights. Dross is separate from ordinary prepared scrap.
- Source periods, scopes and attribution appear in the popup and Reports view. GeoNames coordinates locate settlements approximately, not specific scrapyard facilities. Missing local data means unknown, not zero.
- There is no verified nationwide real-time city aluminium-waste feed in this source catalogue.

## Saved-scene migration

The new interface reads old `foundry-world-v2` browser data without deleting it. Scrap-only plants are carried into foundry nodes with compatible settings. Ore, integrated, supplier and warehouse records remain in a recovery archive until explicitly reinterpreted as one of the two new site types or kept archived. Download the legacy recovery JSON from the review panel before making changes. The original version-2 browser entry is retained as a second recovery copy.

## UI development and checks

```powershell
cd ui
npm ci
npm run build
cd ..
.\.venv\Scripts\python.exe -m pytest -q
```

Rebuild after changing `ui/world.js`, `ui/world.css` or `ui/world.html`. Restart Streamlit after backend changes if imported modules remain stale. Main runtime files are `app.py`, `scene.py`, `simulation.py` and `ui/dist`; `scrap_evidence.py` is the active Reports route, while `evidence.py` is retained as a historical reference. Boundary attribution is in `data/*-source.json`; point precision remains in each record.
