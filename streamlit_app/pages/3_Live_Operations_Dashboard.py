"""Operations: live fleet monitoring, twin inspector, topology graph, Ditto sync & SPARQL."""

from __future__ import annotations

from datetime import datetime
import json
from pathlib import Path
import sys
from typing import Any

import pandas as pd
import streamlit as st

_APP_DIR = Path(__file__).resolve().parent.parent
if str(_APP_DIR) not in sys.path:
    sys.path.insert(0, str(_APP_DIR))

import ui  # noqa: E402
from helpers import (  # noqa: E402
    build_ditto_payloads_from_sql,
    compute_dashboard_overview,
    find_latest_enriched_ttl,
    get_sql_connector,
    summarize_onboarded_sources,
)
from industrial_twin_engine.config import INSTANCES_ONTOLOGY_DIR  # noqa: E402
from industrial_twin_engine.connectors import (  # noqa: E402
    DittoConnector,
    GraphStoreConnector,
    build_ditto_mqtt_connection_config,
    push_ditto_mqtt_connection,
)
from industrial_twin_engine.ontology.rdf_bridge import RDFBridge  # noqa: E402

ui.page_setup("Operations", app_key="operations")

ui.page_header(
    "03 · Operations",
    "Live Operations Dashboard",
    "Real-time fleet state backed by the SQL catalog, live time-series history, semantic plant topology, "
    "Eclipse Ditto synchronization, snapshot exports, and SPARQL.",
)

sql_store = get_sql_connector()
catalog_state = sql_store.get_catalog_state()
prev_ops_state = st.session_state.get("_ops_catalog_state")
if prev_ops_state is not None and prev_ops_state != catalog_state:
    for key in ("ops_industry", "ops_unit", "ops_category", "ops_tier"):
        st.session_state.pop(key, None)
st.session_state["_ops_catalog_state"] = catalog_state

full_overview = compute_dashboard_overview(sql_store)

REFRESH_OPTIONS = ["Every 10s", "Every 5s", "Every 3s", "Every 30s", "Paused"]
REFRESH_SECONDS_MAP = {
    "Every 3s": 3,
    "Every 5s": 5,
    "Every 10s": 10,
    "Every 30s": 30,
    "Paused": None,
}

if not full_overview["twins"]:
    e1, e2, e3 = st.columns([3.8, 1.1, 0.8], vertical_alignment="bottom")
    empty_refresh = e2.selectbox("Auto-refresh", options=REFRESH_OPTIONS, index=0, key="ops_auto_refresh")
    if e3.button("Refresh", width="stretch", key="ops_refresh"):
        st.rerun()

    @st.fragment(run_every=REFRESH_SECONDS_MAP[empty_refresh])
    def _watch_empty_ops_catalog() -> None:
        live_state = get_sql_connector().get_catalog_state()
        if live_state != st.session_state.get("_ops_catalog_state"):
            st.session_state["_ops_catalog_state"] = live_state
            st.rerun(scope="app")
        sync_pill = ui.pill(f"Live · {empty_refresh.lower()}", "ok") if REFRESH_SECONDS_MAP[empty_refresh] else ui.pill("Paused", "warn")
        ui.html(
            f'<div class="ite-live">{sync_pill}'
            f'<span class="ite-faint ite-mono">last poll {datetime.now().strftime("%H:%M:%S")}</span></div>'
        )

    _watch_empty_ops_catalog()
    ui.empty_state("No digital twins in catalog", "Onboard a plant in Onboarding — Operations syncs automatically or click Refresh.")
    ui.nav_link("onboarding", "Open onboarding")
    st.stop()

