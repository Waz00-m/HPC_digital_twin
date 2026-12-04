"""Telemetry: stream valid, breach, or corrupt readings through Runtime SHACL Gate 2."""

from __future__ import annotations

from datetime import datetime
from pathlib import Path
import sys
from typing import Any

import streamlit as st

_APP_DIR = Path(__file__).resolve().parent.parent
if str(_APP_DIR) not in sys.path:
    sys.path.insert(0, str(_APP_DIR))

import ui  # noqa: E402
from helpers import (  # noqa: E402
    compute_dashboard_overview,
    get_sql_connector,
    infer_simulator_metric_spec,
    simulate_fleet_burst,
    submit_telemetry_reading,
    summarize_onboarded_sources,
)

ui.page_setup("Telemetry", app_key="telemetry")

ui.page_header(
    "02 · Telemetry",
    "Telemetry Simulator",
    "Discovers every onboarded physical asset from the SQL catalog. Each reading is checked by "
    "Runtime SHACL Gate 2 before being written.",
)

if "gate2_feed" not in st.session_state:
    st.session_state["gate2_feed"] = []

if st.session_state.get("_telemetry_sync_flash"):
    st.toast(st.session_state.pop("_telemetry_sync_flash"))

REFRESH_OPTIONS = ["Every 5s", "Every 10s", "Every 3s", "Every 30s", "Paused"]
REFRESH_SECONDS_MAP: dict[str, int | None] = {
    "Every 3s": 3,
    "Every 5s": 5,
    "Every 10s": 10,
    "Every 30s": 30,
    "Paused": None,
}


def _clear_stale_slider_keys() -> None:
    for key in [k for k in st.session_state.keys() if str(k).startswith("slider_")]:
        st.session_state.pop(key, None)


def _reset_catalog_selection_state() -> None:
    _clear_stale_slider_keys()
    for key in ("telemetry_industry", "telemetry_unit", "telemetry_section"):
        st.session_state.pop(key, None)


def _render_sync_watcher(
    run_every_sec: int | None,
    refresh_choice: str,
    sources: list[dict[str, Any]],
) -> None:
    @st.fragment(run_every=run_every_sec)
    def _watch_catalog() -> None:
        live_state = get_sql_connector().get_catalog_state()
        baseline = st.session_state.get("_telemetry_catalog_state")
        if baseline is not None and live_state != baseline:
            st.session_state["_telemetry_catalog_state"] = live_state
            _reset_catalog_selection_state()
            st.session_state["_telemetry_sync_flash"] = "Synced latest onboarded catalog"
            st.rerun(scope="app")

        sync_pill = ui.pill(f"Live · {refresh_choice.lower()}", "ok") if run_every_sec else ui.pill("Paused", "warn")
        source_pills = "".join(
            ui.pill(f"{src['industry']} · {src['source']}", "info")
            for src in sources
        )
        ui.html(
            f'<div class="ite-live" style="flex-wrap:wrap;">{sync_pill}'
            f'{source_pills}'
            f'<span class="ite-faint ite-mono">last poll {datetime.now().strftime("%H:%M:%S")}</span></div>'
        )

    _watch_catalog()


def _record_feed(result: dict[str, Any]) -> None:
    feed = st.session_state["gate2_feed"]
    dec = result["decision"]
    if not dec["accepted"]:
        status, tone = "Rejected", "crit"
        detail = "; ".join(dec.get("rejection_reasons") or ["SHACL Gate 2 violation"])
    elif dec.get("rule_alerts"):
        status, tone = "Alert", "warn"
        detail = "; ".join(a.get("message") or a.get("ruleId") or "Threshold breached" for a in dec["rule_alerts"])
    else:
        status, tone = "Accepted", "ok"
        detail = f"SQL row #{result.get('persisted_row_id')}"

    feed.insert(
        0,
        {
            "time": str(result["timestamp"])[11:19],
            "thing_id": result["thingId"],
            "metric": result["metric"],
            "value": f"{result['value']} {result.get('unit') or ''}".strip(),
            "status": status,
            "tone": tone,
            "detail": detail,
        },
    )
    st.session_state["gate2_feed"] = feed[:60]


sql_store = get_sql_connector()
catalog_state = sql_store.get_catalog_state()
prev_catalog_state = st.session_state.get("_telemetry_catalog_state")
if prev_catalog_state is not None and prev_catalog_state != catalog_state:
    _reset_catalog_selection_state()
