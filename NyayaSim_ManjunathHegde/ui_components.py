"""
ui_components.py
================
Visual building blocks: original SVG illustrations, HTML fragments for the
courtroom, the browser text-to-speech player and the Plotly charts.

All dynamic text is passed through html.escape() before it is placed in HTML,
because transcript and document text are untrusted.
"""

from __future__ import annotations

import html
import json
import os

import plotly.graph_objects as go
import streamlit as st
import streamlit.components.v1 as components

BASE = os.path.dirname(os.path.abspath(__file__))
GOLD = "#C9A84C"


def esc(value) -> str:
    return html.escape(str(value or ""))


def load_css():
    with open(os.path.join(BASE, "styles.css"), encoding="utf-8") as fh:
        st.markdown(f"<style>{fh.read()}</style>", unsafe_allow_html=True)


def show(html_text: str):
    st.markdown(html_text, unsafe_allow_html=True)


# ---------------------------------------------------------------------------
# Original SVG artwork (no official emblems or seals)
# ---------------------------------------------------------------------------

HERO_SVG = f"""
<svg viewBox="0 0 420 320" width="100%" xmlns="http://www.w3.org/2000/svg" role="img" aria-label="Scales of justice before a tribunal bench">
 <defs>
  <linearGradient id="g" x1="0" x2="0" y1="0" y2="1"><stop offset="0" stop-color="#E8CF7E"/><stop offset="1" stop-color="#A8852F"/></linearGradient>
  <radialGradient id="halo" cx="50%" cy="38%" r="55%"><stop offset="0" stop-color="#C9A84C" stop-opacity=".22"/><stop offset="1" stop-color="#C9A84C" stop-opacity="0"/></radialGradient>
 </defs>
 <circle cx="210" cy="130" r="150" fill="url(#halo)"/>
 <!-- pediment and columns -->
 <path d="M70 92 L210 40 L350 92 Z" fill="none" stroke="url(#g)" stroke-width="2"/>
 <line x1="62" y1="98" x2="358" y2="98" stroke="url(#g)" stroke-width="2"/>
 <g stroke="#C9A84C" stroke-opacity=".55" stroke-width="1.4" fill="none">
  <rect x="84" y="104" width="16" height="150"/><rect x="124" y="104" width="16" height="150"/>
  <rect x="280" y="104" width="16" height="150"/><rect x="320" y="104" width="16" height="150"/>
 </g>
 <!-- scales -->
 <g stroke="url(#g)" stroke-width="2.4" fill="none" stroke-linecap="round">
  <line x1="210" y1="78" x2="210" y2="238"/>
  <circle cx="210" cy="72" r="6" fill="#C9A84C"/>
  <line x1="150" y1="110" x2="270" y2="104"/>
  <line x1="150" y1="110" x2="128" y2="170"/><line x1="150" y1="110" x2="172" y2="170"/>
  <line x1="270" y1="104" x2="248" y2="162"/><line x1="270" y1="104" x2="292" y2="162"/>
  <path d="M122 170 Q150 192 178 170" fill="rgba(201,168,76,.12)"/>
  <path d="M242 162 Q270 184 298 162" fill="rgba(201,168,76,.12)"/>
  <path d="M184 238 L236 238 L226 226 L194 226 Z" fill="rgba(201,168,76,.18)"/>
 </g>
 <!-- bench and books -->
 <rect x="56" y="254" width="308" height="14" rx="3" fill="#4A3024" stroke="#C9A84C" stroke-opacity=".6"/>
 <rect x="70" y="268" width="280" height="30" rx="2" fill="#3A2519" stroke="#C9A84C" stroke-opacity=".35"/>
 <g fill="none" stroke="#C9A84C" stroke-opacity=".8" stroke-width="1.3">
  <rect x="96" y="232" width="44" height="10" rx="1"/><rect x="100" y="242" width="40" height="12" rx="1"/>
  <rect x="282" y="236" width="40" height="18" rx="1"/>
 </g>
 <text x="210" y="290" text-anchor="middle" font-family="Georgia, serif" font-size="10" letter-spacing="3" fill="#C9A84C">PREPARE · ARGUE · DEFEND · LEARN</text>
</svg>"""

