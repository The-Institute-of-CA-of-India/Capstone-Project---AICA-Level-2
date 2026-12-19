"""Animated, colourful dashboard pieces for the Streamlit interface.

Everything here returns HTML strings (rendered with st.markdown(..., unsafe_allow_html=True)) or
the global theme CSS. Pure CSS animations - no JavaScript - so they work inside Streamlit's page
and calm down automatically when Windows "Show animations" is switched off (prefers-reduced-motion).
"""
from __future__ import annotations

import datetime as _dt
import html
import math
from typing import Any, Iterable

# --------------------------------------------------------------------------------------- palette
C = {
    "indigo": "#4F46E5", "blue": "#2563EB", "sky": "#0EA5E9", "cyan": "#0891B2", "teal": "#0D9488",
    "green": "#10B981", "emerald": "#059669", "amber": "#F59E0B", "orange": "#EA580C",
    "rose": "#E11D48", "violet": "#7C3AED", "slate": "#64748B", "ink": "#0F172A",
}

# grouped task statuses for the charts: key -> (label, colour)
STATUS_GROUPS = {
    "COMPLETED": ("Completed", C["green"]),
    "PENDING": ("In progress", C["blue"]),
    "FAILED": ("Failed", C["rose"]),
    "MANUAL": ("Needs attention", C["amber"]),
    "NO_DATA": ("No data", "#94A3B8"),
    "OTHER": ("Skipped / N.A.", "#CBD5E1"),
}
_PENDING = {"QUEUED", "REQUESTED", "AVAILABLE", "DOWNLOADED"}


def group_of(status: str) -> str:
    if status in _PENDING:
        return "PENDING"
    return status if status in STATUS_GROUPS else "OTHER"


def esc(v: Any) -> str:
    return html.escape(str(v if v not in (None, "") else "-"))


def _one_line(s: str) -> str:
    """Markdown turns indented lines into code blocks - keep every HTML snippet on one line."""
    return " ".join(x.strip() for x in s.splitlines() if x.strip())


# --------------------------------------------------------------------------------------- icons (inline SVG)
_IC = {
    "users": '<path d="M16 21v-2a4 4 0 0 0-4-4H6a4 4 0 0 0-4 4v2"/><circle cx="9" cy="7" r="4"/><path d="M22 21v-2a4 4 0 0 0-3-3.87"/><path d="M16 3.13a4 4 0 0 1 0 7.75"/>',
    "check-user": '<path d="M16 21v-2a4 4 0 0 0-4-4H6a4 4 0 0 0-4 4v2"/><circle cx="9" cy="7" r="4"/><polyline points="16 11 18 13 22 9"/>',
    "target": '<circle cx="12" cy="12" r="10"/><circle cx="12" cy="12" r="6"/><circle cx="12" cy="12" r="2"/>',
    "award": '<circle cx="12" cy="8" r="6"/><path d="M15.48 12.89 17 22l-5-3-5 3 1.52-9.11"/>',
    "file": '<path d="M14 2H6a2 2 0 0 0-2 2v16a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2V8z"/><polyline points="14 2 14 8 20 8"/><path d="m9 15 2 2 4-4"/>',
    "clock": '<circle cx="12" cy="12" r="10"/><polyline points="12 6 12 12 16 14"/>',
    "x": '<circle cx="12" cy="12" r="10"/><path d="m15 9-6 6"/><path d="m9 9 6 6"/>',
    "alert": '<path d="m21.73 18-8-14a2 2 0 0 0-3.48 0l-8 14A2 2 0 0 0 4 21h16a2 2 0 0 0 1.73-3"/><path d="M12 9v4"/><path d="M12 17h.01"/>',
    "activity": '<polyline points="22 12 18 12 15 21 9 3 6 12 2 12"/>',
    "shield": '<path d="M20 13c0 5-3.5 7.5-7.66 8.95a1 1 0 0 1-.67-.01C7.5 20.5 4 18 4 13V6a1 1 0 0 1 1-1c2 0 4.5-1.2 6.24-2.72a1.17 1.17 0 0 1 1.52 0C14.51 3.81 17 5 19 5a1 1 0 0 1 1 1z"/><path d="m9 12 2 2 4-4"/>',
}


def icon(name: str, size: int = 20) -> str:
    return (f'<svg width="{size}" height="{size}" viewBox="0 0 24 24" fill="none" stroke="currentColor" '
            f'stroke-width="2" stroke-linecap="round" stroke-linejoin="round">{_IC[name]}</svg>')