st.session_state["_telemetry_catalog_state"] = catalog_state

overview = compute_dashboard_overview(sql_store)
all_twins = overview["twins"]
latest_by_thing = overview["latest_telemetry"]
onboarded_sources = summarize_onboarded_sources(overview)

if not all_twins:
    e1, e2, e3 = st.columns([3.8, 1.1, 0.8], vertical_alignment="bottom")
    refresh_choice = e2.selectbox("Auto-refresh", options=REFRESH_OPTIONS, index=0, key="telemetry_auto_refresh")
    if e3.button("Refresh", width="stretch", key="telemetry_refresh"):
        _clear_stale_slider_keys()
        st.rerun()
    _render_sync_watcher(REFRESH_SECONDS_MAP[refresh_choice], refresh_choice, onboarded_sources)
    ui.empty_state(
        "No digital twins in catalog",
        "Onboard a plant in Onboarding — Telemetry polls the catalog automatically or click Refresh.",
    )
    ui.nav_link("onboarding", "Open onboarding")
    st.stop()

def _build_hierarchy_options(
    twins_in: list[dict[str, Any]],
    category: str,
    *,
    parent_filter: tuple[str, str] | None = None,
) -> tuple[list[str], dict[str, tuple[str, str]]]:
    """Build sorted display-name filter options for ManufacturingUnit / Section twins."""
    candidates: list[dict[str, Any]] = []
    for t in twins_in:
        if t.get("primary_category") != category:
            continue
        if parent_filter is not None:
            p_ind, p_entity = parent_filter
            if t.get("industry") != p_ind:
                continue
            path = t.get("hierarchy_path") or []
            if p_entity not in path and t.get("direct_parent") != p_entity:
                continue
        candidates.append(t)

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


def _matches_hierarchy_node(twin: dict[str, Any], target: tuple[str, str]) -> bool:
    t_ind, t_entity = target
    if twin.get("industry") != t_ind:
        return False
    path = twin.get("hierarchy_path") or []
    return (
        t_entity in path
        or twin.get("direct_parent") == t_entity
        or twin.get("entity_name") == t_entity
    )


# Filter & live catalog sync bar
active_industries = overview["summary"]["industries"]
latest_run_ind = (overview.get("runs") or [{}])[0].get("industry")
multi_industry = len(active_industries) > 1

if multi_industry:
    ordered_inds = (
        [latest_run_ind] + [i for i in active_industries if i != latest_run_ind]
        if latest_run_ind in active_industries
        else list(active_industries)
    )
    industries = ordered_inds + ["All"]
    if st.session_state.get("telemetry_industry") not in industries:
        st.session_state.pop("telemetry_industry", None)
    f_ind, f2, f3, f4, f5, f6 = st.columns([1.0, 1.25, 1.25, 1.0, 1.0, 0.7], vertical_alignment="bottom")
    sel_industry = f_ind.selectbox("Industry", options=industries, index=0, key="telemetry_industry")
else:
    sel_industry = active_industries[0]
    f2, f3, f4, f5, f6 = st.columns([1.35, 1.35, 1.05, 1.0, 0.75], vertical_alignment="bottom")

industry_twins = all_twins if sel_industry == "All" else [t for t in all_twins if t.get("industry") == sel_industry]

unit_options, unit_map = _build_hierarchy_options(industry_twins, "ManufacturingUnit")
if st.session_state.get("telemetry_unit") not in unit_options:
    st.session_state.pop("telemetry_unit", None)
sel_unit = f2.selectbox(
    "Unit / Warehouse",
    options=unit_options,
    index=0,
    key="telemetry_unit",
    disabled=len(unit_options) <= 1,
)

unit_target = unit_map.get(sel_unit) if sel_unit != "All" else None
section_options, section_map = _build_hierarchy_options(
    industry_twins,
    "Section",
    parent_filter=unit_target,
)
if st.session_state.get("telemetry_section") not in section_options:
    st.session_state.pop("telemetry_section", None)
sel_section = f3.selectbox(
    "Section / Zone",
    options=section_options,
    index=0,
    key="telemetry_section",
    disabled=len(section_options) <= 1,
)
section_target = section_map.get(sel_section) if sel_section != "All" else None

