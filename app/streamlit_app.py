"""
Zippto Night Owl — Interactive Executive Dashboard (Streamlit + Plotly + DuckDB)

Covers:
  - M5: Orders, GMV, AOV, CM/order, repeat rate, on-time %, filtered by city, hour band,
        week, and experiment group, with store-level and hourly drill-down
  - Interactive P&L Scenario Simulator (fee, cities, promo, store consolidation)
  - M4: Experiment Readout, SRM, Novelty Decay & Heterogeneity
  - M3: All 12 Business Questions + exact SQL queries
  - M1: Data Quality Audit & UTC->IST impact
  - Bonus: Halo/Habit analysis + 4-week Demand Forecast
  - Bonus: "Ask the Data" chat interface powered by live SQL over the cleaned dataset
"""

from __future__ import annotations

import json
import re
from pathlib import Path

import duckdb
import numpy as np
import pandas as pd
import plotly.express as px
import plotly.graph_objects as go
import streamlit as st

ROOT = Path(__file__).resolve().parents[1]
PROC_DIR = ROOT / "data" / "processed"
OUT_TABLES = ROOT / "outputs" / "tables"
REPORT_JSON = ROOT / "outputs" / "report_data.json"
SQL_12_PATH = ROOT / "sql" / "02_12_questions.sql"

NAVY = "#0F2942"
TEAL = "#0D9488"
CORAL = "#E11D48"
AMBER = "#D97706"
BLUE = "#2563EB"
SKY = "#3B82F6"
SLATE = "#64748B"
GRID_LINE = "rgba(148, 163, 184, 0.25)"
ZERO_LINE = "#94A3B8"


def style_fig(fig: go.Figure, height: int = 360, show_legend: bool = True, legend_top: bool = True) -> go.Figure:
    """Apply clean, theme-adaptive styling legible in BOTH Light and Dark modes."""
    layout_kwargs = dict(
        height=height,
        paper_bgcolor="rgba(0,0,0,0)",
        plot_bgcolor="rgba(0,0,0,0)",
        margin=dict(l=16, r=16, t=56, b=24),
        showlegend=show_legend,
        xaxis=dict(gridcolor=GRID_LINE, zerolinecolor=ZERO_LINE),
        yaxis=dict(gridcolor=GRID_LINE, zerolinecolor=ZERO_LINE),
        title=dict(x=0.01, xanchor="left", font=dict(size=15)),
        hoverlabel=dict(font_size=12),
    )
    if show_legend and legend_top:
        layout_kwargs["legend"] = dict(
            orientation="h",
            yanchor="bottom",
            y=1.02,
            xanchor="right",
            x=1.0,
            bgcolor="rgba(0,0,0,0)",
            title_text="",
        )
    fig.update_layout(**layout_kwargs)
    return fig

st.set_page_config(
    page_title="Zippto Night Owl Analytics",
    page_icon="🦉",
    layout="wide",
    initial_sidebar_state="expanded",
)

st.markdown("""
<style>
    .block-container { padding-top: 1.25rem; padding-bottom: 2.5rem; max-width: 1320px; }

    /* Theme-adaptive KPI cards: crisp in BOTH Light and Dark modes */
    div[data-testid="stMetric"] {
        background: var(--secondary-background-color);
        border: 1px solid rgba(148, 163, 184, 0.28);
        border-top: 3px solid #0D9488;
        border-radius: 12px;
        padding: 14px 18px;
        margin-bottom: 10px;
        box-shadow: 0 1px 3px rgba(15, 23, 42, 0.06);
    }
    div[data-testid="stMetricLabel"] {
        font-size: 0.80rem !important;
        font-weight: 600 !important;
        letter-spacing: 0.02em;
        text-transform: uppercase;
        color: var(--text-color) !important;
        opacity: 0.78;
    }
    div[data-testid="stMetricLabel"] p {
        color: var(--text-color) !important;
        font-weight: 600 !important;
    }
    div[data-testid="stMetricValue"] {
        font-size: 1.55rem !important;
        font-weight: 700 !important;
        color: var(--text-color) !important;
        white-space: nowrap;
        line-height: 1.25;
    }
    div[data-testid="stMetricDelta"] {
        font-size: 0.82rem !important;
        font-weight: 500;
    }

    /* Executive hero banner (high contrast on both themes) */
    .hero-banner {
        background: linear-gradient(125deg, #0B1F33 0%, #163A5F 58%, #0F4C5C 100%);
        color: #F8FAFC;
        padding: 22px 26px;
        border-radius: 14px;
        margin-bottom: 18px;
        border: 1px solid rgba(148, 163, 184, 0.22);
        box-shadow: 0 6px 20px rgba(11, 31, 51, 0.18);
    }
    .hero-pill {
        display: inline-block;
        background: rgba(13, 148, 136, 0.22);
        border: 1px solid rgba(45, 212, 191, 0.45);
        color: #99F6E4;
        font-size: 0.72rem;
        font-weight: 700;
        letter-spacing: 0.08em;
        text-transform: uppercase;
        padding: 3px 10px;
        border-radius: 999px;
        margin-bottom: 8px;
    }
    .hero-banner h1 {
        margin: 0;
        font-size: 1.72rem;
        font-weight: 700;
        color: #FFFFFF !important;
        line-height: 1.2;
    }
    .hero-banner p {
        margin: 8px 0 0 0;
        color: #CBD5E1 !important;
        font-size: 0.94rem;
        line-height: 1.4;
    }
    .hero-verdict {
        margin-top: 12px;
        padding: 8px 12px;
        border-radius: 8px;
        background: rgba(255, 255, 255, 0.08);
        border-left: 3px solid #2DD4BF;
        color: #E2E8F0 !important;
        font-size: 0.86rem;
    }

    /* Clean frame for static PNG charts in Dark Mode */
    .png-frame {
        background: #FFFFFF;
        border-radius: 12px;
        padding: 10px;
        border: 1px solid rgba(148, 163, 184, 0.3);
    }

    /* Crisp tab styling */
    button[data-baseweb="tab"] {
        font-weight: 600 !important;
        font-size: 0.90rem !important;
    }
</style>
""", unsafe_allow_html=True)