_ICONS = {
    # scales: judicial member
    "Judicial Member": '<g stroke="{c}" stroke-width="2" fill="none" stroke-linecap="round"><line x1="32" y1="16" x2="32" y2="46"/>'
                       '<line x1="20" y1="22" x2="44" y2="22"/><path d="M14 34 L20 22 L26 34 Z"/><path d="M38 34 L44 22 L50 34 Z"/>'
                       '<line x1="25" y1="47" x2="39" y2="47"/></g>',
    # ledger with chart: accountant member
    "Accountant Member": '<g stroke="{c}" stroke-width="2" fill="none" stroke-linecap="round"><rect x="17" y="15" width="30" height="34" rx="2"/>'
                         '<line x1="22" y1="22" x2="42" y2="22"/><line x1="24" y1="44" x2="24" y2="36"/><line x1="31" y1="44" x2="31" y2="30"/>'
                         '<line x1="38" y1="44" x2="38" y2="33"/></g>',
    # shield: departmental representative (revenue)
    "Departmental Representative": '<g stroke="{c}" stroke-width="2" fill="none" stroke-linejoin="round"><path d="M32 13 L47 19 V31 C47 41 40 47 32 51 C24 47 17 41 17 31 V19 Z"/>'
                                   '<path d="M25 31 L30 36 L40 26"/></g>',
    # quill: authorised representative
    "Authorised Representative": '<g stroke="{c}" stroke-width="2" fill="none" stroke-linecap="round"><path d="M45 15 C33 18 24 29 21 45"/>'
                                 '<path d="M45 15 C44 27 36 36 25 39"/><line x1="18" y1="49" x2="30" y2="49"/></g>',
    "Court Master": '<g stroke="{c}" stroke-width="2" fill="none"><rect x="20" y="16" width="24" height="32" rx="2"/><line x1="25" y1="24" x2="39" y2="24"/>'
                    '<line x1="25" y1="31" x2="39" y2="31"/><line x1="25" y1="38" x2="34" y2="38"/></g>',
}


def avatar(role: str, size: int = 58, active: bool = False) -> str:
    ring = GOLD if active else "#5D6A8C"
    icon = _ICONS.get(role, _ICONS["Court Master"]).format(c=GOLD)
    return (f'<svg width="{size}" height="{size}" viewBox="0 0 64 64" xmlns="http://www.w3.org/2000/svg">'
            f'<circle cx="32" cy="32" r="30" fill="#0B132B" stroke="{ring}" stroke-width="2"/>'
            f'<circle cx="32" cy="32" r="25" fill="none" stroke="{GOLD}" stroke-opacity=".25"/>{icon}</svg>')


FEATURE_ICONS = {
    "analysis": '<svg width="34" height="34" viewBox="0 0 64 64"><g stroke="#C9A84C" stroke-width="2.4" fill="none"><rect x="14" y="10" width="30" height="40" rx="3"/><line x1="20" y1="20" x2="38" y2="20"/><line x1="20" y1="28" x2="38" y2="28"/><circle cx="42" cy="42" r="9"/><line x1="49" y1="49" x2="56" y2="56"/></g></svg>',
    "hearing": avatar("Judicial Member", 34),
    "order": '<svg width="34" height="34" viewBox="0 0 64 64"><g stroke="#C9A84C" stroke-width="2.4" fill="none"><path d="M16 8 H40 L50 18 V56 H16 Z"/><line x1="22" y1="28" x2="44" y2="28"/><line x1="22" y1="36" x2="44" y2="36"/><line x1="22" y1="44" x2="36" y2="44"/></g></svg>',
    "score": '<svg width="34" height="34" viewBox="0 0 64 64"><g stroke="#C9A84C" stroke-width="2.4" fill="none"><circle cx="32" cy="28" r="14"/><path d="M24 40 L20 56 L32 50 L44 56 L40 40"/><path d="M26 28 L30 32 L38 24"/></g></svg>',
}


