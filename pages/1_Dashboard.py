"""
pages/1_Dashboard.py — Mosra Energy Operations Dashboard
Dark mode theme. Supports WoW, MoM, YTD, and YoY comparison views.
Features a 3-tab layout with comprehensive per-site analytics, compact dynamic KPIs, and a split-width mining efficiency analysis section.
"""

import streamlit as st
import pandas as pd
import numpy as np
import plotly.graph_objects as go
from datetime import date, timedelta
from utils.db import fetch_all, fetch_one
from utils.reporting import comparison_periods, diesel_periods, month_bounds

st.set_page_config(page_title="Dashboard · Mosra Energy", layout="wide")

# ── Dark theme CSS ────────────────────────────────────────────────────────────
st.markdown("""
<style>
.stApp { background-color: #0f1117; }
.main .block-container { background-color: #0f1117; padding-top: 1.5rem; }
[data-testid="stSidebar"] { background-color: #1a1d27 !important; border-right: 1px solid #2a2d3a; }
[data-testid="stSidebar"] * { color: #e2e8f0 !important; }
html, body, [class*="css"] { color: #e2e8f0; }
label { color: #94a3b8 !important; font-size: 13px !important; }
.stSelectbox > div > div { background-color: #1e2130 !important; color: #e2e8f0 !important; border-color: #2a2d3a !important; }

/* ── KPI card ── */
.kpi-wrap {
    background: #1e2130;
    border-radius: 10px;
    padding: 18px 20px 14px 20px;
    border-left: 3px solid #E63329;
    margin-bottom: 10px;
    min-height: 125px;
}
.kpi-wrap-ytd { border-left-color: #3b82f6; }
.kpi-wrap-ifcm { border-left-color: #fbbf24; }
.kpi-label {
    font-size: 10px; font-weight: 700; color: #64748b;
    text-transform: uppercase; letter-spacing: .09em; margin-bottom: 7px;
}
.kpi-value { font-size: 24px; font-weight: 800; color: #f1f5f9; line-height: 1.15; }
.kpi-unit  { font-size: 12px; font-weight: 400; color: #64748b; margin-left: 3px; }
.kpi-prev-value { font-size: 13px; font-weight: 500; color: #94a3b8; margin-top: 4px; }
.kpi-delta-up   { font-size: 11px; font-weight: 600; color: #34d399; margin-top: 2px; }
.kpi-delta-down { font-size: 11px; font-weight: 600; color: #f87171; margin-top: 2px; }
.kpi-delta-flat { font-size: 11px; font-weight: 500; color: #475569; margin-top: 2px; }
.kpi-ytd-badge  {
    font-size: 10px; font-weight: 700; color: #fff;
    background: #3b82f6; border-radius: 4px;
    padding: 2px 7px; margin-top: 6px; display: inline-block;
}

/* ── Section header ── */
.sec-hdr {
    font-size: 11px; font-weight: 700; color: #E63329;
    text-transform: uppercase; letter-spacing: .1em;
    border-bottom: 1px solid #1e2130;
    padding-bottom: 6px; margin: 24px 0 16px 0;
}
.week-badge {
    display: inline-block; background: #1e2130; color: #e2e8f0;
    border: 1px solid #2a2d3a; border-radius: 6px;
    padding: 4px 12px; font-size: 12px; font-weight: 600; margin-right: 8px;
}
.week-badge-ytd  { background: #E63329; border-color: #E63329; color: #fff; }
.week-badge-prev { background: #131620; color: #64748b; border-color: #1e2130; }
.no-data { color: #334155; font-size: 13px; font-style: italic; padding: 24px 0; text-align: center; }
hr { border-color: #1e2130 !important; }
</style>
""", unsafe_allow_html=True)

# ── Colors & Layout ──
BRAND  = "#E63329"; DARK = "#3b82f6"; GREEN = "#34d399"
AMBER  = "#fbbf24"; BLUE = "#60a5fa"; PURPLE = "#a78bfa"; TEAL = "#2dd4bf"

LAY = dict(
    plot_bgcolor  = "#161824", paper_bgcolor = "#1e2130",
    font          = dict(color="#94a3b8", size=12, family="Inter, sans-serif"),
    xaxis         = dict(gridcolor="#252836", linecolor="#252836", tickcolor="#475569"),
    yaxis         = dict(gridcolor="#252836", linecolor="#252836", tickcolor="#475569"),
    legend        = dict(bgcolor="#1e2130", bordercolor="#2a2d3a", borderwidth=1, orientation="h", yanchor="bottom", y=1.02, xanchor="left", x=0, font=dict(color="#94a3b8")),
    margin        = dict(l=0, r=0, t=36, b=0),
)

# ── Header ──
st.markdown("""
<div style="display:flex;align-items:center;gap:14px;margin-bottom:6px;">
  <div style="background:#E63329;border-radius:8px;padding:8px 10px;font-size:22px;line-height:1;">⛏️</div>
  <div>
    <div style="font-size:19px;font-weight:800;color:#f1f5f9;line-height:1.1;letter-spacing:-.01em;">
      MOSRA ENERGY LIMITED
    </div>
    <div style="font-size:10px;color:#E63329;font-weight:700;letter-spacing:.15em;margin-top:2px;">
      EXECUTIVE OPERATIONS DASHBOARD
    </div>
  </div>
</div>
""", unsafe_allow_html=True)

# ════════════════════════════════════════════════════════════════════════════
# TOP-LEVEL FILTERS
# ════════════════════════════════════════════════════════════════════════════
st.markdown("<hr style='margin: 10px 0 15px 0;'>", unsafe_allow_html=True)
col_ctrl1, col_ctrl2 = st.columns([1, 2])

with col_ctrl1:
    view_mode = st.radio(
        "Comparison Mode",
        options=["WoW", "MoM", "YTD", "YoY"],
        index=0,
        horizontal=True,
        help="WoW (Week vs Week), MoM (Full Month vs Prior Month), YTD (No delta), YoY (YTD vs Prior Year YTD)"
    )

# Check safely whether the requisitions table has been created
try:
    _req_reg = fetch_one("SELECT to_regclass('public.requisitions') AS tbl")
    has_req_table = bool(_req_reg and _req_reg.get("tbl"))
except Exception:
    has_req_table = False

req_weeks_union = (
    "\n        UNION\n        SELECT week_start_date FROM requisitions"
    if has_req_table else ""
)

all_weeks_query = f"""
    SELECT DISTINCT week_start_date FROM (
        SELECT (week_start_date - INTERVAL '1 day' * EXTRACT(DOW FROM week_start_date)::integer)::date AS week_start_date 
        FROM weekly_manual_metrics
        UNION
        SELECT (week_start_date - INTERVAL '1 day' * EXTRACT(DOW FROM week_start_date)::integer)::date AS week_start_date 
        FROM weekly_coal_inventory
        UNION
        SELECT (dispensed_date - INTERVAL '1 day' * EXTRACT(DOW FROM dispensed_date)::integer)::date AS week_start_date 
        FROM weekly_diesel_usage
        UNION
        SELECT week_start_date FROM diesel_dispensing_log{req_weeks_union}
    ) combined_weeks
    WHERE week_start_date IS NOT NULL AND week_start_date <= CURRENT_DATE
    ORDER BY week_start_date DESC
"""
all_weeks = fetch_all(all_weeks_query)

if not all_weeks:
    st.markdown('<div class="no-data">⚠️ No data found yet — upload weekly reports first.</div>', unsafe_allow_html=True)
    st.stop()

week_options = [r["week_start_date"] for r in all_weeks]
month_options = sorted({w.replace(day=1) for w in week_options}, reverse=True)

with col_ctrl2:
    if view_mode == "MoM":
        selected_month = st.selectbox(
            "Select Month",
            options=month_options,
            format_func=lambda d: d.strftime("%B %Y"),
            index=0,
        )
        # Anchor selected_ws to the latest available week inside the selected month
        month_weeks = [w for w in week_options if w.year == selected_month.year and w.month == selected_month.month]
        selected_ws = month_weeks[0] if month_weeks else week_options[0]
    else:
        selected_ws = st.selectbox(
            "Select Week",
            options=week_options,
            format_func=lambda d: d.strftime("Week of Sunday, %d %b %Y"),
            index=0,
        )
        selected_month = selected_ws.replace(day=1)

prev_options = [w for w in week_options if w < selected_ws]
prev_ws  = prev_options[0] if prev_options else None
has_prev = prev_ws is not None

cur_month_start, cur_month_end = month_bounds(selected_month)
prev_month_anchor = cur_month_start - timedelta(days=1)
prev_month_start, prev_month_end = month_bounds(prev_month_anchor)

# ════════════════════════════════════════════════════════════════════════════
# DYNAMIC QUERY BUILDER
# ════════════════════════════════════════════════════════════════════════════
params = {
    "ws": selected_ws,
    "prev_ws": prev_ws,
    "month_start": cur_month_start,
    "month_end": cur_month_end,
    "prev_month_start": prev_month_start,
    "prev_month_end": prev_month_end,
}

