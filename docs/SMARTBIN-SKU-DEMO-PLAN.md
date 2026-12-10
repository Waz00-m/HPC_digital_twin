# SmartBin India inventory simulation plan

**Branch** HPC-smartbin

**Status** Proposed for review

## 1. Demo experience

Open the existing warehouse-count screen and choose 1–150 India warehouses. Enter a warehouse from its map marker or the warehouse selector. Inside, tap a bin to see the industrial component it holds, how much stock it has, and whether it moves quickly or slowly. Open the movement panel for ranked SKU bars. Use the map and Warehouse Overview to compare warehouses by handling speed and workload.

The same warehouse and bin IDs keep their India locations, floor layouts, capacities, and SKU assignments as the selected fleet grows. Each warehouse still has 150 bin positions, for 22,500 positions at full scale. The selected count defines the active simulated cohort. A smaller fleet generates activity only for included sites and uses the same catalog assignments as the full fleet.

The viewer shows measured data and simulated inventory with short, clear labels. SKU generation, artificial demand parameters, queue rules, seed values, raw diagnostics, and MQTT injection belong on the server or developer site.

## 2. Phase 1 — Convert viewer actions to icons

Keep the full-screen map and floor, touch interactions, and mouse fallback. Replace every visible action button and button-styled navigation link on the viewer with an icon. Keep text for field labels, headings, dropdown options, chart labels, values, and status messages.

| Viewer action | Icon | Behavior to preserve |
| --- | --- | --- |
| Open dashboard or enter warehouse | Arrow entering a doorway | Submit the fleet count or open the selected warehouse |
| Fleet size | Stacked warehouses with a counter | Open the count screen with the current selection filled in |
| Warehouse Overview | Dashboard grid | Toggle the corner overview |
| SKU movement | Bar chart | Open the current scope’s Fast and Slow lists |
| Scenario Lab | Flask | Open the scenario overlay on the same map or floor |
| Bin inspector | Open crate | Open the inspector inside a warehouse |
| Find bin or SKU | Magnifier | Search by bin ID, SKU code, or product name |
| Back to India map | Left arrow | Preserve the selected fleet size |
| Zone and status filters | Filter sliders | Reveal labelled filters without leaving the floor |
| Reset view | Circular arrow | Reset the camera framing |
| Pause or resume floor animation | Pause or play | Control floor animation independently of stock events |
| Run scenario | Forward triangle | Run a preset inventory scenario for the selected warehouse |
| Show current or projected stock | Layers | Switch the displayed data layer and clearly indicate which is active |
| Fullscreen or exit fullscreen | Expanding or contracting corners | Keep the browser fullscreen control |
| Hide overlay | Close | Close the panel while keeping the 3D view in place |

- Use one local, consistent icon set. Preserve native button and link roles, assign accessible action names, and show active, busy, and disabled states. Use touch targets of at least 44 × 44 CSS pixels. Put brief guidance in the panel or startup screen for icons that need context. Mouse tooltips are supplementary.
- Replace the numeric preset links on the startup screen with labelled preset values in the count input or selector. Use one icon button to open the dashboard.
- Remove the viewer’s Simulator link during this phase. Audit dynamic Scenario Lab controls and all viewer routes included in the exhibit. Apply the icon-only requirement to the public viewer. The developer site can use explicit action labels for operations that change data.
- Start with the existing launch and warehouse HTML, the scene stylesheet, and the dynamically created Scenario Lab controls. Preserve the India map, deep links, and tap-to-enter animation.

## 3. Phase 2 — Create the SKU catalog and bin assignments

Use four industrial families with meaningful variants across sizes, materials, ratings, packages, or fitment.

| Family | Example products | Example differences between SKUs |
| --- | --- | --- |
| Fasteners | Hex bolts, lock nuts, flat washers, retaining clips, machine screws | Thread, diameter, length, material, finish |
| Mechanical parts | Bearings, bushings, shaft collars, seals, gears, couplings | Bore, outer diameter, seal design, tooth count |
| Automotive parts | Oil filters, mounting brackets, hose clamps, sensor housings, brake hardware | Fitment family, dimensions, connector style |
| Electronic components | Terminal blocks, relays, connectors, fuse holders, switches, passives | Pin count, pitch, voltage, current, package |

**Catalog fields** include stable SKU ID, display name, family, specifications, stock unit, mass per stock unit, optional pack conversion, and storage class. Generate IDs from normalized families and specifications. One new SKU must correspond to a physically meaningful product variant.

**Bin assignment fields** include warehouse ID, bin ID, SKU ID, bin capacity, starting quantity, and reorder bounds. Assign one SKU per bin. Choose fits using bin shape, rated mass and stock-unit mass. Keep counts in integer stock units. Use sufficiently precise mass values for light electronic parts and retain existing capacity-based display units for fill weight. Stock movement counts are a separate measure from kilograms or tonnes.

