"""Design system for the Industrial Twin Engine Streamlit suite.

One restrained palette (graphite surfaces, a single light accent, and three
status colors), Inter for text, JetBrains Mono for data, and a handful of
reusable components so every screen reads the same way.
"""

from __future__ import annotations

from html import escape
import os
from typing import Any, Iterable, Sequence

import altair as alt
import pandas as pd
import streamlit as st

TEXT = "#E6E8EB"
MUTED = "#8C939E"
FAINT = "#5F6672"
BORDER = "#252A31"
BORDER_STRONG = "#323842"
OK = "#3FB47F"
WARN = "#E3A23B"
CRIT = "#E5534B"
INFO = "#6EA8FE"

_CSS = """
<style>
@import url('https://fonts.googleapis.com/css2?family=Inter:wght@400;500;600;700&family=JetBrains+Mono:wght@400;500&display=swap');
:root {
  --ite-bg:#0D0F12; --ite-surface:#14171B; --ite-surface-2:#1A1E23;
  --ite-border:#252A31; --ite-border-strong:#323842;
  --ite-text:#E6E8EB; --ite-muted:#8C939E; --ite-faint:#5F6672;
  --ite-ok:#3FB47F; --ite-warn:#E3A23B; --ite-crit:#E5534B; --ite-info:#6EA8FE;
  --ite-mono:'JetBrains Mono', ui-monospace, SFMono-Regular, Menlo, Consolas, monospace;
  --ite-sans:'Inter', -apple-system, 'Segoe UI', Roboto, sans-serif;
}
html, body, .stApp, .stMarkdown, button, input, textarea, select, label { font-family: var(--ite-sans); }
.stApp { background: var(--ite-bg); }
[data-testid="stHeader"] { background: transparent; }
.block-container { padding-top: 2.4rem; padding-bottom: 4rem; max-width: 1360px; }
#MainMenu, footer { visibility: hidden; }

[data-testid="stSidebar"] { background: #0A0C0E; border-right: 1px solid var(--ite-border); }
[data-testid="stSidebarNav"] a { border-radius: 6px; }
[data-testid="stSidebarNav"] a span { font-size: .86rem; }

[data-testid="stWidgetLabel"] p { font-size: .76rem; color: var(--ite-muted); font-weight: 500; }
.stButton > button, .stDownloadButton > button, [data-testid="stPopover"] button {
  border-radius: 6px; border: 1px solid var(--ite-border-strong); background: var(--ite-surface-2);
  color: var(--ite-text); font-weight: 500; font-size: .84rem; min-height: 2.15rem; box-shadow: none;
  transition: border-color .12s ease, background .12s ease;
}
.stButton > button:hover, .stDownloadButton > button:hover { border-color: #4A515C; background: #20252B; color: var(--ite-text); }
.stButton > button:focus:not(:active) { border-color: #4A515C; color: var(--ite-text); }
[data-testid="stBaseButton-primary"] { background: #E6E8EB !important; border-color: #E6E8EB !important; }
[data-testid="stBaseButton-primary"], [data-testid="stBaseButton-primary"] p { color: #0D0F12 !important; }
[data-testid="stBaseButton-primary"]:hover { background: #FFFFFF !important; border-color: #FFFFFF !important; }

.stTabs [data-baseweb="tab-list"] { gap: 1.6rem; border-bottom: 1px solid var(--ite-border); }
.stTabs [data-baseweb="tab"] { padding: .55rem 0; height: auto; background: transparent; }
.stTabs [data-baseweb="tab"] p { font-size: .86rem; color: var(--ite-muted); }
.stTabs [aria-selected="true"] p { color: var(--ite-text); font-weight: 500; }
.stTabs [data-baseweb="tab-highlight"] { background: var(--ite-text); height: 1px; }
.stTabs [data-baseweb="tab-border"] { display: none; }

[data-testid="stVerticalBlockBorderWrapper"] { border-color: var(--ite-border) !important; border-radius: 8px; }
[data-testid="stExpander"] details { border: 1px solid var(--ite-border); border-radius: 8px; background: var(--ite-surface); }
[data-testid="stExpander"] summary p { font-size: .86rem; }
[data-testid="stDataFrame"] { border: 1px solid var(--ite-border); border-radius: 8px; }
[data-testid="stAlert"] { border-radius: 6px; }
hr { border-color: var(--ite-border) !important; margin: 1.6rem 0 !important; }

.ite-head { margin: 0 0 1.8rem 0; }
.ite-eyebrow { font-family: var(--ite-mono); font-size: .7rem; letter-spacing: .14em; text-transform: uppercase; color: var(--ite-faint); margin-bottom: .5rem; }
.ite-title { font-size: 1.7rem; font-weight: 600; letter-spacing: -.02em; color: var(--ite-text); line-height: 1.2; }
.ite-desc { color: var(--ite-muted); font-size: .92rem; margin-top: .45rem; max-width: 720px; line-height: 1.55; }

.ite-section { display: flex; align-items: baseline; justify-content: space-between; gap: 1rem;
  margin: 1.8rem 0 .8rem; padding-bottom: .55rem; border-bottom: 1px solid var(--ite-border); }
.ite-section-title { font-size: .92rem; font-weight: 600; color: var(--ite-text); }
.ite-section-meta { font-size: .74rem; color: var(--ite-faint); font-family: var(--ite-mono); }

.ite-kpis { display: grid; grid-template-columns: repeat(var(--n), minmax(0, 1fr)); border: 1px solid var(--ite-border);
  border-radius: 8px; background: var(--ite-surface); overflow: hidden; }
.ite-kpi { padding: .95rem 1.15rem; border-right: 1px solid var(--ite-border); min-width: 0; }
.ite-kpi:last-child { border-right: none; }
.ite-kpi-label { font-size: .7rem; color: var(--ite-muted); text-transform: uppercase; letter-spacing: .09em; font-weight: 500; }
.ite-kpi-value { font-family: var(--ite-mono); font-size: 1.5rem; font-weight: 500; color: var(--ite-text); margin-top: .35rem; white-space: nowrap; overflow: hidden; text-overflow: ellipsis; }
.ite-kpi-sub { font-size: .74rem; color: var(--ite-faint); margin-top: .2rem; }

.tone-ok { color: var(--ite-ok) !important; } .tone-warn { color: var(--ite-warn) !important; }
.tone-crit { color: var(--ite-crit) !important; } .tone-info { color: var(--ite-info) !important; }

.ite-pill { display: inline-flex; align-items: center; gap: .4rem; font-size: .7rem; font-weight: 500; line-height: 1.4;
  padding: .1rem .5rem; border-radius: 4px; border: 1px solid var(--ite-border-strong); color: var(--ite-muted); white-space: nowrap; }
.ite-pill::before { content: ""; width: 6px; height: 6px; border-radius: 50%; background: currentColor; }
.ite-pill.ok { color: var(--ite-ok); border-color: rgba(63,180,127,.35); }
.ite-pill.warn { color: var(--ite-warn); border-color: rgba(227,162,59,.35); }
.ite-pill.crit { color: var(--ite-crit); border-color: rgba(229,83,75,.4); }
.ite-pill.info { color: var(--ite-info); border-color: rgba(110,168,254,.35); }
.ite-pill.plain::before { display: none; }

.ite-mono { font-family: var(--ite-mono); }
.ite-muted { color: var(--ite-muted); }
.ite-note { color: var(--ite-muted); font-size: .84rem; line-height: 1.55; }
.ite-faint { color: var(--ite-faint); font-size: .76rem; }

.ite-bar { height: 4px; background: var(--ite-border); border-radius: 2px; overflow: hidden; }
.ite-bar > span { display: block; height: 100%; background: var(--ite-text); }
.ite-bar.ok > span { background: var(--ite-ok); } .ite-bar.warn > span { background: var(--ite-warn); } .ite-bar.crit > span { background: var(--ite-crit); }

.ite-grid { display: grid; grid-template-columns: repeat(auto-fill, minmax(250px, 1fr)); gap: .75rem; }
.ite-asset { border: 1px solid var(--ite-border); border-radius: 8px; background: var(--ite-surface); padding: .9rem 1rem .85rem; }
.ite-asset.alert { border-color: rgba(229,83,75,.5); }
.ite-asset-top { display: flex; justify-content: space-between; align-items: flex-start; gap: .6rem; }
.ite-asset-name { font-size: .88rem; font-weight: 600; color: var(--ite-text); }
.ite-asset-id { font-family: var(--ite-mono); font-size: .7rem; color: var(--ite-faint); margin-top: .18rem; word-break: break-all; }
.ite-asset-value { font-family: var(--ite-mono); font-size: 1.35rem; color: var(--ite-text); margin: .8rem 0 .55rem; }
.ite-asset-value small { font-size: .76rem; color: var(--ite-muted); margin-left: .3rem; }
.ite-asset-foot { display: flex; justify-content: space-between; gap: .5rem; font-size: .7rem; color: var(--ite-faint); margin-top: .5rem; font-family: var(--ite-mono); }

.ite-kv { display: grid; grid-template-columns: minmax(120px, 34%) 1fr; row-gap: .5rem; column-gap: 1rem; margin: 0; }
.ite-kv dt { color: var(--ite-muted); font-size: .8rem; }
.ite-kv dd { margin: 0; color: var(--ite-text); font-family: var(--ite-mono); font-size: .78rem; word-break: break-word; }

.ite-feed { border: 1px solid var(--ite-border); border-radius: 8px; background: var(--ite-surface); }
.ite-feed-row { display: grid; grid-template-columns: 58px 1fr auto; gap: .6rem; padding: .6rem .85rem; border-bottom: 1px solid var(--ite-border); align-items: start; }
.ite-feed-row:last-child { border-bottom: none; }
.ite-feed-time { font-family: var(--ite-mono); color: var(--ite-faint); font-size: .7rem; padding-top: .12rem; }
.ite-feed-a { color: var(--ite-text); font-size: .8rem; font-weight: 500; }
.ite-feed-d { color: var(--ite-faint); font-size: .72rem; margin-top: .12rem; font-family: var(--ite-mono); word-break: break-word; }
.ite-empty { border: 1px dashed var(--ite-border-strong); border-radius: 8px; padding: 1.4rem 1.2rem; color: var(--ite-muted); font-size: .84rem; }
.ite-empty b { color: var(--ite-text); font-weight: 600; display: block; margin-bottom: .25rem; }

.ite-alerts { border: 1px solid rgba(229,83,75,.3); border-left: 2px solid var(--ite-crit); border-radius: 6px; background: rgba(229,83,75,.05); padding: .75rem 1rem; margin: 1rem 0 0; }
.ite-alerts-title { font-size: .76rem; font-weight: 600; color: var(--ite-crit); text-transform: uppercase; letter-spacing: .08em; margin-bottom: .4rem; }
.ite-alerts-row { display: flex; justify-content: space-between; gap: 1rem; font-size: .8rem; padding: .2rem 0; color: var(--ite-text); }
.ite-alerts-row span:last-child { font-family: var(--ite-mono); color: var(--ite-crit); }

.ite-steps { display: grid; grid-template-columns: repeat(var(--n), minmax(0, 1fr)); border: 1px solid var(--ite-border); border-radius: 8px; overflow: hidden; background: var(--ite-surface); }
.ite-step { padding: .75rem 1rem; border-right: 1px solid var(--ite-border); min-width: 0; }
.ite-step:last-child { border-right: none; }
.ite-step-n { font-family: var(--ite-mono); font-size: .66rem; color: var(--ite-faint); letter-spacing: .08em; }
.ite-step-t { font-size: .84rem; font-weight: 500; color: var(--ite-text); margin-top: .2rem; display: flex; align-items: center; gap: .45rem; }
.ite-step-t i { width: 7px; height: 7px; border-radius: 50%; display: inline-block; background: var(--ite-faint); }
.ite-step-t i.ok { background: var(--ite-ok); } .ite-step-t i.warn { background: var(--ite-warn); } .ite-step-t i.crit { background: var(--ite-crit); }
.ite-step-s { font-size: .72rem; color: var(--ite-muted); margin-top: .15rem; white-space: nowrap; overflow: hidden; text-overflow: ellipsis; }

.ite-card { border: 1px solid var(--ite-border); border-radius: 8px; background: var(--ite-surface); padding: 1.1rem 1.2rem 1rem; min-height: 150px; }
.ite-card-n { font-family: var(--ite-mono); font-size: .7rem; color: var(--ite-faint); }
.ite-card-t { font-size: .98rem; font-weight: 600; margin: .4rem 0 .4rem; color: var(--ite-text); }
.ite-card-d { font-size: .83rem; color: var(--ite-muted); line-height: 1.55; }

.ite-side-brand { font-weight: 600; font-size: .92rem; color: var(--ite-text); letter-spacing: -.01em; }
.ite-side-ver { font-family: var(--ite-mono); font-size: .68rem; color: var(--ite-faint); margin-top: .15rem; }
.ite-side-stats { margin: .9rem 0 .8rem; border-top: 1px solid var(--ite-border); padding-top: .75rem; }
.ite-side-row { display: flex; justify-content: space-between; gap: .75rem; font-size: .78rem; padding: .22rem 0; color: var(--ite-muted); }
.ite-side-row b { font-family: var(--ite-mono); font-weight: 500; color: var(--ite-text); text-align: right; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
.ite-live { display: flex; align-items: center; gap: .6rem; margin-bottom: .75rem; }
.ite-nav { display: flex; flex-direction: column; gap: .25rem; margin: 0 0 1rem 0; padding-bottom: .9rem; border-bottom: 1px solid var(--ite-border); }
.ite-nav-item { display: flex; align-items: center; justify-content: space-between; gap: .5rem; padding: .45rem .65rem;
  border-radius: 6px; text-decoration: none !important; color: var(--ite-muted) !important; font-size: .85rem; font-weight: 500;
  transition: background .12s ease, color .12s ease; }
.ite-nav-item:hover { background: var(--ite-surface-2); color: var(--ite-text) !important; }
.ite-nav-item.active { background: #262A30; color: var(--ite-text) !important; }
.ite-nav-port { font-family: var(--ite-mono); font-size: .7rem; color: var(--ite-faint); }
.ite-nav-item.active .ite-nav-port { color: var(--ite-muted); }
</style>
"""