# New-template rows replace historical rows on the same site/date. This keeps
# all historical coverage without double-counting dates present in both tables.
DIESEL_SOURCE_SQL = """
(
    SELECT old.site, old.dispensed_date, old.equipment_name,
           old.equipment_type, old.operation_type, old.litres, old.is_haulage,
           NULL::text AS activity_code, NULL::text AS activity_code_raw
    FROM weekly_diesel_usage old
    WHERE NOT EXISTS (
        SELECT 1 FROM diesel_dispensing_log new
        WHERE new.site = old.site
          AND new.dispensed_date = old.dispensed_date
    )
    UNION ALL
    SELECT new.site, new.dispensed_date, new.asset_id AS equipment_name,
           new.equipment_class AS equipment_type, new.operation_type,
           new.litres, new.is_haulage, new.activity_code,
           new.activity_code_raw
    FROM diesel_dispensing_log new
)
"""

def get_query_conditions(prefix=""):
    if prefix in ("du.", "req."):
        date_col = "du.dispensed_date" if prefix == "du." else "req.date_approved"
        current, previous = comparison_periods(
            view_mode, selected_ws, prev_ws, selected_month=selected_month
        )
        key_prefix = "diesel" if prefix == "du." else "req"
        params[f"{key_prefix}_start"] = current[0]
        params[f"{key_prefix}_end"] = current[1]
        cur = f"{date_col} BETWEEN %({key_prefix}_start)s AND %({key_prefix}_end)s"
        prv = "1=0"
        if previous:
            params[f"{key_prefix}_prev_start"] = previous[0]
            params[f"{key_prefix}_prev_end"] = previous[1]
            prv = f"{date_col} BETWEEN %({key_prefix}_prev_start)s AND %({key_prefix}_prev_end)s"
        return cur, prv
    else:
        col = f"{prefix}week_start_date"

    if view_mode == "WoW":
        cur = f"{col} = %(ws)s"
        prv = f"{col} = %(prev_ws)s" if has_prev else "1=0"
    elif view_mode == "MoM":
        # Full selected calendar month vs. full previous calendar month
        cur = f"DATE_TRUNC('month', {col}) = DATE_TRUNC('month', %(month_start)s::date)"
        prv = f"DATE_TRUNC('month', {col}) = DATE_TRUNC('month', %(prev_month_start)s::date)"
    elif view_mode == "YTD":
        cur = f"{col} >= DATE_TRUNC('year', %(ws)s::date) AND {col} <= %(ws)s"
        prv = "1=0"
    elif view_mode == "YoY":
        cur = f"{col} >= DATE_TRUNC('year', %(ws)s::date) AND {col} <= %(ws)s"
        prv = f"{col} >= DATE_TRUNC('year', %(ws)s::date - INTERVAL '1 year') AND {col} <= %(ws)s - INTERVAL '52 weeks'"

    return cur, prv

def fetch_manual(where_clause, site_val):
    p = params.copy(); p["site"] = site_val
    return fetch_one(f"""
        SELECT SUM(coal_mined_mt) AS coal_mined, SUM(coal_from_local_miners_mt) AS coal_local,
               SUM(coal_from_high_wall_mining_mt) AS coal_highwall, SUM(coal_from_ifcm_mt) AS coal_from_ifcm,
               SUM(coal_from_manejo_mt) AS coal_manejo, SUM(coal_from_ogboyaga_mt) AS coal_ogboyaga,
               SUM(total_coal_stocked_mt) AS total_stocked, SUM(bcm_excavated_bcm) AS bcm_excavated,
               SUM(coal_dispatched_mt) AS coal_dispatched
        FROM weekly_manual_metrics WHERE {where_clause} AND site = %(site)s""", p) or {}

def fetch_coal(where_clause, site_val):
    p = params.copy(); p["site"] = site_val
    return fetch_one(f"""
        SELECT SUM(wci.stock_out_qty) AS stock_out_qty, SUM(wci.stock_out_amount_ngn) AS stock_out_ngn,
               SUM(wci.stock_balance_qty) AS balance_qty, SUM(wci.balance_amount_ngn) AS balance_ngn
        FROM weekly_coal_inventory wci WHERE {where_clause} AND wci.site = %(site)s""", p) or {}

def fetch_diesel(where_clause, site_val):
    p = params.copy(); p["site"] = site_val
    return fetch_one(f"""
        SELECT SUM(du.litres) AS total, SUM(du.litres) FILTER(WHERE du.is_haulage) AS haulage,
               SUM(du.litres) FILTER(WHERE NOT du.is_haulage) AS non_haulage
        FROM {DIESEL_SOURCE_SQL} du WHERE {where_clause} AND du.site = %(site)s""", p) or {}

def fetch_diesel_breakdown(where_clause, site_val):
    p = params.copy(); p["site"] = site_val
    return fetch_one(f"""
        SELECT 
            SUM(du.litres) FILTER(WHERE UPPER(TRIM(du.operation_type)) IN ('COAL MINING', 'COAL LOADING', 'OB OPERATION', 'OVERBURDEN OPERATION', 'COAL MINNING')) AS internal_diesel,
            SUM(du.litres) FILTER(WHERE UPPER(TRIM(du.operation_type)) LIKE '%%COAL MINING%%' OR UPPER(TRIM(du.operation_type)) LIKE '%%COAL MINNING%%') AS coal_mining,
            SUM(du.litres) FILTER(WHERE UPPER(TRIM(du.operation_type)) LIKE '%%LOCAL MINER%%') AS local_miners,
            SUM(du.litres) FILTER(WHERE UPPER(TRIM(du.operation_type)) LIKE '%%OB OPERATION%%' OR UPPER(TRIM(du.operation_type)) LIKE '%%OVERBURDEN%%') AS overburden
        FROM {DIESEL_SOURCE_SQL} du
        WHERE {where_clause} AND du.site = %(site)s
    """, p) or {}

def fetch_site_req(where_clause, site_val):
    if not has_req_table:
        return {}
    p = params.copy(); p["site"] = site_val
    return fetch_one(f"""
        SELECT
            COALESCE(SUM(req.amount_incl_vat_ngn), 0) AS total_approved,
            COALESCE(SUM(req.amount_paid_ngn), 0)     AS total_paid,
            COALESCE(SUM(req.outstanding_ngn), 0)     AS total_outstanding,
            COALESCE(SUM(req.amount_incl_vat_ngn) FILTER (WHERE req.item_service = 'Diesel'), 0) AS diesel_spend,
            COUNT(DISTINCT req.req_no)                AS unique_reqs,
            COUNT(*)                                  AS line_items
        FROM requisitions req
        WHERE {where_clause} AND req.site = %(site)s
    """, p) or {}

cur_m_wh, prv_m_wh = get_query_conditions("")
cur_c_wh, prv_c_wh = get_query_conditions("wci.")
cur_d_wh, prv_d_wh = get_query_conditions("du.")
cur_r_wh, prv_r_wh = get_query_conditions("req.")

trcm_m = fetch_manual(cur_m_wh, 'TRCM'); ptrcm_m = fetch_manual(prv_m_wh, 'TRCM')
trcm_c = fetch_coal(cur_c_wh, 'TRCM');   ptrcm_c = fetch_coal(prv_c_wh, 'TRCM')
trcm_d = fetch_diesel(cur_d_wh, 'TRCM'); ptrcm_d = fetch_diesel(prv_d_wh, 'TRCM')
trcm_di = fetch_diesel_breakdown(cur_d_wh, 'TRCM'); ptrcm_di = fetch_diesel_breakdown(prv_d_wh, 'TRCM')
trcm_r = fetch_site_req(cur_r_wh, 'TRCM'); ptrcm_r = fetch_site_req(prv_r_wh, 'TRCM')

ifcm_m = fetch_manual(cur_m_wh, 'IFCM'); pifcm_m = fetch_manual(prv_m_wh, 'IFCM')
ifcm_c = fetch_coal(cur_c_wh, 'IFCM');   pifcm_c = fetch_coal(prv_c_wh, 'IFCM')
ifcm_d = fetch_diesel(cur_d_wh, 'IFCM'); pifcm_d = fetch_diesel(prv_d_wh, 'IFCM')
ifcm_di = fetch_diesel_breakdown(cur_d_wh, 'IFCM'); pifcm_di = fetch_diesel_breakdown(prv_d_wh, 'IFCM')
ifcm_r = fetch_site_req(cur_r_wh, 'IFCM'); pifcm_r = fetch_site_req(prv_r_wh, 'IFCM')

# ════════════════════════════════════════════════════════════════════════════
# BADGE & TABS SETUP
# ════════════════════════════════════════════════════════════════════════════
sel_we = selected_ws + pd.Timedelta(days=6)
if view_mode == "WoW":
    badge = f'<span class="week-badge">📅 {selected_ws.strftime("%d %b %Y")} → {sel_we.strftime("%d %b %Y")}</span>'
    if has_prev: badge += f'<span class="week-badge week-badge-prev">vs {prev_ws.strftime("%d %b %Y")}</span>'
elif view_mode == "MoM":
    badge = (
        f'<span class="week-badge">📅 {cur_month_start.strftime("%B %Y")} '
        f'({cur_month_start.strftime("%d %b")} – {cur_month_end.strftime("%d %b %Y")})</span>'
        f'<span class="week-badge week-badge-prev">vs {prev_month_start.strftime("%B %Y")}</span>'
    )
elif view_mode == "YTD":
    badge = f'<span class="week-badge week-badge-ytd">📅 YTD — 1 Jan {selected_ws.year} → {params["diesel_end"].strftime("%d %b %Y")}</span>'