# --------------------------------------------------------------------------------------- global theme
THEME_CSS = """
<style>
@import url('https://fonts.googleapis.com/css2?family=Inter:wght@400;500;600;700;800&family=JetBrains+Mono:wght@400;500&display=swap');
@property --n { syntax: '<integer>'; initial-value: 0; inherits: false; }
@property --p { syntax: '<number>'; initial-value: 0; inherits: false; }
:root{
  --ink:#0F172A; --muted:#64748B; --line:#E2E8F0; --card:#FFFFFF; --bg:#F4F6FB;
  --shadow:0 1px 2px rgba(15,23,42,.04),0 4px 16px rgba(15,23,42,.06);
  --shadow-h:0 10px 30px rgba(15,23,42,.12);
}
html,body,[data-testid="stAppViewContainer"]{font-family:'Inter',system-ui,-apple-system,'Segoe UI',sans-serif}
[data-testid="stAppViewContainer"]{background:
  radial-gradient(1200px 500px at 100% -10%,rgba(99,102,241,.07),transparent 60%),
  radial-gradient(900px 400px at -10% 110%,rgba(16,185,129,.06),transparent 60%),var(--bg)}
[data-testid="stHeader"]{background:transparent}
div.block-container{padding-top:1.2rem;padding-bottom:1.5rem;max-width:1500px}
div[data-testid="stMetricValue"]{font-size:1.7rem}
code,pre{font-family:'JetBrains Mono',Consolas,monospace!important}
[data-testid="stCode"] pre,[data-testid="stCode"] code{font-size:.76rem!important;line-height:1.55!important}
[data-testid="stCode"]>div{border-radius:16px;border:1px solid var(--line);box-shadow:var(--shadow)}

/* ---------- sidebar ---------- */
section[data-testid="stSidebar"]{background:linear-gradient(180deg,#0B1229 0%,#131C3D 55%,#1B1446 100%)}
section[data-testid="stSidebar"] *{color:#CBD5E1}
section[data-testid="stSidebar"] h2{color:#fff!important;font-weight:800;letter-spacing:-.02em}
section[data-testid="stSidebar"] hr{border-color:rgba(255,255,255,.08)}
section[data-testid="stSidebar"] div[role="radiogroup"]{gap:2px;width:100%;align-items:stretch}
section[data-testid="stSidebar"] [data-testid="stRadio"],section[data-testid="stSidebar"] [data-testid="stRadio"]>div{width:100%}
section[data-testid="stSidebar"] div[role="radiogroup"] label{
  padding:9px 14px;border-radius:10px;margin:0;width:100%;box-sizing:border-box;transition:all .25s ease;position:relative}
section[data-testid="stSidebar"] div[role="radiogroup"] label>div:first-child:not(:has([data-testid="stMarkdownContainer"])),
section[data-testid="stSidebar"] div[role="radiogroup"] label div:has(> [data-testid="stMarkdownContainer"])>div:not([data-testid]){display:none}
section[data-testid="stSidebar"] div[role="radiogroup"] label:hover{background:rgba(255,255,255,.06);transform:translateX(3px)}
section[data-testid="stSidebar"] div[role="radiogroup"] label:has(input:checked){
  background:linear-gradient(90deg,rgba(99,102,241,.95),rgba(14,165,233,.85));
  box-shadow:0 6px 18px rgba(79,70,229,.35)}
section[data-testid="stSidebar"] div[role="radiogroup"] label:has(input:checked) *{color:#fff!important;font-weight:600}
section[data-testid="stSidebar"] .stButton button{background:rgba(255,255,255,.06);border:1px solid rgba(255,255,255,.12)}
section[data-testid="stSidebar"] .stButton button:hover{background:rgba(225,29,72,.85);border-color:transparent}
section[data-testid="stSidebar"] .stButton button:hover *{color:#fff}
section[data-testid="stSidebar"] [data-testid="stProgress"] div[role="progressbar"]>div>div{
  background:linear-gradient(90deg,#6366F1,#0EA5E9,#10B981)!important}
.mode-live,.mode-sim{display:inline-flex;align-items:center;gap:7px;padding:4px 12px;border-radius:999px;font-weight:700;font-size:.72rem;letter-spacing:.06em}
.mode-live{background:rgba(16,185,129,.15);color:#34D399!important;border:1px solid rgba(16,185,129,.35)}
.mode-sim{background:rgba(245,158,11,.15);color:#FBBF24!important;border:1px solid rgba(245,158,11,.35)}
.mode-live::before,.mode-sim::before{content:"";width:7px;height:7px;border-radius:50%;background:currentColor;animation:pulse 1.8s infinite}

/* ---------- action bar ---------- */
.st-key-actionbar{background:rgba(255,255,255,.75);backdrop-filter:blur(10px);border:1px solid var(--line);
  border-radius:16px;padding:10px 12px;box-shadow:var(--shadow);margin-bottom:.4rem}
.st-key-actionbar button{border:0!important;border-radius:11px!important;font-weight:600!important;color:#fff!important;
  transition:transform .18s ease,box-shadow .18s ease,filter .18s ease!important;min-height:2.6rem}
.st-key-actionbar button p{color:#fff!important;font-weight:600!important;font-size:.86rem}
.st-key-actionbar button:not(:disabled):hover{transform:translateY(-2px);filter:brightness(1.07)}
.st-key-actionbar button:disabled{opacity:.38;filter:grayscale(.35)}
.st-key-actionbar [data-testid="stColumn"]:nth-child(1) button{background:linear-gradient(135deg,#10B981,#059669)!important;box-shadow:0 6px 16px rgba(16,185,129,.35)}
.st-key-actionbar [data-testid="stColumn"]:nth-child(2) button{background:linear-gradient(135deg,#FBBF24,#F59E0B)!important}
.st-key-actionbar [data-testid="stColumn"]:nth-child(3) button{background:linear-gradient(135deg,#38BDF8,#0284C7)!important}
.st-key-actionbar [data-testid="stColumn"]:nth-child(4) button{background:linear-gradient(135deg,#FB7185,#E11D48)!important}
.st-key-actionbar [data-testid="stColumn"]:nth-child(5) button{background:linear-gradient(135deg,#A78BFA,#7C3AED)!important}
.st-key-actionbar [data-testid="stColumn"]:nth-child(6) button{background:linear-gradient(135deg,#6366F1,#4338CA)!important}
.st-key-actionbar [data-testid="stColumn"]:nth-child(7) button{background:linear-gradient(135deg,#22D3EE,#0891B2)!important}
.st-key-actionbar [data-testid="stColumn"]:nth-child(8) button{background:linear-gradient(135deg,#64748B,#334155)!important}

/* ---------- generic dashboard pieces ---------- */
.dz-hero{position:relative;overflow:hidden;border-radius:22px;padding:26px 30px;color:#fff;margin:.3rem 0 1.1rem;
  background:linear-gradient(120deg,#312E81,#4F46E5,#0EA5E9,#0D9488,#4F46E5);background-size:320% 320%;
  animation:heroflow 16s ease infinite,rise .6s ease both;box-shadow:0 18px 40px rgba(79,70,229,.28);
  display:flex;align-items:center;justify-content:space-between;gap:24px}
.dz-hero::before,.dz-hero::after{content:"";position:absolute;border-radius:50%;filter:blur(2px);opacity:.35;pointer-events:none}
.dz-hero::before{width:260px;height:260px;right:16%;top:-120px;background:radial-gradient(circle,#fff6,transparent 70%);animation:float 9s ease-in-out infinite}
.dz-hero::after{width:180px;height:180px;left:38%;bottom:-110px;background:radial-gradient(circle,#A5F3FC88,transparent 70%);animation:float 11s ease-in-out infinite reverse}
.dz-hero h1{color:#fff!important;font-size:1.85rem!important;font-weight:800!important;margin:0!important;padding:0!important;letter-spacing:-.02em}
.dz-hero .sub{opacity:.88;font-size:.93rem;margin-top:6px}
.dz-hero .chips{display:flex;gap:8px;flex-wrap:wrap;margin-top:14px}
.dz-chip{background:rgba(255,255,255,.16);border:1px solid rgba(255,255,255,.25);backdrop-filter:blur(6px);
  padding:5px 12px;border-radius:999px;font-size:.78rem;font-weight:600;display:inline-flex;align-items:center;gap:6px}
.dz-ring{position:relative;width:118px;height:118px;flex:0 0 auto;z-index:1}
.dz-ring svg{transform:rotate(-90deg)}
.dz-ring .val{position:absolute;inset:0;display:flex;flex-direction:column;align-items:center;justify-content:center}
.dz-ring .val b{font-size:1.6rem;font-weight:800;line-height:1}
.dz-ring .val span{font-size:.68rem;opacity:.85;text-transform:uppercase;letter-spacing:.08em;margin-top:3px}
.dz-ring circle.arc{animation:ringdraw 1.6s cubic-bezier(.2,.8,.2,1) both .2s}

.dz-grid{display:grid;grid-template-columns:repeat(4,minmax(0,1fr));gap:16px;margin-bottom:16px}
@media (max-width:1100px){.dz-grid{grid-template-columns:repeat(2,minmax(0,1fr))}}
.dz-kpi{position:relative;background:var(--card);border:1px solid var(--line);border-radius:18px;padding:18px 18px 16px;
  box-shadow:var(--shadow);overflow:hidden;transition:transform .25s ease,box-shadow .25s ease;animation:rise .55s ease both}
.dz-kpi:hover{transform:translateY(-4px);box-shadow:var(--shadow-h)}
.dz-kpi::before{content:"";position:absolute;inset:0 0 auto 0;height:4px;background:linear-gradient(90deg,var(--a),var(--b),var(--a));
  background-size:200% 100%;animation:slide 3.5s linear infinite}
.dz-kpi::after{content:"";position:absolute;right:-40px;bottom:-40px;width:130px;height:130px;border-radius:50%;
  background:radial-gradient(circle,var(--a),transparent 70%);opacity:.10;transition:opacity .3s,transform .4s}
.dz-kpi:hover::after{opacity:.2;transform:scale(1.25)}
.dz-kpi .top{display:flex;align-items:center;justify-content:space-between}
.dz-kpi .ic{width:42px;height:42px;border-radius:12px;display:grid;place-items:center;color:#fff;
  background:linear-gradient(135deg,var(--a),var(--b));box-shadow:0 6px 14px -4px var(--a)}
.dz-kpi .tag{font-size:.7rem;font-weight:700;padding:3px 9px;border-radius:999px;color:var(--b);background:color-mix(in srgb,var(--a) 12%,white)}
.dz-kpi .num{font-size:2.15rem;font-weight:800;color:var(--ink);letter-spacing:-.03em;margin-top:12px;line-height:1.05;
  --n:var(--to);counter-reset:n var(--n);animation:count 1.4s cubic-bezier(.2,.8,.2,1) both}
.dz-kpi .num::after{content:counter(n)}
.dz-kpi .lbl{color:var(--muted);font-size:.84rem;font-weight:500;margin-top:2px}
.dz-kpi .bar{height:5px;background:#F1F5F9;border-radius:9px;margin-top:12px;overflow:hidden}
.dz-kpi .bar i{display:block;height:100%;width:var(--w);border-radius:9px;background:linear-gradient(90deg,var(--a),var(--b));animation:grow 1.3s cubic-bezier(.2,.8,.2,1) both .3s}

.dz-card{background:var(--card);border:1px solid var(--line);border-radius:18px;padding:18px 20px;box-shadow:var(--shadow);
  animation:rise .6s ease both;height:100%}
.dz-card h3{font-size:1rem!important;font-weight:700!important;color:var(--ink)!important;margin:0 0 2px!important;padding:0!important}
.dz-card .cap{color:var(--muted);font-size:.78rem;margin-bottom:14px}
.dz-row3{display:grid;grid-template-columns:1.05fr 1fr 1.15fr;gap:16px;margin-bottom:16px;align-items:stretch}
@media (max-width:1100px){.dz-row3{grid-template-columns:1fr}}

.dz-donut{display:flex;align-items:center;gap:20px}
.dz-donut .wrap{position:relative;width:150px;height:150px;flex:0 0 auto}
.dz-donut svg{transform:rotate(-90deg)}
.dz-donut circle.seg{animation:ringdraw 1.4s cubic-bezier(.2,.8,.2,1) both;transition:stroke-width .2s}
.dz-donut circle.seg:hover{stroke-width:20}
.dz-donut .mid{position:absolute;inset:0;display:flex;flex-direction:column;align-items:center;justify-content:center}
.dz-donut .mid b{font-size:1.6rem;font-weight:800;color:var(--ink);line-height:1}
.dz-donut .mid span{font-size:.7rem;color:var(--muted);text-transform:uppercase;letter-spacing:.08em;margin-top:3px}
.dz-legend{display:flex;flex-direction:column;gap:8px;flex:1;min-width:0}
.dz-legend div{display:flex;align-items:center;gap:8px;font-size:.82rem;color:#334155}
.dz-legend i{width:10px;height:10px;border-radius:3px;flex:0 0 auto}
.dz-legend b{margin-left:auto;color:var(--ink);font-variant-numeric:tabular-nums}

.dz-hbar{margin-bottom:13px}
.dz-hbar .h{display:flex;justify-content:space-between;font-size:.82rem;color:#334155;margin-bottom:5px}
.dz-hbar .h b{color:var(--ink)}
.dz-hbar .t{height:10px;border-radius:9px;background:#F1F5F9;overflow:hidden;display:flex}
.dz-hbar .t i{display:block;height:100%;animation:grow 1.2s cubic-bezier(.2,.8,.2,1) both}

.dz-client{display:flex;align-items:center;gap:12px;padding:8px 0;border-bottom:1px dashed var(--line)}
.dz-client:last-child{border-bottom:0}
.dz-av{width:34px;height:34px;border-radius:10px;display:grid;place-items:center;font-weight:700;font-size:.78rem;color:#fff;flex:0 0 auto}
.dz-client .nm{font-size:.84rem;font-weight:600;color:var(--ink);white-space:nowrap;overflow:hidden;text-overflow:ellipsis}
.dz-client .tn{font-size:.72rem;color:var(--muted)}
.dz-client .pg{width:38%;flex:0 0 auto}
.dz-client .pg .t{height:7px;background:#F1F5F9;border-radius:9px;overflow:hidden}
.dz-client .pg .t i{display:block;height:100%;border-radius:9px;animation:grow 1.2s cubic-bezier(.2,.8,.2,1) both}
.dz-client .pg span{display:block;text-align:right;font-size:.72rem;color:var(--muted);margin-top:3px}
.dz-empty{color:var(--muted);font-size:.85rem;padding:18px 0;text-align:center}

/* ---------- live panel ---------- */
.dz-live{background:var(--card);border:1px solid var(--line);border-radius:18px;padding:18px 20px;box-shadow:var(--shadow);margin-bottom:14px}
.dz-live .hd{display:flex;align-items:center;justify-content:space-between;gap:12px;margin-bottom:14px;flex-wrap:wrap}
.dz-live .hd h3{margin:0!important;padding:0!important;font-size:1.02rem!important;font-weight:700!important;color:var(--ink)!important;display:flex;align-items:center;gap:8px}
.dz-state{display:inline-flex;align-items:center;gap:8px;padding:5px 12px;border-radius:999px;font-size:.76rem;font-weight:700}
.dz-state::before{content:"";width:8px;height:8px;border-radius:50%;background:currentColor}
.dz-state.run{color:#059669;background:#ECFDF5}.dz-state.run::before{animation:pulse 1.4s infinite}
.dz-state.pause{color:#B45309;background:#FFFBEB}
.dz-state.idle{color:#475569;background:#F1F5F9}
.dz-facts{display:grid;grid-template-columns:repeat(6,minmax(0,1fr));gap:10px;margin-bottom:16px}
@media (max-width:1100px){.dz-facts{grid-template-columns:repeat(3,minmax(0,1fr))}}
.dz-fact{background:#F8FAFC;border:1px solid #EEF2F7;border-radius:12px;padding:9px 12px;min-width:0}
.dz-fact span{display:block;font-size:.66rem;text-transform:uppercase;letter-spacing:.08em;color:var(--muted);font-weight:600}
.dz-fact b{display:block;font-size:.86rem;color:var(--ink);white-space:nowrap;overflow:hidden;text-overflow:ellipsis;margin-top:2px}
.dz-prog{margin-bottom:12px}
.dz-prog .h{display:flex;justify-content:space-between;font-size:.8rem;color:#334155;margin-bottom:6px;font-weight:500}
.dz-prog .h b{color:var(--ink);font-variant-numeric:tabular-nums}
.dz-prog .t{height:12px;border-radius:9px;background:#EEF2F7;overflow:hidden}
.dz-prog .t i{display:block;height:100%;border-radius:9px;transition:width .8s ease;
  background-image:linear-gradient(45deg,rgba(255,255,255,.22) 25%,transparent 25%,transparent 50%,rgba(255,255,255,.22) 50%,rgba(255,255,255,.22) 75%,transparent 75%),linear-gradient(90deg,var(--a),var(--b));
  background-size:22px 22px,100% 100%}
.dz-prog.on .t i{animation:stripes .9s linear infinite}
.dz-out{display:flex;gap:10px;flex-wrap:wrap;margin-top:6px}
.dz-out div{display:flex;align-items:center;gap:8px;padding:7px 14px;border-radius:12px;font-size:.8rem;font-weight:600}
.dz-out b{font-size:1rem}

.dz-feed{display:flex;flex-direction:column}
.dz-ev{display:flex;gap:12px;padding:7px 0;position:relative;animation:rise .5s ease both}
.dz-ev::before{content:"";position:absolute;left:5px;top:24px;bottom:-8px;width:2px;background:#EEF2F7}
.dz-ev:last-child::before{display:none}
.dz-ev .dot{width:12px;height:12px;border-radius:50%;margin-top:4px;flex:0 0 auto;box-shadow:0 0 0 4px color-mix(in srgb,var(--c) 18%,white);background:var(--c)}
.dz-ev .tx{font-size:.8rem;color:#334155;min-width:0}
.dz-ev .tx b{color:var(--ink)}
.dz-ev .tx small{display:block;color:var(--muted);font-size:.7rem;margin-top:1px}
.dz-sec{font-size:.95rem;font-weight:700;color:var(--ink);margin:6px 0 8px;display:flex;align-items:center;gap:8px}

/* ---------- keyframes ---------- */
@keyframes heroflow{0%{background-position:0% 50%}50%{background-position:100% 50%}100%{background-position:0% 50%}}
@keyframes float{0%,100%{transform:translate(0,0)}50%{transform:translate(-24px,18px)}}
@keyframes rise{from{opacity:0;transform:translateY(14px)}to{opacity:1;transform:none}}
@keyframes slide{from{background-position:0% 0}to{background-position:200% 0}}
@keyframes count{from{--n:0}}
@keyframes grow{from{width:0}}
@keyframes ringdraw{from{stroke-dashoffset:var(--len)}}
@keyframes stripes{from{background-position:0 0,0 0}to{background-position:22px 0,0 0}}
@keyframes pulse{0%{box-shadow:0 0 0 0 currentColor}70%{box-shadow:0 0 0 7px transparent}100%{box-shadow:0 0 0 0 transparent}}
@media (prefers-reduced-motion:reduce){*,*::before,*::after{animation:none!important;transition:none!important}}
</style>
"""


