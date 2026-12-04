"""Onboarding: ingest plant data, run reasoning & SHACL Gate 1, and explore ontologies."""

from __future__ import annotations

import json
from pathlib import Path
import sys

import pandas as pd
import streamlit as st

_APP_DIR = Path(__file__).resolve().parent.parent
if str(_APP_DIR) not in sys.path:
    sys.path.insert(0, str(_APP_DIR))

import ui  # noqa: E402
from helpers import (  # noqa: E402
    load_aluminium_sample,
    load_dynamic_warehouses_demo,
    load_schema_manager,
    run_full_onboarding_from_bytes,
)
from industrial_twin_engine.ingestors import preview_file_mapping  # noqa: E402
from industrial_twin_engine.ontology.domains import discover_domains  # noqa: E402

ui.page_setup("Onboarding", app_key="onboarding")

ui.page_header(
    "01 · Onboarding",
    "Plant Onboarding & Ontology Studio",
    "Ingest plant inventories, run OWL 2 DL reasoning and SHACL Gate 1, execute 4-pillar business logic "
    "and simulation, or inspect the underlying ontology schemas.",
)

domains = sorted(discover_domains().keys()) or ["aluminium"]

tab_onboard, tab_explorer = st.tabs(["Plant Onboarding", "Ontology Explorer"])

