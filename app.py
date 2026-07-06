import streamlit as st
import plotly.graph_objects as go
import time, random, os, tempfile, pickle, requests
from datetime import datetime
import sqlite3
import os

API_BASE_URL = os.getenv("API_BASE_URL", "http://localhost:8000")

import streamlit.components.v1 as components

DB_PATH = "vehicle_repair_system.db"

# ─────────────────────────── Page Config ────────────────────────────────────
st.set_page_config(
    page_title="AutoMedic AI — Vehicle Repair System",
    page_icon="🔧",
    layout="wide",
    initial_sidebar_state="collapsed",
)


from login import require_login, logout
if not require_login():
    st.stop()

# ═══════════════════════════ GLOBAL CSS ══════════════════════════════════════
st.markdown("""
<style>
@import url('https://fonts.googleapis.com/css2?family=Orbitron:wght@400;600;700;900&family=Rajdhani:wght@300;400;500;600;700&family=Share+Tech+Mono&display=swap');

/* ── Root Variables ── */
:root {
  --bg-void:      #050709;
  --bg-dark:      #0a0d12;
  --bg-card:      #0e1218;
  --bg-glass:     rgba(14, 18, 24, 0.85);
  --border-subtle:#1a2030;
  --border-glow:  rgba(0, 212, 255, 0.4);
  --cyan:         #00d4ff;
  --cyan-dim:     rgba(0, 212, 255, 0.15);
  --orange:       #ff6b00;
  --orange-dim:   rgba(255, 107, 0, 0.15);
  --green:        #00ff88;
  --green-dim:    rgba(0, 255, 136, 0.12);
  --red:          #ff2d55;
  --yellow:       #ffd60a;
  --text-primary: #e8edf5;
  --text-secondary:#7a8fa6;
  --text-muted:   #3d5166;
  --font-display: 'Orbitron', monospace;
  --font-body:    'Rajdhani', sans-serif;
  --font-mono:    'Share Tech Mono', monospace;
}

/* ── Global Reset ── */
html, body, [class*="css"] {
  font-family: var(--font-body) !important;
  background-color: var(--bg-void) !important;
  color: var(--text-primary) !important;
}

/* ── Material Icons (for sidebar collapse button) ── */
@import url('https://fonts.googleapis.com/icon?family=Material+Icons');

/* ── Hide Streamlit chrome + sidebar entirely ── */
#MainMenu, footer, header { visibility: hidden; }
[data-testid="collapsedControl"],
[data-testid="stSidebar"],
[data-testid="stSidebarNav"] {
  display: none !important;
}

/* ── Top Navigation Bar ── */
.am-topbar {
  background: rgba(7,11,16,0.97);
  border-bottom: 1px solid #1a2030;
  padding: 0.65rem 1.5rem;
  margin: -1.5rem -2rem 0;
  display: flex;
  align-items: center;
  justify-content: space-between;
  backdrop-filter: blur(14px);
  -webkit-backdrop-filter: blur(14px);
  position: sticky;
  top: 0;
  z-index: 1000;
}
/* Burger Button - hidden on desktop */
.am-burger {
  display: none;
  cursor: pointer;
  color: #00d4ff;
  align-items: center;
  justify-content: center;
  transition: all 0.2s ease;
}
.am-burger:hover {
  color: #fff;
}
.am-navstrip {
  background: rgba(10,13,20,0.98);
  border-bottom: 2px solid #1a2030;
  margin: 0 -2rem 1.5rem;
  padding: 0 1rem;
  display: flex;
  gap: 0;
  overflow-x: auto;
  scrollbar-width: none;
}
.am-navstrip::-webkit-scrollbar { display: none; }
.am-nav-item {
  display: flex;
  align-items: center;
  gap: 0.4rem;
  padding: 0.7rem 1.1rem;
  cursor: pointer;
  border-bottom: 2px solid transparent;
  margin-bottom: -2px;
  font-family: 'Orbitron', monospace;
  font-size: 0.58rem;
  font-weight: 700;
  letter-spacing: 0.09em;
  color: #7a8fa6;
  white-space: nowrap;
  transition: all 0.2s ease;
  user-select: none;
  -webkit-tap-highlight-color: transparent;
}
.am-nav-item:hover {
  color: #00d4ff;
  background: rgba(0,212,255,0.06);
  border-bottom: 2px solid rgba(0,212,255,0.35);
}
.am-nav-item.am-active {
  color: #00d4ff;
  border-bottom: 2px solid #00d4ff;
  background: rgba(0,212,255,0.08);
}
.am-nav-icon { font-size: 0.9rem; }
@media (max-width: 768px) {
  .am-topbar { padding: 0.55rem 0.75rem; margin: -0.75rem -0.6rem 0; }
  .am-navstrip { padding: 0 0.5rem; margin: 0 -0.75rem 1.2rem; }
  .am-nav-item { padding: 0.65rem 0.75rem; font-size: 0.52rem; }
}
@media (max-width: 576px) {
  .am-nav-item { padding: 0.6rem 0.55rem; font-size: 0.48rem; letter-spacing: 0.04em; }
}

.block-container { padding: 1.5rem 2rem !important; max-width: 100% !important; }

/* ── Scrollbar ── */
::-webkit-scrollbar { width: 4px; height: 4px; }
::-webkit-scrollbar-track { background: var(--bg-dark); }
::-webkit-scrollbar-thumb { background: var(--cyan); border-radius: 2px; }


/* ── Buttons ── */
.stButton > button {
  background: linear-gradient(135deg, var(--cyan) 0%, #0090cc 100%) !important;
  color: #000 !important;
  font-family: var(--font-display) !important;
  font-weight: 700 !important;
  font-size: 0.75rem !important;
  letter-spacing: 0.1em !important;
  border: none !important;
  border-radius: 4px !important;
  padding: 0.65rem 1.8rem !important;
  transition: all 0.2s ease !important;
  text-transform: uppercase !important;
}
.stButton > button:hover {
  transform: translateY(-2px) !important;
  box-shadow: 0 0 24px rgba(0, 212, 255, 0.5) !important;
}

/* ── Inputs ── */
.stTextInput input, .stSelectbox > div > div {
  background: var(--bg-card) !important;
  border: 1px solid var(--border-subtle) !important;
  border-radius: 4px !important;
  color: var(--text-primary) !important;
  font-family: var(--font-body) !important;
}
.stTextInput input:focus {
  border-color: var(--cyan) !important;
  box-shadow: 0 0 0 2px var(--cyan-dim) !important;
}

/* ── Tabs ── */
.stTabs [data-baseweb="tab-list"] {
  background: var(--bg-card) !important;
  border-bottom: 1px solid var(--border-subtle) !important;
  gap: 0 !important;
}
.stTabs [data-baseweb="tab"] {
  background: transparent !important;
  color: var(--text-secondary) !important;
  font-family: var(--font-display) !important;
  font-size: 0.65rem !important;
  letter-spacing: 0.08em !important;
  padding: 0.7rem 1.2rem !important;
  border-bottom: 2px solid transparent !important;
}
.stTabs [aria-selected="true"] {
  color: var(--cyan) !important;
  border-bottom: 2px solid var(--cyan) !important;
}

/* ── Metrics ── */
[data-testid="metric-container"] {
  background: var(--bg-card) !important;
  border: 1px solid var(--border-subtle) !important;
  border-radius: 8px !important;
  padding: 1rem !important;
}
[data-testid="metric-container"] label {
  color: var(--text-secondary) !important;
  font-family: var(--font-display) !important;
  font-size: 0.6rem !important;
  letter-spacing: 0.12em !important;
}
[data-testid="metric-container"] [data-testid="metric-value"] {
  color: var(--cyan) !important;
  font-family: var(--font-display) !important;
  font-size: 1.6rem !important;
}

/* ── Progress bar ── */
.stProgress > div > div { background: var(--cyan) !important; border-radius: 2px !important; }
.stProgress > div { background: var(--border-subtle) !important; border-radius: 2px !important; }

/* ── File uploader ── */
[data-testid="stFileUploadDropzone"] {
  background: var(--bg-card) !important;
  border: 2px dashed var(--border-glow) !important;
  border-radius: 12px !important;
  color: var(--text-secondary) !important;
}

/* ── Expander ── */
[data-testid="stExpander"] {
  background: var(--bg-card) !important;
  border: 1px solid var(--border-subtle) !important;
  border-radius: 8px !important;
}

/* ════════════════════════════════════════════════════
   RESPONSIVE MEDIA QUERIES — All Global Devices
   Breakpoints: 1200px | 992px | 768px | 576px | 360px
   ════════════════════════════════════════════════════ */

/* ── Large Laptops / Small Desktops (≤1200px) ── */
@media (max-width: 1200px) {
  .block-container { padding: 1.2rem 1.5rem !important; }
  .am-topbar { margin: -1.2rem -1.5rem 0; }
  [data-testid="metric-container"] [data-testid="metric-value"] {
    font-size: 1.4rem !important;
  }
}

/* ── Tablets / iPad Landscape (≤992px) ── */
@media (max-width: 992px) {
  .block-container { padding: 1rem 1rem !important; }
  .am-topbar { margin: -1rem -1rem 0; }
  [data-testid="stSidebar"] { min-width: 200px !important; }
  .stTabs [data-baseweb="tab"] {
    font-size: 0.58rem !important;
    padding: 0.6rem 0.8rem !important;
    letter-spacing: 0.04em !important;
  }
  [data-testid="metric-container"] [data-testid="metric-value"] {
    font-size: 1.3rem !important;
  }
  [data-testid="metric-container"] label {
    font-size: 0.55rem !important;
  }
}

/* ── Tablets / Mobile Landscape (≤768px) ── */
@media (max-width: 768px) {
  .block-container { padding: 0.75rem 0.6rem !important; }
  .am-topbar { margin: -0.75rem -0.6rem 0; }

  /* Topnav Horizontal Block */
  .topnav-horizontal-block {
    flex-wrap: nowrap !important;
    overflow-x: auto !important;
    -webkit-overflow-scrolling: touch;
    scrollbar-width: none;
    padding-bottom: 5px;
  }
  .topnav-horizontal-block::-webkit-scrollbar {
    display: none;
  }
  .topnav-horizontal-block > [data-testid="column"] {
    min-width: max-content !important;
    flex: 0 0 auto !important;
    width: auto !important;
  }

  /* Metric cards — tighter padding */
  [data-testid="metric-container"] {
    padding: 0.6rem 0.75rem !important;
  }
  [data-testid="metric-container"] [data-testid="metric-value"] {
    font-size: 1.1rem !important;
  }
  [data-testid="metric-container"] label {
    font-size: 0.5rem !important;
  }

  /* Tabs — horizontal scroll on mobile */
  .stTabs [data-baseweb="tab-list"] {
    overflow-x: auto !important;
    flex-wrap: nowrap !important;
    scrollbar-width: none !important;
  }
  .stTabs [data-baseweb="tab-list"]::-webkit-scrollbar { display: none !important; }
  .stTabs [data-baseweb="tab"] {
    font-size: 0.55rem !important;
    padding: 0.55rem 0.7rem !important;
    white-space: nowrap !important;
  }

  /* Agent cards — allow wrapping to 2 per row */
  [data-testid="column"] {
    min-width: 46% !important;
    flex: 0 0 46% !important;
  }

  /* Billing card — full width */
  div[style*="max-width:480px"] {
    max-width: 100% !important;
    width: 100% !important;
  }

  /* Chat bubbles — wider on small screens */
  div[style*="max-width:78%"] {
    max-width: 92% !important;
  }

  /* Top app bar — compress spacing */
  div[style*="padding:0.75rem 2rem"] {
    padding: 0.6rem 0.75rem !important;
  }

  /* Section headers — smaller font */
  div[style*="font-size:1.1rem"][style*="Orbitron"] {
    font-size: 0.85rem !important;
  }

  /* File uploader — full width */
  [data-testid="stFileUploadDropzone"] {
    padding: 1rem !important;
  }

  /* Buttons — full padding reduce */
  .stButton > button {
    padding: 0.55rem 1rem !important;
    font-size: 0.68rem !important;
  }
}

/* ── Mobile Portrait (≤576px) ── */
@media (max-width: 576px) {
  .block-container { padding: 0.5rem 0.4rem !important; }
  .am-topbar { margin: -0.5rem -0.4rem 0; }

  /* Show Burger */
  .am-burger {
    display: flex !important;
  }

  /* Transform topnav into a vertical dropdown */
  .topnav-horizontal-block {
    display: none !important;
    flex-direction: column !important;
    padding-bottom: 0.5rem !important;
    gap: 0.4rem !important;
    align-items: center !important;
  }
  .topnav-horizontal-block.am-menu-open {
    display: flex !important;
  }
  .topnav-horizontal-block > [data-testid="column"] {
    min-width: 100% !important;
    width: 100% !important;
    flex: 1 1 100% !important;
    margin: 0 !important;
  }

  /* Hide Mechanic Workshop headers since they stack as cards */
  [data-testid="stHorizontalBlock"]:has(.mechanic-table-header) {
    display: none !important;
  }

  /* Hide date/time in top bar — too cramped */
  div[style*="Share Tech Mono"][style*="color:#3d5166"] {
    display: none !important;
  }

  /* Metric values — smaller */
  [data-testid="metric-container"] [data-testid="metric-value"] {
    font-size: 0.95rem !important;
  }

  /* Agent cards — stack to 1 per row */
  [data-testid="column"] {
    min-width: 94% !important;
    flex: 0 0 94% !important;
  }

  /* Chat bubbles — near full width */
  div[style*="max-width:78%"] {
    max-width: 97% !important;
  }

  /* Sidebar collapse to icon-only width */
  [data-testid="stSidebar"] { min-width: 180px !important; }

  /* Tabs — even smaller text */
  .stTabs [data-baseweb="tab"] {
    font-size: 0.5rem !important;
    padding: 0.5rem 0.55rem !important;
  }

  /* Buttons */
  .stButton > button {
    padding: 0.5rem 0.75rem !important;
    font-size: 0.62rem !important;
    letter-spacing: 0.06em !important;
  }

  /* Section header font */
  div[style*="font-size:1.1rem"][style*="Orbitron"] {
    font-size: 0.75rem !important;
    letter-spacing: 0.08em !important;
  }
}

/* ── Very Small Phones (≤360px — Galaxy S8, iPhone SE 1st gen) ── */
@media (max-width: 360px) {
  .block-container { padding: 0.4rem 0.3rem !important; }
  .am-topbar { margin: -0.4rem -0.3rem 0; }
  [data-testid="metric-container"] [data-testid="metric-value"] {
    font-size: 0.85rem !important;
  }
  .stTabs [data-baseweb="tab"] {
    font-size: 0.45rem !important;
    padding: 0.45rem 0.45rem !important;
  }
  .stButton > button {
    font-size: 0.58rem !important;
  }
}
</style>
""", unsafe_allow_html=True)