APPS: tuple[dict[str, Any], ...] = (
    {"key": "overview", "title": "Overview", "script": "views/overview.py", "env": "ITE_OVERVIEW_PORT", "default_port": 8501},
    {"key": "onboarding", "title": "Onboarding", "script": "pages/1_Onboarding_Studio.py", "env": "ITE_ONBOARDING_PORT", "default_port": 8502},
    {"key": "telemetry", "title": "Telemetry", "script": "pages/2_Telemetry_Simulator.py", "env": "ITE_TELEMETRY_PORT", "default_port": 8503},
    {"key": "operations", "title": "Operations", "script": "pages/3_Live_Operations_Dashboard.py", "env": "ITE_OPERATIONS_PORT", "default_port": 8504},
)
_APPS_BY_KEY = {spec["key"]: spec for spec in APPS}


def app_port(app_key: str) -> int:
    spec = _APPS_BY_KEY[app_key]
    raw = os.getenv(spec["env"])
    try:
        return int(raw) if raw else int(spec["default_port"])
    except ValueError:
        return int(spec["default_port"])


def app_url(app_key: str) -> str:
    host = os.getenv("ITE_UI_HOST", "127.0.0.1")
    return f"http://{host}:{app_port(app_key)}"


def nav_link(app_key: str, label: str, *, icon: str = ":material/arrow_forward:") -> None:
    """Link to another screen: internal route in single-port mode, dedicated port URL in multi-port mode."""
    spec = _APPS_BY_KEY[app_key]
    try:
        if st.session_state.get("_ite_routed"):
            st.page_link(spec["script"], label=label, icon=icon)
        else:
            st.page_link(app_url(app_key), label=f"{label} (:{app_port(app_key)})", icon=icon)
    except Exception:
        pass