# ---------------------------------------------------------------------------
# TAB 1: PLANT ONBOARDING PIPELINE
# ---------------------------------------------------------------------------
with tab_onboard:
    if st.session_state.get("onboard_flash"):
        st.toast(st.session_state.pop("onboard_flash"))

    source_mode = st.segmented_control(
        "Data source",
        options=["Aluminium sample", "Warehouse generator", "Upload file"],
        default="Warehouse generator",
        selection_mode="single",
    ) or "Warehouse generator"

    with st.expander("Pipeline options", expanded=False):
        c1, c2, c3, c4, c5 = st.columns([1.1, 1.3, 0.9, 0.9, 1.2], vertical_alignment="center")
        reasoner = c1.selectbox("OWL 2 DL reasoner", options=["pellet", "hermit", "both", "none"], index=0)
        sim_steps = c2.slider("Simulation steps", min_value=2, max_value=24, value=8, step=1)
        persist_sql = c3.toggle("Persist to SQL", value=True)
        persist_graph = c4.toggle("Export .ttl graph", value=True)
        keep_existing = c5.toggle(
            "Keep other industries",
            value=False,
            help="Off (default): onboarding replaces the active catalog with only this plant. On: keeps previously onboarded industries alongside it.",
        )

    st.write("")

    if source_mode == "Aluminium sample":
        with st.container(border=True):
            st.markdown("**Aluminium foundry and rolling plant**")
            ui.html(
                '<div class="ite-note">Runs <code>samples/aluminium_foundry/aluminium_plant.xlsx</code> '
                "(45 entities: furnaces, rolling mills, AGC controllers, storage silos, sensors) through "
                "Pellet SWRL reasoning, SHACL Gate 1, 4-pillar business logic, and SQL persistence.</div>"
            )
            st.write("")
            if st.button("Run onboarding pipeline", type="primary", key="onb_run_aluminium"):
                with st.spinner("Ingesting workbook, running reasoner, validating SHACL Gate 1 and persisting"):
                    result = load_aluminium_sample(
                        reasoner=reasoner,
                        sim_steps=sim_steps,
                        persist_sql=persist_sql,
                        persist_graph=persist_graph,
                        replace_all=not keep_existing,
                    )
                    st.session_state["last_onboarding_result"] = result
                    st.session_state["onboard_flash"] = "Aluminium foundry onboarded and synced to catalog"
                st.rerun()

    elif source_mode == "Warehouse generator":
        with st.container(border=True):
            st.markdown("**Dynamic warehouse fleet**")
            ui.html(
                '<div class="ite-note">Generates any N × M layout on the frozen Layer 1 universal core '
                "(<code>ManufacturingUnit</code>, <code>Section</code>, <code>StorageUnit</code>, <code>Sensor</code>, "
                "<code>MQTTEndpoint</code>). Onboarding replaces the active catalog with this fleet across Telemetry & Operations.</div>"
            )
            st.write("")
            g1, g2, g3, g4 = st.columns(4)
            n_wh = g1.number_input("Warehouses", min_value=1, max_value=20, value=4, step=1)
            n_bins = g2.number_input("Bins per warehouse", min_value=1, max_value=12, value=3, step=1)
            cap_kg = g3.number_input("Bin capacity (kg)", min_value=100.0, max_value=50000.0, value=1500.0, step=100.0)
            thresh_pct = g4.slider("Alert threshold (%)", min_value=50, max_value=99, value=85)

            total_bins = int(n_wh) * int(n_bins)
            total_entities = 2 + (int(n_wh) * 2) + (total_bins * 3)
            sql_twins_est = 2 + (int(n_wh) * 2) + (total_bins * 2)
            a_left, a_right = st.columns([2.5, 1], vertical_alignment="center")
            a_left.markdown(
                f'<div class="ite-faint ite-mono">{total_entities} OWL individuals · '
                f'{int(n_wh)} warehouses · {total_bins} bins · {sql_twins_est} SQL twins</div>',
                unsafe_allow_html=True,
            )
            if a_right.button(f"Onboard {int(n_wh)} × {int(n_bins)} fleet", type="primary", width="stretch"):
                with st.spinner(f"Onboarding {int(n_wh)} warehouses × {int(n_bins)} bins"):
                    result = load_dynamic_warehouses_demo(
                        num_warehouses=int(n_wh),
                        bins_per_warehouse=int(n_bins),
                        bin_capacity_kg=float(cap_kg),
                        alert_threshold_pct=float(thresh_pct),
                        reasoner=reasoner,
                        sim_steps=sim_steps,
                        persist_sql=persist_sql,
                        persist_graph=persist_graph,
                        replace_all=not keep_existing,
                    )
                    st.session_state["last_onboarding_result"] = result
                    st.session_state["onboard_flash"] = (
                        f"Onboarded {int(n_wh)} × {int(n_bins)} fleet ({total_bins} bins) — Telemetry & Operations synced"
                    )
                st.rerun()

    else:
        with st.container(border=True):
            u1, u2, u3 = st.columns([1.6, 1.2, 1.2], vertical_alignment="bottom")
            selected_domain = u1.selectbox("Domain schema (Layer 2A)", options=domains, index=0)
            default_cls = u2.text_input("Default OWL class (optional)", value="", placeholder="e.g. StorageUnit")
            auto_map = u3.toggle("Smart column mapping", value=True)
            uploaded = st.file_uploader("Plant inventory file", type=["xlsx", "xlsm", "csv", "json"])

            if uploaded is not None:
                file_bytes = uploaded.getvalue()
                with st.expander("Column mapping preview", expanded=True):
                    try:
                        mgr_preview = load_schema_manager(selected_domain)
                        mapping_preview = preview_file_mapping(file_bytes, mgr_preview, filename=uploaded.name).to_dict()
                        rows = [
                            {
                                "Source column": info.get("source_column"),
                                "Target property": info.get("suggested_target") or "—",
                                "Kind": info.get("target_kind") or "unmapped",
                                "Match": info.get("reason") or "—",
                                "Confidence": round(float(info.get("confidence", 0.0)), 2),
                            }
                            for info in (mapping_preview.get("suggestions") or [])
                        ]
                        if rows:
                            st.dataframe(pd.DataFrame(rows), width="stretch", hide_index=True)
                        else:
                            st.json(mapping_preview)
                    except Exception as exc:
                        st.warning(f"Mapping preview unavailable: {exc}")

                if st.button("Run onboarding pipeline", type="primary", key="onb_run_upload"):
                    with st.spinner(f"Running Stages 3–5 on {uploaded.name}"):
                        try:
                            result = run_full_onboarding_from_bytes(
                                domain=selected_domain,
                                file_bytes=file_bytes,
                                filename=uploaded.name,
                                reasoner=reasoner,
                                sim_steps=sim_steps,
                                auto_map=auto_map,
                                persist_sql=persist_sql,
                                persist_graph=persist_graph,
                                default_class=default_cls.strip() or None,
                                replace_all=not keep_existing,
                            )
                            st.session_state["last_onboarding_result"] = result
                            st.session_state["onboard_flash"] = f"Onboarded {uploaded.name}"
                            st.rerun()
                        except Exception as exc:
                            st.error(f"Pipeline error: {exc}")

    # -----------------------------------------------------------------------
    # PIPELINE RUN RESULTS
    # -----------------------------------------------------------------------
    result = st.session_state.get("last_onboarding_result")
    if result:
        s3 = result["stage3"]
        s4 = result["stage4"]
        s5 = result["stage5"]
        s3_reason = s3.get("reasoning") or {}
        s3_val = s3.get("validation") or {}
        s4_meta = s4.get("metadata") or {}
        s4_sim = s4.get("simulationRun") or {}
        sim_summary = s4_sim.get("summary") or {}

        ui.section("Last pipeline run", f"{result['source_file']} · {result['domain']}")
        ui.steps(
            [
                (
                    "Instantiation",
                    f"{(s3.get('instantiation') or {}).get('created_count', 0)} individuals",
                    "ok" if (s3.get("instantiation") or {}).get("success") else "crit",
                ),
                (
                    f"Reasoner ({s3_reason.get('engine_used') or reasoner})",
                    "consistent" if s3_reason.get("consistent") else "inconsistent",
                    "ok" if s3_reason.get("consistent") else "crit",
                ),
                (
                    "SHACL Gate 1",
                    "conforms" if s3_val.get("conforms") else f"{s3_val.get('violation_count', 0)} violations",
                    "ok" if s3_val.get("conforms") else "crit",
                ),
                (
                    "Business Logic",
                    f"{len(s4.get('twins') or [])} enriched twins",
                    "ok",
                ),
                (
                    "SQL & Graph",
                    f"{(s5.get('sql') or {}).get('twins_upserted', 0)} upserted" if s5.get("sql") else "skipped",
                    "ok" if s5.get("sql") else "warn",
                ),
            ]
        )

        st.write("")
        r_tab1, r_tab2, r_tab3, r_tab4 = st.tabs(
            ["Reasoning & SHACL", "Business Logic & Simulation", "Artifacts & Exports", "JSON-LD"]
        )

        with r_tab1:
            inferred_map = s3_reason.get("inferred_types") or {}
            ui.kpi_strip(
                [
                    {"label": "Records ingested", "value": s3.get("ingested_record_count", 0)},
                    {"label": "Individuals created", "value": (s3.get("instantiation") or {}).get("created_count", 0)},
                    {"label": "Inferred classifications", "value": len(inferred_map), "tone": "info" if inferred_map else None},
                    {"label": "SHACL violations", "value": s3_val.get("violation_count", 0), "tone": "crit" if s3_val.get("violation_count") else "ok"},
                ]
            )
            st.write("")
            if inferred_map:
                inf_rows = [
                    {"Individual": name, "Inferred classes": ", ".join(classes)}
                    for name, classes in sorted(inferred_map.items())
                ]
                st.dataframe(pd.DataFrame(inf_rows), width="stretch", hide_index=True)
            else:
                ui.empty_state("No inferred additions", "All individuals matched their asserted classes without extra OWL/SWRL classifications.")

            for w in s3_reason.get("warnings") or []:
                st.warning(w)
            if not s3_val.get("conforms") and s3_val.get("violations"):
                st.dataframe(pd.DataFrame(s3_val["violations"]), width="stretch", hide_index=True)

        with r_tab2:
            models_exec = s4_meta.get("modelsExecuted", 0)
            model_count = len(models_exec) if isinstance(models_exec, list) else int(models_exec or 0)
            ui.kpi_strip(
                [
                    {"label": "Models executed", "value": model_count},
                    {"label": "Simulation steps", "value": int(sim_summary.get("steps") or 0)},
                    {"label": "Total energy", "value": f"{float(sim_summary.get('totalEnergyKwh') or 0.0):.2f} kWh"},
                    {"label": "Projected alerts", "value": int(sim_summary.get("projectedAlertCount") or 0), "tone": "warn" if sim_summary.get("projectedAlertCount") else None},
                ]
            )

            timeline = s4_sim.get("timeline") or []
            if timeline:
                t_rows = [
                    {
                        "step": int(e.get("step", 0)),
                        "energy": float(e.get("stepEnergyKwh") or 0.0),
                        "utilization": float(e.get("avgStorageUtilizationPercent") or 0.0),
                    }
                    for e in timeline
                ]
                df_tl = pd.DataFrame(t_rows)
                st.write("")
                ch1, ch2 = st.columns(2, gap="medium")
                with ch1:
                    ui.section("Step energy", "kWh per step")
                    ui.line_chart(df_tl, x="step", y="energy", y_title="kWh", temporal=False, height=220)
                with ch2:
                    ui.section("Storage utilization", "fleet average %")
                    ui.line_chart(df_tl, x="step", y="utilization", y_title="%", threshold=85.0, temporal=False, height=220)

            hpc_rows = s4.get("hpcFeatureTable") or []
            if hpc_rows:
                ui.section("Feature table", f"{len(hpc_rows)} rows · HPC / ML ready")
                st.dataframe(pd.DataFrame(hpc_rows), width="stretch", hide_index=True)

        with r_tab3:
            dl1, dl2, dl3 = st.columns(3)
            dl1.download_button(
                "Download enriched JSON-LD",
                data=json.dumps(s4, indent=2).encode("utf-8"),
                file_name=f"{result['domain']}_enriched_twin.jsonld",
                mime="application/ld+json",
                width="stretch",
            )
            ttl_path_str = (s5.get("graph") or {}).get("ttl_path") or (s3.get("artifacts") or {}).get("ttl")
            if ttl_path_str and Path(ttl_path_str).exists():
                dl2.download_button(
                    "Download Turtle (.ttl)",
                    data=Path(ttl_path_str).read_bytes(),
                    file_name=Path(ttl_path_str).name,
                    mime="text/turtle",
                    width="stretch",
                )
            else:
                dl2.button("Turtle unavailable", disabled=True, width="stretch")

            dl3.download_button(
                "Download Ditto payloads",
                data=json.dumps(s4.get("dittoPayloads") or [], indent=2).encode("utf-8"),
                file_name=f"{result['domain']}_ditto_payloads.json",
                mime="application/json",
                width="stretch",
            )

            st.write("")
            c_sql, c_graph, c_ditto = st.columns(3, gap="medium")
            with c_sql:
                ui.section("SQL catalog")
                sql_info = s5.get("sql")
                if sql_info:
                    ui.html(
                        ui.kv(
                            [
                                ("Twins upserted", sql_info.get("twins_upserted")),
                                ("Topology edges", sql_info.get("edges_upserted")),
                                ("Telemetry rows", sql_info.get("telemetry_rows")),
                            ]
                        )
                    )
                else:
                    ui.html('<div class="ite-faint">Persistence skipped.</div>')
            with c_graph:
                ui.section("RDF graph (.ttl)")
                g_info = s5.get("graph")
                if g_info:
                    ui.html(
                        ui.kv(
                            [
                                ("Triples", g_info.get("triples")),
                                ("Size", f"{g_info.get('bytes', 0):,} B"),
                                ("File", Path(g_info["ttl_path"]).name if g_info.get("ttl_path") else "—"),
                            ]
                        )
                    )
                else:
                    ui.html('<div class="ite-faint">Graph export skipped.</div>')
            with c_ditto:
                ui.section("Ditto dry-run")
                plan = (s5.get("ditto_preview") or {}).get("plan") or {}
                ui.html(
                    ui.kv(
                        [
                            ("Namespace", plan.get("namespace")),
                            ("To create", plan.get("create_count", 0)),
                            ("To update", plan.get("update_count", 0)),
                        ]
                    )
                )

        with r_tab4:
            st.json(s4, expanded=False)

