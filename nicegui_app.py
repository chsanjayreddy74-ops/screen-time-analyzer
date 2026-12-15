"""
nicegui_app.py - Premium NiceGUI web dashboard for the Screen-Time Analyser.

Run with:  python nicegui_app.py
All data logic lives in analyser.py; this module renders the interactive UI.
"""

from __future__ import annotations

import argparse
import html
import math
import socket
import sys
from pathlib import Path
from typing import Any, Dict, Iterable, List, Optional

import pandas as pd
import plotly.express as px
import plotly.graph_objects as go
from nicegui import app, events, ui

import analyser as an

# --------------------------------------------------------------------------- #
# Paths & Constants
# --------------------------------------------------------------------------- #

BASE_DIR = Path(__file__).parent
SAMPLE_PATH = BASE_DIR / "sample_data.csv"
DB_PATH = BASE_DIR / "profiles.db"
CATEGORY_CHOICES = ["Social", "Entertainment", "Study", "Utility", "Gaming", "Other"]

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

MODES = [
    "Email Lookup (No CSV)",
    "Live PC Tracker (No CSV)",
    "Sample Data",
    "Upload CSV",
]

# Ensure preset profiles exist once at startup and create one shared tracker
an.ensure_preset_profiles(DB_PATH)
LIVE_TRACKER = an.LiveWindowTracker(DB_PATH, interval=2)

# --------------------------------------------------------------------------- #
# Styling & Plotly Helpers
# --------------------------------------------------------------------------- #

PREMIUM_CSS = """
@import url('https://fonts.googleapis.com/css2?family=Plus+Jakarta+Sans:wght@400;500;600;700;800&family=JetBrains+Mono:wght@500;600&display=swap');

:root {
    --bg-base: #060B16;
    --bg-surface: rgba(15, 23, 42, 0.78);
    --bg-elevated: rgba(30, 41, 59, 0.62);
    --border-subtle: rgba(148, 163, 184, 0.16);
    --accent-indigo: #6366F1;
    --accent-cyan: #22D3EE;
    --accent-emerald: #10B981;
}

body, .q-page, .nicegui-content {
    font-family: 'Plus Jakarta Sans', -apple-system, BlinkMacSystemFont, sans-serif !important;
    background:
        radial-gradient(900px 500px at 12% -5%, rgba(99, 102, 241, 0.18), transparent 60%),
        radial-gradient(800px 450px at 92% 0%, rgba(16, 185, 129, 0.12), transparent 55%),
        #060B16 !important;
    color: #F1F5F9;
}

.mono {
    font-family: 'JetBrains Mono', monospace;
}

.glass-card {
    background: linear-gradient(155deg, rgba(22, 31, 51, 0.85), rgba(11, 17, 32, 0.92));
    border: 1px solid rgba(148, 163, 184, 0.16);
    border-radius: 18px;
    box-shadow: 0 12px 34px rgba(0, 0, 0, 0.32);
    backdrop-filter: blur(16px);
    transition: transform 0.18s ease, border-color 0.2s ease, box-shadow 0.2s ease;
}

.glass-card:hover {
    border-color: rgba(99, 102, 241, 0.38);
}

.kpi-card {
    background: linear-gradient(145deg, rgba(30, 41, 59, 0.70), rgba(15, 23, 42, 0.90));
    border: 1px solid rgba(148, 163, 184, 0.17);
    border-radius: 18px;
    padding: 18px 20px;
    box-shadow: 0 10px 26px rgba(0, 0, 0, 0.24);
    transition: transform 0.18s ease, border-color 0.2s ease;
}

.kpi-card:hover {
    transform: translateY(-2px);
    border-color: rgba(99, 102, 241, 0.55);
}

.hero-surface {
    background: linear-gradient(135deg, rgba(99, 102, 241, 0.20) 0%, rgba(16, 185, 129, 0.10) 55%, rgba(15, 23, 42, 0.92) 100%);
    border: 1px solid rgba(99, 102, 241, 0.32);
    border-radius: 20px;
    padding: 22px 26px;
    box-shadow: 0 16px 38px rgba(0, 0, 0, 0.32);
}

.hero-gradient-text {
    background: linear-gradient(90deg, #F8FAFC 0%, #A5B4FC 55%, #5EEAD4 100%);
    -webkit-background-clip: text;
    -webkit-text-fill-color: transparent;
}

.pill-badge {
    display: inline-flex;
    align-items: center;
    gap: 6px;
    background: rgba(15, 23, 42, 0.78);
    border: 1px solid rgba(148, 163, 184, 0.22);
    border-radius: 999px;
    padding: 4px 12px;
    font-size: 12px;
    font-weight: 500;
    color: #E2E8F0;
}

.premium-tabs .q-tabs__content {
    background: rgba(15, 23, 42, 0.78);
    border: 1px solid rgba(148, 163, 184, 0.15);
    border-radius: 14px;
    padding: 4px;
}

.premium-tabs .q-tab {
    border-radius: 10px;
    min-height: 40px;
    text-transform: none;
    font-weight: 600;
    color: #94A3B8;
}

.premium-tabs .q-tab--active {
    background: linear-gradient(135deg, #6366F1, #4F46E5);
    color: #FFFFFF !important;
}

.premium-table .q-table__card,
.premium-table .q-table {
    background: transparent !important;
    box-shadow: none !important;
}

.premium-table th {
    color: #94A3B8 !important;
    font-weight: 700 !important;
    text-transform: uppercase;
    font-size: 11px !important;
    letter-spacing: 0.05em;
    border-bottom: 1px solid rgba(148, 163, 184, 0.18) !important;
}

.premium-table td {
    color: #E2E8F0 !important;
    border-bottom: 1px solid rgba(148, 163, 184, 0.09) !important;
}

.action-card {
    background: rgba(30, 41, 59, 0.45);
    border-left: 3px solid #6366F1;
    border-radius: 0 12px 12px 0;
    padding: 12px 16px;
}

.q-drawer {
    background: linear-gradient(180deg, #0B1222 0%, #070C18 100%) !important;
    border-right: 1px solid rgba(148, 163, 184, 0.14) !important;
}

.q-header {
    background: rgba(6, 11, 22, 0.82) !important;
    backdrop-filter: blur(14px);
    border-bottom: 1px solid rgba(148, 163, 184, 0.14);
}
"""


def build_category_colors(categories: Iterable[str]) -> Dict[str, str]:
    """Assign consistent semantic colours to categories across all charts."""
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