def esc(value: Any) -> str:
    return escape("" if value is None else str(value))


def inject_css() -> None:
    st.markdown(_CSS, unsafe_allow_html=True)


def page_setup(title: str, app_key: str | None = None) -> None:
    """Configure a page. When run standalone on its own port, applies styling and renders the sidebar."""
    try:
        st.set_page_config(
            page_title=f"{title} · Industrial Twin Engine",
            layout="wide",
            initial_sidebar_state="expanded",
        )
    except Exception:
        pass
    if not st.session_state.get("_ite_routed"):
        inject_css()
        render_sidebar(active_app=app_key or title.lower())


def html(markup: str) -> None:
    st.markdown(markup, unsafe_allow_html=True)


def page_header(eyebrow: str, title: str, description: str | None = None) -> None:
    desc = f'<div class="ite-desc">{esc(description)}</div>' if description else ""
    html(f'<div class="ite-head"><div class="ite-eyebrow">{esc(eyebrow)}</div><div class="ite-title">{esc(title)}</div>{desc}</div>')


def section(title: str, meta: str | None = None) -> None:
    meta_html = f'<span class="ite-section-meta">{esc(meta)}</span>' if meta else ""
    html(f'<div class="ite-section"><span class="ite-section-title">{esc(title)}</span>{meta_html}</div>')


