"""
app.py - Streamlit dashboard for the Screen-Time Analyser.

Run with:  streamlit run app.py

All data logic lives in analyser.py; this file only handles the UI:
sidebar controls, KPI cards, charts, tables and the Smart 2-Week Goal Engine.
"""

from __future__ import annotations

import html
import inspect
import subprocess
import sys
from pathlib import Path
from typing import Dict, Iterable

import streamlit as st

if __name__ == "__main__" and not st.runtime.exists():
    # Allow running directly via VS Code's "Run Python File" button (`python app.py`)
    try:
        code = subprocess.call(
            [sys.executable, "-m", "streamlit", "run", str(Path(__file__).resolve()), *sys.argv[1:]]
        )
    except KeyboardInterrupt:
        code = 0
    raise SystemExit(code)

import pandas as pd
import plotly.express as px
import plotly.graph_objects as go

import analyser as an

# --------------------------------------------------------------------------- #
# Page setup & styling
# --------------------------------------------------------------------------- #

st.set_page_config(
    page_title="Screen-Time Analyser",
    page_icon="📱",
    layout="wide",
    initial_sidebar_state="expanded",
)

CUSTOM_CSS = """
<style>
/* Tighten overall top spacing & give a sleek modern typography feel */
.block-container {
    padding-top: 1.5rem;
    padding-bottom: 2.5rem;
    max-width: 1400px;
}

/* Subtle top accent bar */
header[data-testid="stHeader"] {
    background: rgba(11, 17, 32, 0.75);
    backdrop-filter: blur(12px);
}

/* Sidebar polish */
section[data-testid="stSidebar"] {
    background: linear-gradient(180deg, #0F172A 0%, #0B1120 100%);
    border-right: 1px solid rgba(148, 163, 184, 0.14);
}

/* Hero banner */
.hero-banner {
    background: linear-gradient(135deg, rgba(99, 102, 241, 0.18) 0%, rgba(16, 185, 129, 0.10) 55%, rgba(15, 23, 42, 0.90) 100%);
    border: 1px solid rgba(99, 102, 241, 0.32);
    border-radius: 18px;
    padding: 1.4rem 1.75rem;
    margin-bottom: 1.25rem;
    box-shadow: 0 12px 32px rgba(0, 0, 0, 0.25);
}
.hero-title {
    font-size: 2rem;
    font-weight: 800;
    letter-spacing: -0.02em;
    margin: 0 0 0.35rem 0;
    background: linear-gradient(90deg, #F8FAFC 0%, #A5B4FC 55%, #5EEAD4 100%);
    -webkit-background-clip: text;
    -webkit-text-fill-color: transparent;
}
.hero-subtitle {
    color: #CBD5E1;
    font-size: 0.98rem;
    margin: 0;
}
.pill-row {
    display: flex;
    flex-wrap: wrap;
    gap: 0.5rem;
    margin-top: 0.85rem;
}
.info-pill {
    display: inline-flex;
    align-items: center;
    gap: 0.35rem;
    background: rgba(15, 23, 42, 0.72);
    border: 1px solid rgba(148, 163, 184, 0.22);
    border-radius: 999px;
    padding: 0.28rem 0.78rem;
    font-size: 0.82rem;
    color: #E2E8F0;
}

/* Glassmorphic KPI metric cards */
[data-testid="stMetric"] {
    background: linear-gradient(145deg, rgba(30, 41, 59, 0.65), rgba(15, 23, 42, 0.85));
    border: 1px solid rgba(148, 163, 184, 0.18);
    border-radius: 16px;
    padding: 16px 20px;
    box-shadow: 0 6px 20px rgba(0, 0, 0, 0.18);
    transition: transform 0.18s ease, border-color 0.18s ease;
}
[data-testid="stMetric"]:hover {
    transform: translateY(-2px);
    border-color: rgba(99, 102, 241, 0.5);
}
[data-testid="stMetricLabel"] {
    font-size: 0.84rem !important;
    color: #94A3B8 !important;
    font-weight: 600 !important;
    text-transform: uppercase;
    letter-spacing: 0.04em;
}
[data-testid="stMetricValue"] {
    font-size: 1.85rem !important;
    font-weight: 700 !important;
    color: #F8FAFC !important;
}

/* Focus vs Distraction bar */
.focus-card {
    background: rgba(17, 24, 39, 0.75);
    border: 1px solid rgba(148, 163, 184, 0.16);
    border-radius: 14px;
    padding: 0.9rem 1.2rem;
    margin: 0.9rem 0 1.1rem 0;
}
.focus-header {
    display: flex;
    justify-content: space-between;
    align-items: center;
    flex-wrap: wrap;
    gap: 0.5rem;
    font-size: 0.88rem;
    margin-bottom: 0.55rem;
    color: #E2E8F0;
}
.focus-track {
    height: 10px;
    width: 100%;
    border-radius: 999px;
    background: rgba(244, 63, 94, 0.28);
    overflow: hidden;
    display: flex;
}
.focus-fill {
    height: 100%;
    background: linear-gradient(90deg, #10B981, #22D3EE);
    border-radius: 999px 0 0 999px;
}
.distract-fill {
    height: 100%;
    background: linear-gradient(90deg, #6366F1, #F43F5E);
}

/* Styled tabs */
.stTabs [data-baseweb="tab-list"] {
    gap: 8px;
    background: rgba(15, 23, 42, 0.65);
    padding: 6px;
    border-radius: 14px;
    border: 1px solid rgba(148, 163, 184, 0.14);
}
.stTabs [data-baseweb="tab"] {
    border-radius: 10px;
    padding: 8px 18px;
    font-weight: 600;
    color: #94A3B8;
}
.stTabs [aria-selected="true"] {
    background: linear-gradient(135deg, #6366F1, #4F46E5) !important;
    color: #FFFFFF !important;
}

/* Feature cards on welcome screen */
.feature-card {
    background: linear-gradient(155deg, rgba(30, 41, 59, 0.62), rgba(15, 23, 42, 0.85));
    border: 1px solid rgba(148, 163, 184, 0.18);
    border-radius: 16px;
    padding: 1.25rem 1.35rem;
    height: 100%;
}
.feature-icon {
    font-size: 1.65rem;
    margin-bottom: 0.45rem;
}
.feature-title {
    font-size: 1.05rem;
    font-weight: 700;
    color: #F8FAFC;
    margin-bottom: 0.35rem;
}
.feature-desc {
    font-size: 0.88rem;
    color: #94A3B8;
    line-height: 1.5;
    margin: 0;
}

/* Goal app cap cards */
.goal-card {
    background: linear-gradient(150deg, rgba(30, 41, 59, 0.7), rgba(15, 23, 42, 0.92));
    border: 1px solid rgba(99, 102, 241, 0.3);
    border-radius: 16px;
    padding: 1.15rem 1.3rem;
    margin-bottom: 0.75rem;
}
.goal-card-top {
    display: flex;
    justify-content: space-between;
    align-items: center;
    margin-bottom: 0.5rem;
}
.goal-app-name {
    font-size: 1.18rem;
    font-weight: 700;
    color: #F8FAFC;
}
.goal-badge {
    background: rgba(16, 185, 129, 0.16);
    color: #34D399;
    border: 1px solid rgba(16, 185, 129, 0.35);
    border-radius: 999px;
    padding: 0.18rem 0.65rem;
    font-size: 0.78rem;
    font-weight: 600;
}
.goal-numbers {
    font-size: 1.55rem;
    font-weight: 800;
    color: #A5B4FC;
    margin: 0.25rem 0;
}
.goal-sub {
    font-size: 0.85rem;
    color: #94A3B8;
}

/* Action item cards */
.action-item {
    background: rgba(30, 41, 59, 0.45);
    border-left: 3px solid #6366F1;
    border-radius: 0 12px 12px 0;
    padding: 0.75rem 1rem;
    margin-bottom: 0.55rem;
    color: #E2E8F0;
    font-size: 0.93rem;
}
</style>
"""