**Repeat limit** equals (assigned bins minus distinct SKU IDs) divided by assigned bins within that warehouse. A fully assigned 150-bin warehouse can use at most 30 repeat positions and must hold at least 120 distinct SKUs. Aim for 130–140 distinct SKUs per site. Use additional bins for the same product only where higher volume or separate storage zones justify them. Aggregate repeat bins under one SKU row in movement charts.

Maintain a small shared SKU pool between Warehouse 1 and eligible peer sites so the model can transfer matching stock. Fill most assignments from a large catalog of site-specific product variants. A SKU appearing once at two sites counts as one distinct SKU at each site. Record the global distinct SKU count as a quality metric alongside the hard per-warehouse cap.

Use versioned, deterministic generation for the catalog and assignments. Validate all 150 warehouses before the app serves the inventory dataset. Test capacity fit, meaningful spec uniqueness, the repeat cap, and stable assignments across reloads and selected fleet sizes for a fixed catalog seed. Preserve old run assignments under their own catalog version when the catalog changes.

## 4. Phase 3 — Simulate inventory through recorded events

### Warehouse 1 and the two data layers

Warehouse 1’s measured load holds its last accepted reading until a new valid MQTT reading arrives. Retain its measurement timestamp and show an awaiting or stale state when applicable. Run projected inventory as a separate, named layer for all warehouses, including Warehouse 1. A projection starts from a versioned snapshot and changes only when a stock event occurs. Valid stock receipts, outbound picks, and SKU-matched peer transfers can change projected Warehouse 1 stock.

The current demo derives copied readings from a shuffled Warehouse 1 mapping with gram offsets. Replace the repeating mirror behavior for simulated stock with persisted inventory state per warehouse, bin, and SKU. Use existing readings to initialize the source view. Where a source-to-SKU stock conversion is supported, apply the configured mass and tare once at initialization. Mark initialized quantities as estimated, and retain missing readings as unknown. Initialize peer inventories independently under the capacity rules. Future accepted source readings may seed a new run or pass through an explicit reconciliation step with an audit record. A running projection retains its chosen snapshot between such steps.

### Event flow

1. Generate artificial orders by SKU and warehouse using reproducible demand profiles. Use different order frequencies and quantities, time-of-day patterns, bursts, and quiet periods. Give fast-moving products frequent requests and slow-moving products occasional requests. Generate a repeatable first demo with examples of depletion, restock, and demand with insufficient stock.
2. Fulfill available demand through outbound pick events. Reduce stock by the fulfilled amount and record the unmet amount when there is insufficient stock. Use the handling queue to determine when jobs complete.
3. Trigger replenishment below a SKU’s reorder point. For common SKUs, an eligible peer can request stock from Warehouse 1. Check that the source has the same SKU and stock above its reserve. Deduct the source quantity at dispatch, track it in transit, then credit the destination on receipt. External supplier receipts supply local SKUs or remaining demand according to the simulation rules.
4. Validate every stock change against SKU identity and bin constraints. Keep stock and in-transit quantities nonnegative, prevent receipts exceeding free capacity, and allow partial fulfillment. Keep the event ledger balanced across receipts, dispatches, transit, delivery, picks, and unmet orders.
5. Use independent seeds for catalog, assignment, demand, and handling variation so editing one part of the model does not reshuffle the others. Give every event a stable ID and simulation timestamp. Keep checkpoints and apply transactions idempotently to support retry, process restart, and reproducible playback. Scope runs by snapshot, catalog version, seed, and fleet membership. A viewer opening a different fleet size selects its corresponding run without altering another viewer’s active simulation.

Keep stock events separate from measured MQTT data and the viewer’s scenario previews. Map and forklift animations can reflect fulfillment activity when event data is available. A decorative forklift cycle remains a visual animation.

### Warehouse handling profiles

Assign each site a stable **Fast handling**, **Standard handling**, or **Slow handling** profile. Start with the same number of teams per warehouse and vary service time by a server-side profile, for example 0.75×, 1.0×, and 1.35×. The same order fixture should finish sooner at Fast sites than Slow sites. Keep SKU demand mixed across all profiles.

Show the profile, jobs completed per simulated hour, median queue wait, and pending jobs in the warehouse overview. Handling speed describes how work is processed. SKU movement describes how products are issued. A fast-moving SKU can be stocked at a slow-handling warehouse.

## 5. Phase 4 — Show products, movement, and scenarios

| View | Viewer sees | Data source |
| --- | --- | --- |
| India map and network overview | Selected warehouse count, handling profile or status, recorded and simulated coverage | Fleet aggregates and warehouse summaries |
| Warehouse floor and bin inspector | Product name, SKU code, family, stock quantity, rated capacity, fill weight, movement class | Bin assignment and the selected current or projected layer |
| SKU movement | Fast and Slow ranked bars, product names, units issued, unmet demand, and the observation window | Completed outbound picks and demand records |
| Warehouse Overview | Stock by family, open work, completed jobs per hour, and queue wait | Inventory and queue aggregates |
| Scenario Lab | A small set of named demand or service presets, the affected warehouse, and projected stock or service outcomes | Read-only scenario run from the same inventory snapshot |