sel_category = f4.selectbox(
    "Category",
    options=["Physical assets", "Equipment", "StorageUnit", "Sensor", "All"],
    index=0,
    key="telemetry_category",
)
refresh_choice = f5.selectbox("Auto-refresh", options=REFRESH_OPTIONS, index=0, key="telemetry_auto_refresh")
if f6.button("Refresh", width="stretch", key="telemetry_refresh"):
    _clear_stale_slider_keys()
    st.rerun()

_render_sync_watcher(REFRESH_SECONDS_MAP[refresh_choice], refresh_choice, onboarded_sources)

# Search, status filter, MQTT popover & bulk simulation controls
s1, s2, b2, b3, b4 = st.columns([1.7, 0.95, 1.0, 1.05, 1.05], vertical_alignment="bottom")
search_q = s1.text_input("Search", value="", placeholder="asset, thing ID, topic, warehouse", key="telemetry_search")
sel_status = s2.selectbox("Status", options=["All", "Alerting", "Normal"], index=0, key="telemetry_status")

# Filter twins dynamically
filtered: list[dict[str, Any]] = []
for t in industry_twins:
    if unit_target is not None and not _matches_hierarchy_node(t, unit_target):
        continue
    if section_target is not None and not _matches_hierarchy_node(t, section_target):
        continue
    cat = t.get("primary_category") or ""
    if sel_category == "Physical assets" and cat not in ("Equipment", "StorageUnit"):
        continue
    elif sel_category in ("Equipment", "StorageUnit", "Sensor") and cat != sel_category:
        continue
    if sel_status != "All":
        t_latest = latest_by_thing.get(t["thing_id"]) or {}
        has_alert = any(bool(r.get("alert_active")) for r in t_latest.values())
        if sel_status == "Alerting" and not has_alert:
            continue
        if sel_status == "Normal" and has_alert:
            continue
    if search_q.strip():
        q = search_q.strip().lower()
        hay = (
            f"{t.get('thing_id', '')} {t.get('display_name', '')} {t.get('mqtt_topic', '')} "
            f"{' '.join(t.get('asserted_classes') or [])} {' '.join(t.get('hierarchy_path') or [])}"
        ).lower()
        if q not in hay:
            continue
    filtered.append(t)

with b2:
    with st.popover("MQTT broker", width="stretch"):
        mqtt_enabled = st.toggle("Dual-publish to MQTT", value=False)
        mqtt_host = st.text_input("Host", value="127.0.0.1")
        mqtt_port = st.number_input("Port", min_value=1, max_value=65535, value=1885, step=1)
        ui.html('<div class="ite-faint">Readings always validate via Gate 2 into SQL; enable this when Mosquitto is running.</div>')

if b3.button("Simulate 1 tick", type="primary", width="stretch", disabled=not filtered):
    with st.spinner(f"Simulating 1 tick across {len(filtered)} asset(s)..."):
        burst = simulate_fleet_burst(
            filtered,
            ticks=1,
            mqtt_publish=mqtt_enabled,
            mqtt_host=mqtt_host,
            mqtt_port=int(mqtt_port),
        )
    for item in burst:
        _record_feed(item)
    st.toast(f"Simulated 1 tick across {len(burst)} assets")
    st.rerun()

if b4.button("Simulate 5 ticks", width="stretch", disabled=not filtered):
    with st.spinner(f"Simulating 5 ticks across {len(filtered)} asset(s)..."):
        burst = simulate_fleet_burst(
            filtered,
            ticks=5,
            mqtt_publish=mqtt_enabled,
            mqtt_host=mqtt_host,
            mqtt_port=int(mqtt_port),
        )
    for item in burst:
        _record_feed(item)
    st.toast(f"Simulated 5 trend ticks ({len(burst)} readings)")
    st.rerun()

ui.section("Assets", f"{len(filtered)} matching asset(s)")

if not filtered:
    ui.empty_state("No matching assets", "Adjust the filters above or switch Category to All.")