st.markdown(CUSTOM_CSS, unsafe_allow_html=True)

SAMPLE_PATH = Path(__file__).parent / "sample_data.csv"
DB_PATH = Path(__file__).parent / "profiles.db"
CATEGORY_CHOICES = ["Social", "Entertainment", "Study", "Utility", "Gaming", "Other"]

# Cohesive palette & semantic category defaults so every chart uses consistent colours
PALETTE = [
    "#6366F1", "#22D3EE", "#F59E0B", "#10B981",
    "#F43F5E", "#A855F7", "#38BDF8", "#FB923C",
]
SEMANTIC_CATEGORY_COLORS = {
    "social": "#F43F5E",
    "entertainment": "#F59E0B",
    "gaming": "#A855F7",
    "study": "#10B981",
    "utility": "#38BDF8",
}
STATUS_COLORS = {
    "Within limit": "#10B981",
    "Close to limit (85%+)": "#F59E0B",
    "Over limit": "#F43F5E",
}

# --------------------------------------------------------------------------- #
# Small UI helpers
# --------------------------------------------------------------------------- #

_PLOTLY_HAS_WIDTH = "width" in inspect.signature(st.plotly_chart).parameters
_DF_HAS_WIDTH = "width" in inspect.signature(st.dataframe).parameters


def build_category_colors(categories: Iterable[str]) -> Dict[str, str]:
    """Assign each category a deterministic, consistent colour across all charts."""
    mapping: Dict[str, str] = {}
    fallback_idx = 0
    for cat in sorted(set(str(c) for c in categories)):
        key = cat.strip().lower()
        if key in SEMANTIC_CATEGORY_COLORS:
            mapping[cat] = SEMANTIC_CATEGORY_COLORS[key]
        else:
            mapping[cat] = PALETTE[fallback_idx % len(PALETTE)]
            fallback_idx += 1
    return mapping


def style_figure(fig: go.Figure) -> go.Figure:
    """Apply clean dark-glass Plotly styling so charts blend seamlessly."""
    fig.update_layout(
        template="plotly_dark",
        paper_bgcolor="rgba(0,0,0,0)",
        plot_bgcolor="rgba(0,0,0,0)",
        font=dict(family="sans-serif", color="#E2E8F0"),
        title_font=dict(size=16, color="#F8FAFC"),
        hoverlabel=dict(bgcolor="#0F172A", font_color="#F8FAFC", bordercolor="#475569"),
    )
    fig.update_xaxes(gridcolor="rgba(148, 163, 184, 0.12)", zerolinecolor="rgba(148, 163, 184, 0.16)")
    fig.update_yaxes(gridcolor="rgba(148, 163, 184, 0.12)", zerolinecolor="rgba(148, 163, 184, 0.16)")
    return fig