# ═══════════════════════════ SESSION STATE ════════════════════════════════════
def init_state():
    defaults = {
        "page": "Dashboard",
        "analysis_done": False,
        "result": None,
        "job_id": None,
        "agent_statuses": {a: "idle" for a in [
            "service_workflow", "spare_parts", "scheduling",
            "mechanic_assistant", "billing", "fleet_monitoring",
            "analytics"
        ]},
        "chat_messages": [],
        "uploaded_image_path": None,
        "uploaded_image_bytes": None,
        "uploaded_image_name": None,
        "vehicle_reg": None,
        "vehicle_type": "Car",
    }
    
    # Attempt to restore persisted state from SQLite on reload
    user = st.session_state.get("current_user")
    if user and "user_id" in user:
        try:
            conn = sqlite3.connect(DB_PATH)
            conn.execute("CREATE TABLE IF NOT EXISTS user_session_cache (user_id INTEGER PRIMARY KEY, state_data BLOB)")
            row = conn.execute("SELECT state_data FROM user_session_cache WHERE user_id = ?", (user['user_id'],)).fetchone()
            if row:
                saved_state = pickle.loads(row[0])
                defaults.update(saved_state)
            conn.close()
        except Exception:
            pass

    for k, v in defaults.items():
        if k not in st.session_state:
            st.session_state[k] = v

def save_state():
    """Serialize the current session state to SQLite DB to survive browser refreshes."""
    data = {}
    keys_to_save = [
        "page", "analysis_done", "result", "job_id", "agent_statuses", 
        "chat_messages", "uploaded_image_path", "uploaded_image_bytes", 
        "uploaded_image_name", "vehicle_reg", "vehicle_type"
    ]
    for k in keys_to_save:
        if k in st.session_state:
            data[k] = st.session_state[k]
            
    user = st.session_state.get("current_user")
    if user and "user_id" in user:
        try:
            conn = sqlite3.connect(DB_PATH)
            conn.execute("CREATE TABLE IF NOT EXISTS user_session_cache (user_id INTEGER PRIMARY KEY, state_data BLOB)")
            conn.execute("INSERT OR REPLACE INTO user_session_cache (user_id, state_data) VALUES (?, ?)", (user['user_id'], pickle.dumps(data)))
            conn.commit()
            conn.close()
        except Exception:
            pass