Use horizontal bars labelled **Units issued · last 7 simulated days** in the movement panel. Calculate issue rate as fulfilled units divided by simulated days covered. Aggregate by SKU within the chosen warehouse or active fleet. Show the stock unit and duration when coverage is shorter than seven days. Use separate Fast and Slow lists with a shared numerical scale.

Start classification with the top fifth of eligible active SKUs as Fast and the bottom fifth of positive issue rates as Slow. Assign the middle to Standard. Require at least one simulated day of coverage, use clear ties, and place zero-issue SKUs in No movement. A SKU with open demand and a stockout should be identified as supply-constrained so it is never mistaken for a slow seller. Show unmet demand separately in the row. Rank under a deterministic tie rule and use a short, labelled startup history so the demo can show meaningful bars immediately.

Reuse the full-screen overlays. On the map, change the movement scope without leaving the view. Inside a warehouse, default to that site. Selecting a bar can reveal the matching bins through the inspector. Keep Scenario Lab on the same map and floor. Let the viewer choose presets such as **Steady demand**, **Demand surge**, and **Delayed replenishment**. Keep the seed, SKU-level demand parameters, queue coefficients, and raw event timeline behind the developer boundary.

## 6. Phase 5 — Separate the developer MQTT site

Reuse the standalone simulator as a developer tool, with its own launcher and origin. In the laptop demo, keep the viewer at port 4331 and the developer site at loopback port 4338. Start the developer site through an explicit launcher option. The stock simulator runs from its event inputs independently of the injection website.

- The viewer serves stock and movement reads plus read-only scenario previews. Remove developer links, broker settings, weight sliders for MQTT injection, source-bin mapping details, offset controls, message logs, and credentials from the public assets and response schema.
- The developer site retains a labelled warehouse/bin selector, weight input, publish control, broker acknowledgement, and diagnostics. It accepts writes only within the demo MQTT namespace.
- Keep developer write endpoints on the developer origin. Enforce authorization on the server. In a hosted exhibit or shared kiosk, bind or route the developer site to a private interface and require developer authentication. Use a restricted broker account and reject unauthorized or cross-origin writes. A same-machine kiosk viewer needs this protection even when the developer service listens on loopback.
- Keep source MQTT readings, modeled inventory events, and saved scenario runs in distinct records. Add read-only aggregation endpoints for movement and warehouse summaries. The viewer uses sanitized responses with plain labels such as **Measured**, **Simulated**, and **Last updated**. Bound preview duration and fleet size and reuse computed results for identical run inputs.

## 7. Build order and checkpoints

1. Convert viewer actions to icons and cut the public link to the simulator. Review the launcher, map, floor, and overlay layouts on the actual touch display.
2. Build the SKU catalog and validate all 22,500 mappings with a report of per-warehouse distinct counts, repeats, category distribution, and capacity fit.
3. Build a small deterministic inventory run first. Include Warehouse 1 supplying a peer SKU, another peer receiving external stock, and both a fast and a slow handling site. Check the full ledger through restart before extending the workload.
4. Add movement ranks and warehouse comparison reads. Connect them to the existing overview, inspector and India map. Change Scenario Lab to run the named inventory presets.
5. Enforce the developer-site boundary before any shared demo. Update the launcher, operator notes, and end-to-end checks.
6. Exercise 1-, 12-, and 150-warehouse fleets. Keep one detailed 150-bin floor rendered at a time. Fetch compact fleet summaries and aggregate chart rows, then load bin details for the selected warehouse. Batch events and persist checkpoints instead of writing every bin on every simulation tick. Measure startup, chart latency, event throughput, and memory on the demo laptop. Record PARAM Shavak results once that runtime is available.

## 8. Acceptance checks

- All public action buttons use icons. Core gestures, native field labels, accessible names, and mouse fallback work.
- At full scale the map displays 150 India sites and 22,500 assigned bin positions. Each fully assigned warehouse has at least 120 distinct SKUs and at most 30 repeat positions.
- Changing the fleet size preserves assignments for included warehouses. A repeated run with the same snapshot and configuration produces the same events and ranks.
- A peer’s reorder request causes a conserved Warehouse 1 simulated transfer. Warehouse 1’s recorded load retains its previous value and timestamp until a valid developer MQTT reading is accepted.
- Fast and Slow bars use actual simulated outbound quantities with a visible time window. A popular SKU with a stockout appears supply-constrained. Duplicate bins contribute to one SKU row.
- Under the same demand fixture, Fast handling completes more work or completes it sooner than Slow handling. The public overview labels the handling profile and relevant outcomes.
- Viewers can run presets and inspect bins from the map and floor. Requests for developer writes on the viewer origin return an error. An unauthorized request to the developer publisher is denied. An authorized developer publish updates the source reading once.
- The 150-warehouse test records measured startup, rendering and data response times. The demo can resume after a process restart without replaying committed inventory movements.