def show_chart(fig: go.Figure) -> None:
    """Render a Plotly figure full-width on both old and new Streamlit versions."""
    fig = style_figure(fig)
    if _PLOTLY_HAS_WIDTH:
        st.plotly_chart(fig, width="stretch")
    else:
        st.plotly_chart(fig, use_container_width=True)


def show_table(df: pd.DataFrame, **column_config) -> None:
    """Render a DataFrame full-width without the index."""
    if _DF_HAS_WIDTH:
        st.dataframe(df, hide_index=True, width="stretch", column_config=column_config or None)
    else:
        st.dataframe(df, hide_index=True, use_container_width=True, column_config=column_config or None)


def csv_button(df: pd.DataFrame, label: str, filename: str) -> None:
    """Small helper for 'download table as CSV' buttons."""
    st.download_button(
        label,
        df.to_csv(index=False).encode("utf-8"),
        file_name=filename,
        mime="text/csv",
    )


@st.cache_data(show_spinner=False)
def load_data(raw: bytes):
    """Parse + clean CSV bytes. Cached so reruns (slider moves) are instant."""
    return an.load_csv(raw)


@st.cache_resource
def get_live_tracker(db_path: str) -> an.LiveWindowTracker:
    """Singleton background tracker for live Windows app monitoring."""
    return an.LiveWindowTracker(db_path, interval=2)


# --------------------------------------------------------------------------- #
# Session state & Sidebar: data source
# --------------------------------------------------------------------------- #

an.ensure_preset_profiles(DB_PATH)
live_tracker = get_live_tracker(str(DB_PATH))

if "data_mode" not in st.session_state:
    st.session_state.data_mode = "Email Lookup (No CSV)"
if "active_email" not in st.session_state:
    st.session_state.active_email = "aarav@campus.edu"
if "uploader_key" not in st.session_state:
    st.session_state.uploader_key = 0

st.sidebar.markdown("## 📱 Screen-Time Analyser")
st.sidebar.caption("Personal phone-habit & focus analytics")
st.sidebar.divider()
st.sidebar.header("1. Data source")

mode_options = [
    "Email Lookup (No CSV)",
    "🟢 Live PC Tracker (No CSV)",
    "Sample Data",
    "Upload CSV",
]
data_mode = st.sidebar.radio(
    "Choose data source",
    mode_options,
    index=mode_options.index(st.session_state.data_mode),
    help="Look up by email, track your live Windows PC screen time, view sample data, or upload a CSV.",
)
if data_mode != st.session_state.data_mode:
    st.session_state.data_mode = data_mode
    st.rerun()

uploaded = None
if data_mode == "Upload CSV":
    uploaded = st.sidebar.file_uploader(
        "Upload your CSV",
        type=["csv"],
        key=f"uploader_{st.session_state.uploader_key}",
        help="Columns: Date (YYYY-MM-DD), App, Category, Minutes. Header case doesn't matter.",
    )
    if st.sidebar.button("Clear uploaded file", use_container_width=True):
        st.session_state.uploader_key += 1
        st.rerun()

if SAMPLE_PATH.exists():
    st.sidebar.download_button(
        "⬇️ Sample CSV template",
        SAMPLE_PATH.read_bytes(),
        file_name="sample_screen_time.csv",
        mime="text/csv",
        use_container_width=True,
    )

