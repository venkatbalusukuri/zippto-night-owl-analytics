# EXECUTIVE MEMO · ZIPPTO NIGHT OWL

**To:** Chief Financial Officer, Zippto  
**From:** Data Analytics Team  
**Date:** 24 December 2026  
**Subject:** Decision on Night Owl (00:00–04:00 IST) & Free-Delivery Subsidy — **Fix & Focus, Don't Shut Down**

---

### Decision

**Do NOT kill Night Owl outright. Instead: (1) immediately end the free-delivery subsidy (restore the ₹25 night fee), (2) keep night operations running in Bengaluru and Mumbai (8 stores), and (3) pause or consolidate Gurugram and Hyderabad from 4 → 2 night-enabled stores per city.**

Over 8 weeks since launch (28 Sep – 22 Nov 2026), Night Owl lost **₹6.32 lakh** (**−₹21.52/order** across 29,343 delivered orders), versus **+₹1.40 crore** (+₹97.17/order) during the day. However, **the loss is a fixed-cost density and subsidy problem — not a broken core product.** Reinstating the ₹25 fee and focusing on Bengaluru and Mumbai flips Night Owl from **−₹78.9k/week** to an estimated **+₹19.2k/week (+₹1.54 lakh per 8 weeks)** — a **+₹98.2k/week swing** (+₹7.85 lakh per 8 weeks), even before tightening `NIGHT15` promos.

---

### Three Pieces of Evidence

1. **Night orders are variable-margin positive; idle store capacity drives the loss — and 84% comes from two cities.**  
   Every delivered night order generates **+₹48.71** before fixed dark-store cost (net revenue ₹113.71 minus ₹58 rider and ₹7 packaging), rising to **+₹61.99** when customers pay the ₹25 fee. The fixed store cost (**₹2,300/store-night × 896 store-nights = ₹20.61 lakh**, or **₹70.23/order**) pushes total margin negative. **Gurugram (−₹50.65/order, 23.4 orders/store-night)** and **Hyderabad (−₹52.14/order, 22.6 orders/store-night)** generate **83.8% (₹5.29 lakh)** of the entire loss. By contrast, **Bengaluru (45.0 orders/store-night, −₹1.77/order)** and **Mumbai (40.1 orders/store-night, −₹9.41/order)** already exceed the **37.2 orders/store-night** breakeven required at a ₹25 delivery fee.

2. **The free-delivery experiment destroyed ₹2.63 lakh in variable margin — and its lift decayed to zero by Week 8.**  
   Across a cleanly randomized A/B test (21,098 treatment vs 20,902 control; SRM *p* = 0.339), free delivery lifted total 8-week night orders/user by **+14.85%** (0.7467 vs 0.6501, *p* = 1.7×10⁻¹⁰, +2,037 incremental orders). Yet:
   - **Severe novelty decay:** Lift plunged from **+36.6% in Week 1** to **+7.5% in Week 7** (*p* = 0.062) and **−0.03% in Week 8** (*p* = 0.994; slope −4.26 pp/week, *p* = 0.002).
   - **No meaningful customer acquisition or AOV lift:** Conversion moved just +0.35 pp (21.53% vs 21.18%, *p* = 0.377), and AOV was flat (+₹0.99, *p* = 0.707).
   - **Negative ROI:** Waiving ₹25 on 15,754 orders (**₹3.94 lakh** foregone) reduced variable CM/user by **−₹12.48 (−31.0%, *p* = 5.5×10⁻⁴⁸)** — costing **₹129.23 in lost margin per incremental order**.

3. **Growth's "night builds a daytime habit" hypothesis is not supported by the data.**  
   Night buyers show **no statistically significant daytime lift** across any method: naive post-launch difference (+0.002 day orders/user, *p* = 0.960), observational DiD (−0.053, *p* = 0.089), covariate-controlled OLS DiD (−0.033, *p* = 0.239), and the randomized ITT day-order DiD (**+0.039, *p* = 0.125**). Night Owl cannot be justified as a loss-leader for daytime growth. *(Separately, 4-week forecast under status quo projects 14,157 orders and another **−₹3.41 lakh** loss in weeks 17–20.)*

---

### Action Plan & Projected Impact (8-Week Run-Rate)

| Action | 8-Wk CM Impact vs Status Quo | Resulting 8-Wk Night CM |
|---|---:|---:|
| Status quo (16 stores, blended fee, `NIGHT15`) | — | **−₹6.32 L** (−₹21.52/order) |
| **1. End free delivery** (reinstate ₹25 fee across 16 stores) | +₹3.94 L *(upper bound; 0% vol loss)* | **−₹2.38 L** (−₹8.10/order) |
| **2. Focus on BLR + MUM (8 stores)** + restore ₹25 fee | +₹7.85 L *(+₹6.95 L conservative)* | **+₹1.54 L** (+₹8.08/order) |
| **3. Optional:** Gate/sunset `NIGHT15` (avg ₹59.82 disc., −₹32.91 CM/order) | Up to +₹0.45 L additional | **+₹1.99 L** (+₹24.9k/wk) |

---

### Key Risks & Mitigations

- **Demand drop when restoring ₹25 fee:** In our conservative lower bound (assuming *all* +14.85% lift disappears immediately, i.e., control run-rate of 39.5 orders/store-night in BLR+MUM), BLR+MUM still generates **+₹63.5k** over 8 weeks. *Mitigation:* A/B monitor Week 9–12 churn in BLR+MUM and test targeted free-delivery thresholds (e.g., orders ≥ ₹699) rather than blanket waivers.
- **SLA / catchment risk if consolidating GUR & HYD to 2 stores:** Halving night-enabled stores doubles orders/store-night (~45–47), making them near-breakeven — *only* if 15-min SLA holds (currently 80.0% on-time) and ≥80% of demand is retained. *Mitigation:* Run a 4-week consolidation pilot in one city before permanently exiting; monitor cancellations (currently higher at night) and late deliveries.
- **Unrecovered refund / spoilage risk:** Primary `cost_sheet.json` CM excludes refunds. Night refund rate is **2.72%** vs **1.81%** day (+0.91 pp). Deducting 22% goods margin on refunds trims night CM by ₹2.84/order (from −₹21.52 to −₹24.36); a worst-case 100% write-off trims it to −₹34.44/order. *Mitigation:* Audit night picking accuracy and top refunded SKUs.
- **External / seasonal shifts:** 8 weeks of history (Sep–Nov) does not capture holiday spikes or winter weather. Re-evaluate capacity monthly.
