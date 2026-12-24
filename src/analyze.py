"""
Comprehensive analytics script for Zippto Night Owl (v1.1).

Computes and exports:
  - M3: All 12 business questions via exact DuckDB SQL queries
  - M2: Unit economics buildup (hour band, hour, city, store, promo, refund sensitivity, breakeven)
  - M4: Experiment readout (SRM, covariate balance, ITT + conditional metrics, CIs, p-values,
        daytime spillover/DiD, novelty effect across post-launch weeks 1-8, heterogeneity by city & tier)
  - Bonus 1: Habit/halo effect — do night users order more during the day? (naive + DiD + causal ITT)
  - Bonus 2: 4-week night demand forecast (weeks 17-20) with backtest accuracy & prediction intervals
  - Publication-ready matplotlib charts saved to outputs/charts/
  - Master outputs/report_data.json backing REPORT.md, CFO_MEMO.md, PDF, and verification
"""

from __future__ import annotations

import json
import math
from pathlib import Path

import duckdb
import numpy as np
import pandas as pd
from scipy import stats
import statsmodels.api as sm
import statsmodels.formula.api as smf
from statsmodels.tsa.holtwinters import ExponentialSmoothing

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import matplotlib.ticker as mtick
import seaborn as sns

ROOT = Path(__file__).resolve().parents[1]
PROC_DIR = ROOT / "data" / "processed"
OUT_TABLES = ROOT / "outputs" / "tables"
OUT_CHARTS = ROOT / "outputs" / "charts"
DB_PATH = PROC_DIR / "zippto.duckdb"
COST_SHEET_PATH = ROOT / "data" / "raw" / "extracted" / "cost_sheet.json"

# Clean executive palette
NAVY = "#0F2942"
TEAL = "#0D9488"
CORAL = "#E11D48"
AMBER = "#D97706"
SLATE = "#64748B"
LIGHT_BG = "#F8FAFC"
BLUE = "#2563EB"
INDIGO = "#4F46E5"

plt.rcParams.update({
    "font.family": "DejaVu Sans",
    "font.size": 10,
    "axes.titlesize": 12,
    "axes.titleweight": "bold",
    "axes.labelsize": 10,
    "axes.edgecolor": "#CBD5E1",
    "axes.spines.top": False,
    "axes.spines.right": False,
    "grid.color": "#E2E8F0",
    "grid.linewidth": 0.7,
    "figure.facecolor": "white",
    "axes.facecolor": "white",
})


def two_prop_ztest(x1: float, n1: float, x2: float, n2: float) -> dict:
    p1 = x1 / n1
    p2 = x2 / n2
    diff = p1 - p2
    p_pool = (x1 + x2) / (n1 + n2)
    se_pool = math.sqrt(p_pool * (1 - p_pool) * (1 / n1 + 1 / n2))
    z = diff / se_pool if se_pool > 0 else 0.0
    p_val = 2 * (1 - stats.norm.cdf(abs(z)))
    se_unpool = math.sqrt(p1 * (1 - p1) / n1 + p2 * (1 - p2) / n2)
    ci_lo = diff - 1.96 * se_unpool
    ci_hi = diff + 1.96 * se_unpool
    lift_pct = (diff / p2 * 100) if p2 > 0 else np.nan
    return {
        "treatment": float(p1),
        "control": float(p2),
        "diff": float(diff),
        "lift_pct": float(lift_pct),
        "ci_lo": float(ci_lo),
        "ci_hi": float(ci_hi),
        "z_stat": float(z),
        "p_value": float(p_val),
    }


def welch_ttest(a: np.ndarray, b: np.ndarray) -> dict:
    a = np.asarray(a, dtype=float)
    b = np.asarray(b, dtype=float)
    m1, m2 = a.mean(), b.mean()
    v1, v2 = a.var(ddof=1), b.var(ddof=1)
    n1, n2 = len(a), len(b)
    diff = m1 - m2
    se = math.sqrt(v1 / n1 + v2 / n2)
    t_stat = diff / se if se > 0 else 0.0
    # Welch-Satterthwaite df
    df = (v1 / n1 + v2 / n2) ** 2 / ((v1 / n1) ** 2 / (n1 - 1) + (v2 / n2) ** 2 / (n2 - 1))
    p_val = 2 * stats.t.sf(abs(t_stat), df)
    t_crit = stats.t.ppf(0.975, df)
    ci_lo = diff - t_crit * se
    ci_hi = diff + t_crit * se
    lift_pct = (diff / m2 * 100) if m2 != 0 else np.nan
    return {
        "treatment": float(m1),
        "control": float(m2),
        "diff": float(diff),
        "lift_pct": float(lift_pct),
        "ci_lo": float(ci_lo),
        "ci_hi": float(ci_hi),
        "t_stat": float(t_stat),
        "df": float(df),
        "p_value": float(p_val),
    }