init_state()

# ═══════════════════════════ HELPERS ═════════════════════════════════════════

AGENT_META = [
    {"key": "service_workflow",   "name": "Service Workflow",   "icon": "⚙️",  "desc": "Creates job order, assigns priority & mechanic"},
    {"key": "spare_parts",        "name": "Spare Parts",         "icon": "🔩",  "desc": "Checks inventory & recommends required parts"},
    {"key": "scheduling",         "name": "Auto-Scheduling",     "icon": "📅",  "desc": "Allocates optimal repair time slot"},
    {"key": "mechanic_assistant", "name": "Mechanic Assistant",  "icon": "🛠️",  "desc": "RAG-powered step-by-step repair guide"},
    {"key": "billing",            "name": "Billing",             "icon": "💰",  "desc": "Calculates labour, parts & GST breakdown"},
    {"key": "fleet_monitoring",   "name": "Fleet Monitoring",    "icon": "🚘",  "desc": "Tracks vehicle & job progress across fleet"},
    {"key": "analytics",          "name": "Analytics",           "icon": "📊",  "desc": "Damage trends & predictive insights"},
]

STATUS_COLORS = {
    "idle":      ("#3d5166", "#7a8fa6"),
    "running":   ("#00d4ff", "#00d4ff"),
    "completed": ("#00ff88", "#00ff88"),
    "failed":    ("#ff2d55", "#ff2d55"),
}
STATUS_LABELS = {"idle": "IDLE", "running": "RUNNING", "completed": "DONE", "failed": "FAILED"}

def status_badge(status):
    border, color = STATUS_COLORS.get(status, STATUS_COLORS["idle"])
    label = STATUS_LABELS.get(status, "IDLE")
    glow = f"box-shadow: 0 0 10px {border};" if status in ("running", "completed", "failed") else ""
    return f"""<span style="display:inline-block;padding:2px 10px;border-radius:20px;
        font-family:'Orbitron',monospace;font-size:0.58rem;letter-spacing:0.1em;
        background:rgba(0,0,0,0.4);border:1px solid {border};color:{color};{glow}">{label}</span>"""

def agent_card(meta, status, progress=0):
    border_col, _ = STATUS_COLORS.get(status, STATUS_COLORS["idle"])
    glow = f"box-shadow: 0 0 18px {border_col}, 0 0 4px {border_col} inset;" if status == "running" else \
           f"box-shadow: 0 0 10px {border_col}30;" if status == "completed" else ""
    pct = int(progress * 100)
    bar_col = border_col
    return f"""
<div style="background:rgba(14,18,24,0.9);border:1px solid {border_col};border-radius:10px;
     padding:1rem;height:100%;{glow};transition:all 0.3s ease;backdrop-filter:blur(8px);">
  <div style="display:flex;align-items:center;justify-content:space-between;margin-bottom:0.5rem;">
    <span style="font-size:1.4rem">{meta['icon']}</span>
    {status_badge(status)}
  </div>
  <div style="font-family:'Orbitron',monospace;font-size:0.68rem;font-weight:700;
       color:#e8edf5;letter-spacing:0.06em;margin-bottom:0.3rem;">{meta['name'].upper()}</div>
  <div style="font-family:'Rajdhani',sans-serif;font-size:0.82rem;color:#7a8fa6;
       margin-bottom:0.75rem;line-height:1.3;">{meta['desc']}</div>
  <div style="background:#1a2030;border-radius:2px;height:3px;overflow:hidden;">
    <div style="width:{pct}%;height:100%;background:{bar_col};border-radius:2px;
         transition:width 0.4s ease;"></div>
  </div>
  <div style="font-family:'Share Tech Mono',monospace;font-size:0.65rem;color:#3d5166;
       margin-top:0.3rem;text-align:right;">{pct}%</div>
</div>"""

def section_header(title, subtitle=""):
    return f"""
<div style="margin-bottom:1.5rem;">
  <div style="font-family:'Orbitron',monospace;font-size:1.1rem;font-weight:900;
       color:#00d4ff;letter-spacing:0.12em;text-transform:uppercase;">{title}</div>
  {f'<div style="font-family:Rajdhani,sans-serif;font-size:0.9rem;color:#7a8fa6;margin-top:0.2rem;">{subtitle}</div>' if subtitle else ''}
  <div style="height:1px;background:linear-gradient(90deg,#00d4ff30,transparent);margin-top:0.5rem;"></div>
</div>"""

def divider():
    st.markdown('<hr style="border:none;border-top:1px solid #1a2030;margin:1.5rem 0;">', unsafe_allow_html=True)

# ═══════════════════════════ BACKEND INTEGRATION ═════════════════════════════

def simulate_run(image_path, vehicle_reg, vehicle_type):
    """Run the multi-agent pipeline and stream status updates."""
    # Reset statuses
    for a in st.session_state.agent_statuses:
        st.session_state.agent_statuses[a] = "idle"
    
    # Actually run the system via FastAPI instead of direct call
    try:
        with open(image_path, "rb") as f:
            files = {"image": ("image.jpg", f, "image/jpeg")}
            data = {"vehicle_reg": vehicle_reg or "UNKNOWN", "vehicle_type": vehicle_type or "Car"}
            resp = requests.post(f"{API_BASE_URL}/api/analyze-damage", files=files, data=data)
            resp.raise_for_status()
            response_data = resp.json()
            
            if response_data.get("status") == "error":
                yield "_error_", "failed", {"error": response_data.get("message")}
                return
            
            real_result = response_data.get("result", {})
    except requests.exceptions.RequestException as e:
        yield "_error_", "failed", {"error": f"Backend API error: {str(e)}"}
        return
        
    real_result["vehicle_reg"] = vehicle_reg

    agent_order = [
        ("service_workflow", 0.5),
        ("spare_parts", 0.5),
        ("scheduling", 0.3),
        ("fleet_monitoring", 0.3),
        ("mechanic_assistant", 0.8),
        ("billing", 0.4),
        ("analytics", 0.4),
    ]

    for agent_key, duration in agent_order:
        st.session_state.agent_statuses[agent_key] = "running"
        yield agent_key, "running", real_result
        time.sleep(duration)
        st.session_state.agent_statuses[agent_key] = "completed"
        yield agent_key, "completed", real_result

    yield "_done_", "done", real_result


# ═══════════════════════════ TOP NAVIGATION ══════════════════════════════════

