"""Industrial Twin Engine — Streamlit entrypoint and page router.

Run with:
    streamlit run streamlit_app/app.py
"""

from __future__ import annotations

from pathlib import Path
import sys

import streamlit as st

_APP_DIR = Path(__file__).resolve().parent
if str(_APP_DIR) not in sys.path:
    sys.path.insert(0, str(_APP_DIR))

from ui import inject_css, render_sidebar  # noqa: E402

st.set_page_config(
    page_title="Industrial Twin Engine",
    layout="wide",
    initial_sidebar_state="expanded",
)
st.session_state["_ite_routed"] = True
inject_css()

navigation = st.navigation(
    [
        st.Page("views/overview.py", title="Overview", icon=":material/space_dashboard:", default=True),
        st.Page("pages/1_Onboarding_Studio.py", title="Onboarding", icon=":material/account_tree:", url_path="onboarding"),
        st.Page("pages/2_Telemetry_Simulator.py", title="Telemetry", icon=":material/sensors:", url_path="telemetry"),
        st.Page("pages/3_Live_Operations_Dashboard.py", title="Operations", icon=":material/monitoring:", url_path="operations"),
    ]
)
render_sidebar()
navigation.run()
