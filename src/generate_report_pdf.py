"""
Generates a polished, executive-ready PDF report:
  reports/Zippto_Night_Owl_Report.pdf

Structure:
  - Page 1: Standalone 1-Page CFO Memo (M6) — Decision, 3 Evidence Pillars, Impact Table, Risks
  - Page 2: M1 Data Quality Audit & UTC->IST Fix Visual
  - Page 3: M2 Unit Economics Waterfall, Hour Band & City Breakeven
  - Page 4: M3 All 12 Business Questions Answer Table
  - Page 5: M4 Experiment Readout, Novelty Decay & Heterogeneity
  - Page 6: Bonus Analyses (Halo Effect & 4-Week Forecast) + M7 AI Judgment
"""

from __future__ import annotations

import json
from pathlib import Path
import pandas as pd

from reportlab.lib import colors
from reportlab.lib.enums import TA_LEFT, TA_CENTER, TA_RIGHT
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
from reportlab.lib.units import cm, mm
from reportlab.platypus import (
    SimpleDocTemplate, Paragraph, Spacer, Table, TableStyle, Image, PageBreak, HRFlowable
)

ROOT = Path(__file__).resolve().parents[1]
OUT_PDF = ROOT / "reports" / "Zippto_Night_Owl_Report.pdf"
CHARTS = ROOT / "outputs" / "charts"
TABLES = ROOT / "outputs" / "tables"

NAVY = colors.HexColor("#0F2942")
TEAL = colors.HexColor("#0D9488")
CORAL = colors.HexColor("#E11D48")
SLATE = colors.HexColor("#475569")
LIGHT_BG = colors.HexColor("#F1F5F9")
ALT_ROW = colors.HexColor("#F8FAFC")
BORDER = colors.HexColor("#CBD5E1")
ACCENT_BG = colors.HexColor("#EFF6FF")


def add_page_number(canvas, doc):
    canvas.saveState()
    canvas.setFont("Helvetica", 8)
    canvas.setFillColor(SLATE)
    canvas.drawString(1.5 * cm, 0.9 * cm, "Zippto Night Owl Analytics · Data Analyst (Gen AI) Submission")
    canvas.drawRightString(A4[0] - 1.5 * cm, 0.9 * cm, f"Page {doc.page}")
    canvas.restoreState()


def build_styles():
    base = getSampleStyleSheet()
    return {
        "banner_title": ParagraphStyle("BT", parent=base["Heading1"], fontSize=18, textColor=colors.white, leading=22, spaceAfter=2, fontName="Helvetica-Bold"),
        "banner_sub": ParagraphStyle("BS", parent=base["Normal"], fontSize=9.5, textColor=colors.HexColor("#CBD5E1"), leading=12),
        "h1": ParagraphStyle("H1", parent=base["Heading1"], fontSize=14, textColor=NAVY, spaceBefore=4, spaceAfter=6, fontName="Helvetica-Bold"),
        "h2": ParagraphStyle("H2", parent=base["Heading2"], fontSize=10.5, textColor=NAVY, spaceBefore=8, spaceAfter=3, fontName="Helvetica-Bold"),
        "body": ParagraphStyle("Body", parent=base["Normal"], fontSize=8.8, textColor=colors.HexColor("#1E293B"), leading=12.4, spaceAfter=4),
        "body_sm": ParagraphStyle("BodySm", parent=base["Normal"], fontSize=7.9, textColor=colors.HexColor("#1E293B"), leading=10.6, spaceAfter=2),
        "callout": ParagraphStyle("Callout", parent=base["Normal"], fontSize=9.3, textColor=NAVY, leading=13, fontName="Helvetica-Bold"),
        "meta": ParagraphStyle("Meta", parent=base["Normal"], fontSize=8.4, textColor=SLATE, leading=11.5),
        "kpi_val": ParagraphStyle("KV", parent=base["Normal"], fontSize=13, textColor=NAVY, alignment=TA_CENTER, fontName="Helvetica-Bold", leading=15),
        "kpi_lbl": ParagraphStyle("KL", parent=base["Normal"], fontSize=7.2, textColor=SLATE, alignment=TA_CENTER, leading=9),
        "tbl_hdr": ParagraphStyle("TH", parent=base["Normal"], fontSize=7.4, textColor=colors.white, fontName="Helvetica-Bold", leading=9.2),
        "tbl_cell": ParagraphStyle("TC", parent=base["Normal"], fontSize=7.2, textColor=colors.HexColor("#1E293B"), leading=9.4),
    }


