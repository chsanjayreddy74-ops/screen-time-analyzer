# 📱 Screen-Time Analyser

**Python Hackathon · A.Y. 2026-27**

An interactive Streamlit dashboard that turns a simple screen-time CSV into KPIs, charts, a daily-limit tracker and a **Smart 2-Week Goal Engine** that builds a personalised plan for the next 7 days.

## Features

| Area | What it does |
|---|---|
| Flexible CSV loader | Upload any CSV, or click **Load Sample Student Data**. Headers are matched case-insensitively. Bad rows are skipped and reported; wrong formats show a clear error. |
| KPI cards | Total Screen Time (h/m), Daily Average, Top App, Days Above Limit |
| Summary tables | Minutes, hours and % share by **App** and by **Category** (CSV download) |
| Limit tracker | Sidebar slider (default 180 min); lists every over-limit date and the minutes over |
| Charts | Category donut, ranked horizontal app bars, daily trend with limit line (red = over, amber = within 15% of the limit) |
| Goal engine | Uses the latest 14 days to set caps for the top 2 distraction apps, a daily target and projected weekly/monthly hours saved |

## Project structure

```
screen_time_analyser/
├── app.py            # Streamlit UI (sidebar, KPI cards, charts, goals)
├── analyser.py       # Loading, cleaning, metrics, goal engine (no UI code)
├── sample_data.csv   # 21 days of realistic Indian-college-student usage
├── requirements.txt
└── README.md
```

## Setup and run

Requires Python 3.9 or newer.

```bash
# 1. (optional) create a virtual environment
python -m venv venv
source venv/bin/activate        # Windows: venv\Scripts\activate

# 2. install dependencies
pip install -r requirements.txt

# 3. start the app
streamlit run app.py
```

The app opens at http://localhost:8501. Click **Load Sample Student Data** in the sidebar to see everything straight away.

You can also check the backend without the UI: `python analyser.py`.

## CSV format

| Column | Meaning | Example |
|---|---|---|
| `Date` | Day of use, `YYYY-MM-DD` | `2026-11-16` |
| `App` | App name | `Instagram` |
| `Category` | Social, Entertainment, Study, Utility, Gaming (any label works) | `Social` |
| `Minutes` | Whole minutes used that day | `45` |

Multiple rows per day are expected (one per app). Invalid dates, non-numeric or negative minutes and blank app names are dropped with a warning.

## How the 2-week goal engine works

1. Take the most recent 14 days in the data (ending at the latest date).
2. **Daily average** = total minutes ÷ days that have data in that window.
3. **Distraction apps** = the 2 apps with the most minutes, ignoring `Study` and `Utility` categories.
4. **App caps** = current daily average × (1 − reduction), default 20% (adjustable in the sidebar), rounded to a friendly number.
5. **Overall daily target** = current average minus the minutes saved by those caps.
6. **Savings** = daily saving × 7 (per week) and × 30 (per month), shown in hours.
7. The **highest-usage weekday** is flagged, along with the distraction app you use most that day.

## Notes

- If you apply a date-range filter in the sidebar, every KPI, chart and the goal plan uses only that range.
- If fewer than 14 days are available, the plan uses what exists and says so.