@st.cache_data(show_spinner=False)
def load_data():
    orders = pd.read_parquet(PROC_DIR / "orders_clean.parquet")
    sn = pd.read_parquet(PROC_DIR / "store_nights.parquet")
    with open(REPORT_JSON, "r", encoding="utf-8") as f:
        report = json.load(f)
    q12_summary = pd.read_csv(OUT_TABLES / "m3_12_questions_summary.csv")
    audit_df = pd.read_csv(OUT_TABLES / "m1_data_quality_audit.csv")
    city_map_df = pd.read_csv(OUT_TABLES / "m1_city_spelling_map.csv")
    novelty_df = pd.read_csv(OUT_TABLES / "m4_weekly_novelty.csv")
    het_city_df = pd.read_csv(OUT_TABLES / "m4_heterogeneity_city.csv")
    het_tier_df = pd.read_csv(OUT_TABLES / "m4_heterogeneity_tier.csv")
    be_city_df = pd.read_csv(OUT_TABLES / "m2_breakeven_by_city.csv")
    ref_sens_df = pd.read_csv(OUT_TABLES / "m2_refund_sensitivity.csv")
    fcst_df = pd.read_csv(OUT_TABLES / "bonus_forecast_4wk.csv")
    hist_df = pd.read_csv(OUT_TABLES / "bonus_night_daily_hist.csv")
    halo_bucket_df = pd.read_csv(OUT_TABLES / "bonus_halo_by_night_bucket.csv")
    return {
        "orders": orders,
        "sn": sn,
        "report": report,
        "q12_summary": q12_summary,
        "audit_df": audit_df,
        "city_map_df": city_map_df,
        "novelty_df": novelty_df,
        "het_city_df": het_city_df,
        "het_tier_df": het_tier_df,
        "be_city_df": be_city_df,
        "ref_sens_df": ref_sens_df,
        "fcst_df": fcst_df,
        "hist_df": hist_df,
        "halo_bucket_df": halo_bucket_df,
    }


def compute_allocated_store_cost(filtered_orders: pd.DataFrame, sn: pd.DataFrame, cities: list[str], weeks: list[int], exp_groups: list[str]) -> float:
    """
    Returns exact night store cost matching selected city & week filters.
    Note: when filtering to a single experiment group, scale fixed store-night cost
    by that group's share of total night orders? Or show exact pool on full selection.
    We show the exact store-night pool for selected (city, week) when both groups are selected,
    and proportionally allocate across the selected arm(s) when sliced by experiment group
    (using precomputed night_store_cost on each row, which sums exactly to ₹2,060,800 on full data).
    """
    all_groups = set(exp_groups) == {"free_delivery", "control"}
    if all_groups:
        sn_sub = sn[sn["city"].isin(cities) & sn["week_num"].isin(weeks)]
        return float(sn_sub["store_night_cost"].sum())
    return float(filtered_orders.loc[filtered_orders["is_night"] & filtered_orders["since_launch"], "night_store_cost"].sum())