# --------------------------------------------------------------------------------------- hero
def hero(stats: dict, mode_live: bool, last_run: str) -> str:
    done = stats.get("completed_tasks", 0)
    total_tasks = sum(stats.get(k, 0) for k in ("completed_tasks", "pending", "failed", "manual"))
    rate = round(100 * done / total_tasks) if total_tasks else 0
    r, cw = 48, 10
    circ = 2 * math.pi * r
    off = circ * (1 - rate / 100)
    now = _dt.datetime.now()
    greet = "Good morning" if now.hour < 12 else "Good afternoon" if now.hour < 17 else "Good evening"
    mode = "Live · TRACES" if mode_live else "Simulation mode"
    return _one_line(f"""
<div class="dz-hero">
 <div style="position:relative;z-index:1;min-width:0">
  <div class="sub" style="margin:0 0 4px;font-weight:600;letter-spacing:.04em">{greet} 👋</div>
  <h1>TRACES Certificate Dashboard</h1>
  <div class="sub">Form 130 / 131 / 133 · 16 / 16A / 27D — {now:%A, %d %B %Y}</div>
  <div class="chips">
   <span class="dz-chip">{icon('shield', 14)} {mode}</span>
   <span class="dz-chip">{icon('activity', 14)} {esc(last_run)}</span>
   <span class="dz-chip">{icon('file', 14)} {stats.get('certificates', 0)} PDFs filed</span>
  </div>
 </div>
 <div class="dz-ring" title="Completed periods out of all tracked periods">
  <svg width="118" height="118" viewBox="0 0 118 118">
   <circle cx="59" cy="59" r="{r}" fill="none" stroke="rgba(255,255,255,.2)" stroke-width="{cw}"/>
   <circle class="arc" cx="59" cy="59" r="{r}" fill="none" stroke="#fff" stroke-width="{cw}" stroke-linecap="round"
     stroke-dasharray="{circ:.1f}" stroke-dashoffset="{off:.1f}" style="--len:{circ:.1f}"/>
  </svg>
  <div class="val"><b>{rate}%</b><span>Success</span></div>
 </div>
</div>""")