def run_12_questions(con: duckdb.DuckDBPyConnection) -> dict:
    sql_text = (ROOT / "sql" / "02_12_questions.sql").read_text(encoding="utf-8")
    # Run each individual query by splitting on '-- Q'
    queries = {
        "Q1": """
            SELECT COUNT(*) AS cleaned_delivered_orders
            FROM orders_clean
        """,
        "Q2": """
            SELECT
                ROW_NUMBER() OVER (ORDER BY SUM(gmv - refund_gmv) DESC) AS rank,
                city,
                COUNT(*) AS delivered_orders,
                ROUND(SUM(gmv), 2) AS gross_gmv,
                ROUND(SUM(refund_gmv), 2) AS refunded_gmv,
                ROUND(SUM(gmv - refund_gmv), 2) AS net_gmv
            FROM orders_clean
            WHERE since_launch
            GROUP BY city
            ORDER BY net_gmv DESC
        """,
        "Q3": """
            SELECT
                COUNT(*) AS total_orders_since_launch,
                SUM(CASE WHEN is_night THEN 1 ELSE 0 END) AS night_orders,
                SUM(CASE WHEN NOT is_night THEN 1 ELSE 0 END) AS day_orders,
                ROUND(100.0 * SUM(CASE WHEN is_night THEN 1 ELSE 0 END) / COUNT(*), 2) AS night_order_share_pct
            FROM orders_clean
            WHERE since_launch
        """,
        "Q4": """
            SELECT
                period_type,
                COUNT(*) AS orders,
                ROUND(AVG(gmv), 2) AS avg_order_value_gmv,
                ROUND(AVG(net_gmv), 2) AS avg_order_value_net_gmv
            FROM orders_clean
            WHERE since_launch
            GROUP BY period_type
            ORDER BY period_type DESC
        """,
        "Q5": """
            SELECT
                period_type,
                COUNT(*) AS orders,
                SUM(CASE WHEN on_time THEN 1 ELSE 0 END) AS on_time_orders,
                ROUND(100.0 * AVG(CASE WHEN on_time THEN 1.0 ELSE 0.0 END), 2) AS on_time_pct,
                ROUND(AVG(promised_minutes), 2) AS avg_promised_min,
                ROUND(AVG(delivered_minutes), 2) AS avg_delivered_min
            FROM orders_clean
            WHERE since_launch
            GROUP BY period_type
            ORDER BY period_type DESC
        """,
        "Q6": """
            WITH store_night_pool AS (
                SELECT SUM(store_night_cost) AS total_night_store_cost
                FROM store_nights
            ),
            by_period AS (
                SELECT
                    period_type,
                    COUNT(*) AS orders,
                    SUM(net_revenue) AS total_net_revenue,
                    SUM(rider_cost_per_order) AS total_rider_cost,
                    SUM(packaging_cost) AS total_packaging_cost,
                    SUM(cm_before_store) AS total_cm_before_store
                FROM orders_clean
                WHERE since_launch
                GROUP BY period_type
            )
            SELECT
                b.period_type,
                b.orders,
                ROUND(b.total_net_revenue / b.orders, 2) AS net_revenue_per_order,
                ROUND(b.total_rider_cost / b.orders, 2) AS rider_cost_per_order,
                ROUND(b.total_packaging_cost / b.orders, 2) AS packaging_cost_per_order,
                ROUND(CASE WHEN b.period_type = 'Night' THEN s.total_night_store_cost / b.orders ELSE 0.0 END, 2) AS night_store_cost_per_order,
                ROUND(
                    (b.total_cm_before_store - CASE WHEN b.period_type = 'Night' THEN s.total_night_store_cost ELSE 0.0 END) / b.orders,
                    2
                ) AS contribution_margin_per_order
            FROM by_period b
            CROSS JOIN store_night_pool s
            ORDER BY b.period_type DESC
        """,
        "Q7": """
            WITH city_store_nights AS (
                SELECT city, SUM(store_night_cost) AS total_night_store_cost
                FROM store_nights
                GROUP BY city
            )
            SELECT
                o.city,
                COUNT(*) AS night_orders,
                ROUND(AVG(o.net_revenue), 2) AS net_revenue_per_order,
                ROUND(AVG(o.rider_cost_per_order), 2) AS rider_cost_per_order,
                ROUND(AVG(o.packaging_cost), 2) AS packaging_cost_per_order,
                ROUND(c.total_night_store_cost / COUNT(*), 2) AS night_store_cost_per_order,
                ROUND((SUM(o.cm_before_store) - c.total_night_store_cost) / COUNT(*), 2) AS contribution_margin_per_night_order
            FROM orders_clean o
            JOIN city_store_nights c ON o.city = c.city
            WHERE o.since_launch AND o.is_night
            GROUP BY o.city, c.total_night_store_cost
            ORDER BY contribution_margin_per_night_order ASC
        """,
        "Q8": """
            WITH cust_night AS (
                SELECT customer_id, COUNT(*) AS night_orders
                FROM orders_clean
                WHERE since_launch AND is_night
                GROUP BY customer_id
            )
            SELECT
                COUNT(*) AS night_customers,
                SUM(CASE WHEN night_orders >= 2 THEN 1 ELSE 0 END) AS repeat_night_customers,
                ROUND(100.0 * SUM(CASE WHEN night_orders >= 2 THEN 1 ELSE 0 END) / COUNT(*), 2) AS night_repeat_rate_pct
            FROM cust_night
        """,
        "Q9": """
            SELECT
                period_type,
                ROUND(SUM(gmv), 2) AS gross_gmv,
                ROUND(SUM(refund_gmv), 2) AS refunded_gmv,
                ROUND(100.0 * SUM(refund_gmv) / SUM(gmv), 2) AS refund_rate_gmv_pct,
                ROUND(100.0 * AVG(CASE WHEN is_refunded THEN 1.0 ELSE 0.0 END), 2) AS refund_order_incidence_pct
            FROM orders_clean
            WHERE since_launch
            GROUP BY period_type
            ORDER BY period_type DESC
        """,
        "Q10": """
            SELECT
                COUNT(*) - COUNT(DISTINCT order_id) AS total_duplicate_rows_removed,
                (SELECT COUNT(*) - COUNT(DISTINCT order_id) FROM raw_orders WHERE NOT is_test) AS nontest_duplicate_rows,
                (SELECT COUNT(*) - COUNT(DISTINCT order_id) FROM raw_orders WHERE is_test) AS test_duplicate_rows
            FROM raw_orders
        """,
        "Q11": """
            SELECT
                COUNT(*) AS raw_utc_rows,
                SUM(CASE WHEN created_at LIKE '%Z' THEN 1 ELSE 0 END) AS trailing_z_rows
            FROM raw_orders
            WHERE source_system = 'legacy_pos'
        """,
        "Q12": """
            WITH assigned AS (
                SELECT experiment_group, COUNT(*) AS assigned_users
                FROM experiment_assignment
                GROUP BY experiment_group
            ),
            night_orders AS (
                SELECT experiment_group, COUNT(*) AS night_orders
                FROM orders_clean
                WHERE since_launch AND is_night
                GROUP BY experiment_group
            ),
            metrics AS (
                SELECT
                    a.experiment_group,
                    a.assigned_users,
                    n.night_orders,
                    1.0 * n.night_orders / a.assigned_users AS night_orders_per_user
                FROM assigned a
                JOIN night_orders n ON a.experiment_group = n.experiment_group
            )
            SELECT
                experiment_group,
                assigned_users,
                night_orders,
                ROUND(night_orders_per_user, 4) AS night_orders_per_assigned_user,
                ROUND(
                    100.0 * (night_orders_per_user - MAX(CASE WHEN experiment_group = 'control' THEN night_orders_per_user END) OVER ())
                    / MAX(CASE WHEN experiment_group = 'control' THEN night_orders_per_user END) OVER (),
                    2
                ) AS pct_lift_vs_control
            FROM metrics
            ORDER BY experiment_group DESC
        """,
    }
    results = {}
    for k, q in queries.items():
        res_df = con.execute(q).df()
        results[k] = res_df.to_dict(orient="records")
        res_df.to_csv(OUT_TABLES / f"m3_{k.lower()}.csv", index=False)

    # Create concise master answer table CSV
    q1 = results["Q1"][0]["cleaned_delivered_orders"]
    q2_str = " | ".join([f"#{int(r['rank'])} {r['city']}: ₹{r['net_gmv']:,.2f}" for r in results["Q2"]])
    q3 = results["Q3"][0]
    q4 = {r["period_type"]: r["avg_order_value_gmv"] for r in results["Q4"]}
    q5 = {r["period_type"]: r["on_time_pct"] for r in results["Q5"]}
    q6 = {r["period_type"]: r["contribution_margin_per_order"] for r in results["Q6"]}
    q7 = results["Q7"][0]
    q8 = results["Q8"][0]
    q9 = {r["period_type"]: r["refund_rate_gmv_pct"] for r in results["Q9"]}
    q10 = results["Q10"][0]
    q11 = results["Q11"][0]
    q12_map = {r["experiment_group"]: r for r in results["Q12"]}

    summary_table = pd.DataFrame([
        ("Q1", "Delivered orders after cleaning (all 16 weeks)", f"{int(q1):,}", "sql/02_12_questions.sql#Q1"),
        ("Q2", "Net GMV (GMV - refunds) by city since launch, ranked", q2_str, "sql/02_12_questions.sql#Q2"),
        ("Q3", "Share of orders since launch that are night orders (%)", f"{q3['night_order_share_pct']:.2f}% ({int(q3['night_orders']):,} / {int(q3['total_orders_since_launch']):,})", "sql/02_12_questions.sql#Q3"),
        ("Q4", "Average order value (GMV), night vs day since launch", f"Night: ₹{q4['Night']:.2f} | Day: ₹{q4['Day']:.2f}", "sql/02_12_questions.sql#Q4"),
        ("Q5", "On-time % (<= promised min), night vs day since launch", f"Night: {q5['Night']:.2f}% | Day: {q5['Day']:.2f}%", "sql/02_12_questions.sql#Q5"),
        ("Q6", "Contribution margin/order, night vs day since launch", f"Night: ₹{q6['Night']:.2f} | Day: ₹{q6['Day']:.2f}", "sql/02_12_questions.sql#Q6"),
        ("Q7", "City with most negative CM per night order", f"{q7['city']} (₹{q7['contribution_margin_per_night_order']:.2f}/order)", "sql/02_12_questions.sql#Q7"),
        ("Q8", "Night repeat rate (>=2 night orders among night buyers)", f"{q8['night_repeat_rate_pct']:.2f}% ({int(q8['repeat_night_customers']):,} / {int(q8['night_customers']):,})", "sql/02_12_questions.sql#Q8"),
        ("Q9", "Refund rate (refunded GMV / GMV), night vs day", f"Night: {q9['Night']:.2f}% | Day: {q9['Day']:.2f}%", "sql/02_12_questions.sql#Q9"),
        ("Q10", "Duplicate order rows removed", f"{int(q10['total_duplicate_rows_removed']):,} total ({int(q10['nontest_duplicate_rows']):,} non-test + {int(q10['test_duplicate_rows']):,} test)", "sql/02_12_questions.sql#Q10"),
        ("Q11", "Raw rows with timestamps stamped in UTC", f"{int(q11['raw_utc_rows']):,}", "sql/02_12_questions.sql#Q11"),
        ("Q12", "Night orders/assigned user (free vs control) & % lift", f"Free: {q12_map['free_delivery']['night_orders_per_assigned_user']:.4f} | Control: {q12_map['control']['night_orders_per_assigned_user']:.4f} | Lift: +{q12_map['free_delivery']['pct_lift_vs_control']:.2f}%", "sql/02_12_questions.sql#Q12"),
    ], columns=["Question", "Metric", "Answer", "SQL_Query_Ref"])
    summary_table.to_csv(OUT_TABLES / "m3_12_questions_summary.csv", index=False)

    # Sanity check: what if someone wrongly used refund timestamp instead of parent order timestamp?
    trap_refund = con.execute("""
        SELECT
            EXTRACT(hour FROM created_at_ist) BETWEEN 0 AND 3 AS ref_ts_is_night,
            COUNT(*) AS refund_rows,
            ROUND(SUM(-gmv), 2) AS refunded_gmv
        FROM orders_all_clean
        WHERE status = 'REFUNDED' AND created_at_ist >= TIMESTAMP '2026-09-28 00:00:00'
        GROUP BY 1
    """).df().to_dict(orient="records")
    results["trap_refund_ts_check"] = trap_refund

    return results