# Decide the data source based on selected mode.
raw_bytes, source_label = None, ""
if data_mode == "Email Lookup (No CSV)":
    st.markdown(
        """
        <div class="hero-banner">
            <h1 class="hero-title">📧 Screen Time by Email</h1>
            <p class="hero-subtitle">
                Enter any email address to view and manage its screen-time analytics directly — no CSV upload required.
            </p>
        </div>
        """,
        unsafe_allow_html=True,
    )

    with st.form("email_lookup_form"):
        ec1, ec2 = st.columns([3.5, 1.2])
        entered_email = ec1.text_input(
            "Email address",
            value=st.session_state.active_email,
            placeholder="e.g. aarav@campus.edu or yourname@gmail.com",
            label_visibility="collapsed",
        )
        lookup_clicked = ec2.form_submit_button(
            "🔍 Show Screen Time", type="primary", use_container_width=True
        )
        if lookup_clicked:
            clean_email = an.normalize_email(entered_email)
            if not an.is_valid_email(clean_email):
                st.error("Please enter a valid email address (e.g. name@example.com).")
            else:
                st.session_state.active_email = clean_email
                st.rerun()

    saved_emails = an.list_saved_emails(DB_PATH)
    if saved_emails:
        q1, q2 = st.columns([1.4, 3.6])
        q1.caption("Quick-pick saved profiles:")
        picked = q2.selectbox(
            "Saved email profiles",
            saved_emails,
            index=saved_emails.index(st.session_state.active_email)
            if st.session_state.active_email in saved_emails
            else 0,
            label_visibility="collapsed",
        )
        if picked != st.session_state.active_email:
            st.session_state.active_email = picked
            st.rerun()

    st.caption(
        "ℹ️ Stored locally in `profiles.db` (no CSV needed). New emails start with a generated 21-day demo profile "
        "you can customise or clear below — this does not pull private data from external Google/Apple accounts."
    )

    active_email = st.session_state.active_email
    email_df, profile_label, was_created = an.get_or_create_email_profile(active_email, DB_PATH)
    if was_created:
        st.success(f"Created local profile for **{active_email}** with 21 days of starter data.")

    with st.expander(f"➕ Log or edit screen time for {active_email}", expanded=email_df.empty):
        with st.form("email_entry_form", clear_on_submit=True):
            fc1, fc2, fc3, fc4, fc5 = st.columns([1.2, 1.4, 1.2, 1.0, 1.0])
            entry_date = fc1.date_input("Date", value=pd.Timestamp.today().date())
            entry_app = fc2.text_input("App name", placeholder="e.g. Instagram")
            entry_cat = fc3.selectbox("Category", CATEGORY_CHOICES)
            entry_mins = fc4.number_input("Minutes", min_value=0, max_value=1440, value=30, step=5)
            submitted = fc5.form_submit_button("➕ Add", type="primary", use_container_width=True)
            if submitted:
                clean_app = entry_app.strip()
                if not clean_app:
                    st.warning("Please enter an app name.")
                else:
                    an.add_email_entry(
                        active_email,
                        entry_date.strftime("%Y-%m-%d"),
                        clean_app,
                        entry_cat,
                        int(entry_mins),
                        DB_PATH,
                    )
                    st.rerun()

        editor_kwargs = {"width": "stretch"} if _DF_HAS_WIDTH else {"use_container_width": True}
        edited = st.data_editor(
            email_df,
            num_rows="dynamic",
            hide_index=True,
            key=f"email_editor_{active_email}",
            **editor_kwargs,
        )
        bc1, bc2, _ = st.columns([1.1, 1.1, 2.8])
        if bc1.button("💾 Save table edits", use_container_width=True):
            an.replace_email_entries(active_email, edited, DB_PATH)
            st.rerun()
        if bc2.button("🗑️ Clear all entries", use_container_width=True):
            an.clear_email_entries(active_email, DB_PATH)
            st.rerun()

    if email_df.empty:
        st.info(f"No entries yet for **{active_email}**. Add an app above to view charts and goals.")
        st.stop()

    raw_bytes = email_df.to_csv(index=False).encode("utf-8")
    source_label = f"{active_email} ({profile_label})"
elif data_mode == "🟢 Live PC Tracker (No CSV)":
    st.markdown(
        """
        <div class="hero-banner">
            <h1 class="hero-title">🟢 Live Windows PC Screen-Time Tracker</h1>
            <p class="hero-subtitle">
                Tracks your active Windows apps in real time and saves usage to local SQLite — zero CSV files needed.
            </p>
        </div>
        """,
        unsafe_allow_html=True,
    )

    if not live_tracker.is_running():
        live_tracker.start()

    lc1, lc2, lc3, lc4 = st.columns([1.2, 1.2, 1.2, 1.4])
    if lc1.button("▶️ Start / Resume", type="primary", use_container_width=True):
        live_tracker.start()
        st.rerun()
    if lc2.button("⏸️ Pause", use_container_width=True):
        live_tracker.stop()
        st.rerun()
    if lc3.button("🔄 Refresh Dashboard", use_container_width=True):
        st.rerun()
    if lc4.button("🗑️ Clear Live Log", use_container_width=True):
        an.clear_live_pc_entries(DB_PATH)
        st.rerun()

    @st.fragment(run_every=3)
    def render_live_monitor() -> None:
        running, current, last_poll = live_tracker.snapshot()
        live_table = an.get_live_pc_df(DB_PATH)
        status_badge = "🟢 Tracking Active" if running else "⏸️ Tracking Paused"
        if current is not None:
            app_now, cat_now, title_now = current
            active_text = f"**{app_now}** ({cat_now}) — `{title_now[:65]}`"
        else:
            active_text = (
                "No foreground desktop window detected yet "
                "(switch between apps or launch via VS Code ▶ / F5 for active desktop tracking)."
            )

        m1, m2 = st.columns([1.2, 2.8])
        m1.metric("Tracker status", status_badge, f"Polled: {last_poll:%H:%M:%S}" if last_poll else "Starting...", delta_color="off")
        with m2:
            st.info(f"**Current active window:** {active_text}")

        if not live_table.empty:
            today_str = pd.Timestamp.today().strftime("%Y-%m-%d")
            today_rows = live_table[live_table["Date"] == today_str].copy()
            if not today_rows.empty:
                today_rows["Live Duration"] = today_rows["Seconds"].apply(
                    lambda s: f"{int(s) // 60}m {int(s) % 60:02d}s"
                )
                st.caption("Live app timer (auto-updates every 3 seconds):")
                show_table(today_rows[["App", "Category", "Live Duration", "Seconds"]])

    render_live_monitor()

    live_df = an.get_live_pc_df(DB_PATH)
    if live_df.empty:
        st.warning(
            "No live PC screen time recorded yet. Keep the tracker running and switch between windows "
            "(for example VS Code, Chrome, YouTube, or Spotify), then click **🔄 Refresh Dashboard**. "
            "If you opened the background server instead of VS Code ▶ / F5, run from VS Code so Windows desktop focus is visible."
        )
        st.stop()

    raw_bytes = live_df[["Date", "App", "Category", "Minutes"]].to_csv(index=False).encode("utf-8")
    source_label = "Live Windows PC Tracker (SQLite)"
