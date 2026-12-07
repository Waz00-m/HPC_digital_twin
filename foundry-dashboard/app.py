"""Map-first experience-centre simulator. Run: python -m streamlit run app.py."""
from __future__ import annotations

from dataclasses import asdict
import json
from pathlib import Path
import streamlit as st

from model import load_catalogue, select_records
from scrap_context import load_scrap_context
from scene import FACILITY_PROFILES, DEFAULT_ASSUMPTIONS
from simulation import simulate_network

ROOT = Path(__file__).resolve().parent


def world_data():
    catalogue, records = load_catalogue(ROOT / "data/published-records.json")
    boundary = json.loads((ROOT / "data/india.geojson").read_text(encoding="utf-8"))
    states = json.loads((ROOT / "data/india-states.geojson").read_text(encoding="utf-8"))
    latest = select_records(records)
    urban = json.loads((ROOT / "data/urban-waste-evidence.json").read_text(encoding="utf-8"))
    geography = ROOT / "static/geography"
    atlas = dict(roads=json.loads((geography / "roads.geojson").read_text(encoding="utf-8")),
                 places=json.loads((geography / "places.json").read_text(encoding="utf-8")))
    return dict(boundary=boundary, states=states, atlas=atlas, waste=[asdict(r) for r in latest],
                catalogue=catalogue, scrap_context=load_scrap_context(ROOT / "data/scrap-context.json"),
                urban=urban["records"],
                profiles=FACILITY_PROFILES, assumptions=DEFAULT_ASSUMPTIONS)


def calculate():
    request = st.session_state.get("foundry_world", {}).get("request")
    if not request:
        return
    st.session_state.pop("run_error", None)
    try:
        data = world_data()
        result = simulate_network(request["scenario"])
        st.session_state["last_run"] = dict(id=request["id"], result=result)
    except (ValueError, KeyError, TypeError) as error:
        st.session_state["run_error"] = f"Check the scenario: {error}"


def main():
    st.set_page_config(page_title="Aluminium foundry · India simulator", page_icon="🇮🇳",
                       layout="wide", initial_sidebar_state="collapsed")
    if st.query_params.get("view") == "evidence":
        from scrap_evidence import main as evidence_main
        evidence_main()
        return
    st.html("""<style>
      [data-testid="stHeader"], [data-testid="stSidebarCollapsedControl"] {display:none}
      [data-testid="stMainBlockContainer"] {padding:0;max-width:none}
      [data-testid="stVerticalBlock"] {gap:0}
      [data-testid="stElementContainer"] {margin:0}
      .stApp {background:#dce8f9}
    </style>""")
    try:
        data = world_data()
        data["run"] = st.session_state.get("last_run")
        data["error"] = st.session_state.pop("run_error", None)
        ui = ROOT / "ui"
        world = st.components.v2.component(
            "foundry_map_world",
            html=(ui / "world.html").read_text(encoding="utf-8"),
            css=(ui / "dist/world.css").read_text(encoding="utf-8"),
            js=(ui / "dist/world.js").read_text(encoding="utf-8"),
        )
        world(data=data, key="foundry_world", on_request_change=calculate, height="content")
    except (OSError, ValueError, KeyError) as error:
        st.error(f"The simulator could not load: {error}")
        st.info("Restore the bundled data and ui/dist assets. To rebuild the UI: cd ui; npm ci; npm run build.")


if __name__ == "__main__":
    main()
