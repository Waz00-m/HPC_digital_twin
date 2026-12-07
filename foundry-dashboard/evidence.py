"""Run with: python -m streamlit run app.py"""
from __future__ import annotations

import json
from pathlib import Path
from datetime import datetime
from zoneinfo import ZoneInfo

import pandas as pd
import streamlit as st

from map_view import inside_india, make_deck
from model import MATERIAL_LABELS, comparable_total, load_catalogue, select_records, transport_estimate
from sources import check_sources
from bauxite import PLANT_ROUTES, MineSite, load_bauxite, route_sources, state_features


ROOT = Path(__file__).resolve().parent
# These are candidate locations only; they never create waste-source records.
PRESETS = {"Nagpur": (21.1458, 79.0882), "Bengaluru": (12.9716, 77.5946),
           "Indore": (22.7196, 75.8577), "Sambalpur": (21.4669, 83.9812),
           "Ahmedabad": (23.0225, 72.5714), "Chennai": (13.0827, 80.2707)}


def load_data():
    catalogue, records = load_catalogue(ROOT / "data" / "published-records.json")
    boundary = json.loads((ROOT / "data" / "india.geojson").read_text(encoding="utf-8"))
    bauxite, mine_sites = load_bauxite(ROOT / "data" / "bauxite-regions.json")
    states_boundary = json.loads((ROOT / "data" / "india-states.geojson").read_text(encoding="utf-8"))
    return catalogue, records, boundary, bauxite, mine_sites, states_boundary


def table_for(records):
    return pd.DataFrame([{
        "Facility": r.facility, "Locality": r.locality, "District": r.district, "State": r.state,
        "Material": r.material_detail, "Financial year": r.financial_year,
        "Reported generation (t)": r.quantity_tonnes, "Coordinate precision": r.coordinate_precision,
        "Source PDF": f"{r.source['url']}#page={r.source['page']}", "PDF page": r.source["page"],
    } for r in records])


def clear_catalogue_filters():
    st.session_state.pop("states", None)
    st.session_state.pop("search", None)
    st.session_state["material"] = "aluminium_dross"
    st.session_state["period"] = "Latest verified per site"


def return_to_simulator():
    st.query_params.clear()


