"""Look and feel for MigrateSure. No internet fonts or images: everything works offline."""
from html import escape

import streamlit as st

CSS = """
<style>
.stApp{background-color:#eef2f9;background-image:radial-gradient(rgba(30,58,138,.09) 1px,transparent 1px),linear-gradient(160deg,#f7f9fd 0%,#e7edf8 55%,#f8ecef 100%);background-size:18px 18px,100% 100%;background-attachment:fixed}
header[data-testid="stHeader"]{background:transparent}
.block-container{padding-top:2.2rem;max-width:1200px}
.ms-hero{position:relative;overflow:hidden;border-radius:20px;padding:30px 34px;color:#fff;background:linear-gradient(120deg,#0b1533 0%,#1d3a8a 55%,#2563eb 78%,#c81e4a 100%);box-shadow:0 18px 40px rgba(11,21,51,.28);margin-bottom:16px}
.ms-hero:after{content:"";position:absolute;right:-60px;top:-90px;width:280px;height:280px;border-radius:50%;background:rgba(255,255,255,.10);box-shadow:-150px 130px 0 -60px rgba(255,255,255,.07)}
.ms-hero h1{color:#fff;margin:0;padding:0;font-size:2.4rem;letter-spacing:.5px}
.ms-hero p{margin:6px 0 14px;opacity:.88;font-size:1.02rem}
.ms-chip{display:inline-block;margin:0 8px 0 0;padding:4px 13px;border-radius:30px;background:rgba(255,255,255,.14);border:1px solid rgba(255,255,255,.28);font-size:.8rem}
.ms-steps{display:flex;gap:12px;margin:0 0 18px;flex-wrap:wrap}
.ms-step{flex:1;min-width:190px;display:flex;gap:12px;align-items:center;background:#fff;border-radius:14px;padding:12px 16px;box-shadow:0 6px 18px rgba(20,35,80,.08);border:1px solid #e1e7f5}
.ms-dot{width:34px;height:34px;border-radius:50%;display:flex;align-items:center;justify-content:center;font-weight:700;background:#e5e9f4;color:#64708c}
.ms-step.done .ms-dot{background:linear-gradient(135deg,#1d4ed8,#3b82f6);color:#fff}
.ms-step.bad .ms-dot{background:linear-gradient(135deg,#be123c,#f43f5e);color:#fff}
.ms-step b{display:block;color:#0f1c44;font-size:.93rem}
.ms-step small{color:#64708c}
.ms-cards{display:flex;gap:14px;flex-wrap:wrap;margin:6px 0 20px}
.ms-card{flex:1;min-width:200px;border-radius:18px;padding:18px 22px;color:#fff;box-shadow:0 12px 26px rgba(15,28,68,.20)}
.ms-card span{font-size:.78rem;text-transform:uppercase;letter-spacing:1.2px;opacity:.85}
.ms-card strong{display:block;font-size:2.3rem;line-height:1.25}
.ms-blue{background:linear-gradient(135deg,#0f1c44,#2563eb)}
.ms-red{background:linear-gradient(135deg,#7f1d3a,#e11d48)}
.ms-amber{background:linear-gradient(135deg,#92400e,#f59e0b)}
.ms-green{background:linear-gradient(135deg,#065f46,#10b981)}
.ms-panel{background:#fff;border-radius:16px;padding:18px 22px;box-shadow:0 8px 22px rgba(20,35,80,.09);margin-bottom:18px}
.ms-row{display:flex;align-items:center;gap:14px;margin:9px 0;color:#0f1c44}
.ms-label{width:230px;font-size:.9rem}
.ms-track{flex:1;height:16px;border-radius:10px;background:#edf0f8;display:flex;overflow:hidden}
.ms-high{background:linear-gradient(90deg,#be123c,#fb7185)}
.ms-med{background:linear-gradient(90deg,#d97706,#fbbf24)}
.ms-num{width:120px;text-align:right;font-size:.85rem;color:#64708c}
.stTabs [role="tablist"]{gap:6px;background:#0f1c44;padding:7px;border-radius:14px}
.stTabs [role="tab"]{border-radius:10px;padding:6px 18px;height:auto}
.stTabs [role="tab"] p{color:#c9d4f5;font-weight:600}
.stTabs [role="tab"][aria-selected="true"]{background:linear-gradient(135deg,#2563eb,#e11d48)}
.stTabs [role="tab"][aria-selected="true"] p{color:#fff}
.stTabs [data-baseweb="tab-highlight"],.stTabs [data-baseweb="tab-border"]{display:none}
.stTabs h3{color:#0f1c44;border-left:6px solid #e11d48;padding-left:12px}
div[data-testid="stVerticalBlockBorderWrapper"]{background:rgba(255,255,255,.92);border-radius:16px}
[data-testid="stFileUploaderDropzone"]{background:linear-gradient(135deg,#f4f7ff,#fdf3f5);border:2px dashed #9db2e8;border-radius:12px}
.stButton>button,.stDownloadButton>button{border-radius:10px;border:0;color:#fff;font-weight:600;background:linear-gradient(135deg,#1d3a8a,#2563eb);box-shadow:0 6px 14px rgba(37,99,235,.28)}
.stButton>button:hover,.stDownloadButton>button:hover{color:#fff;filter:brightness(1.12);transform:translateY(-1px)}
.stButton>button[kind="primary"]{background:linear-gradient(135deg,#be123c,#f43f5e);box-shadow:0 8px 18px rgba(225,29,72,.35);padding:.6rem 2rem}
.stButton>button:disabled{background:#c4cbdc;box-shadow:none}
</style>
"""