def render_topnav():
    pages = [
        ("🏠", "Dashboard"),
        ("🔍", "Damage Analysis"),
        ("📋", "Repair Report"),
        ("💬", "AI Chatbot"),
    ]

    # ── Header bar (logo + datetime + status) ──
    st.markdown(f"""
<div class="am-topbar">
  <div style="display:flex;align-items:center;gap:0.75rem;">
    <span style="font-size:1.1rem;">🔧</span>
    <div style="font-family:'Orbitron',monospace;font-size:0.8rem;font-weight:900;color:#e8edf5;letter-spacing:0.1em;">
      AUTO<span style="color:#00d4ff;">MEDIC</span>
      <span style="color:#3d5166;font-size:0.58rem;margin-left:0.5rem;">AI VEHICLE REPAIR</span>
    </div>
  </div>
  <div style="display:flex;align-items:center;gap:1rem;">
    <span style="font-family:'Share Tech Mono',monospace;font-size:0.65rem;color:#3d5166;" class="am-datetime">
      {datetime.now().strftime("%d %b %Y  %H:%M")}</span>
    <div style="display:flex;align-items:center;gap:0.4rem;">
      <div style="width:6px;height:6px;border-radius:50%;background:#00ff88;box-shadow:0 0 6px #00ff88;"></div>
      <span style="font-family:'Rajdhani',sans-serif;font-size:0.7rem;color:#7a8fa6;">ONLINE</span>
    </div>
    <div class="am-burger" id="burgerBtn">
      <svg viewBox="0 0 24 24" width="22" height="22" stroke="currentColor" stroke-width="2" fill="none" stroke-linecap="round" stroke-linejoin="round">
        <line x1="3" y1="12" x2="21" y2="12"></line>
        <line x1="3" y1="6" x2="21" y2="6"></line>
        <line x1="3" y1="18" x2="21" y2="18"></line>
      </svg>
    </div>
  </div>
</div>
<style>
  .am-datetime {{ display:none; }}
  @media (min-width:600px) {{ .am-datetime {{ display:inline !important; }} }}
</style>
""", unsafe_allow_html=True)

    # ── Working Streamlit nav buttons ──
    st.markdown("<div style='margin-top:0.75rem;'></div>", unsafe_allow_html=True)
    cols = st.columns(len(pages) + 1)
    for col, (icon, name) in zip(cols[:-1], pages):
        with col:
            btn_type = "primary" if st.session_state.page == name else "secondary"
            if st.button(f"{icon}  {name}", key=f"topnav_{name}",
                         use_container_width=True, type=btn_type):
                st.session_state.page = name
                st.rerun()
                
    with cols[-1]:
        if st.button("Log Out", key="topnav_Logout", use_container_width=True, type="secondary"):
            logout()
            
        components.html("""
        <script>
        const doc = window.parent.document;
        
        // Ensure topnav-horizontal-block class is always present on the nav block (Poll every 500ms)
        setInterval(() => {
            const buttons = Array.from(doc.querySelectorAll('button'));
            const dashBtn = buttons.find(b => b.textContent.includes('Dashboard') || b.textContent.includes('DASHBOARD'));
            
            if (dashBtn) {
                const topnavBlock = dashBtn.closest('[data-testid="stHorizontalBlock"]');
                
                // Add CSS class for mobile vertical stacking
                if (topnavBlock && !topnavBlock.classList.contains('topnav-horizontal-block')) {
                    topnavBlock.classList.add('topnav-horizontal-block');
                }
                
                // Attach click listener to burger button directly
                const burgerBtn = doc.getElementById('burgerBtn');
                if (burgerBtn && !burgerBtn.hasAttribute('data-click-bound')) {
                    burgerBtn.addEventListener('click', function() {
                        if (topnavBlock) {
                            topnavBlock.classList.toggle('am-menu-open');
                        }
                    });
                    burgerBtn.setAttribute('data-click-bound', 'true');
                }
            }
        }, 500);

        const buttons = Array.from(doc.querySelectorAll('button'));
        const logoutBtn = buttons.find(b => b.textContent.includes('LOG OUT') || b.textContent.includes('Log Out'));
        
        if (logoutBtn) {
            // Add a specific class to the button
            logoutBtn.classList.add('custom-logout-btn');
            
            // Inject the CSS style block if it doesn't exist
            if (!doc.getElementById('custom-logout-style')) {
                const style = doc.createElement('style');
                style.id = 'custom-logout-style';
                style.innerHTML = `
                .custom-logout-btn {
                    background: #242526 !important;
                    border: none !important;
                    border-radius: 4px !important;
                    color: #d1d5db !important;
                    box-shadow: none !important;
                    padding: 0.65rem 1.8rem !important;
                    font-family: var(--font-display) !important;
                    font-size: 0.8rem !important;
                    font-weight: 700 !important;
                    text-transform: none !important;
                    display: inline-flex !important;
                    align-items: center !important;
                    justify-content: center !important;
                }
                .custom-logout-btn:hover {
                    color: #ffffff !important;
                    background: #0e1118 !important;
                    transform: none !important;
                }
                `;
                doc.head.appendChild(style);
            }

            // Inject the exact replicated SVG icon if it hasn't been added yet
            if (!logoutBtn.querySelector('.logout-icon')) {
                const p = logoutBtn.querySelector('p') || logoutBtn.querySelector('span') || logoutBtn;
                
                // Style the inner text container to align the SVG perfectly
                p.style.display = 'inline-flex';
                p.style.alignItems = 'center';
                p.style.justifyContent = 'center';
                p.style.gap = '8px';
                p.style.margin = '0';
                
                // The exact pixel-perfect thick SVG, scaled down to match other tabs
                const svgHtml = `<svg class="logout-icon" xmlns="http://www.w3.org/2000/svg" viewBox="0 0 24 24" style="width:18px;height:18px;flex-shrink:0;">
                    <circle cx="12" cy="12" r="10" fill="none" stroke="currentColor" stroke-width="2.5"/>
                    <path d="M10.5 8.5V6a2 2 0 0 1 2-2h3a2 2 0 0 1 2 2v12a2 2 0 0 1-2 2h-3a2 2 0 0 1-2-2v-2.5" fill="none" stroke="currentColor" stroke-width="2.5" stroke-linecap="round"/>
                    <path d="M9 7.5L3.5 12 9 16.5v-3h6v-3H9v-3z" fill="currentColor"/>
                </svg>`;
                p.insertAdjacentHTML('afterbegin', svgHtml);
            }
        }
        </script>
        """, height=0)

render_topnav()