def style_figure(fig: go.Figure, height: int = 340) -> go.Figure:
    """Apply dark glass Plotly styling that blends seamlessly into cards."""
    fig.update_layout(
        template="plotly_dark",
        height=height,
        paper_bgcolor="rgba(0,0,0,0)",
        plot_bgcolor="rgba(0,0,0,0)",
        font=dict(family="Plus Jakarta Sans, sans-serif", color="#CBD5E1", size=12),
        title_font=dict(size=15, color="#F8FAFC"),
        hoverlabel=dict(bgcolor="#0F172A", font_color="#F8FAFC", bordercolor="#475569"),
    )
    fig.update_xaxes(
        gridcolor="rgba(148, 163, 184, 0.10)",
        zerolinecolor="rgba(148, 163, 184, 0.15)",
    )
    fig.update_yaxes(
        gridcolor="rgba(148, 163, 184, 0.10)",
        zerolinecolor="rgba(148, 163, 184, 0.15)",
    )
    return fig


def _pick_free_port(preferred: int = 8080) -> int:
    """Return `preferred` if available, else an OS-assigned free local port."""
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
        if s.connect_ex(("127.0.0.1", preferred)) != 0:
            return preferred
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
        s.bind(("127.0.0.1", 0))
        return int(s.getsockname()[1])


# --------------------------------------------------------------------------- #
# Main Dashboard Page
# --------------------------------------------------------------------------- #