elif data_mode == "Sample Data":
    try:
        raw_bytes, source_label = SAMPLE_PATH.read_bytes(), "Sample student data (21 days)"
    except FileNotFoundError:
        st.error(
            "sample_data.csv was not found next to app.py. "
            "Place it in the same folder and reload."
        )
        st.stop()
elif uploaded is not None:
    raw_bytes, source_label = uploaded.getvalue(), f"Uploaded file: {uploaded.name}"

# --------------------------------------------------------------------------- #
# Welcome screen (Upload CSV mode before a file is chosen)
# --------------------------------------------------------------------------- #

if raw_bytes is None:
    st.markdown(
        """
        <div class="hero-banner">
            <h1 class="hero-title">📱 Screen-Time Analyser</h1>
            <p class="hero-subtitle">
                Upload a `.csv` file in the sidebar, or switch to <strong>Email Lookup (No CSV)</strong> /
                <strong>Sample Data</strong> to view your dashboard right away.
            </p>
        </div>
        """,
        unsafe_allow_html=True,
    )

    cta_left, cta_mid, cta_right = st.columns([1.5, 1.3, 2.2])
    with cta_left:
        if st.button("📧 Lookup by Email (No CSV)", type="primary", use_container_width=True):
            st.session_state.data_mode = "Email Lookup (No CSV)"
            st.rerun()
    with cta_mid:
        if st.button("🚀 View Sample Data", use_container_width=True):
            st.session_state.data_mode = "Sample Data"
            st.rerun()
    with cta_right:
        st.info("Or upload your `.csv` file in the left sidebar.")

    st.write("")
    f1, f2, f3 = st.columns(3)
    with f1:
        st.markdown(
            """
            <div class="feature-card">
                <div class="feature-icon">📊</div>
                <div class="feature-title">Rich Habit Visuals</div>
                <p class="feature-desc">Category breakdown, ranked app usage, daily limit trends, and Monday–Sunday rhythm charts.</p>
            </div>
            """,
            unsafe_allow_html=True,
        )
    with f2:
        st.markdown(
            """
            <div class="feature-card">
                <div class="feature-icon">🚨</div>
                <div class="feature-title">Daily Limit Guardrails</div>
                <p class="feature-desc">Set your daily screen-time budget and spot days that crossed the threshold or came within 15%.</p>
            </div>
            """,
            unsafe_allow_html=True,
        )
    with f3:
        st.markdown(
            """
            <div class="feature-card">
                <div class="feature-icon">🎯</div>
                <div class="feature-title">Smart 2-Week Goal Engine</div>
                <p class="feature-desc">Automatically targets your top 2 distraction apps while protecting Study &amp; Utility time.</p>
            </div>
            """,
            unsafe_allow_html=True,
        )

    st.write("")
    st.markdown("### 📄 Expected CSV format")
    show_table(
        pd.DataFrame(
            {
                "Date": ["2026-11-16", "2026-11-16", "2026-11-17"],
                "App": ["Instagram", "LeetCode", "YouTube"],
                "Category": ["Social", "Study", "Entertainment"],
                "Minutes": [45, 30, 60],
            }
        )
    )
    st.caption(
        "Categories can be anything (Social, Entertainment, Study, Utility, Gaming, ...). "
        "Study and Utility are never counted as distractions."
    )
    st.stop()

# --------------------------------------------------------------------------- #
# Load, validate, clean
# --------------------------------------------------------------------------- #

try:
    df_all, load_warnings = load_data(raw_bytes)
except an.DataValidationError as err:
    st.error(f"❌ Could not use this file: {err}")
    st.info("Fix the data and try again, or select **Email Lookup (No CSV)** / **Sample Data** in the sidebar.")
    st.stop()
except Exception as err:  # last-resort guard so users never see a raw traceback
    st.error(f"❌ Unexpected problem while reading the file: {err}")
    st.stop()

# --------------------------------------------------------------------------- #
# Sidebar: limit tracker, filters, goal settings
# --------------------------------------------------------------------------- #

st.sidebar.divider()
st.sidebar.header("2. Daily limit")
limit = st.sidebar.slider(
    "Daily screen-time limit (minutes)",
    30,
    720,
    an.DEFAULT_LIMIT_MINUTES,
    step=15,
)
st.sidebar.caption(f"⏱️ Target budget: **{an.fmt_minutes(limit)}** / day")