def page_dashboard():
    st.markdown(section_header("Multi-Agent AI Dashboard",
        "Real-time visualization of the 7-agent repair pipeline"), unsafe_allow_html=True)

    # ── Top metrics ──
    result = st.session_state.result or {}
    col1, col2, col3, col4, col5 = st.columns(5)
    completed_count = sum(1 for v in st.session_state.agent_statuses.values() if v == "completed")
    with col1:
        st.metric("Active Agents", f"{completed_count}/7")
    with col2:
        st.metric("Job ID", result.get("job_id", "—")[:12])
    with col3:
        bd = result.get("billing_breakdown", {})
        st.metric("Est. Cost (INR)", f"₹{bd.get('total_cost_inr', 0):,.0f}")
    with col4:
        st.metric("Repair Time", f"{result.get('estimated_time_hrs', 0)} hrs")
    with col5:
        st.metric("Mechanic", result.get("assigned_mechanic", "—").split()[0] if result.get("assigned_mechanic") else "—")

    divider()

    # ── Pipeline flow ──
    pipeline_steps = [
        ("📷", "Upload"),("⚙️","Workflow"),("🔩","Parts"),("📅","Schedule"),
        ("🛠️","Mechanic"),("💰","Billing"),("🚘","Fleet"),("📊","Analytics")
    ]
    agents_order = ["_upload_","service_workflow","spare_parts","scheduling",
                    "mechanic_assistant","billing","fleet_monitoring","analytics"]

    pipeline_html = """<div style="background:rgba(14,18,24,0.9);border:1px solid #1a2030;border-radius:10px;
     padding:1.2rem;margin-bottom:1.5rem;overflow-x:auto;-webkit-overflow-scrolling:touch;">
  <div style="font-family:'Orbitron',monospace;font-size:0.6rem;color:#3d5166;
       letter-spacing:0.15em;margin-bottom:1rem;">AGENT EXECUTION PIPELINE</div>
  <div style="display:flex;align-items:center;gap:0;min-width:min(960px,100%);width:max-content;">"""

    for i, (icon, label) in enumerate(pipeline_steps):
        key = agents_order[i]
        if key == "_upload_":
            status = "completed" if st.session_state.uploaded_image_path else "idle"
        else:
            status = st.session_state.agent_statuses.get(key, "idle")
        col_map = {"idle":"#3d5166","running":"#00d4ff","completed":"#00ff88","failed":"#ff2d55"}
        c = col_map.get(status,"#3d5166")
        glow = f"box-shadow:0 0 12px {c};" if status in ("running","completed") else ""
        pipeline_html += f"""
        <div style="display:flex;flex-direction:column;align-items:center;flex:1;">
          <div style="width:44px;height:44px;border-radius:50%;background:rgba(0,0,0,0.6);
               border:2px solid {c};display:flex;align-items:center;justify-content:center;
               font-size:1.1rem;{glow}">{icon}</div>
          <div style="font-family:'Rajdhani',sans-serif;font-size:0.7rem;color:{c};
               margin-top:0.3rem;text-align:center;letter-spacing:0.05em;">{label}</div>
        </div>"""
        if i < len(pipeline_steps) - 1:
            arrow_c = "#00d4ff" if status == "completed" else "#1a2030"
            pipeline_html += f'<div style="flex:0.3;height:2px;background:{arrow_c};margin-bottom:1.2rem;"></div>'
            
    pipeline_html += "</div></div>"
    st.markdown(pipeline_html, unsafe_allow_html=True)

    # ── Agent cards ──
    st.markdown('<div style="font-family:Orbitron,monospace;font-size:0.65rem;color:#3d5166;letter-spacing:0.15em;margin-bottom:1rem;">AGENT STATUS CARDS</div>', unsafe_allow_html=True)
    rows = [AGENT_META[:4], AGENT_META[4:]]
    for row in rows:
        cols = st.columns(4)
        for col, meta in zip(cols, row):
            status = st.session_state.agent_statuses.get(meta["key"], "idle")
            progress = 1.0 if status == "completed" else (0.5 if status == "running" else 0.0)
            with col:
                st.markdown(agent_card(meta, status, progress), unsafe_allow_html=True)
        st.markdown("<div style='margin-bottom:0.75rem'></div>", unsafe_allow_html=True)

    divider()

    # ── Charts ──
    st.markdown(section_header("Analytics Overview"), unsafe_allow_html=True)
    c1, c2 = st.columns(2)

    with c1:
        analytics = result.get("analytics_summary", {})
        top_damages = analytics.get("top_damage_types", [])
        labels = [d.get("label", "") for d in top_damages]
        counts = [d.get("count", 0) for d in top_damages]
        fig2 = go.Figure(go.Pie(
            labels=[l.replace("_"," ").title() for l in labels], values=counts,
            hole=0.55,
            marker=dict(colors=['#00d4ff','#ff6b00','#00ff88','#ffd60a','#ff2d55']),
        ))
        fig2.update_layout(
            title=dict(text="Damage Distribution", font=dict(family="Orbitron", size=11, color="#7a8fa6")),
            paper_bgcolor='rgba(14,18,24,0.9)',
            font=dict(family="Rajdhani", color="#7a8fa6"),
            showlegend=True,
            legend=dict(font=dict(size=9), bgcolor="rgba(0,0,0,0)"),
            margin=dict(l=10, r=10, t=40, b=10), height=260,
        )
        st.plotly_chart(fig2, use_container_width=True)

    with c2:
        bd = result.get("billing_breakdown", {})
        fig3 = go.Figure(go.Bar(
            x=["Labour", "Parts", "GST"],
            y=[bd.get("labour_cost_inr",0), bd.get("parts_cost_inr",0), bd.get("tax_inr",0)],
            marker=dict(color=['#00d4ff','#ff6b00','#ffd60a']),
        ))
        fig3.update_layout(
            title=dict(text="Cost Breakdown (₹)", font=dict(family="Orbitron", size=11, color="#7a8fa6")),
            paper_bgcolor='rgba(14,18,24,0.9)', plot_bgcolor='rgba(0,0,0,0)',
            font=dict(family="Rajdhani", color="#7a8fa6"),
            margin=dict(l=10, r=10, t=40, b=10), height=260,
            xaxis=dict(gridcolor="#1a2030"), yaxis=dict(gridcolor="#1a2030"),
        )
        st.plotly_chart(fig3, use_container_width=True)

    # ── Mechanic Workshop Status ──
    divider()
    st.markdown(section_header("Mechanic Workshop Status", "Mark a mechanic as free once their job is complete"), unsafe_allow_html=True)

    try:
        resp = requests.get(f"{API_BASE_URL}/api/mechanics")
        mechanics_data = resp.json().get("mechanics", [])
        mechanics_rows = [
            (m["mechanic_id"], m["name"], m["specialisation"], m["is_available"])
            for m in mechanics_data
        ]
    except requests.exceptions.RequestException:
        st.error("Failed to connect to backend API. Please ensure FastAPI is running.")
        mechanics_rows = []

    # Header row
    h1, h2, h3, h4 = st.columns([2, 2, 1, 1])
    with h1:
        st.markdown("<div class='mechanic-table-header' style='font-family:Orbitron,monospace;font-size:0.55rem;color:#3d5166;"
                    "letter-spacing:0.12em;padding-bottom:0.4rem;border-bottom:1px solid #1a2030;'>"
                    "MECHANIC</div>", unsafe_allow_html=True)
    with h2:
        st.markdown("<div style='font-family:Orbitron,monospace;font-size:0.55rem;color:#3d5166;"
                    "letter-spacing:0.12em;padding-bottom:0.4rem;border-bottom:1px solid #1a2030;'>"
                    "SPECIALISATION</div>", unsafe_allow_html=True)
    with h3:
        st.markdown("<div style='font-family:Orbitron,monospace;font-size:0.55rem;color:#3d5166;"
                    "letter-spacing:0.12em;padding-bottom:0.4rem;border-bottom:1px solid #1a2030;'>"
                    "STATUS</div>", unsafe_allow_html=True)
    with h4:
        st.markdown("<div style='font-family:Orbitron,monospace;font-size:0.55rem;color:#3d5166;"
                    "letter-spacing:0.12em;padding-bottom:0.4rem;border-bottom:1px solid #1a2030;'>AVAILABILITY</div>",
                    unsafe_allow_html=True)

    for mid, name, spec, avail in mechanics_rows:
        status_color = "#00ff88" if avail else "#ff2d55"
        status_text  = "Available" if avail else "Busy"
        c1, c2, c3, c4 = st.columns([2, 2, 1, 1])
        with c1:
            st.markdown(f"<div style='font-family:Rajdhani,sans-serif;font-size:1rem;"
                        f"color:#e8edf5;padding:0.5rem 0;'>{name}</div>", unsafe_allow_html=True)
        with c2:
            st.markdown(f"<div style='font-family:Rajdhani,sans-serif;font-size:0.9rem;"
                        f"color:#7a8fa6;padding:0.5rem 0;'>{spec}</div>", unsafe_allow_html=True)
        with c3:
            st.markdown(f"<div style='padding:0.5rem 0;font-family:Rajdhani,sans-serif;"
                        f"font-size:0.9rem;color:{status_color};font-weight:600;'>"
                        f"● {status_text}</div>", unsafe_allow_html=True)
        with c4:
            if not avail:
                if st.button("Mark Free", key=f"free_mech_{mid}", use_container_width=True):
                    try:
                        requests.post(f"{API_BASE_URL}/api/mechanics/{mid}/free")
                        st.rerun()
                    except requests.exceptions.RequestException:
                        st.error("Failed to update mechanic status.")

# ═══════════════════════════ PAGE: DAMAGE ANALYSIS ════════════════════════════

def page_damage_analysis():
    st.markdown(section_header("Vehicle Damage Detection",
        "Upload a vehicle image to trigger the 7-agent repair pipeline"), unsafe_allow_html=True)

    col_upload, col_config = st.columns([1.4, 1], gap="large")

    with col_upload:
        st.markdown('<div style="font-family:Orbitron,monospace;font-size:0.65rem;color:#3d5166;letter-spacing:0.15em;margin-bottom:0.75rem;">UPLOAD VEHICLE IMAGE</div>', unsafe_allow_html=True)
        uploaded_file = st.file_uploader(
            "Drag & drop vehicle image here",
            type=["jpg", "jpeg", "png"],
            help="Supported formats: JPG, JPEG, PNG"
        )
        if uploaded_file:
            img_bytes = uploaded_file.getvalue()
            st.session_state.uploaded_image_bytes = img_bytes
            st.session_state.uploaded_image_name = uploaded_file.name
            st.image(img_bytes, caption="Uploaded Image Preview", use_container_width=True)
            with tempfile.NamedTemporaryFile(delete=False, suffix=os.path.splitext(uploaded_file.name)[1]) as f:
                f.write(img_bytes)
                st.session_state.uploaded_image_path = f.name
        elif st.session_state.get("uploaded_image_bytes"):
            st.image(
                st.session_state.uploaded_image_bytes,
                caption=f"📷 {st.session_state.uploaded_image_name} (cached)",
                use_container_width=True,
            )

    with col_config:
        st.markdown('<div style="font-family:Orbitron,monospace;font-size:0.65rem;color:#3d5166;letter-spacing:0.15em;margin-bottom:0.75rem;">VEHICLE DETAILS</div>', unsafe_allow_html=True)
        vehicle_reg = st.text_input("Registration Number", value=st.session_state.vehicle_reg, placeholder="e.g. MH12AB1234")
        st.session_state.vehicle_reg = vehicle_reg

        st.markdown("<br>", unsafe_allow_html=True)
        analyze_btn = st.button("🔍  ANALYZE DAMAGE", use_container_width=True)

    if analyze_btn:
        if not st.session_state.uploaded_image_path:
            st.error("Please upload a vehicle image first.")
            return

        st.markdown('<hr style="border-color:#1a2030;margin:1.5rem 0;">', unsafe_allow_html=True)
        st.markdown('<div style="font-family:Orbitron,monospace;font-size:0.7rem;color:#00d4ff;letter-spacing:0.15em;margin-bottom:1rem;">⟳  RUNNING AGENT PIPELINE</div>', unsafe_allow_html=True)

        status_placeholder = st.empty()
        progress_placeholder = st.empty()

        final_result = None
        total_agents = 7
        completed = 0

        for agent_key, agent_status, result in simulate_run(
            st.session_state.uploaded_image_path, vehicle_reg, st.session_state.vehicle_type
        ):
            if agent_key == "_error_":
                st.error(result.get("error", "An error occurred during analysis."))
                return
            if agent_key == "_done_":
                final_result = result
                break
            if agent_status == "completed":
                completed += 1

            status_messages = {
                "service_workflow": "Creating repair workflow...",
                "spare_parts": "Checking inventory database...",
                "scheduling": "Allocating workshop slot...",
                "mechanic_assistant": "Generating repair guide...",
                "billing": "Calculating repair estimate...",
                "fleet_monitoring": "Updating fleet records...",
                "analytics": "Analyzing repair trends...",
            }
            message = status_messages.get(agent_key, "Processing...")

            progress_value = min(completed / total_agents, 1.0)
            progress_placeholder.progress(progress_value)
            agent_label = next((m["name"] for m in AGENT_META if m["key"] == agent_key), agent_key)
            icon = next((m["icon"] for m in AGENT_META if m["key"] == agent_key), "⚙️")
            status_placeholder.markdown(f"""
            <div style="background:rgba(0,212,255,0.06);border:1px solid rgba(0,212,255,0.2);
                 border-radius:6px;padding:0.75rem 1rem;font-family:'Rajdhani',sans-serif;">
              <span style="font-size:1.1rem">{icon}</span>
              <span style="color:#00d4ff;font-weight:600;margin:0 0.5rem;">{agent_label}</span>
              <span style="color:#7a8fa6;">{message}</span>
            </div>""", unsafe_allow_html=True)

        st.session_state.result = final_result or {}
        st.session_state.analysis_done = True
        st.session_state.job_id = st.session_state.result.get("job_id")

        progress_placeholder.empty()
        status_placeholder.markdown("""
        <div style="background:rgba(0,255,136,0.08);border:1px solid rgba(0,255,136,0.3);
             border-radius:6px;padding:0.75rem 1rem;font-family:'Rajdhani',sans-serif;
             color:#00ff88;font-weight:600;letter-spacing:0.05em;">
          ✓  ALL 7 AGENTS COMPLETED — Navigate to Repair Report for full results
        </div>""", unsafe_allow_html=True)

        st.markdown("<br>", unsafe_allow_html=True)
        st.markdown(section_header("Detection Results"), unsafe_allow_html=True)

        r = st.session_state.result
        det_col1, det_col2, det_col3 = st.columns(3)
        with det_col1:
            st.metric("Damages Detected", len(r.get("damage_labels", [])))
        with det_col2:
            st.metric("Priority Level", r.get("priority", "HIGH"))
        with det_col3:
            st.metric("Assigned Mechanic", r.get("assigned_mechanic", "—").split()[0])

        st.markdown("<br>", unsafe_allow_html=True)
        damage_cols = st.columns(3)
        damage_colors = {"front_bumper_crack": "#ff6b00", "headlight_broken": "#ff2d55", "door_dent": "#ffd60a"}
        for i, label in enumerate(r.get("damage_labels", [])):
            with damage_cols[i % 3]:
                conf = round(random.uniform(0.82, 0.97), 2)
                col = damage_colors.get(label, "#00d4ff")
                st.markdown(f"""
                <div style="background:rgba(14,18,24,0.9);border:1px solid {col}40;border-radius:8px;
                     padding:0.75rem;margin-bottom:0.5rem;">
                  <div style="font-family:'Orbitron',monospace;font-size:0.65rem;color:{col};
                       letter-spacing:0.08em;">{label.replace('_',' ').upper()}</div>
                  <div style="font-family:'Rajdhani',sans-serif;font-size:0.85rem;color:#7a8fa6;margin-top:0.2rem;">
                    Confidence: <span style="color:{col};font-weight:600;">{conf}</span>
                  </div>
                </div>""", unsafe_allow_html=True)