else:
    cols = st.columns(2, gap="medium")
    for idx, twin in enumerate(filtered):
        tid = twin["thing_id"]
        full = sql_store.get_twin(tid)
        latest_metrics = latest_by_thing.get(tid) or {}
        spec = infer_simulator_metric_spec(twin, full, latest_metrics)
        latest_entry = latest_metrics.get(spec["metric"])
        alert_active = bool(latest_entry and latest_entry.get("alert_active"))

        with cols[idx % 2]:
            with st.container(border=True):
                status_pill = (
                    ui.pill("Alert", "crit")
                    if alert_active
                    else ui.pill(str(twin.get("criticality_tier") or "normal").title(), ui.tier_tone(twin.get("criticality_tier")))
                )
                cur_text = (
                    f"{latest_entry['numeric_value']} {latest_entry.get('unit') or spec['unit']}"
                    if latest_entry
                    else "—"
                )
                topic_line = f" · {twin['mqtt_topic']}" if twin.get("mqtt_topic") else ""
                ui.html(
                    f'<div class="ite-asset-top">'
                    f'<div><div class="ite-asset-name">{ui.esc(twin["display_name"])}</div>'
                    f'<div class="ite-asset-id">{ui.esc(tid)}</div></div>'
                    f'{status_pill}</div>'
                    f'<div class="ite-asset-foot">'
                    f'<span>latest {ui.esc(spec["metric"])}: {ui.esc(cur_text)}</span>'
                    f'<span>limit {ui.esc(spec["threshold"])} {ui.esc(spec["unit"])}</span>'
                    f'</div>'
                    f'<div class="ite-faint ite-mono" style="margin-top:.2rem;overflow:hidden;text-overflow:ellipsis;white-space:nowrap;">'
                    f'{ui.esc(ui.short_list(twin.get("inferred_classes") or [], 3))}{ui.esc(topic_line)}</div>'
                )

                slider_key = f"slider_{tid}_{spec['metric']}"
                if slider_key in st.session_state:
                    cur_slider = float(st.session_state[slider_key])
                    if cur_slider < float(spec["min"]) or cur_slider > float(spec["max"]):
                        st.session_state.pop(slider_key, None)

                val = st.slider(
                    f"{spec['metric']} ({spec['unit']})",
                    min_value=float(spec["min"]),
                    max_value=float(spec["max"]),
                    value=float(spec["default"]),
                    key=slider_key,
                )

                a1, a2, a3 = st.columns(3)
                if a1.button("Send", key=f"send_{tid}", type="primary", width="stretch"):
                    res = submit_telemetry_reading(
                        thing_id=tid,
                        metric=spec["metric"],
                        value=float(val),
                        unit=spec["unit"],
                        mqtt_publish=mqtt_enabled,
                        mqtt_host=mqtt_host,
                        mqtt_port=int(mqtt_port),
                    )
                    _record_feed(res)
                    st.rerun()

                if a2.button("Breach", key=f"breach_{tid}", width="stretch"):
                    res = submit_telemetry_reading(
                        thing_id=tid,
                        metric=spec["metric"],
                        value=float(spec["breach"]),
                        unit=spec["unit"],
                        mqtt_publish=mqtt_enabled,
                        mqtt_host=mqtt_host,
                        mqtt_port=int(mqtt_port),
                    )
                    _record_feed(res)
                    st.rerun()

                if a3.button(f"Corrupt ({spec['corrupt']:g})", key=f"corrupt_{tid}", width="stretch"):
                    res = submit_telemetry_reading(
                        thing_id=tid,
                        metric=spec["metric"],
                        value=float(spec["corrupt"]),
                        unit=spec["unit"],
                        mqtt_publish=False,
                    )
                    _record_feed(res)
                    st.rerun()

# Live Runtime SHACL Gate 2 Audit Feed
feed = st.session_state.get("gate2_feed") or []
ui.section("Runtime SHACL Gate 2 log", f"{len(feed)} event(s)")
if feed:
    rows_html = "".join(
        f'<div class="ite-feed-row">'
        f'<div class="ite-feed-time">{ui.esc(item["time"])}</div>'
        f'<div><div class="ite-feed-a">{ui.esc(item["thing_id"])} · {ui.esc(item["metric"])} = {ui.esc(item["value"])}</div>'
        f'<div class="ite-feed-d">{ui.esc(item["detail"])}</div></div>'
        f'<div>{ui.pill(item["status"], item["tone"])}</div>'
        f'</div>'
        for item in feed[:25]
    )
    ui.html(f'<div class="ite-feed">{rows_html}</div>')
    st.write("")
    if st.button("Clear log", key="clear_gate2_feed"):
        st.session_state["gate2_feed"] = []
        st.rerun()
else:
    ui.empty_state(
        "No telemetry events yet",
        "Send a reading, trigger a threshold breach, or inject a corrupt value on any card above to inspect Gate 2 decisions.",
    )
