"""
analyser.py - Core backend logic for the Screen-Time Analyser.

Responsibilities
----------------
1. Load a CSV (path, bytes, text or file-like upload) and validate its headers.
2. Clean the data (bad dates, bad minutes, blank apps) and report what was dropped.
3. Compute KPIs, summary tables and over-limit days.
4. Run the "Smart 2-Week Goal Engine" that turns the most recent 14 days of
   usage into concrete targets for the next 7 days.

This module has no Streamlit dependency, so it can be imported and tested on
its own (``python analyser.py`` runs a quick self-check on sample_data.csv).
"""

from __future__ import annotations

import contextlib
import csv
import ctypes
import datetime as dt
import hashlib
import io
import math
import os
import random
import re
import sqlite3
import sys
import threading
import time
from dataclasses import dataclass, field
from typing import Dict, List, Optional, Tuple

import pandas as pd

# --------------------------------------------------------------------------- #
# Constants
# --------------------------------------------------------------------------- #

REQUIRED_COLUMNS = ["Date", "App", "Category", "Minutes"]

# Categories that are NOT counted as "distractions" by the goal engine.
NON_DISTRACTION_CATEGORIES = ("study", "utility")

DEFAULT_LIMIT_MINUTES = 180
GOAL_WINDOW_DAYS = 14
DEFAULT_REDUCTION = 0.20


class DataValidationError(Exception):
    """Raised when the uploaded data cannot be used (bad format, empty, ...)."""


# --------------------------------------------------------------------------- #
# Formatting helpers
# --------------------------------------------------------------------------- #

def fmt_minutes(minutes: float) -> str:
    """Format minutes as 'Xh Ym' (or 'Ym' when under an hour)."""
    total = int(round(float(minutes)))
    hours, mins = divmod(max(total, 0), 60)
    return f"{mins}m" if hours == 0 else f"{hours}h {mins}m"


def fmt_hours(minutes: float) -> str:
    """Format minutes as decimal hours, e.g. 114 -> '1.9 h'."""
    return f"{minutes / 60:.1f} h"


# --------------------------------------------------------------------------- #
# Loading & cleaning
# --------------------------------------------------------------------------- #

def _read_text(source) -> str:
    """Turn a path / bytes / str / file-like object into decoded CSV text."""
    if isinstance(source, (str, os.PathLike)) and os.path.exists(str(source)):
        with open(source, "rb") as fh:
            raw = fh.read()
    elif isinstance(source, (bytes, bytearray)):
        raw = bytes(source)
    elif isinstance(source, str):
        # Not an existing path -> treat it as CSV text itself if it looks like one.
        if not source.strip():
            raise DataValidationError("The file is empty.")
        if "\n" in source or "," in source:
            return source
        raise DataValidationError(f"File not found: {source}")
    elif hasattr(source, "getvalue"):          # Streamlit UploadedFile / BytesIO
        raw = source.getvalue()
    elif hasattr(source, "read"):
        raw = source.read()
    else:
        raise DataValidationError("Unsupported input. Please provide a CSV file.")

    if isinstance(raw, str):
        return raw
    for encoding in ("utf-8-sig", "latin-1"):   # latin-1 never fails -> safe fallback
        try:
            return raw.decode(encoding)
        except UnicodeDecodeError:
            continue
    raise DataValidationError("Could not decode the file. Save it as UTF-8 CSV.")


def _normalise_headers(df: pd.DataFrame) -> pd.DataFrame:
    """Case-insensitive, whitespace-tolerant matching of the required headers."""
    lookup = {c.lower(): c for c in REQUIRED_COLUMNS}
    renamed = {col: lookup[str(col).strip().lower()]
               for col in df.columns if str(col).strip().lower() in lookup}
    df = df.rename(columns=renamed)

    missing = [c for c in REQUIRED_COLUMNS if c not in df.columns]
    if missing:
        found = ", ".join(str(c) for c in df.columns) or "none"
        raise DataValidationError(
            f"Missing required column(s): {', '.join(missing)}. "
            f"Expected headers: {', '.join(REQUIRED_COLUMNS)} (any letter case). "
            f"Found: {found}."
        )
    # If a header appears twice, keep the first occurrence only.
    df = df.loc[:, ~df.columns.duplicated()]
    return df[REQUIRED_COLUMNS].copy()


