# Zippto Night Owl: Are Late-Night Orders Making or Losing Money?

**Author:** Data Analytics Team · **Dataset:** `zippto_night_owl_v1.1` (340,249 raw order rows, 16 weeks: 3 Aug – 22 Nov 2026)  
**Deliverables:** [CFO Memo (1 page)](CFO_MEMO.md) · [PDF Report](Zippto_Night_Owl_Report.pdf) · [SQL Queries](../sql/02_12_questions.sql) · [Interactive Dashboard](../app/streamlit_app.py)

---

## Executive Summary

Zippto launched midnight-to-4 AM IST delivery ("Night Owl") across 4 cities (16 of 28 dark stores) on **28 September 2026**, simultaneously waiving the ₹25 night delivery fee for a random half of its 42,000 customers.

- **Bottom line:** Under current operations, Night Owl **lost ₹6.32 lakh (−₹21.52/order)** over its first 8 weeks (29,343 delivered orders), versus **+₹1.40 crore (+₹97.17/order)** from daytime orders.
- **Root cause:** Every night order earns positive variable contribution margin (**+₹48.71** blended; **+₹61.99** at full ₹25 delivery fee). Losses stem from **(a) under-utilized night store fixed costs** (₹2,300/store-night = ₹70.23/order average) — **83.8% of losses come from Gurugram and Hyderabad** — and **(b) the ₹25 free-delivery waiver** (₹3.94 lakh foregone).
- **Experiment verdict:** Free delivery lifted 8-week night orders/user by **+14.85%** (*p* = 1.66×10⁻¹⁰), but **novelty decayed to −0.03% by Week 8** (*p* = 0.994), conversion barely moved (+0.35 pp, *p* = 0.377), AOV was flat (+₹0.99, *p* = 0.707), and variable CM/user plunged **−₹12.48 (−31.0%)** — costing **₹129.23 per incremental order**.
- **Habit/halo verdict:** No evidence that night ordering lifts daytime orders (randomized ITT day-order DiD: +0.039 orders/user, *p* = 0.125; controlled OLS DiD: −0.033, *p* = 0.239).
- **Recommendation:** Restore the ₹25 night delivery fee, keep Bengaluru & Mumbai active (flips to **+₹1.54 lakh / 8 weeks**, or +₹63.5k conservative), and pause or consolidate Gurugram & Hyderabad (4 → 2 night stores/city).

---

## M1 · Data Quality Audit

All raw files were profiled before modeling (`src/clean_data.py`, reference SQL in `sql/01_clean_pipeline.sql`). Every planted issue and subtle cross-system trap is documented below:

| ID | Issue | Rows Before | Rows Affected | Rows After | Fix Applied & Key Discovery |
|---|---|---:|---:|---:|---|
| **DQ-01** | **Duplicate order rows** (exact + cross-system/alias) | 340,249 | **3,702** *(3,685 non-test + 17 test)* | 336,547 | Deduplicated by `order_id` preferring `app` (IST). **Critical finding:** Only **1,133** were exact full-row duplicates; **2,569** were semantic duplicates whose only differences were city spelling and/or UTC vs IST format. All economic & operational fields verified 100% identical within every duplicate group. |
| **DQ-02** | **Mixed UTC & IST timestamps** (`legacy_pos` vs `app`) | 340,249 | **102,224** raw UTC rows | 0 unconverted | Exact 1:1 match: all 102,224 `legacy_pos` rows end in `'Z'` (ISO UTC); all 238,025 `app` rows are IST (`YYYY-MM-DD HH:MM:SS`). Converted UTC → `Asia/Kolkata` (+05:30). **Impact:** Without conversion, **8,835** actual post-launch night orders look like day orders, **3,329** post-launch day orders look like night orders, and **3,438** pre-launch day orders look like night orders (**15,602 misclassified delivered orders!**). |
| **DQ-03** | **Inconsistent city spellings & whitespace** | 340,249 | **102,359** non-canonical rows | 0 unmapped | Trimmed whitespace (`'bengaluru '`, `'hyderabad '`) and mapped **13 raw variants** → 4 canonical cities (`Bengaluru`, `Mumbai`, `Gurugram`, `Hyderabad`). Verified 0 mismatches against `stores.csv`, `riders.csv`, and non-test `customers.csv`. |
| **DQ-04** | **Internal QA / test orders** (`is_test = True`) | 336,547 | **900** unique *(917 raw rows)* | 335,647 | Removed all `is_test = True` rows (all `customer_id = 'C_TEST_QA'`, `order_id` prefix `'T'`, synthetic GMV = **₹1.00**). Eliminated **100% of the 171 anomalous `discount > gmv` rows** (₹75 promo applied to ₹1 test orders). |
| **DQ-05** | **Refunds as separate negative rows** (`status = 'REFUNDED'`) | 335,647 | **10,005** unique | 325,642 | Every refund row (`Oxxxxxx-R`, negative GMV) matched 100% to a parent `DELIVERED` order with a **fixed +6 hour timestamp lag**. Left-joined `refund_gmv` onto parent order so evening day refunds (18:00–22:00 IST) are **not** misattributed to the 00:00–04:00 IST night window! |
| **DQ-06** | **Cancelled orders** (`status = 'CANCELLED'`) | 325,642 | **8,661** unique | **316,981** | Excluded from delivered KPIs & unit economics (retained in `orders_all_clean` for cancellation diagnostics). |

