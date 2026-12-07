---
name: Aluminium foundry simulator
description: A glassmorphic geographic sandbox for scrap-only foundry network scenarios.
colors:
  primary: "#225ADC"
  text: "#132D56"
  secondary-text: "#3A5375"
  surface: "rgba(232,241,255,.90)"
  canvas: "#DCE8F9"
  foundry: "#225ADC"
  scrapyard: "#B0752E"
  aluminium-cluster: "#315D8D"
  vehicle-context: "#666376"
  nonferrous-network: "#6A7544"
  urban-sample: "#7754A2"
rounded:
  panel: "21px"
spacing:
  compact: "8px"
  normal: "16px"
  panel: "20px"
---

## Overview

The basemap uses local NASA satellite tiles, India/state boundaries, major roads and GeoNames place labels on a MapLibre globe. A flat vector fallback supports browsers without WebGL 2. The experience opens on an India geography canvas without source markers. Completion of a simulation reveals published activity anchors and their legend with a coordinated fade. Visitors place two types of scenario sites: scrap-only aluminium foundries and scrapyards. A clean optional schematic view turns off the basemap while preserving the same logical grid and network.

## Colour and shape

Use the system sans-serif stack, navy text and blue controls. The navy toolbar shares its palette with ALUMINA. Facilities use rounded blue foundry pins and ochre scrapyard pins. Evidence remains distinct from user-created nodes: round blue aluminium-cluster markers, diamond grey vehicle-scrapping markers, small olive non-ferrous markers, dashed state boundaries and purple urban-study markers. Marker size never encodes scrap volume. Labels and source periods supplement colour.

## Layout

The map fills the viewport. A glass top bar uses authored SVG icon buttons with tooltips and accessible names for Assumptions, Geography and recovered-site review. Evidence and Reports icon controls appear after simulation completion. A compact left rail shows the foundry count out of 50 and an unlimited scrapyard counter, two placement buttons and Fit India. After completion, an evidence legend explains marker categories and opens a locality search. A contextual right inspector edits a node or edge. The daily run dock stays in a lower corner; playback occupies that corner until results are opened.

Panels scroll internally and use a sticky close/header control. Narrow screens reduce the tool rail and move the legend above the bottom run dock. Fields remain visibly labelled and stack to one column on phones. Evidence popup text remains an equivalent to map marks.

## Material and motion

Use translucent, saturated glass with a fine bright edge, 26px background blur and a soft downward shadow. Keep underlying labels readable. Buttons, panels, markers and drag previews use short positional transitions; marker settlement starts around 210ms. Use requestAnimationFrame for pointer previews and avoid rerunning Streamlit while the pointer moves. A 600ms opacity reveal of the evidence pane is followed by the legend and Evidence/Reports controls; input edits or reruns reset the reveal. Respect reduced-motion settings.

No bundled Apple assets, SF Symbols or proprietary typeface are used. SVG strokes are authored for this project. Keep focus rings, keyboard placement/connection alternatives, touch pointer support and contrast over satellite/topographic imagery.

## Behaviours

- Tool pickup produces a labelled floating ghost and legal snapped-cell preview.
- Grid snapping is stable across map zoom and pan; the grid stays invisible outside a drag preview.
- Compatible scrapyard and foundry ports show a connection preview and commit only on a valid drop or explicit inspector action.
- Invalid occupied/out-of-country positions restore the prior node position with a short message.
- A deterministic backend ledger controls simulation playback; skip, pause and replay cannot change costs.
- Dense scenes aggregate visually at low zoom without adding a node-count cap.

## Evidence and language

The public map context is not a heatmap of city waste. Visible anchors show where sources document recycling or related activity; they do not quantify supply. Urban marker labels call out sample studies. Industrial heat uses only the selected, reported site-generation rows. Distinguish source reporting period, review date, scope and quantity units; no data means unknown.