# ---------------------------------------------------------------------------
# Small HTML helpers
# ---------------------------------------------------------------------------

def page_head(title: str, subtitle: str = ""):
    show(f'<div class="ns-pagehead"><div class="h">{esc(title)}</div><div class="s">{esc(subtitle)}</div></div>')


def notice(text: str, kind: str = "notice"):
    show(f'<div class="ns-{kind}">{text}</div>')


def chips(items, kind: str = "") -> str:
    return "".join(f'<span class="ns-chip {kind}">{esc(i)}</span>' for i in items if i)


def footer():
    show('<div class="ns-footer"><b>NyayaSim</b> · AI-Powered Virtual Income Tax Appellate Tribunal · '
         'Developed by <b>CA Manjunath M. Hegde</b><br>Educational simulation only. Not an authentic judicial '
         'proceeding and not legal advice. No official emblem, seal or affiliation is claimed.</div>')


# ---------------------------------------------------------------------------
# Courtroom
# ---------------------------------------------------------------------------

def court_header(case: dict, brief: dict):
    bench = case.get("bench") or brief.get("bench") or "Simulated Bench"
    ita = case.get("appeal_number") or brief.get("appeal_number") or "Appeal No. (not specified)"
    ay = case.get("assessment_year") or brief.get("assessment_year") or "-"
    app = case.get("assessee") or brief.get("assessee_name") or "Appellant"
    resp = case.get("respondent") or brief.get("respondent") or "Revenue"
    show(f"""<div class="ct-head"><div class="l1">IN THE INCOME TAX APPELLATE TRIBUNAL</div>
    <div class="l2">SIMULATED PROCEEDINGS</div>
    <div class="l3">{esc(bench)} &nbsp;·&nbsp; {esc(ita)} &nbsp;·&nbsp; Assessment Year {esc(ay)}<br>
    <b>{esc(app)}</b> &nbsp;<i>Appellant</i> &nbsp;versus&nbsp; <b>{esc(resp)}</b> &nbsp;<i>Respondent</i></div></div>""")


def stage_bar(stage_index: int, short_names: list[str]):
    cells = []
    for i, name in enumerate(short_names):
        cls = "now" if i == stage_index else ("done" if i < stage_index else "")
        cells.append(f'<div class="ct-stage {cls}">{esc(name)}</div>')
    show(f'<div class="ct-stages">{"".join(cells)}</div>')


SCALES_MINI = ('<svg width="34" height="34" viewBox="0 0 64 64"><g stroke="#C9A84C" stroke-width="2.2" fill="none" '
               'stroke-linecap="round"><line x1="32" y1="12" x2="32" y2="50"/><line x1="16" y1="20" x2="48" y2="20"/>'
               '<path d="M10 34 L16 20 L22 34 Z"/><path d="M42 34 L48 20 L54 34 Z"/><line x1="24" y1="51" x2="40" y2="51"/></g></svg>')

EQ = '<span class="eq"><i></i><i></i><i></i><i></i></span>'


def bench(active: str):
    """Judicial bench: high-backed seats, brass nameplates, gold glow on the member who is speaking."""
    def seat(role):
        on = active == role
        return (f'<div class="ct-seat {"speaking" if on else ""}"><div class="chair"></div>{avatar(role, 78, on)}'
                f'<div class="nameplate"><div class="r">{esc(role.upper())}</div>'
                f'<div class="n">SIMULATED BENCH</div></div>'
                f'<div class="status">{EQ + " SPEAKING" if on else "&nbsp;"}</div></div>')
    show(f'<div class="ct-bench"><div class="ct-arch"></div><div class="ct-members">{seat("Judicial Member")}'
         f'<div class="ct-divider">{SCALES_MINI}</div>{seat("Accountant Member")}</div><div class="ct-desk"></div></div>')