def _build_unit_options(twins_in: list[dict[str, Any]]) -> tuple[list[str], dict[str, tuple[str, str]]]:
    """Build sorted display-name options for ManufacturingUnit / Warehouse twins."""
    candidates = [t for t in twins_in if t.get("primary_category") == "ManufacturingUnit"]
    candidates.sort(key=lambda t: (str(t.get("industry") or ""), str(t.get("display_name") or t.get("entity_name") or "")))
    name_counts: dict[str, int] = {}
    for c in candidates:
        lbl = str(c.get("display_name") or c.get("entity_name") or c.get("thing_id"))
        name_counts[lbl] = name_counts.get(lbl, 0) + 1

    options = ["All"]
    key_map: dict[str, tuple[str, str]] = {}
    for c in candidates:
        base_lbl = str(c.get("display_name") or c.get("entity_name") or c.get("thing_id"))
        ind = str(c.get("industry") or "")
        entity_name = str(c.get("entity_name") or "")
        label = f"{base_lbl} ({ind})" if name_counts[base_lbl] > 1 and ind else base_lbl
        if label not in key_map:
            options.append(label)
            key_map[label] = (ind, entity_name)
    return options, key_map


def _matches_unit(twin: dict[str, Any], target: tuple[str, str]) -> bool:
    t_ind, t_entity = target
    if twin.get("industry") != t_ind:
        return False
    path = twin.get("hierarchy_path") or []
    return (
        t_entity in path
        or twin.get("direct_parent") == t_entity
        or twin.get("entity_name") == t_entity
    )


# Global Filter & Live Auto-Refresh Bar
active_industries = full_overview["summary"]["industries"]
latest_run_ind = (full_overview.get("runs") or [{}])[0].get("industry")
multi_industry = len(active_industries) > 1

if multi_industry:
    ordered_inds = (
        [latest_run_ind] + [i for i in active_industries if i != latest_run_ind]
        if latest_run_ind in active_industries
        else list(active_industries)
    )
    industries = ordered_inds + ["All"]
    if st.session_state.get("ops_industry") not in industries:
        st.session_state.pop("ops_industry", None)
    f_ind, f_unit, f2, f3, f4, f5, f6 = st.columns([0.95, 1.15, 1.0, 0.9, 1.35, 0.95, 0.7], vertical_alignment="bottom")
    sel_ind = f_ind.selectbox("Industry", options=industries, index=0, key="ops_industry")
else:
    sel_ind = active_industries[0]
    f_unit, f2, f3, f4, f5, f6 = st.columns([1.2, 1.05, 0.95, 1.45, 1.0, 0.75], vertical_alignment="bottom")

initial_twins = (
    full_overview["twins"]
    if sel_ind == "All"
    else compute_dashboard_overview(sql_store, industry=sel_ind)["twins"]
)

unit_options, unit_map = _build_unit_options(initial_twins)
if st.session_state.get("ops_unit") not in unit_options:
    st.session_state.pop("ops_unit", None)
sel_unit = f_unit.selectbox(
    "Unit / Warehouse",
    options=unit_options,
    index=0,
    key="ops_unit",
    disabled=len(unit_options) <= 1,
)
unit_target = unit_map.get(sel_unit) if sel_unit != "All" else None

categories = ["All"] + sorted({t["primary_category"] for t in initial_twins})
if st.session_state.get("ops_category") not in categories:
    st.session_state.pop("ops_category", None)
sel_cat = f2.selectbox("Category", options=categories, index=0, key="ops_category")
sel_tier = f3.selectbox("Criticality", options=["All", "critical", "high", "medium", "low"], index=0, key="ops_tier")
search_q = f4.text_input("Search", value="", placeholder="name, ID, class, topic", key="ops_search")
refresh_choice = f5.selectbox(
    "Auto-refresh",
    options=REFRESH_OPTIONS,
    index=0,
    key="ops_auto_refresh",
)
run_every_sec = REFRESH_SECONDS_MAP[refresh_choice]
if f6.button("Refresh", width="stretch", key="ops_refresh"):
    st.rerun()


def _filter_twins(twins_in: list[dict[str, Any]]) -> list[dict[str, Any]]:
    out: list[dict[str, Any]] = []
    for t in twins_in:
        if unit_target is not None and not _matches_unit(t, unit_target):
            continue
        if sel_cat != "All" and t.get("primary_category") != sel_cat:
            continue
        if sel_tier != "All" and (t.get("criticality_tier") or "").lower() != sel_tier:
            continue
        if search_q.strip():
            q = search_q.strip().lower()
            hay = (
                f"{t.get('thing_id', '')} {t.get('display_name', '')} {t.get('mqtt_topic', '')} "
                f"{' '.join(t.get('asserted_classes') or [])} {' '.join(t.get('inferred_classes') or [])} "
                f"{' '.join(t.get('hierarchy_path') or [])}"
            ).lower()
            if q not in hay:
                continue
        out.append(t)
    return out