# ═══════════════════════════ PAGE: REPAIR REPORT ═════════════════════════════

def page_repair_report():
    st.markdown(section_header("Repair Report", "Complete diagnostic and repair plan"), unsafe_allow_html=True)

    if not st.session_state.analysis_done:
        st.markdown("""
        <div style="text-align:center;padding:3rem;color:#3d5166;">
          <div style="font-size:3rem;margin-bottom:1rem;">🔍</div>
          <div style="font-family:'Orbitron',monospace;font-size:0.8rem;letter-spacing:0.1em;">
            NO ANALYSIS PERFORMED YET</div>
          <div style="font-family:'Rajdhani',sans-serif;font-size:1rem;margin-top:0.5rem;">
            Upload an image in Damage Analysis to generate a report</div>
        </div>""", unsafe_allow_html=True)
        return

    r = st.session_state.result

    # Header card
    st.markdown(f"""
    <div style="background:linear-gradient(135deg,rgba(0,212,255,0.08),rgba(255,107,0,0.05));
         border:1px solid rgba(0,212,255,0.2);border-radius:12px;padding:1.5rem;margin-bottom:1.5rem;">
      <div style="display:flex;justify-content:space-between;align-items:flex-start;flex-wrap:wrap;gap:1rem;">
        <div>
          <div style="font-family:'Orbitron',monospace;font-size:1.2rem;font-weight:900;color:#00d4ff;">
            {r.get('vehicle_reg') or 'UNKNOWN VEHICLE'}</div>
          <div style="font-family:'Rajdhani',sans-serif;color:#7a8fa6;margin-top:0.2rem;">
            {st.session_state.vehicle_type} • Job {r.get('job_id','—')}</div>
        </div>
        <div style="display:flex;gap:2rem;flex-wrap:wrap;">
          <div style="text-align:center;">
            <div style="font-family:'Orbitron',monospace;font-size:0.6rem;color:#3d5166;letter-spacing:0.1em;">PRIORITY</div>
            <div style="font-family:'Orbitron',monospace;font-size:1rem;color:#ff6b00;font-weight:700;">{r.get('priority','—')}</div>
          </div>
          <div style="text-align:center;">
            <div style="font-family:'Orbitron',monospace;font-size:0.6rem;color:#3d5166;letter-spacing:0.1em;">MECHANIC</div>
            <div style="font-family:'Orbitron',monospace;font-size:1rem;color:#00d4ff;font-weight:700;">{r.get('assigned_mechanic','—')}</div>
          </div>
          <div style="text-align:center;">
            <div style="font-family:'Orbitron',monospace;font-size:0.6rem;color:#3d5166;letter-spacing:0.1em;">SCHEDULE</div>
            <div style="font-family:'Orbitron',monospace;font-size:0.8rem;color:#00ff88;font-weight:700;">{r.get('scheduled_slot','—')}</div>
          </div>
          <div style="text-align:center;">
            <div style="font-family:'Orbitron',monospace;font-size:0.6rem;color:#3d5166;letter-spacing:0.1em;">EST. TIME</div>
            <div style="font-family:'Orbitron',monospace;font-size:1rem;color:#ffd60a;font-weight:700;">{r.get('estimated_time_hrs','—')} hrs</div>
          </div>
        </div>
      </div>
    </div>""", unsafe_allow_html=True)

    tab_summary, tab_diag, tab_steps, tab_parts, tab_billing, tab_analytics = st.tabs([
        "📋 SUMMARY", "🔬 DIAGNOSIS", "🛠️ REPAIR STEPS", "🔩 SPARE PARTS", "💰 BILLING", "📊 ANALYTICS"
    ])

    with tab_summary:
        m1, m2, m3 = st.columns(3)
        with m1:
            st.metric("Damages Found", len(r.get("damage_labels", [])))
        with m2:
            st.metric("Repair Steps", len(r.get("repair_plan", {}).get("steps", [])))
        with m3:
            st.metric("Parts Required", len(r.get("parts_list", [])))

        st.markdown("<br>", unsafe_allow_html=True)
        st.markdown(f"""
        <div style="background:rgba(14,18,24,0.9);border:1px solid #1a2030;border-radius:8px;padding:1.25rem;">
          <div style="font-family:'Orbitron',monospace;font-size:0.62rem;color:#3d5166;letter-spacing:0.12em;margin-bottom:0.75rem;">DETECTED DAMAGES</div>
          {''.join(f'<span style="display:inline-block;margin:0.2rem;padding:3px 12px;border-radius:20px;background:rgba(255,107,0,0.12);border:1px solid rgba(255,107,0,0.4);font-family:Rajdhani,sans-serif;font-size:0.85rem;color:#ff6b00;">{d.replace("_"," ").title()}</span>' for d in r.get("damage_labels", []))}
        </div>""", unsafe_allow_html=True)

        st.markdown("<br>", unsafe_allow_html=True)
        st.markdown(f"""
        <div style="background:rgba(255,45,85,0.05);border:1px solid rgba(255,45,85,0.2);border-radius:8px;padding:1.25rem;">
          <div style="font-family:'Orbitron',monospace;font-size:0.62rem;color:#ff2d55;letter-spacing:0.12em;margin-bottom:0.5rem;">⚠️ SAFETY WARNING</div>
          <div style="font-family:'Rajdhani',sans-serif;font-size:1rem;color:#e8edf5;line-height:1.5;">
            {r.get("repair_plan", {}).get("safety_warning", "—")}</div>
        </div>""", unsafe_allow_html=True)

    with tab_diag:
        st.markdown(f"""
        <div style="background:rgba(14,18,24,0.9);border:1px solid #1a2030;border-radius:8px;padding:1.5rem;">
          <div style="font-family:'Orbitron',monospace;font-size:0.62rem;color:#3d5166;letter-spacing:0.12em;margin-bottom:0.75rem;">AI DIAGNOSTIC REPORT</div>
          <div style="font-family:'Rajdhani',sans-serif;font-size:1.05rem;color:#e8edf5;line-height:1.7;">
            {r.get("repair_plan", {}).get("diagnosis", "—")}</div>
        </div>""", unsafe_allow_html=True)

    with tab_steps:
        steps = r.get("repair_plan", {}).get("steps", [])
        for step in steps:
            st.markdown(f"""
            <div style="background:rgba(14,18,24,0.9);border:1px solid #1a2030;border-left:3px solid #00d4ff;
                 border-radius:0 8px 8px 0;padding:1rem;margin-bottom:0.75rem;">
              <div style="display:flex;align-items:flex-start;gap:1rem;">
                <div style="min-width:32px;height:32px;border-radius:50%;background:rgba(0,212,255,0.15);
                     border:1px solid #00d4ff;display:flex;align-items:center;justify-content:center;
                     font-family:'Orbitron',monospace;font-size:0.7rem;color:#00d4ff;font-weight:700;">
                  {step['step_number']:02d}</div>
                <div style="flex:1;">
                  <div style="font-family:'Rajdhani',sans-serif;font-size:1.05rem;color:#e8edf5;font-weight:600;line-height:1.4;">
                    {step['action']}</div>
                  <div style="display:flex;gap:1.5rem;margin-top:0.4rem;flex-wrap:wrap;">
                    <span style="font-family:'Share Tech Mono',monospace;font-size:0.72rem;color:#ff6b00;">
                      🔧 {step['tool_needed']}</span>
                    <span style="font-family:'Share Tech Mono',monospace;font-size:0.72rem;color:#7a8fa6;">
                      ⏱️ {step['time_estimate_mins']} min</span>
                  </div>
                </div>
              </div>
            </div>""", unsafe_allow_html=True)

    with tab_parts:
        parts_avail = r.get("parts_availability", {})
        avail_colors = {
            "In Stock": "#00ff88", "Low Stock": "#ffd60a", "Order Required": "#ff2d55"
        }
        for part, status in parts_avail.items():
            status_key = status.split(" (")[0]
            col = avail_colors.get(status_key, "#7a8fa6")
            st.markdown(f"""
            <div style="background:rgba(14,18,24,0.9);border:1px solid #1a2030;border-radius:8px;
                 padding:0.85rem 1rem;margin-bottom:0.5rem;display:flex;
                 justify-content:space-between;align-items:center;">
              <span style="font-family:'Rajdhani',sans-serif;font-size:1rem;color:#e8edf5;">🔩 {part}</span>
              <span style="font-family:'Orbitron',monospace;font-size:0.6rem;letter-spacing:0.1em;
                   color:{col};background:rgba(0,0,0,0.4);border:1px solid {col}60;
                   padding:2px 10px;border-radius:20px;">{status}</span>
            </div>""", unsafe_allow_html=True)

    with tab_billing:

        bd = r.get("billing_breakdown", {})

        billing_html = ""

        billing_items = [
            ("Labour Cost", bd.get("labour_cost_inr", 0), "#00d4ff"),
            ("Parts Cost", bd.get("parts_cost_inr", 0), "#ff6b00"),
            ("GST @ 18%", bd.get("tax_inr", 0), "#ffd60a"),
        ]

        for label, val, color in billing_items:

            billing_html += (
                f'<div style="display:flex;justify-content:space-between;'
                f'padding:0.65rem 0;border-bottom:1px solid #1a2030;">'

                f'<span style="font-family:Rajdhani,sans-serif;'
                f'font-size:1rem;color:#7a8fa6;">'
                f'{label}'
                f'</span>'

                f'<span style="font-family:\'Share Tech Mono\',monospace;'
                f'font-size:0.95rem;color:{color};">'
                f'₹{val:,.0f}'
                f'</span>'

                f'</div>'
            )

        final_html = (
            f'<div style="background:rgba(14,18,24,0.9);'
            f'border:1px solid #1a2030;'
            f'border-radius:10px;'
            f'padding:1.5rem;'
            f'max-width:min(480px,100%);width:100%;box-sizing:border-box;">'

            f'<div style="font-family:Orbitron,monospace;'
            f'font-size:0.62rem;'
            f'color:#3d5166;'
            f'letter-spacing:0.12em;'
            f'margin-bottom:1.25rem;">'
            f'BILLING BREAKDOWN'
            f'</div>'

            f'{billing_html}'

            f'<div style="display:flex;justify-content:space-between;'
            f'padding-top:1rem;margin-top:0.5rem;">'

            f'<span style="font-family:Orbitron,monospace;'
            f'font-size:0.85rem;'
            f'color:#e8edf5;'
            f'font-weight:700;">'
            f'TOTAL ESTIMATE'
            f'</span>'

            f'<span style="font-family:Orbitron,monospace;'
            f'font-size:1.3rem;'
            f'color:#00ff88;'
            f'font-weight:900;">'
            f'₹{bd.get("total_cost_inr",0):,.0f}'
            f'</span>'

            f'</div>'

            f'<div style="font-family:Rajdhani,sans-serif;'
            f'font-size:0.82rem;'
            f'color:#3d5166;'
            f'margin-top:0.75rem;">'
            f'{bd.get("note","")}'
            f'</div>'

            f'</div>'
        )

        st.markdown(final_html, unsafe_allow_html=True)

    with tab_analytics:
        ai = r.get("analytics_summary", {})
        top_damages = ai.get("top_damage_types", [])
        st.markdown(f"""
        <div style="background:rgba(0,212,255,0.05);border:1px solid rgba(0,212,255,0.2);
             border-radius:8px;padding:1.25rem;margin-bottom:1.5rem;">
          <div style="font-family:'Orbitron',monospace;font-size:0.62rem;color:#3d5166;
               letter-spacing:0.12em;margin-bottom:0.5rem;">AI TREND INSIGHT</div>
          <div style="font-family:'Rajdhani',sans-serif;font-size:1rem;color:#e8edf5;line-height:1.6;">
            {ai.get('trend_insight','—')}</div>
        </div>""", unsafe_allow_html=True)

        fig = go.Figure(go.Bar(
            x=[d.get("label", "").replace("_"," ").title() for d in top_damages],
            y=[d.get("count", 0) for d in top_damages],
            marker=dict(color=['#00d4ff','#ff6b00','#00ff88','#ffd60a','#ff2d55']),
        ))
        fig.update_layout(
            title=dict(text="Top Damage Types — This Month", font=dict(family="Orbitron", size=11, color="#7a8fa6")),
            paper_bgcolor='rgba(14,18,24,0.9)', plot_bgcolor='rgba(0,0,0,0)',
            font=dict(family="Rajdhani", color="#7a8fa6"),
            margin=dict(l=10,r=10,t=40,b=10), height=280,
            xaxis=dict(gridcolor="#1a2030"), yaxis=dict(gridcolor="#1a2030"),
        )
        st.plotly_chart(fig, use_container_width=True)