def parties(active: str, your_turn: bool = False):
    """Counsel tables for the Departmental Representative and the Authorised Representative (the user)."""
    def card(role, title, sub, extra=""):
        on = active == role
        status = f'<div class="mic">{EQ} SPEAKING</div>' if on else extra
        return (f'<div class="ct-party {"speaking" if on else ""} {"yourturn" if extra else ""}">{avatar(role, 52, on)}<div>'
                f'<div class="r">{esc(title)}</div><div class="n">{esc(sub)}</div>{status}</div></div>')
    turn = '<div class="turn">● YOUR TURN TO ADDRESS THE BENCH</div>' if your_turn else ""
    show(f'<div class="ct-parties">'
         f'{card("Departmental Representative", "DEPARTMENTAL REPRESENTATIVE", "For the Revenue · AI participant")}'
         f'{card("Authorised Representative", "AUTHORISED REPRESENTATIVE", "CA MANJUNATH M. HEGDE · For the Assessee", turn)}'
         f'</div>')


def speech_panel(entry: dict | None, offline_label: str = ""):
    if not entry:
        show('<div class="ct-speech"><div class="who">The Bench</div><div class="txt">The matter is yet to be called.</div></div>')
        return
    refs = chips([f"{r['document']} · p.{r['page']}" for r in entry.get("refs", []) if r])
    flags = chips(entry.get("flags", []), "red" if any("ontradiction" in f for f in entry.get("flags", [])) else "")
    warns = "".join(f'<div class="meta">⚠ {esc(w)}</div>' for w in entry.get("warnings", []))
    off = f'<div class="meta"><b>{esc(offline_label)}</b></div>' if entry.get("offline") and offline_label else ""
    show(f'<div class="ct-speech"><div class="who">{esc(entry["speaker"])} · {esc(entry["stage"])}</div>'
         f'<div class="txt">{esc(entry["text"])}</div><div class="meta">{refs}{flags}</div>{warns}{off}</div>')


def transcript_html(transcript: list[dict]) -> str:
    """Court record laid out as a timeline, colour-coded by participant, with fact-check badges."""
    rows = []
    for n, e in enumerate(transcript, start=1):
        who = "AR · CA Manjunath M. Hegde" if e["role"] == "ar" else e["speaker"]
        badges = ""
        for f in e.get("flags", []):
            kind = "red" if "ontradiction" in f else "green"
            badges += f'<span class="ns-chip {kind}">{esc(f)}</span>'
        refs = chips([f"{r['document']} p.{r['page']}" for r in e.get("refs", []) if r])
        warns = "".join(f'<div class="tr-warn">⚠ {esc(w)}</div>' for w in e.get("warnings", []))
        rows.append(f'<div class="tr-row tr-{e["role"]}"><div class="tr-dot"></div><div class="tr-body">'
                    f'<div class="tr-who">{esc(who)} <small>#{n} · {esc(e["stage"])} · {esc(e["time"])}</small></div>'
                    f'<div class="tr-txt">{esc(e["text"])}</div><div>{badges}{refs}</div>{warns}</div></div>')
    return f'<div class="tr">{"".join(rows) or "<i>No proceedings recorded yet.</i>"}</div>'