def run_unit_economics(df: pd.DataFrame, all_clean: pd.DataFrame, sn: pd.DataFrame, gm_rate: float) -> dict:
    sl = df[df["since_launch"]].copy()
    night = sl[sl["is_night"]].copy()

    # 1. Hour band table
    band_order = [
        "Night (00-04)", "Early Morning (04-06)", "Morning (06-12)",
        "Afternoon (12-17)", "Evening Peak (17-22)", "Late Evening (22-24)"
    ]
    hb = sl.groupby("hour_band", as_index=False).agg(
        orders=("order_id", "count"),
        avg_gmv=("gmv", "mean"),
        avg_discount=("discount", "mean"),
        avg_goods_margin=("goods_margin", "mean"),
        avg_delivery_fee=("delivery_fee", "mean"),
        avg_net_revenue=("net_revenue", "mean"),
        avg_rider_cost=("rider_cost_per_order", "mean"),
        avg_packaging_cost=("packaging_cost", "mean"),
        avg_night_store_cost=("night_store_cost", "mean"),
        avg_cm=("contribution_margin", "mean"),
        total_cm=("contribution_margin", "sum"),
        total_gmv=("gmv", "sum"),
        refund_rate_pct=("refund_gmv", lambda s: 100.0 * s.sum() / sl.loc[s.index, "gmv"].sum()),
        on_time_pct=("on_time", lambda s: 100.0 * s.mean()),
    )
    hb["order_share_pct"] = 100.0 * hb["orders"] / len(sl)
    hb["sort_key"] = hb["hour_band"].map({b: i for i, b in enumerate(band_order)})
    hb = hb.sort_values("sort_key").drop(columns=["sort_key"])
    hb.to_csv(OUT_TABLES / "m2_by_hour_band.csv", index=False)

    # 2. Exact hour 0..23
    by_hour = sl.groupby("hour_ist", as_index=False).agg(
        orders=("order_id", "count"),
        avg_gmv=("gmv", "mean"),
        avg_net_revenue=("net_revenue", "mean"),
        avg_rider_cost=("rider_cost_per_order", "mean"),
        avg_packaging_cost=("packaging_cost", "mean"),
        avg_night_store_cost=("night_store_cost", "mean"),
        avg_cm=("contribution_margin", "mean"),
        total_cm=("contribution_margin", "sum"),
        on_time_pct=("on_time", lambda s: 100.0 * s.mean()),
    )
    by_hour.to_csv(OUT_TABLES / "m2_by_hour.csv", index=False)

    # 3. City x Period
    cp = sl.groupby(["city", "period_type"], as_index=False).agg(
        orders=("order_id", "count"),
        avg_gmv=("gmv", "mean"),
        avg_discount=("discount", "mean"),
        avg_goods_margin=("goods_margin", "mean"),
        avg_delivery_fee=("delivery_fee", "mean"),
        avg_net_revenue=("net_revenue", "mean"),
        avg_rider_cost=("rider_cost_per_order", "mean"),
        avg_packaging_cost=("packaging_cost", "mean"),
        avg_night_store_cost=("night_store_cost", "mean"),
        avg_cm_before_store=("cm_before_store", "mean"),
        avg_cm=("contribution_margin", "mean"),
        total_cm=("contribution_margin", "sum"),
        avg_cm_ref_margin=("cm_refund_margin_adj", "mean"),
        avg_cm_ref_full=("cm_refund_full_adj", "mean"),
        total_gmv=("gmv", "sum"),
        total_refund_gmv=("refund_gmv", "sum"),
        on_time_pct=("on_time", lambda s: 100.0 * s.mean()),
    )
    cp["refund_rate_pct"] = 100.0 * cp["total_refund_gmv"] / cp["total_gmv"]
    cp.to_csv(OUT_TABLES / "m2_by_city_period.csv", index=False)

    # 4. Breakeven orders per store-night by city & experiment group!
    # Variable CM per night order (excluding fixed store cost of Rs 2,300/store-night)
    store_cost_per_sn = float(sn["store_night_cost"].iloc[0])
    city_sn = sn.groupby("city", as_index=False).agg(
        store_nights=("night_orders", "count"),
        zero_order_sn=("night_orders", lambda s: int((s == 0).sum())),
        total_night_store_cost=("store_night_cost", "sum"),
        avg_orders_per_store_night=("night_orders", "mean"),
    )
    city_night_var = night.groupby("city", as_index=False).agg(
        night_orders=("order_id", "count"),
        avg_gmv=("gmv", "mean"),
        avg_discount=("discount", "mean"),
        avg_delivery_fee=("delivery_fee", "mean"),
        avg_net_revenue=("net_revenue", "mean"),
        avg_rider_cost=("rider_cost_per_order", "mean"),
        avg_packaging_cost=("packaging_cost", "mean"),
        avg_var_cm=("cm_before_store", "mean"),
        total_cm=("contribution_margin", "sum"),
    )
    be_city = city_night_var.merge(city_sn, on="city")
    be_city["breakeven_orders_per_sn"] = store_cost_per_sn / be_city["avg_var_cm"]
    be_city["orders_gap_to_breakeven"] = be_city["breakeven_orders_per_sn"] - be_city["avg_orders_per_store_night"]
    be_city["gap_pct_needed"] = 100.0 * be_city["orders_gap_to_breakeven"] / be_city["avg_orders_per_store_night"]
    be_city["avg_cm_per_order"] = be_city["total_cm"] / be_city["night_orders"]
    # Also breakeven if ALL orders paid ₹25 delivery fee (no free-delivery subsidy)
    ctrl_fee_city = night[night["experiment_group"] == "control"].groupby("city")["cm_before_store"].mean().rename("avg_var_cm_control")
    be_city = be_city.merge(ctrl_fee_city, on="city")
    be_city["breakeven_orders_per_sn_if_25_fee"] = store_cost_per_sn / be_city["avg_var_cm_control"]
    be_city.to_csv(OUT_TABLES / "m2_breakeven_by_city.csv", index=False)

    # 5. Store-level night economics
    store_econ = night.groupby(["city", "store_id"], as_index=False).agg(
        night_orders=("order_id", "count"),
        avg_gmv=("gmv", "mean"),
        avg_net_revenue=("net_revenue", "mean"),
        avg_var_cm=("cm_before_store", "mean"),
        avg_store_cost=("night_store_cost", "mean"),
        avg_cm=("contribution_margin", "mean"),
        total_cm=("contribution_margin", "sum"),
        on_time_pct=("on_time", lambda s: 100.0 * s.mean()),
    )
    store_econ["orders_per_night"] = store_econ["night_orders"] / 56.0
    store_econ["breakeven_orders_per_night"] = store_cost_per_sn / store_econ["avg_var_cm"]
    store_econ = store_econ.sort_values("avg_cm")
    store_econ.to_csv(OUT_TABLES / "m2_by_store_night.csv", index=False)

    # 6. Night economics by promo & by experiment group & weekend
    night_promo = night.assign(promo=night["promo_code"].fillna("No Promo")).groupby("promo", as_index=False).agg(
        orders=("order_id", "count"),
        avg_gmv=("gmv", "mean"),
        avg_discount=("discount", "mean"),
        avg_delivery_fee=("delivery_fee", "mean"),
        avg_net_revenue=("net_revenue", "mean"),
        avg_var_cm=("cm_before_store", "mean"),
        avg_cm=("contribution_margin", "mean"),
        total_cm=("contribution_margin", "sum"),
    )
    night_promo.to_csv(OUT_TABLES / "m2_night_by_promo.csv", index=False)

    night_dow = night.groupby("is_weekend", as_index=False).agg(
        orders=("order_id", "count"),
        avg_gmv=("gmv", "mean"),
        avg_var_cm=("cm_before_store", "mean"),
        avg_cm=("contribution_margin", "mean"),
        total_cm=("contribution_margin", "sum"),
    )
    night_dow["day_type"] = np.where(night_dow["is_weekend"], "Weekend (Sat-Sun)", "Weekday (Mon-Fri)")

    # 7. Refund-adjusted sensitivity
    sens = []
    for p in ["Night", "Day"]:
        sub = sl[sl["period_type"] == p]
        sens.append({
            "period_type": p,
            "orders": int(len(sub)),
            "cm_primary_cost_sheet": float(sub["contribution_margin"].mean()),
            "total_cm_primary": float(sub["contribution_margin"].sum()),
            "cm_less_lost_goods_margin_22pct": float(sub["cm_refund_margin_adj"].mean()),
            "total_cm_less_lost_goods_margin": float(sub["cm_refund_margin_adj"].sum()),
            "cm_less_full_refund_100pct": float(sub["cm_refund_full_adj"].mean()),
            "total_cm_less_full_refund": float(sub["cm_refund_full_adj"].sum()),
        })
    sens_df = pd.DataFrame(sens)
    sens_df.to_csv(OUT_TABLES / "m2_refund_sensitivity.csv", index=False)

    # 8. Cancellation rate check from orders_all_clean
    ac = all_clean[all_clean["status"].isin(["DELIVERED", "CANCELLED"])].copy()
    ac["hour_ist"] = ac["created_at_ist"].dt.hour
    ac["is_night"] = ac["hour_ist"].isin([0, 1, 2, 3])
    ac["since_launch"] = ac["created_at_ist"] >= pd.Timestamp("2026-09-28 00:00:00")
    canc = ac[ac["since_launch"]].groupby(["city", "is_night"], as_index=False).agg(
        total_attempts=("order_id", "count"),
        cancelled=("status", lambda s: int((s == "CANCELLED").sum())),
    )
    canc["cancel_rate_pct"] = 100.0 * canc["cancelled"] / canc["total_attempts"]
    canc.to_csv(OUT_TABLES / "m2_cancellation_rates.csv", index=False)

    # Overall night totals & exact levers
    night_total_cm = float(night["contribution_margin"].sum())
    day_total_cm = float(sl[~sl["is_night"]]["contribution_margin"].sum())
    night_total_var_cm = float(night["cm_before_store"].sum())
    night_total_store_cost = float(sn["store_night_cost"].sum())

    # Scenario modeling: What would it take to make Night Owl break even?
    overall_avg_var_cm = float(night["cm_before_store"].mean())
    overall_ctrl_var_cm = float(night[night["experiment_group"] == "control"]["cm_before_store"].mean())
    overall_ctrl_no_promo_var_cm = float(
        night[(night["experiment_group"] == "control") & (night["promo_code"].isna())]["cm_before_store"].mean()
    )
    overall_ctrl_no_promo_no_free_fee_orders_needed = store_cost_per_sn / overall_ctrl_no_promo_var_cm

    # If consolidated to top 2 cities (Bengaluru + Mumbai) AND ended free delivery (Rs 25 fee)
    bm_ctrl = night[(night["city"].isin(["Bengaluru", "Mumbai"])) & (night["experiment_group"] == "control")]
    bm_ctrl_var_cm = float(bm_ctrl["cm_before_store"].mean())
    bm_total_orders_per_sn = len(night[night["city"].isin(["Bengaluru", "Mumbai"])]) / (8 * 56)

    # Weekly night P&L trend
    weekly_night = night.groupby("post_launch_week", as_index=False).agg(
        orders=("order_id", "count"),
        avg_gmv=("gmv", "mean"),
        avg_net_revenue=("net_revenue", "mean"),
        avg_var_cm=("cm_before_store", "mean"),
        avg_cm=("contribution_margin", "mean"),
        total_cm=("contribution_margin", "sum"),
        on_time_pct=("on_time", lambda s: 100.0 * s.mean()),
    )
    weekly_night["store_cost"] = 16 * 7 * store_cost_per_sn
    weekly_night["orders_per_sn"] = weekly_night["orders"] / (16 * 7)
    weekly_night.to_csv(OUT_TABLES / "m2_weekly_night_pnl.csv", index=False)

    # Overall cancel rates
    canc_overall = ac[ac["since_launch"]].groupby("is_night").agg(
        attempts=("order_id", "count"),
        cancelled=("status", lambda s: int((s == "CANCELLED").sum())),
    )
    canc_overall["pct"] = 100.0 * canc_overall["cancelled"] / canc_overall["attempts"]

    # Check if night orders are positive BEFORE fixed store cost
    return {
        "hour_band": hb.to_dict(orient="records"),
        "by_hour": by_hour.to_dict(orient="records"),
        "city_period": cp.to_dict(orient="records"),
        "breakeven_by_city": be_city.to_dict(orient="records"),
        "store_econ": store_econ.to_dict(orient="records"),
        "night_by_promo": night_promo.to_dict(orient="records"),
        "night_by_day_type": night_dow.to_dict(orient="records"),
        "refund_sensitivity": sens,
        "weekly_night_pnl": weekly_night.to_dict(orient="records"),
        "cancellation_overall": {
            "night_cancel_rate_pct": float(canc_overall.loc[True, "pct"]),
            "day_cancel_rate_pct": float(canc_overall.loc[False, "pct"]),
        },
        "totals": {
            "night_orders": int(len(night)),
            "day_orders": int(len(sl) - len(night)),
            "night_total_cm": night_total_cm,
            "night_total_var_cm_before_store": night_total_var_cm,
            "night_total_store_cost": night_total_store_cost,
            "day_total_cm": day_total_cm,
            "overall_avg_var_cm_per_night_order": overall_avg_var_cm,
            "overall_ctrl_var_cm_per_night_order": overall_ctrl_var_cm,
            "overall_ctrl_no_promo_var_cm": overall_ctrl_no_promo_var_cm,
            "breakeven_orders_sn_current_mix": float(store_cost_per_sn / overall_avg_var_cm),
            "breakeven_orders_sn_paid_25_fee": float(store_cost_per_sn / overall_ctrl_var_cm),
            "breakeven_orders_sn_paid_25_no_promo": float(overall_ctrl_no_promo_no_free_fee_orders_needed),
            "current_avg_orders_sn_all": float(len(night) / len(sn)),
            "bm_current_orders_sn": float(bm_total_orders_per_sn),
            "bm_ctrl_var_cm": bm_ctrl_var_cm,
            "bm_breakeven_orders_sn_if_25_fee": float(store_cost_per_sn / bm_ctrl_var_cm),
            "bm_net_weekly_cm_est_if_25_fee": float((bm_ctrl_var_cm * bm_total_orders_per_sn - store_cost_per_sn) * 8 * 7),
        },
    }