def kpi_strip(items: Sequence[dict[str, Any]]) -> None:
    cells = []
    for item in items:
        tone = f" tone-{item['tone']}" if item.get("tone") else ""
        sub = f'<div class="ite-kpi-sub">{esc(item["sub"])}</div>' if item.get("sub") else ""
        cells.append(
            f'<div class="ite-kpi"><div class="ite-kpi-label">{esc(item["label"])}</div>'
            f'<div class="ite-kpi-value{tone}">{esc(item["value"])}</div>{sub}</div>'
        )
    html(f'<div class="ite-kpis" style="--n:{len(items)}">{"".join(cells)}</div>')


def steps(items: Sequence[tuple[str, str, str]]) -> None:
    """Render a horizontal pipeline strip: (title, subtitle, tone) per step."""
    cells = []
    for idx, (title, sub, tone) in enumerate(items, start=1):
        cells.append(
            f'<div class="ite-step"><div class="ite-step-n">{idx:02d}</div>'
            f'<div class="ite-step-t"><i class="{esc(tone)}"></i>{esc(title)}</div>'
            f'<div class="ite-step-s">{esc(sub)}</div></div>'
        )
    html(f'<div class="ite-steps" style="--n:{len(items)}">{"".join(cells)}</div>')


def pill(text: str, tone: str = "") -> str:
    return f'<span class="ite-pill {esc(tone)}">{esc(text)}</span>'