def score_ring(score: float, grade: str) -> str:
    """Circular gauge for the overall advocacy score (pure SVG)."""
    r, c = 70, 2 * 3.14159 * 70
    filled = max(0.0, min(score, 100)) / 100 * c
    return (f'<div class="score-medal"><svg width="190" height="190" viewBox="0 0 190 190">'
            f'<circle cx="95" cy="95" r="{r}" fill="none" stroke="#1E2C50" stroke-width="12"/>'
            f'<circle cx="95" cy="95" r="{r}" fill="none" stroke="url(#sg)" stroke-width="12" stroke-linecap="round" '
            f'stroke-dasharray="{filled:.1f} {c:.1f}" transform="rotate(-90 95 95)"/>'
            f'<defs><linearGradient id="sg" x1="0" x2="1"><stop offset="0" stop-color="#E8CF7E"/>'
            f'<stop offset="1" stop-color="#A8852F"/></linearGradient></defs>'
            f'<text x="95" y="100" text-anchor="middle" font-family="Cormorant Garamond, Georgia, serif" '
            f'font-size="50" font-weight="700" fill="#C9A84C">{score:g}</text>'
            f'<text x="95" y="124" text-anchor="middle" font-size="11" fill="#A9B1C6">OUT OF 100</text></svg>'
            f'<div class="grade">{esc(grade.upper())}</div></div>')


def criteria_cards(criteria: list[dict]) -> str:
    cards = []
    for c in criteria:
        pct = c["score"] / c["max"] * 100 if c["applicable"] else 0
        val = f'{c["score"]:g} / {c["max"]}' if c["applicable"] else "Not applicable"
        refs = "".join(f'<div class="cc-ref">“{esc(r[:160])}”</div>' for r in c.get("transcript_refs", [])[:2])
        cards.append(f'<div class="cc"><div class="cc-h"><span>{esc(c["name"])}</span><b>{val}</b></div>'
                     f'<div class="cc-bar"><i style="width:{pct:.0f}%"></i></div>'
                     f'<div class="cc-r">{esc(c["reason"])}</div>{refs}</div>')
    return f'<div class="cc-grid">{"".join(cards)}</div>'


# ---------------------------------------------------------------------------
# Browser text-to-speech (Web Speech API). Nothing is sent to a server.
# ---------------------------------------------------------------------------

def tts_player(entry: dict | None, rate: float = 1.0, autoplay: bool = False):
    if not entry:
        return
    # "</" is escaped so that AI text can never close the <script> tag (script-injection guard).
    payload = json.dumps({"text": entry["text"], "speaker": entry["speaker"], "rate": rate, "auto": autoplay}).replace("</", "<\\/")
    _embed(f"""
<div style="font-family:Inter,Segoe UI,sans-serif;display:flex;gap:8px;align-items:center">
 <button id="p" style="background:#C9A84C;color:#1A1408;border:0;border-radius:8px;padding:7px 14px;font-weight:600;cursor:pointer">▶ Play statement</button>
 <button id="s" style="background:#111C35;color:#F8F5EE;border:1px solid #C9A84C;border-radius:8px;padding:7px 14px;cursor:pointer">■ Stop</button>
 <span id="m" style="color:#A9B1C6;font-size:12px"></span>
</div>
<script>
const d = {payload};
const synth = window.speechSynthesis;
const profile = {{"Judicial Member":{{pitch:0.9,idx:0}}, "Accountant Member":{{pitch:1.12,idx:1}},
                 "Departmental Representative":{{pitch:0.78,idx:2}}, "Court Master":{{pitch:1.0,idx:3}}}};
function pickVoice(i){{
  const all = synth.getVoices();
  let en = all.filter(v => /en[-_]IN/i.test(v.lang));
  if (en.length < 2) en = en.concat(all.filter(v => /^en/i.test(v.lang) && !/en[-_]IN/i.test(v.lang)));
  return en.length ? en[i % en.length] : null;
}}
function speak(){{
  if (!synth) {{ document.getElementById('m').textContent = 'Speech is not supported in this browser.'; return; }}
  synth.cancel();
  const u = new SpeechSynthesisUtterance(d.text);
  const p = profile[d.speaker] || profile["Court Master"];
  const v = pickVoice(p.idx); if (v) u.voice = v;
  u.pitch = p.pitch; u.rate = d.rate;
  u.onstart = () => document.getElementById('m').textContent = 'Speaking: ' + d.speaker;
  u.onend = () => document.getElementById('m').textContent = '';
  synth.speak(u);
}}
document.getElementById('p').onclick = speak;
document.getElementById('s').onclick = () => {{ synth && synth.cancel(); document.getElementById('m').textContent=''; }};
if (d.auto) {{ setTimeout(() => {{ try {{ speak(); }} catch(e) {{}} }}, 350);
  setTimeout(() => {{ if (synth && !synth.speaking) document.getElementById('m').textContent = 'If you hear nothing, press Play (the browser may block automatic speech).'; }}, 1800); }}
</script>""", 48)