elif view_mode == "YoY":
    badge = f'<span class="week-badge week-badge-ytd">📅 YTD ({selected_ws.year})</span><span class="week-badge week-badge-prev">vs YTD ({selected_ws.year - 1})</span>'

st.markdown(badge, unsafe_allow_html=True)
st.markdown("<div style='margin-bottom:12px;'></div>", unsafe_allow_html=True)

tab_sum, tab_trcm, tab_ifcm, tab_req = st.tabs([
    "📊 TRCM vs IFCM Summary",
    "⛏️ TRCM Details",
    "🚜 IFCM Details",
    "💰 Requisitions",
])

# ════════════════════════════════════════════════════════════════════════════
# KPI HTML HELPERS
# ════════════════════════════════════════════════════════════════════════════
def delta_html(cur_val, prv_val):
    if view_mode == "YTD": return '<span class="kpi-ytd-badge">YTD TOTAL</span>'
    if prv_val is None: return '<div class="kpi-delta-flat">— no prior data</div>'
    diff = float(cur_val or 0) - float(prv_val)
    base = float(prv_val)
    pct  = (diff / base * 100) if base else 0
    sign = "▲" if diff >= 0 else "▼"
    cls  = "kpi-delta-up" if diff >= 0 else "kpi-delta-down"
    return f'<div class="{cls}">{sign} {abs(diff):,.1f} <span style="opacity:.7;font-weight:500">({abs(pct):.1f}%)</span></div>'

def kpi(col, label, val, unit="", prev=None, prefix="", is_ifcm=False):
    val_f = float(val or 0)
    fmt   = f"{prefix}{val_f:,.0f}" if prefix == "₦" else f"{prefix}{val_f:,.1f}"
    prev_html = ""
    if prev is not None and view_mode != "YTD":
        prev_f = float(prev)
        p_fmt = f"{prefix}{prev_f:,.0f}" if prefix == "₦" else f"{prefix}{prev_f:,.1f}"
        prev_html = f'<div class="kpi-prev-value">Prev: {p_fmt} {unit}</div>'

    extra_class = " kpi-wrap-ifcm" if is_ifcm else ""
    if view_mode in ["YTD", "YoY"]: extra_class += " kpi-wrap-ytd"
    
    col.markdown(
        f'<div class="kpi-wrap{extra_class}">'
        f'<div class="kpi-label">{label}</div>'
        f'<div class="kpi-value">{fmt}<span class="kpi-unit">{unit}</span></div>'
        f'{prev_html}{delta_html(val, prev)}</div>',
        unsafe_allow_html=True,
    )

def calc_di(di_dict, m_dict):
    d = float(di_dict.get("internal_diesel") or 0)
    c = float(m_dict.get("coal_mined") or 0)
    return (d / c) if c > 0 else 0.0

def vline(fig, col_name, df):
    if view_mode == "WoW" and not df.empty and selected_ws in df[col_name].values:
        fig.add_vline(x=str(selected_ws), line_dash="dot", line_color="#E63329", line_width=1.5, opacity=0.7)

def format_week_range(ws_val):
    if isinstance(ws_val, str):
        ws_dt = pd.to_datetime(ws_val).date()
    else:
        ws_dt = ws_val
    we_dt = ws_dt + timedelta(days=6)
    return f"{ws_dt.strftime('%d/%m/%Y')}-{we_dt.strftime('%d/%m/%Y')}"