def styled_table(data, col_widths, st, header_bg=NAVY):
    rows = []
    for r_idx, row in enumerate(data):
        style = st["tbl_hdr"] if r_idx == 0 else st["tbl_cell"]
        rows.append([Paragraph(str(c), style) for c in row])
    t = Table(rows, colWidths=col_widths, repeatRows=1)
    t.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (-1, 0), header_bg),
        ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
        ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, ALT_ROW]),
        ("GRID", (0, 0), (-1, -1), 0.35, BORDER),
        ("VALIGN", (0, 0), (-1, -1), "TOP"),
        ("TOPPADDING", (0, 0), (-1, -1), 4),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 4),
        ("LEFTPADDING", (0, 0), (-1, -1), 5),
        ("RIGHTPADDING", (0, 0), (-1, -1), 5),
    ]))
    return t


def fit_image(path: Path, max_w: float, max_h: float) -> Image:
    img = Image(str(path))
    ratio = img.imageWidth / img.imageHeight
    w = max_w
    h = w / ratio
    if h > max_h:
        h = max_h
        w = h * ratio
    img.drawWidth = w
    img.drawHeight = h
    img.hAlign = "CENTER"
    return img


def main():
    st = build_styles()
    doc = SimpleDocTemplate(
        str(OUT_PDF),
        pagesize=A4,
        leftMargin=1.5 * cm,
        rightMargin=1.5 * cm,
        topMargin=1.2 * cm,
        bottomMargin=1.4 * cm,
        title="Zippto Night Owl Analytics Report",
        author="Data Analytics Team",
    )
    W = A4[0] - 3.0 * cm  # 18.0 cm usable width
    story = []

    # ================== PAGE 1: 1-PAGE CFO MEMO (M6) ==================
    banner = Table(
        [[Paragraph("ZIPPTO NIGHT OWL · EXECUTIVE CFO MEMO", st["banner_title"])],
         [Paragraph("Late-Night Delivery Economics & Free-Delivery Experiment Readout · 24 December 2026", st["banner_sub"])]],
        colWidths=[W],
    )
    banner.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (-1, -1), NAVY),
        ("TOPPADDING", (0, 0), (-1, 0), 12),
        ("BOTTOMPADDING", (0, 1), (-1, 1), 10),
        ("LEFTPADDING", (0, 0), (-1, -1), 14),
        ("RIGHTPADDING", (0, 0), (-1, -1), 14),
    ]))
    story.append(banner)
    story.append(Spacer(1, 0.25 * cm))

    story.append(Paragraph(
        "<b>TO:</b> Chief Financial Officer, Zippto &nbsp;&nbsp;|&nbsp;&nbsp; <b>FROM:</b> Data Analytics Team &nbsp;&nbsp;|&nbsp;&nbsp; "
        "<b>PERIOD:</b> 28 Sep – 22 Nov 2026 (8 post-launch weeks; 29,343 night orders)",
        st["meta"]
    ))
    story.append(Spacer(1, 0.2 * cm))

    # Decision box
    dec_box = Table(
        [[Paragraph(
            "RECOMMENDED DECISION: FIX &amp; FOCUS — DO NOT SHUT DOWN<br/>"
            "<font size='8.8' color='#1E293B' name='Helvetica'>"
            "1) Immediately end the permanent free-delivery subsidy (restore the Rs 25 night fee). "
            "2) Keep Bengaluru &amp; Mumbai active (8 night stores). "
            "3) Pause or consolidate Gurugram &amp; Hyderabad from 4 to 2 night-enabled stores per city. "
            "Expected swing: from <b>-Rs 78.9k/week</b> to <b>+Rs 19.2k/week (+Rs 1.54L / 8 wks)</b> — "
            "a <b>+Rs 98.2k/week turnaround</b> before sunsetting NIGHT15 promos.</font>",
            st["callout"]
        )]],
        colWidths=[W],
    )
    dec_box.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (-1, -1), ACCENT_BG),
        ("LINEBEFORE", (0, 0), (0, -1), 4, TEAL),
        ("BOX", (0, 0), (-1, -1), 0.5, BORDER),
        ("TOPPADDING", (0, 0), (-1, -1), 8),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 8),
        ("LEFTPADDING", (0, 0), (-1, -1), 10),
        ("RIGHTPADDING", (0, 0), (-1, -1), 10),
    ]))
    story.append(dec_box)
    story.append(Spacer(1, 0.25 * cm))

    # KPI strip
    kpis = [
        ("29,343", "Night Orders (16.9% share)"),
        ("-Rs 21.52", "Night CM / Order (-Rs 6.32L)"),
        ("+Rs 48.71", "Var. CM excl. Store Cost"),
        ("+14.85%", "Exp. Lift (W8: -0.03%!)"),
        ("83.8%", "Loss in GUR + HYD"),
    ]
    kpi_tbl = Table(
        [[Paragraph(v, st["kpi_val"]) for v, _ in kpis],
         [Paragraph(l, st["kpi_lbl"]) for _, l in kpis]],
        colWidths=[W / 5.0] * 5,
    )
    kpi_tbl.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (-1, -1), LIGHT_BG),
        ("GRID", (0, 0), (-1, -1), 0.5, BORDER),
        ("TOPPADDING", (0, 0), (-1, 0), 7),
        ("BOTTOMPADDING", (0, 0), (-1, 0), 1),
        ("TOPPADDING", (0, 1), (-1, 1), 1),
        ("BOTTOMPADDING", (0, 1), (-1, 1), 6),
    ]))
    story.append(kpi_tbl)
    story.append(Spacer(1, 0.25 * cm))

    story.append(Paragraph("Three Pieces of Evidence", st["h2"]))
    ev1 = (
        "<b>1. Core night orders are variable-margin positive; fixed-cost under-utilization in 2 cities drives the loss.</b> "
        "Each delivered night order yields <b>+Rs 48.71</b> before dark-store cost (net revenue Rs 113.71 minus Rs 58 rider and Rs 7 packaging), "
        "rising to <b>+Rs 61.99</b> at the full Rs 25 delivery fee. Fixed store cost (Rs 2,300/store-night x 896 store-nights = <b>Rs 20.61L</b>, or Rs 70.23/order) "
        "creates the headline loss. <b>Hyderabad (-Rs 52.14/order, 22.6 orders/store-night)</b> and <b>Gurugram (-Rs 50.65/order, 23.4)</b> produce "
        "<b>83.8% (Rs 5.29L)</b> of total losses. <b>Bengaluru (45.0 orders/store-night)</b> and <b>Mumbai (40.1)</b> already beat the 37.2 orders/store-night "
        "breakeven at a Rs 25 fee."
    )
    ev2 = (
        "<b>2. The free-delivery test destroyed Rs 2.63L in variable margin — and lift evaporated by Week 8.</b> "
        "In a clean 50/50 split (21,098 vs 20,902 users; SRM p = 0.339, pre-order balance p = 0.826), waiving the Rs 25 fee raised 8-week night orders/user by "
        "<b>+14.85%</b> (0.7467 vs 0.6501, p = 1.7e-10; +2,037 incremental orders). Yet lift suffered steep <b>novelty decay</b>: from <b>+36.6% in Week 1</b> to "
        "<b>+7.5% in Week 7 (p = 0.062)</b> and <b>-0.03% in Week 8 (p = 0.994; slope -4.26 pp/wk, p = 0.002)</b>. Conversion barely moved (+0.35 pp, p = 0.377) and AOV was flat (+Rs 0.99, p = 0.707). "
        "Waiving Rs 3.94L in fees reduced variable CM/user by <b>-Rs 12.48 (-31.0%, p = 5.5e-48)</b> — costing <b>Rs 129.23 per incremental order</b>."
    )
    ev3 = (
        "<b>3. Night ordering does NOT build a daytime habit.</b> "
        "Growth's halo hypothesis fails across every test: naive post-launch day-order difference (+0.002, p = 0.960), observational DiD (-0.053, p = 0.089), "
        "controlled OLS DiD (-0.033, p = 0.239), and the randomized ITT day-order DiD (<b>+0.039, p = 0.125</b>). "
        "Keeping status quo is projected to generate 14,157 orders and another <b>-Rs 3.41L loss</b> over the next 4 weeks."
    )
    story.append(Paragraph(ev1, st["body"]))
    story.append(Paragraph(ev2, st["body"]))
    story.append(Paragraph(ev3, st["body"]))

    story.append(Paragraph("8-Week Action Scenarios vs. Status Quo", st["h2"]))
    scen_data = [
        ["Scenario", "Active Stores", "Fee / Promo Policy", "8-Wk CM (Rs)", "CM / Order", "Weekly Run-Rate"],
        ["Status Quo (Actual W9–16)", "16 (4 cities)", "Blended fee + NIGHT15", "-Rs 6,31,513", "-Rs 21.52", "-Rs 78,939 / wk"],
        ["1. End Free Delivery Only", "16 (4 cities)", "Rs 25 fee (0% vol loss)", "-Rs 2,37,663", "-Rs 8.10", "-Rs 29,708 / wk"],
        ["2. Recommended: BLR + MUM", "8 (2 cities)", "Rs 25 fee (100% retained)", "+Rs 1,53,888", "+Rs 8.08", "+Rs 19,236 / wk"],
        ["2b. Conservative BLR + MUM", "8 (2 cities)", "Control run-rate (39.5/sn)", "+Rs 63,505", "+Rs 3.60", "+Rs 7,938 / wk"],
        ["3. BLR + MUM + No NIGHT15", "8 (2 cities)", "Rs 25 fee, no promo", "+Rs 1,98,948", "+Rs 10.45", "+Rs 24,868 / wk"],
    ]
    story.append(styled_table(scen_data, [4.6 * cm, 2.3 * cm, 3.8 * cm, 2.4 * cm, 2.1 * cm, 2.8 * cm], st))
    story.append(Spacer(1, 0.2 * cm))

    story.append(Paragraph("Key Risks &amp; Mitigations", st["h2"]))
    risks = [
        "<b>Volume drop after restoring Rs 25 fee:</b> Even under the conservative control run-rate (100% of experiment lift gone), BLR+MUM stays profitable (+Rs 63.5k/8 wks). Track W17–20 retention closely; test free-delivery threshold at Rs 699+ instead of blanket waivers.",
        "<b>SLA risk in GUR/HYD consolidation:</b> Halving from 4 to 2 stores/city raises load to ~45–47 orders/store-night — profitable only if >=80% demand stays and 15-min SLA holds (now 80.0% on-time). Pilot in 1 city before permanent exit.",
        "<b>Unrecovered refund exposure:</b> Night refund rate (2.72%) exceeds day (1.81%). Subtracting 22% goods margin on refunds shifts night CM from -Rs 21.52 to -Rs 24.36/order (worst-case 100% write-off: -Rs 34.44). Audit top refunded SKUs.",
        "<b>Short 8-week observation window:</b> Sep–Nov data excludes peak winter/holiday demand and potential competitor moves. Review night store economics monthly.",
    ]
    for r in risks:
        story.append(Paragraph(f"• {r}", st["body_sm"]))

    story.append(PageBreak())

    # ================== PAGE 2: M1 DATA QUALITY ==================
    story.append(Paragraph("M1 · Data Quality Audit (340,249 Raw → 316,981 Delivered)", st["h1"]))
    story.append(Paragraph(
        "Every raw file was profiled and cleaned reproducibly via <b>src/clean_data.py</b> and verified in DuckDB (<b>sql/01_clean_pipeline.sql</b>). "
        "Below is the full issue log with exact row counts before and after fixing.",
        st["body"]
    ))
    audit_df = pd.read_csv(TABLES / "m1_data_quality_audit.csv")
    a_data = [["ID", "Issue", "Before", "Affected", "After", "Fix & Business Impact"]]
    for r in audit_df.itertuples():
        a_data.append([r.issue_id, r.issue, f"{int(r.rows_before):,}", f"{int(r.rows_affected):,}", f"{int(r.rows_after):,}", str(r.fix_applied).replace("₹", "Rs ")])
    story.append(styled_table(a_data, [1.2 * cm, 3.0 * cm, 1.5 * cm, 1.5 * cm, 1.5 * cm, 9.3 * cm], st))
    story.append(Spacer(1, 0.18 * cm))
    story.append(fit_image(CHARTS / "07_utc_fix_hourly_impact.png", W, 5.4 * cm))
    story.append(Paragraph(
        "<b>Visual Proof of UTC→IST Fix:</b> After converting 102,224 <i>legacy_pos</i> UTC rows to Asia/Kolkata (+05:30), hours 04:00–05:59 IST drop to "
        "literally <b>zero delivered orders</b> (dark stores closed). Naive mixing misclassifies <b>15,602 delivered orders</b> across the midnight and launch boundaries.",
        st["body_sm"]
    ))
    story.append(Spacer(1, 0.15 * cm))
    story.append(Paragraph("City Spelling Standardization (13 Raw Variants → 4 Canonical Cities)", st["h2"]))
    cm_df = pd.read_csv(TABLES / "m1_city_spelling_map.csv")
    cm_rows = [["Raw City String", "Canonical City", "Raw Rows", "Raw City String", "Canonical City", "Raw Rows"]]
    items = list(cm_df.itertuples(index=False))
    mid = (len(items) + 1) // 2
    for i in range(mid):
        l = items[i]
        r = items[i + mid] if (i + mid) < len(items) else None
        cm_rows.append([
            repr(l.raw_city), l.canonical_city, f"{l.raw_rows:,}",
            repr(r.raw_city) if r else "", r.canonical_city if r else "", f"{r.raw_rows:,}" if r else "",
        ])
    story.append(styled_table(cm_rows, [3.2 * cm, 2.8 * cm, 2.2 * cm, 3.2 * cm, 2.8 * cm, 2.2 * cm], st))

    story.append(PageBreak())

    # ================== PAGE 3: M2 UNIT ECONOMICS ==================
    story.append(Paragraph("M2 · Unit Economics &amp; Margin Buildup (Since Launch)", st["h1"]))
    story.append(Paragraph(
        "Formula per <i>cost_sheet.json</i>: <b>Net Revenue = 22% x (GMV - Discount) + Delivery Fee</b>. "
        "<b>Contribution Margin = Net Revenue - Rider Cost - Rs 7 Packaging - Night Store Cost</b> (Rs 2,300/store-night across 16 stores x 56 nights = Rs 20,60,800).",
        st["body"]
    ))
    story.append(fit_image(CHARTS / "02_night_waterfall.png", W, 5.5 * cm))
    story.append(Spacer(1, 0.12 * cm))
    story.append(fit_image(CHARTS / "01_unit_economics_margin.png", W, 5.3 * cm))
    story.append(Spacer(1, 0.15 * cm))
    story.append(Paragraph("Actual vs. Breakeven Orders per Store-Night by City", st["h2"]))
    be_df = pd.read_csv(TABLES / "m2_breakeven_by_city.csv")
    be_rows = [["City", "Night Orders", "Orders/SN", "Var. CM", "Store/Ord", "CM/Ord", "Total CM (Rs)", "BE (Blended)", "BE (Rs 25)"]]
    for r in be_df.itertuples():
        be_rows.append([
            r.city, f"{int(r.night_orders):,}", f"{r.avg_orders_per_store_night:.1f}",
            f"Rs {r.avg_var_cm:.2f}", f"Rs {r.total_night_store_cost/r.night_orders:.2f}",
            f"Rs {r.avg_cm_per_order:.2f}", f"Rs {r.total_cm:,.0f}",
            f"{r.breakeven_orders_per_sn:.1f}", f"{r.breakeven_orders_per_sn_if_25_fee:.1f}",
        ])
    story.append(styled_table(be_rows, [2.4*cm, 2.0*cm, 1.7*cm, 1.8*cm, 1.8*cm, 1.8*cm, 2.5*cm, 2.0*cm, 2.0*cm], st))
    story.append(Spacer(1, 0.15 * cm))
    story.append(fit_image(CHARTS / "03_city_breakeven.png", W, 5.1 * cm))

    story.append(PageBreak())

    # ================== PAGE 4: M3 12 BUSINESS QUESTIONS ==================
    story.append(Paragraph("M3 · The 12 Business Questions (Exact DuckDB SQL Answers)", st["h1"]))
    story.append(Paragraph(
        "All queries executed directly against <b>data/processed/zippto.duckdb</b> (see <b>sql/02_12_questions.sql</b>). "
        "Night = 00:00–04:00 IST; Since launch = >= 2026-09-28 00:00 IST; cleaned delivered orders only.",
        st["body"]
    ))
    q12_df = pd.read_csv(TABLES / "m3_12_questions_summary.csv")
    q_rows = [["#", "Business Question / Metric", "Verified Answer", "SQL Ref"]]
    for r in q12_df.itertuples():
        q_rows.append([r.Question, r.Metric, str(r.Answer).replace("₹", "Rs "), r.SQL_Query_Ref])
    story.append(styled_table(q_rows, [1.0 * cm, 6.2 * cm, 7.6 * cm, 3.2 * cm], st))

    story.append(Spacer(1, 0.4 * cm))
    story.append(Paragraph("Key Analytical Nuances Worth Highlighting", st["h2"]))
    nuances = [
        "<b>Q2 (Refund Attribution):</b> Refunds are joined to their parent delivered order via base <i>order_id</i> (stripping '-R') so evening day refunds with a +6h lag are never misattributed to the post-launch or night window.",
        "<b>Q6 (Store-Night Pool):</b> Complete 16 x 56 = 896 store-night grid (28 Sep – 22 Nov 2026) totals Rs 20,60,800. Zero-order store-nights = 0 (min 10, max 66 orders/store-night). Refund-adjusted night CM sensitivity: -Rs 24.36/order (-22% goods margin) and -Rs 34.44/order (-100% write-off).",
        "<b>Q10 (Duplicate Counting):</b> Removing duplicates before test orders yields 3,702 duplicate rows (1,133 exact + 2,569 semantic). Removing test rows first yields 3,685 non-test duplicate rows (+ 17 duplicate test rows).",
        "<b>Q11 (UTC Timestamp Detection):</b> Exact 1:1 correspondence between <i>source_system = 'legacy_pos'</i> and trailing 'Z' timestamps = 102,224 raw rows.",
    ]
    for n in nuances:
        story.append(Paragraph(f"• {n}", st["body"]))

    story.append(Spacer(1, 0.4 * cm))
    story.append(Paragraph("M2 Supplement · Refund Sensitivity &amp; Promo Drag", st["h2"]))
    ref_df = pd.read_csv(TABLES / "m2_refund_sensitivity.csv")
    rf_rows = [["Period", "Orders", "Primary CM/Ord", "Total Primary CM", "Less 22% Refund GM", "Less 100% Refund"]]
    for r in ref_df.itertuples():
        rf_rows.append([r.period_type, f"{int(r.orders):,}", f"Rs {r.cm_primary_cost_sheet:.2f}", f"Rs {r.total_cm_primary:,.0f}", f"Rs {r.cm_less_lost_goods_margin_22pct:.2f}", f"Rs {r.cm_less_full_refund_100pct:.2f}"])
    story.append(styled_table(rf_rows, [2.2*cm, 2.2*cm, 3.2*cm, 3.6*cm, 3.4*cm, 3.4*cm], st))
    story.append(Spacer(1, 0.25 * cm))
    pr_df = pd.read_csv(TABLES / "m2_night_by_promo.csv")
    pr_rows = [["Night Promo", "Orders", "Avg GMV", "Avg Discount", "Avg Fee", "Var. CM/Ord", "CM/Ord", "Total CM (Rs)"]]
    for r in pr_df.itertuples():
        pr_rows.append([r.promo, f"{int(r.orders):,}", f"Rs {r.avg_gmv:.2f}", f"Rs {r.avg_discount:.2f}", f"Rs {r.avg_delivery_fee:.2f}", f"Rs {r.avg_var_cm:.2f}", f"Rs {r.avg_cm:.2f}", f"Rs {r.total_cm:,.0f}"])
    story.append(styled_table(pr_rows, [2.5*cm, 1.8*cm, 2.2*cm, 2.3*cm, 2.0*cm, 2.2*cm, 2.2*cm, 2.8*cm], st))

    story.append(PageBreak())

    # ================== PAGE 5: M4 EXPERIMENT READOUT ==================
    story.append(Paragraph("M4 · Free-Delivery Experiment Readout &amp; Novelty Decay", st["h1"]))
    story.append(Paragraph(
        "<b>Integrity Checks:</b> 21,098 treatment vs 20,902 control users (SRM chi2 = 0.915, <b>p = 0.339</b>). "
        "Balance: city p = 0.492, pre-orders p = 0.826, pre-GMV p = 0.534 (tenure -2.95d / -1.15%, p = 0.009 — negligible at N=42k). "
        "100% treatment fidelity: free_delivery paid Rs 0 at night, control paid Rs 25; both paid Rs 15 by day.",
        st["body"]
    ))
    with open(ROOT / "outputs" / "report_data.json", "r", encoding="utf-8") as f:
        rdata = json.load(f)
    em = rdata["m4_experiment"]["itt_metrics"]
    cm_m = rdata["m4_experiment"]["conditional_metrics"]
    exp_rows = [
        ["Metric (ITT unless noted)", "Free Del.", "Control", "Diff", "Lift %", "95% CI (Diff)", "p-value"],
        ["Night orders / user (ITT)", f"{em['night_orders_per_user']['treatment']:.4f}", f"{em['night_orders_per_user']['control']:.4f}", f"{em['night_orders_per_user']['diff']:+.4f}", f"{em['night_orders_per_user']['lift_pct']:+.2f}%", f"[{em['night_orders_per_user']['ci_lo']:+.3f}, {em['night_orders_per_user']['ci_hi']:+.3f}]", f"{em['night_orders_per_user']['p_value']:.2e}"],
        ["Night conversion (>=1 order)", f"{em['night_conversion_rate']['treatment']*100:.2f}%", f"{em['night_conversion_rate']['control']*100:.2f}%", f"{em['night_conversion_rate']['diff']*100:+.2f} pp", f"{em['night_conversion_rate']['lift_pct']:+.2f}%", f"[{em['night_conversion_rate']['ci_lo']*100:+.2f}, {em['night_conversion_rate']['ci_hi']*100:+.2f}] pp", f"{em['night_conversion_rate']['p_value']:.3f}"],
        ["Night AOV (GMV, cond.)", f"Rs {cm_m['night_aov_gmv']['treatment']:.2f}", f"Rs {cm_m['night_aov_gmv']['control']:.2f}", f"Rs {cm_m['night_aov_gmv']['diff']:+.2f}", f"{cm_m['night_aov_gmv']['lift_pct']:+.2f}%", f"[{cm_m['night_aov_gmv']['ci_lo']:+.2f}, {cm_m['night_aov_gmv']['ci_hi']:+.2f}]", f"{cm_m['night_aov_gmv']['p_value']:.3f}"],
        ["Night var. CM / user", f"Rs {em['night_var_cm_per_user_excl_store']['treatment']:.2f}", f"Rs {em['night_var_cm_per_user_excl_store']['control']:.2f}", f"Rs {em['night_var_cm_per_user_excl_store']['diff']:+.2f}", f"{em['night_var_cm_per_user_excl_store']['lift_pct']:+.1f}%", f"[{em['night_var_cm_per_user_excl_store']['ci_lo']:+.2f}, {em['night_var_cm_per_user_excl_store']['ci_hi']:+.2f}]", f"{em['night_var_cm_per_user_excl_store']['p_value']:.2e}"],
        ["Total CM / user (Day+Night)", f"Rs {em['total_cm_per_user_post_incl_store']['treatment']:.2f}", f"Rs {em['total_cm_per_user_post_incl_store']['control']:.2f}", f"Rs {em['total_cm_per_user_post_incl_store']['diff']:+.2f}", f"{em['total_cm_per_user_post_incl_store']['lift_pct']:+.2f}%", f"[{em['total_cm_per_user_post_incl_store']['ci_lo']:+.2f}, {em['total_cm_per_user_post_incl_store']['ci_hi']:+.2f}]", f"{em['total_cm_per_user_post_incl_store']['p_value']:.2e}"],
        ["Day orders DiD (Post-Pre)", "-", "-", f"{em['day_orders_did_post_minus_pre']['diff']:+.4f}", "-", f"[{em['day_orders_did_post_minus_pre']['ci_lo']:+.3f}, {em['day_orders_did_post_minus_pre']['ci_hi']:+.3f}]", f"{em['day_orders_did_post_minus_pre']['p_value']:.3f}"],
    ]
    story.append(styled_table(exp_rows, [3.9*cm, 2.0*cm, 2.0*cm, 2.1*cm, 1.9*cm, 3.8*cm, 2.3*cm], st))
    story.append(Spacer(1, 0.25 * cm))
    story.append(fit_image(CHARTS / "04_experiment_novelty_city.png", W, 6.8 * cm))
    story.append(Spacer(1, 0.25 * cm))
    story.append(Paragraph("Week-by-Week Novelty Decay (Post-Launch Weeks 1–8; Slope = -4.26 pp/wk, p = 0.0022)", st["h2"]))
    nov_df = pd.read_csv(TABLES / "m4_weekly_novelty.csv")
    n_rows = [["Post-Launch Wk", "Dataset Wk", "Free Orders", "Ctrl Orders", "Lift %", "95% CI (%)", "p-value"]]
    for r in nov_df.itertuples():
        n_rows.append([f"W{int(r.post_launch_week)}", f"Wk {int(r.dataset_week)}", f"{int(r.treat_orders):,}", f"{int(r.ctrl_orders):,}", f"{r.lift_pct:+.2f}%", f"[{r.ci_lo_pct:+.1f}%, {r.ci_hi_pct:+.1f}%]", f"{r.p_value:.3g}"])
    story.append(styled_table(n_rows, [2.6*cm, 2.3*cm, 2.4*cm, 2.4*cm, 2.2*cm, 3.6*cm, 2.5*cm], st))
    story.append(Spacer(1, 0.2 * cm))
    story.append(Paragraph(
        "<b>Bottom line on subsidy ROI:</b> Free delivery waived Rs 3,93,850 across 15,754 orders to generate ~2,037 incremental night orders, "
        "creating a net variable margin loss of <b>-Rs 2,63,248 (-Rs 129.23 per incremental order)</b>. "
        "By Week 8, treatment and control were virtually identical (1,777 vs 1,761 orders; -0.03%, p = 0.994).",
        st["body"]
    ))

    story.append(PageBreak())

    # ================== PAGE 6: BONUS & M7 AI JUDGMENT ==================
    story.append(Paragraph("Bonus Analyses &amp; M7 · AI Judgment", st["h1"]))
    story.append(Paragraph("Bonus 1 · Do Night Users Order More During the Day? (Habit vs Selection)", st["h2"]))
    story.append(fit_image(CHARTS / "05_bonus_halo_effect.png", W, 6.2 * cm))
    story.append(Paragraph(
        "<b>Verdict:</b> Neither observational DiD (-0.053 orders, p = 0.089; controlled OLS DiD -0.033, p = 0.239) nor the causal randomized ITT "
        "day-order DiD (+0.039, p = 0.125) shows a significant daytime habit lift. Night Owl cannot be justified as a daytime acquisition lever.",
        st["body_sm"]
    ))
    story.append(Spacer(1, 0.2 * cm))
    story.append(Paragraph("Bonus 2 · 4-Week Night Demand Forecast (23 Nov – 20 Dec 2026)", st["h2"]))
    story.append(fit_image(CHARTS / "06_bonus_forecast.png", W, 6.2 * cm))
    story.append(Paragraph(
        "<b>Model selection (14-day holdout backtest):</b> Holt-Winters Damped Trend + 7-day Seasonality achieved the lowest RMSE (20.27) and MAPE (<b>3.12%</b>), "
        "beating Seasonal Naive (RMSE 27.33, MAPE 3.91%) and OLS Trend+DOW (RMSE 26.70, MAPE 4.61%). "
        "Projected 4-week total: <b>14,157 orders</b> (95% PI: 12,756–15,558); status-quo 4-week loss: <b>-Rs 3.41 lakh</b>.",
        st["body_sm"]
    ))

    story.append(Spacer(1, 0.3 * cm))
    story.append(Paragraph("M7 · AI Judgment (Specific &amp; Honest)", st["h2"]))
    ai_rows = [
        ["Dimension", "Concrete Example from This Project"],
        ["Where AI helped", "Accelerated DuckDB SQL cleaning pipeline, statistical test suite (SRM, Welch t-tests, HC3 DiD, Holt-Winters backtest), 7-tab Streamlit dashboard with offline 'Ask the Data' SQL chat, and publication-ready visuals & PDF."],
        ["How we verified AI output", "Cross-checked every KPI between pandas and independent DuckDB SQL queries; enforced assertions for referential integrity, exact economic identity across all 3,702 duplicate groups, zero discount > gmv post-cleaning, and 100% fee fidelity (Rs 0 vs Rs 25). Visually inspected every PNG chart."],
        ["Where AI was WRONG (caught & fixed)", "1) Waterfall chart sign bug: first render drew Contribution Margin (-Rs 21.52) upward above zero because bottom=0 with height=abs(v). Fixed via visual QA to bottom=min(0, v).<br/>2) DuckDB auto-casting: read_csv_auto silently converted trailing-'Z' UTC strings to local +05:30 TIMESTAMPTZ, erasing the raw UTC indicator for Q11 SQL. Caught via DESCRIBE and fixed with types={'created_at': 'VARCHAR'}.<br/>3) Refund timestamp lag trap: +6h lag pushes evening day refunds into night hours and onto 23 Nov 2026 (risking 16 phantom zero-order store-nights). Fixed by linking refunds to parent delivered order timestamps."],
    ]
    story.append(styled_table(ai_rows, [3.6 * cm, 14.4 * cm], st))

    doc.build(story, onFirstPage=add_page_number, onLaterPages=add_page_number)
    print(f"PDF generated: {OUT_PDF} ({OUT_PDF.stat().st_size:,} bytes)")


if __name__ == "__main__":
    main()
