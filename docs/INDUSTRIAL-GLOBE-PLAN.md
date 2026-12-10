# Industrial SmartBin globe and warehouse animation

## Scope and navigation

Work on `HPC-smartbin` in the existing local checkout. Extend the Industrial SmartBin route at `/warehouse-3d` and preserve deep links such as `?warehouse=36`. The globe is an original cartoon world with imaginary continents, bright seas and industrial buildings. Use the game reference for the idea of exploring locations on a rotatable globe. Use original silhouettes, palette details, interface and geometry.

- Opening view shows all 150 warehouse markers around the globe. Rotate by dragging and zoom by scrolling. Mark the source warehouse visually.
- A single click selects and centres a building, with its name shown in the panel. A double click on the same building opens its warehouse. Keep an Open button, warehouse selector and keyboard operation as alternatives. Back to globe and browser history restore navigation. Only the visible hemisphere is pickable.
- Reuse the current WebGL renderer and load one detailed cutaway at a time. Keep the warehouse and bin controls available if WebGL cannot start.

## Warehouse interiors

- Use the existing seeded bin mapping and upstream readings. Give every warehouse a repeatable floor plan. Vary the floor footprint, layout family, placement of storage blocks, staging and loading areas, rack runs and aisle network. Define bin locations separately from the permutation that assigns their identities. Keep 150 selectable bins, five clearly identified zones, open aisles and clearance around equipment.
- Use small totes on shelving, medium pallet boxes and tonne-rated skips in bays. Make rack tiers, storage footprints and equipment silhouettes readable from the orbit camera. Select a bin to see its weight, capacity, threshold, source and signed offset. Compare several warehouse IDs visually and validate all 150 generated layouts in code.
- Give each warehouse its own illustrated forklift routes along the aisles and staging points. Use a small number of reusable forklift models. Animate driving, fork lift, pallet pickup, travel, lowering and depositing a load near a bin before the next cycle. Offset vehicle timing and keep their paths clear of bins and each other. Add an animation pause control and respect reduced motion. The animation illustrates warehouse handling. Readings still follow the Warehouse 1 feed and synthetic offset.

## Integrate the existing dashboard style

Compare the current route with the tracked `HPC-smartbin` dashboard assets, especially `dashboard/public/index.html`, `styles.css`, `operations.js` and `ui-3d.js`. Bring its SmartBin mark, dark navy surfaces, blue controls, status colors and animated bin visuals into the globe and inspector where they help the demo. Keep the original dashboard and Scenario Lab available. Serve the adapted assets as local scripts and stylesheets under the existing Content Security Policy.

## Sequence and verification

1. Implement globe and deterministic layout/animation modules alongside the existing seed module. Keep geometry and paths inspectable. Add focused tests for marker coverage, repeatable unique interiors, clear corridors and animation states if existing tests do not cover them.
2. Connect globe selection and warehouse entry to the existing controls. Mount the forklift loop only in the active interior. Restore the dashboard styling and visual continuity.
3. Run the Windows launcher and existing regression suite. In the browser, verify rotate, marker selection, double click, selector, back navigation and direct URL. Compare Warehouse 1, 36 and 69. Verify a bin can still be picked, a forklift visibly picks up and deposits a load, and pause stops motion. Check the narrow layout and measure draw calls or frame timing with the full globe and one animated 150-bin warehouse.
4. Send one Warehouse 1 simulator reading and check its known copy retains the expected mapping, weight offset and provenance. Leave the site running and report the URL, observed performance and any remaining limits.