> **Why UTC→IST is visibly proven:** After converting UTC to IST, hours `04:00–05:59 IST` drop to literally **0 delivered orders** (stores close 4 AM–6 AM). Naive mixing puts 4,300+ phantom orders inside that closed window.

![Impact of UTC to IST fix on hourly demand curve](../outputs/charts/07_utc_fix_hourly_impact.png)

**Referential integrity & DuckDB detail:** Zero orphan `store_id`, `rider_id`, `customer_id`, or `experiment_group` joins on non-test rows. When loading `raw_orders` into DuckDB, we forced `types={'created_at': 'VARCHAR'}` because `read_csv_auto` otherwise implicitly casts `'Z'` timestamps into the host OS timezone, erasing the literal `'Z'` flag needed for SQL auditability.

---

## M2 · Unit Economics & Margin Buildup

**Exact formula (`cost_sheet.json`):**
$$\text{Net Revenue} = 0.22 \times (\text{GMV} - \text{Discount}) + \text{Delivery Fee}$$
$$\text{Contribution Margin} = \text{Net Revenue} - \text{Rider Cost} - ₹7\text{ Packaging} - \text{Allocated Night Store Cost}$$

Night store fixed cost = **₹2,300/store-night** across **16 night-enabled stores × 56 nights (28 Sep – 22 Nov 2026) = 896 store-nights = ₹20,60,800**. *(Zero-order store-nights = **0**; min 10, median 31, max 66 orders/store-night. Note: refund rows carry a +6h lag into 23 Nov, but zero delivered orders occur on 23 Nov — a subtle boundary trap.)*

### Night Order Waterfall (Since Launch, 29,343 Delivered Orders)

![Night Owl Unit Economics Waterfall](../outputs/charts/02_night_waterfall.png)

### Margin Buildup by Hour Band (IST, Since Launch)