def _parse_dates(series: pd.Series) -> pd.Series:
    """Parse dates strictly as YYYY-MM-DD first, then fall back to flexible parsing."""
    text = series.astype("string").str.strip()
    parsed = pd.to_datetime(text, format="%Y-%m-%d", errors="coerce")
    failed = parsed.isna() & text.notna()
    if failed.any():
        try:
            fallback = pd.to_datetime(
                text[failed], format="mixed", dayfirst=True, errors="coerce"
            )
            parsed = parsed.copy()
            parsed.loc[failed] = fallback.astype(parsed.dtype)
        except (ValueError, TypeError):
            pass  # keep NaT -> row will be reported as invalid
    return parsed.dt.normalize()


def clean_data(df: pd.DataFrame) -> Tuple[pd.DataFrame, List[str]]:
    """
    Validate headers and clean rows.

    Returns (clean_df, warnings). Raises DataValidationError if nothing usable
    is left. Invalid rows are dropped, never silently: each issue is reported.
    """
    warnings: List[str] = []
    df = _normalise_headers(df)
    df = df.dropna(how="all")                       # blank lines are not "errors"
    total_rows = len(df)
    if total_rows == 0:
        raise DataValidationError("The file has headers but no data rows.")

    # Dates
    df["Date"] = _parse_dates(df["Date"])
    bad_date = df["Date"].isna()

    # Minutes: numeric, finite, non-negative
    minutes = pd.to_numeric(df["Minutes"], errors="coerce")
    bad_minutes = minutes.isna() | (minutes < 0) | minutes.isin([math.inf, -math.inf])

    # App / Category text
    for col in ("App", "Category"):
        cleaned = df[col].astype("string").str.strip()
        df[col] = cleaned.mask(cleaned == "", pd.NA)
    bad_app = df["App"].isna()
    df["Category"] = df["Category"].fillna("Uncategorised").str.title()

    invalid = bad_date | bad_minutes | bad_app
    if invalid.any():
        parts = []
        if bad_date.sum():
            parts.append(f"{int(bad_date.sum())} invalid date(s)")
        if bad_minutes.sum():
            parts.append(f"{int(bad_minutes.sum())} invalid/negative minute value(s)")
        if bad_app.sum():
            parts.append(f"{int(bad_app.sum())} blank app name(s)")
        warnings.append(
            f"Skipped {int(invalid.sum())} of {total_rows} rows ({'; '.join(parts)})."
        )

    keep = ~invalid
    df = df[keep].copy()
    df["Minutes"] = minutes[keep].round().astype(int)
    df["App"] = df["App"].astype(str)
    df["Category"] = df["Category"].astype(str)

    if df.empty:
        raise DataValidationError(
            "No valid rows remain after cleaning. Check that Date is YYYY-MM-DD "
            "and Minutes is a non-negative number."
        )
    df = df.sort_values(["Date", "App"]).reset_index(drop=True)
    return df, warnings


def load_csv(source) -> Tuple[pd.DataFrame, List[str]]:
    """
    Load and clean a CSV from a path, bytes, text or file-like object.

    Returns (clean_df, warnings). Raises DataValidationError with a
    user-friendly message for every kind of bad input.
    """
    text = _read_text(source)
    if not text.strip():
        raise DataValidationError("The file is empty.")
    try:
        # sep=None lets pandas sniff commas / semicolons / tabs.
        raw = pd.read_csv(io.StringIO(text), sep=None, engine="python",
                          skipinitialspace=True)
    except pd.errors.EmptyDataError:
        raise DataValidationError("The file is empty.")
    except (pd.errors.ParserError, ValueError, csv.Error) as exc:
        raise DataValidationError(f"Could not parse the file as CSV: {exc}")
    return clean_data(raw)


# --------------------------------------------------------------------------- #
# Metrics
# --------------------------------------------------------------------------- #

def daily_totals(df: pd.DataFrame) -> pd.DataFrame:
    """Total minutes per date (only dates that have data)."""
    out = df.groupby("Date", as_index=False)["Minutes"].sum()
    out = out.rename(columns={"Minutes": "Total"})
    out["Weekday"] = out["Date"].dt.day_name()
    return out


def summarise_by(df: pd.DataFrame, column: str) -> pd.DataFrame:
    """
    Summary table grouped by 'App' or 'Category':
    total minutes, hours and percentage share, sorted high -> low.
    """
    if column not in ("App", "Category"):
        raise ValueError("column must be 'App' or 'Category'")
    grouped = df.groupby(column, as_index=False)["Minutes"].sum()
    total = grouped["Minutes"].sum()
    grouped["Hours"] = (grouped["Minutes"] / 60).round(2)
    grouped["Share (%)"] = (100 * grouped["Minutes"] / total).round(1) if total else 0.0
    grouped = grouped.sort_values("Minutes", ascending=False).reset_index(drop=True)

    if column == "App":
        # Attach each app's dominant category (useful for colouring and tables).
        dominant = (df.groupby(["App", "Category"])["Minutes"].sum().reset_index()
                      .sort_values("Minutes", ascending=False)
                      .drop_duplicates("App")[["App", "Category"]])
        grouped = grouped.merge(dominant, on="App", how="left")
        grouped = grouped[["App", "Category", "Minutes", "Hours", "Share (%)"]]
    return grouped