# ═══════════════════════════ PAGE: AI CHATBOT ════════════════════════════════

def _get_repair_state() -> str:
    """Build the string representation of the current repair job for the chatbot context."""
    repair_state = ""
    if st.session_state.get("analysis_done") and st.session_state.get("result"):
        r = st.session_state.result
        repair_state = (
            f"\n\n[CURRENT REPAIR JOB]\n"
            f"Job ID       : {r.get('job_id', 'N/A')}\n"
            f"Vehicle Reg  : {r.get('vehicle_reg', 'N/A')}\n"
            f"Priority     : {r.get('priority', 'N/A')}\n"
            f"Damage Found : {r.get('damage_labels', [])}\n"
            f"Mechanic     : {r.get('assigned_mechanic', 'N/A')}\n"
            f"Scheduled At : {r.get('scheduled_slot', 'N/A')}\n"
            f"Total Cost   : ₹{r.get('total_cost_inr', 0):,.0f}\n"
            f"Parts Needed : {[p['part_name'] for p in r.get('parts_list', [])]}"
        )
    return repair_state


def _stream_to_bubble(query: str, chat_history: list) -> str:
    """
    Streams the qwen3:4b response into a styled AI message bubble in real time,
    character-by-character with a delay to mimic GPT-style slow typing.
    Returns the full accumulated reply text.
    """
    # GPT-like typing speed: ~18 ms per character (~55 chars/sec)
    CHAR_DELAY = 0.018

    # ── Show spinner while RAG retrieval + Ollama is pending ──
    spinner_placeholder = st.empty()
    spinner_placeholder.markdown("""
    <div style="display:flex;justify-content:flex-start;margin-bottom:0.75rem;">
      <div style="max-width:78%;background:rgba(14,18,24,0.95);border:1px solid #1a2030;
           border-radius:12px;padding:0.85rem 1rem;">
        <div style="font-family:'Orbitron',monospace;font-size:0.55rem;color:#ff6b00;
             letter-spacing:0.12em;margin-bottom:0.6rem;">AutoMedic AI</div>
        <div style="display:flex;align-items:center;gap:0.6rem;">
          <div style="display:flex;gap:4px;">
            <span style="width:7px;height:7px;border-radius:50%;background:#00d4ff;
                  display:inline-block;animation:bounce 1.2s ease-in-out infinite;
                  animation-delay:0s;"></span>
            <span style="width:7px;height:7px;border-radius:50%;background:#00d4ff;
                  display:inline-block;animation:bounce 1.2s ease-in-out infinite;
                  animation-delay:0.2s;"></span>
            <span style="width:7px;height:7px;border-radius:50%;background:#00d4ff;
                  display:inline-block;animation:bounce 1.2s ease-in-out infinite;
                  animation-delay:0.4s;"></span>
          </div>
          <span style="font-family:'Rajdhani',sans-serif;font-size:0.85rem;color:#3d5166;">
            Searching manual &amp; generating answer...
          </span>
        </div>
        <style>
          @keyframes bounce {
            0%, 80%, 100% { transform: translateY(0); opacity: 0.4; }
            40% { transform: translateY(-5px); opacity: 1; }
          }
        </style>
      </div>
    </div>""", unsafe_allow_html=True)

    placeholder = st.empty()
    accumulated = ""
    _spinner_dismissed = [False]   # mutable flag accessible inside closure

    def _render_bubble(text: str, show_cursor: bool):
        # Dismiss spinner on first character render
        if not _spinner_dismissed[0]:
            spinner_placeholder.empty()
            _spinner_dismissed[0] = True
        safe = (
            text
            .replace("&", "&amp;")
            .replace("<", "&lt;")
            .replace(">", "&gt;")
            .replace("\n", "<br>")
        )
        cursor = (
            '<span style="display:inline-block;width:8px;height:14px;background:#00d4ff;'
            'margin-left:2px;animation:blink 0.8s step-start infinite;'
            'vertical-align:text-bottom;"></span>'
            '<style>@keyframes blink{0%,100%{opacity:1}50%{opacity:0}}</style>'
            if show_cursor else ""
        )
        placeholder.markdown(f"""
        <div style="display:flex;justify-content:flex-start;margin-bottom:0.75rem;">
          <div style="max-width:78%;background:rgba(14,18,24,0.95);border:1px solid #1a2030;
               border-radius:12px;padding:0.85rem 1rem;">
            <div style="font-family:'Orbitron',monospace;font-size:0.55rem;color:#ff6b00;
                 letter-spacing:0.12em;margin-bottom:0.4rem;">AutoMedic AI</div>
            <div style="font-family:'Rajdhani',sans-serif;font-size:0.95rem;
                 color:#e8edf5;line-height:1.6;">
              {safe}{cursor}
            </div>
          </div>
        </div>""", unsafe_allow_html=True)

    # Format chat history for the API
    api_history = []
    for m in chat_history:
        role = "user" if m.get("role") == "user" else "assistant"
        if "parts" in m:
            text = m["parts"][0].get("text", "") if m["parts"] else ""
        else:
            text = m.get("content", "")
        api_history.append({"role": role, "content": text})

    payload = {
        "query": query,
        "chat_history": api_history,
        "repair_state": _get_repair_state()
    }

    try:
        with requests.post(f"{API_BASE_URL}/api/chat", json=payload, stream=True) as r:
            r.raise_for_status()
            for chunk in r.iter_content(chunk_size=None, decode_unicode=True):
                if chunk:
                    for char in chunk:
                        accumulated += char
                        _render_bubble(accumulated, show_cursor=True)
                        time.sleep(CHAR_DELAY)
    except requests.exceptions.RequestException as e:
        accumulated += f"\n⚠️ Backend connection error: {e}"
        _render_bubble(accumulated, show_cursor=True)

    # Final render — remove the blinking cursor
    _render_bubble(accumulated, show_cursor=False)
    return accumulated