def run_experiment(df: pd.DataFrame, customers: pd.DataFrame, exp: pd.DataFrame, sn: pd.DataFrame) -> dict:
    # Build user-level table across ALL 42,000 assigned users (true ITT denominator!)
    users = customers.merge(exp, on="customer_id", how="inner")
    users["signup_dt"] = pd.to_datetime(users["signup_date"])
    users["tenure_days"] = (pd.Timestamp("2026-09-28") - users["signup_dt"]).dt.days

    # 1. Sample Ratio Mismatch (SRM) check: 50/50 split
    grp_counts = users["experiment_group"].value_counts()
    n_treat = int(grp_counts["free_delivery"])
    n_ctrl = int(grp_counts["control"])
    srm_chi2, srm_p = stats.chisquare([n_treat, n_ctrl], f_exp=[len(users) / 2, len(users) / 2])

    # 2. Pre-launch metrics (weeks 1-8, before 2026-09-28)
    pre = df[~df["since_launch"]]
    pre_u = pre.groupby("customer_id", as_index=False).agg(
        pre_orders=("order_id", "count"),
        pre_gmv=("gmv", "sum"),
        pre_cm=("contribution_margin", "sum"),
    )

    # 3. Post-launch metrics (weeks 9-16, on or after 2026-09-28)
    post = df[df["since_launch"]]
    post_night = post[post["is_night"]]
    post_day = post[~post["is_night"]]

    pn_u = post_night.groupby("customer_id", as_index=False).agg(
        post_night_orders=("order_id", "count"),
        post_night_gmv=("gmv", "sum"),
        post_night_net_gmv=("net_gmv", "sum"),
        post_night_discount=("discount", "sum"),
        post_night_fee=("delivery_fee", "sum"),
        post_night_net_rev=("net_revenue", "sum"),
        post_night_var_cm=("cm_before_store", "sum"),
        post_night_cm=("contribution_margin", "sum"),
        post_night_refund_gmv=("refund_gmv", "sum"),
        post_night_on_time=("on_time", "sum"),
    )
    pd_u = post_day.groupby("customer_id", as_index=False).agg(
        post_day_orders=("order_id", "count"),
        post_day_gmv=("gmv", "sum"),
        post_day_cm=("contribution_margin", "sum"),
    )

    u = users.merge(pre_u, on="customer_id", how="left").merge(pn_u, on="customer_id", how="left").merge(pd_u, on="customer_id", how="left")
    fill_cols = [c for c in u.columns if c.startswith(("pre_", "post_"))]
    u[fill_cols] = u[fill_cols].fillna(0.0)
    u["any_night_order"] = (u["post_night_orders"] >= 1).astype(int)
    u["repeat_night"] = (u["post_night_orders"] >= 2).astype(int)
    u["post_total_orders"] = u["post_night_orders"] + u["post_day_orders"]
    u["post_total_cm"] = u["post_night_cm"] + u["post_day_cm"]
    u["post_total_var_cm"] = u["post_night_var_cm"] + u["post_day_cm"]
    u["day_order_delta"] = u["post_day_orders"] - u["pre_orders"]

    ut = u[u["experiment_group"] == "free_delivery"]
    uc = u[u["experiment_group"] == "control"]

    # Covariate balance
    city_ct = pd.crosstab(u["city"], u["experiment_group"])
    city_chi2, city_p, _, _ = stats.chi2_contingency(city_ct)
    bal_tenure = welch_ttest(ut["tenure_days"].values, uc["tenure_days"].values)
    bal_pre_orders = welch_ttest(ut["pre_orders"].values, uc["pre_orders"].values)
    bal_pre_gmv = welch_ttest(ut["pre_gmv"].values, uc["pre_gmv"].values)

    # Treatment fidelity
    fid_night = post_night.groupby(["experiment_group", "delivery_fee"]).size().to_dict()
    fid_night_str = {f"{k[0]}|fee={int(k[1])}": int(v) for k, v in fid_night.items()}

    # Primary & Secondary ITT metrics
    itt_metrics = {
        "night_conversion_rate": two_prop_ztest(ut["any_night_order"].sum(), len(ut), uc["any_night_order"].sum(), len(uc)),
        "night_orders_per_user": welch_ttest(ut["post_night_orders"].values, uc["post_night_orders"].values),
        "night_gmv_per_user": welch_ttest(ut["post_night_gmv"].values, uc["post_night_gmv"].values),
        "night_var_cm_per_user_excl_store": welch_ttest(ut["post_night_var_cm"].values, uc["post_night_var_cm"].values),
        "night_cm_per_user_incl_store": welch_ttest(ut["post_night_cm"].values, uc["post_night_cm"].values),
        "day_orders_per_user_post": welch_ttest(ut["post_day_orders"].values, uc["post_day_orders"].values),
        "day_orders_did_post_minus_pre": welch_ttest(ut["day_order_delta"].values, uc["day_order_delta"].values),
        "total_orders_per_user_post": welch_ttest(ut["post_total_orders"].values, uc["post_total_orders"].values),
        "total_cm_per_user_post_incl_store": welch_ttest(ut["post_total_cm"].values, uc["post_total_cm"].values),
        "total_var_cm_per_user_post_excl_store": welch_ttest(ut["post_total_var_cm"].values, uc["post_total_var_cm"].values),
    }

    # Mann-Whitney U check on night orders per user (non-parametric robustness)
    mw_stat, mw_p = stats.mannwhitneyu(ut["post_night_orders"], uc["post_night_orders"], alternative="two-sided")

    # Conditional metrics (among night buyers / night orders)
    ut_b = ut[ut["any_night_order"] == 1]
    uc_b = uc[uc["any_night_order"] == 1]
    ot_n = post_night[post_night["experiment_group"] == "free_delivery"]
    oc_n = post_night[post_night["experiment_group"] == "control"]

    cond_metrics = {
        "orders_per_night_buyer": welch_ttest(ut_b["post_night_orders"].values, uc_b["post_night_orders"].values),
        "repeat_rate_among_night_buyers": two_prop_ztest(ut_b["repeat_night"].sum(), len(ut_b), uc_b["repeat_night"].sum(), len(uc_b)),
        "night_aov_gmv": welch_ttest(ot_n["gmv"].values, oc_n["gmv"].values),
        "night_discount_per_order": welch_ttest(ot_n["discount"].values, oc_n["discount"].values),
        "night_net_rev_per_order": welch_ttest(ot_n["net_revenue"].values, oc_n["net_revenue"].values),
        "night_var_cm_per_order_excl_store": welch_ttest(ot_n["cm_before_store"].values, oc_n["cm_before_store"].values),
        "night_cm_per_order_incl_store": welch_ttest(ot_n["contribution_margin"].values, oc_n["contribution_margin"].values),
        "night_on_time_rate": two_prop_ztest(ot_n["on_time"].sum(), len(ot_n), oc_n["on_time"].sum(), len(oc_n)),
        "night_refund_incidence": two_prop_ztest(ot_n["is_refunded"].sum(), len(ot_n), oc_n["is_refunded"].sum(), len(oc_n)),
    }

    # Incremental economics of the experiment arm (total ₹ impact of free delivery!)
    # Compare total variable CM before store cost (since store-nights are fixed regardless of fee waiver)
    total_var_cm_diff_per_user = itt_metrics["night_var_cm_per_user_excl_store"]["diff"]
    total_var_cm_diff_scaled = total_var_cm_diff_per_user * n_treat
    inc_night_orders = int(len(ot_n) - len(oc_n) * (n_treat / n_ctrl))
    inc_var_cm_per_inc_order = total_var_cm_diff_scaled / inc_night_orders if inc_night_orders != 0 else np.nan
    total_fee_waived = float(len(ot_n) * 25.0)

    # 4. Novelty effect: week-by-week post-launch (weeks 1..8 = dataset weeks 9..16)
    weekly_rows = []
    for w in range(1, 9):
        wn = post_night[post_night["post_launch_week"] == w]
        t_cnts = wn[wn["experiment_group"] == "free_delivery"].groupby("customer_id").size().reindex(ut["customer_id"], fill_value=0).values
        c_cnts = wn[wn["experiment_group"] == "control"].groupby("customer_id").size().reindex(uc["customer_id"], fill_value=0).values
        res = welch_ttest(t_cnts, c_cnts)
        conv_res = two_prop_ztest((t_cnts >= 1).sum(), n_treat, (c_cnts >= 1).sum(), n_ctrl)
        t_aov = wn[wn["experiment_group"] == "free_delivery"]["gmv"].mean()
        c_aov = wn[wn["experiment_group"] == "control"]["gmv"].mean()
        weekly_rows.append({
            "post_launch_week": w,
            "dataset_week": w + 8,
            "treat_orders": int(t_cnts.sum()),
            "ctrl_orders": int(c_cnts.sum()),
            "treat_opu": res["treatment"],
            "ctrl_opu": res["control"],
            "diff_opu": res["diff"],
            "lift_pct": res["lift_pct"],
            "ci_lo_pct": (res["ci_lo"] / res["control"] * 100) if res["control"] > 0 else np.nan,
            "ci_hi_pct": (res["ci_hi"] / res["control"] * 100) if res["control"] > 0 else np.nan,
            "p_value": res["p_value"],
            "conv_lift_pct": conv_res["lift_pct"],
            "treat_aov": float(t_aov),
            "ctrl_aov": float(c_aov),
        })
    weekly_df = pd.DataFrame(weekly_rows)
    # Test linear trend in lift_pct across weeks 1..8
    slope, intercept, r_val, trend_p, std_err = stats.linregress(weekly_df["post_launch_week"], weekly_df["lift_pct"])
    # Also compare Early (W1-W4) vs Late (W5-W8)
    early_lift = weekly_df[weekly_df["post_launch_week"] <= 4]["lift_pct"].mean()
    late_lift = weekly_df[weekly_df["post_launch_week"] >= 5]["lift_pct"].mean()
    weekly_df.to_csv(OUT_TABLES / "m4_weekly_novelty.csv", index=False)

    # 5. Also check WEEK-LEVEL DAY ORDERS by experiment group (any spillover building over time?)
    day_weekly_rows = []
    for w in range(1, 9):
        wd = post_day[post_day["post_launch_week"] == w]
        t_cnts = wd[wd["experiment_group"] == "free_delivery"].groupby("customer_id").size().reindex(ut["customer_id"], fill_value=0).values
        c_cnts = wd[wd["experiment_group"] == "control"].groupby("customer_id").size().reindex(uc["customer_id"], fill_value=0).values
        res = welch_ttest(t_cnts, c_cnts)
        day_weekly_rows.append({
            "post_launch_week": w,
            "treat_day_opu": res["treatment"],
            "ctrl_day_opu": res["control"],
            "lift_pct": res["lift_pct"],
            "p_value": res["p_value"],
        })
    pd.DataFrame(day_weekly_rows).to_csv(OUT_TABLES / "m4_weekly_day_spillover.csv", index=False)

    # 6. Heterogeneity by City
    city_het = []
    for city in ["Bengaluru", "Mumbai", "Gurugram", "Hyderabad"]:
        ct_u = ut[ut["city"] == city]
        cc_u = uc[uc["city"] == city]
        res_opu = welch_ttest(ct_u["post_night_orders"].values, cc_u["post_night_orders"].values)
        res_vcm = welch_ttest(ct_u["post_night_var_cm"].values, cc_u["post_night_var_cm"].values)
        res_aov = welch_ttest(
            ot_n[ot_n["city"] == city]["gmv"].values,
            oc_n[oc_n["city"] == city]["gmv"].values,
        )
        city_het.append({
            "city": city,
            "n_treat": int(len(ct_u)),
            "n_ctrl": int(len(cc_u)),
            "treat_opu": res_opu["treatment"],
            "ctrl_opu": res_opu["control"],
            "lift_pct": res_opu["lift_pct"],
            "p_value_opu": res_opu["p_value"],
            "var_cm_diff_per_user": res_vcm["diff"],
            "p_value_vcm": res_vcm["p_value"],
            "aov_diff": res_aov["diff"],
            "p_value_aov": res_aov["p_value"],
        })
    pd.DataFrame(city_het).to_csv(OUT_TABLES / "m4_heterogeneity_city.csv", index=False)

    # 7. Heterogeneity by Pre-Launch Activity Tier
    def assign_tier(x):
        if x == 0:
            return "Dormant (0 pre-orders)"
        elif x <= 3:
            return "Light (1-3 pre-orders)"
        elif x <= 7:
            return "Medium (4-7 pre-orders)"
        else:
            return "Heavy (8+ pre-orders)"

    u["pre_tier"] = u["pre_orders"].apply(assign_tier)
    tier_het = []
    for tier in ["Dormant (0 pre-orders)", "Light (1-3 pre-orders)", "Medium (4-7 pre-orders)", "Heavy (8+ pre-orders)"]:
        tt = u[(u["pre_tier"] == tier) & (u["experiment_group"] == "free_delivery")]
        tc = u[(u["pre_tier"] == tier) & (u["experiment_group"] == "control")]
        res_opu = welch_ttest(tt["post_night_orders"].values, tc["post_night_orders"].values)
        res_vcm = welch_ttest(tt["post_night_var_cm"].values, tc["post_night_var_cm"].values)
        tier_het.append({
            "tier": tier,
            "n_treat": int(len(tt)),
            "n_ctrl": int(len(tc)),
            "treat_opu": res_opu["treatment"],
            "ctrl_opu": res_opu["control"],
            "lift_pct": res_opu["lift_pct"],
            "p_value": res_opu["p_value"],
            "var_cm_diff_per_user": res_vcm["diff"],
        })
    pd.DataFrame(tier_het).to_csv(OUT_TABLES / "m4_heterogeneity_tier.csv", index=False)

    # 8. Check exact week-by-week pre-launch balance (sanity check for hidden drift)
    pre_day_weekly = []
    for w in range(1, 9):
        pw = pre[pre["week_num"] == w]
        t_cnts = pw[pw["experiment_group"] == "free_delivery"].groupby("customer_id").size().reindex(ut["customer_id"], fill_value=0).values
        c_cnts = pw[pw["experiment_group"] == "control"].groupby("customer_id").size().reindex(uc["customer_id"], fill_value=0).values
        res = welch_ttest(t_cnts, c_cnts)
        pre_day_weekly.append({"week_num": w, "lift_pct": res["lift_pct"], "p_value": res["p_value"]})

    return {
        "sample_sizes": {"free_delivery": n_treat, "control": n_ctrl, "total": len(users)},
        "srm_check": {"chi2": float(srm_chi2), "p_value": float(srm_p), "balanced": bool(srm_p >= 0.01)},
        "covariate_balance": {
            "city_chi2": float(city_chi2),
            "city_p_value": float(city_p),
            "tenure_days": bal_tenure,
            "pre_orders": bal_pre_orders,
            "pre_gmv": bal_pre_gmv,
        },
        "treatment_fidelity": fid_night_str,
        "itt_metrics": itt_metrics,
        "mann_whitney_night_opu": {"u_stat": float(mw_stat), "p_value": float(mw_p)},
        "conditional_metrics": cond_metrics,
        "incremental_economics": {
            "incremental_night_orders": inc_night_orders,
            "total_fee_waived_inr": total_fee_waived,
            "var_cm_diff_per_user_inr": float(total_var_cm_diff_per_user),
            "total_var_cm_impact_inr": float(total_var_cm_diff_scaled),
            "var_cm_per_incremental_order_inr": float(inc_var_cm_per_inc_order),
        },
        "novelty_effect": {
            "weekly": weekly_rows,
            "linear_trend_slope_pct_per_week": float(slope),
            "linear_trend_r": float(r_val),
            "linear_trend_p_value": float(trend_p),
            "early_w1_w4_avg_lift_pct": float(early_lift),
            "late_w5_w8_avg_lift_pct": float(late_lift),
        },
        "weekly_day_spillover": day_weekly_rows,
        "pre_launch_weekly_check": pre_day_weekly,
        "heterogeneity_city": city_het,
        "heterogeneity_tier": tier_het,
        "user_level_df": u,
    }


