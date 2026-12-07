# Scrap-only foundry experience centre

Mode: Geographic strategy sandbox with factual activity context revealed after a simulation.

THESIS: Visitors experiment with where scrap collection and foundry capacity sit, then see how finite material flow and daily operating assumptions affect costs.

OWN-WORLD: India terrain and state outlines establish location. Translucent white controls retain readable contrast. Teal square-soft pins are scrap-only aluminium foundries; ochre pins are scrapyards. Separate dot, diamond, square and dashed-outline marks identify evidence categories. No map symbol encodes invented city supply volume.

STORY: Place one or more scrapyards → set finite arrivals, grade and capacities → place up to 50 foundries → connect compatible ports → edit rates and workforce → run one operating day → reveal named source evidence → inspect material balance and cost ledger.

FIRST VIEWPORT: India map, two facility controls and counts, and icon controls for assumptions, geography and any saved-site recovery. Source markers, the legend and the Evidence/Reports icons stay hidden until an operating day completes, then fade in. City scrap tonnes remain unknown where sources do not report them.

FORM: Full-screen Leaflet map with a stable integer scene grid. Tool selection and click-to-place, pointer drag/drop, marker moves, inspector-based grid movement and compatible port connections. One contextual inspector edits site or edge assumptions. Run dock and step-by-step playback stay in the lower corner.

MODEL: The backend accepts a versioned logical graph and runs without map coordinates or map libraries. Yard arrivals/opening inventory, storage and dispatch, edge capacity and distance, foundry intake, yield, energy, salaries and overhead produce a reconciled deterministic daily ledger. Public context does not modify scenario inputs.

SCOPE: The operational hardware/software dashboard is future work. This simulator does not include bauxite/primary processing, a live nationwide scrap feed, calibrated city supply, road routing, land/labour/power suitability, tax, finance or demand scheduling. Defaults are illustrative and reported as such.

VERIFICATION: Python model and evidence tests, browser preview, scenario placement, connection, one-day playback, place search/source popups, reduced-motion CSS, mobile layout and geographies-off operation.