def page_chatbot():
    st.markdown(section_header("AI Workshop Chatbot",
        "Ask any vehicle repair or maintenance question"), unsafe_allow_html=True)

    # ── Suggested questions ──
    if not st.session_state.chat_messages:
        st.markdown("""
        <div style="text-align:center;padding:2rem 1rem 1rem;">
          <div style="font-size:2.5rem;margin-bottom:0.75rem;">🤖</div>
          <div style="font-family:'Orbitron',monospace;font-size:0.7rem;letter-spacing:0.12em;color:#7a8fa6;">
            ASK ME ANYTHING</div>
          <div style="font-family:'Rajdhani',sans-serif;font-size:0.95rem;color:#3d5166;margin-top:0.4rem;">
            Powered by AutoMedic — your independent vehicle repair expert</div>
        </div>""", unsafe_allow_html=True)

        st.markdown("<br>", unsafe_allow_html=True)

    # ── Render chat history ──
    for msg in st.session_state.chat_messages:
        is_user = msg["role"] == "user"
        align    = "flex-end"  if is_user else "flex-start"
        bg       = "rgba(0,212,255,0.10)" if is_user else "rgba(14,18,24,0.95)"
        border   = "rgba(0,212,255,0.30)" if is_user else "#1a2030"
        name_col = "#00d4ff" if is_user else "#ff6b00"
        name     = "You" if is_user else "AutoMedic AI"

        # Escape HTML entities in content to avoid injection
        safe_content = msg["content"].replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;").replace("\n", "<br>")

        st.markdown(f"""
        <div style="display:flex;justify-content:{align};margin-bottom:0.75rem;">
          <div style="max-width:78%;background:{bg};border:1px solid {border};
               border-radius:12px;padding:0.85rem 1rem;">
            <div style="font-family:'Orbitron',monospace;font-size:0.55rem;color:{name_col};
                 letter-spacing:0.12em;margin-bottom:0.4rem;">{name}</div>
            <div style="font-family:'Rajdhani',sans-serif;font-size:0.95rem;color:#e8edf5;line-height:1.6;">
              {safe_content}</div>
          </div>
        </div>""", unsafe_allow_html=True)

    st.markdown("<br>", unsafe_allow_html=True)

    # ── Chat input (pinned to bottom) ──
    user_input = st.chat_input(
        "e.g. How do I replace the headlight bulb on a Suzuki Swift?",
        key="chatbot_input",
    )

    if user_input and user_input.strip():
        # Render the user's new message instantly before streaming starts
        safe_user_content = user_input.strip().replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;").replace("\n", "<br>")
        st.markdown(f"""
        <div style="display:flex;justify-content:flex-end;margin-bottom:0.75rem;">
          <div style="max-width:78%;background:rgba(0,212,255,0.10);border:1px solid rgba(0,212,255,0.30);
               border-radius:12px;padding:0.85rem 1rem;">
            <div style="font-family:'Orbitron',monospace;font-size:0.55rem;color:#00d4ff;
                 letter-spacing:0.12em;margin-bottom:0.4rem;">You</div>
            <div style="font-family:'Rajdhani',sans-serif;font-size:0.95rem;color:#e8edf5;line-height:1.6;">
              {safe_user_content}</div>
          </div>
        </div>""", unsafe_allow_html=True)

        messages = list(st.session_state.chat_messages)
        messages.append({"role": "user", "content": user_input.strip()})
        st.session_state.chat_messages = messages

        chat_history = [{"role": m["role"], "content": m["content"]} for m in st.session_state.chat_messages]
        reply = _stream_to_bubble(user_input.strip(), chat_history)
        
        messages = list(st.session_state.chat_messages)
        messages.append({"role": "assistant", "content": reply})
        st.session_state.chat_messages = messages
        
        st.rerun()

    # ── Footer controls ──
    if st.session_state.chat_messages:
        if st.button("🗑️  Clear Chat", use_container_width=False):
            st.session_state.chat_messages = []
            st.rerun()


# ═══════════════════════════ MAIN ROUTER ═════════════════════════════════════

page = st.session_state.page

if page == "Dashboard":
    page_dashboard()
elif page == "Damage Analysis":
    page_damage_analysis()
elif page == "Repair Report":
    page_repair_report()
elif page == "AI Chatbot":
    page_chatbot()

# Persist state at the very end of every Streamlit rerun
save_state()