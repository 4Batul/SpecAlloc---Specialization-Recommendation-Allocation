"""Visual theme: CSS injected into Streamlit, and the Plotly colour palette."""
import streamlit as st

NAVY = "#0F2A4A"
BLUE = "#1F4E8C"
TEAL = "#0E9AA7"
AMBER = "#F5A524"
RED = "#E5484D"
INDIGO = "#5B5BD6"
GREEN = "#2E9E6B"
MUTED = "#5B6B82"
BG_FALLBACK = "#F4F6FA"

SPEC_COLORS = {
    "Artificial Intelligence": INDIGO,
    "Software Engineering": TEAL,
    "Cyber Security": RED,
    "Data Science": AMBER,
}
PALETTE = [INDIGO, TEAL, AMBER, RED, GREEN, BLUE, "#8E6BBF", "#7A869A"]


def spec_color(name: str) -> str:
    if name in SPEC_COLORS:
        return SPEC_COLORS[name]
    return PALETTE[sum(ord(c) for c in name) % len(PALETTE)]


CSS = f"""
<style>
@import url('https://fonts.googleapis.com/css2?family=Inter:wght@400;500;600;700&display=swap');
html, body, [class*="css"], .stApp {{ font-family: 'Inter', 'Segoe UI', system-ui, sans-serif; }}
#MainMenu, footer {{ visibility: hidden; }}
.block-container, [data-testid="stMainBlockContainer"] {{ padding-top: 4.5rem !important; padding-bottom: 3rem; max-width: 1280px; }}
header[data-testid="stHeader"] {{ background: rgba(244,246,250,.92); }}
.page-header h1 {{ line-height: 1.25 !important; }}

/* sidebar */
section[data-testid="stSidebar"] {{ background: {NAVY}; }}
section[data-testid="stSidebar"] * {{ color: #E8EEF7; }}
section[data-testid="stSidebar"] .stRadio label {{ padding: .35rem .5rem; border-radius: 8px; }}
section[data-testid="stSidebar"] .stRadio label:hover {{ background: rgba(255,255,255,.08); }}
section[data-testid="stSidebar"] hr {{ border-color: rgba(255,255,255,.15); }}
section[data-testid="stSidebar"] .stButton button {{
    background: rgba(255,255,255,.10); border: 1px solid rgba(255,255,255,.25); color: #fff; }}
section[data-testid="stSidebar"] .stButton button:hover {{ background: rgba(255,255,255,.2); }}
.brand {{ display:flex; align-items:center; gap:.6rem; padding:.2rem 0 .6rem 0; }}
.brand .logo {{ width:38px; height:38px; border-radius:10px; background:linear-gradient(135deg,{TEAL},{INDIGO});
    display:flex; align-items:center; justify-content:center; font-size:20px; }}
.brand .name {{ font-weight:700; font-size:1.05rem; line-height:1.1; }}
.brand .sub {{ font-size:.72rem; opacity:.7; }}
.usercard {{ background:rgba(255,255,255,.08); border-radius:12px; padding:.7rem .8rem; margin:.4rem 0 1rem 0; }}
.usercard .uname {{ font-weight:600; }}
.usercard .uid {{ font-size:.78rem; opacity:.75; }}

/* header */
.page-header {{ margin-bottom: 1.1rem; }}
.page-header h1 {{ font-size:1.65rem; font-weight:700; color:{NAVY}; margin:0; padding:0; }}
.page-header p {{ color:{MUTED}; margin:.15rem 0 0 0; }}
h2, h3 {{ color:{NAVY}; }}

/* cards */
.card {{ background:#fff; border:1px solid #E3E8F0; border-radius:14px; padding:1rem 1.1rem;
    box-shadow:0 1px 2px rgba(15,42,74,.04); }}
.kpi {{ background:#fff; border:1px solid #E3E8F0; border-radius:14px; padding:.85rem 1rem;
    box-shadow:0 1px 2px rgba(15,42,74,.04); border-left:5px solid {BLUE}; height:100%; }}
.kpi .label {{ font-size:.74rem; text-transform:uppercase; letter-spacing:.05em; color:{MUTED}; font-weight:600; }}
.kpi .value {{ font-size:1.55rem; font-weight:700; color:{NAVY}; line-height:1.25; word-break:break-word; }}
.kpi .sub {{ font-size:.8rem; color:{MUTED}; }}

.rec-card {{ background:#fff; border:1px solid #E3E8F0; border-radius:16px; padding:1rem 1.1rem; height:100%;
    box-shadow:0 2px 6px rgba(15,42,74,.05); }}
.rec-card.top {{ border:2px solid {BLUE}; box-shadow:0 4px 14px rgba(31,78,140,.18); }}
.rec-rank {{ display:inline-block; font-size:.72rem; font-weight:700; color:#fff; background:{BLUE};
    border-radius:999px; padding:.1rem .6rem; }}
.rec-name {{ font-size:1.12rem; font-weight:700; color:{NAVY}; margin:.4rem 0 .2rem 0; }}
.bar {{ height:9px; background:#E9EEF5; border-radius:999px; overflow:hidden; }}
.bar > span {{ display:block; height:100%; border-radius:999px; }}
.rec-score {{ font-size:.82rem; color:{MUTED}; margin:.25rem 0 .5rem 0; }}
.rec-card ul {{ padding-left:1.1rem; margin:.2rem 0 0 0; font-size:.86rem; color:#33415C; }}

.badge {{ display:inline-block; padding:.12rem .6rem; border-radius:999px; font-size:.74rem; font-weight:600; }}
.badge.info {{ background:#E5EEFB; color:{BLUE}; }}
.badge.ok {{ background:#DDF4E8; color:#1B7A4E; }}
.badge.warn {{ background:#FFF1D6; color:#9A6200; }}
.badge.bad {{ background:#FDE3E4; color:#B3282D; }}
.badge.muted {{ background:#EAEEF4; color:{MUTED}; }}

.callout {{ border-radius:12px; padding:.8rem 1rem; margin:.4rem 0 .8rem 0; border:1px solid; }}
.callout .t {{ font-weight:600; margin-bottom:.1rem; }}
.callout.info {{ background:#EEF4FD; border-color:#C9DBF5; color:#1B3A66; }}
.callout.ok {{ background:#E9F7F0; border-color:#BFE6D1; color:#14583A; }}
.callout.warn {{ background:#FFF7E6; border-color:#F6DDA5; color:#7A4E00; }}
.callout.bad {{ background:#FEEFF0; border-color:#F5C5C7; color:#8F1F24; }}

.steps {{ display:flex; gap:.5rem; flex-wrap:wrap; margin:.2rem 0 1rem 0; }}
.step {{ flex:1; min-width:140px; background:#fff; border:1px solid #E3E8F0; border-radius:12px; padding:.6rem .8rem; }}
.step .n {{ font-size:.7rem; font-weight:700; color:{MUTED}; }}
.step .s {{ font-weight:600; font-size:.88rem; color:{NAVY}; }}
.step.done {{ border-color:#BFE6D1; background:#F2FBF6; }}
.step.done .n {{ color:#1B7A4E; }}
.step.todo {{ border-style:dashed; }}

.hero {{ background:linear-gradient(145deg,{NAVY} 0%,#17406F 55%,{TEAL} 140%); color:#fff; border-radius:20px;
    padding:2.2rem 2rem; min-height:520px; }}
.hero h1 {{ color:#fff; font-size:1.9rem; line-height:1.2; margin:.2rem 0 .6rem 0; }}
.hero p {{ color:#D5E2F2; }}
.hero .feat {{ display:flex; gap:.7rem; margin:.8rem 0; align-items:flex-start; }}
.hero .feat .ic {{ background:rgba(255,255,255,.14); border-radius:10px; width:36px; height:36px; display:flex;
    align-items:center; justify-content:center; flex:0 0 36px; }}
.hero .feat b {{ color:#fff; }}
.hero .feat span {{ color:#C6D7EC; font-size:.86rem; }}
.stTabs [data-baseweb="tab"] {{ font-weight:600; }}
div[data-testid="stForm"] {{ background:#fff; border:1px solid #E3E8F0; border-radius:14px; padding:1rem 1.1rem; }}
.pathstep {{ display:flex; gap:.6rem; align-items:flex-start; padding:.4rem 0; border-bottom:1px dashed #E3E8F0; }}
.pathstep .no {{ background:{BLUE}; color:#fff; border-radius:999px; min-width:24px; height:24px; text-align:center;
    font-size:.78rem; line-height:24px; font-weight:600; }}

/* ================= visual polish ================= */
:root {{ --radius: 14px; --shadow-sm: 0 1px 2px rgba(15,42,74,.06); --shadow-md: 0 8px 24px rgba(15,42,74,.10); }}
html {{ -webkit-font-smoothing: antialiased; }}
.stApp {{ background: radial-gradient(1200px 400px at 90% -10%, #E8EEF9 0%, transparent 60%), {BG_FALLBACK}; }}
h1, h2, h3, h4 {{ letter-spacing: -0.01em; }}
h4 {{ font-size: 1.05rem; font-weight: 700; margin-top: .6rem; }}

/* page header with accent */
.page-header {{ padding-bottom: .7rem; margin-bottom: 1.2rem; border-bottom: 1px solid #E3E8F0; position: relative; }}
.page-header::after {{ content: ""; position: absolute; left: 0; bottom: -1px; width: 64px; height: 3px;
    border-radius: 3px; background: linear-gradient(90deg, {BLUE}, {TEAL}); }}
.page-header h1 {{ font-size: 1.75rem; }}

/* sidebar navigation as a menu */
section[data-testid="stSidebar"] > div {{ background: linear-gradient(180deg, {NAVY} 0%, #0B203A 100%); }}
section[data-testid="stSidebar"] div[role="radiogroup"] {{ gap: .15rem; }}
section[data-testid="stSidebar"] div[role="radiogroup"] label {{
    width: 100%; padding: .55rem .75rem; border-radius: 10px; margin: 0; cursor: pointer;
    border-left: 3px solid transparent; transition: background .15s ease, border-color .15s ease; }}
section[data-testid="stSidebar"] div[role="radiogroup"] label > div:first-child {{ display: none; }}
section[data-testid="stSidebar"] div[role="radiogroup"] label p {{ font-size: .93rem; font-weight: 500; }}
section[data-testid="stSidebar"] div[role="radiogroup"] label:hover {{ background: rgba(255,255,255,.07); }}
section[data-testid="stSidebar"] div[role="radiogroup"] label:has(input:checked) {{
    background: rgba(255,255,255,.14); border-left-color: {TEAL}; }}
section[data-testid="stSidebar"] div[role="radiogroup"] label:has(input:checked) p {{ font-weight: 700; color: #fff; }}
.usercard {{ border: 1px solid rgba(255,255,255,.10); background: linear-gradient(135deg, rgba(255,255,255,.10), rgba(255,255,255,.04)); }}

/* buttons */
.stButton > button, .stDownloadButton > button, div[data-testid="stFormSubmitButton"] > button {{
    border-radius: 10px; font-weight: 600; padding: .5rem 1.1rem; border: 1px solid #CBD5E4;
    transition: transform .08s ease, box-shadow .15s ease, background .15s ease; }}
.stButton > button:hover, .stDownloadButton > button:hover {{ box-shadow: var(--shadow-sm); border-color: {BLUE}; color: {BLUE}; }}
.stButton > button:active {{ transform: translateY(1px); }}
button[kind="primary"], button[kind="primaryFormSubmit"] {{
    background: linear-gradient(135deg, {BLUE}, #2A62AE) !important; color: #fff !important; border: none !important;
    box-shadow: 0 2px 8px rgba(31,78,140,.30); }}
button[kind="primary"]:hover, button[kind="primaryFormSubmit"]:hover {{ filter: brightness(1.08); color: #fff !important; }}

/* inputs */
div[data-baseweb="input"], div[data-baseweb="select"] > div, div[data-baseweb="textarea"] {{
    border-radius: 10px !important; background: #fff; }}
div[data-baseweb="input"]:focus-within, div[data-baseweb="select"] > div:focus-within,
div[data-baseweb="textarea"]:focus-within {{ box-shadow: 0 0 0 3px rgba(31,78,140,.15); border-color: {BLUE} !important; }}
label[data-testid="stWidgetLabel"] p {{ font-weight: 600; color: {NAVY}; font-size: .88rem; }}

/* tabs */
.stTabs [data-baseweb="tab-list"] {{ gap: .4rem; border-bottom: 1px solid #E3E8F0; }}
.stTabs [data-baseweb="tab"] {{ padding: .55rem 1rem; border-radius: 10px 10px 0 0; color: {MUTED}; }}
.stTabs [aria-selected="true"] {{ color: {BLUE}; }}
.stTabs [data-baseweb="tab-highlight"] {{ background-color: {BLUE}; height: 3px; border-radius: 3px; }}

/* tables and charts live in cards */
div[data-testid="stDataFrame"] {{ border: 1px solid #E3E8F0; border-radius: var(--radius); overflow: hidden;
    box-shadow: var(--shadow-sm); background: #fff; }}
div[data-testid="stPlotlyChart"] {{ background: #fff; border: 1px solid #E3E8F0; border-radius: var(--radius);
    padding: .4rem .5rem; box-shadow: var(--shadow-sm); }}
div[data-testid="stExpander"] {{ border: 1px solid #E3E8F0 !important; border-radius: var(--radius) !important;
    background: #fff; box-shadow: var(--shadow-sm); }}
div[data-testid="stAlert"] {{ border-radius: 12px; }}
hr {{ border-color: #E3E8F0; }}

/* cards: lift on hover, nicer KPI numbers */
.kpi, .rec-card, .card, .step {{ transition: transform .15s ease, box-shadow .15s ease; }}
.kpi:hover, .rec-card:hover {{ transform: translateY(-2px); box-shadow: var(--shadow-md); }}
.kpi {{ border-radius: var(--radius); position: relative; overflow: hidden; }}
.kpi .value {{ font-size: 1.6rem; letter-spacing: -0.02em; font-variant-numeric: tabular-nums; }}
.kpi .label {{ font-size: .7rem; }}
.rec-card.top {{ background: linear-gradient(180deg, #F5F9FF 0%, #FFFFFF 60%); }}
.rec-name {{ letter-spacing: -0.01em; }}
.bar {{ height: 10px; }}
.step {{ box-shadow: var(--shadow-sm); }}
.step.done {{ background: linear-gradient(180deg, #F2FBF6, #FFFFFF); }}
.badge {{ letter-spacing: .02em; }}
.callout {{ box-shadow: var(--shadow-sm); border-left-width: 4px; }}

/* login */
.hero {{ box-shadow: 0 20px 50px rgba(15,42,74,.25); position: relative; overflow: hidden; }}
.hero::before {{ content: ""; position: absolute; right: -80px; top: -80px; width: 260px; height: 260px;
    border-radius: 50%; background: rgba(255,255,255,.07); }}
.hero::after {{ content: ""; position: absolute; left: -60px; bottom: -90px; width: 220px; height: 220px;
    border-radius: 50%; background: rgba(14,154,167,.25); }}
.hero > * {{ position: relative; z-index: 1; }}
.hero .feat .ic {{ box-shadow: inset 0 0 0 1px rgba(255,255,255,.18); }}
div[data-testid="stForm"] {{ box-shadow: var(--shadow-sm); border-radius: var(--radius); }}

/* scrollbars */
::-webkit-scrollbar {{ width: 10px; height: 10px; }}
::-webkit-scrollbar-thumb {{ background: #C5CFDF; border-radius: 10px; border: 2px solid transparent; background-clip: content-box; }}
::-webkit-scrollbar-thumb:hover {{ background: #A9B7CD; background-clip: content-box; border: 2px solid transparent; }}
</style>
"""


def inject_css() -> None:
    st.markdown(CSS, unsafe_allow_html=True)