def bar(fraction: float, tone: str = "") -> str:
    pct = max(0.0, min(1.0, float(fraction))) * 100
    return f'<div class="ite-bar {esc(tone)}"><span style="width:{pct:.1f}%"></span></div>'


def kv(pairs: Iterable[tuple[str, Any]]) -> str:
    rows = "".join(f"<dt>{esc(k)}</dt><dd>{esc(v) if v not in (None, '', []) else '—'}</dd>" for k, v in pairs)
    return f'<dl class="ite-kv">{rows}</dl>'


def empty_state(title: str, body: str) -> None:
    html(f'<div class="ite-empty"><b>{esc(title)}</b>{esc(body)}</div>')


def tier_tone(tier: str | None) -> str:
    low = str(tier or "").lower()
    return {"critical": "crit", "high": "warn", "medium": "info"}.get(low, "")


def utilization_tone(fraction: float, threshold_fraction: float = 0.85) -> str:
    if fraction >= threshold_fraction:
        return "crit"
    if fraction >= threshold_fraction * 0.85:
        return "warn"
    return "ok"


def short_list(values: Iterable[Any], limit: int = 4) -> str:
    items = [str(v) for v in values if v]
    if not items:
        return "—"
    extra = len(items) - limit
    return ", ".join(items[:limit]) + (f" +{extra}" if extra > 0 else "")