def ask_the_data_engine(question: str, orders: pd.DataFrame, sn: pd.DataFrame) -> tuple[str, str, pd.DataFrame]:
    """Deterministic, safe, zero-API-key SQL assistant over the cleaned DuckDB view."""
    q = question.strip().lower()
    con = duckdb.connect(":memory:")
    con.register("orders_clean", orders)
    con.register("store_nights", sn)

    # Detect filters mentioned in prompt
    cities = [c for c in ["Bengaluru", "Mumbai", "Gurugram", "Hyderabad"] if c.lower() in q or (c == "Bengaluru" and "bangalore" in q) or (c == "Mumbai" and "bombay" in q) or (c == "Gurugram" and "gurgaon" in q)]
    where = ["since_launch"]
    if "all week" in q or "16 week" in q:
        where = ["1=1"]
    if cities:
        c_list = ", ".join([f"'{c}'" for c in cities])
        where.append(f"city IN ({c_list})")
    if re.search(r"\bnight\b", q) and not re.search(r"\bday\b", q):
        where.append("is_night")
    elif re.search(r"\bday\b", q) and not re.search(r"\bnight\b", q):
        where.append("NOT is_night")
    if "free delivery" in q or "free_delivery" in q:
        where.append("experiment_group = 'free_delivery'")
    elif "control" in q:
        where.append("experiment_group = 'control'")

    w_sql = " AND ".join(where)

    if any(k in q for k in ["store", "dark store", "worst store", "best store"]):
        sql = f"""
            SELECT city, store_id, COUNT(*) AS orders,
                   ROUND(AVG(gmv), 2) AS avg_gmv,
                   ROUND(AVG(contribution_margin), 2) AS avg_cm_per_order,
                   ROUND(SUM(contribution_margin), 2) AS total_cm,
                   ROUND(100.0 * AVG(CASE WHEN on_time THEN 1.0 ELSE 0.0 END), 2) AS on_time_pct
            FROM orders_clean
            WHERE {w_sql}
            GROUP BY city, store_id
            ORDER BY avg_cm_per_order ASC
        """
        df = con.execute(sql).df()
        ans = f"Store-level breakdown across **{len(df)} stores**. Lowest CM/order store is **{df.iloc[0]['store_id']} ({df.iloc[0]['city']})** at **₹{df.iloc[0]['avg_cm_per_order']:.2f}/order**."
    elif any(k in q for k in ["week", "trend", "over time", "weekly"]):
        sql = f"""
            SELECT week_num, period_type, COUNT(*) AS orders,
                   ROUND(SUM(net_gmv), 2) AS net_gmv,
                   ROUND(AVG(gmv), 2) AS avg_gmv,
                   ROUND(AVG(contribution_margin), 2) AS avg_cm_per_order,
                   ROUND(100.0 * AVG(CASE WHEN on_time THEN 1.0 ELSE 0.0 END), 2) AS on_time_pct
            FROM orders_clean
            WHERE {w_sql}
            GROUP BY week_num, period_type
            ORDER BY week_num, period_type
        """
        df = con.execute(sql).df()
        ans = f"Weekly trend across **{df['week_num'].nunique()} weeks** ({int(df['orders'].sum()):,} total orders)."
    elif any(k in q for k in ["hour", "midnight", "peak", "time of day"]):
        sql = f"""
            SELECT hour_ist, COUNT(*) AS orders,
                   ROUND(AVG(gmv), 2) AS avg_gmv,
                   ROUND(AVG(rider_cost_per_order), 2) AS avg_rider_cost,
                   ROUND(AVG(contribution_margin), 2) AS avg_cm_per_order,
                   ROUND(100.0 * AVG(CASE WHEN on_time THEN 1.0 ELSE 0.0 END), 2) AS on_time_pct
            FROM orders_clean
            WHERE {w_sql}
            GROUP BY hour_ist
            ORDER BY hour_ist
        """
        df = con.execute(sql).df()
        peak = df.loc[df["orders"].idxmax()]
        ans = f"Hourly breakdown shown below. Peak hour is **{int(peak['hour_ist']):02d}:00 IST** with **{int(peak['orders']):,} orders**."
    elif any(k in q for k in ["promo", "discount", "save15", "night15", "coupon"]):
        sql = f"""
            SELECT COALESCE(promo_code, 'No Promo') AS promo_code,
                   period_type,
                   COUNT(*) AS orders,
                   ROUND(AVG(gmv), 2) AS avg_gmv,
                   ROUND(AVG(discount), 2) AS avg_discount,
                   ROUND(AVG(contribution_margin), 2) AS avg_cm_per_order,
                   ROUND(SUM(contribution_margin), 2) AS total_cm
            FROM orders_clean
            WHERE {w_sql}
            GROUP BY 1, 2
            ORDER BY 2 DESC, 3 DESC
        """
        df = con.execute(sql).df()
        ans = "Promo & discount performance summary across the filtered orders."
    elif any(k in q for k in ["experiment", "free", "control", "lift", "a/b", "ab test"]):
        sql = f"""
            SELECT experiment_group, period_type,
                   COUNT(*) AS orders,
                   COUNT(DISTINCT customer_id) AS unique_buyers,
                   ROUND(AVG(gmv), 2) AS avg_gmv,
                   ROUND(AVG(delivery_fee), 2) AS avg_delivery_fee,
                   ROUND(AVG(cm_before_store), 2) AS avg_var_cm_excl_store,
                   ROUND(AVG(contribution_margin), 2) AS avg_cm_incl_store
            FROM orders_clean
            WHERE {w_sql}
            GROUP BY 1, 2
            ORDER BY 2 DESC, 1 DESC
        """
        df = con.execute(sql).df()
        ans = "Experiment comparison (`free_delivery` vs `control`). Note: free delivery adds +14.85% overall night orders/user (21k users each), but novelty decayed to −0.03% by Week 8."
    elif any(k in q for k in ["repeat", "cohort", "retention", "loyalty"]):
        sql = f"""
            WITH cust AS (
                SELECT city, customer_id, COUNT(*) AS orders
                FROM orders_clean
                WHERE {w_sql}
                GROUP BY 1, 2
            )
            SELECT city,
                   COUNT(*) AS buyers,
                   SUM(CASE WHEN orders >= 2 THEN 1 ELSE 0 END) AS repeat_buyers,
                   ROUND(100.0 * AVG(CASE WHEN orders >= 2 THEN 1.0 ELSE 0.0 END), 2) AS repeat_rate_pct,
                   ROUND(AVG(orders), 2) AS avg_orders_per_buyer
            FROM cust
            GROUP BY city
            ORDER BY repeat_rate_pct DESC
        """
        df = con.execute(sql).df()
        ans = f"Repeat rate by city across **{int(df['buyers'].sum()):,} buyers**."
    elif any(k in q for k in ["refund", "return"]):
        sql = f"""
            SELECT city, period_type,
                   ROUND(SUM(gmv), 2) AS gross_gmv,
                   ROUND(SUM(refund_gmv), 2) AS refunded_gmv,
                   ROUND(100.0 * SUM(refund_gmv) / SUM(gmv), 2) AS refund_rate_gmv_pct,
                   ROUND(100.0 * AVG(CASE WHEN is_refunded THEN 1.0 ELSE 0.0 END), 2) AS refund_order_pct
            FROM orders_clean
            WHERE {w_sql}
            GROUP BY city, period_type
            ORDER BY refund_rate_gmv_pct DESC
        """
        df = con.execute(sql).df()
        ans = "Refund rates (linked via parent order timestamp to avoid the +6h refund-row lag trap)."
    elif any(k in q for k in ["on-time", "ontime", "sla", "late", "minutes", "speed"]):
        sql = f"""
            SELECT city, period_type,
                   COUNT(*) AS orders,
                   ROUND(AVG(promised_minutes), 2) AS promised_min,
                   ROUND(AVG(delivered_minutes), 2) AS delivered_min,
                   ROUND(100.0 * AVG(CASE WHEN on_time THEN 1.0 ELSE 0.0 END), 2) AS on_time_pct
            FROM orders_clean
            WHERE {w_sql}
            GROUP BY city, period_type
            ORDER BY period_type DESC, on_time_pct ASC
        """
        df = con.execute(sql).df()
        ans = "Delivery speed & SLA performance by city and period."
    else:
        # Default city x period summary
        sql = f"""
            SELECT city, period_type,
                   COUNT(*) AS orders,
                   ROUND(SUM(net_gmv), 2) AS net_gmv,
                   ROUND(AVG(gmv), 2) AS avg_gmv,
                   ROUND(AVG(net_revenue), 2) AS avg_net_rev,
                   ROUND(AVG(contribution_margin), 2) AS avg_cm_per_order,
                   ROUND(SUM(contribution_margin), 2) AS total_cm,
                   ROUND(100.0 * AVG(CASE WHEN on_time THEN 1.0 ELSE 0.0 END), 2) AS on_time_pct
            FROM orders_clean
            WHERE {w_sql}
            GROUP BY city, period_type
            ORDER BY city, period_type
        """
        df = con.execute(sql).df()
        ans = f"Summary breakdown matching your question (**{int(df['orders'].sum()):,} orders**, Net GMV **₹{df['net_gmv'].sum():,.0f}**, Total CM **₹{df['total_cm'].sum():,.0f}**)."

    con.close()
    return ans, sql.strip(), df