def html(markup):
    st.markdown(markup, unsafe_allow_html=True)


def header():
    html(CSS)
    html('<div class="ms-hero"><h1>&#128737; MigrateSure</h1><p>Check your data before it moves from the Legacy System to the New ERP System.</p>'
         '<span class="ms-chip">&#128274; Works offline</span><span class="ms-chip">&#128196; Source files never changed</span>'
         '<span class="ms-chip">&#9989; Rule-based checks</span></div>')


def steps(uploaded, result):
    ready = bool(result) and result["status"] == "Ready"
    items = [("done" if uploaded == 5 else "", "1", "Upload", f"{uploaded} of 5 files"),
             ("done" if result else "", "2", "Check", result["run_at"] if result else "Not run yet"),
             ("done" if ready else "bad" if result else "", "3", "Sign off", result["status"] if result else "Waiting")]
    return '<div class="ms-steps">' + "".join(
        f'<div class="ms-step {c}"><div class="ms-dot">{n}</div><div><b>{t}</b><small>{escape(s)}</small></div></div>'
        for c, n, t, s in items) + "</div>"


def cards(result):
    high, medium = result["counts"]["High"], result["counts"]["Medium"]
    ready = result["status"] == "Ready"
    items = [("ms-green" if ready else "ms-red", "Readiness", result["status"]),
             ("ms-red" if high else "ms-green", "High errors", high),
             ("ms-amber" if medium else "ms-green", "Medium warnings", medium),
             ("ms-blue", "Rows checked", f"{sum(result['rows'].values()):,}")]
    html('<div class="ms-cards">' + "".join(
        f'<div class="ms-card {c}"><span>{t}</span><strong>{escape(str(v))}</strong></div>' for c, t, v in items) + "</div>")


def bars(findings):
    table = {}
    for ds, sev in zip(findings.dataset, findings.severity):
        table.setdefault(ds, {"High": 0, "Medium": 0})[sev] += 1
    top = max(v["High"] + v["Medium"] for v in table.values())
    rows = "".join(
        f'<div class="ms-row"><div class="ms-label">{escape(ds)}</div><div class="ms-track">'
        f'<div class="ms-high" style="width:{v["High"] / top * 100:.1f}%"></div>'
        f'<div class="ms-med" style="width:{v["Medium"] / top * 100:.1f}%"></div></div>'
        f'<div class="ms-num">{v["High"]} high, {v["Medium"]} medium</div></div>'
        for ds, v in sorted(table.items(), key=lambda x: -(x[1]["High"] * 1000 + x[1]["Medium"])))
    html(f'<div class="ms-panel">{rows}</div>')


def coloured(frame):
    """Tint each error row by severity."""
    tint = {"High": "background-color:#ffe4e9;color:#7f1d3a", "Medium": "background-color:#fff3d6;color:#7c3a06"}
    return frame.astype(str).style.apply(lambda r: [tint.get(r["severity"], "")] * len(r), axis=1)