# ════════════════════════════════════════════════════════════════════════════
# HELPER: RENDER SITE SPECIFIC TAB
# ════════════════════════════════════════════════════════════════════════════
def render_site_tab(site_name, cur_m, prv_m, cur_c, prv_c, cur_d, prv_d, cur_di, prv_di, cur_r=None, prv_r=None):
    cur_r = cur_r or {}
    prv_r = prv_r or {}
    is_ifcm = (site_name == "IFCM")
    pie_label = {"WoW": "This Week", "MoM": cur_month_start.strftime("%B %Y"), "YoY": "YTD vs Last Year"}.get(view_mode, "YTD")

    def should_show(label, val, prev):
        if not is_ifcm:
            return True
        val_f = float(val or 0)
        prv_f = float(prev or 0)
        mandatory = ["Coal Mined", "Total Coal Stocked", "BCM Excavated", "Coal Sold (Stock Out)", "Sales Revenue", "Total Diesel Used"]
        return val_f > 0 or prv_f > 0 or label in mandatory

    # 1. Dynamic KPI Grid
    kpi_groups = [
        ("Coal Production & Sourcing", [
            ("Coal Mined", cur_m.get("coal_mined"), "MT", prv_m.get("coal_mined"), ""),
            ("Coal — Local Miners", cur_m.get("coal_local"), "MT", prv_m.get("coal_local"), ""),
            ("Coal — High Wall", cur_m.get("coal_highwall"), "MT", prv_m.get("coal_highwall"), ""),
            ("BCM Excavated", cur_m.get("bcm_excavated"), "BCM", prv_m.get("bcm_excavated"), ""),
            ("Coal from IFCM", cur_m.get("coal_from_ifcm"), "MT", prv_m.get("coal_from_ifcm"), ""),
            ("Coal from Manejo", cur_m.get("coal_manejo"), "MT", prv_m.get("coal_manejo"), ""),
            ("Coal from Ogboyaga", cur_m.get("coal_ogboyaga"), "MT", prv_m.get("coal_ogboyaga"), ""),
            ("Total Coal Stocked", cur_m.get("total_stocked"), "MT", prv_m.get("total_stocked"), ""),
        ]),
        ("Sales & Inventory", [
            ("Coal Sold (Stock Out)", cur_c.get("stock_out_qty"), "MT", prv_c.get("stock_out_qty"), ""),
            ("Sales Revenue", cur_c.get("stock_out_ngn"), "", prv_c.get("stock_out_ngn"), "₦"),
            ("Closing Stock Balance", cur_c.get("balance_qty"), "MT", prv_c.get("balance_qty"), ""),
            ("Stock Balance Value", cur_c.get("balance_ngn"), "", prv_c.get("balance_ngn"), "₦"),
        ]),
        ("Diesel Consumption", [
            ("Total Diesel Used", cur_d.get("total"), "L", prv_d.get("total"), ""),
            ("Haulage Diesel", cur_d.get("haulage"), "L", prv_d.get("haulage"), ""),
            ("Mining Diesel / Ton", calc_di(cur_di, cur_m), "L/MT", calc_di(prv_di, prv_m) if prv_m.get("coal_mined") else None, ""),
            ("Coal Mining Diesel", cur_di.get("coal_mining"), "L", prv_di.get("coal_mining"), ""),
            ("Overburden Diesel", cur_di.get("overburden"), "L", prv_di.get("overburden"), ""),
            ("Local Miners Diesel", cur_di.get("local_miners"), "L", prv_di.get("local_miners"), ""),
        ])
    ]

    # Compact Spend & Cost Efficiency block (when requisition data is loaded)
    if has_req_table and (float(cur_r.get("total_approved") or 0) > 0 or float(prv_r.get("total_approved") or 0) > 0):
        cur_app = float(cur_r.get("total_approved") or 0)
        prv_app = float(prv_r.get("total_approved") or 0) if prv_r else None
        cur_mined = float(cur_m.get("coal_mined") or 0)
        prv_mined = float(prv_m.get("coal_mined") or 0)
        cur_cost_mt = (cur_app / cur_mined) if cur_mined > 0 else 0.0
        prv_cost_mt = (prv_app / prv_mined) if (prv_app is not None and prv_mined > 0) else None

        cur_sold = float(cur_c.get("stock_out_qty") or 0)
        prv_sold = float(prv_c.get("stock_out_qty") or 0)
        cur_cost_sold = (cur_app / cur_sold) if cur_sold > 0 else 0.0
        prv_cost_sold = (prv_app / prv_sold) if (prv_app is not None and prv_sold > 0) else None

        cur_pay_rate = (float(cur_r.get("total_paid") or 0) / cur_app * 100) if cur_app > 0 else 0.0
        prv_pay_rate = (
            (float(prv_r.get("total_paid") or 0) / prv_app * 100)
            if (prv_app is not None and prv_app > 0) else None
        )

        kpi_groups.append((
            "Spend & Cost Efficiency (Requisitions)",
            [
                ("Approved Spend", cur_r.get("total_approved"), "", prv_r.get("total_approved"), "₦"),
                ("Amount Paid", cur_r.get("total_paid"), "", prv_r.get("total_paid"), "₦"),
                ("Outstanding Balance", cur_r.get("total_outstanding"), "", prv_r.get("total_outstanding"), "₦"),
                ("Payment Settlement Rate", cur_pay_rate, "%", prv_pay_rate, ""),
                ("Cost / MT Mined", cur_cost_mt, "/MT", prv_cost_mt, "₦"),
                ("Cost / MT Sold", cur_cost_sold, "/MT", prv_cost_sold, "₦"),
                ("Diesel Req. Spend", cur_r.get("diesel_spend"), "", prv_r.get("diesel_spend"), "₦"),
                ("Unique Requisitions", cur_r.get("unique_reqs"), "reqs", prv_r.get("unique_reqs"), ""),
            ],
        ))

    for section_title, items in kpi_groups:
        visible_items = [item for item in items if should_show(item[0], item[1], item[3])]
        if not visible_items:
            continue
            
        st.markdown(f'<div class="sec-hdr">{section_title}</div>', unsafe_allow_html=True)
        
        for i in range(0, len(visible_items), 4):
            batch = visible_items[i:i+4]
            cols = st.columns(4)
            for col_idx, (label, val, unit, prev, prefix) in enumerate(batch):
                kpi(cols[col_idx], label, val, unit, prev, prefix, is_ifcm=is_ifcm)

    # 2. Query Site Dataframes for Charts
    p_site = params.copy()
    p_site["site"] = site_name

    df_m = pd.DataFrame(fetch_all(f"""
        SELECT week_start_date, SUM(coal_mined_mt) AS coal_mined, SUM(bcm_excavated_bcm) AS bcm_excavated
        FROM weekly_manual_metrics WHERE week_start_date >= DATE_TRUNC('year', %(ws)s::date) AND week_start_date <= CURRENT_DATE AND site = %(site)s
        GROUP BY week_start_date ORDER BY week_start_date""", p_site))

    df_c = pd.DataFrame(fetch_all(f"""
        SELECT wci.week_start_date, SUM(wci.stock_out_qty) AS stock_out_qty, SUM(wci.stock_out_amount_ngn) AS stock_out_ngn
        FROM weekly_coal_inventory wci WHERE wci.week_start_date >= DATE_TRUNC('year', %(ws)s::date) AND wci.week_start_date <= CURRENT_DATE AND wci.site = %(site)s
        GROUP BY wci.week_start_date ORDER BY wci.week_start_date""", p_site))

    df_d = pd.DataFrame(fetch_all(f"""
        SELECT (du.dispensed_date - INTERVAL '1 day' * EXTRACT(DOW FROM du.dispensed_date)::integer)::date AS week_start,
               SUM(du.litres) FILTER(WHERE du.is_haulage) AS haulage, SUM(du.litres) FILTER(WHERE NOT du.is_haulage) AS non_haulage
        FROM {DIESEL_SOURCE_SQL} du WHERE du.dispensed_date >= DATE_TRUNC('year', %(ws)s::date) AND du.dispensed_date <= LEAST(%(ws)s::date + 6, (DATE_TRUNC('year', %(ws)s::date) + INTERVAL '1 year - 1 day')::date) AND du.site = %(site)s
        GROUP BY 1 ORDER BY 1""", p_site))

    # DieselStock Weekly summary visuals use the selected week, independent of
    # the KPI comparison mode, mirroring the workbook's Weekly summary sheet.
    df_d_activity = pd.DataFrame(fetch_all("""
        SELECT COALESCE(NULLIF(TRIM(activity_code_raw), ''), operation_type) AS activity,
               SUM(litres) AS litres, COUNT(*) AS fills
        FROM diesel_dispensing_log
        WHERE site = %(site)s
          AND dispensed_date BETWEEN %(ws)s AND %(ws)s::date + 6
        GROUP BY 1 ORDER BY litres DESC
    """, p_site))
    df_d_class = pd.DataFrame(fetch_all("""
        SELECT COALESCE(NULLIF(TRIM(equipment_class), ''), 'Unassigned') AS equipment_class,
               SUM(litres) AS litres, COUNT(*) AS fills
        FROM diesel_dispensing_log
        WHERE site = %(site)s
          AND dispensed_date BETWEEN %(ws)s AND %(ws)s::date + 6
        GROUP BY 1 ORDER BY litres DESC
    """, p_site))
    diesel_stock = fetch_one("""
        SELECT opening_dip_litres, received_litres, dispensed_log_litres,
               book_closing_litres, closing_dip_litres, variance_litres,
               variance_percent
        FROM diesel_weekly_summary
        WHERE site = %(site)s AND week_start_date = %(ws)s
    """, p_site) or {}

    # 3. Detailed Analytics Section Title
    st.markdown(f'<div class="sec-hdr">Detailed Analytics — {site_name}</div>', unsafe_allow_html=True)

    if not df_d_activity.empty or not df_d_class.empty or diesel_stock:
        st.markdown(
            '<div class="sec-hdr">⛽ DieselStock Weekly Summary</div>',
            unsafe_allow_html=True,
        )
        st.caption(
            f"Selected week: {selected_ws.strftime('%d %b %Y')} to "
            f"{(selected_ws + timedelta(days=6)).strftime('%d %b %Y')}"
        )

        if diesel_stock:
            stock_metrics = [
                ("Opening dip", diesel_stock.get("opening_dip_litres"), "L"),
                ("Received", diesel_stock.get("received_litres"), "L"),
                ("Dispensed", diesel_stock.get("dispensed_log_litres"), "L"),
                ("Book closing", diesel_stock.get("book_closing_litres"), "L"),
                ("Closing dip", diesel_stock.get("closing_dip_litres"), "L"),
                ("Variance", diesel_stock.get("variance_litres"), "L"),
            ]
            metric_cols = st.columns(6)
            for metric_col, (label, value, unit) in zip(metric_cols, stock_metrics):
                display = "—" if value is None else f"{float(value):,.0f} {unit}"
                metric_col.metric(label, display)
            variance_pct = diesel_stock.get("variance_percent")
            if variance_pct is not None:
                st.caption(f"Physical stock variance: {float(variance_pct):.1%} of dispensed fuel")

        activity_col, class_col = st.columns(2)
        with activity_col:
            st.markdown(
                '<div style="color:#94a3b8;font-size:12px;font-weight:600;">'
                'Litres by Activity</div>', unsafe_allow_html=True,
            )
            if not df_d_activity.empty:
                df_d_activity["litres"] = df_d_activity["litres"].astype(float)
                fig_activity = go.Figure(go.Bar(
                    x=df_d_activity["litres"], y=df_d_activity["activity"],
                    orientation="h", marker_color=TEAL,
                    customdata=df_d_activity["fills"],
                    hovertemplate="<b>%{y}</b><br>%{x:,.0f} L<br>%{customdata} fills<extra></extra>",
                ))
                fig_activity.update_layout(
                    **LAY, height=max(300, 28 * len(df_d_activity)),
                    xaxis_title="Litres", yaxis_title="", yaxis_autorange="reversed",
                )
                st.plotly_chart(fig_activity, use_container_width=True)
            else:
                st.markdown('<div class="no-data">No new-template activity data.</div>', unsafe_allow_html=True)

        with class_col:
            st.markdown(
                '<div style="color:#94a3b8;font-size:12px;font-weight:600;">'
                'Litres and Fills by Equipment Class</div>', unsafe_allow_html=True,
            )
            if not df_d_class.empty:
                df_d_class["litres"] = df_d_class["litres"].astype(float)
                fig_class = go.Figure(go.Bar(
                    x=df_d_class["litres"], y=df_d_class["equipment_class"],
                    orientation="h", marker_color=AMBER,
                    customdata=df_d_class["fills"],
                    text=df_d_class["fills"].map(lambda value: f"{value} fills"),
                    textposition="outside",
                    hovertemplate="<b>%{y}</b><br>%{x:,.0f} L<br>%{customdata} fills<extra></extra>",
                ))
                fig_class.update_layout(
                    **LAY, height=max(300, 28 * len(df_d_class)),
                    xaxis_title="Litres", yaxis_title="", yaxis_autorange="reversed",
                )
                st.plotly_chart(fig_class, use_container_width=True)
            else:
                st.markdown('<div class="no-data">No new-template class data.</div>', unsafe_allow_html=True)

    # 4. Charts: Row 1 (Pie Charts)
    c1, c2 = st.columns(2)
    with c1:
        st.markdown(f'<div style="color:#94a3b8;font-size:12px;font-weight:600;margin-bottom:6px;">Coal Sourcing Breakdown — {pie_label}</div>', unsafe_allow_html=True)
        src = {
            "Mined": float(cur_m.get("coal_mined") or 0),
            "Local": float(cur_m.get("coal_local") or 0),
            "High Wall": float(cur_m.get("coal_highwall") or 0),
            "IFCM": float(cur_m.get("coal_from_ifcm") or 0),
            "Manejo": float(cur_m.get("coal_manejo") or 0),
            "Ogboyaga": float(cur_m.get("coal_ogboyaga") or 0),
        }
        src = {k: v for k, v in src.items() if v > 0}
        if src:
            fig1 = go.Figure(go.Pie(
                labels=list(src.keys()), values=list(src.values()), hole=0.52,
                marker=dict(colors=[BRAND, BLUE, GREEN, AMBER, PURPLE, TEAL], line=dict(color="#1e2130", width=2)),
                textinfo="label+percent", textfont=dict(size=11, color="#e2e8f0"),
                hovertemplate="<b>%{label}</b><br>%{value:,.1f} MT<br>%{percent}<extra></extra>",
            ))
            fig1.update_layout(**LAY, height=300, annotations=[dict(text=f"<b>{sum(src.values()):,.0f}</b><br><span style='font-size:10px'>MT</span>", x=0.5, y=0.5, showarrow=False, font=dict(color="#f1f5f9", size=14))])
            st.plotly_chart(fig1, use_container_width=True)
        else:
            st.markdown('<div class="no-data">No sourcing data available.</div>', unsafe_allow_html=True)

    with c2:
        st.markdown(f'<div style="color:#94a3b8;font-size:12px;font-weight:600;margin-bottom:6px;">Diesel Split — {pie_label}</div>', unsafe_allow_html=True)
        tot_d = float(cur_d.get("total") or 0)
        h_d = float(cur_d.get("haulage") or 0)
        nh_d = float(cur_d.get("non_haulage") or 0)
        if tot_d > 0:
            fig2 = go.Figure(go.Pie(
                labels=["Haulage", "Non-Haulage"], values=[h_d, nh_d], hole=0.55,
                marker=dict(colors=[TEAL, AMBER], line=dict(color="#1e2130", width=2)),
                texttemplate="<b>%{label}</b><br>%{percent}", textfont=dict(size=11, color="#e2e8f0"),
                hovertemplate="<b>%{label}</b><br>%{value:,.0f} L (%{percent})<extra></extra>",
            ))
            fig2.update_layout(**LAY, height=300, annotations=[dict(text=f"<b>{tot_d:,.0f}</b><br><span>L total</span>", x=0.5, y=0.5, showarrow=False, font=dict(color="#f1f5f9", size=13))])
            st.plotly_chart(fig2, use_container_width=True)
        else:
            st.markdown('<div class="no-data">No diesel data available.</div>', unsafe_allow_html=True)

    # 5. Charts: Row 2 (Sales & Stripping Ratio)
    c3, c4 = st.columns(2)
    with c3:
        st.markdown('<div style="color:#94a3b8;font-size:12px;font-weight:600;margin-bottom:6px;">Weekly Sales Revenue (₦)</div>', unsafe_allow_html=True)
        if not df_c.empty:
            fig3 = go.Figure()
            fig3.add_scatter(x=df_c["week_start_date"], y=df_c["stock_out_ngn"].astype(float), mode="lines+markers", fill="tozeroy", fillcolor="rgba(230,51,41,0.12)", line=dict(color=BRAND, width=2), marker=dict(size=6, color=BRAND, line=dict(color="#1e2130", width=1)), name="Sales ₦", hovertemplate="₦%{y:,.0f}<extra></extra>")
            vline(fig3, "week_start_date", df_c)
            fig3.update_layout(**LAY, height=300, xaxis_title="Week", yaxis_title="₦", yaxis_tickformat=",.0f")
            st.plotly_chart(fig3, use_container_width=True)
        else:
            st.markdown('<div class="no-data">No sales revenue history yet.</div>', unsafe_allow_html=True)

    with c4:
        st.markdown('<div style="color:#94a3b8;font-size:12px;font-weight:600;margin-bottom:6px;">Weekly Stripping Ratio Trend (BCM / MT)</div>', unsafe_allow_html=True)
        st.info("💡 **Stripping Ratio (BCM/MT):** Measures waste moved per ton of coal mined. A higher bar means more overburden was moved relative to coal output.")
        
        if not df_m.empty:
            df_m["coal_mined"] = df_m["coal_mined"].fillna(0).astype(float)
            df_m["bcm_excavated"] = df_m["bcm_excavated"].fillna(0).astype(float)
            df_m["stripping_ratio"] = np.where(df_m["coal_mined"] > 0, df_m["bcm_excavated"] / df_m["coal_mined"], 0)
            
            fig4 = go.Figure()
            fig4.add_bar(x=df_m["week_start_date"], y=df_m["stripping_ratio"], marker_color=PURPLE, opacity=0.75, name="Ratio", hovertemplate="%{y:,.2f} BCM/MT<extra></extra>")
            
            if len(df_m) > 1:
                x_numeric = np.arange(len(df_m))
                y_data = df_m["stripping_ratio"].values
                z = np.polyfit(x_numeric, y_data, 1) 
                p = np.poly1d(z)
                fig4.add_scatter(x=df_m["week_start_date"], y=p(x_numeric), mode="lines", name="Trend", line=dict(color="#f87171", width=2.5, dash="dash"), hoverinfo="skip")
            
            vline(fig4, "week_start_date", df_m)
            fig4.update_layout(**LAY, height=300, xaxis_title="Week", yaxis_title="BCM / MT", showlegend=False)
            st.plotly_chart(fig4, use_container_width=True)
        else:
            st.markdown('<div class="no-data">No stripping ratio history yet.</div>', unsafe_allow_html=True)

    # 6. Charts: Row 3 (Diesel Consumption & Cumulative Sales)
    c5, c6 = st.columns(2)
    with c5:
        st.markdown('<div style="color:#94a3b8;font-size:12px;font-weight:600;margin-bottom:6px;">Weekly Diesel Consumption</div>', unsafe_allow_html=True)
        if not df_d.empty:
            fig5 = go.Figure()
            fig5.add_bar(x=df_d["week_start"], y=df_d["haulage"].astype(float), name="Haulage", marker_color=TEAL, opacity=0.9, hovertemplate="<b>Haulage</b><br>%{y:,.0f} L<extra></extra>")
            fig5.add_bar(x=df_d["week_start"], y=df_d["non_haulage"].astype(float), name="Non-Haulage", marker_color=AMBER, opacity=0.9, hovertemplate="<b>Non-Haulage</b><br>%{y:,.0f} L<extra></extra>")
            vline(fig5, "week_start", df_d)
            fig5.update_layout(**LAY, height=300, barmode="stack", xaxis_title="Week", yaxis_title="Litres", yaxis_tickformat=",.0f")
            st.plotly_chart(fig5, use_container_width=True)
        else:
            st.markdown('<div class="no-data">No diesel history yet.</div>', unsafe_allow_html=True)

    with c6:
        st.markdown(f'<div style="color:#94a3b8;font-size:12px;font-weight:600;margin-bottom:6px;">Cumulative Coal Sold — YTD ({selected_ws.year}) (MT)</div>', unsafe_allow_html=True)
        if not df_c.empty:
            df_c["cum_sold"] = df_c["stock_out_qty"].astype(float).cumsum()
            fig6 = go.Figure()
            fig6.add_scatter(x=df_c["week_start_date"], y=df_c["cum_sold"], mode="lines+markers", fill="tozeroy", fillcolor="rgba(52,211,153,0.15)", line=dict(color=GREEN, width=2.5), marker=dict(size=6, color=GREEN, line=dict(color="#1e2130", width=1)), name="Cum. Sold", hovertemplate="%{y:,.1f} MT<extra></extra>")
            vline(fig6, "week_start_date", df_c)
            fig6.update_layout(**LAY, height=300, xaxis_title="Week", yaxis_title="Cumulative MT", yaxis_tickformat=",.0f")
            st.plotly_chart(fig6, use_container_width=True)
        else:
            st.markdown('<div class="no-data">No cumulative sales history yet.</div>', unsafe_allow_html=True)

    # 7. Split Section: BCM vs Coal Mined Scatterplot (50%) + Low Efficiency Table (50%)
    st.markdown('<div class="sec-hdr">🎯 Mining Efficiency Matrix — BCM vs Coal Mined</div>', unsafe_allow_html=True)
    st.info("📌 **Efficiency Matrix:** Compares total BCM excavated (horizontal X-axis) against Coal Mined in MT (vertical Y-axis). **Red points indicate low-efficiency weeks** with high overburden stripping relative to coal recovered (high stripping ratio).")

    if not df_m.empty:
        df_m["coal_mined"] = df_m["coal_mined"].fillna(0).astype(float)
        df_m["bcm_excavated"] = df_m["bcm_excavated"].fillna(0).astype(float)
        df_m["stripping_ratio"] = np.where(df_m["coal_mined"] > 0, df_m["bcm_excavated"] / df_m["coal_mined"], 0)
        df_m["week_range_str"] = df_m["week_start_date"].apply(format_week_range)

        # Flag high stripping ratio weeks (e.g., SR >= 75th percentile or SR > 8.0)
        sr_threshold = df_m["stripping_ratio"].quantile(0.75) if len(df_m) > 4 else 8.0
        colors = ["#f87171" if sr >= sr_threshold and sr > 0 else "#60a5fa" for sr in df_m["stripping_ratio"]]
        sizes = [14 if sr >= sr_threshold and sr > 0 else 9 for sr in df_m["stripping_ratio"]]

        col_scat, col_tbl = st.columns(2)

        with col_scat:
            st.markdown('<div style="color:#94a3b8;font-size:12px;font-weight:600;margin-bottom:6px;">Scatterplot (50% Width)</div>', unsafe_allow_html=True)
            fig_scatter = go.Figure()
            fig_scatter.add_trace(go.Scatter(
                x=df_m["bcm_excavated"],
                y=df_m["coal_mined"],
                mode="markers+text",
                marker=dict(
                    size=sizes,
                    color=colors,
                    line=dict(width=1.5, color="#1e2130")
                ),
                text=[f"SR: {sr:.1f}" if sr >= sr_threshold and sr > 0 else "" for sr in df_m["stripping_ratio"]],
                textposition="top center",
                textfont=dict(color="#f87171", size=10, family="Inter, sans-serif"),
                customdata=np.stack((
                    df_m["week_range_str"],
                    df_m["stripping_ratio"]
                ), axis=-1),
                hovertemplate=(
                    "<b>📅 Period: %{customdata[0]}</b><br><br>" +
                    "⛏️ <b>Coal Mined:</b> %{y:,.1f} MT<br>" +
                    "🚜 <b>BCM Excavated:</b> %{x:,.0f} BCM<br>" +
                    "📊 <b>Stripping Ratio:</b> %{customdata[1]:,.2f} BCM/MT" +
                    "<extra></extra>"
                )
            ))

            fig_scatter.update_layout(
                **LAY,
                height=380,
                xaxis_title="BCM Excavated",
                yaxis_title="Coal Mined (MT)",
                showlegend=False
            )
            st.plotly_chart(fig_scatter, use_container_width=True)

        with col_tbl:
            st.markdown('<div style="color:#94a3b8;font-size:12px;font-weight:600;margin-bottom:6px;">⚠️ Flagged Low-Efficiency Weeks</div>', unsafe_allow_html=True)
            df_low = df_m[(df_m["stripping_ratio"] >= sr_threshold) & (df_m["stripping_ratio"] > 0)].copy()
            df_low = df_low.sort_values(by="stripping_ratio", ascending=False)

            if not df_low.empty:
                rows_html = "".join([
                    f'<tr style="background:{"#1a1d27" if i % 2 == 0 else "#161824"};">'
                    f'<td style="padding:8px 12px;font-weight:600;color:#f87171;">{row["week_range_str"]}</td>'
                    f'<td style="padding:8px 12px;text-align:right;color:#f1f5f9;">{row["coal_mined"]:,.1f} MT</td>'
                    f'<td style="padding:8px 12px;text-align:right;color:#f1f5f9;">{row["bcm_excavated"]:,.0f} BCM</td>'
                    f'<td style="padding:8px 12px;text-align:right;font-weight:800;color:#f87171;">{row["stripping_ratio"]:,.2f}</td></tr>'
                    for i, (_, row) in enumerate(df_low.iterrows())
                ])
                st.markdown(f"""
                    <div style="overflow-y:auto;max-height:340px;border-radius:10px;border:1px solid #2a2d3a;margin-top:6px;">
                      <table style="width:100%;border-collapse:collapse;font-size:12px;font-family:Inter,sans-serif;">
                        <thead>
                          <tr style="background:#252836;position:sticky;top:0;z-index:1;">
                            <th style="padding:8px 12px;text-align:left;color:#64748b;font-size:10px;font-weight:700;text-transform:uppercase;">Period</th>
                            <th style="padding:8px 12px;text-align:right;color:#64748b;font-size:10px;font-weight:700;text-transform:uppercase;">Coal Mined</th>
                            <th style="padding:8px 12px;text-align:right;color:#64748b;font-size:10px;font-weight:700;text-transform:uppercase;">BCM Excavated</th>
                            <th style="padding:8px 12px;text-align:right;color:#64748b;font-size:10px;font-weight:700;text-transform:uppercase;">Stripping Ratio</th>
                          </tr>
                        </thead>
                        <tbody>{rows_html}</tbody>
                      </table>
                    </div>
                """, unsafe_allow_html=True)
            else:
                st.markdown('<div class="no-data">No low-efficiency weeks flagged for this period.</div>', unsafe_allow_html=True)
    else:
        st.markdown('<div class="no-data">No BCM vs. Coal Mining data available yet.</div>', unsafe_allow_html=True)

    # 8. Equipment Diesel Table
    st.markdown('<div class="sec-hdr">🚜 Equipment Diesel Usage</div>', unsafe_allow_html=True)
    df_eq = pd.DataFrame(fetch_all(f"""
        SELECT COALESCE(NULLIF(TRIM(du.equipment_name), ''), 'UNASSIGNED') AS equipment, COALESCE(NULLIF(TRIM(du.equipment_type),''), 'UNKNOWN') AS equipment_type, SUM(du.litres) AS litres
        FROM {DIESEL_SOURCE_SQL} du WHERE {cur_d_wh} AND du.site = %(site)s
        GROUP BY du.equipment_name, du.equipment_type ORDER BY litres DESC""", p_site))

    if not df_eq.empty:
        df_eq["litres"] = pd.to_numeric(df_eq["litres"], errors="coerce").fillna(0.0)
        df_eq = df_eq[df_eq["equipment"].notna() & (df_eq["equipment"].str.strip() != "")]
        usage_col = "Diesel Usage YTD (L)" if view_mode == "YTD" else "Diesel Usage — Current Period (L)"
        
        df_disp = df_eq.rename(columns={"equipment": "Equipment ID", "equipment_type": "Equipment Type", "litres": usage_col}).copy()
        df_disp[usage_col] = df_disp[usage_col].apply(lambda x: f"{x:,.0f}")

        sq = st.text_input("🔍 Search equipment or type", placeholder="Type to filter...", key=f"search_{site_name}")
        df_f = df_disp[df_disp.astype(str).apply(lambda row: sq.lower() in ' '.join(row).lower(), axis=1)] if sq else df_disp

        col_dl, col_info = st.columns([1, 4])
        with col_dl:
            st.download_button("📥 Download CSV", data=df_f.to_csv(index=False), file_name=f"{site_name}_diesel_{view_mode}.csv", mime="text/csv", key=f"dl_{site_name}")
        with col_info:
            st.markdown(f'<div style="color:#94a3b8;font-size:12px;padding-top:8px;">{len(df_f)} of {len(df_disp)} records</div>', unsafe_allow_html=True)

        if not df_f.empty:
            rows_html = "".join([
                f'<tr style="background:{"#1a1d27" if i % 2 == 0 else "#161824"};">'
                f'<td style="padding:8px 14px;font-weight:600;color:#f1f5f9;">{row["Equipment ID"]}</td>'
                f'<td style="padding:8px 14px;color:#94a3b8;">{row["Equipment Type"]}</td>'
                f'<td style="padding:8px 14px;text-align:right;font-weight:700;color:#34d399;font-variant-numeric:tabular-nums;">{row[usage_col]}</td></tr>'
                for i, (_, row) in enumerate(df_f.iterrows())
            ])
            st.markdown(f"""
                <div style="overflow-y:auto;max-height:350px;border-radius:10px;border:1px solid #2a2d3a;margin-top:12px;">
                  <table style="width:100%;border-collapse:collapse;font-size:13px;font-family:Inter,sans-serif;">
                    <thead>
                      <tr style="background:#252836;position:sticky;top:0;z-index:1;">
                        <th style="padding:10px 14px;text-align:left;color:#64748b;font-size:10px;font-weight:700;text-transform:uppercase;letter-spacing:.08em;">Equipment ID</th>
                        <th style="padding:10px 14px;text-align:left;color:#64748b;font-size:10px;font-weight:700;text-transform:uppercase;letter-spacing:.08em;">Equipment Type</th>
                        <th style="padding:10px 14px;text-align:right;color:#64748b;font-size:10px;font-weight:700;text-transform:uppercase;letter-spacing:.08em;">{usage_col}</th>
                      </tr>
                    </thead>
                    <tbody>{rows_html}</tbody>
                  </table>
                </div>
            """, unsafe_allow_html=True)
        else:
            st.markdown('<div class="no-data">No results match your search.</div>', unsafe_allow_html=True)
    else:
        st.markdown('<div class="no-data">No diesel equipment data for the selected period.</div>', unsafe_allow_html=True)