| Hour Band (IST) | Orders | Share | Avg GMV | Avg Disc. | Deliv. Fee | Net Rev | Rider | Pkg | Night Store | **CM / Order** | Total CM (₹) | On-Time % | Refund % |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| **Night (00–04)** | 29,343 | 16.9% | ₹475.08 | ₹10.84 | ₹11.58 | ₹113.71 | ₹58.00 | ₹7.00 | ₹70.23 | **−₹21.52** | **−₹6,31,513** | 80.3% | 2.72% |
| Morning (06–12) | 30,545 | 17.6% | ₹573.51 | ₹11.63 | ₹15.00 | ₹138.61 | ₹34.00 | ₹7.00 | ₹0.00 | **+₹97.61** | +₹29,81,613 | 66.5% | 1.88% |
| Afternoon (12–17) | 39,435 | 22.7% | ₹579.37 | ₹11.73 | ₹15.00 | ₹139.88 | ₹34.00 | ₹7.00 | ₹0.00 | **+₹98.88** | +₹38,99,385 | 67.1% | 1.80% |
| Evening Peak (17–22) | 59,747 | 34.4% | ₹573.48 | ₹11.77 | ₹15.00 | ₹138.58 | ₹34.00 | ₹7.00 | ₹0.00 | **+₹97.58** | +₹58,29,943 | 66.1% | 1.77% |
| Late Evening (22–24) | 14,656 | 8.4% | ₹575.48 | ₹11.74 | ₹15.00 | ₹139.02 | ₹42.00 | ₹7.00 | ₹0.00 | **+₹90.02** | +₹13,19,373 | 67.3% | 1.85% |

*Note: Hours 04:00–06:00 IST have zero delivered orders (dark stores closed).*

![Contribution Margin by Hour Band and City](../outputs/charts/01_unit_economics_margin.png)

### City-Level Night Economics & Breakeven Density

| City | Night Orders | Orders / Store-Night | Var. CM *(excl. store)* | Store Cost / Order | **CM / Order** | Total Night CM (₹) | Breakeven *(blended fee)* | Breakeven *(₹25 fee)* | **8-Wk CM if ₹25 fee** |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| **Bengaluru** | 10,070 | **45.0** | ₹49.39 | ₹51.16 | **−₹1.77** | −₹17,816 | 46.6 | **37.2** | **+₹1,15,659** |
| **Mumbai** | 8,973 | **40.1** | ₹48.01 | ₹57.42 | **−₹9.41** | −₹84,422 | 47.9 | **37.1** | **+₹38,228** |
| **Gurugram** | 5,239 | 23.4 | ₹47.68 | ₹98.34 | **−₹50.65** | −₹2,65,380 | 48.2 | 37.7 | −₹1,94,030 |
| **Hyderabad** | 5,061 | 22.6 | ₹49.65 | ₹101.80 | **−₹52.14** | −₹2,63,896 | 46.3 | 36.3 | −₹1,97,521 |

![Actual vs Breakeven Orders per Store-Night](../outputs/charts/03_city_breakeven.png)

### Refund-Adjusted Margin Sensitivity & Promo Drag

| Margin Basis | Night CM / Order | Night Total CM (₹) | Day CM / Order | Day Total CM (₹) |
|---|---:|---:|---:|---:|
| **Primary (`cost_sheet.json`)** | **−₹21.52** | −₹6,31,513 | **+₹97.17** | +₹1,40,30,314 |
| Minus lost 22% goods margin on refunds | −₹24.36 | −₹7,14,893 | +₹94.88 | +₹1,36,99,482 |
| Conservative: minus 100% refund write-off | −₹34.44 | −₹10,10,512 | +₹86.76 | +₹1,25,26,531 |

**Promo drag (`NIGHT15`):** 5,317 night orders (18.1%) used `NIGHT15` (avg discount **₹59.82**) and earned **−₹32.91/order** CM (total −₹1.75 lakh), versus **−₹19.00/order** on non-promo night orders.

---

## M3 · The 12 Business Questions (Answer Table)

All answers verified directly via DuckDB SQL in [`sql/02_12_questions.sql`](../sql/02_12_questions.sql) (Night = 00:00–04:00 IST; Since launch = ≥ 2026-09-28 00:00 IST; cleaned delivered orders).