def line_chart(
    df: pd.DataFrame,
    *,
    x: str,
    y: str,
    y_title: str = "",
    threshold: float | None = None,
    height: int = 240,
    temporal: bool = True,
) -> None:
    """Quiet single-series chart with an optional dashed threshold line."""
    x_enc = alt.X(f"{x}:{'T' if temporal else 'Q'}", title=None)
    base = alt.Chart(df).encode(
        x=x_enc,
        y=alt.Y(f"{y}:Q", title=y_title or None, scale=alt.Scale(zero=False)),
        tooltip=[alt.Tooltip(f"{x}:{'T' if temporal else 'Q'}"), alt.Tooltip(f"{y}:Q", format=",.2f")],
    )
    layers = [base.mark_line(color=TEXT, strokeWidth=1.4), base.mark_circle(color=TEXT, size=16)]
    if threshold is not None:
        layers.append(
            alt.Chart(pd.DataFrame({"threshold": [threshold]}))
            .mark_rule(color=CRIT, strokeDash=[4, 4], strokeWidth=1)
            .encode(y="threshold:Q")
        )
    chart = (
        alt.layer(*layers)
        .properties(height=height)
        .configure_axis(
            gridColor=BORDER,
            domainColor=BORDER_STRONG,
            tickColor=BORDER_STRONG,
            labelColor=MUTED,
            titleColor=MUTED,
            labelFont="Inter",
            titleFont="Inter",
            labelFontSize=11,
            titleFontSize=11,
            titleFontWeight=500,
        )
        .configure_view(strokeWidth=0)
        .configure(background="transparent")
    )
    st.altair_chart(chart, width="stretch", theme=None)


def render_sidebar(active_app: str | None = None) -> None:
    """Port navigation (in standalone mode), brand block, catalog status, and a single maintenance action."""
    from helpers import get_sql_connector  # local import avoids a cycle at module load

    from industrial_twin_engine import __version__

    store = get_sql_connector()
    twins = store.list_twins()
    latest = store.get_latest_telemetry_by_thing()
    alerts = sum(1 for metrics in latest.values() for r in metrics.values() if r.get("alert_active"))
    industries = sorted({t["industry"] for t in twins})

    with st.sidebar:
        if not st.session_state.get("_ite_routed"):
            nav_items = []
            for spec in APPS:
                is_active = spec["key"] == active_app
                cls = "ite-nav-item active" if is_active else "ite-nav-item"
                url = app_url(spec["key"])
                port = app_port(spec["key"])
                nav_items.append(
                    f'<a class="{cls}" href="{esc(url)}" target="_self">'
                    f'<span>{esc(spec["title"])}</span>'
                    f'<span class="ite-nav-port">:{port}</span></a>'
                )
            html(f'<nav class="ite-nav">{"".join(nav_items)}</nav>')

        rows = [
            ("Digital twins", str(len(twins)), ""),
            ("Active alerts", str(alerts), "tone-crit" if alerts else ""),
            ("Industries", ", ".join(industries) if industries else "none", ""),
            ("Catalog", store.db_path.name, ""),
        ]
        rows_html = "".join(
            f'<div class="ite-side-row"><span>{esc(k)}</span><b class="{cls}" title="{esc(v)}">{esc(v)}</b></div>'
            for k, v, cls in rows
        )
        html(
            '<div class="ite-side-brand">Industrial Twin Engine</div>'
            f'<div class="ite-side-ver">v{esc(__version__)} · core ontology 1.0.0 (locked)</div>'
            f'<div class="ite-side-stats">{rows_html}</div>'
        )
        if twins and st.button("Clear catalog", key="sidebar_clear_sql", width="stretch"):
            store.clear_all()
            for key in ("last_onboarding_result", "gate2_feed", "last_live_snapshot"):
                st.session_state.pop(key, None)
            st.rerun()