# ════════════════════════════════════════════════════════════════════════════
# TAB 1: SUMMARY (TRCM vs IFCM)
# ════════════════════════════════════════════════════════════════════════════
with tab_sum:
    st.markdown('<div class="sec-hdr">Side-by-Side Executive Summary</div>', unsafe_allow_html=True)
    
    col_t, col_i = st.columns(2)
    with col_t:
        st.markdown("<h4 style='color:#E63329; margin-bottom: 2px;'>⛏️ TRCM Output</h4>", unsafe_allow_html=True)
        t1, t2 = st.columns(2)
        kpi(t1, "Coal Mined", trcm_m.get("coal_mined"), "MT", ptrcm_m.get("coal_mined"))
        kpi(t2, "BCM Excavated", trcm_m.get("bcm_excavated"), "BCM", ptrcm_m.get("bcm_excavated"))
        t3, t4 = st.columns(2)
        kpi(t3, "Total Coal Stocked", trcm_m.get("total_stocked"), "MT", ptrcm_m.get("total_stocked"))
        kpi(t4, "Diesel Consumed", trcm_d.get("total"), "L", ptrcm_d.get("total"))
        t5, t6 = st.columns(2)
        kpi(t5, "Coal Sold", trcm_c.get("stock_out_qty"), "MT", ptrcm_c.get("stock_out_qty"))
        kpi(t6, "Revenue", trcm_c.get("stock_out_ngn"), "", ptrcm_c.get("stock_out_ngn"), prefix="₦")

    with col_i:
        st.markdown("<h4 style='color:#fbbf24; margin-bottom: 2px;'>🚜 IFCM Output</h4>", unsafe_allow_html=True)
        i1, i2 = st.columns(2)
        kpi(i1, "Coal Mined", ifcm_m.get("coal_mined"), "MT", pifcm_m.get("coal_mined"), is_ifcm=True)
        kpi(i2, "BCM Excavated", ifcm_m.get("bcm_excavated"), "BCM", pifcm_m.get("bcm_excavated"), is_ifcm=True)
        i3, i4 = st.columns(2)
        kpi(i3, "Total Coal Stocked", ifcm_m.get("total_stocked"), "MT", pifcm_m.get("total_stocked"), is_ifcm=True)
        kpi(i4, "Diesel Consumed", ifcm_d.get("total"), "L", pifcm_d.get("total"), is_ifcm=True)
        i5, i6 = st.columns(2)
        kpi(i5, "Coal Sold", ifcm_c.get("stock_out_qty"), "MT", pifcm_c.get("stock_out_qty"), is_ifcm=True)
        kpi(i6, "Revenue", ifcm_c.get("stock_out_ngn"), "", pifcm_c.get("stock_out_ngn"), prefix="₦", is_ifcm=True)

    st.markdown('<div class="sec-hdr">Visual Comparison</div>', unsafe_allow_html=True)
    metrics = ["Coal Mined (MT)", "Coal Sold (MT)", "Total Stocked (MT)", "Diesel Used (L)"]
    trcm_vals = [float(trcm_m.get("coal_mined") or 0), float(trcm_c.get("stock_out_qty") or 0), float(trcm_m.get("total_stocked") or 0), float(trcm_d.get("total") or 0)]
    ifcm_vals = [float(ifcm_m.get("coal_mined") or 0), float(ifcm_c.get("stock_out_qty") or 0), float(ifcm_m.get("total_stocked") or 0), float(ifcm_d.get("total") or 0)]
    
    fig_comp = go.Figure(data=[
        go.Bar(name='TRCM', x=metrics, y=trcm_vals, marker_color=BRAND),
        go.Bar(name='IFCM', x=metrics, y=ifcm_vals, marker_color=AMBER)
    ])
    fig_comp.update_layout(**LAY, barmode='group', height=350, yaxis_title="Volume / Litres")
    st.plotly_chart(fig_comp, use_container_width=True)