| # | Question | Answer | SQL Query Reference |
|---|---|---|---|
| **1** | Delivered orders after cleaning (all 16 weeks) | **316,981** | `sql/02_12_questions.sql#Q1` |
| **2** | Net GMV (GMV − refunds) by city since launch, ranked | **#1 Bengaluru:** ₹32,123,771.74 · **#2 Mumbai:** ₹29,164,027.49 · **#3 Gurugram:** ₹17,017,372.66 · **#4 Hyderabad:** ₹16,815,852.52 | `sql/02_12_questions.sql#Q2` |
| **3** | Share of orders since launch that are night orders (%) | **16.89%** (29,343 / 173,726) | `sql/02_12_questions.sql#Q3` |
| **4** | Average order value (GMV), night vs day since launch | **Night: ₹475.08** · **Day: ₹575.30** | `sql/02_12_questions.sql#Q4` |
| **5** | On-time % (≤ promised min), night vs day since launch | **Night: 80.31%** (15 min SLA) · **Day: 66.58%** (10 min SLA) | `sql/02_12_questions.sql#Q5` |
| **6** | Contribution margin per order, night vs day since launch | **Night: −₹21.52** · **Day: +₹97.17** *(incl. ₹2,300/store-night across 896 store-nights)* | `sql/02_12_questions.sql#Q6` |
| **7** | City with most negative contribution margin per night order | **Hyderabad (−₹52.14/order)** *(Gurugram close #2 at −₹50.65/order)* | `sql/02_12_questions.sql#Q7` |
| **8** | Night repeat rate (≥2 night orders among night buyers) | **85.72%** (7,687 / 8,968 night customers) | `sql/02_12_questions.sql#Q8` |
| **9** | Refund rate (refunded GMV as % of GMV), night vs day | **Night: 2.72%** · **Day: 1.81%** | `sql/02_12_questions.sql#Q9` |
| **10** | Duplicate order rows removed | **3,702 total** *(3,685 non-test + 17 test; 1,133 exact + 2,569 cross-system/alias)* | `sql/02_12_questions.sql#Q10` |
| **11** | Raw rows with timestamps stamped in UTC | **102,224** *(100% `source_system = 'legacy_pos'`, trailing `'Z'`)* | `sql/02_12_questions.sql#Q11` |
| **12** | Experiment: night orders/assigned user (free vs control) & % lift | **Free delivery: 0.7467** · **Control: 0.6501** · **Lift: +14.85%** | `sql/02_12_questions.sql#Q12` |

---

## M4 · Experiment Readout: Free Delivery vs Control

### 1. Randomization, SRM & Fidelity Checks
- **Sample Ratio Mismatch (SRM):** 21,098 (`free_delivery`) vs 20,902 (`control`) — χ² = 0.915, ***p* = 0.339** → **Pass**.
- **Pre-launch covariate balance:** City distribution χ² ***p* = 0.492**; pre-launch orders/user (Weeks 1–8) Welch ***p* = 0.826**; pre-launch GMV/user Welch ***p* = 0.534** → **Pass**. Signup tenure differed slightly by **−2.95 days** (253.6 vs 256.6 days, −1.15%, *p* = 0.0088) — negligible practically (likely chance at *N* = 42,000), and controlled for in our OLS DiD robustness check.
- **Treatment fidelity:** 100% of `free_delivery` night orders charged **₹0** (15,754 orders); 100% of `control` night orders charged **₹25** (13,589 orders). Both arms charged **₹15** on day orders.

### 2. Primary & Secondary Metrics (ITT over all 42,000 Assigned Users + Conditional)

| Metric | Free Delivery | Control | Diff | Rel. Lift | 95% CI (Diff) | *p*-value |
|---|---:|---:|---:|---:|---:|---:|
| **Night orders / user (ITT)** | 0.7467 | 0.6501 | +0.0966 | **+14.85%** | [+0.067, +0.126] | **1.66×10⁻¹⁰** |
| **Night conversion rate (≥1 order)** | 21.53% | 21.18% | +0.35 pp | +1.67% | [−0.43, +1.14] pp | 0.377 *(NS)* |
| **Night AOV (GMV, conditional)** | ₹475.54 | ₹474.54 | +₹0.99 | +0.21% | [−₹4.19, +₹6.18] | 0.707 *(NS)* |
| **Night var. CM / user *(excl. store)*** | ₹27.82 | ₹40.30 | **−₹12.48** | **−30.96%** | [−₹14.16, −₹10.80] | **5.50×10⁻⁴⁸** |
| **Total CM / user *(Day + Night)*** | ₹311.97 | ₹326.13 | **−₹14.16** | **−4.34%** | [−₹20.39, −₹7.93] | **8.43×10⁻⁶** |
| **Day orders / user DiD *(Post − Pre)*** | — | — | +0.039 | — | [−0.011, +0.089] | 0.125 *(NS)* |

**Economics of the subsidy:** Waiving ₹25 on 15,754 orders cost **₹3,93,850** in foregone fees to generate **~2,037 incremental night orders**, yielding **−₹2,63,248 net variable margin impact** (**−₹129.23 per incremental order**).

### 3. Novelty Effect Decay (Post-Launch Weeks 1–8)

Linear regression of weekly lift on week number: **slope = −4.26 pp/week (*p* = 0.0022)**. Early average (W1–W4) = **+22.6%** vs Late average (W5–W8) = **+7.5%**.

| Post-Launch Week | Dataset Wk | Free Orders | Control Orders | Lift (%) | 95% CI (%) | *p*-value |
|---|---:|---:|---:|---:|---:|---:|
| **W1** | 9 | 2,287 | 1,659 | **+36.57%** | [+28.0%, +45.1%] | 5.61×10⁻¹⁷ |
| **W2** | 10 | 2,117 | 1,649 | **+27.19%** | [+18.9%, +35.5%] | 1.31×10⁻¹⁰ |
| **W3** | 11 | 2,012 | 1,779 | **+12.05%** | [+4.3%, +19.8%] | 0.0023 |
| **W4** | 12 | 1,908 | 1,652 | **+14.42%** | [+6.5%, +22.4%] | 0.0004 |
| **W5** | 13 | 1,863 | 1,675 | **+10.19%** | [+2.3%, +18.1%] | 0.0112 |
| **W6** | 14 | 1,934 | 1,703 | **+12.51%** | [+4.7%, +20.3%] | 0.0017 |
| **W7** | 15 | 1,856 | 1,711 | **+7.47%** | [−0.4%, +15.3%] | 0.062 *(NS)* |
| **W8** | 16 | 1,777 | 1,761 | **−0.03%** | [−7.5%, +7.4%] | **0.994 *(NS)*** |

![Experiment Novelty Effect and Heterogeneity by City](../outputs/charts/04_experiment_novelty_city.png)

### 4. Could the Experiment Result Be Wrong? (Critical Caveats)
1. **Novelty vs equilibrium elasticity:** Even though lift fell to 0% in W8, the 95% CI is [−7.5%, +7.4%] — we cannot rule out a modest steady-state lift of ~3–5%, though at −₹129/incremental order it would still destroy value.
2. **SUTVA / household spillovers:** Users in the same household or office might sit in opposite arms, slightly biasing effect estimates downward.
3. **Zero-inflated skew & Mann-Whitney check:** Night orders/user is heavily right-skewed (79% zeros). We verified significance non-parametrically with Mann-Whitney U (*p* < 10⁻⁴), confirming the overall lift wasn't driven by a handful of outliers.

---

## Bonus Analyses

### Bonus 1: Do Night Users Order More During the Day Too? (Habit vs Selection)

![Bonus Halo Effect: Selection vs Causal](../outputs/charts/05_bonus_halo_effect.png)

| Estimator | Diff (Day Orders / User) | *p*-value | Interpretation |
|---|---:|---:|---|
| Observational naive (post-launch) | +0.0018 | 0.960 | Flat — night adopters order ~3.44 day orders, same as non-adopters |
| Pre-launch selection diff (Weeks 1–8) | +0.0548 | 0.130 | Slight insignificant baseline difference |
| Observational DiD (Post − Pre) | −0.0530 | 0.089 | Slightly negative (mean reversion / noise) |
| Controlled OLS DiD *(city, tenure, pre-orders)* | −0.0332 | 0.239 | Null (95% CI: [−0.088, +0.022]) |
| **Causal Randomized ITT Day DiD** | **+0.0392** | **0.125** | **Null — no proven daytime habit spillover** |

### Bonus 2: 4-Week Night Demand Forecast (23 Nov – 20 Dec 2026)

Four models were backtested on a 14-day holdout (days 43–56 of post-launch history):

| Model | Holdout MAE | Holdout RMSE | Holdout MAPE | Selected |
|---|---:|---:|---:|:---:|
| Seasonal Naive (7-day) | 19.36 | 27.33 | 3.91% | |
| Holt-Winters (Additive) | 23.60 | 26.70 | 4.61% | |
| **Holt-Winters (Damped Trend + DOW)** | **15.49** | **20.27** | **3.12%** | ✅ |
| OLS Trend + Day-of-Week | 23.60 | 26.70 | 4.61% | |

- **Projected 4-week total (Weeks 17–20):** **14,157 orders** (95% PI: **12,756 – 15,558**; avg ~506 orders/day).
- **Projected status-quo 4-week loss:** **−₹3.41 lakh** (if 16 stores, blended fee, and `NIGHT15` continue unchanged).

![4-Week Night Demand Forecast](../outputs/charts/06_bonus_forecast.png)

### Bonus 3: Interactive "Ask the Data" Chat
Implemented inside `app/streamlit_app.py` (Tab 7). Users ask plain-English questions (e.g., *"Which store has the worst night margin?"*, *"Show night refund rate by city"*), which deterministically translate into audited DuckDB SQL executed live against `orders_clean`, returning the answer, exact SQL, and interactive dataframe with zero API-key dependency.

---

## M7 · AI Judgment: Where AI Helped, How We Checked It & Where It Was Wrong

| Area | Specific Example |
|---|---|
| **Where AI helped** | Accelerated scaffolding of the DuckDB SQL cleaning pipeline, multi-tab Streamlit dashboard, Plotly visuals, statistical hypothesis testing suite (SRM, Welch t-tests, HC3 OLS DiD, Holt-Winters backtest), and polished executive report formatting. |
| **How we checked it** | Every single metric was cross-verified by running **independent SQL queries in DuckDB** against Python/pandas aggregations; every assertion in `src/clean_data.py` validated referential integrity, exact economic identity within all 3,702 duplicate groups, zero `discount > gmv` post-cleaning, and treatment fee fidelity (`₹0` vs `₹25`). Every chart was visually inspected as a PNG image. |
| **Real places AI/automation went wrong (and got caught!)** | **1. Waterfall chart sign inversion:** In our first render of `02_night_waterfall.png`, the final `= Contribution Margin (−₹21.52)` bar rendered *above* zero (`+21.52`) because the code set `bottom = 0.0` with `height = abs(v)`. Caught by visual inspection and fixed to `bottom = min(0.0, v)`.<br>**2. Implicit DuckDB timezone cast:** `read_csv_auto` silently parsed `'Z'` timestamps in `orders.csv` as `TIMESTAMPTZ` in the host OS timezone (`+05:30`), wiping out the literal trailing `'Z'` needed to verify Q11 in SQL. Caught via `DESCRIBE raw_orders` and fixed with `types={'created_at': 'VARCHAR'}`.<br>**3. Refund-row timestamp lag & boundary trap:** Naive filtering of `REFUNDED` rows by `created_at_ist` shifts evening day refunds (18:00–22:00 IST) into the 00:00–04:00 night window *and* pushes refund timestamps onto `23 Nov 2026` (creating 16 phantom zero-order store-nights if unchecked!). Caught via lag profiling (`lag_hours == 6.0` exact) and fixed by joining refunds to their parent delivered order. |

---

## Reproducibility

```bash
pip install -r requirements.txt
python src/clean_data.py        # Builds parquet, DuckDB, and M1 audit tables
python src/analyze.py           # Runs all 12 SQL Qs, M2, M4, Bonus, and charts
python src/generate_report_pdf.py  # Generates reports/Zippto_Night_Owl_Report.pdf
streamlit run app/streamlit_app.py # Launches interactive M5 dashboard + Ask the Data
```