def run_bonus_halo(u: pd.DataFrame) -> dict:
    """
    Bonus 1: Do night users order more during the day too?
    Compare:
      (a) Naive observational comparison (night adopters vs non-adopters post-launch day orders)
      (b) Difference-in-Differences (pre vs post day orders for night adopters vs non-adopters)
      (c) Causal Randomized ITT (free_delivery vs control day orders post-launch & DiD)
    This explicitly tests Growth's 'habit building' claim and separates SELECTION BIAS from CAUSATION!
    """
    adopters = u[u["any_night_order"] == 1]
    non_adopters = u[u["any_night_order"] == 0]

    naive_post_day = welch_ttest(adopters["post_day_orders"].values, non_adopters["post_day_orders"].values)
    pre_day_diff = welch_ttest(adopters["pre_orders"].values, non_adopters["pre_orders"].values)
    did_obs = welch_ttest(adopters["day_order_delta"].values, non_adopters["day_order_delta"].values)

    # Also check by number of night orders (0, 1, 2, 3+)
    u2 = u.copy()
    u2["night_bucket"] = np.select(
        [u2["post_night_orders"] == 0, u2["post_night_orders"] == 1, u2["post_night_orders"] == 2, u2["post_night_orders"] >= 3],
        ["0 night orders", "1 night order", "2 night orders", "3+ night orders"],
        default="Other",
    )
    bucket_df = u2.groupby("night_bucket", as_index=False).agg(
        users=("customer_id", "count"),
        pre_day_orders_avg=("pre_orders", "mean"),
        post_day_orders_avg=("post_day_orders", "mean"),
        delta_day_orders_avg=("day_order_delta", "mean"),
        pre_gmv_avg=("pre_gmv", "mean"),
        post_day_gmv_avg=("post_day_gmv", "mean"),
    )
    bucket_df.to_csv(OUT_TABLES / "bonus_halo_by_night_bucket.csv", index=False)

    # OLS DiD with city & tenure controls
    ols_df = u[["day_order_delta", "any_night_order", "pre_orders", "tenure_days", "city", "experiment_group"]].copy()
    model = smf.ols("day_order_delta ~ any_night_order + pre_orders + tenure_days + C(city)", data=ols_df).fit(cov_type="HC3")

    # Causal ITT on day orders (free_delivery induces +15% more night orders randomly!)
    ut = u[u["experiment_group"] == "free_delivery"]
    uc = u[u["experiment_group"] == "control"]
    causal_day_post = welch_ttest(ut["post_day_orders"].values, uc["post_day_orders"].values)
    causal_day_did = welch_ttest(ut["day_order_delta"].values, uc["day_order_delta"].values)

    return {
        "n_adopters": int(len(adopters)),
        "n_non_adopters": int(len(non_adopters)),
        "naive_post_day_orders": naive_post_day,
        "pre_launch_day_orders_selection": pre_day_diff,
        "observational_did_day_orders": did_obs,
        "ols_did_controlled": {
            "coef_any_night_order": float(model.params["any_night_order"]),
            "se_hc3": float(model.bse["any_night_order"]),
            "p_value": float(model.pvalues["any_night_order"]),
            "ci_lo": float(model.conf_int().loc["any_night_order", 0]),
            "ci_hi": float(model.conf_int().loc["any_night_order", 1]),
        },
        "causal_itt_day_orders_post": causal_day_post,
        "causal_itt_day_orders_did": causal_day_did,
        "by_night_bucket": bucket_df.to_dict(orient="records"),
    }