# ════════════════════════════════════════════════════════════════════════════
# TABS 2 & 3: TRCM & IFCM DETAILS
# ════════════════════════════════════════════════════════════════════════════
with tab_trcm:
    render_site_tab("TRCM", trcm_m, ptrcm_m, trcm_c, ptrcm_c, trcm_d, ptrcm_d, trcm_di, ptrcm_di, trcm_r, ptrcm_r)

with tab_ifcm:
    render_site_tab("IFCM", ifcm_m, pifcm_m, ifcm_c, pifcm_c, ifcm_d, pifcm_d, ifcm_di, pifcm_di, ifcm_r, pifcm_r)

# ════════════════════════════════════════════════════════════════════════════
# TAB 4: REQUISITIONS ANALYSIS (ALL 5 SITES)
# ════════════════════════════════════════════════════════════════════════════
with tab_req:
    if not has_req_table:
        st.markdown(
            '<div class="no-data">⚠️ Requisitions table is not set up yet. '
            'Run <code>python db_setup.py</code> and upload the Requisition Report workbook '
            'via <b>Upload Requisitions</b>.</div>',
            unsafe_allow_html=True,
        )
    else:
        st.markdown('<div class="sec-hdr">Requisitions Analysis — All Sites</div>', unsafe_allow_html=True)

        # Available filter values from DB
        _req_meta = fetch_all("SELECT DISTINCT site FROM requisitions ORDER BY site")
        all_req_sites = [r["site"] for r in _req_meta] or ["TRCM", "IFCM", "AOCM", "Dekina", "Pambegua"]
        _cat_meta = fetch_all("SELECT DISTINCT item_service FROM requisitions ORDER BY item_service")
        all_req_cats = [r["item_service"] for r in _cat_meta] or ["Parts", "Diesel", "Consumables", "Services", "Other"]
        all_req_statuses = ["Paid", "Part-paid", "Outstanding"]

        f1, f2, f3 = st.columns([2, 2, 1.5])
        with f1:
            sel_sites = st.multiselect("Sites", options=all_req_sites, default=all_req_sites, key="req_sites")
        with f2:
            sel_cats = st.multiselect("Categories (Item / Service)", options=all_req_cats, default=all_req_cats, key="req_cats")
        with f3:
            sel_statuses = st.multiselect("Payment Status", options=all_req_statuses, default=all_req_statuses, key="req_statuses")

        if not sel_sites or not sel_cats or not sel_statuses:
            st.warning("Select at least one Site, Category, and Payment Status to display requisition analytics.")
        else:
            p_req = params.copy()
            p_req["sites"] = tuple(sel_sites)
            p_req["cats"] = tuple(sel_cats)
            p_req["statuses"] = tuple(sel_statuses)

            filter_sql = "req.site IN %(sites)s AND req.item_service IN %(cats)s AND req.status IN %(statuses)s"

            cur_req_agg = fetch_one(f"""
                SELECT
                    COALESCE(SUM(req.amount_incl_vat_ngn), 0) AS total_approved,
                    COALESCE(SUM(req.amount_paid_ngn), 0)     AS total_paid,
                    COALESCE(SUM(req.outstanding_ngn), 0)     AS total_outstanding,
                    COALESCE(SUM(req.wht_ngn), 0)             AS total_wht,
                    COUNT(DISTINCT req.req_no)                AS unique_reqs,
                    COUNT(*)                                  AS line_items
                FROM requisitions req
                WHERE {cur_r_wh} AND {filter_sql}
            """, p_req) or {}

            prv_req_agg = fetch_one(f"""
                SELECT
                    COALESCE(SUM(req.amount_incl_vat_ngn), 0) AS total_approved,
                    COALESCE(SUM(req.amount_paid_ngn), 0)     AS total_paid,
                    COALESCE(SUM(req.outstanding_ngn), 0)     AS total_outstanding,
                    COALESCE(SUM(req.wht_ngn), 0)             AS total_wht,
                    COUNT(DISTINCT req.req_no)                AS unique_reqs,
                    COUNT(*)                                  AS line_items
                FROM requisitions req
                WHERE {prv_r_wh} AND {filter_sql}
            """, p_req) or {}

            cur_tot = float(cur_req_agg.get("total_approved") or 0)
            prv_tot = float(prv_req_agg.get("total_approved") or 0) if view_mode != "YTD" else None
            cur_paid = float(cur_req_agg.get("total_paid") or 0)
            prv_paid = float(prv_req_agg.get("total_paid") or 0) if view_mode != "YTD" else None
            cur_out = float(cur_req_agg.get("total_outstanding") or 0)
            prv_out = float(prv_req_agg.get("total_outstanding") or 0) if view_mode != "YTD" else None

            cur_prate = (cur_paid / cur_tot * 100) if cur_tot > 0 else 0.0
            prv_prate = ((prv_paid / prv_tot * 100) if (prv_tot and prv_tot > 0) else None) if view_mode != "YTD" else None

            # KPI Row
            rk1, rk2, rk3, rk4 = st.columns(4)
            kpi(rk1, "Total Approved (incl. VAT)", cur_tot, "", prv_tot, prefix="₦")
            kpi(rk2, "Total Paid", cur_paid, "", prv_paid, prefix="₦")
            kpi(rk3, "Total Outstanding", cur_out, "", prv_out, prefix="₦")
            kpi(
                rk4,
                f"Payment Rate ({int(cur_req_agg.get('unique_reqs') or 0):,} Unique Reqs)",
                cur_prate,
                "%",
                prv_prate,
            )

            # Row 1: Spend by Site & Spend by Category
            df_by_site = pd.DataFrame(fetch_all(f"""
                SELECT
                    req.site,
                    SUM(req.amount_incl_vat_ngn) AS total_approved,
                    SUM(req.amount_paid_ngn)     AS total_paid,
                    SUM(req.outstanding_ngn)     AS total_outstanding,
                    COUNT(DISTINCT req.req_no)   AS unique_reqs
                FROM requisitions req
                WHERE {cur_r_wh} AND {filter_sql}
                GROUP BY req.site
                ORDER BY total_approved DESC
            """, p_req))

            df_by_cat = pd.DataFrame(fetch_all(f"""
                SELECT
                    req.item_service AS category,
                    SUM(req.amount_incl_vat_ngn) AS total_approved,
                    SUM(req.amount_paid_ngn)     AS total_paid,
                    SUM(req.outstanding_ngn)     AS total_outstanding,
                    COUNT(DISTINCT req.req_no)   AS unique_reqs
                FROM requisitions req
                WHERE {cur_r_wh} AND {filter_sql}
                GROUP BY req.item_service
                ORDER BY total_approved DESC
            """, p_req))

            rc1, rc2 = st.columns(2)
            with rc1:
                st.markdown('<div style="color:#94a3b8;font-size:12px;font-weight:600;margin-bottom:6px;">Spend by Site — Paid vs. Outstanding (₦)</div>', unsafe_allow_html=True)
                if not df_by_site.empty:
                    fig_rsite = go.Figure(data=[
                        go.Bar(
                            name="Paid",
                            x=df_by_site["site"],
                            y=df_by_site["total_paid"].astype(float),
                            marker_color=GREEN,
                            hovertemplate="<b>%{x}</b><br>Paid: ₦%{y:,.0f}<extra></extra>",
                        ),
                        go.Bar(
                            name="Outstanding",
                            x=df_by_site["site"],
                            y=df_by_site["total_outstanding"].astype(float),
                            marker_color=BRAND,
                            hovertemplate="<b>%{x}</b><br>Outstanding: ₦%{y:,.0f}<extra></extra>",
                        ),
                    ])
                    fig_rsite.update_layout(**LAY, barmode="stack", height=320, yaxis_title="Amount (₦)", yaxis_tickformat=",.0f")
                    st.plotly_chart(fig_rsite, use_container_width=True)
                else:
                    st.markdown('<div class="no-data">No requisition data for the selected filters.</div>', unsafe_allow_html=True)

            with rc2:
                st.markdown('<div style="color:#94a3b8;font-size:12px;font-weight:600;margin-bottom:6px;">Spend by Item / Service Category (₦)</div>', unsafe_allow_html=True)
                if not df_by_cat.empty:
                    cat_colors = {
                        "Services": BLUE,
                        "Diesel": AMBER,
                        "Other": PURPLE,
                        "Parts": BRAND,
                        "Consumables": TEAL,
                    }
                    fig_rcat = go.Figure(data=[
                        go.Pie(
                            labels=df_by_cat["category"],
                            values=df_by_cat["total_approved"].astype(float),
                            hole=0.48,
                            marker=dict(colors=[cat_colors.get(c, "#64748b") for c in df_by_cat["category"]]),
                            textinfo="label+percent",
                            hovertemplate="<b>%{label}</b><br>₦%{value:,.0f} (%{percent})<extra></extra>",
                        )
                    ])
                    fig_rcat.update_layout(**LAY, height=320, showlegend=True)
                    st.plotly_chart(fig_rcat, use_container_width=True)
                else:
                    st.markdown('<div class="no-data">No category data for the selected filters.</div>', unsafe_allow_html=True)

            # Row 2: Weekly Spend Trend (YTD)
            st.markdown(f'<div class="sec-hdr">Weekly Requisition Spend Trend — {selected_ws.year} (₦)</div>', unsafe_allow_html=True)
            df_req_trend = pd.DataFrame(fetch_all(f"""
                SELECT
                    req.week_start_date,
                    req.item_service AS category,
                    SUM(req.amount_incl_vat_ngn) AS amount
                FROM requisitions req
                WHERE req.date_approved >= DATE_TRUNC('year', %(ws)s::date)
                  AND req.date_approved <= (DATE_TRUNC('year', %(ws)s::date) + INTERVAL '1 year - 1 day')::date
                  AND {filter_sql}
                GROUP BY req.week_start_date, req.item_service
                ORDER BY req.week_start_date
            """, p_req))

            if not df_req_trend.empty:
                cat_colors = {
                    "Services": BLUE,
                    "Diesel": AMBER,
                    "Other": PURPLE,
                    "Parts": BRAND,
                    "Consumables": TEAL,
                }
                fig_rtrend = go.Figure()
                for cat in sorted(df_req_trend["category"].unique()):
                    sub = df_req_trend[df_req_trend["category"] == cat]
                    fig_rtrend.add_bar(
                        x=sub["week_start_date"],
                        y=sub["amount"].astype(float),
                        name=cat,
                        marker_color=cat_colors.get(cat, "#64748b"),
                        hovertemplate=f"<b>{cat}</b><br>Week of %{{x}}<br>₦%{{y:,.0f}}<extra></extra>",
                    )
                vline(fig_rtrend, "week_start_date", df_req_trend)
                fig_rtrend.update_layout(**LAY, barmode="stack", height=340, xaxis_title="Week", yaxis_title="Approved Spend (₦)", yaxis_tickformat=",.0f")
                st.plotly_chart(fig_rtrend, use_container_width=True)
            else:
                st.markdown('<div class="no-data">No weekly trend data available for this year.</div>', unsafe_allow_html=True)

            # Row 3: Top 10 Largest Requisitions (Selected Period)
            st.markdown('<div class="sec-hdr">🏆 Top 10 Largest Requisitions (Selected Period)</div>', unsafe_allow_html=True)
            df_top10 = pd.DataFrame(fetch_all(f"""
                SELECT
                    req.req_no,
                    req.date_approved,
                    req.site,
                    req.item_service AS category,
                    req.raised_by,
                    req.description,
                    req.amount_incl_vat_ngn AS amount,
                    req.outstanding_ngn AS outstanding,
                    req.status
                FROM requisitions req
                WHERE {cur_r_wh} AND {filter_sql}
                ORDER BY req.amount_incl_vat_ngn DESC
                LIMIT 10
            """, p_req))

            if not df_top10.empty:
                top_rows_html = "".join([
                    f'<tr style="background:{"#1a1d27" if i % 2 == 0 else "#161824"};">'
                    f'<td style="padding:8px 10px;font-weight:600;color:#60a5fa;white-space:nowrap;">{r["req_no"]}</td>'
                    f'<td style="padding:8px 10px;color:#94a3b8;white-space:nowrap;">{r["date_approved"]}</td>'
                    f'<td style="padding:8px 10px;font-weight:600;color:#f1f5f9;">{r["site"]}</td>'
                    f'<td style="padding:8px 10px;color:#fbbf24;">{r["category"]}</td>'
                    f'<td style="padding:8px 10px;color:#cbd5e1;">{r["description"]}</td>'
                    f'<td style="padding:8px 10px;text-align:right;font-weight:700;color:#f1f5f9;white-space:nowrap;">₦{float(r["amount"]):,.0f}</td>'
                    f'<td style="padding:8px 10px;text-align:right;color:{"#f87171" if float(r["outstanding"]) > 0 else "#34d399"};white-space:nowrap;">₦{float(r["outstanding"]):,.0f}</td>'
                    f'<td style="padding:8px 10px;text-align:center;color:{"#34d399" if r["status"] == "Paid" else ("#fbbf24" if r["status"] == "Part-paid" else "#f87171")};font-weight:600;">{r["status"]}</td></tr>'
                    for i, (_, r) in enumerate(df_top10.iterrows())
                ])
                st.markdown(f"""
                    <div style="overflow-x:auto;border-radius:10px;border:1px solid #2a2d3a;margin-top:6px;">
                      <table style="width:100%;border-collapse:collapse;font-size:12px;font-family:Inter,sans-serif;">
                        <thead>
                          <tr style="background:#252836;">
                            <th style="padding:9px 10px;text-align:left;color:#64748b;font-size:10px;text-transform:uppercase;">Req No.</th>
                            <th style="padding:9px 10px;text-align:left;color:#64748b;font-size:10px;text-transform:uppercase;">Approved</th>
                            <th style="padding:9px 10px;text-align:left;color:#64748b;font-size:10px;text-transform:uppercase;">Site</th>
                            <th style="padding:9px 10px;text-align:left;color:#64748b;font-size:10px;text-transform:uppercase;">Category</th>
                            <th style="padding:9px 10px;text-align:left;color:#64748b;font-size:10px;text-transform:uppercase;">Description</th>
                            <th style="padding:9px 10px;text-align:right;color:#64748b;font-size:10px;text-transform:uppercase;">Amount (₦)</th>
                            <th style="padding:9px 10px;text-align:right;color:#64748b;font-size:10px;text-transform:uppercase;">Outstanding</th>
                            <th style="padding:9px 10px;text-align:center;color:#64748b;font-size:10px;text-transform:uppercase;">Status</th>
                          </tr>
                        </thead>
                        <tbody>{top_rows_html}</tbody>
                      </table>
                    </div>
                """, unsafe_allow_html=True)
            else:
                st.markdown('<div class="no-data">No requisitions found for this period.</div>', unsafe_allow_html=True)

            # Row 4: Searchable & Downloadable Requisition Register
            st.markdown('<div class="sec-hdr">📋 Requisition Register (Selected Period)</div>', unsafe_allow_html=True)
            df_reg = pd.DataFrame(fetch_all(f"""
                SELECT
                    req.req_no AS "Req No.",
                    req.date_approved AS "Date Approved",
                    req.site AS "Site",
                    req.item_service AS "Category",
                    req.raised_by AS "Raised By",
                    req.description AS "Description",
                    req.amount_incl_vat_ngn AS "Amount incl. VAT (₦)",
                    req.wht_ngn AS "WHT (₦)",
                    req.amount_paid_ngn AS "Amount Paid (₦)",
                    req.outstanding_ngn AS "Outstanding (₦)",
                    req.status AS "Status"
                FROM requisitions req
                WHERE {cur_r_wh} AND {filter_sql}
                ORDER BY req.date_approved DESC, req.amount_incl_vat_ngn DESC
            """, p_req))

            if not df_reg.empty:
                rq = st.text_input("🔍 Search requisitions (Req No., description, requester, site...)", placeholder="Type to filter...", key="req_search")
                if rq:
                    mask = df_reg.astype(str).apply(lambda row: rq.lower() in " ".join(row).lower(), axis=1)
                    df_reg_f = df_reg[mask]
                else:
                    df_reg_f = df_reg

                dl_col, info_col = st.columns([1, 4])
                with dl_col:
                    st.download_button(
                        "📥 Download CSV",
                        data=df_reg_f.to_csv(index=False),
                        file_name=f"requisitions_{view_mode}_{selected_ws}.csv",
                        mime="text/csv",
                        key="dl_requisitions",
                    )
                with info_col:
                    st.markdown(
                        f'<div style="color:#94a3b8;font-size:12px;padding-top:8px;">'
                        f'Showing {min(len(df_reg_f), 500):,} of {len(df_reg_f):,} matching records '
                        f'(total in period: {len(df_reg):,})</div>',
                        unsafe_allow_html=True,
                    )

                st.dataframe(df_reg_f.head(500), use_container_width=True, hide_index=True)
            else:
                st.markdown('<div class="no-data">No requisition records for the selected period.</div>', unsafe_allow_html=True)