def main():
    st.button("Return to simulator", on_click=return_to_simulator, width="content")
    try:
        catalogue, all_records, boundary, bauxite, all_mine_sites, states_boundary = load_data()
    except (OSError, ValueError, TypeError, KeyError) as error:
        st.error(f"The source catalogue could not be loaded: {error}")
        st.info("Restore the JSON catalogues and India boundary files in data/, then restart the app.")
        st.stop()

    st.title("Published resource evidence")
    st.write("Explore aluminium waste and bauxite resources across India, then test a plant location.")
    st.write("Source-backed published reports · reporting years shown separately · not a live generation feed")

    with st.sidebar:
        st.header("Plant configuration")
        plant_route = st.selectbox("Plant route", list(PLANT_ROUTES), key="plant_route")
        capabilities = PLANT_ROUTES[plant_route]
        if "ore" in capabilities:
            st.write("Ore route: bauxite mining → alumina refining → aluminium smelting → casting. Primary processing needs a refinery and smelter; bauxite is not direct foundry-furnace feed.")
        if "scrap" in capabilities:
            st.write("Scrap route: sorting and preparation → remelting → casting. Dross needs suitable recovery processing; its reported mass is not all recoverable metal.")
        options = ["Both", "Aluminium waste", "Bauxite mines"] if len(capabilities) == 2 else ["Aluminium waste"] if "scrap" in capabilities else ["Bauxite mines"]
        resource_layer = st.selectbox("Resource layer", options, key="resource_layer")
        show_waste = resource_layer in ("Both", "Aluminium waste")
        show_mines = resource_layer in ("Both", "Bauxite mines")
        st.header("Published resource data")
        materials = sorted({r.material for r in all_records})
        material = st.selectbox("Waste material stream", materials, format_func=MATERIAL_LABELS.get, key="material", disabled=not show_waste)
        years = sorted({r.financial_year for r in all_records if r.material == material}, reverse=True)
        period = st.selectbox("Waste reporting period", ["Latest verified per site", *years], key="period", disabled=not show_waste)
        if show_mines:
            st.write(f"Bauxite: FY {bauxite['financial_year']} (provisional), IBM {bauxite['publication_label']}. Counts are reporting mines, not a claim that every mine is producing today.")
        state_options = sorted(({r.state for r in all_records if r.material == material} if show_waste else set()) | ({r['state'] for r in bauxite['states']} if show_mines else set()))
        states = st.multiselect("States", state_options, placeholder="All states with records", key="states")
        search = st.text_input("Find a waste locality or facility", placeholder="For example, Bargawan", key="search", disabled=not show_waste)
        st.write(f"Catalogue reviewed: {catalogue['reviewed_on']}. Each point retains its own financial year.")
        st.button("Clear filters", width="stretch", on_click=clear_catalogue_filters)
        with st.expander("Data coverage"):
            st.write(catalogue["coverage_note"])
            st.write("A grey or empty location means no verified record in this catalogue. It does not mean zero waste.")
            st.write("City-wide beverage-can and end-of-life vehicle aluminium quantities are not represented by these plant reports.")
            st.write("Bauxite totals retain the geographic level published by IBM. State totals are never plotted as invented mine locations. Named mine markers form a separate, incomplete reference subset.")
        st.divider()
        st.subheader("Source checks")
        st.write("Check whether the reviewed PDFs still match their published copies. This does not change the reporting year or invent newer observations.")
        if st.button("Check published sources", width="stretch", key="check_sources"):
            with st.spinner("Checking published PDFs…"):
                st.session_state.source_checks = check_sources(all_records, extra_sources=[bauxite["source"]])
        if "source_checks" in st.session_state:
            checks = st.session_state.source_checks
            matched = sum(item["status"] == "Matches reviewed PDF" for item in checks)
            st.write(f"{matched} of {len(checks)} PDFs match the reviewed copies.")
            if checks:
                checked = datetime.fromisoformat(checks[0]["checked_at_utc"]).astimezone(ZoneInfo("Asia/Kolkata"))
                st.write(f"Checked {checked:%d %b %Y, %H:%M} IST")
            with st.expander("Source-check details"):
                for item in checks:
                    st.write(f"**{item['status']}**")
                    st.write(item["url"])

    records = select_records(all_records, period=period, materials=[material], states=states, search=search) if show_waste else ()
    mine_sites = tuple(site for site in all_mine_sites if not states or site.state in states) if show_mines else ()
    transport_sources = route_sources(plant_route, records, mine_sites)
    map_column, site_column = st.columns([2.4, 1.2], gap="large")
    with site_column:
        st.header("Place your plant")
        preset = st.selectbox("Candidate location", [*PRESETS, "Custom coordinates"], key="foundry")
        if preset == "Custom coordinates":
            foundry_lat = st.number_input("Foundry latitude", min_value=6.0, max_value=38.0, value=21.1458, step=0.01, format="%.4f")
            foundry_lon = st.number_input("Foundry longitude", min_value=68.0, max_value=98.0, value=79.0882, step=0.01, format="%.4f")
        else:
            foundry_lat, foundry_lon = PRESETS[preset]
        location_valid = inside_india(boundary, foundry_lat, foundry_lon)
        if not location_valid:
            st.error("This point is outside the India outline. Adjust the coordinates to place the foundry on land within the map.")
        st.write("Candidate presets use approximate locality centres. They are siting choices, not additional waste sources.")
        source_id = st.selectbox("Compare transport from", [r.id for r in transport_sources],
                                  format_func=lambda key: next(r.display_name for r in transport_sources if r.id == key),
                                  disabled=not transport_sources, key="source_id", placeholder="No matching source")
        selected = next((r for r in transport_sources if r.id == source_id), None)
        shipment = st.number_input("Hypothetical shipment (tonnes)", min_value=1.0, max_value=10000.0, value=100.0, step=10.0, key="shipment")
        with st.expander("Transport assumptions"):
            rate = st.number_input("Haulage rate (₹ / tonne-km)", min_value=0.0, max_value=100.0, value=4.0, step=0.5, key="rate")
            distance_factor = st.slider("Distance adjustment", 1.0, 2.0, 1.25, 0.05, key="distance_factor")
            collection = st.number_input("Collection / loading (₹ / tonne)", min_value=0.0, max_value=10000.0, value=500.0, step=50.0, key="collection")
            st.write("Illustrative inputs, not freight quotes. Modelled distance = straight-line distance × adjustment. Connection lines are not road routes.")
        if selected and location_valid:
            estimate = transport_estimate(selected, foundry_lat, foundry_lon, shipment, rate, distance_factor, collection)
            st.metric("Illustrative shipment cost", f"₹{estimate['total_rupees']:,.0f}")
            st.write(f"**{estimate['modelled_distance_km']:,.0f} km** modelled distance · **₹{estimate['per_tonne_rupees']:,.0f}/t**")
            st.write(f"Haulage ₹{estimate['haulage_rupees']:,.0f} + collection/handling ₹{estimate['collection_rupees']:,.0f}.")
            st.write("Historical generation is not available stock. This calculation assumes a hypothetical shipment; it does not establish supply, recovery yield or foundry suitability.")
            st.write(selected.availability_note)
        elif not transport_sources:
            st.info("Clear a filter to select a published source for the transport comparison.")

    with map_column:
        st.header("India resource map")
        view_control, mine_control = st.columns([1.2, 1.8], gap="small")
        view = view_control.selectbox("Waste map view", ["Heatmap", "Source sites"], key="view", disabled=not show_waste)
        mine_metric = mine_control.selectbox("Bauxite state shading", ["Reporting mine count", "Bauxite production (tonnes)"], key="mine_metric", disabled=not show_mines) if show_mines else "Reporting mine count"
        labels_control, connection_control = st.columns(2, gap="small")
        show_labels = labels_control.toggle("Industrial locality labels", value=False, disabled=not show_waste)
        show_connection = connection_control.toggle("Transport connection", value=True)
        foundry = {"position": [foundry_lon, foundry_lat], "label": "Your foundry",
                   "tooltip": f"Hypothetical foundry\n{preset}\n{foundry_lat:.4f}, {foundry_lon:.4f}"} if location_valid else None
        regions = state_features(states_boundary, bauxite, metric="reporting_mines" if mine_metric == "Reporting mine count" else "production_tonnes", selected_states=states) if show_mines else None
        deck = make_deck(boundary, records, view=view, foundry=foundry, selected_id=source_id,
                         show_labels=show_labels, show_connection=show_connection, bauxite_regions=regions, mine_sites=mine_sites)
        st.pydeck_chart(deck, height=570, key="india_map", alt="India map with published aluminium waste sources, state-level bauxite reporting counts and a hypothetical plant. Equivalent factual records are in the tables below; unreported areas are unknown.")
        if records:
            periods = ", ".join(sorted({r.financial_year for r in records}, reverse=True))
            st.write(f"{len({r.facility_id for r in records})} reported facilities · {len({r.state for r in records})} states · FY {periods}. Teal: published sources. Orange: selected source. Blue: hypothetical foundry.")
            if view == "Heatmap":
                st.write("Heat shows the relative intensity of reported annual tonnes around source points. Smoothing is a display effect, not measured waste between sites or a nationwide surface. Hover a point for its exact value.")
            if all(r.quantity_tonnes == 0 for r in records):
                st.info("All selected records report zero generation; their locations remain visible.")
        elif show_waste:
            st.info("No published records match these filters. The India outline remains visible; clear filters or choose another reporting period.")
        if show_mines:
            st.write(f"Ochre state shading: {mine_metric.lower()}, FY {bauxite['financial_year']} (provisional). Grey states are not listed in this table or are outside the filter. Brown points: {len(mine_sites)} named mine reference(s), not a complete mine-location inventory.")
        st.write("Basemap © CARTO and © OpenStreetMap contributors. Boundary: geoBoundaries / DataMeet India / Election Commission of India · CC BY 2.5 IN. Waste locality references: © OpenStreetMap contributors, ODbL. Map points may be approximate.")

    st.divider()
    st.header("Urban waste studies")
    urban = json.loads((ROOT / "data" / "urban-waste-evidence.json").read_text(encoding="utf-8"))
    st.write("Cities generate waste, but these studies do not provide city-wide aluminium tonnes. Their points appear in a separate evidence layer on the simulator map.")
    for row in urban["records"]:
        with st.expander(f"{row['place']} · {row['published']}"):
            st.write(row["finding"])
            st.write(row["scope"])
            st.write(row["availability"])
            st.link_button("Open study", row["source_url"])
    st.header("Published records and evidence")
    total = comparable_total(records)
    if total is not None:
        st.write(f"**{total:,.3f} tonnes** reported by these selected facilities in FY {records[0].financial_year}. This is a catalogue subtotal, not an India-wide total; stream definitions vary by source.")
    elif records:
        st.write("Different reporting years are visible. No combined annual total is shown across those years.")
    if records:
        st.write("**Aluminium waste generation**")
        st.dataframe(table_for(records), hide_index=True, width="stretch", height=min(420, 70 + len(records) * 35),
                     column_config={"Reported generation (t)": st.column_config.NumberColumn(format="%.3f t"),
                                    "Source PDF": st.column_config.LinkColumn("Source PDF", display_text="Open report")})
        st.download_button("Download these source records (JSON)",
                           data=json.dumps({"catalogue_reviewed_on": catalogue["reviewed_on"],
                                            "coverage_note": catalogue["coverage_note"],
                                            "records": [r.__dict__ for r in records]}, indent=2),
                           file_name="published-aluminium-waste-records.json", mime="application/json")
    if show_mines:
        st.write(f"**Bauxite reporting mines — FY {bauxite['financial_year']} (provisional)**")
        rows = [row for row in bauxite['states'] if not states or row['state'] in states]
        st.dataframe(pd.DataFrame([{"State": row['state'], "Reporting mines": row['reporting_mines'],
                                    "Associated mines (separate)": row.get('associated_mines', 0),
                                    "Bauxite production (t)": row['production_tonnes']} for row in rows]),
                     hide_index=True, width="stretch")
        st.write(bauxite['count_definition'])
        st.link_button("Open IBM source table", f"{bauxite['source']['url']}#page={bauxite['source']['page']}")
        with st.expander("District-level bauxite evidence"):
            districts = [row for row in bauxite.get('districts', []) if not states or row['state'] in states]
            st.dataframe(pd.DataFrame(districts), hide_index=True, width="stretch")
            st.write("District figures are published evidence, not invented map points. The map shades their state totals.")
    if selected and not isinstance(selected, MineSite):
        with st.expander("Evidence for the selected source", expanded=False):
            st.write(f"**{selected.facility} — {selected.locality}, {selected.state}**")
            st.write(f"{selected.material_detail}: **{selected.quantity_tonnes:,.3f} tonnes generated in FY {selected.financial_year}**.")
            st.write(f"Source: {selected.source['title']}, PDF page {selected.source['page']}, {selected.source['table']}.")
            st.write(selected.availability_note)
            st.write(f"Source notes: {selected.source.get('notes', 'No additional source notes.')}")
            st.write(f"Location precision: {selected.coordinate_precision}. The reported mass is the waste stream, not a measurement of its recoverable aluminium content.")
            st.link_button("Open the published source", f"{selected.source['url']}#page={selected.source['page']}")
            st.link_button("Location reference", selected.coordinate_source_url)
    elif selected:
        with st.expander("Evidence for the selected mine"):
            st.write(f"**{selected.facility} — {selected.district}, {selected.state}**")
            st.write(selected.availability_note)
            st.write(selected.coordinate_precision)
            st.link_button("Published mine reference", selected.source['url'])
            st.link_button("Published coordinate reference", selected.coordinate_source_url)

    with st.expander("How to read this first version"):
        st.write("The factual layer contains only aluminium-specific annual generation rows checked against primary published environmental statements. Dross and process scrap remain separate. Red mud, fly ash, total industrial waste, permitted capacity, disposal and current stock are not substituted for generation.")
        st.write("Coverage is incomplete and concentrated in publicly reporting industrial facilities. Household cans, vehicles, informal collection and unreported sites remain unknown. A source publishing a report recently does not make its annual quantity a real-time sensor reading.")
        st.write("Transport is a user-controlled scenario based on approximate point locations, a straight-line distance adjustment, a shipment mass and assumed rates. The map does not establish market availability, aluminium recovery or permission to process a particular waste stream.")
        st.write("The simulator has editable illustrative staffing, skilled-worker wages, energy and overhead costs. This evidence browser's transport comparison remains a separate scenario. Regional labour availability and site suitability have no verified scores assigned.")
        st.write("Ore-based, scrap-based and integrated route choices control which resource sources enter this scenario. Ore processing requires bauxite-to-alumina refining and alumina-to-aluminium smelting before casting; this dashboard does not model those production stages or assume an ordinary foundry can process ore.")
        st.link_button("Primary and secondary aluminium routes", "https://www.aluminum.org/aluminum-production-and-processing")
        st.link_button("Official recycling portal", "https://nfmrecycling.jnarddc.gov.in/")


if __name__ == "__main__":
    main()