# --------------------------------------------------------------------------------------- KPI cards
KPI_SPECS = [
    # key, label, icon, colour a, colour b, tag
    ("total_clients", "Total clients", "users", "#6366F1", "#4338CA", "Master"),
    ("active_clients", "Active clients", "check-user", "#0EA5E9", "#0369A1", "Active"),
    ("selected", "Selected for download", "target", "#8B5CF6", "#6D28D9", "Selection"),
    ("completed_clients", "Fully completed clients", "award", "#14B8A6", "#0F766E", "Done"),
    ("certificates", "Certificates downloaded", "file", "#10B981", "#047857", "PDF"),
    ("pending", "Pending periods", "clock", "#3B82F6", "#1D4ED8", "Queue"),
    ("failed", "Failed downloads", "x", "#F43F5E", "#BE123C", "Retry"),
    ("manual", "Needs attention", "alert", "#F59E0B", "#B45309", "Action"),
]


def kpi_grid(stats: dict) -> str:
    total_c = max(stats.get("total_clients", 0), 1)
    total_t = max(sum(stats.get(k, 0) for k in ("completed_tasks", "pending", "failed", "manual")), 1)
    denom = {"total_clients": total_c, "active_clients": total_c, "selected": total_c, "completed_clients": total_c,
             "pending": total_t, "failed": total_t, "manual": total_t}
    cards = []
    for i, (k, label, ic, a, b, tag) in enumerate(KPI_SPECS):
        v = int(stats.get(k, 0) or 0)
        if k == "certificates":
            pct = 100 if v else 0
            sub = f"{stats.get('completed_tasks', 0)} periods"
        else:
            pct = min(100, round(100 * v / denom[k]))
            sub = f"{pct}%"
        cards.append(
            f'<div class="dz-kpi" style="--a:{a};--b:{b};--to:{v};animation-delay:{i * 60}ms">'
            f'<div class="top"><div class="ic">{icon(ic)}</div><span class="tag">{tag} · {sub}</span></div>'
            f'<div class="num" style="--to:{v}"></div><div class="lbl">{label}</div>'
            f'<div class="bar"><i style="--w:{pct}%"></i></div></div>')
    return f'<div class="dz-grid">{"".join(cards)}</div>'