st.sidebar.divider()
st.sidebar.header("3. Filters & goals")
min_date, max_date = df_all["Date"].min().date(), df_all["Date"].max().date()
selection = st.sidebar.date_input(
    "Date range",
    value=(min_date, max_date),
    min_value=min_date,
    max_value=max_date,
)
# date_input returns a 1-tuple while the user is mid-selection; handle all shapes.
if isinstance(selection, (tuple, list)):
    start_date, end_date = (selection[0], selection[-1]) if selection else (min_date, max_date)
else:
    start_date = end_date = selection

reduction_pct = st.sidebar.slider(
    "Goal: reduce top distraction apps by (%)",
    5,
    50,
    int(an.DEFAULT_REDUCTION * 100),
    step=5,
)

df = df_all[
    (df_all["Date"] >= pd.Timestamp(start_date))
    & (df_all["Date"] <= pd.Timestamp(end_date))
]
if df.empty:
    st.warning("No data in the selected date range. Widen the range in the sidebar.")
    st.stop()

# --------------------------------------------------------------------------- #
# Header + KPI cards + Focus strip
# --------------------------------------------------------------------------- #

kpi = an.compute_kpis(df, limit)
daily = an.daily_totals(df)
focus = an.focus_breakdown(df)
cat_colors = build_category_colors(df["Category"].unique())

safe_source = html.escape(source_label)
date_span = f"{df['Date'].min():%d %b %Y} → {df['Date'].max():%d %b %Y}"

st.markdown(
    f"""
    <div class="hero-banner">
        <h1 class="hero-title">📱 Screen-Time Analyser</h1>
        <p class="hero-subtitle">Interactive habit breakdown, daily limit tracking, and personalised 7-day focus targets.</p>
        <div class="pill-row">
            <span class="info-pill">📂 {safe_source}</span>
            <span class="info-pill">📅 {date_span}</span>
            <span class="info-pill">🗓️ {kpi['days']} days · {len(df)} app logs</span>
            <span class="info-pill">🎯 Daily Limit: {an.fmt_minutes(limit)}</span>
        </div>
    </div>
    """,
    unsafe_allow_html=True,
)

for note in load_warnings:
    st.warning(f"⚠️ {note}")

c1, c2, c3, c4 = st.columns(4)
c1.metric(
    "Total Screen Time",
    an.fmt_minutes(kpi["total_minutes"]),
    f"{kpi['total_minutes'] / 60:.1f} hours logged",
    delta_color="off",
)
c2.metric(
    "Daily Average",
    an.fmt_minutes(kpi["daily_avg"]),
    f"limit {an.fmt_minutes(limit)}",
    delta_color="off",
)
c3.metric(
    "Top App",
    kpi["top_app"],
    f"{an.fmt_minutes(kpi['top_app_minutes'])} · {kpi['top_app_share']:.0f}% share",
    delta_color="off",
)
c4.metric(
    "Days Above Limit",
    f"{kpi['days_over']} / {kpi['days']}",
    f"{kpi['days_over_pct']:.0f}% of days",
    delta_color="off",
)

# Focus vs Distraction balance strip
st.markdown(
    f"""
    <div class="focus-card">
        <div class="focus-header">
            <span>🟢 <strong>Study &amp; Utility:</strong> {an.fmt_minutes(focus['focus_minutes'])} ({focus['focus_pct']:.1f}%)</span>
            <span>🔴 <strong>Distraction &amp; Leisure:</strong> {an.fmt_minutes(focus['distraction_minutes'])} ({focus['distraction_pct']:.1f}%)</span>
        </div>
        <div class="focus-track">
            <div class="focus-fill" style="width: {focus['focus_pct']:.1f}%;"></div>
            <div class="distract-fill" style="width: {focus['distraction_pct']:.1f}%;"></div>
        </div>
    </div>
    """,
    unsafe_allow_html=True,
)

tab_overview, tab_breakdown, tab_limit, tab_goals = st.tabs(
    ["📊 Overview", "🗂️ Breakdown", "🚨 Limit Tracker", "🎯 2-Week Goals"]
)

by_app = an.summarise_by(df, "App")
by_cat = an.summarise_by(df, "Category")

# --------------------------------------------------------------------------- #
# Tab 1: Overview (donut, app ranking, daily trend, weekday rhythm)
# --------------------------------------------------------------------------- #

