"""
pages/5_Upload_Requisitions.py — Upload Cumulative YTD Requisition Report
Replaces the stored YTD register for the workbook's report year in a single transaction
so weekly payment status updates (Outstanding -> Part-paid -> Paid) stay in sync.
"""

import pandas as pd
import psycopg2.extras
import streamlit as st

from utils.db import fetch_one, transaction
from utils.parsers import parse_requisition_excel

st.set_page_config(page_title="Upload Requisitions · Mosra Energy", layout="wide")

st.markdown("""
<style>
[data-testid="stSidebar"] { background-color: #1a1a1a; }
[data-testid="stSidebar"] * { color: #ffffff !important; }
.stButton > button {
    background-color: #E63329;
    color: #ffffff;
    border: none;
    border-radius: 4px;
    font-weight: 600;
}
.stButton > button:hover {
    background-color: #c0271e;
    color: #ffffff;
}
.section-header {
    font-size: 14px;
    font-weight: 700;
    color: #E63329;
    text-transform: uppercase;
    letter-spacing: 0.06em;
    margin: 24px 0 12px 0;
    border-bottom: 1px solid #f3f4f6;
    padding-bottom: 6px;
}
.kpi-card {
    background: #ffffff;
    border-left: 4px solid #E63329;
    border-radius: 6px;
    padding: 14px 18px;
    box-shadow: 0 1px 4px rgba(0,0,0,0.08);
    margin-bottom: 8px;
}
.kpi-label {
    font-size: 11px;
    color: #6b7280;
    font-weight: 700;
    text-transform: uppercase;
    letter-spacing: 0.05em;
}
.kpi-value {
    font-size: 20px;
    font-weight: 800;
    color: #111827;
}
</style>
""", unsafe_allow_html=True)


def kpi(col, label, value):
    col.markdown(
        f'<div class="kpi-card"><div class="kpi-label">{label}</div>'
        f'<div class="kpi-value">{value}</div></div>',
        unsafe_allow_html=True,
    )


st.markdown("## 💰 Upload Requisition Report (YTD)")
st.markdown(
    "Upload the weekly cumulative **Report on Requisition** workbook (`.xlsx`). "
    "Data is parsed from **`Req Register YTD`** across all sites "
    "(**TRCM, IFCM, AOCM, Dekina, Pambegua**). Uploading refreshes the entire "
    "detected report year so updated payment statuses and balances stay synchronized."
)

uploaded = st.file_uploader(
    "Upload Requisition Report workbook (.xlsx)",
    type=["xlsx"],
    help="Must contain the 'Req Register YTD' sheet.",
)

if not uploaded:
    st.info("⬆️ Upload a Requisition Report workbook to continue.")
    st.stop()

try:
    rows, summary, warnings = parse_requisition_excel(uploaded.read())
except ValueError as exc:
    st.error(f"❌ Parse error: {exc}")
    st.stop()
except Exception as exc:
    st.error(f"❌ Error processing workbook: {exc}")
    st.stop()

for r in rows:
    r["source_filename"] = uploaded.name

if warnings:
    with st.expander(f"⚠️ {len(warnings)} parsing notice(s)"):
        for w in warnings:
            st.warning(w)

# ── Summary KPIs ─────────────────────────────────────────────────────────────
st.markdown('<div class="section-header">Workbook Summary</div>', unsafe_allow_html=True)
c1, c2, c3, c4 = st.columns(4)
kpi(c1, "Report Year", str(summary["report_year"]))
kpi(c2, "Line Items / Unique Reqs", f"{summary['row_count']:,} / {summary['unique_req_count']:,}")
kpi(c3, "Approved Period", f"{summary['date_approved_min']} → {summary['date_approved_max']}")
kpi(c4, "Sites Detected", ", ".join(summary["sites"]))

m1, m2, m3, m4 = st.columns(4)
kpi(m1, "Total Approved (incl. VAT)", f"₦{summary['calc_total_ngn']:,.2f}")
kpi(m2, "Total Paid", f"₦{summary['calc_paid_ngn']:,.2f}")
kpi(m3, "Total Outstanding", f"₦{summary['calc_outstanding_ngn']:,.2f}")
pay_rate = (summary["calc_paid_ngn"] / summary["calc_total_ngn"] * 100) if summary["calc_total_ngn"] else 0.0
kpi(m4, "Payment Rate", f"{pay_rate:.1f}%")