# --------------------------------------------------------------------------------------- charts row
def donut(status_counts: dict[str, int]) -> str:
    groups: dict[str, int] = {}
    for stt, n in status_counts.items():
        g = group_of(stt)
        groups[g] = groups.get(g, 0) + int(n)
    total = sum(groups.values())
    r, cw, size = 58, 16, 150
    circ = 2 * math.pi * r
    segs, legend, acc = [], [], 0.0
    for i, (g, (label, col)) in enumerate(STATUS_GROUPS.items()):
        n = groups.get(g, 0)
        legend.append(f'<div><i style="background:{col}"></i>{label}<b>{n}</b></div>')
        if not n or not total:
            continue
        length = circ * n / total
        gap = 2 if length > 4 and len([x for x in groups.values() if x]) > 1 else 0
        segs.append(
            f'<circle class="seg" cx="{size/2}" cy="{size/2}" r="{r}" fill="none" stroke="{col}" stroke-width="{cw}" '
            f'stroke-dasharray="{max(length - gap, 0.1):.2f} {circ:.2f}" stroke-dashoffset="{-acc:.2f}" '
            f'style="--len:{circ - acc:.2f};animation-delay:{i * 120}ms"><title>{label}: {n}</title></circle>')
        acc += length
    ring = (f'<svg width="{size}" height="{size}" viewBox="0 0 {size} {size}">'
            f'<circle cx="{size/2}" cy="{size/2}" r="{r}" fill="none" stroke="#F1F5F9" stroke-width="{cw}"/>'
            f'{"".join(segs)}</svg>')
    return (f'<div class="dz-card"><h3>Period status</h3><div class="cap">Every client × year × quarter × form tracked</div>'
            f'<div class="dz-donut"><div class="wrap">{ring}<div class="mid"><b>{total}</b><span>Periods</span></div></div>'
            f'<div class="dz-legend">{"".join(legend)}</div></div></div>')