with tab_overview:
    left, right = st.columns(2)

    with left:
        donut = px.pie(
            by_cat,
            names="Category",
            values="Minutes",
            hole=0.60,
            color="Category",
            color_discrete_map=cat_colors,
            title="Share of screen time by category",
        )
        donut.update_traces(
            textinfo="percent+label",
            textposition="inside",
            hovertemplate="%{label}<br>%{value} min (%{percent})<extra></extra>",
            marker=dict(line=dict(color="#0B1120", width=2)),
        )
        donut.add_annotation(
            text=f"<b>{an.fmt_minutes(kpi['total_minutes'])}</b><br><span style='font-size:12px;color:#94A3B8'>Total</span>",
            x=0.5,
            y=0.5,
            font_size=18,
            showarrow=False,
        )
        donut.update_layout(showlegend=False, margin=dict(t=55, b=15, l=15, r=15))
        show_chart(donut)

    with right:
        ranked = by_app.sort_values("Minutes", ascending=True)  # highest ends up on top
        bar = px.bar(
            ranked,
            x="Minutes",
            y="App",
            orientation="h",
            color="Category",
            color_discrete_map=cat_colors,
            title="Apps ranked by total minutes",
            text=[an.fmt_minutes(m) for m in ranked["Minutes"]],
        )
        bar.update_traces(textposition="outside", cliponaxis=False)
        bar.update_layout(
            margin=dict(t=55, b=15, l=10, r=55),
            legend=dict(orientation="h", y=-0.16, title_text=""),
            yaxis=dict(categoryorder="total ascending", title=None),
            xaxis_title="Minutes",
        )
        show_chart(bar)

    # Daily trend with threshold line; colour each day by how close it is to the limit.
    def status(total: int) -> str:
        if total > limit:
            return "Over limit"
        return "Close to limit (85%+)" if total >= 0.85 * limit else "Within limit"

    trend = daily.copy()
    trend["Status"] = trend["Total"].apply(status)
    trend["Label"] = trend["Total"].apply(an.fmt_minutes)
    trend_fig = px.bar(
        trend,
        x="Date",
        y="Total",
        color="Status",
        color_discrete_map=STATUS_COLORS,
        category_orders={"Status": list(STATUS_COLORS)},
        custom_data=["Weekday", "Label"],
        title="Daily screen time vs your limit",
        labels={"Total": "Minutes"},
    )
    trend_fig.update_traces(
        hovertemplate="%{x|%d %b} (%{customdata[0]})<br>%{y} min = %{customdata[1]}<extra></extra>"
    )
    trend_fig.add_hline(
        y=limit,
        line_dash="dash",
        line_color="#F43F5E",
        line_width=2,
        annotation_text=f"Daily Limit: {an.fmt_minutes(limit)}",
        annotation_position="top left",
    )
    trend_fig.update_layout(
        margin=dict(t=55, b=15, l=15, r=15),
        legend=dict(orientation="h", y=-0.22, title_text=""),
        xaxis_title=None,
        bargap=0.25,
    )
    show_chart(trend_fig)

    # Second row: Category composition over time & Weekday averages
    c_stack, c_week = st.columns(2)
    with c_stack:
        daily_cat = an.daily_by_category(df)
        stack_fig = px.bar(
            daily_cat,
            x="Date",
            y="Minutes",
            color="Category",
            color_discrete_map=cat_colors,
            title="Daily category mix",
        )
        stack_fig.update_layout(
            margin=dict(t=55, b=15, l=15, r=15),
            legend=dict(orientation="h", y=-0.22, title_text=""),
            xaxis_title=None,
            bargap=0.22,
        )
        show_chart(stack_fig)

    with c_week:
        wk = an.weekday_summary(df)
        wk["Label"] = wk["Total"].apply(an.fmt_minutes)
        wk_fig = px.bar(
            wk,
            x="Weekday",
            y="Total",
            text="Label",
            title="Average usage by day of week",
            labels={"Total": "Avg Minutes"},
            color="Total",
            color_continuous_scale=["#10B981", "#6366F1", "#F43F5E"],
        )
        wk_fig.update_traces(textposition="outside", cliponaxis=False)
        wk_fig.add_hline(y=limit, line_dash="dot", line_color="#94A3B8", line_width=1.5)
        wk_fig.update_layout(
            coloraxis_showscale=False,
            margin=dict(t=55, b=15, l=15, r=15),
            xaxis_title=None,
        )
        show_chart(wk_fig)

# --------------------------------------------------------------------------- #
# Tab 2: Summary tables
# --------------------------------------------------------------------------- #

with tab_breakdown:
    t1, t2 = st.columns(2)
    fmt = dict(
        Minutes=st.column_config.NumberColumn("Total minutes", format="%d"),
        Hours=st.column_config.NumberColumn("Hours", format="%.2f"),
    )
    share = st.column_config.ProgressColumn(
        "Share",
        format="%.1f%%",
        min_value=0.0,
        max_value=100.0,
    )
    with t1:
        st.subheader("📱 By app")
        show_table(by_app, **fmt, **{"Share (%)": share})
        csv_button(by_app, "⬇️ Download app summary", "summary_by_app.csv")
    with t2:
        st.subheader("🗂️ By category")
        show_table(by_cat, **fmt, **{"Share (%)": share})
        csv_button(by_cat, "⬇️ Download category summary", "summary_by_category.csv")

# --------------------------------------------------------------------------- #
# Tab 3: Limit tracker
# --------------------------------------------------------------------------- #