# Reconciliation check against top summary table in workbook
if summary["stated_total_ngn"] is not None:
    diff_total = abs(summary["calc_total_ngn"] - summary["stated_total_ngn"])
    diff_paid = abs(summary["calc_paid_ngn"] - (summary["stated_paid_ngn"] or 0.0))
    diff_out = abs(summary["calc_outstanding_ngn"] - (summary["stated_outstanding_ngn"] or 0.0))
    if diff_total <= 1.0 and diff_paid <= 1.0 and diff_out <= 1.0:
        st.success(
            f"✅ Reconciled cleanly with workbook summary table: "
            f"₦{summary['calc_total_ngn']:,.2f} approved · "
            f"₦{summary['calc_paid_ngn']:,.2f} paid · "
            f"₦{summary['calc_outstanding_ngn']:,.2f} outstanding."
        )
    else:
        st.warning(
            f"⚠️ Minor variance vs. workbook summary row — "
            f"Total diff: ₦{diff_total:,.2f} | Paid diff: ₦{diff_paid:,.2f} | Outstanding diff: ₦{diff_out:,.2f}."
        )

# ── Breakdown Previews ───────────────────────────────────────────────────────
df_preview = pd.DataFrame(rows)

st.markdown('<div class="section-header">Breakdown Preview</div>', unsafe_allow_html=True)
col_s, col_c = st.columns(2)
with col_s:
    st.markdown("**By Site**")
    site_df = (
        df_preview.groupby("site", as_index=False)
        .agg(
            Line_Items=("req_no", "count"),
            Unique_Reqs=("req_no", "nunique"),
            Approved_NGN=("amount_incl_vat_ngn", "sum"),
            Paid_NGN=("amount_paid_ngn", "sum"),
            Outstanding_NGN=("outstanding_ngn", "sum"),
        )
        .sort_values("Approved_NGN", ascending=False)
    )
    st.dataframe(site_df, use_container_width=True, hide_index=True)

with col_c:
    st.markdown("**By Item / Service Category**")
    cat_df = (
        df_preview.groupby("item_service", as_index=False)
        .agg(
            Line_Items=("req_no", "count"),
            Approved_NGN=("amount_incl_vat_ngn", "sum"),
            Paid_NGN=("amount_paid_ngn", "sum"),
            Outstanding_NGN=("outstanding_ngn", "sum"),
        )
        .sort_values("Approved_NGN", ascending=False)
    )
    st.dataframe(cat_df, use_container_width=True, hide_index=True)

with st.expander("Preview first 50 parsed rows"):
    st.dataframe(df_preview.head(50), use_container_width=True, hide_index=True)

# ── Existing Records Check & Save ────────────────────────────────────────────
report_year = summary["report_year"]
existing_count = 0
table_missing = False
try:
    res = fetch_one(
        "SELECT COUNT(*) AS cnt FROM requisitions WHERE report_year = %s",
        (report_year,),
    )
    existing_count = int(res["cnt"]) if res else 0
except Exception as exc:
    if "requisitions" in str(exc).lower() and ("does not exist" in str(exc).lower() or "undefined" in str(exc).lower()):
        table_missing = True
    else:
        st.error(f"❌ Database check failed: {exc}")
        st.stop()

if table_missing:
    st.error(
        "❌ The `requisitions` table does not exist yet in PostgreSQL. "
        "Please run `python db_setup.py` first, then refresh this page."
    )
    st.stop()

if existing_count > 0:
    st.info(
        f"ℹ️ **{existing_count:,}** requisition records already exist for **{report_year}**. "
        "Saving will replace that year's YTD register with this latest cumulative file."
    )
    confirm_replace = st.checkbox(
        f"Replace existing {report_year} YTD requisition records ({existing_count:,} rows)",
        value=True,
    )
else:
    confirm_replace = True

if st.button("💾 Save / Refresh YTD Requisitions", type="primary", disabled=not confirm_replace):
    try:
        with transaction() as conn:
            cur = conn.cursor()
            if existing_count > 0:
                cur.execute(
                    "DELETE FROM requisitions WHERE report_year = %s",
                    (report_year,),
                )

            insert_sql = """
                INSERT INTO requisitions (
                    sn, req_no, date_raised, date_approved,
                    site, raised_by, approved_by, description, qty_stated,
                    amount_incl_vat_ngn, wht_ngn, item_service,
                    amount_paid_ngn, outstanding_ngn, status,
                    report_year, source_filename
                ) VALUES (
                    %(sn)s, %(req_no)s, %(date_raised)s, %(date_approved)s,
                    %(site)s, %(raised_by)s, %(approved_by)s, %(description)s, %(qty_stated)s,
                    %(amount_incl_vat_ngn)s, %(wht_ngn)s, %(item_service)s,
                    %(amount_paid_ngn)s, %(outstanding_ngn)s, %(status)s,
                    %(report_year)s, %(source_filename)s
                )
            """
            psycopg2.extras.execute_batch(cur, insert_sql, rows, page_size=500)

        st.success(
            f"✅ Saved **{len(rows):,}** requisition line items "
            f"({summary['unique_req_count']:,} unique requisitions) for **{report_year}**."
        )
    except Exception as exc:
        st.error(f"❌ Database error — no changes were saved: {exc}")