_FORM_COLOURS = ["#6366F1", "#0EA5E9", "#10B981", "#F59E0B", "#EC4899", "#8B5CF6", "#14B8A6"]


def form_bars(rows: Iterable[Any]) -> str:
    """rows: (form, status, count, pdfs)"""
    forms: dict[str, dict[str, int]] = {}
    for form, stt, n, pdfs in rows:
        d = forms.setdefault(str(form), {"total": 0, "done": 0, "failed": 0, "pdfs": 0})
        d["total"] += n
        d["pdfs"] += pdfs or 0
        if stt == "COMPLETED":
            d["done"] += n
        elif stt in ("FAILED", "MANUAL"):
            d["failed"] += n
    if not forms:
        body = '<div class="dz-empty">No downloads yet — run START to fill this chart.</div>'
    else:
        out = []
        for i, (f, d) in enumerate(sorted(forms.items())):
            col = _FORM_COLOURS[i % len(_FORM_COLOURS)]
            t = max(d["total"], 1)
            w_ok, w_bad = 100 * d["done"] / t, 100 * d["failed"] / t
            out.append(
                f'<div class="dz-hbar"><div class="h"><span><b>Form {esc(f)}</b> · {d["pdfs"]} PDFs</span>'
                f'<span>{d["done"]}/{d["total"]}</span></div><div class="t">'
                f'<i style="width:{w_ok:.1f}%;background:linear-gradient(90deg,{col},{col}cc);animation-delay:{i*90}ms"></i>'
                f'<i style="width:{w_bad:.1f}%;background:#FDA4AF;animation-delay:{i*90+200}ms"></i></div></div>')
        body = "".join(out)
    return (f'<div class="dz-card"><h3>Form-wise completion</h3>'
            f'<div class="cap">Completed periods per form · <span style="color:#E11D48">■</span> failed / attention</div>'
            f'{body}</div>')