def over_limit_days(df: pd.DataFrame, limit: int) -> pd.DataFrame:
    """Dates whose total exceeded `limit`, with how many minutes over."""
    daily = daily_totals(df)
    over = daily[daily["Total"] > limit].copy()
    over["Limit"] = int(limit)
    over["Minutes Over"] = over["Total"] - int(limit)
    return over.sort_values("Date").reset_index(drop=True)


def compute_kpis(df: pd.DataFrame, limit: int) -> dict:
    """Headline numbers for the KPI cards."""
    daily = daily_totals(df)
    total = int(df["Minutes"].sum())
    days = int(len(daily))
    apps = summarise_by(df, "App")
    top = apps.iloc[0]
    days_over = int((daily["Total"] > limit).sum())
    return {
        "total_minutes": total,
        "days": days,
        "daily_avg": total / days if days else 0.0,
        "top_app": str(top["App"]),
        "top_app_minutes": int(top["Minutes"]),
        "top_app_share": float(top["Share (%)"]),
        "days_over": days_over,
        "days_over_pct": (100 * days_over / days) if days else 0.0,
    }


def focus_breakdown(df: pd.DataFrame) -> dict:
    """Split total screen time into Study/Utility (focused) vs distraction."""
    total = int(df["Minutes"].sum())
    is_focus = df["Category"].str.lower().isin(NON_DISTRACTION_CATEGORIES)
    focus_min = int(df.loc[is_focus, "Minutes"].sum())
    distract_min = max(total - focus_min, 0)
    focus_pct = (100.0 * focus_min / total) if total else 0.0
    distract_pct = (100.0 * distract_min / total) if total else 0.0
    return {
        "focus_minutes": focus_min,
        "distraction_minutes": distract_min,
        "focus_pct": focus_pct,
        "distraction_pct": distract_pct,
    }


def weekday_summary(df: pd.DataFrame) -> pd.DataFrame:
    """Average daily screen time per weekday ordered Monday -> Sunday."""
    order = [
        "Monday", "Tuesday", "Wednesday", "Thursday",
        "Friday", "Saturday", "Sunday",
    ]
    daily = daily_totals(df)
    grouped = daily.groupby("Weekday", as_index=False)["Total"].mean()
    grouped["Weekday"] = pd.Categorical(grouped["Weekday"], categories=order, ordered=True)
    return grouped.sort_values("Weekday").reset_index(drop=True)


def daily_by_category(df: pd.DataFrame) -> pd.DataFrame:
    """Daily minutes broken down by Category, sorted chronologically."""
    out = df.groupby(["Date", "Category"], as_index=False)["Minutes"].sum()
    return out.sort_values(["Date", "Category"]).reset_index(drop=True)


# --------------------------------------------------------------------------- #
# Smart 2-Week Goal Engine
# --------------------------------------------------------------------------- #

@dataclass
class AppGoal:
    """A daily cap for one distraction app."""
    app: str
    category: str
    current_daily: float      # average minutes/day over the window
    target_daily: int         # recommended cap (minutes/day)
    daily_saving: float       # current_daily - target_daily


@dataclass
class GoalPlan:
    """Everything the UI needs to render the 7-day plan."""
    window_start: pd.Timestamp
    window_end: pd.Timestamp
    days_in_window: int
    daily_avg: float
    reduction: float
    app_goals: List[AppGoal] = field(default_factory=list)
    overall_target: int = 0
    daily_saving: float = 0.0
    weekly_minutes_saved: float = 0.0
    monthly_minutes_saved: float = 0.0
    peak_weekday: Optional[str] = None
    peak_weekday_avg: float = 0.0
    peak_day_top_app: Optional[str] = None
    short_window: bool = False
    recommendations: List[str] = field(default_factory=list)


def _nice_round(value: float) -> int:
    """Round to a human-friendly cap: nearest 5 min when >= 25, else nearest 1."""
    step = 5 if value >= 25 else 1
    return int(round(value / step) * step)