@st.fragment(run_every=run_every_sec)
def _render_live_dashboard_body() -> None:
    live_store = get_sql_connector()
    live_state = live_store.get_catalog_state()
    baseline = st.session_state.get("_ops_catalog_state")
    if baseline is not None and live_state != baseline:
        st.session_state["_ops_catalog_state"] = live_state
        for key in ("ops_industry", "ops_unit", "ops_category", "ops_tier"):
            st.session_state.pop(key, None)
        st.rerun(scope="app")

    overview = compute_dashboard_overview(
        live_store,
        industry=None if sel_ind == "All" else sel_ind,
    )
    summary = overview["summary"]
    twins = overview["twins"]
    latest_by_thing = overview["latest_telemetry"]
    all_edges = overview["edges"]
    filtered_twins = _filter_twins(twins)

    is_filtered = any([unit_target is not None, sel_cat != "All", sel_tier != "All", bool(search_q.strip())])
    if is_filtered:
        filtered_names = {t.get("entity_name") for t in filtered_twins if t.get("entity_name")}
        edges = [e for e in all_edges if e["source_name"] in filtered_names or e["target_name"] in filtered_names]
        kpi_twins = filtered_twins
    else:
        edges = all_edges
        kpi_twins = twins

    kpi_crit = sum(1 for t in kpi_twins if t.get("criticality_tier") == "critical")
    kpi_high = sum(1 for t in kpi_twins if t.get("criticality_tier") == "high")
    kpi_mats = [t["maturity_score"] for t in kpi_twins if t.get("maturity_score") is not None]
    kpi_avg_mat = round(sum(kpi_mats) / len(kpi_mats), 1) if kpi_mats else 0.0
    kpi_tids = {t["thing_id"] for t in kpi_twins}
    kpi_alerts = sum(
        1
        for tid, metrics in latest_by_thing.items()
        if tid in kpi_tids
        for r in metrics.values()
        if r.get("alert_active")
    )

    onboarded_sources = summarize_onboarded_sources(overview)
    sync_pill = ui.pill(f"Live · {refresh_choice.lower()}", "ok") if run_every_sec else ui.pill("Paused", "warn")
    source_pills = "".join(
        ui.pill(f"{src['industry']} · {src['source']}", "info")
        for src in onboarded_sources
        if sel_ind == "All" or src["industry"] == sel_ind
    )
    unit_pill = ui.pill(sel_unit, "info") if sel_unit != "All" else ""
    ui.html(
        f'<div class="ite-live" style="flex-wrap:wrap;">{sync_pill}{source_pills}{unit_pill}'
        f'<span class="ite-faint ite-mono">last poll {datetime.now().strftime("%H:%M:%S")}</span></div>'
    )

    ui.kpi_strip(
        [
            {"label": "Total twins", "value": len(kpi_twins)},
            {"label": "Critical / high", "value": f"{kpi_crit} / {kpi_high}"},
            {"label": "Active alerts", "value": kpi_alerts, "tone": "crit" if kpi_alerts else None},
            {"label": "Avg maturity", "value": f"{kpi_avg_mat:.1f}", "sub": "out of 100"},
            {"label": "Topology edges", "value": len(edges)},
        ]
    )

    st.write("")
    tab_fleet, tab_inspector, tab_topology, tab_connectors = st.tabs(
        ["Fleet Monitor", "Twin Inspector", "Topology Graph", "Connectors & SPARQL"]
    )

    # -----------------------------------------------------------------------
    # TAB 1: LIVE FLEET MONITOR
    # -----------------------------------------------------------------------
    with tab_fleet:
        if not filtered_twins:
            ui.empty_state("No matching twins", "Adjust the filters above to view onboarded digital twins.")
        else:
            # Compact left-accented alerts list
            alert_rows: list[tuple[str, str]] = []
            for t in filtered_twins:
                tid = t["thing_id"]
                for metric_name, reading in (latest_by_thing.get(tid) or {}).items():
                    if reading.get("alert_active"):
                        alert_rows.append(
                            (
                                f"{t['display_name']} ({tid})",
                                f"{metric_name} = {reading['numeric_value']} {reading.get('unit') or ''}".strip(),
                            )
                        )
            if alert_rows:
                rows_html = "".join(
                    f'<div class="ite-alerts-row"><span>{ui.esc(left)}</span><span>{ui.esc(right)}</span></div>'
                    for left, right in alert_rows[:8]
                )
                more = (
                    f'<div class="ite-faint" style="margin-top:.3rem;">+{len(alert_rows) - 8} more alert(s)</div>'
                    if len(alert_rows) > 8
                    else ""
                )
                ui.html(
                    f'<div class="ite-alerts"><div class="ite-alerts-title">'
                    f'{len(alert_rows)} active operational alert(s)</div>{rows_html}{more}</div>'
                )

            # Live Physical Asset Cards (clean CSS grid — zero cluttered badges)
            phys_twins = [t for t in filtered_twins if t.get("primary_category") in ("Equipment", "StorageUnit")]
            if phys_twins:
                ui.section("Physical assets", f"{len(phys_twins)} asset(s)")
                cards_html: list[str] = []
                for t in phys_twins:
                    tid = t["thing_id"]
                    latest_map = latest_by_thing.get(tid) or {}
                    has_alert = any(bool(r.get("alert_active")) for r in latest_map.values())
                    status_pill = ui.pill("Alert", "crit") if has_alert else ui.pill("Normal", "ok")

                    if latest_map:
                        m_name, r = next(iter(latest_map.items()))
                        val = float(r["numeric_value"])
                        unit = r.get("unit") or ""
                        val_html = f'<div class="ite-asset-value">{val:,.2f}<small>{ui.esc(unit or m_name)}</small></div>'
                        cap = t.get("rated_capacity")
                        thresh_pct = float(t.get("alert_threshold_percent") or 85.0) / 100.0
                        if cap and float(cap) > 0 and m_name.lower() in ("load", "weight", "weightkg"):
                            frac = max(0.0, min(1.0, val / float(cap)))
                            bar_html = ui.bar(frac, ui.utilization_tone(frac, thresh_pct))
                            foot_left = f"{frac * 100:.1f}% of {float(cap):g}"
                        else:
                            bar_html = ui.bar(1.0 if has_alert else 0.5, "crit" if has_alert else "ok")
                            foot_left = f"{m_name} · {r.get('source', 'sql')}"
                    else:
                        val_html = '<div class="ite-asset-value">—<small>no data</small></div>'
                        bar_html = ui.bar(0.0)
                        foot_left = "awaiting telemetry"

                    inferred_short = ui.short_list(t.get("inferred_classes") or [], 2)
                    cards_html.append(
                        f'<div class="ite-asset{" alert" if has_alert else ""}">'
                        f'<div class="ite-asset-top">'
                        f'<div><div class="ite-asset-name">{ui.esc(t["display_name"])}</div>'
                        f'<div class="ite-asset-id">{ui.esc(tid)}</div></div>'
                        f'{status_pill}</div>'
                        f'{val_html}{bar_html}'
                        f'<div class="ite-asset-foot"><span>{ui.esc(foot_left)}</span>'
                        f'<span>{ui.esc(inferred_short)}</span></div>'
                        f'</div>'
                    )
                ui.html(f'<div class="ite-grid">{"".join(cards_html)}</div>')

            # Structured Fleet Table
            ui.section("All catalog twins", f"{len(filtered_twins)} row(s)")
            table_rows = []
            for t in filtered_twins:
                tid = t["thing_id"]
                latest_map = latest_by_thing.get(tid) or {}
                latest_summary = ", ".join(
                    f"{m}: {r['numeric_value']} {r.get('unit') or ''}".strip() + (" [ALERT]" if r.get("alert_active") else "")
                    for m, r in latest_map.items()
                )
                table_rows.append(
                    {
                        "Thing ID": tid,
                        "Name": t["display_name"],
                        "Category": t["primary_category"],
                        "Criticality": str(t.get("criticality_tier") or "low").upper(),
                        "Risk": t.get("risk_score"),
                        "Maturity": t.get("maturity_score"),
                        "Inferred": ", ".join(t.get("inferred_classes") or []) or "—",
                        "Latest telemetry": latest_summary or "—",
                        "MQTT topic": t.get("mqtt_topic") or "—",
                    }
                )
            st.dataframe(pd.DataFrame(table_rows), width="stretch", hide_index=True)

    # -----------------------------------------------------------------------
    # TAB 2: TWIN INSPECTOR & LIVE TIME-SERIES CHARTS
    # -----------------------------------------------------------------------
    with tab_inspector:
        source_pool = filtered_twins if filtered_twins else twins
        sorted_pool = sorted(
            source_pool,
            key=lambda x: (
                0 if x.get("primary_category") in ("Equipment", "StorageUnit") else 1,
                0 if x["thing_id"] in latest_by_thing else 1,
                x["thing_id"],
            ),
        )
        twin_options = [t["thing_id"] for t in sorted_pool]
        selected_tid = st.selectbox("Digital twin", options=twin_options, index=0)
        twin_full = live_store.get_twin(selected_tid)
        telemetry_rows = live_store.get_telemetry(thing_id=selected_tid, limit=120)

        if twin_full:
            ident = twin_full.get("identity") or {}
            topo = twin_full.get("topology") or {}
            dflow = twin_full.get("dataFlow") or {}
            life = twin_full.get("lifecycle") or {}
            intel = twin_full.get("intelligence") or {}
            crit = intel.get("criticality") or {}
            mat = intel.get("maturity") or {}

            path = topo.get("hierarchyPath") or []
            ui.section(
                ident.get("displayName") or selected_tid,
                " / ".join(path) if path else selected_tid,
            )
            ui.kpi_strip(
                [
                    {"label": "Criticality", "value": str(crit.get("tier") or "low").upper(), "tone": ui.tier_tone(crit.get("tier"))},
                    {"label": "Risk score", "value": crit.get("riskScore", 0)},
                    {"label": "Maturity", "value": f"{mat.get('score', 0)}/100", "sub": mat.get("level") or ""},
                    {"label": "State", "value": life.get("operationalState") or "unknown"},
                ]
            )

            # Determine threshold if an executable rule defines one
            rules = (life.get("constraints") or {}).get("executableRules") or []
            rule_thresholds = {
                str(r["metric"]): float(r["threshold"])
                for r in rules
                if r.get("metric") and r.get("threshold") is not None
            }

            ui.section("Telemetry history", f"{len(telemetry_rows)} reading(s)")
            if telemetry_rows:
                df_t = pd.DataFrame(telemetry_rows)
                df_t["recorded_at"] = pd.to_datetime(df_t["recorded_at"], errors="coerce")
                df_t = df_t.sort_values("recorded_at")
                metrics_present = sorted(df_t["metric"].dropna().unique().tolist())
                chosen_metric = (
                    st.selectbox("Metric", options=metrics_present, index=0)
                    if len(metrics_present) > 1
                    else metrics_present[0]
                )
                df_plot = df_t[df_t["metric"] == chosen_metric][["recorded_at", "numeric_value"]].dropna()
                if not df_plot.empty:
                    ui.line_chart(
                        df_plot,
                        x="recorded_at",
                        y="numeric_value",
                        y_title=chosen_metric,
                        threshold=rule_thresholds.get(chosen_metric),
                        height=250,
                        temporal=True,
                    )
                with st.expander("Telemetry rows", expanded=False):
                    st.dataframe(df_t.sort_values("recorded_at", ascending=False), width="stretch", hide_index=True)
            else:
                ui.empty_state("No telemetry stored", "Send a reading from Telemetry to populate live history for this twin.")

            p1, p2 = st.columns(2, gap="medium")
            with p1:
                ui.section("Identity & topology")
                ui.html(
                    ui.kv(
                        [
                            ("Asserted classes", ", ".join(ident.get("assertedClasses") or [])),
                            ("Inferred classes", ", ".join(ident.get("inferredClasses") or [])),
                            ("Feeds into", ", ".join(topo.get("feedsInto") or [])),
                            ("Controlled by", ", ".join(topo.get("controlledBy") or [])),
                            ("Monitored by", ", ".join(topo.get("monitoredBy") or [])),
                            ("MQTT topics", ", ".join(dflow.get("mqttTopics") or [])),
                        ]
                    )
                )
            with p2:
                ui.section("Executable rules")
                if rules:
                    st.dataframe(pd.DataFrame(rules), width="stretch", hide_index=True)
                else:
                    ui.html('<div class="ite-faint">No threshold rules defined for this entity.</div>')

                with st.expander("Criticality & maturity breakdown", expanded=False):
                    st.json({"criticality": crit, "maturity": mat})

    # -----------------------------------------------------------------------
    # TAB 3: PLANT TOPOLOGY GRAPH
    # -----------------------------------------------------------------------
    with tab_topology:
        ui.section("Semantic plant topology", f"{len(edges)} edge(s)")
        if not edges:
            ui.empty_state("No topology edges", "Onboard a plant with spatial or process relations to visualize its graph.")
        else:
            all_rels = sorted({e["relation"] for e in edges})
            default_rels = [
                r for r in all_rels if r in ("feedsInto", "controlledBy", "monitoredBy", "locatedIn", "locatedInSection")
            ] or all_rels
            selected_rels = st.multiselect("Relations", options=all_rels, default=default_rels)
            vis_edges = [e for e in edges if e["relation"] in selected_rels][:80]

            if vis_edges:
                color_map = {
                    "feedsInto": "#6EA8FE",
                    "controlledBy": "#E3A23B",
                    "monitoredBy": "#3FB47F",
                    "locatedIn": "#8C939E",
                    "locatedInSection": "#8C939E",
                    "partOfUnit": "#5F6672",
                    "partOfSite": "#5F6672",
                }
                dot_lines = [
                    "digraph PlantTopology {",
                    '  rankdir="LR";',
                    '  bgcolor="transparent";',
                    '  node [shape=box, style="rounded,filled", fillcolor="#14171B", color="#323842", fontcolor="#E6E8EB", fontname="Inter", fontsize=10];',
                    '  edge [fontname="JetBrains Mono", fontsize=8.5, fontcolor="#8C939E"];',
                ]
                for e in vis_edges:
                    src = str(e["source_name"]).replace('"', "'")
                    dst = str(e["target_name"]).replace('"', "'")
                    rel = str(e["relation"]).replace('"', "'")
                    col = color_map.get(rel, "#5F6672")
                    dot_lines.append(f'  "{src}" -> "{dst}" [label="{rel}", color="{col}"];')
                dot_lines.append("}")
                st.graphviz_chart("\n".join(dot_lines), width="stretch")

            st.dataframe(pd.DataFrame(vis_edges), width="stretch", hide_index=True)

    # -----------------------------------------------------------------------
    # TAB 4: CONNECTORS, SNAPSHOT EXPORT & SPARQL
    # -----------------------------------------------------------------------
    with tab_connectors:
        # 1. Dynamic Ditto MQTT Connection
        ui.section("Eclipse Ditto MQTT connection", "auto-generated from catalog")
        mc1, mc2, mc3, mc4 = st.columns([1.8, 1.5, 1, 1])
        broker_uri = mc1.text_input("Broker URI", value="tcp://ite-mqtt:1883")
        ditto_mqtt_url = mc2.text_input("Ditto gateway URL", value="http://127.0.0.1:8095", key="mqtt_ditto_url")
        devops_user = mc3.text_input("DevOps user", value="devops")
        devops_pass = mc4.text_input("DevOps password", value="foobar", type="password")

        mqtt_cfg = build_ditto_mqtt_connection_config(twins, broker_uri=broker_uri)
        btn_m1, btn_m2, btn_m3 = st.columns(3)
        btn_m1.download_button(
            "Download MQTT config JSON",
            data=json.dumps(mqtt_cfg, indent=2).encode("utf-8"),
            file_name="ditto_mqtt_connection.json",
            mime="application/json",
            width="stretch",
        )
        if btn_m2.button("Preview push", width="stretch"):
            prev = push_ditto_mqtt_connection(twins, ditto_base_url=ditto_mqtt_url, broker_uri=broker_uri, preview=True)
            st.info(
                f"Connection `{prev['connection_id']}` covers {prev['topic_count']} MQTT topic(s) "
                f"across {prev['source_count']} source bucket(s)."
            )
        if btn_m3.button("Push to live Ditto", type="primary", width="stretch"):
            try:
                push_res = push_ditto_mqtt_connection(
                    twins,
                    ditto_base_url=ditto_mqtt_url,
                    devops_username=devops_user,
                    devops_password=devops_pass,
                    broker_uri=broker_uri,
                    preview=False,
                )
                if push_res.get("success"):
                    st.toast(f"Pushed {push_res['connection_id']} ({push_res['action']})")
                else:
                    st.warning(f"Ditto returned status {push_res.get('ditto_status')}.")
                st.json(push_res)
            except Exception as exc:
                st.error(f"Push failed: {exc}")

        with st.expander("Generated connection payload", expanded=False):
            st.json(mqtt_cfg)

        # 2. Ditto Thing Sync
        ui.section("Eclipse Ditto Thing sync", "idempotent create / attribute patch")
        d1, d2, d3, d4 = st.columns([2, 1, 1, 1], vertical_alignment="bottom")
        ditto_url = d1.text_input("Ditto base URL", value="http://127.0.0.1:8095")
        ditto_user = d2.text_input("Username", value="ditto")
        ditto_pass = d3.text_input("Password", value="ditto", type="password")
        ditto_preview_mode = d4.toggle("Dry-run only", value=True)

        if st.button("Run Ditto sync", type="primary"):
            payloads = build_ditto_payloads_from_sql(live_store, twins)
            bundle_for_ditto = {
                "metadata": {
                    "industry": sel_ind if sel_ind != "All" else (summary["industries"][0] if summary["industries"] else "industrial")
                },
                "dittoPayloads": payloads,
            }
            try:
                conn = DittoConnector(base_url=ditto_url, username=ditto_user, password=ditto_pass)
                report = conn.sync_bundle(bundle_for_ditto, preview=ditto_preview_mode).to_dict()
                if report.get("success"):
                    st.toast(f"Ditto {'dry-run preview' if ditto_preview_mode else 'live sync'} completed")
                else:
                    st.warning("Ditto sync reported errors.")
                st.json(report)
            except Exception as exc:
                st.error(f"Ditto sync failed: {exc}")

        # 3. Live Runtime Snapshot Export
        ui.section("Live runtime snapshot", ".ttl & .owl stamped with latest SQL readings")
        snap_c1, snap_c2 = st.columns([1.2, 2], vertical_alignment="center")
        include_readings = snap_c1.toggle("Include latest telemetry", value=True)
        if snap_c2.button("Export live snapshot (.ttl + .owl)", type="primary"):
            base_ttl = find_latest_enriched_ttl()
            eff_ind = None if sel_ind == "All" else sel_ind
            slug = eff_ind or "fleet"
            ttl_out = INSTANCES_ONTOLOGY_DIR / f"{slug}_live_snapshot.ttl"
            owl_out = INSTANCES_ONTOLOGY_DIR / f"{slug}_live_snapshot.owl"
            snap_report = GraphStoreConnector().export_live_snapshot(
                live_store,
                ttl_out,
                output_owl_path=owl_out,
                base_rdf_path=base_ttl,
                industry=eff_ind,
                include_readings=include_readings,
            )
            st.session_state["last_live_snapshot"] = snap_report
            st.toast(
                f"Exported {snap_report['twins_stamped']} twins ({snap_report['readings_stamped']} live readings)"
            )

        last_snap = st.session_state.get("last_live_snapshot")
        if last_snap:
            sdl1, sdl2 = st.columns(2)
            ttl_p = Path(last_snap["ttl_path"])
            if ttl_p.exists():
                sdl1.download_button(
                    f"Download {ttl_p.name}",
                    data=ttl_p.read_bytes(),
                    file_name=ttl_p.name,
                    mime="text/turtle",
                    width="stretch",
                )
            owl_p = Path(last_snap.get("owl_path", "")) if last_snap.get("owl_path") else None
            if owl_p and owl_p.exists():
                sdl2.download_button(
                    f"Download {owl_p.name}",
                    data=owl_p.read_bytes(),
                    file_name=owl_p.name,
                    mime="application/rdf+xml",
                    width="stretch",
                )

        # 4. RDF Graph / GraphDB SPARQL Runner
        latest_ttl = find_latest_enriched_ttl()
        ttl_files = (
            sorted(
                INSTANCES_ONTOLOGY_DIR.glob("*.ttl"),
                key=lambda p: p.stat().st_mtime,
                reverse=True,
            )[:15]
            if INSTANCES_ONTOLOGY_DIR.exists()
            else []
        )
        source_options = ["Active SQL catalog (live RDF graph)"] + [p.name for p in ttl_files]
        ui.section("RDF Graph / GraphDB (SPARQL)", "query live RDF triples or saved .ttl")
        selected_source = st.selectbox("RDF graph source", options=source_options, index=0)

        preset_queries = {
            "Twins with criticality & status": (
                "PREFIX ind: <http://industrial-twin.org/ontology/core#>\n"
                "SELECT ?thing ?thingId ?crit ?status WHERE {\n"
                "  ?thing ind:dittoThingId ?thingId .\n"
                "  OPTIONAL { ?thing ind:criticalityLevel ?crit . }\n"
                "  OPTIONAL { ?thing ind:operationalStatus ?status . }\n"
                "} LIMIT 50"
            ),
            "Latest live telemetry readings": (
                "PREFIX ind: <http://industrial-twin.org/ontology/core#>\n"
                "SELECT ?thingId ?value ?at ?quality WHERE {\n"
                "  ?thing ind:dittoThingId ?thingId ;\n"
                "         ind:lastNumericValue ?value .\n"
                "  OPTIONAL { ?thing ind:lastReadingAt ?at . }\n"
                "  OPTIONAL { ?thing ind:qualityFlag ?quality . }\n"
                "} LIMIT 50"
            ),
            "High/critical risk assets with MQTT topics": (
                "PREFIX ind: <http://industrial-twin.org/ontology/core#>\n"
                "SELECT ?thingId ?crit ?topic WHERE {\n"
                "  ?thing ind:dittoThingId ?thingId ;\n"
                "         ind:criticalityLevel ?crit .\n"
                "  OPTIONAL { ?thing ind:mqttTopic ?topic . }\n"
                "  FILTER(?crit IN ('critical', 'high'))\n"
                "} LIMIT 50"
            ),
            "RDF types & individual counts": (
                "SELECT ?type (COUNT(?s) AS ?count) WHERE {\n"
                "  ?s a ?type .\n"
                "} GROUP BY ?type ORDER BY DESC(?count) LIMIT 30"
            ),
        }
        preset = st.selectbox("Query preset", options=list(preset_queries.keys()))
        sparql_text = st.text_area("SPARQL", value=preset_queries[preset], height=130)
        if st.button("Execute SPARQL"):
            try:
                if selected_source == "Active SQL catalog (live RDF graph)":
                    eff_ind = None if sel_ind == "All" else sel_ind
                    g, _ = GraphStoreConnector().build_live_snapshot_graph(
                        live_store,
                        industry=eff_ind,
                        include_readings=True,
                    )
                else:
                    g = RDFBridge().load_graph(INSTANCES_ONTOLOGY_DIR / selected_source)
                rows = GraphStoreConnector().query_sparql(g, sparql_text)
                st.caption(f"{len(rows)} row(s) returned from {len(g)} RDF triples.")
                if rows:
                    st.dataframe(pd.DataFrame(rows), width="stretch", hide_index=True)
            except Exception as exc:
                st.error(f"SPARQL error: {exc}")


_render_live_dashboard_body()