_AV = [("#6366F1", "#4338CA"), ("#0EA5E9", "#0369A1"), ("#10B981", "#047857"), ("#F59E0B", "#B45309"),
       ("#EC4899", "#BE185D"), ("#8B5CF6", "#6D28D9"), ("#14B8A6", "#0F766E")]


def client_list(rows: Iterable[Any], limit: int = 6) -> str:
    """rows: (name, tan, done, total, failed)"""
    rows = list(rows)[:limit]
    if not rows:
        body = '<div class="dz-empty">No client activity yet.</div>'
    else:
        out = []
        for i, (name, tan, done, total, failed) in enumerate(rows):
            a, b = _AV[i % len(_AV)]
            pct = round(100 * done / total) if total else 0
            init = "".join(w[0] for w in str(name).split() if w[0].isalnum())[:2].upper() or "?"
            bar = "#10B981,#059669" if pct == 100 else ("#F43F5E,#F59E0B" if failed else "#6366F1,#0EA5E9")
            out.append(
                f'<div class="dz-client"><div class="dz-av" style="background:linear-gradient(135deg,{a},{b})">{esc(init)}</div>'
                f'<div style="flex:1;min-width:0"><div class="nm">{esc(name)}</div><div class="tn">{esc(tan)}'
                f'{" · <span style=color:#E11D48>" + str(failed) + " issue(s)</span>" if failed else ""}</div></div>'
                f'<div class="pg"><div class="t"><i style="width:{pct}%;background:linear-gradient(90deg,{bar});'
                f'animation-delay:{i*80}ms"></i></div><span>{done}/{total} · {pct}%</span></div></div>')
        body = "".join(out)
    return (f'<div class="dz-card"><h3>Client progress</h3><div class="cap">Clients with the most periods tracked</div>'
            f'{body}</div>')


