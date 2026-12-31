"""
pages/5_Upload_Requisitions.py — Upload Multi-Year Requisition Report (2025+)
Parses the 'Req List' sheet (regardless of how many other sheets the workbook contains)
and replaces only the approval years present in the uploaded file in a single transaction
so weekly payment status updates (Outstanding -> Part-paid -> Paid) stay in sync.
"""

import pandas as pd
import psycopg2.extras
import streamlit as st

from utils.db import fetch_all, fetch_one, transaction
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


st.markdown("## 💰 Upload Requisition Report (2025+ Register)")
st.markdown(
    "Upload the cumulative **Report on Requisition** workbook (`.xlsx`). "
    "Data is parsed directly from the **`Req List`** sheet across all entities and project sites "
    "(any additional dashboard, weekly, COA, or payables sheets in the workbook are safely ignored). "
    "Uploading refreshes **only the approval years present in the uploaded file** (2025 onward) "
    "so updated payment statuses and balances stay synchronized."
)

uploaded = st.file_uploader(
    "Upload Requisition Report workbook (.xlsx)",
    type=["xlsx"],
    help="Must contain the 'Req List' sheet. Additional sheets are allowed and ignored.",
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

years_covered = summary["years"]
years_label = ", ".join(str(y) for y in years_covered)

st.caption(
    f"Parsed worksheet **`{summary['sheet_name']}`** "
    f"(workbook contains {summary['sheet_count']} sheet(s))."
)

if warnings:
    with st.expander(f"⚠️ {len(warnings)} parsing notice(s)"):
        for w in warnings:
            st.warning(w)

# ── Summary KPIs ─────────────────────────────────────────────────────────────
st.markdown('<div class="section-header">Workbook Summary</div>', unsafe_allow_html=True)
c1, c2, c3, c4 = st.columns(4)
kpi(c1, "Approval Year(s)", years_label)
kpi(c2, "Line Items / Unique Reqs", f"{summary['row_count']:,} / {summary['unique_req_count']:,}")
kpi(c3, "Approved Period", f"{summary['date_approved_min']} → {summary['date_approved_max']}")
kpi(c4, "Entities / Sites", f"{len(summary['entities']):,} entities · {len(summary['sites']):,} sites")

m1, m2, m3, m4 = st.columns(4)
kpi(m1, "Total Approved (incl. VAT)", f"₦{summary['calc_total_ngn']:,.2f}")
kpi(m2, "Total Paid", f"₦{summary['calc_paid_ngn']:,.2f}")
kpi(m3, "Total Outstanding", f"₦{summary['calc_outstanding_ngn']:,.2f}")
pay_rate = (summary["calc_paid_ngn"] / summary["calc_total_ngn"] * 100) if summary["calc_total_ngn"] else 0.0
kpi(m4, "Payment Rate", f"{pay_rate:.1f}%")

# ── Breakdown Previews ───────────────────────────────────────────────────────
df_preview = pd.DataFrame(rows)

st.markdown('<div class="section-header">Breakdown Preview</div>', unsafe_allow_html=True)
tab_yr, tab_ent, tab_site, tab_cat = st.tabs([
    "📅 By Year",
    "🏢 By Entity",
    "📍 By Site",
    "🗂️ By Item / Service",
])

with tab_yr:
    yr_df = (
        df_preview.groupby("report_year", as_index=False)
        .agg(
            Line_Items=("req_no", "count"),
            Unique_Reqs=("req_no", "nunique"),
            Approved_NGN=("amount_incl_vat_ngn", "sum"),
            WHT_NGN=("wht_ngn", "sum"),
            Paid_NGN=("amount_paid_ngn", "sum"),
            Outstanding_NGN=("outstanding_ngn", "sum"),
        )
        .sort_values("report_year", ascending=False)
    )
    st.dataframe(yr_df, use_container_width=True, hide_index=True)

with tab_ent:
    ent_df = (
        df_preview.groupby("entity", as_index=False)
        .agg(
            Line_Items=("req_no", "count"),
            Unique_Reqs=("req_no", "nunique"),
            Approved_NGN=("amount_incl_vat_ngn", "sum"),
            Paid_NGN=("amount_paid_ngn", "sum"),
            Outstanding_NGN=("outstanding_ngn", "sum"),
        )
        .sort_values("Approved_NGN", ascending=False)
    )
    st.dataframe(ent_df, use_container_width=True, hide_index=True)

with tab_site:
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

with tab_cat:
    cat_df = (
        df_preview.groupby("item_service", as_index=False)
        .agg(
            Line_Items=("req_no", "count"),
            Unique_Reqs=("req_no", "nunique"),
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
existing_by_year: dict[int, int] = {}
table_missing = False
schema_outdated = False
required_db_cols = {"entity", "project", "coa_account", "paid_from", "payables_line_id"}

try:
    tbl_check = fetch_one("SELECT to_regclass('public.requisitions') AS tbl")
    if not tbl_check or not tbl_check.get("tbl"):
        table_missing = True
    else:
        col_rows = fetch_all(
            "SELECT column_name FROM information_schema.columns "
            "WHERE table_schema = 'public' AND table_name = 'requisitions'"
        )
        existing_cols = {r["column_name"] for r in col_rows}
        if not required_db_cols.issubset(existing_cols):
            schema_outdated = True
        else:
            yr_rows = fetch_all(
                "SELECT report_year, COUNT(*) AS cnt "
                "FROM requisitions "
                "WHERE report_year IN %s "
                "GROUP BY report_year "
                "ORDER BY report_year",
                (tuple(years_covered),),
            )
            existing_by_year = {int(r["report_year"]): int(r["cnt"]) for r in yr_rows}
except Exception as exc:
    st.error(f"❌ Database check failed: {exc}")
    st.stop()

if table_missing:
    st.error(
        "❌ The `requisitions` table does not exist yet in PostgreSQL. "
        "Please run `python db_setup.py` first, then refresh this page."
    )
    st.stop()

if schema_outdated:
    st.error(
        "❌ The `requisitions` table is missing new template columns "
        "(`entity`, `project`, `coa_account`, `paid_from`, `payables_line_id`). "
        "Please run `python db_setup.py` to apply the non-destructive schema update, then refresh this page."
    )
    st.stop()

existing_total = sum(existing_by_year.values())
if existing_total > 0:
    yr_detail = ", ".join(f"{yr}: {cnt:,}" for yr, cnt in sorted(existing_by_year.items()))
    st.info(
        f"ℹ️ **{existing_total:,}** existing requisition record(s) found for approval year(s) **{years_label}** "
        f"({yr_detail}). Saving will replace only those year(s) while preserving any other years in the database."
    )
    confirm_replace = st.checkbox(
        f"Replace existing requisition records for {years_label} ({existing_total:,} rows)",
        value=True,
    )
else:
    confirm_replace = True

if st.button("💾 Save / Refresh Requisitions", type="primary", disabled=not confirm_replace):
    try:
        with transaction() as conn:
            cur = conn.cursor()
            if existing_total > 0:
                cur.execute(
                    "DELETE FROM requisitions WHERE report_year IN %s",
                    (tuple(years_covered),),
                )

            insert_sql = """
                INSERT INTO requisitions (
                    sn, req_no, date_raised, date_approved,
                    entity, project, site, raised_by, approved_by,
                    description, qty_stated,
                    amount_incl_vat_ngn, wht_ngn, item_service, coa_account,
                    amount_paid_ngn, outstanding_ngn, status,
                    paid_from, payables_line_id,
                    report_year, source_filename
                ) VALUES (
                    %(sn)s, %(req_no)s, %(date_raised)s, %(date_approved)s,
                    %(entity)s, %(project)s, %(site)s, %(raised_by)s, %(approved_by)s,
                    %(description)s, %(qty_stated)s,
                    %(amount_incl_vat_ngn)s, %(wht_ngn)s, %(item_service)s, %(coa_account)s,
                    %(amount_paid_ngn)s, %(outstanding_ngn)s, %(status)s,
                    %(paid_from)s, %(payables_line_id)s,
                    %(report_year)s, %(source_filename)s
                )
            """
            psycopg2.extras.execute_batch(cur, insert_sql, rows, page_size=500)

        st.success(
            f"✅ Saved **{len(rows):,}** requisition line items "
            f"({summary['unique_req_count']:,} unique requisitions) for approval year(s) **{years_label}**."
        )
    except Exception as exc:
        st.error(f"❌ Database error — no changes were saved: {exc}")
