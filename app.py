"""
app.py — Mosra Energy Limited · Mining Operations Dashboard
Entry point. Streamlit multi-page app.
"""

import hashlib
import hmac
import os
import streamlit as st

st.set_page_config(
    page_title="Mosra Energy · Operations Dashboard",
    page_icon="⛏️",
    layout="wide",
    initial_sidebar_state="expanded",
)

# ── Brand CSS ────────────────────────────────────────────────────────────────
st.markdown("""
<style>
    /* Sidebar */
    [data-testid="stSidebar"] {
        background-color: #1a1a1a;
    }
    [data-testid="stSidebar"] * {
        color: #ffffff !important;
    }
    /* Primary accent */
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
    /* KPI card */
    .kpi-card {
        background: #ffffff;
        border-left: 4px solid #E63329;
        border-radius: 6px;
        padding: 16px 20px;
        box-shadow: 0 1px 4px rgba(0,0,0,0.08);
        margin-bottom: 8px;
    }
    .kpi-label {
        font-size: 12px;
        color: #6b7280;
        font-weight: 600;
        text-transform: uppercase;
        letter-spacing: 0.05em;
        margin-bottom: 4px;
    }
    .kpi-value {
        font-size: 26px;
        font-weight: 700;
        color: #111827;
        line-height: 1.2;
    }
    .kpi-sub {
        font-size: 12px;
        color: #9ca3af;
        margin-top: 2px;
    }
    /* Section header */
    .section-header {
        font-size: 15px;
        font-weight: 700;
        color: #E63329;
        text-transform: uppercase;
        letter-spacing: 0.06em;
        margin: 24px 0 12px 0;
        border-bottom: 1px solid #f3f4f6;
        padding-bottom: 6px;
    }
    /* Page title */
    .page-title {
        font-size: 24px;
        font-weight: 800;
        color: #111827;
        margin-bottom: 4px;
    }
    .page-subtitle {
        font-size: 14px;
        color: #6b7280;
        margin-bottom: 24px;
    }
</style>
""", unsafe_allow_html=True)


# ── Authentication ───────────────────────────────────────────────────────────
def _get_expected_password():
    val = os.environ.get("OPS_PASSWORD")
    if val is not None:
        return val
    try:
        return st.secrets.get("OPS_PASSWORD", "MosraOps#Intel")
    except FileNotFoundError:
        return "MosraOps#Intel"


def _auth_token(password):
    return hashlib.sha256(f"mosra-ops-lock:{password}".encode()).hexdigest()[:24]


def check_password():
    expected = _get_expected_password()
    expected_token = _auth_token(expected)

    if st.session_state.get("ops_authenticated", False):
        return True

    # Auto-unlock if a valid "Keep me signed in" token is present in the URL
    if hmac.compare_digest(st.query_params.get("auth", ""), expected_token):
        st.session_state["ops_authenticated"] = True
        return True

    # Hide sidebar & page navigation while locked
    st.markdown('<style>[data-testid="stSidebar"]{display:none}</style>', unsafe_allow_html=True)

    _, col, _ = st.columns([1, 1.15, 1])
    with col:
        st.markdown("""
        <div style="background:#ffffff;border:1px solid #e5e7eb;border-top:4px solid #E63329;
                    border-radius:8px;padding:24px;margin-top:60px;margin-bottom:16px;
                    box-shadow:0 2px 8px rgba(0,0,0,0.06);text-align:center;">
          <div style="font-size:32px;margin-bottom:4px;">⛏️</div>
          <div style="font-size:18px;font-weight:800;color:#111827;line-height:1.2;">
            MOSRA ENERGY LIMITED
          </div>
          <div style="font-size:12px;color:#E63329;font-weight:600;letter-spacing:0.08em;margin-top:2px;">
            MINING OPERATIONS DASHBOARD
          </div>
          <p style="color:#6b7280;font-size:13px;margin:10px 0 0;">
            Authorized personnel only. Enter access password to continue.
          </p>
        </div>
        """, unsafe_allow_html=True)

        with st.form("ops_login_form"):
            pwd = st.text_input("Password", type="password", placeholder="Enter password...", autocomplete="current-password")
            remember = st.checkbox("Keep me signed in on this device (adds a token to URL for bookmarking)", value=True)
            submitted = st.form_submit_button("Unlock Dashboard", use_container_width=True)

        if submitted:
            if hmac.compare_digest(pwd, expected):
                st.session_state["ops_authenticated"] = True
                if remember:
                    st.query_params["auth"] = expected_token
                st.rerun()
            else:
                st.error("❌ Incorrect password. Please try again.")

    return False


if not check_password():
    st.stop()


# ── Sidebar Lock Button ──────────────────────────────────────────────────────
with st.sidebar:
    st.markdown("---")
    if st.button("🔒 Lock Dashboard", use_container_width=True):
        st.session_state["ops_authenticated"] = False
        st.query_params.pop("auth", None)
        st.rerun()


# ── Main Content ─────────────────────────────────────────────────────────────
st.markdown("""
<div style="display:flex;align-items:center;gap:12px;margin-bottom:8px;">
    <span style="font-size:32px;">⛏️</span>
    <div>
        <div style="font-size:22px;font-weight:800;color:#111827;line-height:1.1;">
            MOSRA ENERGY LIMITED
        </div>
        <div style="font-size:13px;color:#E63329;font-weight:600;letter-spacing:0.08em;">
            MINING OPERATIONS DASHBOARD
        </div>
    </div>
</div>
<hr style="border:none;border-top:2px solid #E63329;margin:8px 0 20px 0;">
""", unsafe_allow_html=True)

st.markdown("""
Use the **sidebar navigation** to access each section:

| Page | Purpose |
|---|---|
| 📊 Dashboard | KPIs, charts, YTD summaries |
| 🪨 Upload Coal Report | Weekly coal stock inventory |
| ⛽ Upload Diesel | New DieselStock template (`Dispensing log` + `Weekly summary`) |
| 🗄️ Upload Diesel Old | Historical master diesel files only |
| ✏️ Manual Entry | Operational metrics & client dispatch |
| 💰 Upload Requisitions | Multi-year requisition register (`Req List`, 2025 – present) |

---
**Mining ops sites:** IFCM (Idowu Falola Coal Mines) · TRCM (Tunde Ramos Coal Mines)  
**Requisition coverage:** All group entities & project sites (including TRCM, IFCM, AOCM, Dekina-Coal, Pambegua)  
**Data period:** 1 Jan 2025 – present  
""")

st.markdown('<div class="section-header">Diesel Uploads</div>', unsafe_allow_html=True)
new_upload, old_upload = st.columns(2)
with new_upload:
    st.page_link(
        "pages/3_Upload_Diesel.py",
        label="⛽ Open DieselStock uploader",
        help="Primary uploader for the new DieselStock workbook.",
        use_container_width=True,
    )
with old_upload:
    st.page_link(
        "pages/3_Upload_Diesel_old.py",
        label="🗄️ Open legacy diesel uploader",
        help="Use only for historical diesel templates.",
        use_container_width=True,
    )