def main():
    data = load_data()
    orders = data["orders"]
    sn = data["sn"]
    report = data["report"]

    st.markdown("""
    <div class="hero-banner">
        <div class="hero-pill">Executive Analytics · 16 Weeks · IST Standardized</div>
        <h1>Zippto Night Owl · Unit Economics &amp; Experiment Dashboard</h1>
        <p>316,981 cleaned delivered orders · 4 cities · 16 night-enabled dark stores · Post-launch since 28 Sep 2026</p>
        <div class="hero-verdict"><strong>Decision:</strong> Fix &amp; Focus — restore the ₹25 night fee and keep Bengaluru &amp; Mumbai active (flips from −₹78.9k/wk to +₹19.2k/wk est.), while consolidating Gurugram &amp; Hyderabad (83.8% of total loss).</div>
    </div>
    """, unsafe_allow_html=True)

    # Sidebar filters (M5)
    st.sidebar.header("Filters")
    all_cities = sorted(orders["city"].unique().tolist())
    sel_cities = st.sidebar.multiselect("City", all_cities, default=all_cities)

    band_order = [
        "Night (00-04)", "Morning (06-12)", "Afternoon (12-17)",
        "Evening Peak (17-22)", "Late Evening (22-24)"
    ]
    avail_bands = [b for b in band_order if b in orders["hour_band"].unique()]
    sel_bands = st.sidebar.multiselect("Hour Band (IST)", avail_bands, default=avail_bands)

    wk_mode = st.sidebar.radio("Date Scope", ["Since Launch (Wk 9–16)", "Pre-Launch (Wk 1–8)", "Custom Week Range"], index=0)
    if wk_mode == "Since Launch (Wk 9–16)":
        wk_range = (9, 16)
    elif wk_mode == "Pre-Launch (Wk 1–8)":
        wk_range = (1, 8)
    else:
        wk_range = st.sidebar.slider("Select Week Range", 1, 16, (9, 16))
    sel_weeks = list(range(wk_range[0], wk_range[1] + 1))

    all_groups = ["free_delivery", "control"]
    sel_groups = st.sidebar.multiselect("Experiment Group", all_groups, default=all_groups)

    margin_basis = st.sidebar.selectbox(
        "Contribution Margin Basis",
        [
            "Primary (cost_sheet.json)",
            "Refund-Adj: −22% Goods Margin",
            "Conservative: −100% Refund Write-off",
        ],
    )
    cm_col = {
        "Primary (cost_sheet.json)": "contribution_margin",
        "Refund-Adj: −22% Goods Margin": "cm_refund_margin_adj",
        "Conservative: −100% Refund Write-off": "cm_refund_full_adj",
    }[margin_basis]

    if not sel_cities or not sel_bands or not sel_groups:
        st.warning("Please select at least one City, Hour Band, and Experiment Group.")
        return

    filt = orders[
        orders["city"].isin(sel_cities)
        & orders["hour_band"].isin(sel_bands)
        & orders["week_num"].isin(sel_weeks)
        & orders["experiment_group"].isin(sel_groups)
    ].copy()

    if filt.empty:
        st.warning("No orders match the current filter combination.")
        return

    # KPI Calculations
    n_orders = len(filt)
    gross_gmv = float(filt["gmv"].sum())
    refund_gmv = float(filt["refund_gmv"].sum())
    net_gmv = gross_gmv - refund_gmv
    aov = gross_gmv / n_orders
    on_time_pct = 100.0 * float(filt["on_time"].mean())
    cust_counts = filt.groupby("customer_id").size()
    repeat_rate = 100.0 * float((cust_counts >= 2).mean())

    # Exact store-night allocation matching city/week filters
    if "Night (00-04)" in sel_bands and any(w >= 9 for w in sel_weeks):
        store_cost_pool = compute_allocated_store_cost(filt, sn, sel_cities, [w for w in sel_weeks if w >= 9], sel_groups)
    else:
        store_cost_pool = 0.0
    total_cm = float(filt[cm_col].sum())
    cm_per_order = total_cm / n_orders
    refund_rate_pct = 100.0 * refund_gmv / gross_gmv

    # Top KPI Grid: 3x2 layout for crisp readability across laptop & narrow screens (M5)
    r1c1, r1c2, r1c3 = st.columns(3)
    r1c1.metric("Delivered Orders", f"{n_orders:,}", f"{100*filt['is_night'].mean():.1f}% night", delta_color="off")
    r1c2.metric("Net GMV", f"₹{net_gmv/1e6:.2f}M", f"Gross ₹{gross_gmv/1e6:.2f}M", delta_color="off")
    r1c3.metric("AOV (GMV)", f"₹{aov:.2f}", f"Refund {refund_rate_pct:.2f}%", delta_color="off")

    r2c1, r2c2, r2c3 = st.columns(3)
    r2c1.metric("CM / Order", f"₹{cm_per_order:.2f}", f"{total_cm/1e5:+.2f}L ₹ total", delta_color="normal")
    r2c2.metric("Repeat Rate", f"{repeat_rate:.1f}%", f"{len(cust_counts):,} buyers", delta_color="off")
    r2c3.metric("On-Time %", f"{on_time_pct:.1f}%", f"Avg {filt['delivered_minutes'].mean():.1f}m", delta_color="off")

    st.caption(f"Margin Basis: **{margin_basis}** · Filtered Store-Night Fixed Cost Included: **₹{store_cost_pool:,.0f}** · Weeks **{wk_range[0]}–{wk_range[1]}**")

    # Main Tabs
    tabs = st.tabs([
        "📊 Overview & Drill-Down",
        "🧮 Unit Economics Simulator",
        "🧪 Experiment & Novelty",
        "📋 12 Questions & SQL",
        "🧹 Data Quality (M1)",
        "🔮 Halo & Forecast",
        "💬 Ask the Data",
    ])

    # TAB 1: OVERVIEW & DRILL-DOWN
    with tabs[0]:
        col_a, col_b = st.columns(2)
        with col_a:
            by_hr = filt.groupby(["hour_ist", "period_type"], as_index=False).agg(
                orders=("order_id", "count"),
                avg_cm=(cm_col, "mean"),
                on_time_pct=("on_time", lambda s: 100.0 * s.mean()),
            )
            fig_hr = px.bar(
                by_hr, x="hour_ist", y="orders", color="period_type",
                color_discrete_map={"Night": CORAL, "Day": TEAL},
                title="Delivered Orders by Hour of Day (IST)",
                labels={"hour_ist": "Hour (IST)", "orders": "Orders", "period_type": "Period"},
            )
            style_fig(fig_hr, height=360)
            fig_hr.update_xaxes(dtick=1)
            st.plotly_chart(fig_hr, use_container_width=True, theme="streamlit")

        with col_b:
            by_cp = filt.groupby(["city", "period_type"], as_index=False).agg(
                orders=("order_id", "count"),
                avg_cm=(cm_col, "mean"),
                total_cm=(cm_col, "sum"),
            )
            fig_cp = px.bar(
                by_cp, x="city", y="avg_cm", color="period_type", barmode="group",
                color_discrete_map={"Night": CORAL, "Day": TEAL},
                title="Contribution Margin per Order: City × Period",
                labels={"city": "City", "avg_cm": "₹ / Order", "period_type": "Period"},
                text_auto=".1f",
            )
            fig_cp.add_hline(y=0, line_color=ZERO_LINE, line_width=1.2)
            style_fig(fig_cp, height=360)
            st.plotly_chart(fig_cp, use_container_width=True, theme="streamlit")

        col_c, col_d = st.columns(2)
        with col_c:
            wk_trend = filt.groupby(["week_num", "period_type"], as_index=False).agg(
                orders=("order_id", "count"),
                avg_cm=(cm_col, "mean"),
                net_gmv=("net_gmv", "sum"),
            )
            fig_wk = px.line(
                wk_trend, x="week_num", y="orders", color="period_type", markers=True,
                color_discrete_map={"Night": CORAL, "Day": TEAL},
                title="Weekly Order Volume Trend (Night launched Week 9)",
                labels={"week_num": "Dataset Week", "orders": "Delivered Orders", "period_type": "Period"},
            )
            if wk_range[0] <= 9 <= wk_range[1]:
                fig_wk.add_vline(x=8.5, line_dash="dash", line_color=AMBER, annotation_text="Night Launch")
            style_fig(fig_wk, height=350)
            fig_wk.update_xaxes(dtick=1)
            st.plotly_chart(fig_wk, use_container_width=True, theme="streamlit")

        with col_d:
            # Drill-down waterfall on filtered selection
            wf_labels = ["Goods Margin", "Delivery Fee", "Net Revenue", "Rider Cost", "Packaging", "Night Store", "CM / Order"]
            wf_vals = [
                filt["goods_margin"].mean(),
                filt["delivery_fee"].mean(),
                filt["net_revenue"].mean(),
                -filt["rider_cost_per_order"].mean(),
                -filt["packaging_cost"].mean(),
                -filt["night_store_cost"].mean(),
                filt[cm_col].mean(),
            ]
            wf_measures = ["relative", "relative", "total", "relative", "relative", "relative", "total"]
            fig_wf = go.Figure(go.Waterfall(
                orientation="v",
                measure=wf_measures,
                x=wf_labels,
                y=wf_vals,
                text=[f"₹{v:+.1f}" if m == "relative" else f"₹{v:.1f}" for v, m in zip(wf_vals, wf_measures)],
                textposition="outside",
                increasing={"marker": {"color": TEAL}},
                decreasing={"marker": {"color": CORAL}},
                totals={"marker": {"color": SKY}},
                connector={"line": {"color": ZERO_LINE, "width": 1}},
            ))
            fig_wf.update_layout(title="Unit Economics Bridge (₹ / Filtered Order)")
            style_fig(fig_wf, height=350, show_legend=False)
            st.plotly_chart(fig_wf, use_container_width=True, theme="streamlit")

        st.subheader("Store-Level Drill-Down")
        store_tbl = filt.groupby(["city", "store_id", "night_enabled"], as_index=False).agg(
            orders=("order_id", "count"),
            night_orders=("is_night", "sum"),
            net_gmv=("net_gmv", "sum"),
            avg_gmv=("gmv", "mean"),
            avg_var_cm=("cm_before_store", "mean"),
            avg_store_cost=("night_store_cost", "mean"),
            avg_cm=(cm_col, "mean"),
            total_cm=(cm_col, "sum"),
            on_time_pct=("on_time", lambda s: 100.0 * s.mean()),
            refund_rate_pct=("refund_gmv", lambda s: 100.0 * s.sum() / filt.loc[s.index, "gmv"].sum()),
        ).sort_values("avg_cm")
        st.dataframe(
            store_tbl.style.format({
                "net_gmv": "₹{:,.0f}", "avg_gmv": "₹{:.1f}", "avg_var_cm": "₹{:.2f}",
                "avg_store_cost": "₹{:.2f}", "avg_cm": "₹{:.2f}", "total_cm": "₹{:,.0f}",
                "on_time_pct": "{:.1f}%", "refund_rate_pct": "{:.2f}%",
            }),
            use_container_width=True,
            hide_index=True,
        )

    # TAB 2: UNIT ECONOMICS SIMULATOR
    with tabs[1]:
        st.subheader("Interactive Night Owl Profitability Simulator (8-Week Basis)")
        st.markdown("Test what it takes to turn Night Owl from **−₹6.32 lakh** into a profitable business line.")

        sc1, sc2, sc3, sc4 = st.columns(4)
        sim_cities = sc1.multiselect("Active Night Cities", all_cities, default=["Bengaluru", "Mumbai"], key="sim_cities")
        sim_fee = sc2.slider("Night Delivery Fee (₹)", 0, 40, 25, step=5)
        sim_stores_per_city = sc3.slider("Night Stores per City", 1, 4, 4)
        sim_retention = sc4.slider("Demand Retained (%)", 50, 120, 100, step=5, help="Share of current city night demand retained after fee/store changes.")

        remove_promo = st.checkbox("Remove NIGHT15 promo discount (adds back 22% × discount)")
        night_all = orders[orders["since_launch"] & orders["is_night"] & orders["city"].isin(sim_cities)]
        if night_all.empty or not sim_cities:
            st.warning("Select at least one city.")
        else:
            sim_orders = len(night_all) * (sim_retention / 100.0)
            base_goods_margin = float(night_all["goods_margin"].sum())
            if remove_promo:
                base_goods_margin += float(night_all["discount"].sum() * 0.22)
            sim_net_rev = (base_goods_margin * (sim_retention / 100.0)) + sim_orders * sim_fee
            sim_rider = sim_orders * 58.0
            sim_pkg = sim_orders * 7.0
            sim_var_cm = sim_net_rev - sim_rider - sim_pkg
            sim_store_cost = len(sim_cities) * sim_stores_per_city * 56 * 2300.0
            sim_cm = sim_var_cm - sim_store_cost
            sim_cm_per_order = sim_cm / sim_orders if sim_orders > 0 else 0
            sim_orders_per_sn = sim_orders / (len(sim_cities) * sim_stores_per_city * 56)
            be_orders_per_sn = 2300.0 / (sim_var_cm / sim_orders) if sim_var_cm > 0 else np.inf

            m1, m2, m3, m4 = st.columns(4)
            m1.metric("Projected 8-Wk CM", f"₹{sim_cm/1e5:+.2f}L", "vs Status Quo −₹6.32L", delta_color="off")
            m2.metric("CM / Night Order", f"₹{sim_cm_per_order:+.2f}", f"Var CM ₹{sim_var_cm/sim_orders:.2f}", delta_color="off")
            m3.metric("Orders / Store-Night", f"{sim_orders_per_sn:.1f}", f"Breakeven: {be_orders_per_sn:.1f}", delta_color="off")
            m4.metric("Weekly Run-Rate CM", f"₹{sim_cm/8:,.0f}/wk", f"{int(sim_orders):,} orders / 8 wks", delta_color="off")

        st.divider()
        st.markdown("**Breakeven Table by City (Actual vs Required Orders per Store-Night)**")
        st.dataframe(
            data["be_city_df"][["city", "night_orders", "avg_orders_per_store_night", "avg_var_cm", "breakeven_orders_per_sn", "breakeven_orders_per_sn_if_25_fee", "avg_cm_per_order", "total_cm"]].style.format({
                "avg_orders_per_store_night": "{:.1f}", "avg_var_cm": "₹{:.2f}",
                "breakeven_orders_per_sn": "{:.1f}", "breakeven_orders_per_sn_if_25_fee": "{:.1f}",
                "avg_cm_per_order": "₹{:.2f}", "total_cm": "₹{:,.0f}",
            }),
            use_container_width=True, hide_index=True,
        )
        st.markdown("**Refund-Adjusted CM Sensitivity (Since Launch)**")
        st.dataframe(
            data["ref_sens_df"].style.format({
                "cm_primary_cost_sheet": "₹{:.2f}", "total_cm_primary": "₹{:,.0f}",
                "cm_less_lost_goods_margin_22pct": "₹{:.2f}", "total_cm_less_lost_goods_margin": "₹{:,.0f}",
                "cm_less_full_refund_100pct": "₹{:.2f}", "total_cm_less_full_refund": "₹{:,.0f}",
            }),
            use_container_width=True, hide_index=True,
        )

    # TAB 3: EXPERIMENT & NOVELTY
    with tabs[2]:
        exp_r = report["m4_experiment"]
        st.subheader("Free Delivery A/B Test (21,098 Treatment vs 20,902 Control)")
        ec1, ec2, ec3, ec4 = st.columns(4)
        ec1.metric("SRM Check (p-value)", f"{exp_r['srm_check']['p_value']:.3f}", "Balanced ✓" if exp_r["srm_check"]["balanced"] else "Mismatch", delta_color="off")
        ec2.metric("Night Orders/User Lift", f"+{exp_r['itt_metrics']['night_orders_per_user']['lift_pct']:.2f}%", f"p = {exp_r['itt_metrics']['night_orders_per_user']['p_value']:.2e}", delta_color="off")
        ec3.metric("Var CM / User Impact", f"₹{exp_r['itt_metrics']['night_var_cm_per_user_excl_store']['diff']:+.2f}", f"{exp_r['itt_metrics']['night_var_cm_per_user_excl_store']['lift_pct']:+.1f}% (p<1e-47)", delta_color="normal")
        ec4.metric("Week 8 Lift (Novelty)", f"{data['novelty_df'].iloc[-1]['lift_pct']:+.2f}%", f"Down from +{data['novelty_df'].iloc[0]['lift_pct']:.1f}% in W1", delta_color="off")

        nov_df = data["novelty_df"]
        fig_nov = go.Figure()
        fig_nov.add_trace(go.Scatter(
            x=nov_df["post_launch_week"], y=nov_df["lift_pct"],
            mode="lines+markers", name="Weekly Lift (%)",
            line=dict(color=SKY, width=3), marker=dict(size=8),
        ))
        fig_nov.add_trace(go.Scatter(
            x=list(nov_df["post_launch_week"]) + list(nov_df["post_launch_week"])[::-1],
            y=list(nov_df["ci_hi_pct"]) + list(nov_df["ci_lo_pct"])[::-1],
            fill="toself", fillcolor="rgba(59,130,246,0.18)", line=dict(color="rgba(255,255,255,0)"),
            name="95% CI",
        ))
        fig_nov.add_hline(y=0, line_color=ZERO_LINE, line_width=1.2)
        fig_nov.add_hline(y=exp_r["itt_metrics"]["night_orders_per_user"]["lift_pct"], line_dash="dot", line_color=CORAL, annotation_text="8-Week Avg (+14.9%)")
        fig_nov.update_layout(
            title=f"Novelty Decay: Weekly Free-Delivery Lift (Slope: {exp_r['novelty_effect']['linear_trend_slope_pct_per_week']:+.2f} pp/wk, p={exp_r['novelty_effect']['linear_trend_p_value']:.4f})",
            xaxis_title="Post-Launch Week (1 = Wk 9, 8 = Wk 16)",
            yaxis_title="Lift vs Control (%)",
        )
        style_fig(fig_nov, height=390)
        st.plotly_chart(fig_nov, use_container_width=True, theme="streamlit")

        hc1, hc2 = st.columns(2)
        with hc1:
            st.markdown("**Heterogeneity by City**")
            st.dataframe(data["het_city_df"].style.format({
                "treat_opu": "{:.3f}", "ctrl_opu": "{:.3f}", "lift_pct": "{:+.1f}%",
                "p_value_opu": "{:.4f}", "var_cm_diff_per_user": "₹{:+.2f}", "p_value_vcm": "{:.2e}", "aov_diff": "₹{:+.2f}",
            }), use_container_width=True, hide_index=True)
        with hc2:
            st.markdown("**Heterogeneity by Pre-Launch Activity Tier**")
            st.dataframe(data["het_tier_df"].style.format({
                "treat_opu": "{:.3f}", "ctrl_opu": "{:.3f}", "lift_pct": "{:+.1f}%",
                "p_value": "{:.4f}", "var_cm_diff_per_user": "₹{:+.2f}",
            }), use_container_width=True, hide_index=True)

    # TAB 4: 12 BUSINESS QUESTIONS
    with tabs[3]:
        st.subheader("Answer Table for All 12 Business Questions (M3)")
        st.dataframe(data["q12_summary"], use_container_width=True, hide_index=True)
        with st.expander("View Exact SQL Queries (sql/02_12_questions.sql)"):
            st.code(SQL_12_PATH.read_text(encoding="utf-8"), language="sql")

    # TAB 5: DATA QUALITY (M1)
    with tabs[4]:
        st.subheader("M1 · Data Quality Audit (340,249 Raw → 316,981 Delivered)")
        st.dataframe(data["audit_df"], use_container_width=True, hide_index=True)
        dc1, dc2 = st.columns(2)
        with dc1:
            st.markdown("**City Spelling Standardization Map (13 Variants → 4 Cities)**")
            st.dataframe(data["city_map_df"], use_container_width=True, hide_index=True)
        with dc2:
            st.markdown("**UTC → IST Conversion Impact**")
            img_path = ROOT / "outputs" / "charts" / "07_utc_fix_hourly_impact.png"
            if img_path.exists():
                st.markdown('<div class="png-frame">', unsafe_allow_html=True)
                st.image(str(img_path), use_container_width=True)
                st.markdown('</div>', unsafe_allow_html=True)

    # TAB 6: BONUS HALO & FORECAST
    with tabs[5]:
        st.subheader("Bonus 1 · Do Night Users Order More During the Day? (Habit vs Selection)")
        halo = report["bonus_halo"]
        b1, b2, b3, b4 = st.columns(4)
        b1.metric("Obs. Naive Diff", f"{halo['naive_post_day_orders']['diff']:+.3f}", f"p = {halo['naive_post_day_orders']['p_value']:.3f}", delta_color="off")
        b2.metric("Obs. DiD (Post−Pre)", f"{halo['observational_did_day_orders']['diff']:+.3f}", f"p = {halo['observational_did_day_orders']['p_value']:.3f}", delta_color="off")
        b3.metric("OLS DiD (Controlled)", f"{halo['ols_did_controlled']['coef_any_night_order']:+.3f}", f"p = {halo['ols_did_controlled']['p_value']:.3f}", delta_color="off")
        b4.metric("Causal ITT Day DiD", f"{halo['causal_itt_day_orders_did']['diff']:+.3f}", f"p = {halo['causal_itt_day_orders_did']['p_value']:.3f}", delta_color="off")
        st.info("**Verdict:** No evidence that night ordering creates incremental daytime habit — neither observational DiD nor the randomized experiment detects a statistically significant lift in day orders.")

        st.subheader("Bonus 2 · 4-Week Night Demand Forecast (23 Nov – 20 Dec 2026)")
        fcst_meta = report["bonus_forecast"]
        f_hist = data["hist_df"]
        f_fut = data["fcst_df"]
        fig_f = go.Figure()
        fig_f.add_trace(go.Scatter(x=f_hist["date"], y=f_hist["actual_orders"], mode="lines", name="Actual Night Orders", line=dict(color=SKY, width=2.2)))
        fig_f.add_trace(go.Scatter(x=f_fut["date"], y=f_fut["forecast_orders"], mode="lines", name=f"Forecast ({fcst_meta['best_model']})", line=dict(color=TEAL, width=2.4, dash="dash")))
        fig_f.add_trace(go.Scatter(
            x=list(f_fut["date"]) + list(f_fut["date"])[::-1],
            y=list(f_fut["hi95"]) + list(f_fut["lo95"])[::-1],
            fill="toself", fillcolor="rgba(13,148,136,0.18)", line=dict(color="rgba(255,255,255,0)"),
            name="95% PI",
        ))
        fig_f.update_layout(
            title=f"Projected 4-Week Volume: {fcst_meta['total_4wk_forecast_orders']:,.0f} Orders (95% PI: {fcst_meta['total_4wk_ci95_lo']:,.0f}–{fcst_meta['total_4wk_ci95_hi']:,.0f}) · Status-Quo Loss: ₹{abs(fcst_meta['projected_4wk_cm_status_quo_inr'])/1e5:.2f}L",
            xaxis_title="Date", yaxis_title="Daily Night Orders",
        )
        style_fig(fig_f, height=390)
        st.plotly_chart(fig_f, use_container_width=True, theme="streamlit")
        st.dataframe(f_fut, use_container_width=True, hide_index=True)

    # TAB 7: BONUS "ASK THE DATA" CHAT
    with tabs[6]:
        st.subheader("Bonus 3 · Ask the Data (Live DuckDB SQL Assistant)")
        st.caption("Ask questions in plain English — translates directly to audited DuckDB SQL on the cleaned dataset (zero API key required).")

        examples = [
            "Which store has the worst night margin?",
            "Compare free delivery vs control for night orders",
            "Show night refund rate by city",
            "What is the weekly trend for Bengaluru night orders?",
            "How do NIGHT15 promo orders compare to no promo?",
            "Show hourly order volume and on-time %",
        ]
        st.write("Try an example:")
        ex_cols = st.columns(3)
        chosen_example = None
        for idx, ex in enumerate(examples):
            if ex_cols[idx % 3].button(ex, key=f"ex_{idx}"):
                chosen_example = ex

        if "chat_history" not in st.session_state:
            st.session_state.chat_history = []

        user_q = st.chat_input("Ask about Zippto Night Owl (e.g., 'on-time % by city at night')...")
        query_to_run = user_q or chosen_example
        if query_to_run:
            ans, sql, res_df = ask_the_data_engine(query_to_run, orders, sn)
            st.session_state.chat_history.append((query_to_run, ans, sql, res_df))

        for q_txt, a_txt, sql_txt, res_df in reversed(st.session_state.chat_history):
            with st.chat_message("user"):
                st.write(q_txt)
            with st.chat_message("assistant"):
                st.markdown(a_txt)
                st.dataframe(res_df, use_container_width=True, hide_index=True)
                with st.expander("Generated SQL"):
                    st.code(sql_txt, language="sql")


if __name__ == "__main__":
    main()
