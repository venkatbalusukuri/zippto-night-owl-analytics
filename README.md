# Zippto Night Owl: Are Late-Night Orders Making or Losing Money?

[![Python](https://img.shields.io/badge/Python-3.10+-blue.svg)](https://www.python.org/)
[![DuckDB](https://img.shields.io/badge/SQL-DuckDB-FFC107.svg)](https://duckdb.org/)
[![Dashboard](https://img.shields.io/badge/Live%20Dashboard-Streamlit-FF4B4B.svg)](https://zippto-night-owl-analytics-pro.streamlit.app/)

**🔗 Live Dashboard:** [zippto-night-owl-analytics-pro.streamlit.app](https://zippto-night-owl-analytics-pro.streamlit.app/) · **📄 PDF Report:** [Zippto_Night_Owl_Report.pdf](reports/Zippto_Night_Owl_Report.pdf) · **📝 CFO Memo:** [CFO_MEMO.md](reports/CFO_MEMO.md)

An end-to-end analytics case study settling the CFO vs. Growth debate on **Zippto's midnight-to-4 AM IST delivery launch** (`zippto_night_owl_v1.1`, 340,249 raw rows across 16 weeks and 4 cities).

## Executive Verdict

**Fix & Focus — do not shut down Night Owl.**
- Under status quo, Night Owl **lost ₹6.32 lakh (−₹21.52/order)** over 8 weeks (29,343 delivered orders) vs. **+₹1.40 crore (+₹97.17/order)** during the day.
- Core night orders are **variable-margin positive** (**+₹48.71/order** blended; **+₹61.99** at full ₹25 fee). Losses come from **under-utilized fixed store costs** (**83.8%** of losses are in Gurugram & Hyderabad) and the **₹25 free-delivery waiver** (**₹3.94 lakh** foregone).
- The free-delivery experiment lifted 8-week night orders/user by **+14.85%** (*p* = 1.66×10⁻¹⁰), but **novelty collapsed from +36.6% (W1) to −0.03% (W8, *p* = 0.994)** while destroying **−₹2.63 lakh** in variable margin (**−₹129.23 per incremental order**).
- **Recommended action:** Restore the ₹25 night fee, keep **Bengaluru & Mumbai** open (**+₹1.54 lakh / 8 weeks**, or +₹63.5k conservative), and pause or consolidate **Gurugram & Hyderabad** (4 → 2 night stores/city).

![Night Owl Unit Economics Waterfall](outputs/charts/02_night_waterfall.png)

## Key Deliverables

| Deliverable | Path | Description |
|---|---|---|
| **1-Page CFO Memo (M6)** | [`reports/CFO_MEMO.md`](reports/CFO_MEMO.md) | Decision, 3 evidence pillars, scenarios & risks |
| **Full Report (M1–M7 + Bonus)** | [`reports/REPORT.md`](reports/REPORT.md) | Complete audit, economics, experiment, AI judgment & bonus |
| **PDF Report (Public-ready)** | [`reports/Zippto_Night_Owl_Report.pdf`](reports/Zippto_Night_Owl_Report.pdf) | 6-page formatted report (Page 1 = standalone CFO memo) |
| **12 SQL Queries (M3)** | [`sql/02_12_questions.sql`](sql/02_12_questions.sql) | Exact DuckDB SQL queries producing every answer |
| **SQL Cleaning Pipeline (M1)** | [`sql/01_clean_pipeline.sql`](sql/01_clean_pipeline.sql) | Reference SQL raw → clean transformation |
| **Interactive Dashboard (M5 + Chat)** | [Live App](https://zippto-night-owl-analytics-pro.streamlit.app/) · [`app/streamlit_app.py`](app/streamlit_app.py) | 7-tab Streamlit dashboard with drill-down, simulator & "Ask the Data" |

## The 12 Business Questions (Quick View)

| # | Metric | Answer |
|---|---|---|
| Q1 | Delivered orders after cleaning (16 wks) | **316,981** |
| Q2 | Net GMV by city since launch (ranked) | #1 Bengaluru ₹32.12M · #2 Mumbai ₹29.16M · #3 Gurugram ₹17.02M · #4 Hyderabad ₹16.82M |
| Q3 | Night order share since launch | **16.89%** (29,343 / 173,726) |
| Q4 | AOV (GMV), night vs day | Night **₹475.08** · Day **₹575.30** |
| Q5 | On-time %, night vs day | Night **80.31%** · Day **66.58%** |
| Q6 | Contribution margin / order | Night **−₹21.52** · Day **+₹97.17** |
| Q7 | Worst city CM / night order | **Hyderabad (−₹52.14/order)** |
| Q8 | Night repeat rate (≥2 night orders) | **85.72%** (7,687 / 8,968) |
| Q9 | Refund rate (refunded GMV / GMV) | Night **2.72%** · Day **1.81%** |
| Q10 | Duplicate order rows removed | **3,702** (3,685 non-test + 17 test; 1,133 exact + 2,569 alias/cross-system) |
| Q11 | Raw rows stamped in UTC | **102,224** |
| Q12 | Experiment night orders/user & lift | Free **0.7467** · Control **0.6501** · Lift **+14.85%** |

## Experiment Novelty Decay

![Experiment Novelty Effect and City Heterogeneity](outputs/charts/04_experiment_novelty_city.png)

## Reproduce Locally

```bash
pip install -r requirements.txt
python src/clean_data.py              # Clean raw data -> parquet, DuckDB & M1 audit
python src/analyze.py                 # Execute SQL Q1-Q12, M2, M4, Bonus & charts
python src/generate_report_pdf.py     # Build reports/Zippto_Night_Owl_Report.pdf
streamlit run app/streamlit_app.py    # Launch interactive dashboard + Ask the Data
```

## Live Dashboard
Deployed on Streamlit Community Cloud: **[https://zippto-night-owl-analytics-pro.streamlit.app/](https://zippto-night-owl-analytics-pro.streamlit.app/)**