def generate_goals(df: pd.DataFrame,
                   reduction: float = DEFAULT_REDUCTION,
                   window_days: int = GOAL_WINDOW_DAYS) -> GoalPlan:
    """
    Slice the most recent `window_days` days and build a plan for the next 7 days.

    * 14-day daily average = total minutes / days that have data in the window.
    * Top 2 distraction apps = highest total minutes outside Study / Utility.
    * Each app gets a cap of (1 - reduction) x its current daily average.
    * Overall target = current average minus the savings from those caps.
    * Savings are projected to a week (x7) and a month (x30).
    """
    if df.empty:
        raise DataValidationError("No data available to build goals.")
    if not 0 < reduction < 1:
        raise ValueError("reduction must be between 0 and 1 (e.g. 0.20)")

    end = df["Date"].max()
    start = end - pd.Timedelta(days=window_days - 1)
    window = df[(df["Date"] >= start) & (df["Date"] <= end)]
    days = int(window["Date"].nunique())
    daily_avg = float(window["Minutes"].sum()) / days

    plan = GoalPlan(window_start=max(start, df["Date"].min()), window_end=end,
                    days_in_window=days, daily_avg=daily_avg, reduction=reduction,
                    short_window=days < window_days)

    # --- Top 2 distraction apps (exclude Study & Utility rows) -------------
    distraction = window[~window["Category"].str.lower().isin(NON_DISTRACTION_CATEGORIES)]
    top_apps = (distraction.groupby("App")["Minutes"].sum()
                .sort_values(ascending=False).head(2))
    for app, minutes in top_apps.items():
        current = float(minutes) / days
        target = _nice_round(current * (1 - reduction))
        if target > current * (1 - reduction):      # rounding must never loosen the goal
            target = int(current * (1 - reduction))
        category = (distraction[distraction["App"] == app]
                    .groupby("Category")["Minutes"].sum().idxmax())
        plan.app_goals.append(AppGoal(app, category, current, target,
                                      max(current - target, 0.0)))

    # --- Overall target and savings ----------------------------------------
    raw_saving = sum(g.daily_saving for g in plan.app_goals)
    plan.overall_target = int(round(daily_avg - raw_saving))
    plan.daily_saving = max(daily_avg - plan.overall_target, 0.0)
    plan.weekly_minutes_saved = plan.daily_saving * 7
    plan.monthly_minutes_saved = plan.daily_saving * 30

    # --- Highest-usage day of the week --------------------------------------
    per_day = daily_totals(window)
    by_weekday = per_day.groupby("Weekday")["Total"].mean()
    plan.peak_weekday = str(by_weekday.idxmax())
    plan.peak_weekday_avg = float(by_weekday.max())
    peak_rows = distraction[distraction["Date"].dt.day_name() == plan.peak_weekday]
    if not peak_rows.empty:
        plan.peak_day_top_app = str(peak_rows.groupby("App")["Minutes"].sum().idxmax())

    plan.recommendations = _build_recommendations(plan)
    return plan


def _build_recommendations(plan: GoalPlan) -> List[str]:
    """Plain-English action items for the next 7 days."""
    pct = int(round(plan.reduction * 100))
    tips: List[str] = []
    for goal in plan.app_goals:
        tips.append(
            f"Cap {goal.app} at {goal.target_daily} min/day "
            f"(you averaged {goal.current_daily:.0f} min; roughly a {pct}% cut). "
            f"Set an in-app timer or a phone app limit."
        )
    if not plan.app_goals:
        tips.append("No distraction apps found (everything is Study/Utility). "
                    "Keep it up and hold your current average.")
    if plan.daily_saving >= 1:
        tips.append(
            f"Aim for {fmt_minutes(plan.overall_target)} total per day "
            f"(down from {fmt_minutes(plan.daily_avg)})."
        )
    else:
        tips.append(f"Hold your daily total at about {fmt_minutes(plan.overall_target)}.")
    if plan.peak_weekday:
        suffix = (f" and keep an eye on {plan.peak_day_top_app}"
                  if plan.peak_day_top_app else "")
        tips.append(
            f"{plan.peak_weekday} is your heaviest day "
            f"(avg {fmt_minutes(plan.peak_weekday_avg)}). Plan an offline activity{suffix}."
        )
    return tips