def run_bonus_forecast(df: pd.DataFrame, econ_totals: dict) -> dict:
    """
    Bonus 2: 4-week daily night demand forecast (2026-11-23 to 2026-12-20, 28 days).
    Compares 3 models on a 14-day holdout backtest (days 43-56), then refits best model on all 56 days.
    """
    night = df[df["since_launch"] & df["is_night"]].copy()
    daily = night.groupby("order_date_str").size().rename("orders")
    idx = pd.date_range("2026-09-28", "2026-11-22", freq="D")
    daily.index = pd.to_datetime(daily.index)
    daily = daily.reindex(idx, fill_value=0).astype(float)

    # Backtest: train first 42 days (6 weeks), test last 14 days (2 weeks)
    train, test = daily.iloc[:42], daily.iloc[42:]

    # Model A: Seasonal Naive (same day-of-week from last week)
    snaive_pred = np.array([train.iloc[-7 + (i % 7)] for i in range(14)])
    # Model B: Holt-Winters additive trend + weekly seasonality (m=7)
    hw_bt = ExponentialSmoothing(train, trend="add", seasonal="add", seasonal_periods=7, initialization_method="estimated").fit()
    hw_pred = hw_bt.forecast(14).values
    # Model C: ETS damped trend + weekly seasonality (m=7)
    hwd_bt = ExponentialSmoothing(train, trend="add", damped_trend=True, seasonal="add", seasonal_periods=7, initialization_method="estimated").fit()
    hwd_pred = hwd_bt.forecast(14).values
    # Model D: OLS linear trend + day-of-week dummies
    def build_exog(dates, start_dt):
        t = (dates - start_dt).days.astype(float)
        dow = pd.get_dummies(dates.dayofweek, prefix="dow", drop_first=True, dtype=float)
        dow.index = dates
        ex = pd.concat([pd.Series(1.0, index=dates, name="const"), pd.Series(t, index=dates, name="trend"), dow], axis=1)
        return ex

    ex_train = build_exog(train.index, daily.index[0])
    ex_test = build_exog(test.index, daily.index[0]).reindex(columns=ex_train.columns, fill_value=0.0)
    ols_bt = sm.OLS(train.values, ex_train.values).fit()
    ols_pred = ols_bt.predict(ex_test.values)

    def eval_fcst(y_true, y_pred):
        err = y_true - y_pred
        mae = float(np.mean(np.abs(err)))
        rmse = float(np.sqrt(np.mean(err ** 2)))
        mape = float(np.mean(np.abs(err / y_true)) * 100)
        return {"mae": mae, "rmse": rmse, "mape_pct": mape}

    bt_scores = {
        "Seasonal Naive (7d)": eval_fcst(test.values, snaive_pred),
        "Holt-Winters (Add)": eval_fcst(test.values, hw_pred),
        "Holt-Winters (Damped)": eval_fcst(test.values, hwd_pred),
        "OLS Trend + DOW": eval_fcst(test.values, ols_pred),
    }

    # Select best model by RMSE (usually OLS Trend + DOW or Damped HW on short 56-day series)
    best_name = min(bt_scores, key=lambda k: bt_scores[k]["rmse"])

    # Refit OLS Trend + DOW on all 56 days for exact analytical prediction intervals AND fit HW damped for comparison
    future_idx = pd.date_range("2026-11-23", "2026-12-20", freq="D")
    ex_all = build_exog(daily.index, daily.index[0])
    ex_fut = build_exog(future_idx, daily.index[0]).reindex(columns=ex_all.columns, fill_value=0.0)
    ols_full = sm.OLS(daily.values, ex_all.values).fit()
    ols_fut = ols_full.get_prediction(ex_fut.values).summary_frame(alpha=0.05)
    ols_fut_80 = ols_full.get_prediction(ex_fut.values).summary_frame(alpha=0.20)

    hwd_full = ExponentialSmoothing(daily, trend="add", damped_trend=True, seasonal="add", seasonal_periods=7, initialization_method="estimated").fit()
    hwd_fut = hwd_full.forecast(28).values
    resid_std = float(np.std(daily.values - hwd_full.fittedvalues.values, ddof=1))

    if best_name == "OLS Trend + DOW":
        point = ols_fut["mean"].values
        lo95 = ols_fut["obs_ci_lower"].values
        hi95 = ols_fut["obs_ci_upper"].values
        lo80 = ols_fut_80["obs_ci_lower"].values
        hi80 = ols_fut_80["obs_ci_upper"].values
    else:
        point = hwd_fut
        horizon = np.arange(1, 29)
        se = resid_std * np.sqrt(1 + 0.02 * horizon)
        lo95, hi95 = point - 1.96 * se, point + 1.96 * se
        lo80, hi80 = point - 1.28 * se, point + 1.28 * se

    fcst_df = pd.DataFrame({
        "date": future_idx.strftime("%Y-%m-%d"),
        "day_of_week": future_idx.day_name(),
        "forecast_orders": np.round(point, 1),
        "lo80": np.round(lo80, 1),
        "hi80": np.round(hi80, 1),
        "lo95": np.round(lo95, 1),
        "hi95": np.round(hi95, 1),
        "week_ahead": np.repeat([17, 18, 19, 20], 7),
    })
    fcst_df.to_csv(OUT_TABLES / "bonus_forecast_4wk.csv", index=False)

    # Save historical daily series too for plotting & dashboard
    hist_df = pd.DataFrame({
        "date": daily.index.strftime("%Y-%m-%d"),
        "day_of_week": daily.index.day_name(),
        "actual_orders": daily.values.astype(int),
        "fitted": np.round(ols_full.fittedvalues if best_name == "OLS Trend + DOW" else hwd_full.fittedvalues.values, 1),
    })
    hist_df.to_csv(OUT_TABLES / "bonus_night_daily_hist.csv", index=False)

    total_4wk_fcst = float(point.sum())
    avg_daily_fcst = float(point.mean())
    avg_var_cm = econ_totals["overall_avg_var_cm_per_night_order"]
    projected_4wk_store_cost = 16 * 28 * 2300.0
    projected_4wk_cm = avg_var_cm * total_4wk_fcst - projected_4wk_store_cost

    # City shares for 4-week breakdown
    city_shares = night.groupby("city").size() / len(night)
    city_fcst = [
        {
            "city": c,
            "share_pct": float(s * 100),
            "forecast_4wk_orders": float(total_4wk_fcst * s),
            "forecast_orders_per_store_night": float(total_4wk_fcst * s / (4 * 28)),
        }
        for c, s in city_shares.sort_values(ascending=False).items()
    ]

    return {
        "best_model": best_name,
        "backtest_14d": bt_scores,
        "ols_trend_slope_orders_per_day": float(ols_full.params[1]),
        "ols_trend_p_value": float(ols_full.pvalues[1]),
        "total_4wk_forecast_orders": total_4wk_fcst,
        "total_4wk_ci95_lo": float(lo95.sum()),
        "total_4wk_ci95_hi": float(hi95.sum()),
        "avg_daily_forecast_orders": avg_daily_fcst,
        "projected_4wk_store_cost_inr": projected_4wk_store_cost,
        "projected_4wk_cm_status_quo_inr": float(projected_4wk_cm),
        "city_breakdown": city_fcst,
        "daily_forecast": fcst_df.to_dict(orient="records"),
        "daily_history": hist_df.to_dict(orient="records"),
    }