def _embed(markup: str, height: int):
    """st.iframe on current Streamlit; components.html on older versions."""
    if hasattr(st, "iframe"):
        st.iframe(markup, height=height)
    else:
        components.html(markup, height=height)


# ---------------------------------------------------------------------------
# Charts
# ---------------------------------------------------------------------------

SHORT = {"Knowledge and application of law": "Law", "Command over facts": "Facts",
         "Evidence presentation": "Evidence", "Use of judicial precedents": "Precedents",
         "Rebuttal effectiveness": "Rebuttal", "Communication and clarity": "Clarity", "Courtroom etiquette": "Etiquette"}


def radar_chart(criteria: list[dict]):
    names = [SHORT.get(c["name"], c["name"]) for c in criteria if c["applicable"]]
    values = [round(c["score"] / c["max"] * 100, 1) for c in criteria if c["applicable"]]
    if not names:
        return None
    fig = go.Figure(go.Scatterpolar(r=values + values[:1], theta=names + names[:1], fill="toself",
                                    line=dict(color=GOLD, width=2.5), fillcolor="rgba(201,168,76,.25)",
                                    hovertemplate="%{theta}: %{r}%<extra></extra>"))
    fig.update_layout(polar=dict(bgcolor="rgba(0,0,0,0)",
                                 radialaxis=dict(range=[0, 100], gridcolor="#2A3A63", tickfont=dict(color="#A9B1C6", size=9)),
                                 angularaxis=dict(gridcolor="#2A3A63", tickfont=dict(color="#F8F5EE", size=13, family="Georgia"))),
                      paper_bgcolor="rgba(0,0,0,0)", showlegend=False, height=400, margin=dict(l=70, r=70, t=30, b=30))
    return fig


def bar_chart(criteria: list[dict]):
    names = [c["name"] for c in criteria][::-1]
    scores = [c["score"] if c["applicable"] else 0 for c in criteria][::-1]
    maxes = [c["max"] for c in criteria][::-1]
    labels = [f"{c['score']:g} / {c['max']}" if c["applicable"] else "Not applicable" for c in criteria][::-1]
    fig = go.Figure()
    fig.add_bar(y=names, x=maxes, orientation="h", marker_color="#1B2A52", hoverinfo="skip", name="Maximum")
    fig.add_bar(y=names, x=scores, orientation="h", marker_color=GOLD, text=labels, textposition="outside",
                textfont=dict(color="#F8F5EE"), name="Score", hovertemplate="%{y}: %{x}<extra></extra>")
    fig.update_layout(barmode="overlay", paper_bgcolor="rgba(0,0,0,0)", plot_bgcolor="rgba(0,0,0,0)",
                      xaxis=dict(range=[0, 24], gridcolor="#1E2C50", tickfont=dict(color="#A9B1C6")),
                      yaxis=dict(tickfont=dict(color="#F8F5EE")), showlegend=False, height=360,
                      margin=dict(l=10, r=30, t=10, b=20))
    return fig


def scroll_to_top():
    """After the Bench responds, bring the bench and speech panel back into view (same-origin iframe script)."""
    _embed("""<script>
    const d = window.parent.document;
    for (const sel of ['[data-testid="stMain"]', '[data-testid="stAppViewContainer"]', 'section.main', '.main']) {
      const el = d.querySelector(sel); if (el) { el.scrollTo({top: 0, behavior: 'smooth'}); }
    }
    window.parent.scrollTo({top: 0, behavior: 'smooth'});
    </script>""", 1)