with tab_limit:
    over = an.over_limit_days(df, limit)
    within_days = kpi["days"] - len(over)
    compliance_pct = (100.0 * within_days / kpi["days"]) if kpi["days"] else 100.0

    st.subheader(f"Days over your {an.fmt_minutes(limit)} limit")
    if over.empty:
        st.success(
            f"🎉 100% compliance! No day exceeded your {an.fmt_minutes(limit)} limit in this period."
        )
    else:
        worst = over.loc[over["Minutes Over"].idxmax()]
        m1, m2, m3, m4 = st.columns(4)
        m1.metric("Compliance rate", f"{compliance_pct:.0f}%", f"{within_days} days within limit", delta_color="off")
        m2.metric("Days over limit", len(over), f"of {kpi['days']} days", delta_color="off")
        m3.metric(
            "Worst day",
            f"{worst['Date']:%d %b}",
            f"+{int(worst['Minutes Over'])} min",
            delta_color="inverse",
        )
        m4.metric("Avg overshoot", an.fmt_minutes(over["Minutes Over"].mean()))

        st.write("")
        table = over.assign(
            Date=over["Date"].dt.strftime("%Y-%m-%d"),
            **{"Total Time": over["Total"].apply(an.fmt_minutes)},
        )[["Date", "Weekday", "Total", "Total Time", "Limit", "Minutes Over"]]
        show_table(
            table,
            Total=st.column_config.NumberColumn("Total (min)"),
            Limit=st.column_config.NumberColumn("Limit (min)"),
            **{"Minutes Over": st.column_config.NumberColumn("Minutes over limit")},
        )
        csv_button(table, "⬇️ Download over-limit days", "over_limit_days.csv")

# --------------------------------------------------------------------------- #
# Tab 4: Smart 2-week goal engine
# --------------------------------------------------------------------------- #

with tab_goals:
    plan = an.generate_goals(df, reduction=reduction_pct / 100)
    st.subheader("🎯 Your personalised plan for the next 7 days")
    st.caption(
        f"Based on your most recent {plan.days_in_window} days "
        f"({plan.window_start:%d %b} → {plan.window_end:%d %b}). "
        "Study and Utility apps are excluded from distraction goals."
    )
    if plan.short_window:
        st.info(
            f"Only {plan.days_in_window} days of data are available in the window, "
            f"so this plan is based on fewer than {an.GOAL_WINDOW_DAYS} days."
        )

    g1, g2, g3, g4 = st.columns(4)
    g1.metric("14-day daily average", an.fmt_minutes(plan.daily_avg))
    g2.metric(
        "Recommended daily target",
        an.fmt_minutes(plan.overall_target),
        f"-{an.fmt_minutes(plan.daily_saving)} / day",
        delta_color="inverse",
    )
    g3.metric("Time saved per week", an.fmt_hours(plan.weekly_minutes_saved))
    g4.metric("Time saved per month", an.fmt_hours(plan.monthly_minutes_saved))

    st.write("")
    if plan.app_goals:
        cards = st.columns(len(plan.app_goals))
        for col, goal in zip(cards, plan.app_goals):
            safe_app = html.escape(goal.app)
            safe_cat = html.escape(goal.category)
            cut_pct = (
                int(round(100 * goal.daily_saving / goal.current_daily))
                if goal.current_daily > 0
                else 0
            )
            with col:
                st.markdown(
                    f"""
                    <div class="goal-card">
                        <div class="goal-card-top">
                            <span class="goal-app-name">🎯 {safe_app}</span>
                            <span class="goal-badge">{safe_cat} · -{cut_pct}%</span>
                        </div>
                        <div class="goal-numbers">{goal.target_daily} min / day</div>
                        <div class="goal-sub">
                            Down from <strong>{goal.current_daily:.0f} min/day</strong>
                            (saves ~{goal.daily_saving:.0f} min/day)
                        </div>
                    </div>
                    """,
                    unsafe_allow_html=True,
                )

        compare = pd.DataFrame(
            {
                "App": [g.app for g in plan.app_goals] * 2,
                "Type": ["Current average"] * len(plan.app_goals)
                + ["Next-7-day cap"] * len(plan.app_goals),
                "Minutes/day": [round(g.current_daily) for g in plan.app_goals]
                + [g.target_daily for g in plan.app_goals],
            }
        )
        cmp_fig = px.bar(
            compare,
            x="App",
            y="Minutes/day",
            color="Type",
            barmode="group",
            text="Minutes/day",
            title="Current usage vs your new daily caps",
            color_discrete_map={
                "Current average": "#F43F5E",
                "Next-7-day cap": "#10B981",
            },
        )
        cmp_fig.update_traces(textposition="outside", cliponaxis=False)
        cmp_fig.update_layout(
            margin=dict(t=55, b=15, l=15, r=15),
            legend=dict(orientation="h", y=-0.22, title_text=""),
            xaxis_title=None,
        )
        show_chart(cmp_fig)
    else:
        st.info("No distraction apps found in this window (everything is Study/Utility).")

    if plan.peak_weekday:
        top_day_suffix = (
            f" Watch **{plan.peak_day_top_app}** that day."
            if plan.peak_day_top_app
            else ""
        )
        st.warning(
            f"📅 **Highest-usage day: {plan.peak_weekday}** "
            f"(averaging {an.fmt_minutes(plan.peak_weekday_avg)}).{top_day_suffix}"
        )

    st.markdown("#### ✅ Action items")
    for idx, tip in enumerate(plan.recommendations, 1):
        safe_tip = html.escape(tip)
        st.markdown(
            f'<div class="action-item"><strong>{idx}.</strong> {safe_tip}</div>',
            unsafe_allow_html=True,
        )

    st.write("")
    st.download_button(
        "⬇️ Download plan (.txt)",
        an.plan_to_text(plan),
        file_name="screen_time_goal_plan.txt",
        mime="text/plain",
    )