def make_charts(df: pd.DataFrame, econ: dict, exp_res: dict, halo: dict, fcst: dict) -> None:
    OUT_CHARTS.mkdir(parents=True, exist_ok=True)
    sl = df[df["since_launch"]]

    # 1. Unit Economics Bridge: Night vs Day Waterfall-style Comparison
    fig, axes = plt.subplots(1, 2, figsize=(12.5, 5.0), gridspec_kw={"width_ratios": [1.2, 1.0]})
    ax = axes[0]
    hb = pd.DataFrame(econ["hour_band"])
    colors = [CORAL if v < 0 else TEAL for v in hb["avg_cm"]]
    bars = ax.bar(hb["hour_band"], hb["avg_cm"], color=colors, width=0.62, edgecolor="white")
    ax.axhline(0, color=NAVY, linewidth=1.0)
    ax.set_title("Contribution Margin per Order by Hour Band (IST)")
    ax.set_ylabel("₹ per Delivered Order")
    ax.tick_params(axis="x", rotation=22)
    ax.grid(axis="y", alpha=0.5)
    for bar, val in zip(bars, hb["avg_cm"]):
        y_off = 3 if val >= 0 else -3.5
        va = "bottom" if val >= 0 else "top"
        ax.text(bar.get_x() + bar.get_width() / 2, val + y_off, f"₹{val:.1f}", ha="center", va=va, fontsize=9, fontweight="bold", color=NAVY)
    ax.set_ylim(min(hb["avg_cm"].min() - 18, -10), hb["avg_cm"].max() + 18)

    ax2 = axes[1]
    cp = pd.DataFrame(econ["city_period"])
    cp_night = cp[cp["period_type"] == "Night"].sort_values("avg_cm")
    cp_day = cp[cp["period_type"] == "Day"].set_index("city").loc[cp_night["city"]].reset_index()
    y = np.arange(len(cp_night))
    h = 0.35
    ax2.barh(y - h / 2, cp_night["avg_cm"], h, label="Night (00-04 IST)", color=CORAL)
    ax2.barh(y + h / 2, cp_day["avg_cm"], h, label="Day (04-24 IST)", color=TEAL)
    ax2.axvline(0, color=NAVY, linewidth=1.0)
    ax2.set_yticks(y)
    ax2.set_yticklabels(cp_night["city"])
    ax2.set_title("CM per Order: City × Day vs Night")
    ax2.set_xlabel("₹ per Delivered Order")
    ax2.legend(loc="lower right", frameon=True, facecolor="white")
    ax2.grid(axis="x", alpha=0.5)
    for i, (vn, vd) in enumerate(zip(cp_night["avg_cm"], cp_day["avg_cm"])):
        ax2.text(vn - 2, i - h / 2, f"₹{vn:.1f}", va="center", ha="right", fontsize=8.5, fontweight="bold", color=CORAL)
        ax2.text(vd + 2, i + h / 2, f"₹{vd:.1f}", va="center", ha="left", fontsize=8.5, fontweight="bold", color=TEAL)
    ax2.set_xlim(cp_night["avg_cm"].min() - 25, cp_day["avg_cm"].max() + 25)
    plt.tight_layout()
    fig.savefig(OUT_CHARTS / "01_unit_economics_margin.png", dpi=180, bbox_inches="tight")
    plt.close(fig)

    # 2. Night Order Margin Bridge (Component Decomposition)
    fig, ax = plt.subplots(figsize=(9.5, 4.8))
    night_row = sl[sl["is_night"]]
    steps = [
        ("Goods Margin\n22%×(GMV-Disc)", night_row["goods_margin"].mean(), TEAL),
        ("+ Delivery Fee\n(avg blended)", night_row["delivery_fee"].mean(), TEAL),
        ("= Net Revenue", night_row["net_revenue"].mean(), NAVY),
        ("− Rider Cost\n(₹58/order)", -night_row["rider_cost_per_order"].mean(), CORAL),
        ("− Packaging\n(₹7/order)", -night_row["packaging_cost"].mean(), CORAL),
        ("− Night Store\n(₹2,300/sn)", -night_row["night_store_cost"].mean(), CORAL),
        ("= Contribution\nMargin", night_row["contribution_margin"].mean(), CORAL if night_row["contribution_margin"].mean() < 0 else TEAL),
    ]
    labels = [s[0] for s in steps]
    vals = [s[1] for s in steps]
    bottoms = []
    running = 0.0
    for i, (lbl, v, col) in enumerate(steps):
        if lbl.startswith("="):
            bottoms.append(min(0.0, v))
            running = v
        else:
            if v >= 0:
                bottoms.append(running)
                running += v
            else:
                running += v
                bottoms.append(running)
    heights = [abs(v) for v in vals]
    bar_colors = [s[2] for s in steps]
    bars = ax.bar(range(len(steps)), heights, bottom=bottoms, color=bar_colors, width=0.62, edgecolor="white")
    ax.axhline(0, color=NAVY, linewidth=1.0)
    ax.set_xticks(range(len(steps)))
    ax.set_xticklabels(labels, fontsize=9)
    ax.set_ylabel("₹ per Delivered Night Order")
    ax.set_title("Zippto Night Owl — Unit Economics Waterfall (Since Launch, 29,343 Orders)")
    ax.grid(axis="y", alpha=0.5)
    for i, (b, h_val, v) in enumerate(zip(bottoms, heights, vals)):
        y_pos = b + h_val + 2.5 if v >= 0 else b - 3.0
        va = "bottom" if v >= 0 else "top"
        if v < 0:
            lbl_txt = f"−₹{abs(v):.2f}"
        elif v > 0 and not labels[i].startswith("="):
            lbl_txt = f"+₹{v:.2f}"
        else:
            lbl_txt = f"₹{v:.2f}"
        ax.text(i, y_pos, lbl_txt, ha="center", va=va, fontsize=9, fontweight="bold", color=NAVY)
    ax.set_ylim(-42, 145)
    plt.tight_layout()
    fig.savefig(OUT_CHARTS / "02_night_waterfall.png", dpi=180, bbox_inches="tight")
    plt.close(fig)

    # 3. Breakeven Orders per Store-Night by City
    fig, ax = plt.subplots(figsize=(9.5, 4.8))
    be = pd.DataFrame(econ["breakeven_by_city"]).sort_values("avg_orders_per_store_night", ascending=True)
    y = np.arange(len(be))
    h = 0.27
    ax.barh(y + h, be["avg_orders_per_store_night"], h, label="Actual orders / store-night", color=BLUE)
    ax.barh(y, be["breakeven_orders_per_sn_if_25_fee"], h, label="Breakeven (if all pay ₹25 fee)", color=AMBER)
    ax.barh(y - h, be["breakeven_orders_per_sn"], h, label="Breakeven (current blended fee)", color=CORAL)
    ax.set_yticks(y)
    ax.set_yticklabels(be["city"])
    ax.set_xlabel("Orders per Store-Night (4-hour window, 00:00–04:00 IST)")
    ax.set_title("Actual vs Breakeven Orders per Store-Night by City")
    ax.legend(loc="upper center", bbox_to_anchor=(0.5, -0.14), ncol=3, frameon=True, facecolor="white", fontsize=9)
    ax.grid(axis="x", alpha=0.5)
    for i, r in enumerate(be.itertuples()):
        ax.text(r.avg_orders_per_store_night + 0.8, i + h, f"{r.avg_orders_per_store_night:.1f}", va="center", fontsize=8.5, fontweight="bold", color=BLUE)
        ax.text(r.breakeven_orders_per_sn_if_25_fee + 0.8, i, f"{r.breakeven_orders_per_sn_if_25_fee:.1f}", va="center", fontsize=8.5, color=AMBER)
        ax.text(r.breakeven_orders_per_sn + 0.8, i - h, f"{r.breakeven_orders_per_sn:.1f}", va="center", fontsize=8.5, color=CORAL)
    ax.set_xlim(0, max(be["breakeven_orders_per_sn"].max() + 12, 65))
    plt.tight_layout()
    fig.savefig(OUT_CHARTS / "03_city_breakeven.png", dpi=180, bbox_inches="tight")
    plt.close(fig)

    # 4. Experiment Readout & Novelty Effect
    fig, axes = plt.subplots(1, 2, figsize=(12.5, 4.8))
    ax = axes[0]
    wdf = pd.DataFrame(exp_res["novelty_effect"]["weekly"])
    ax.plot(wdf["post_launch_week"], wdf["lift_pct"], marker="o", color=BLUE, linewidth=2.3, markersize=7, label="Weekly lift (%)")
    ax.fill_between(wdf["post_launch_week"], wdf["ci_lo_pct"], wdf["ci_hi_pct"], color=BLUE, alpha=0.15, label="95% CI")
    # Linear trend line
    x = wdf["post_launch_week"].values
    slope = exp_res["novelty_effect"]["linear_trend_slope_pct_per_week"]
    intercept = wdf["lift_pct"].mean() - slope * x.mean()
    ax.plot(x, intercept + slope * x, linestyle="--", color=CORAL, linewidth=1.6, label=f"Trend ({slope:+.2f} pp/wk, p={exp_res['novelty_effect']['linear_trend_p_value']:.3f})")
    ax.axhline(exp_res["itt_metrics"]["night_orders_per_user"]["lift_pct"], color=NAVY, linestyle=":", linewidth=1.3, label=f"Overall lift (+{exp_res['itt_metrics']['night_orders_per_user']['lift_pct']:.1f}%)")
    ax.axhline(0, color=SLATE, linewidth=0.8)
    ax.set_xticks(x)
    ax.set_xticklabels([f"W{w}\n(Wk {w+8})" for w in x], fontsize=8.5)
    ax.set_ylabel("Free Delivery Lift vs Control (%)")
    ax.set_title("Novelty Effect Check: Weekly Lift in Night Orders/User")
    ax.legend(loc="best", fontsize=8.5, frameon=True, facecolor="white")
    ax.grid(alpha=0.4)

    ax2 = axes[1]
    het = pd.DataFrame(exp_res["heterogeneity_city"])
    bars = ax2.bar(het["city"], het["lift_pct"], color=TEAL, width=0.58)
    ax2.axhline(0, color=NAVY, linewidth=0.8)
    ax2.set_ylabel("Night Orders/User Lift (%)")
    ax2.set_title("Experiment Lift by City (Free Delivery vs Control)")
    ax2.grid(axis="y", alpha=0.4)
    for bar, r in zip(bars, het.itertuples()):
        ax2.text(bar.get_x() + bar.get_width() / 2, r.lift_pct + 0.6, f"+{r.lift_pct:.1f}%\n(₹{r.var_cm_diff_per_user:+.1f}/u)", ha="center", va="bottom", fontsize=8.5, fontweight="bold", color=NAVY)
    ax2.set_ylim(0, het["lift_pct"].max() + 6)
    plt.tight_layout()
    fig.savefig(OUT_CHARTS / "04_experiment_novelty_city.png", dpi=180, bbox_inches="tight")
    plt.close(fig)

    # 5. Bonus 1: Halo Effect — Selection Bias vs Causal Reality
    fig, axes = plt.subplots(1, 2, figsize=(12.0, 4.6))
    ax = axes[0]
    b = pd.DataFrame(halo["by_night_bucket"])
    x = np.arange(len(b))
    w = 0.36
    ax.bar(x - w / 2, b["pre_day_orders_avg"], w, label="Pre-launch Day Orders (Wk 1–8)", color=SLATE)
    ax.bar(x + w / 2, b["post_day_orders_avg"], w, label="Post-launch Day Orders (Wk 9–16)", color=BLUE)
    ax.set_xticks(x)
    ax.set_xticklabels(b["night_bucket"], fontsize=9)
    ax.set_ylabel("Avg Day Orders per Customer (8 weeks)")
    ax.set_title("Selection vs Habit: Day Orders by Night Adoption Bucket")
    ax.legend(fontsize=8.5, frameon=True, facecolor="white")
    ax.grid(axis="y", alpha=0.4)
    for i, r in enumerate(b.itertuples()):
        ax.text(i + w / 2, r.post_day_orders_avg + 0.1, f"{r.post_day_orders_avg:.2f}\n({r.delta_day_orders_avg:+.2f})", ha="center", va="bottom", fontsize=8, fontweight="bold", color=NAVY)
    ax.set_ylim(0, max(b["post_day_orders_avg"].max(), b["pre_day_orders_avg"].max()) + 1.3)

    ax2 = axes[1]
    labels_c = ["Obs. Naive\n(Adopter vs Non)", "Obs. DiD\n(Post − Pre)", "Causal ITT\n(Free Del vs Ctrl)"]
    diffs_c = [
        halo["naive_post_day_orders"]["diff"],
        halo["observational_did_day_orders"]["diff"],
        halo["causal_itt_day_orders_did"]["diff"],
    ]
    ci_los = [
        halo["naive_post_day_orders"]["diff"] - halo["naive_post_day_orders"]["ci_lo"],
        halo["observational_did_day_orders"]["diff"] - halo["observational_did_day_orders"]["ci_lo"],
        halo["causal_itt_day_orders_did"]["diff"] - halo["causal_itt_day_orders_did"]["ci_lo"],
    ]
    ci_his = [
        halo["naive_post_day_orders"]["ci_hi"] - halo["naive_post_day_orders"]["diff"],
        halo["observational_did_day_orders"]["ci_hi"] - halo["observational_did_day_orders"]["diff"],
        halo["causal_itt_day_orders_did"]["ci_hi"] - halo["causal_itt_day_orders_did"]["diff"],
    ]
    bar_cols = [AMBER, TEAL, INDIGO]
    ax2.bar(labels_c, diffs_c, color=bar_cols, width=0.55, yerr=[ci_los, ci_his], capsize=5, error_kw={"ecolor": NAVY, "lw": 1.3})
    ax2.axhline(0, color=NAVY, linewidth=1.0)
    ax2.set_ylabel("Difference in Day Orders / User (8 weeks)")
    ax2.set_title("Does Night Ordering Lift Day Orders? (With 95% CI)")
    ax2.grid(axis="y", alpha=0.4)
    ax2.set_ylim(-0.165, 0.125)
    for i, d in enumerate(diffs_c):
        ax2.text(i, d + (ci_his[i] + 0.012 if d >= 0 else -ci_los[i] - 0.012), f"{d:+.3f}", ha="center", va="bottom" if d >= 0 else "top", fontsize=9, fontweight="bold", color=NAVY)
    plt.tight_layout()
    fig.savefig(OUT_CHARTS / "05_bonus_halo_effect.png", dpi=180, bbox_inches="tight")
    plt.close(fig)

    # 6. Bonus 2: 4-Week Night Demand Forecast
    fig, ax = plt.subplots(figsize=(12.0, 4.6))
    hist_df = pd.DataFrame(fcst["daily_history"])
    fcst_df = pd.DataFrame(fcst["daily_forecast"])
    hd = pd.to_datetime(hist_df["date"])
    fd = pd.to_datetime(fcst_df["date"])
    ax.plot(hd, hist_df["actual_orders"], color=NAVY, linewidth=1.8, label="Actual Night Orders (Wk 9–16)")
    ax.plot(fd, fcst_df["forecast_orders"], color=TEAL, linewidth=2.1, linestyle="--", label=f"4-Week Forecast ({fcst['best_model']})")
    ax.fill_between(fd, fcst_df["lo95"], fcst_df["hi95"], color=TEAL, alpha=0.14, label="95% Prediction Interval")
    ax.fill_between(fd, fcst_df["lo80"], fcst_df["hi80"], color=TEAL, alpha=0.25, label="80% Prediction Interval")
    ax.axvline(pd.Timestamp("2026-11-22 12:00"), color=CORAL, linestyle=":", linewidth=1.4, label="Forecast Origin (22 Nov 2026)")
    ax.set_ylabel("Daily Night Orders (00:00–04:00 IST)")
    ax.set_title(f"4-Week Night Demand Forecast: {fcst['total_4wk_forecast_orders']:,.0f} Orders (23 Nov – 20 Dec 2026)")
    ax.legend(loc="upper left", fontsize=8.5, frameon=True, facecolor="white", ncol=2)
    ax.grid(alpha=0.4)
    fig.autofmt_xdate()
    plt.tight_layout()
    fig.savefig(OUT_CHARTS / "06_bonus_forecast.png", dpi=180, bbox_inches="tight")
    plt.close(fig)

    # 7. Data Quality Impact Chart (UTC trap!)
    fig, ax = plt.subplots(figsize=(10.5, 4.4))
    raw_orders = pd.read_csv(ROOT / "data" / "raw" / "extracted" / "orders.csv", usecols=["created_at", "source_system", "is_test", "status", "order_id"])
    raw_nt = raw_orders[(~raw_orders["is_test"]) & (raw_orders["status"] == "DELIVERED")].sort_values("source_system").drop_duplicates("order_id", keep="first")
    naive_h = pd.to_datetime(raw_nt["created_at"].str.replace("Z", "", regex=False), format="mixed").dt.hour
    is_utc = raw_nt["source_system"] == "legacy_pos"
    true_ts = pd.Series(pd.NaT, index=raw_nt.index, dtype="datetime64[ns, Asia/Kolkata]")
    true_ts.loc[is_utc] = pd.to_datetime(raw_nt.loc[is_utc, "created_at"], utc=True).dt.tz_convert("Asia/Kolkata")
    true_ts.loc[~is_utc] = pd.to_datetime(raw_nt.loc[~is_utc, "created_at"]).dt.tz_localize("Asia/Kolkata")
    launch = pd.Timestamp("2026-09-28 00:00:00", tz="Asia/Kolkata")
    post_mask = true_ts >= launch
    true_h = true_ts.dt.hour
    cnt_naive = naive_h[post_mask].value_counts().reindex(range(24), fill_value=0)
    cnt_true = true_h[post_mask].value_counts().reindex(range(24), fill_value=0)
    ax.axvspan(-0.5, 3.5, color=CORAL, alpha=0.09, label="Night Window (00:00–04:00 IST)")
    ax.plot(range(24), cnt_naive.values, marker="s", markersize=4.5, color=AMBER, linestyle="--", linewidth=1.8, label="Naive (UTC mixed as IST)")
    ax.plot(range(24), cnt_true.values, marker="o", markersize=4.5, color=NAVY, linewidth=2.0, label="Cleaned (All converted to IST)")
    ax.set_xticks(range(24))
    ax.set_xlabel("Hour of Day")
    ax.set_ylabel("Delivered Orders (Since Launch)")
    ax.set_title("Impact of UTC→IST Fix on Hourly Demand Curve (102,224 Raw UTC Rows)")
    ax.legend(loc="upper center", bbox_to_anchor=(0.5, -0.15), ncol=3, fontsize=9, frameon=True, facecolor="white")
    ax.grid(alpha=0.4)
    plt.tight_layout()
    fig.savefig(OUT_CHARTS / "07_utc_fix_hourly_impact.png", dpi=180, bbox_inches="tight")
    plt.close(fig)