@ui.page("/")
def dashboard_page() -> None:
    ui.dark_mode(True)
    ui.add_head_html(f"<style>{PREMIUM_CSS}</style>")

    # Per-session client state
    state: Dict[str, Any] = {
        "mode": "Email Lookup (No CSV)",
        "active_email": "aarav@campus.edu",
        "limit": an.DEFAULT_LIMIT_MINUTES,
        "reduction_pct": int(an.DEFAULT_REDUCTION * 100),
        "start_date": None,
        "end_date": None,
        "uploaded_bytes": None,
        "uploaded_name": "",
        "active_tab": "overview",
    }

    def load_active_source() -> tuple[Optional[pd.DataFrame], List[str], str, Optional[str]]:
        """Load & clean the active source. Returns (df, warnings, source_label, error)."""
        mode = state["mode"]
        raw: Optional[bytes] = None
        label = ""

        if mode == "Email Lookup (No CSV)":
            email = state["active_email"]
            email_df, profile_label, _ = an.get_or_create_email_profile(email, DB_PATH)
            if email_df.empty:
                return pd.DataFrame(columns=an.REQUIRED_COLUMNS), [], f"{email} ({profile_label})", None
            raw = email_df.to_csv(index=False).encode("utf-8")
            label = f"{email} · {profile_label}"
        elif mode == "Live PC Tracker (No CSV)":
            live_df = an.get_live_pc_df(DB_PATH)
            if live_df.empty:
                return pd.DataFrame(columns=an.REQUIRED_COLUMNS), [], "Live Windows PC Tracker", None
            raw = live_df[["Date", "App", "Category", "Minutes"]].to_csv(index=False).encode("utf-8")
            label = "Live Windows PC Tracker (SQLite)"
        elif mode == "Sample Data":
            if not SAMPLE_PATH.exists():
                return None, [], "", "sample_data.csv was not found next to nicegui_app.py."
            raw = SAMPLE_PATH.read_bytes()
            label = "Sample Student Data (21 days)"
        elif mode == "Upload CSV":
            if state["uploaded_bytes"] is None:
                return None, [], "No CSV uploaded yet", None
            raw = state["uploaded_bytes"]
            label = f"Uploaded: {state['uploaded_name']}"

        if raw is None:
            return None, [], label, None

        try:
            df_clean, warns = an.load_csv(raw)
            return df_clean, warns, label, None
        except an.DataValidationError as exc:
            return None, [], label, str(exc)
        except Exception as exc:
            return None, [], label, f"Unexpected error: {exc}"

    def sync_date_bounds(df_all: Optional[pd.DataFrame]) -> None:
        """Keep date filters clamped inside the current dataset bounds."""
        if df_all is None or df_all.empty:
            state["start_date"] = None
            state["end_date"] = None
            return
        min_d = df_all["Date"].min().strftime("%Y-%m-%d")
        max_d = df_all["Date"].max().strftime("%Y-%m-%d")
        if state["start_date"] is None or state["start_date"] < min_d or state["start_date"] > max_d:
            state["start_date"] = min_d
        if state["end_date"] is None or state["end_date"] < min_d or state["end_date"] > max_d:
            state["end_date"] = max_d
        if state["start_date"] > state["end_date"]:
            state["start_date"], state["end_date"] = min_d, max_d

    # ---------------- Top Header ---------------- #
    with ui.header().classes("px-6 py-3 items-center justify-between"):
        with ui.row().classes("items-center gap-3"):
            ui.button(icon="menu", on_click=lambda: drawer.toggle()).props("flat round dense color=indigo-3")
            ui.html(
                '<div class="flex items-center gap-2">'
                '<span class="text-xl">📱</span>'
                '<span class="text-lg font-extrabold tracking-tight text-slate-100">Screen-Time Analyser</span>'
                '<span class="ml-1 px-2 py-0.5 text-[11px] font-semibold rounded-full '
                'bg-indigo-500/20 text-indigo-300 border border-indigo-400/30">PRO</span>'
                '</div>'
            )

        with ui.row().classes("items-center gap-2"):
            header_mode_badge = ui.label("").classes(
                "hidden sm:inline-flex px-3 py-1 rounded-full text-xs font-semibold "
                "bg-slate-800/90 text-slate-300 border border-slate-700"
            )
            ui.button(
                "Refresh",
                icon="refresh",
                on_click=lambda: refresh_all(),
            ).props("outline dense color=indigo-3").classes("px-3 rounded-lg text-xs font-semibold")

    # ---------------- Left Sidebar Drawer ---------------- #
    with ui.left_drawer(value=True).classes("p-5 gap-4") as drawer:
        ui.label("CONTROL CENTER").classes("text-[11px] font-bold tracking-widest text-slate-400")

        # 1. Data source
        with ui.card().classes("w-full glass-card p-4 gap-3"):
            ui.label("1. Data Source").classes("text-sm font-bold text-slate-100")

            def on_mode_change(e: events.ValueChangeEventArguments) -> None:
                state["mode"] = e.value
                state["start_date"] = None
                state["end_date"] = None
                if state["mode"] == "Live PC Tracker (No CSV)" and not LIVE_TRACKER.is_running():
                    LIVE_TRACKER.start()
                refresh_all()

            mode_radio = ui.radio(
                MODES,
                value=state["mode"],
                on_change=on_mode_change,
            ).props("color=indigo dense").classes("text-xs text-slate-200")

            if SAMPLE_PATH.exists():
                ui.button(
                    "Sample CSV Template",
                    icon="download",
                    on_click=lambda: ui.download(SAMPLE_PATH.read_bytes(), "sample_screen_time.csv"),
                ).props("outline dense color=cyan-3").classes("w-full text-xs rounded-lg mt-1")

        # 2. Daily limit
        with ui.card().classes("w-full glass-card p-4 gap-2"):
            ui.label("2. Daily Budget").classes("text-sm font-bold text-slate-100")
            limit_readout = ui.label(f"Limit: {an.fmt_minutes(state['limit'])} / day").classes(
                "text-xs font-semibold text-indigo-300 mono"
            )

            def on_limit_change(e: events.ValueChangeEventArguments) -> None:
                state["limit"] = int(e.value)
                limit_readout.set_text(f"Limit: {an.fmt_minutes(state['limit'])} / day")
                render_analytics.refresh()

            ui.slider(
                min=30, max=720, step=15, value=state["limit"], on_change=on_limit_change
            ).props("color=indigo label")

        # 3. Goal reduction
        with ui.card().classes("w-full glass-card p-4 gap-2"):
            ui.label("3. 2-Week Goal Target").classes("text-sm font-bold text-slate-100")
            goal_readout = ui.label(f"Cut top distractions by {state['reduction_pct']}%").classes(
                "text-xs font-semibold text-emerald-300"
            )

            def on_goal_change(e: events.ValueChangeEventArguments) -> None:
                state["reduction_pct"] = int(e.value)
                goal_readout.set_text(f"Cut top distractions by {state['reduction_pct']}%")
                render_analytics.refresh()

            ui.slider(
                min=5, max=50, step=5, value=state["reduction_pct"], on_change=on_goal_change
            ).props("color=emerald label")

        # 4. Date Filter
        date_card = ui.card().classes("w-full glass-card p-4 gap-2")

    @ui.refreshable
    def render_date_controls() -> None:
        date_card.clear()
        with date_card:
            ui.label("4. Date Window").classes("text-sm font-bold text-slate-100")
            df_all, _, _, _ = load_active_source()
            if df_all is None or df_all.empty:
                ui.label("Load data to filter dates.").classes("text-xs text-slate-400")
                return
            sync_date_bounds(df_all)
            min_d = df_all["Date"].min().strftime("%Y-%m-%d")
            max_d = df_all["Date"].max().strftime("%Y-%m-%d")

            def update_start(e: events.ValueChangeEventArguments) -> None:
                if e.value:
                    state["start_date"] = str(e.value)
                    render_analytics.refresh()

            def update_end(e: events.ValueChangeEventArguments) -> None:
                if e.value:
                    state["end_date"] = str(e.value)
                    render_analytics.refresh()

            def reset_dates() -> None:
                state["start_date"] = min_d
                state["end_date"] = max_d
                render_date_controls.refresh()
                render_analytics.refresh()

            ui.input("From", value=state["start_date"], on_change=update_start).props(
                f"type=date dense outlined dark min={min_d} max={max_d}"
            ).classes("w-full text-xs")
            ui.input("To", value=state["end_date"], on_change=update_end).props(
                f"type=date dense outlined dark min={min_d} max={max_d}"
            ).classes("w-full text-xs")
            ui.button("Reset Full Range", on_click=reset_dates).props(
                "flat dense color=slate-3"
            ).classes("w-full text-xs")

    # ---------------- Main Workspace ---------------- #
    main_col = ui.column().classes("w-full max-w-[1440px] mx-auto px-5 py-6 gap-5")

    @ui.refreshable
    def render_mode_panel() -> None:
        mode = state["mode"]
        header_mode_badge.set_text(mode)

        if mode == "Email Lookup (No CSV)":
            email = state["active_email"]
            email_df, profile_label, _ = an.get_or_create_email_profile(email, DB_PATH)
            saved_emails = an.list_saved_emails(DB_PATH)

            with ui.column().classes("w-full hero-surface gap-4"):
                with ui.row().classes("w-full items-center justify-between flex-wrap gap-3"):
                    with ui.column().classes("gap-1"):
                        ui.label("Screen Time by Email").classes(
                            "text-2xl sm:text-3xl font-extrabold hero-gradient-text"
                        )
                        ui.label(
                            "Enter any email address to view or log screen time — stored locally in profiles.db (no CSV required)."
                        ).classes("text-xs sm:text-sm text-slate-300")
                    ui.html(
                        f'<span class="pill-badge">📧 {html.escape(email)} · {html.escape(profile_label)}</span>'
                    )

                with ui.row().classes("w-full items-center gap-3 flex-wrap"):
                    email_input = ui.input(
                        label="Email address",
                        value=email,
                        placeholder="e.g. aarav@campus.edu or yourname@gmail.com",
                    ).props("outlined dense dark clearable").classes("flex-1 min-w-[240px]")

                    def do_lookup() -> None:
                        clean = an.normalize_email(email_input.value or "")
                        if not an.is_valid_email(clean):
                            ui.notify("Enter a valid email like name@example.com", type="negative")
                            return
                        _, _, created = an.get_or_create_email_profile(clean, DB_PATH)
                        state["active_email"] = clean
                        state["start_date"] = None
                        state["end_date"] = None
                        if created:
                            ui.notify(f"Created 21-day starter profile for {clean}", type="positive")
                        refresh_all()

                    email_input.on("keydown.enter", lambda _: do_lookup())
                    ui.button("Show Screen Time", icon="search", on_click=do_lookup).props(
                        "unelevated color=indigo"
                    ).classes("px-5 py-2 rounded-xl font-semibold")

                # Quick-pick saved profiles
                with ui.row().classes("w-full items-center gap-2 flex-wrap"):
                    ui.label("Profiles:").classes("text-xs font-semibold text-slate-400")
                    for saved in saved_emails[:8]:
                        is_curr = saved == email

                        def pick_email(target: str = saved) -> None:
                            state["active_email"] = target
                            state["start_date"] = None
                            state["end_date"] = None
                            refresh_all()

                        ui.button(saved, on_click=pick_email).props(
                            f"{'unelevated color=indigo' if is_curr else 'outline color=slate-4'} dense no-caps"
                        ).classes("rounded-full px-3 text-xs")

                ui.label(
                    "Note: New custom emails start with a local demo profile you can edit or clear below; "
                    "this does not fetch private data from external Google or Apple accounts."
                ).classes("text-[11px] text-slate-400")

                # Expandable manual logger per email
                with ui.expansion(
                    f"Log or Edit Screen Time for {email} ({len(email_df)} entries)",
                    icon="edit_note",
                    value=email_df.empty,
                ).classes("w-full bg-slate-900/60 border border-slate-700/60 rounded-xl"):
                    with ui.column().classes("w-full p-2 gap-3"):
                        with ui.row().classes("w-full items-end gap-2 flex-wrap"):
                            d_in = ui.input(
                                "Date",
                                value=pd.Timestamp.today().strftime("%Y-%m-%d"),
                            ).props("type=date outlined dense dark").classes("w-40")
                            a_in = ui.input("App Name", placeholder="e.g. Instagram").props(
                                "outlined dense dark"
                            ).classes("flex-1 min-w-[150px]")
                            c_in = ui.select(CATEGORY_CHOICES, value="Social", label="Category").props(
                                "outlined dense dark"
                            ).classes("w-40")
                            m_in = ui.number("Minutes", value=30, min=0, max=1440, step=5).props(
                                "outlined dense dark"
                            ).classes("w-28")

                            def add_entry() -> None:
                                app_clean = (a_in.value or "").strip()
                                if not app_clean:
                                    ui.notify("Please enter an app name.", type="warning")
                                    return
                                an.add_email_entry(
                                    email,
                                    str(d_in.value or pd.Timestamp.today().strftime("%Y-%m-%d")),
                                    app_clean,
                                    str(c_in.value or "Other"),
                                    int(m_in.value or 0),
                                    DB_PATH,
                                )
                                a_in.value = ""
                                ui.notify(f"Added {app_clean} to {email}", type="positive")
                                refresh_all()

                            ui.button("Add Entry", icon="add", on_click=add_entry).props(
                                "unelevated color=emerald"
                            ).classes("rounded-lg font-semibold")

                        if not email_df.empty:
                            recent_rows = [
                                {
                                    "Date": str(r["Date"]),
                                    "App": str(r["App"]),
                                    "Category": str(r["Category"]),
                                    "Minutes": int(r["Minutes"]),
                                }
                                for _, r in email_df.tail(12).iloc[::-1].iterrows()
                            ]
                            ui.label("Latest logged entries (showing up to 12 most recent):").classes(
                                "text-xs text-slate-400"
                            )
                            ui.table(
                                columns=[
                                    {"name": "Date", "label": "Date", "field": "Date", "align": "left"},
                                    {"name": "App", "label": "App", "field": "App", "align": "left"},
                                    {"name": "Category", "label": "Category", "field": "Category", "align": "left"},
                                    {"name": "Minutes", "label": "Minutes", "field": "Minutes", "align": "right"},
                                ],
                                rows=recent_rows,
                                pagination=6,
                            ).classes("w-full premium-table")

                        def clear_profile() -> None:
                            an.clear_email_entries(email, DB_PATH)
                            ui.notify(f"Cleared all entries for {email}", type="info")
                            refresh_all()

                        with ui.row().classes("w-full justify-end"):
                            ui.button("Clear All Entries (Start Fresh)", icon="delete_outline", on_click=clear_profile).props(
                                "outline dense color=rose-4"
                            ).classes("text-xs rounded-lg")

        elif mode == "Live PC Tracker (No CSV)":
            if not LIVE_TRACKER.is_running():
                LIVE_TRACKER.start()

            with ui.column().classes("w-full hero-surface gap-4"):
                with ui.row().classes("w-full items-center justify-between flex-wrap gap-3"):
                    with ui.column().classes("gap-1"):
                        ui.label("Live Windows PC Tracker").classes(
                            "text-2xl sm:text-3xl font-extrabold hero-gradient-text"
                        )
                        ui.label(
                            "Polls your active foreground Windows application every 2 seconds and saves directly to SQLite."
                        ).classes("text-xs sm:text-sm text-slate-300")
                    with ui.row().classes("gap-2 flex-wrap"):
                        ui.button(
                            "Start",
                            icon="play_arrow",
                            on_click=lambda: (LIVE_TRACKER.start(), refresh_all()),
                        ).props("unelevated dense color=emerald").classes("px-3 rounded-lg")
                        ui.button(
                            "Pause",
                            icon="pause",
                            on_click=lambda: (LIVE_TRACKER.stop(), refresh_all()),
                        ).props("outline dense color=amber-4").classes("px-3 rounded-lg")
                        ui.button(
                            "Sync Charts",
                            icon="sync",
                            on_click=lambda: refresh_all(),
                        ).props("outline dense color=indigo-3").classes("px-3 rounded-lg")
                        ui.button(
                            "Clear Live Log",
                            icon="delete_outline",
                            on_click=lambda: (an.clear_live_pc_entries(DB_PATH), refresh_all()),
                        ).props("outline dense color=rose-4").classes("px-3 rounded-lg")

                live_status_label = ui.label("").classes("text-sm font-semibold text-slate-100")
                live_timer_container = ui.column().classes("w-full")

                def update_live_fragment() -> None:
                    if state["mode"] != "Live PC Tracker (No CSV)":
                        return
                    running, current, last_poll = LIVE_TRACKER.snapshot()
                    status_icon = "🟢 Active" if running else "⏸️ Paused"
                    poll_txt = f" · polled {last_poll:%H:%M:%S}" if last_poll else ""
                    if current is not None:
                        app_now, cat_now, title_now = current
                        live_status_label.set_text(
                            f"{status_icon}{poll_txt} — Focused: {app_now} ({cat_now}) · {title_now[:70]}"
                        )
                    else:
                        live_status_label.set_text(
                            f"{status_icon}{poll_txt} — Waiting for desktop window focus "
                            "(run via VS Code ▶ / F5 in your desktop session for live focus detection)."
                        )

                    live_timer_container.clear()
                    live_df = an.get_live_pc_df(DB_PATH)
                    if not live_df.empty:
                        today_str = pd.Timestamp.today().strftime("%Y-%m-%d")
                        today_df = live_df[live_df["Date"] == today_str]
                        if not today_df.empty:
                            with live_timer_container:
                                rows = [
                                    {
                                        "App": str(r["App"]),
                                        "Category": str(r["Category"]),
                                        "Live": f"{int(r['Seconds']) // 60}m {int(r['Seconds']) % 60:02d}s",
                                        "Minutes": int(r["Minutes"]),
                                    }
                                    for _, r in today_df.iterrows()
                                ]
                                ui.table(
                                    columns=[
                                        {"name": "App", "label": "App", "field": "App", "align": "left"},
                                        {"name": "Category", "label": "Category", "field": "Category", "align": "left"},
                                        {"name": "Live", "label": "Live Timer", "field": "Live", "align": "right"},
                                        {"name": "Minutes", "label": "Chart Min", "field": "Minutes", "align": "right"},
                                    ],
                                    rows=rows,
                                ).classes("w-full premium-table")

                update_live_fragment()
                ui.timer(3.0, update_live_fragment)

        elif mode == "Sample Data":
            with ui.row().classes("w-full hero-surface items-center justify-between flex-wrap gap-3"):
                with ui.column().classes("gap-1"):
                    ui.label("Sample Student Analytics").classes(
                        "text-2xl sm:text-3xl font-extrabold hero-gradient-text"
                    )
                    ui.label(
                        "Exploring the 21-day sample dataset from sample_data.csv across 8 apps and 5 categories."
                    ).classes("text-xs sm:text-sm text-slate-300")
                ui.html('<span class="pill-badge">📊 21 Days · Built-in Demo</span>')

        elif mode == "Upload CSV":
            with ui.column().classes("w-full hero-surface gap-3"):
                ui.label("Upload Your Screen-Time CSV").classes(
                    "text-2xl sm:text-3xl font-extrabold hero-gradient-text"
                )
                ui.label(
                    "Drop any CSV with columns Date (YYYY-MM-DD), App, Category, Minutes. "
                    "Invalid rows are cleanly flagged and skipped."
                ).classes("text-xs sm:text-sm text-slate-300")

                async def handle_upload(e: events.UploadEventArguments) -> None:
                    state["uploaded_bytes"] = await e.file.read()
                    state["uploaded_name"] = e.file.name
                    state["start_date"] = None
                    state["end_date"] = None
                    ui.notify(f"Loaded {e.file.name}", type="positive")
                    refresh_all()

                ui.upload(
                    label="Drop CSV file here or click to browse",
                    auto_upload=True,
                    on_upload=handle_upload,
                ).props("accept=.csv flat bordered color=indigo").classes("w-full")

    @ui.refreshable
    def render_analytics() -> None:
        df_all, load_warnings, source_label, err = load_active_source()

        if err:
            with ui.card().classes("w-full glass-card p-6 border-rose-500/40"):
                ui.label(f"❌ Could not load data: {err}").classes("text-rose-300 font-semibold")
            return

        if df_all is None or df_all.empty:
            with ui.card().classes("w-full glass-card p-8 items-center text-center gap-2"):
                ui.icon("hourglass_empty", size="42px", color="indigo-3")
                ui.label("No screen-time records to display yet").classes("text-lg font-bold text-slate-100")
                ui.label(
                    "Add an entry, switch to Sample Data, or upload a CSV file to explore the dashboard."
                ).classes("text-sm text-slate-400")
            return

        sync_date_bounds(df_all)
        df = df_all[
            (df_all["Date"] >= pd.Timestamp(state["start_date"]))
            & (df_all["Date"] <= pd.Timestamp(state["end_date"]))
        ]
        if df.empty:
            with ui.card().classes("w-full glass-card p-6"):
                ui.label("No records in the selected date window. Widen the dates in the sidebar.").classes(
                    "text-amber-300 font-semibold"
                )
            return

        for note in load_warnings:
            ui.label(f"⚠️ {note}").classes(
                "w-full px-4 py-2 rounded-xl bg-amber-500/15 border border-amber-400/30 text-amber-200 text-xs"
            )

        limit = state["limit"]
        kpi = an.compute_kpis(df, limit)
        daily = an.daily_totals(df)
        focus = an.focus_breakdown(df)
        by_app = an.summarise_by(df, "App")
        by_cat = an.summarise_by(df, "Category")
        cat_colors = build_category_colors(df["Category"].unique())

        # ---------------- Metadata Pills ---------------- #
        date_span = f"{df['Date'].min():%d %b %Y} → {df['Date'].max():%d %b %Y}"
        with ui.row().classes("w-full items-center gap-2 flex-wrap"):
            ui.html(f'<span class="pill-badge">📂 {html.escape(source_label)}</span>')
            ui.html(f'<span class="pill-badge">📅 {date_span}</span>')
            ui.html(f'<span class="pill-badge">🗓️ {kpi["days"]} days · {len(df)} logs</span>')
            ui.html(f'<span class="pill-badge">⏱️ Budget: {an.fmt_minutes(limit)}/day</span>')

        # ---------------- 4 KPI Cards ---------------- #
        kpi_specs = [
            (
                "Total Screen Time",
                an.fmt_minutes(kpi["total_minutes"]),
                f"{kpi['total_minutes'] / 60:.1f} hours logged",
                "schedule",
                "indigo",
            ),
            (
                "Daily Average",
                an.fmt_minutes(kpi["daily_avg"]),
                f"vs {an.fmt_minutes(limit)} limit",
                "trending_up",
                "cyan",
            ),
            (
                "Top App",
                kpi["top_app"],
                f"{an.fmt_minutes(kpi['top_app_minutes'])} · {kpi['top_app_share']:.0f}% share",
                "apps",
                "amber",
            ),
            (
                "Days Above Limit",
                f"{kpi['days_over']} / {kpi['days']}",
                f"{kpi['days_over_pct']:.0f}% of tracked days",
                "warning_amber",
                "rose" if kpi["days_over"] > 0 else "emerald",
            ),
        ]

        with ui.element("div").classes("w-full grid grid-cols-1 sm:grid-cols-2 xl:grid-cols-4 gap-4"):
            for title, val, sub, icon_name, tone in kpi_specs:
                with ui.column().classes("kpi-card gap-2"):
                    with ui.row().classes("w-full items-center justify-between"):
                        ui.label(title).classes("text-[11px] font-bold uppercase tracking-wider text-slate-400")
                        ui.icon(icon_name, size="20px", color=f"{tone}-4")
                    ui.label(val).classes("text-2xl sm:text-3xl font-extrabold text-slate-50 leading-tight")
                    ui.label(sub).classes("text-xs text-slate-400 font-medium")

        # ---------------- Focus vs Distraction Strip ---------------- #
        with ui.column().classes("w-full glass-card p-4 gap-2"):
            with ui.row().classes("w-full items-center justify-between flex-wrap gap-2"):
                ui.html(
                    f'<span class="text-xs sm:text-sm text-emerald-300 font-semibold">'
                    f'🟢 Study &amp; Utility: {an.fmt_minutes(focus["focus_minutes"])} ({focus["focus_pct"]:.1f}%)'
                    f'</span>'
                )
                ui.html(
                    f'<span class="text-xs sm:text-sm text-rose-300 font-semibold">'
                    f'🔴 Distraction &amp; Leisure: {an.fmt_minutes(focus["distraction_minutes"])} ({focus["distraction_pct"]:.1f}%)'
                    f'</span>'
                )
            ui.html(
                f'<div class="w-full h-3 rounded-full overflow-hidden flex bg-slate-800">'
                f'<div style="width:{focus["focus_pct"]:.1f}%; background:linear-gradient(90deg,#10B981,#22D3EE);"></div>'
                f'<div style="width:{focus["distraction_pct"]:.1f}%; background:linear-gradient(90deg,#6366F1,#F43F5E);"></div>'
                f'</div>'
            )

        # ---------------- 4 Dashboard Tabs ---------------- #
        with ui.tabs(
            value=state["active_tab"],
            on_change=lambda e: state.update({"active_tab": e.value}),
        ).classes("w-full premium-tabs") as tabs:
            t_over = ui.tab("overview", label="📊 Overview")
            t_brk = ui.tab("breakdown", label="🗂️ Breakdown")
            t_lim = ui.tab("limit", label="🚨 Limit Tracker")
            t_goal = ui.tab("goals", label="🎯 2-Week Goals")

        with ui.tab_panels(tabs, value=t_over).classes("w-full bg-transparent p-0"):
            # ----- Tab 1: Overview ----- #
            with ui.tab_panel(t_over).classes("p-0 pt-2 gap-4 flex flex-col"):
                with ui.element("div").classes("w-full grid grid-cols-1 lg:grid-cols-2 gap-4"):
                    with ui.card().classes("glass-card p-4"):
                        donut = px.pie(
                            by_cat,
                            names="Category",
                            values="Minutes",
                            hole=0.62,
                            color="Category",
                            color_discrete_map=cat_colors,
                            title="Share of Screen Time by Category",
                        )
                        donut.update_traces(
                            textinfo="percent+label",
                            textposition="inside",
                            hovertemplate="%{label}<br>%{value} min (%{percent})<extra></extra>",
                            marker=dict(line=dict(color="#060B16", width=2)),
                        )
                        donut.add_annotation(
                            text=f"<b>{an.fmt_minutes(kpi['total_minutes'])}</b><br><span style='font-size:11px;color:#94A3B8'>Total</span>",
                            x=0.5, y=0.5, font_size=17, showarrow=False,
                        )
                        donut.update_layout(showlegend=False, margin=dict(t=48, b=10, l=10, r=10))
                        ui.plotly(style_figure(donut, 340)).classes("w-full")

                    with ui.card().classes("glass-card p-4"):
                        ranked = by_app.sort_values("Minutes", ascending=True)
                        bar = px.bar(
                            ranked,
                            x="Minutes",
                            y="App",
                            orientation="h",
                            color="Category",
                            color_discrete_map=cat_colors,
                            title="Apps Ranked by Total Minutes",
                            text=[an.fmt_minutes(m) for m in ranked["Minutes"]],
                        )
                        bar.update_traces(textposition="outside", cliponaxis=False)
                        bar.update_layout(
                            margin=dict(t=48, b=15, l=10, r=55),
                            legend=dict(orientation="h", y=-0.18, title_text=""),
                            yaxis=dict(categoryorder="total ascending", title=None),
                            xaxis_title="Minutes",
                        )
                        ui.plotly(style_figure(bar, 340)).classes("w-full")

                with ui.card().classes("w-full glass-card p-4"):
                    def status_fn(total: int) -> str:
                        if total > limit:
                            return "Over limit"
                        return "Close to limit (85%+)" if total >= 0.85 * limit else "Within limit"

                    trend = daily.copy()
                    trend["Status"] = trend["Total"].apply(status_fn)
                    trend["Label"] = trend["Total"].apply(an.fmt_minutes)
                    trend_fig = px.bar(
                        trend,
                        x="Date",
                        y="Total",
                        color="Status",
                        color_discrete_map=STATUS_COLORS,
                        category_orders={"Status": list(STATUS_COLORS)},
                        custom_data=["Weekday", "Label"],
                        title="Daily Screen Time vs Your Limit",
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
                        margin=dict(t=48, b=15, l=15, r=15),
                        legend=dict(orientation="h", y=-0.22, title_text=""),
                        xaxis_title=None,
                        bargap=0.25,
                    )
                    ui.plotly(style_figure(trend_fig, 330)).classes("w-full")

                with ui.element("div").classes("w-full grid grid-cols-1 lg:grid-cols-2 gap-4"):
                    with ui.card().classes("glass-card p-4"):
                        daily_cat = an.daily_by_category(df)
                        stack_fig = px.bar(
                            daily_cat,
                            x="Date",
                            y="Minutes",
                            color="Category",
                            color_discrete_map=cat_colors,
                            title="Daily Category Mix",
                        )
                        stack_fig.update_layout(
                            margin=dict(t=48, b=15, l=15, r=15),
                            legend=dict(orientation="h", y=-0.22, title_text=""),
                            xaxis_title=None,
                            bargap=0.22,
                        )
                        ui.plotly(style_figure(stack_fig, 320)).classes("w-full")

                    with ui.card().classes("glass-card p-4"):
                        wk = an.weekday_summary(df)
                        wk["Label"] = wk["Total"].apply(an.fmt_minutes)
                        wk_fig = px.bar(
                            wk,
                            x="Weekday",
                            y="Total",
                            text="Label",
                            title="Average Usage by Day of Week",
                            labels={"Total": "Avg Minutes"},
                            color="Total",
                            color_continuous_scale=["#10B981", "#6366F1", "#F43F5E"],
                        )
                        wk_fig.update_traces(textposition="outside", cliponaxis=False)
                        wk_fig.add_hline(y=limit, line_dash="dot", line_color="#94A3B8", line_width=1.5)
                        wk_fig.update_layout(
                            coloraxis_showscale=False,
                            margin=dict(t=48, b=15, l=15, r=15),
                            xaxis_title=None,
                        )
                        ui.plotly(style_figure(wk_fig, 320)).classes("w-full")

            # ----- Tab 2: Breakdown ----- #
            with ui.tab_panel(t_brk).classes("p-0 pt-2"):
                with ui.element("div").classes("w-full grid grid-cols-1 lg:grid-cols-2 gap-4"):
                    with ui.card().classes("glass-card p-5 gap-3"):
                        with ui.row().classes("w-full items-center justify-between"):
                            ui.label("📱 By App").classes("text-base font-bold text-slate-100")
                            ui.button(
                                "Export CSV",
                                icon="download",
                                on_click=lambda d=by_app: ui.download(
                                    d.to_csv(index=False).encode("utf-8"), "summary_by_app.csv"
                                ),
                            ).props("outline dense color=indigo-3").classes("text-xs rounded-lg")
                        app_rows = by_app.to_dict("records")
                        ui.table(
                            columns=[
                                {"name": "App", "label": "App", "field": "App", "align": "left", "sortable": True},
                                {"name": "Category", "label": "Category", "field": "Category", "align": "left", "sortable": True},
                                {"name": "Minutes", "label": "Minutes", "field": "Minutes", "align": "right", "sortable": True},
                                {"name": "Hours", "label": "Hours", "field": "Hours", "align": "right", "sortable": True},
                                {"name": "Share (%)", "label": "Share %", "field": "Share (%)", "align": "right", "sortable": True},
                            ],
                            rows=app_rows,
                        ).classes("w-full premium-table")

                    with ui.card().classes("glass-card p-5 gap-3"):
                        with ui.row().classes("w-full items-center justify-between"):
                            ui.label("🗂️ By Category").classes("text-base font-bold text-slate-100")
                            ui.button(
                                "Export CSV",
                                icon="download",
                                on_click=lambda d=by_cat: ui.download(
                                    d.to_csv(index=False).encode("utf-8"), "summary_by_category.csv"
                                ),
                            ).props("outline dense color=indigo-3").classes("text-xs rounded-lg")
                        cat_rows = by_cat.to_dict("records")
                        ui.table(
                            columns=[
                                {"name": "Category", "label": "Category", "field": "Category", "align": "left", "sortable": True},
                                {"name": "Minutes", "label": "Minutes", "field": "Minutes", "align": "right", "sortable": True},
                                {"name": "Hours", "label": "Hours", "field": "Hours", "align": "right", "sortable": True},
                                {"name": "Share (%)", "label": "Share %", "field": "Share (%)", "align": "right", "sortable": True},
                            ],
                            rows=cat_rows,
                        ).classes("w-full premium-table")

            # ----- Tab 3: Limit Tracker ----- #
            with ui.tab_panel(t_lim).classes("p-0 pt-2 gap-4 flex flex-col"):
                over = an.over_limit_days(df, limit)
                within_days = kpi["days"] - len(over)
                compliance_pct = (100.0 * within_days / kpi["days"]) if kpi["days"] else 100.0

                if over.empty:
                    with ui.card().classes("w-full glass-card p-6 border-emerald-500/40"):
                        ui.label(
                            f"🎉 100% Compliance! Zero days exceeded your {an.fmt_minutes(limit)} daily limit."
                        ).classes("text-emerald-300 text-base font-bold")
                else:
                    worst = over.loc[over["Minutes Over"].idxmax()]
                    lim_cards = [
                        ("Compliance Rate", f"{compliance_pct:.0f}%", f"{within_days} days within limit"),
                        ("Days Over Limit", str(len(over)), f"out of {kpi['days']} days"),
                        ("Worst Day", f"{worst['Date']:%d %b}", f"+{int(worst['Minutes Over'])} min over"),
                        ("Avg Overshoot", an.fmt_minutes(over["Minutes Over"].mean()), "on over-limit days"),
                    ]
                    with ui.element("div").classes("w-full grid grid-cols-1 sm:grid-cols-2 xl:grid-cols-4 gap-4"):
                        for t, v, s in lim_cards:
                            with ui.column().classes("kpi-card gap-1"):
                                ui.label(t).classes("text-[11px] font-bold uppercase tracking-wider text-slate-400")
                                ui.label(v).classes("text-2xl font-extrabold text-slate-50")
                                ui.label(s).classes("text-xs text-slate-400")

                    table_df = over.assign(
                        Date=over["Date"].dt.strftime("%Y-%m-%d"),
                        **{"Total Time": over["Total"].apply(an.fmt_minutes)},
                    )[["Date", "Weekday", "Total", "Total Time", "Limit", "Minutes Over"]]

                    with ui.card().classes("w-full glass-card p-5 gap-3"):
                        with ui.row().classes("w-full items-center justify-between"):
                            ui.label(f"Days Exceeding {an.fmt_minutes(limit)}").classes(
                                "text-base font-bold text-slate-100"
                            )
                            ui.button(
                                "Export Over-Limit CSV",
                                icon="download",
                                on_click=lambda d=table_df: ui.download(
                                    d.to_csv(index=False).encode("utf-8"), "over_limit_days.csv"
                                ),
                            ).props("outline dense color=rose-3").classes("text-xs rounded-lg")
                        ui.table(
                            columns=[
                                {"name": "Date", "label": "Date", "field": "Date", "align": "left", "sortable": True},
                                {"name": "Weekday", "label": "Weekday", "field": "Weekday", "align": "left"},
                                {"name": "Total Time", "label": "Total Time", "field": "Total Time", "align": "right"},
                                {"name": "Limit", "label": "Limit (m)", "field": "Limit", "align": "right"},
                                {"name": "Minutes Over", "label": "Over (m)", "field": "Minutes Over", "align": "right", "sortable": True},
                            ],
                            rows=table_df.to_dict("records"),
                        ).classes("w-full premium-table")

            # ----- Tab 4: Smart 2-Week Goals ----- #
            with ui.tab_panel(t_goal).classes("p-0 pt-2 gap-4 flex flex-col"):
                plan = an.generate_goals(df, reduction=state["reduction_pct"] / 100)

                with ui.row().classes("w-full items-center justify-between flex-wrap gap-2"):
                    with ui.column().classes("gap-0.5"):
                        ui.label("🎯 Your Personalised 7-Day Action Plan").classes(
                            "text-lg font-bold text-slate-100"
                        )
                        ui.label(
                            f"Based on your most recent {plan.days_in_window} days "
                            f"({plan.window_start:%d %b} → {plan.window_end:%d %b}). "
                            "Study and Utility apps are excluded from distraction caps."
                        ).classes("text-xs text-slate-400")
                    ui.button(
                        "Download Plan (.txt)",
                        icon="download",
                        on_click=lambda p=plan: ui.download(
                            an.plan_to_text(p).encode("utf-8"), "screen_time_goal_plan.txt"
                        ),
                    ).props("unelevated color=indigo").classes("rounded-xl text-xs font-semibold px-4")

                if plan.short_window:
                    ui.label(
                        f"ℹ️ Only {plan.days_in_window} days available in this window (fewer than {an.GOAL_WINDOW_DAYS})."
                    ).classes("text-xs text-cyan-300")

                goal_kpis = [
                    ("14-Day Daily Avg", an.fmt_minutes(plan.daily_avg), "baseline usage"),
                    ("Daily Target", an.fmt_minutes(plan.overall_target), f"-{an.fmt_minutes(plan.daily_saving)} / day"),
                    ("Saved / Week", an.fmt_hours(plan.weekly_minutes_saved), "projected gain"),
                    ("Saved / Month", an.fmt_hours(plan.monthly_minutes_saved), "30-day projection"),
                ]
                with ui.element("div").classes("w-full grid grid-cols-1 sm:grid-cols-2 xl:grid-cols-4 gap-4"):
                    for t, v, s in goal_kpis:
                        with ui.column().classes("kpi-card gap-1"):
                            ui.label(t).classes("text-[11px] font-bold uppercase tracking-wider text-slate-400")
                            ui.label(v).classes("text-2xl font-extrabold text-slate-50")
                            ui.label(s).classes("text-xs text-emerald-300 font-medium")

                if plan.app_goals:
                    with ui.element("div").classes("w-full grid grid-cols-1 md:grid-cols-2 gap-4"):
                        for goal in plan.app_goals:
                            cut_pct = (
                                int(round(100 * goal.daily_saving / goal.current_daily))
                                if goal.current_daily > 0
                                else 0
                            )
                            with ui.column().classes("glass-card p-5 gap-2"):
                                with ui.row().classes("w-full items-center justify-between"):
                                    ui.label(f"🎯 {goal.app}").classes("text-lg font-bold text-slate-50")
                                    ui.label(f"{goal.category} · -{cut_pct}%").classes(
                                        "px-3 py-0.5 rounded-full text-xs font-semibold "
                                        "bg-emerald-500/15 text-emerald-300 border border-emerald-400/30"
                                    )
                                ui.label(f"{goal.target_daily} min / day").classes(
                                    "text-2xl font-extrabold text-indigo-300"
                                )
                                ui.label(
                                    f"Down from {goal.current_daily:.0f} min/day (saves ~{goal.daily_saving:.0f} min/day)"
                                ).classes("text-xs text-slate-400")

                    compare = pd.DataFrame(
                        {
                            "App": [g.app for g in plan.app_goals] * 2,
                            "Type": ["Current average"] * len(plan.app_goals)
                            + ["Next-7-day cap"] * len(plan.app_goals),
                            "Minutes/day": [round(g.current_daily) for g in plan.app_goals]
                            + [g.target_daily for g in plan.app_goals],
                        }
                    )
                    with ui.card().classes("w-full glass-card p-4"):
                        cmp_fig = px.bar(
                            compare,
                            x="App",
                            y="Minutes/day",
                            color="Type",
                            barmode="group",
                            text="Minutes/day",
                            title="Current Usage vs Your New Daily Caps",
                            color_discrete_map={
                                "Current average": "#F43F5E",
                                "Next-7-day cap": "#10B981",
                            },
                        )
                        cmp_fig.update_traces(textposition="outside", cliponaxis=False)
                        cmp_fig.update_layout(
                            margin=dict(t=48, b=15, l=15, r=15),
                            legend=dict(orientation="h", y=-0.22, title_text=""),
                            xaxis_title=None,
                        )
                        ui.plotly(style_figure(cmp_fig, 310)).classes("w-full")
                else:
                    ui.label("No distraction apps found in this window (everything is Study/Utility).").classes(
                        "text-sm text-emerald-300"
                    )

                if plan.peak_weekday:
                    watch_txt = f" Watch {plan.peak_day_top_app} that day." if plan.peak_day_top_app else ""
                    ui.label(
                        f"📅 Highest-usage day: {plan.peak_weekday} "
                        f"(averaging {an.fmt_minutes(plan.peak_weekday_avg)}).{watch_txt}"
                    ).classes(
                        "w-full px-4 py-3 rounded-xl bg-amber-500/15 border border-amber-400/30 "
                        "text-amber-200 text-sm font-semibold"
                    )

                with ui.column().classes("w-full gap-2"):
                    ui.label("✅ Action Items").classes("text-base font-bold text-slate-100")
                    for idx, tip in enumerate(plan.recommendations, 1):
                        ui.html(
                            f'<div class="action-card text-sm text-slate-200">'
                            f'<strong>{idx}.</strong> {html.escape(tip)}</div>'
                        )

    def refresh_all() -> None:
        render_mode_panel.refresh()
        render_date_controls.refresh()
        render_analytics.refresh()

    with main_col:
        render_mode_panel()
        render_analytics()
    render_date_controls()


# --------------------------------------------------------------------------- #
# Entrypoint
# --------------------------------------------------------------------------- #

if __name__ in {"__main__", "__mp_main__"}:
    parser = argparse.ArgumentParser(add_help=False)
    parser.add_argument("--port", type=int, default=8080)
    parser.add_argument("--no-browser", action="store_true")
    args, _ = parser.parse_known_args(sys.argv[1:])

    chosen_port = _pick_free_port(args.port)
    ui.run(
        title="Screen-Time Analyser",
        favicon="📱",
        port=chosen_port,
        dark=True,
        reload=False,
        show=not args.no_browser,
        uvicorn_logging_level="warning",
    )
