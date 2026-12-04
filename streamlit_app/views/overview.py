"""Overview: system status, workflow, and quick-start plants."""

from __future__ import annotations

from pathlib import Path
import sys

import streamlit as st

_APP_DIR = Path(__file__).resolve().parent.parent
if str(_APP_DIR) not in sys.path:
    sys.path.insert(0, str(_APP_DIR))

import ui  # noqa: E402
from helpers import (  # noqa: E402
    get_system_preflight,
    load_aluminium_sample,
    load_dynamic_warehouses_demo,
)

ui.page_setup("Overview", app_key="overview")

preflight = get_system_preflight()
summary = preflight["overview"]["summary"]

ui.page_header(
    "Overview",
    "Industrial Twin Engine",
    "Build ontology-backed digital twins from plant data, stream telemetry through runtime validation, "
    "and monitor the fleet from one place.",
)

ui.kpi_strip(
    [
        {"label": "Digital twins", "value": summary["total_twins"], "sub": ", ".join(summary["industries"]) or "nothing onboarded"},
        {"label": "Critical / high", "value": f"{summary['critical_count']} / {summary['high_count']}"},
        {"label": "Active alerts", "value": summary["active_alert_count"], "tone": "crit" if summary["active_alert_count"] else None},
        {"label": "Avg maturity", "value": f"{summary['avg_maturity_score']:.0f}", "sub": "out of 100"},
        {"label": "Topology edges", "value": summary["edge_count"]},
    ]
)

ui.section("Workflow")
workflow = [
    (
        "01",
        "Onboard",
        "Load a plant inventory (Excel, CSV, JSON). It is reasoned with Pellet or HermiT, checked against SHACL "
        "shapes, enriched with business logic, and written to the catalog.",
        "onboarding",
        "Open onboarding",
    ),
    (
        "02",
        "Stream",
        "Send readings for any onboarded asset. Each reading passes runtime validation before it is stored, "
        "so corrupt values never reach the catalog.",
        "telemetry",
        "Open telemetry",
    ),
    (
        "03",
        "Operate",
        "Watch fleet state, alerts and history update live. Inspect topology, sync to Eclipse Ditto, export "
        "snapshots and query the knowledge graph.",
        "operations",
        "Open operations",
    ),
]
for col, (num, title, desc, app_key, link_label) in zip(st.columns(3, gap="medium"), workflow):
    with col:
        ui.html(
            f'<div class="ite-card"><div class="ite-card-n">{num}</div>'
            f'<div class="ite-card-t">{ui.esc(title)}</div><div class="ite-card-d">{ui.esc(desc)}</div></div>'
        )
        ui.nav_link(app_key, link_label)

ui.section("Quick start", "replaces the active catalog with the selected plant")
left, right = st.columns(2, gap="medium")

with left:
    with st.container(border=True):
        st.markdown("**Aluminium foundry and rolling mill**")
        ui.html(
            '<div class="ite-note">45 entities: remelt and holding furnaces, hot and cold mills, AGC controllers, '
            "ingot storage and sensors. Uses the aluminium domain schema and its SWRL rules.</div>"
        )
        st.write("")
        if st.button("Load sample plant", type="primary", key="home_load_aluminium"):
            with st.spinner("Running ingestion, reasoning, validation and business logic"):
                res = load_aluminium_sample(reasoner="pellet", sim_steps=8, replace_all=True)
                st.session_state["last_onboarding_result"] = res
            st.toast(f"Loaded {res['stage5']['sql']['twins_upserted']} digital twins")
            st.rerun()

with right:
    with st.container(border=True):
        st.markdown("**Warehouse fleet generator**")
        ui.html(
            '<div class="ite-note">Any number of warehouses and bins on the universal core ontology alone — '
            "no schema or code changes.</div>"
        )
        c1, c2, c3 = st.columns([1, 1, 1.2], vertical_alignment="bottom")
        n_wh = c1.number_input("Warehouses", min_value=1, max_value=15, value=5, step=1, key="home_n_wh")
        n_bins = c2.number_input("Bins each", min_value=1, max_value=10, value=2, step=1, key="home_n_bins")
        if c3.button("Generate fleet", key="home_generate", width="stretch"):
            with st.spinner(f"Onboarding {int(n_wh)} × {int(n_bins)} fleet"):
                res = load_dynamic_warehouses_demo(
                    num_warehouses=int(n_wh),
                    bins_per_warehouse=int(n_bins),
                    reasoner="pellet",
                    sim_steps=6,
                    replace_all=True,
                )
                st.session_state["last_onboarding_result"] = res
            st.toast(f"Onboarded {int(n_wh) * int(n_bins)} bins across {int(n_wh)} warehouses")
            st.rerun()

ui.section("System")
domains = preflight["domains"]
domain_names = ", ".join(d.get("name", "?") for d in domains) or "core only"
java_state = preflight["java_version"] or ("available" if preflight["java_available"] else "not found — reasoning disabled")
ui.html(
    ui.kv(
        [
            ("Core ontology", "v1.0.0 · locked" if preflight["core_ontology_exists"] else "missing"),
            ("Reasoner runtime", java_state),
            ("Domain schemas", domain_names),
            ("Pipeline runs", summary["run_count"]),
        ]
    )
)