def plan_to_text(plan: GoalPlan) -> str:
    """Render the plan as a downloadable plain-text summary."""
    lines = [
        "SCREEN-TIME ANALYSER - 7-DAY GOAL PLAN",
        "=" * 40,
        f"Based on: {plan.window_start:%d %b %Y} to {plan.window_end:%d %b %Y} "
        f"({plan.days_in_window} days with data)",
        f"Current daily average: {fmt_minutes(plan.daily_avg)}",
        f"Recommended daily target: {fmt_minutes(plan.overall_target)}",
        "",
        "App caps (per day):",
    ]
    for g in plan.app_goals:
        lines.append(f"  - {g.app} ({g.category}): {g.current_daily:.0f} -> {g.target_daily} min")
    lines += [
        "",
        f"Estimated time saved: {fmt_hours(plan.weekly_minutes_saved)} per week, "
        f"{fmt_hours(plan.monthly_minutes_saved)} per month",
        "",
        "Action items:",
    ]
    lines += [f"  {i}. {t}" for i, t in enumerate(plan.recommendations, 1)]
    return "\n".join(lines) + "\n"


# --------------------------------------------------------------------------- #
# Email Profile Store (SQLite, no CSV required)
# --------------------------------------------------------------------------- #

EMAIL_RE = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")

PRESET_PROFILES: Dict[str, Tuple[str, List[Tuple[str, str, int, int]]]] = {
    "aarav@campus.edu": (
        "Social & Video Heavy",
        [
            ("Instagram", "Social", 35, 85),
            ("YouTube", "Entertainment", 30, 80),
            ("WhatsApp", "Social", 18, 40),
            ("Spotify", "Entertainment", 12, 30),
            ("Chrome", "Utility", 10, 22),
            ("Notion", "Study", 8, 22),
            ("LeetCode", "Study", 8, 20),
        ],
    ),
    "priya@campus.edu": (
        "Focused Coder",
        [
            ("LeetCode", "Study", 35, 70),
            ("Notion", "Study", 25, 50),
            ("Chrome", "Utility", 15, 32),
            ("YouTube", "Entertainment", 15, 38),
            ("WhatsApp", "Social", 10, 24),
            ("Spotify", "Entertainment", 15, 35),
            ("Instagram", "Social", 5, 18),
        ],
    ),
    "rohan@campus.edu": (
        "Weekend Gamer",
        [
            ("BGMI", "Gaming", 20, 75),
            ("YouTube", "Entertainment", 25, 65),
            ("Instagram", "Social", 18, 45),
            ("WhatsApp", "Social", 12, 28),
            ("Chrome", "Utility", 10, 25),
            ("Notion", "Study", 10, 26),
        ],
    ),
    "meera@campus.edu": (
        "Balanced Student",
        [
            ("YouTube", "Entertainment", 18, 42),
            ("WhatsApp", "Social", 15, 32),
            ("Instagram", "Social", 12, 30),
            ("Notion", "Study", 20, 40),
            ("LeetCode", "Study", 15, 35),
            ("Spotify", "Entertainment", 15, 34),
            ("Chrome", "Utility", 12, 24),
        ],
    ),
}


def normalize_email(email: str) -> str:
    """Normalise email addresses to lowercase trimmed form."""
    return str(email).strip().lower()


def is_valid_email(email: str) -> bool:
    """Return True if the string looks like a valid email address."""
    return bool(EMAIL_RE.match(normalize_email(email)))