# ---------------------------------------------------------------------------
# TAB 2: INTERACTIVE ONTOLOGY EXPLORER
# ---------------------------------------------------------------------------
with tab_explorer:
    e_left, e_right = st.columns([1.4, 2], gap="medium")
    exp_domain = e_left.selectbox(
        "Ontology schema",
        options=["_core"] + domains,
        format_func=lambda d: "Layer 1 Universal Core (v1.0.0)" if d == "_core" else f"Layer 1 Core + Layer 2A ({d})",
    )
    mgr = load_schema_manager(exp_domain)
    discovered = mgr.discover_schema()
    all_class_names = sorted(c["name"] for c in discovered["classes"])
    counts = discovered["summary"]
    selected_class = e_right.selectbox("Class", options=all_class_names, index=0 if all_class_names else None)

    ui.kpi_strip(
        [
            {"label": "OWL classes", "value": counts["class_count"]},
            {"label": "Object properties", "value": counts["object_property_count"]},
            {"label": "Data properties", "value": counts["data_property_count"]},
            {"label": "SWRL rules", "value": counts["swrl_rule_count"]},
        ]
    )

    if selected_class:
        profile = mgr.discover_class_profile(selected_class)
        cls_info = profile["class"]
        ui.section(cls_info["name"], cls_info["iri"])
        if cls_info.get("comment"):
            ui.html(f'<div class="ite-note">{ui.esc(cls_info["comment"])}</div>')
            st.write("")

        s1, s2 = st.columns(2, gap="medium")
        with s1:
            ui.html(
                ui.kv(
                    [
                        ("Parents", ", ".join(cls_info.get("parents") or []) or "owl:Thing"),
                        ("Ancestors", ", ".join(profile.get("ancestors") or [])),
                        ("Subclasses", ", ".join(cls_info.get("children") or [])),
                        ("Disjoint with", ", ".join(profile.get("disjoint_with") or [])),
                    ]
                )
            )
        with s2:
            restrictions = profile.get("restrictions") or []
            if restrictions:
                st.dataframe(pd.DataFrame(restrictions), width="stretch", hide_index=True)
            else:
                ui.empty_state("No class restrictions", "This class inherits its structural constraints from parent classes.")

        p1, p2 = st.columns(2, gap="medium")
        with p1:
            dp = profile.get("data_properties") or []
            ui.section("Data properties", f"{len(dp)} applicable")
            if dp:
                df_dp = pd.DataFrame(
                    [
                        {
                            "Property": p.get("name"),
                            "Range": ", ".join(p.get("range") or []) or "—",
                            "Domain": ", ".join(p.get("domain") or []) or "—",
                            "Description": p.get("comment") or p.get("label") or "",
                        }
                        for p in dp
                    ]
                )
                st.dataframe(df_dp, width="stretch", hide_index=True)
            else:
                ui.html('<div class="ite-faint">None</div>')
        with p2:
            op = profile.get("object_properties") or []
            ui.section("Object properties", f"{len(op)} applicable")
            if op:
                df_op = pd.DataFrame(
                    [
                        {
                            "Property": p.get("name"),
                            "Range": ", ".join(p.get("range") or []) or "—",
                            "Inverse": p.get("inverse_of") or "—",
                            "Description": p.get("comment") or p.get("label") or "",
                        }
                        for p in op
                    ]
                )
                st.dataframe(df_op, width="stretch", hide_index=True)
            else:
                ui.html('<div class="ite-faint">None</div>')

    if discovered.get("rules"):
        ui.section("SWRL reasoning rules", f"{len(discovered['rules'])} active")
        st.dataframe(pd.DataFrame(discovered["rules"]), width="stretch", hide_index=True)