def main() -> None:
    OUT_TABLES.mkdir(parents=True, exist_ok=True)
    OUT_CHARTS.mkdir(parents=True, exist_ok=True)

    with open(COST_SHEET_PATH, "r", encoding="utf-8") as f:
        cost_sheet = json.load(f)
    gm_rate = float(cost_sheet["gross_margin_on_goods"])

    df = pd.read_parquet(PROC_DIR / "orders_clean.parquet")
    all_clean = pd.read_parquet(PROC_DIR / "orders_all_clean.parquet")
    sn = pd.read_parquet(PROC_DIR / "store_nights.parquet")
    customers = pd.read_csv(ROOT / "data" / "raw" / "extracted" / "customers.csv")
    exp = pd.read_csv(ROOT / "data" / "raw" / "extracted" / "experiment_assignment.csv")

    con = duckdb.connect(str(DB_PATH), read_only=True)
    q12_res = run_12_questions(con)
    con.close()

    econ_res = run_unit_economics(df, all_clean, sn, gm_rate)
    exp_res = run_experiment(df, customers, exp, sn)
    user_df = exp_res.pop("user_level_df")
    halo_res = run_bonus_halo(user_df)
    fcst_res = run_bonus_forecast(df, econ_res["totals"])

    make_charts(df, econ_res, exp_res, halo_res, fcst_res)

    with open(OUT_TABLES / "m1_audit_summary.json", "r", encoding="utf-8") as f:
        m1_summary = json.load(f)

    master = {
        "m1_audit": m1_summary,
        "m2_unit_economics": econ_res,
        "m3_12_questions": q12_res,
        "m4_experiment": exp_res,
        "bonus_halo": halo_res,
        "bonus_forecast": fcst_res,
    }
    with open(ROOT / "outputs" / "report_data.json", "w", encoding="utf-8") as f:
        json.dump(master, f, indent=2, default=str)

    # Save concise stdout summary
    print("=== M3: 12 QUESTIONS SUMMARY ===")
    print(pd.read_csv(OUT_TABLES / "m3_12_questions_summary.csv").to_string(index=False))
    print("\n=== M2: NIGHT TOTALS ===")
    print(json.dumps(econ_res["totals"], indent=2))
    print("\n=== M4: EXPERIMENT HEADLINES ===")
    print("SRM:", exp_res["srm_check"])
    print("Balance pre_orders p:", exp_res["covariate_balance"]["pre_orders"]["p_value"])
    print("Night conversion:", exp_res["itt_metrics"]["night_conversion_rate"])
    print("Night orders/user:", exp_res["itt_metrics"]["night_orders_per_user"])
    print("Night AOV:", exp_res["conditional_metrics"]["night_aov_gmv"])
    print("Night var CM/user (excl store):", exp_res["itt_metrics"]["night_var_cm_per_user_excl_store"])
    print("Total CM/user (Day+Night):", exp_res["itt_metrics"]["total_cm_per_user_post_incl_store"])
    print("Novelty trend:", exp_res["novelty_effect"]["linear_trend_slope_pct_per_week"], "p=", exp_res["novelty_effect"]["linear_trend_p_value"])
    print("Early W1-4 vs Late W5-8 lift %:", exp_res["novelty_effect"]["early_w1_w4_avg_lift_pct"], "vs", exp_res["novelty_effect"]["late_w5_w8_avg_lift_pct"])
    print("Incremental econ:", exp_res["incremental_economics"])
    print("\n=== BONUS 1: HALO EFFECT ===")
    print("Naive:", halo_res["naive_post_day_orders"]["diff"], "p=", halo_res["naive_post_day_orders"]["p_value"])
    print("Pre selection:", halo_res["pre_launch_day_orders_selection"]["diff"], "p=", halo_res["pre_launch_day_orders_selection"]["p_value"])
    print("Obs DiD:", halo_res["observational_did_day_orders"]["diff"], "p=", halo_res["observational_did_day_orders"]["p_value"])
    print("OLS DiD:", halo_res["ols_did_controlled"])
    print("Causal ITT day DiD:", halo_res["causal_itt_day_orders_did"]["diff"], "p=", halo_res["causal_itt_day_orders_did"]["p_value"])
    print("\n=== BONUS 2: FORECAST ===")
    print("Best model:", fcst_res["best_model"], "Backtest:", fcst_res["backtest_14d"])
    print("4-week total:", round(fcst_res["total_4wk_forecast_orders"]), "CI95:", [round(fcst_res["total_4wk_ci95_lo"]), round(fcst_res["total_4wk_ci95_hi"])])
    print("Projected 4-wk CM status quo:", round(fcst_res["projected_4wk_cm_status_quo_inr"], 2))
    print("\nDone! Charts & tables saved.")


if __name__ == "__main__":
    main()