@contextlib.contextmanager
def _connect_db(db_path: os.PathLike | str):
    """Open SQLite DB, ensure schema exists, and close cleanly on exit."""
    conn = sqlite3.connect(str(db_path))
    try:
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS profiles (
                email TEXT PRIMARY KEY,
                label TEXT NOT NULL,
                created_at TEXT NOT NULL
            )
            """
        )
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS screen_time_entries (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                email TEXT NOT NULL,
                date TEXT NOT NULL,
                app TEXT NOT NULL,
                category TEXT NOT NULL,
                minutes INTEGER NOT NULL
            )
            """
        )
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS live_pc_entries (
                date TEXT NOT NULL,
                app TEXT NOT NULL,
                category TEXT NOT NULL,
                seconds INTEGER NOT NULL DEFAULT 0,
                PRIMARY KEY (date, app, category)
            )
            """
        )
        conn.commit()
        yield conn
    finally:
        conn.close()


def _generate_seed_entries(email: str, days: int = 21) -> Tuple[str, List[Tuple[str, str, str, int]]]:
    """Generate deterministic multi-day screen-time entries for an email."""
    clean = normalize_email(email)
    if clean in PRESET_PROFILES:
        label, apps = PRESET_PROFILES[clean]
        seed_int = int(hashlib.sha256(clean.encode("utf-8")).hexdigest()[:12], 16)
    else:
        label = "Custom Email Profile"
        seed_int = int(hashlib.sha256(clean.encode("utf-8")).hexdigest()[:12], 16)
        # Deterministic custom app mix derived from the email hash
        apps = [
            ("Instagram", "Social", 15, 65),
            ("YouTube", "Entertainment", 20, 70),
            ("WhatsApp", "Social", 12, 38),
            ("Chrome", "Utility", 10, 26),
            ("Notion", "Study", 12, 36),
            ("LeetCode", "Study", 10, 32),
            ("Spotify", "Entertainment", 10, 32),
            ("BGMI", "Gaming", 0, 40),
        ]

    rng = random.Random(seed_int)
    # Slight per-email multiplier so each custom email has a unique habit signature
    scale = 0.75 + (seed_int % 55) / 100.0 if clean not in PRESET_PROFILES else 1.0
    end_day = dt.date.today()
    rows: List[Tuple[str, str, str, int]] = []
    for offset in range(days - 1, -1, -1):
        day = end_day - dt.timedelta(days=offset)
        weekend_boost = 1.22 if day.weekday() >= 5 else 1.0
        date_str = day.strftime("%Y-%m-%d")
        for app, cat, low, high in apps:
            if low == 0 and rng.random() < 0.35:
                continue
            raw_min = rng.randint(low, high)
            factor = weekend_boost if cat not in ("Study", "Utility") else 1.0
            mins = max(3, int(round(raw_min * scale * factor)))
            rows.append((date_str, app, cat, mins))
    return label, rows


def ensure_preset_profiles(db_path: os.PathLike | str) -> None:
    """Seed preset demo email profiles once so quick-pick pills always exist."""
    for preset_email in PRESET_PROFILES:
        get_or_create_email_profile(preset_email, db_path)


def list_saved_emails(db_path: os.PathLike | str) -> List[str]:
    """Return all saved profile emails ordered with presets first."""
    with _connect_db(db_path) as conn:
        rows = conn.execute(
            "SELECT email FROM profiles ORDER BY created_at ASC, email ASC"
        ).fetchall()
    return [r[0] for r in rows]


def get_or_create_email_profile(
    email: str, db_path: os.PathLike | str
) -> Tuple[pd.DataFrame, str, bool]:
    """
    Fetch an email's screen-time log from SQLite, creating a deterministic local
    profile on first lookup so users can view analytics without any CSV file.

    Returns (raw_df, profile_label, was_created).
    """
    clean = normalize_email(email)
    if not is_valid_email(clean):
        raise DataValidationError("Please enter a valid email address (e.g. name@example.com).")

    created = False
    with _connect_db(db_path) as conn:
        row = conn.execute(
            "SELECT label FROM profiles WHERE email = ?", (clean,)
        ).fetchone()
        if row is None:
            label, seed_rows = _generate_seed_entries(clean)
            now_iso = dt.datetime.now(dt.timezone.utc).isoformat()
            conn.execute(
                "INSERT INTO profiles (email, label, created_at) VALUES (?, ?, ?)",
                (clean, label, now_iso),
            )
            conn.executemany(
                "INSERT INTO screen_time_entries (email, date, app, category, minutes) "
                "VALUES (?, ?, ?, ?, ?)",
                [(clean, d, a, c, m) for d, a, c, m in seed_rows],
            )
            conn.commit()
            created = True
        else:
            label = str(row[0])

        df = pd.read_sql_query(
            "SELECT date AS Date, app AS App, category AS Category, minutes AS Minutes "
            "FROM screen_time_entries WHERE email = ? ORDER BY date ASC, app ASC",
            conn,
            params=(clean,),
        )
    return df, label, created


def add_email_entry(
    email: str, date_str: str, app: str, category: str, minutes: int, db_path: os.PathLike | str
) -> None:
    """Append one screen-time entry for an email profile."""
    clean = normalize_email(email)
    get_or_create_email_profile(clean, db_path)
    with _connect_db(db_path) as conn:
        conn.execute(
            "INSERT INTO screen_time_entries (email, date, app, category, minutes) "
            "VALUES (?, ?, ?, ?, ?)",
            (clean, date_str, app.strip(), category.strip() or "Other", int(minutes)),
        )
        conn.commit()


def replace_email_entries(email: str, df: pd.DataFrame, db_path: os.PathLike | str) -> None:
    """Replace all stored entries for an email profile (used by inline table edits)."""
    clean = normalize_email(email)
    get_or_create_email_profile(clean, db_path)
    records: List[Tuple[str, str, str, str, int]] = []
    for _, r in df.iterrows():
        d_val = str(r.get("Date", "")).strip()
        a_val = str(r.get("App", "")).strip()
        c_val = str(r.get("Category", "Other")).strip() or "Other"
        try:
            m_val = int(round(float(r.get("Minutes", 0))))
        except (ValueError, TypeError):
            continue
        if d_val and a_val and m_val >= 0:
            records.append((clean, d_val, a_val, c_val, m_val))
    with _connect_db(db_path) as conn:
        conn.execute("DELETE FROM screen_time_entries WHERE email = ?", (clean,))
        if records:
            conn.executemany(
                "INSERT INTO screen_time_entries (email, date, app, category, minutes) "
                "VALUES (?, ?, ?, ?, ?)",
                records,
            )
        conn.commit()


def clear_email_entries(email: str, db_path: os.PathLike | str) -> None:
    """Remove all entries for an email profile so the user can log from scratch."""
    clean = normalize_email(email)
    get_or_create_email_profile(clean, db_path)
    with _connect_db(db_path) as conn:
        conn.execute("DELETE FROM screen_time_entries WHERE email = ?", (clean,))
        conn.commit()


# --------------------------------------------------------------------------- #
# Live Windows PC Screen-Time Tracker (no CSV required)
# --------------------------------------------------------------------------- #

_BROWSER_EXES = {
    "chrome.exe": "Chrome",
    "msedge.exe": "Edge",
    "firefox.exe": "Firefox",
    "brave.exe": "Brave",
    "opera.exe": "Opera",
}

_APP_MAP = {
    "code.exe": ("VS Code", "Study"),
    "pycharm64.exe": ("PyCharm", "Study"),
    "notion.exe": ("Notion", "Study"),
    "obsidian.exe": ("Obsidian", "Study"),
    "winword.exe": ("Word", "Study"),
    "excel.exe": ("Excel", "Study"),
    "powerpnt.exe": ("PowerPoint", "Study"),
    "spotify.exe": ("Spotify", "Entertainment"),
    "vlc.exe": ("VLC", "Entertainment"),
    "whatsapp.exe": ("WhatsApp", "Social"),
    "discord.exe": ("Discord", "Social"),
    "telegram.exe": ("Telegram", "Social"),
    "steam.exe": ("Steam", "Gaming"),
    "windowsterminal.exe": ("Terminal", "Utility"),
    "powershell.exe": ("PowerShell", "Utility"),
    "pwsh.exe": ("PowerShell", "Utility"),
    "explorer.exe": ("File Explorer", "Utility"),
}

_TITLE_KEYWORDS = [
    ("youtube", "YouTube", "Entertainment"),
    ("netflix", "Netflix", "Entertainment"),
    ("spotify", "Spotify", "Entertainment"),
    ("instagram", "Instagram", "Social"),
    ("whatsapp", "WhatsApp", "Social"),
    ("facebook", "Facebook", "Social"),
    ("reddit", "Reddit", "Social"),
    ("x.com", "X (Twitter)", "Social"),
    ("leetcode", "LeetCode", "Study"),
    ("github", "GitHub", "Study"),
    ("notion", "Notion", "Study"),
    ("stackoverflow", "Stack Overflow", "Study"),
    ("chatgpt", "ChatGPT", "Study"),
    ("gemini", "Gemini", "Study"),
    ("docs.google", "Google Docs", "Study"),
]


def _classify_window(exe_name: str, title: str) -> Tuple[str, str]:
    """Map a Windows executable name and window title to (App, Category)."""
    exe_low = exe_name.strip().lower()
    title_low = title.strip().lower()

    if exe_low in _BROWSER_EXES:
        for kw, app_label, cat in _TITLE_KEYWORDS:
            if kw in title_low:
                return app_label, cat
        return _BROWSER_EXES[exe_low], "Utility"

    if exe_low in _APP_MAP:
        return _APP_MAP[exe_low]

    friendly = os.path.splitext(exe_name)[0].strip() or "Windows App"
    return friendly.title(), "Utility"


def detect_active_windows_app() -> Optional[Tuple[str, str, str]]:
    """
    Detect the currently focused Windows app.
    Returns (app_name, category, window_title) or None if unavailable.
    """
    if sys.platform != "win32":
        return None
    try:
        user32 = ctypes.windll.user32
        kernel32 = ctypes.windll.kernel32
        hwnd = user32.GetForegroundWindow()
        if not hwnd:
            return None

        pid = ctypes.c_ulong()
        user32.GetWindowThreadProcessId(hwnd, ctypes.byref(pid))
        if not pid.value:
            return None

        title_buf = ctypes.create_unicode_buffer(512)
        user32.GetWindowTextW(hwnd, title_buf, 512)
        title = title_buf.value.strip()

        exe_name = ""
        # PROCESS_QUERY_LIMITED_INFORMATION = 0x1000
        hproc = kernel32.OpenProcess(0x1000, False, pid.value)
        if hproc:
            try:
                path_buf = ctypes.create_unicode_buffer(512)
                size = ctypes.c_ulong(512)
                if kernel32.QueryFullProcessImageNameW(hproc, 0, path_buf, ctypes.byref(size)):
                    exe_name = os.path.basename(path_buf.value)
            finally:
                kernel32.CloseHandle(hproc)

        if not exe_name and not title:
            return None
        app_name, category = _classify_window(exe_name or "app.exe", title)
        return app_name, category, title or app_name
    except Exception:
        return None


def record_live_seconds(db_path: os.PathLike | str, date_str: str, app: str, category: str, seconds: int) -> None:
    """Increment live screen-time seconds for (date, app, category) in SQLite."""
    if seconds <= 0:
        return
    with _connect_db(db_path) as conn:
        conn.execute(
            """
            INSERT INTO live_pc_entries (date, app, category, seconds)
            VALUES (?, ?, ?, ?)
            ON CONFLICT(date, app, category)
            DO UPDATE SET seconds = seconds + excluded.seconds
            """,
            (date_str, app, category, int(seconds)),
        )
        conn.commit()


def get_live_pc_df(db_path: os.PathLike | str) -> pd.DataFrame:
    """Return tracked live PC usage with Seconds and rounded Minutes (>=1)."""
    with _connect_db(db_path) as conn:
        df = pd.read_sql_query(
            "SELECT date AS Date, app AS App, category AS Category, seconds AS Seconds "
            "FROM live_pc_entries ORDER BY date DESC, seconds DESC",
            conn,
        )
    if df.empty:
        df["Minutes"] = pd.Series(dtype=int)
    else:
        df["Minutes"] = df["Seconds"].apply(lambda s: max(1, int(math.ceil(float(s) / 60.0))))
    return df


def clear_live_pc_entries(db_path: os.PathLike | str) -> None:
    """Clear all recorded live PC screen-time rows."""
    with _connect_db(db_path) as conn:
        conn.execute("DELETE FROM live_pc_entries")
        conn.commit()


class LiveWindowTracker:
    """Background thread that polls the active Windows app every `interval` seconds."""

    def __init__(self, db_path: os.PathLike | str, interval: int = 2) -> None:
        self.db_path = str(db_path)
        self.interval = max(1, int(interval))
        self._lock = threading.Lock()
        self._stop_event = threading.Event()
        self._thread: Optional[threading.Thread] = None
        self._current: Optional[Tuple[str, str, str]] = None
        self._last_poll: Optional[dt.datetime] = None

    def is_running(self) -> bool:
        return self._thread is not None and self._thread.is_alive()

    def start(self) -> None:
        with self._lock:
            if self.is_running():
                return
            self._stop_event.clear()
            self._thread = threading.Thread(target=self._loop, daemon=True, name="LiveWindowTracker")
            self._thread.start()

    def stop(self) -> None:
        with self._lock:
            self._stop_event.set()

    def snapshot(self) -> Tuple[bool, Optional[Tuple[str, str, str]], Optional[dt.datetime]]:
        with self._lock:
            return self.is_running(), self._current, self._last_poll

    def _loop(self) -> None:
        while not self._stop_event.is_set():
            info = detect_active_windows_app()
            now = dt.datetime.now()
            with self._lock:
                self._current = info
                self._last_poll = now
            if info is not None:
                app_name, category, _ = info
                record_live_seconds(
                    self.db_path,
                    now.strftime("%Y-%m-%d"),
                    app_name,
                    category,
                    self.interval,
                )
            self._stop_event.wait(self.interval)


# --------------------------------------------------------------------------- #
# Quick self-check:  python analyser.py
# --------------------------------------------------------------------------- #

if __name__ == "__main__":
    here = os.path.dirname(os.path.abspath(__file__))
    data, notes = load_csv(os.path.join(here, "sample_data.csv"))
    print(f"Loaded {len(data)} rows; warnings: {notes or 'none'}")
    print(compute_kpis(data, DEFAULT_LIMIT_MINUTES))
    print(over_limit_days(data, DEFAULT_LIMIT_MINUTES))
    print(plan_to_text(generate_goals(data)))