def charts_row(status_counts, form_rows, client_rows) -> str:
    return f'<div class="dz-row3">{donut(status_counts)}{form_bars(form_rows)}{client_list(client_rows)}</div>'


# --------------------------------------------------------------------------------------- live panel
def live_panel(p, running: bool, mode_name: str) -> str:
    if running:
        cls, state = ("pause", "Paused") if p.paused else ("run", "Running")
        state += f" · {mode_name}"
    else:
        cls, state = "idle", (f"Last run · {mode_name} · {p.operation}" if mode_name else "Idle")
    facts = [("Client", p.client), ("TAN", p.tan), ("Year", p.fy), ("Quarter", p.quarter),
             ("Form", p.form), ("Operation", p.operation)]
    fx = "".join(f'<div class="dz-fact"><span>{k}</span><b title="{esc(v)}">{esc(v)}</b></div>' for k, v in facts)

    def bar(label, done, total, a, b, extra=""):
        pct = min(100.0, 100 * done / total) if total else 0.0
        on = " on" if running and not p.paused else ""
        return (f'<div class="dz-prog{on}"><div class="h"><span>{label}</span><b>{done} / {total}{extra} · {pct:.0f}%</b></div>'
                f'<div class="t"><i style="width:{pct:.1f}%;--a:{a};--b:{b}"></i></div></div>')

    outs = [("Successful", p.ok, "#047857", "#ECFDF5", "✔"), ("Failed", p.failed, "#BE123C", "#FFF1F2", "✖"),
            ("Pending", p.pending, "#1D4ED8", "#EFF6FF", "⏳"), ("Manual", p.manual, "#B45309", "#FFFBEB", "⚠")]
    ox = "".join(f'<div style="color:{c};background:{bg}">{ic} {lbl} <b>{n}</b></div>' for lbl, n, c, bg, ic in outs)
    return (f'<div class="dz-live"><div class="hd"><h3>{icon("activity", 18)} Live progress</h3>'
            f'<span class="dz-state {cls}">{esc(state)}</span></div>'
            f'<div class="dz-facts">{fx}</div>'
            f'{bar("Overall", p.done, p.total, "#6366F1", "#0EA5E9", f" · clients {p.clients_done}/{p.clients_total}")}'
            f'{bar("This client", p.client_done, p.client_total, "#8B5CF6", "#EC4899")}'
            f'<div class="dz-out">{ox}</div></div>')


# --------------------------------------------------------------------------------------- recent activity
def _ev_colour(event: str) -> str:
    e = (event or "").upper()
    if any(x in e for x in ("FAIL", "ERROR", "REJECT")):
        return C["rose"]
    if any(x in e for x in ("MANUAL", "ATTENTION", "WARN")):
        return C["amber"]
    if any(x in e for x in ("COMPLETE", "DOWNLOADED", "PDF", "SUCCESS", "OK")):
        return C["green"]
    if any(x in e for x in ("REQUEST", "QUEUE", "REFRESH")):
        return C["blue"]
    return C["violet"]


def activity_feed(rows: Iterable[Any]) -> str:
    rows = list(rows)
    if not rows:
        body = '<div class="dz-empty">Nothing has happened yet.</div>'
    else:
        out = []
        for i, h in enumerate(rows):
            period = " · ".join(x for x in (h["form"] and f"Form {h['form']}", h["fy"], h["quarter"]) if x)
            who = h["client_name"] or "System"
            detail = (h["detail"] or "")[:90]
            out.append(
                f'<div class="dz-ev" style="--c:{_ev_colour(h["event"])};animation-delay:{i*50}ms"><div class="dot"></div>'
                f'<div class="tx"><b>{esc(who)}</b> — {esc(h["event"]).replace("_", " ").title()}'
                f'{" · " + esc(period) if period else ""}'
                f'<small>{esc(h["ts"])}{" · " + esc(detail) if detail else ""}</small></div></div>')
        body = "".join(out)
    return (f'<div class="dz-card"><h3>Recent activity</h3><div class="cap">Latest events from the download history</div>'
            f'<div class="dz-feed">{body}</div></div>')
