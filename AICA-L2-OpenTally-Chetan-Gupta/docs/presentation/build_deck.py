# OpenTally © 2026 CA Chetan Gupta. All rights reserved. See LICENSE.
"""Naya OpenTally presentation deck banata hai (Business Owners & CAs ke liye).
Product ke exact UI theme (Segoe UI, sharp 0px geometry, Navy/Amber/Ice palette) ko follow karta hai.
Run: python docs/presentation/build_deck.py
"""
import io
import pathlib

from PIL import Image
from pptx import Presentation
from pptx.dml.color import RGBColor
from pptx.enum.shapes import MSO_SHAPE
from pptx.enum.text import MSO_ANCHOR, PP_ALIGN
from pptx.util import Inches, Pt

HERE = pathlib.Path(__file__).resolve().parent
RAW = HERE.parent / "screenshots" / "raw"
OUT = HERE / "OpenTally-Overview.pptx"

# Product ke styles.css se exact palette (0px sharp geometry ke saath)
NAVY = RGBColor(0x1B, 0x36, 0x5D)        # --navy
BLUE = RGBColor(0x28, 0x64, 0xAE)        # --float-head
HOT = RGBColor(0x1D, 0x5B, 0xA6)         # --hot
CTX = RGBColor(0x8A, 0xB8, 0xE6)         # --ctx
AMBER = RGBColor(0xF8, 0xC1, 0x33)       # --focus
AMBER_SOFT = RGBColor(0xFC, 0xE6, 0xA8)  # --field
ICE = RGBColor(0xEB, 0xF3, 0xFC)         # --pill
RAIL = RGBColor(0xDC, 0xE9, 0xF7)        # --rail
BORDER = RGBColor(0xB5, 0xCC, 0xE4)      # --rail-border
AI = RGBColor(0x5B, 0x2A, 0xB5)          # AI badge accent
AI_TINT = RGBColor(0xF0, 0xEA, 0xFB)
INK = RGBColor(0x17, 0x20, 0x2E)
MUTED = RGBColor(0x55, 0x62, 0x75)
RED = RGBColor(0xC6, 0x28, 0x28)
WHITE = RGBColor(0xFF, 0xFF, 0xFF)
BG_LIGHT = RGBColor(0xF7, 0xFA, 0xFD)

FONT_UI = "Segoe UI"
FONT_MONO = "Consolas"
OWNER = "CA Chetan Gupta"

deck = Presentation()
deck.slide_width = Inches(13.333)
deck.slide_height = Inches(7.5)
deck.core_properties.author = OWNER
deck.core_properties.title = "OpenTally — TallyPrime, Reimagined"
deck.core_properties.comments = "© 2026 CA Chetan Gupta. All rights reserved."


def set_bg(slide, color):
    slide.background.fill.solid()
    slide.background.fill.fore_color.rgb = color


def rect(slide, x, y, w, h, fill=None, line=None, width=1.0):
    """Sharp 0px rectangle — OpenTally UI me border-radius: 0 hai."""
    item = slide.shapes.add_shape(MSO_SHAPE.RECTANGLE, Inches(x), Inches(y), Inches(w), Inches(h))
    if fill is None:
        item.fill.background()
    else:
        item.fill.solid()
        item.fill.fore_color.rgb = fill
    if line is None:
        item.line.fill.background()
    else:
        item.line.color.rgb = line
        item.line.width = Pt(width)
    item.shadow.inherit = False
    return item


def txt(slide, x, y, w, h, lines, size=14, color=INK, bold=False, align=PP_ALIGN.LEFT, font=FONT_UI, gap=4):
    box = slide.shapes.add_textbox(Inches(x), Inches(y), Inches(w), Inches(h))
    tf = box.text_frame
    tf.word_wrap = True
    tf.margin_left = tf.margin_right = tf.margin_top = tf.margin_bottom = 0
    items = [lines] if isinstance(lines, str) else lines
    for i, line in enumerate(items):
        p = tf.paragraphs[0] if i == 0 else tf.add_paragraph()
        p.alignment = align
        p.space_after = Pt(gap)
        run = p.add_run()
        run.text = line
        run.font.size = Pt(size)
        run.font.bold = bold
        run.font.name = font
        run.font.color.rgb = color
    return box


def badge(slide, x, y, w, h, label_text, fill=AMBER, color=NAVY, size=11, font=FONT_UI):
    b = rect(slide, x, y, w, h, fill=fill)
    tf = b.text_frame
    tf.word_wrap = False
    tf.vertical_anchor = MSO_ANCHOR.MIDDLE
    tf.margin_left = tf.margin_right = tf.margin_top = tf.margin_bottom = 0
    p = tf.paragraphs[0]
    p.alignment = PP_ALIGN.CENTER
    r = p.add_run()
    r.text = label_text
    r.font.size = Pt(size)
    r.font.bold = True
    r.font.name = font
    r.font.color.rgb = color
    return b


def add_shot(slide, name, x, y, max_w, max_h, crop=None, border_color=BORDER):
    """Raw screenshot ko crop aur aspect-ratio preserve karke crisp border me lagata hai."""
    img = Image.open(RAW / f"{name}.png").convert("RGB")
    if crop:
        l, t, r, b = crop
        img = img.crop((l, t, min(r, img.width), min(b, img.height)))
    buf = io.BytesIO()
    img.save(buf, "PNG")
    buf.seek(0)
    ratio = min(max_w / img.width, max_h / img.height)
    w, h = img.width * ratio, img.height * ratio
    pic = slide.shapes.add_picture(buf, Inches(x), Inches(y), Inches(w), Inches(h))
    pic.line.color.rgb = border_color
    pic.line.width = Pt(1.25)
    pic._element.nvPicPr.cNvPr.set("descr", f"OpenTally screenshot: {name}")
    return w, h


def header_chrome(slide, section, title, subtitle, ai=False, notes=None):
    """Har content slide ke liye consistent OpenTally header + footer chrome."""
    set_bg(slide, WHITE)
    # Top navy bar (4px equivalent)
    rect(slide, 0, 0, 13.333, 0.08, fill=NAVY)
    # Section tag
    txt(slide, 0.65, 0.28, 9.0, 0.25, section.upper(), size=10.5, color=BLUE, bold=True)
    # Main title
    txt(slide, 0.65, 0.52, 10.2, 0.55, title, size=26, color=NAVY, bold=True)
    # Subtitle / kicker
    txt(slide, 0.65, 1.08, 11.8, 0.38, subtitle, size=13.5, color=MUTED)
    # Thin divider
    rect(slide, 0.65, 1.52, 12.03, 0.015, fill=BORDER)
    if ai:
        badge(slide, 11.1, 0.42, 1.58, 0.36, "AI-ENABLED", fill=AI, color=WHITE, size=10.5)
    # Footer
    rect(slide, 0, 7.08, 13.333, 0.42, fill=BG_LIGHT)
    rect(slide, 0, 7.08, 13.333, 0.015, fill=BORDER)
    txt(slide, 0.65, 7.17, 9.0, 0.24, f"© 2026 {OWNER}. All rights reserved. · OpenTally", size=9.5, color=MUTED)
    txt(slide, 11.5, 7.17, 1.18, 0.24, f"{len(deck.slides)} / 12", size=9.5, color=MUTED, bold=True, align=PP_ALIGN.RIGHT)
    if notes:
        slide.notes_slide.notes_text_frame.text = notes
    return slide


# ==============================================================================
# SLIDE 1 — HERO / TITLE
# ==============================================================================
s1 = deck.slides.add_slide(deck.slide_layouts[6])
set_bg(s1, NAVY)
rect(s1, 0, 0, 13.333, 0.1, fill=AMBER)

badge(s1, 0.75, 0.65, 2.35, 0.36, "DESKTOP ACCOUNTING", fill=BLUE, color=WHITE, size=10.5)
badge(s1, 3.22, 0.65, 1.75, 0.36, "AI-ENABLED", fill=AMBER, color=NAVY, size=10.5)

txt(s1, 0.75, 1.25, 6.2, 0.9, "OpenTally", size=48, color=WHITE, bold=True)
txt(s1, 0.75, 2.18, 6.2, 0.75, "TallyPrime, Reimagined.\nLocal-First. AI-Enabled.", size=22, color=AMBER, bold=True, gap=2)
txt(
    s1, 0.75, 3.15, 6.0, 1.15,
    "Keyboard-first accounting, inventory, and bill-wise tracking for Indian businesses — with an AI assistant that never writes to your books without your approval.",
    size=14, color=RAIL, gap=6,
)

# Author / contact card
rect(s1, 0.75, 4.65, 5.9, 1.65, fill=RGBColor(0x14, 0x29, 0x47), line=BLUE, width=1.0)
rect(s1, 0.75, 4.65, 0.08, 1.65, fill=AMBER)
txt(s1, 1.0, 4.8, 5.4, 0.38, OWNER, size=18, color=WHITE, bold=True)
txt(
    s1, 1.0, 5.22, 5.4, 0.95,
    ["myca@cgaca.in   ·   https://cgaca.in/", "linkedin.com/in/chetang007/   ·   MRN: (pending)"],
    size=12, color=CTX, gap=4,
)

# Right side: real product screenshot framed cleanly
rect(s1, 7.05, 0.95, 5.65, 0.32, fill=BLUE)
txt(s1, 7.2, 0.99, 5.3, 0.24, "LIVE DESKTOP SHELL  ·  DEMO TRADERS (FICTIONAL)", size=9.5, color=WHITE, bold=True)
add_shot(s1, "01-gateway", 7.05, 1.27, 5.65, 4.6, border_color=CTX)

txt(
    s1, 0.75, 6.92, 11.9, 0.3,
    f"© 2026 {OWNER}. All rights reserved. Proprietary: no copying or use without written permission. Independent product, not affiliated with Tally Solutions Pvt. Ltd.",
    size=9.5, color=CTX,
)


# ==============================================================================
# SLIDE 2 — HOOK & PROBLEM FRAMING
# ==============================================================================
s2 = header_chrome(
    deck.slides.add_slide(deck.slide_layouts[6]),
    "01 · The Problem",
    "Why Indian businesses & CAs feel stuck",
    "You shouldn't have to choose between legacy lock-in and handing your books to the cloud.",
    notes="Problem framing grounded in TALLY_TIERS.md and DECISION.md — no invented market stats.",
)

pains = [
    (
        "01",
        "Date & Licence Gates",
        "TallyPrime's free Educational mode locks voucher & report dates to the 1st, 2nd, and 31st. Full daily dates require paid licences and recurring TSS checks.",
        RED,
    ),
    (
        "02",
        "Opaque Files & Manual Grind",
        "Proprietary .900 data files lock your accounting history into one vendor format, while routine ledger lookups and voucher entries still take repetitive manual clicks.",
        BLUE,
    ),
    (
        "03",
        "Cloud SaaS Trade-offs",
        "Browser accounting apps push sensitive financial data off-premise and replace fast keyboard muscle memory with slow web forms and monthly per-seat fees.",
        NAVY,
    ),
]
for idx, (num, head, body, accent) in enumerate(pains):
    x = 0.65 + idx * 4.12
    rect(s2, x, 1.85, 3.82, 3.7, fill=ICE, line=BORDER, width=1.0)
    rect(s2, x, 1.85, 3.82, 0.08, fill=accent)
    badge(s2, x + 0.25, 2.15, 0.52, 0.38, num, fill=accent, color=WHITE, size=13)
    txt(s2, x + 0.25, 2.7, 3.32, 0.45, head, size=18, color=NAVY, bold=True)
    txt(s2, x + 0.25, 3.25, 3.32, 2.1, body, size=13.5, color=INK, gap=6)

rect(s2, 0.65, 5.85, 12.03, 0.85, fill=AMBER_SOFT, line=AMBER, width=1.25)
txt(
    s2, 0.9, 6.02, 11.5, 0.5,
    "What CAs and SMEs actually want: Tally's keyboard speed + complete local data ownership + safe AI assistance.",
    size=14.5, color=NAVY, bold=True,
)


# ==============================================================================
# SLIDE 3 — POSITIONING & DIFFERENTIATION
# ==============================================================================
s3 = header_chrome(
    deck.slides.add_slide(deck.slide_layouts[6]),
    "02 · Positioning",
    "How OpenTally compares",
    "Built from scratch to combine desktop keyboard speed, open local SQLite storage, and approval-gated AI.",
)

comp_rows = [
    ("Capability", "Legacy Desktop (TallyPrime)", "Cloud Accounting SaaS", "OpenTally"),
    ("Data Ownership", "Local (.900 proprietary files)", "Vendor cloud servers", "Local SQLite folder (you own it)"),
    ("Date & Trial Gates", "1st / 2nd / 31st in Edu mode", "Subscription gated", "Any FY date — zero date gates"),
    ("Speed & UX", "Keyboard Gateway + shortcuts", "Mouse / browser forms", "Keyboard-first Gateway + shortcuts"),
    ("AI Bookkeeping", "Not native", "Vendor cloud AI only", "BYOK + offline planner + approval"),
    ("Audit & Edits", "Edit Log (Silver/Gold tiers)", "Plan-dependent", "Append-only revisions & reversals"),
]

tbl_shape = s3.shapes.add_table(len(comp_rows), 4, Inches(0.65), Inches(1.8), Inches(12.03), Inches(4.55))
tbl = tbl_shape.table
col_widths = [Inches(2.3), Inches(3.15), Inches(2.95), Inches(3.63)]
for i, cw in enumerate(col_widths):
    tbl.columns[i].width = cw

for r_idx, row_vals in enumerate(comp_rows):
    for c_idx, val in enumerate(row_vals):
        cell = tbl.cell(r_idx, c_idx)
        cell.vertical_anchor = MSO_ANCHOR.MIDDLE
        cell.margin_left = Inches(0.14)
        cell.margin_right = Inches(0.1)
        cell.fill.solid()
        if r_idx == 0:
            cell.fill.fore_color.rgb = AMBER if c_idx == 3 else NAVY
        elif c_idx == 3:
            cell.fill.fore_color.rgb = ICE
        else:
            cell.fill.fore_color.rgb = WHITE if r_idx % 2 == 1 else BG_LIGHT
        p = cell.text_frame.paragraphs[0]
        p.alignment = PP_ALIGN.LEFT
        run = p.add_run()
        run.text = val
        run.font.name = FONT_UI
        run.font.size = Pt(13.5 if r_idx == 0 else 12.5)
        run.font.bold = (r_idx == 0 or c_idx == 0 or c_idx == 3)
        if r_idx == 0:
            run.font.color.rgb = NAVY if c_idx == 3 else WHITE
        elif c_idx == 3:
            run.font.color.rgb = NAVY
        else:
            run.font.color.rgb = INK

txt(
    s3, 0.65, 6.55, 12.0, 0.3,
    "Note: OpenTally is an independent product. Tally XML gateway (port 9000) is used for integration; .900 files are never parsed.",
    size=11, color=MUTED,
)


# ==============================================================================
# SLIDE 4 — CORE ACCOUNTING INVARIANTS
# ==============================================================================
s4 = header_chrome(
    deck.slides.add_slide(deck.slide_layouts[6]),
    "03 · Core Guarantees",
    "Built like a Chartered Accountant's ledger",
    "Strict double-entry invariants enforced at the database boundary before any voucher can post.",
)

pillars = [
    (
        "Exact to the Paisa",
        "All money is stored as 64-bit integer paise (and quantities as milli-units) — never floating-point decimals that drift on Balance Sheets.",
        NAVY,
    ),
    (
        "Nothing Ever Disappears",
        "Posted vouchers are append-only. Editing creates a new revision (old row marked SUPERSEDED); cancelling posts an opposite reversal.",
        BLUE,
    ),
    (
        "Live-Computed Reports",
        "Trial Balance, Balance Sheet (Difference = 0.00), P&L, and Day Book recompute directly from postings — never stale cached figures.",
        AMBER,
    ),
    (
        "One Folder = One Company",
        "Each company lives in its own SQLite WAL database (company.db). Copy the folder to back up or move your books.",
        NAVY,
    ),
]

for idx, (head, body, accent) in enumerate(pillars):
    col = idx % 2
    row = idx // 2
    x = 0.65 + col * 6.18
    y = 1.85 + row * 2.45
    rect(s4, x, y, 5.85, 2.15, fill=ICE, line=BORDER, width=1.0)
    rect(s4, x, y, 0.1, 2.15, fill=accent)
    txt(s4, x + 0.32, y + 0.25, 5.2, 0.4, head, size=18, color=NAVY, bold=True)
    txt(s4, x + 0.32, y + 0.78, 5.2, 1.15, body, size=13.5, color=INK, gap=5)


# ==============================================================================
# SLIDE 5 — PRODUCT WALKTHROUGH I: GATEWAY & COMPANY SETUP
# ==============================================================================
s5 = header_chrome(
    deck.slides.add_slide(deck.slide_layouts[6]),
    "04 · Product Walkthrough",
    "Familiar Gateway. Zero learning curve.",
    "Navigate Masters, Transactions, Utilities, and Reports from the keyboard — just like daily practice.",
)

add_shot(s5, "01-gateway", 0.65, 1.78, 7.1, 5.0)

# Right side: Create company crop + 3 crisp callout cards
rect(s5, 8.05, 1.78, 4.63, 2.35, fill=BG_LIGHT, line=BORDER, width=1.0)
txt(s5, 8.22, 1.88, 4.3, 0.28, "CREATE COMPANY (PRESS K → CREATE)", size=10.5, color=BLUE, bold=True)
add_shot(s5, "02-create-company", 8.22, 2.2, 4.3, 1.8, crop=(0, 0, 640, 320))

callouts = [
    ("28 Predefined Groups", "Seeded automatically with every new company (Assets, Liabilities, Income, Expenses)."),
    ("9 Voucher Types", "Sales, Purchase, Payment, Receipt, Contra, Journal, Credit/Debit Note, Stock Journal."),
    ("Keyboard Map (F1)", "Shortcuts stay visible in the bottom bar; greyed items honestly mark what is not built yet."),
]
for i, (h, b) in enumerate(callouts):
    cy = 4.3 + i * 0.86
    rect(s5, 8.05, cy, 4.63, 0.76, fill=ICE, line=BORDER, width=0.8)
    rect(s5, 8.05, cy, 0.08, 0.76, fill=AMBER if i == 0 else BLUE)
    txt(s5, 8.25, cy + 0.08, 4.3, 0.25, h, size=12, color=NAVY, bold=True)
    txt(s5, 8.25, cy + 0.33, 4.3, 0.38, b, size=10.5, color=MUTED)


# ==============================================================================
# SLIDE 6 — PRODUCT WALKTHROUGH II: REPORTS & BILL AGEING
# ==============================================================================
s6 = header_chrome(
    deck.slides.add_slide(deck.slide_layouts[6]),
    "05 · Financial Reports",
    "Reports that tie — and overdue bills at a glance",
    "Every report recomputes live from posted vouchers and bill allocations as of your chosen date.",
)

# Top row: Balance Sheet + P&L
txt(s6, 0.65, 1.72, 5.8, 0.26, "BALANCE SHEET  (DIFFERENCE MUST EQUAL 0.00)", size=10.5, color=BLUE, bold=True)
add_shot(s6, "05-balance-sheet", 0.65, 2.0, 5.85, 2.2, crop=(0, 50, 640, 340))

txt(s6, 6.83, 1.72, 5.8, 0.26, "PROFIT & LOSS A/C  (LIVE INCOME VS. EXPENSES)", size=10.5, color=BLUE, bold=True)
add_shot(s6, "06-profit-and-loss", 6.83, 2.0, 5.85, 2.2, crop=(0, 50, 640, 340))

# Bottom row: Bills Receivable / Payable
txt(s6, 0.65, 4.32, 12.0, 0.26, "BILLS RECEIVABLE / PAYABLE  (OVERDUE AGEING TRACKED PER PARTY & INVOICE)", size=10.5, color=BLUE, bold=True)
add_shot(s6, "07-bills", 0.65, 4.6, 12.03, 1.95, crop=(0, 55, 1280, 340))

txt(
    s6, 0.65, 6.68, 12.0, 0.28,
    "Honest gap: closing stock valuation is not yet included in Balance Sheet and Profit & Loss (on the immediate roadmap).",
    size=11, color=RED, bold=True,
)


# ==============================================================================
# SLIDE 7 — AI ARCHITECTURE & SAFETY FLOW
# ==============================================================================
s7 = header_chrome(
    deck.slides.add_slide(deck.slide_layouts[6]),
    "06 · AI-Enabled Bookkeeping",
    "AI that reads your books — and asks before it writes",
    "Bring your own OpenAI- or Anthropic-compatible key, or run offline with the deterministic local planner.",
    ai=True,
)

steps = [
    ("1 · Connect", "AI: Setup", "Enter Base URL & API key. Keys stay in OS keychain (safeStorage) and are verified with a live ping."),
    ("2 · Ask", "AI Chat (I)", "Ask in plain language about overdue bills, balances, or Day Book. Trace shows exact actions called."),
    ("3 · Inspect", "Approval Modal", "Any write action pauses. You see exact date, Dr/Cr ledgers, amounts, and narration on screen."),
    ("4 · Decide", "Fail-Closed", "Reject (Esc) is the default. Timeout (5 min), closed window, or company switch writes nothing."),
]

for idx, (step_num, sub, body) in enumerate(steps):
    x = 0.65 + idx * 3.12
    rect(s7, x, 1.9, 2.75, 2.65, fill=AI_TINT, line=AI, width=1.2)
    rect(s7, x, 1.9, 2.75, 0.08, fill=AI)
    txt(s7, x + 0.2, 2.12, 2.35, 0.35, step_num, size=18, color=AI, bold=True)
    badge(s7, x + 0.2, 2.55, 1.5, 0.3, sub, fill=WHITE, color=AI, size=10)
    txt(s7, x + 0.2, 3.02, 2.35, 1.4, body, size=12.5, color=INK, gap=4)
    if idx < 3:
        arr = s7.shapes.add_shape(MSO_SHAPE.RIGHT_ARROW, Inches(x + 2.83), Inches(3.05), Inches(0.22), Inches(0.28))
        arr.fill.solid()
        arr.fill.fore_color.rgb = AI
        arr.line.fill.background()

# Bottom strip: What is NOT AI
rect(s7, 0.65, 4.95, 12.03, 1.7, fill=ICE, line=BORDER, width=1.0)
rect(s7, 0.65, 4.95, 0.1, 1.7, fill=NAVY)
txt(s7, 0.95, 5.12, 11.4, 0.35, "What AI NEVER touches", size=16, color=NAVY, bold=True)
txt(
    s7, 0.95, 5.52, 11.4, 0.95,
    [
        "• Posting rules, double-entry balancing, paise arithmetic, and financial reports are 100% deterministic TypeScript code.",
        "• Without an internet connection or API key, the local deterministic planner answers common queries from the same actions.",
    ],
    size=13, color=INK, gap=6,
)


# ==============================================================================
# SLIDE 8 — AI IN ACTION: REAL SCREENS
# ==============================================================================
s8 = header_chrome(
    deck.slides.add_slide(deck.slide_layouts[6]),
    "07 · AI Proof",
    "From plain-English question to audited voucher",
    "Real captures on Demo Traders (fictional): AI checks overdue bills, then proposes a ₹15,000 rent payment.",
    ai=True,
)

txt(s8, 0.65, 1.72, 5.8, 0.26, "1. QUERY OVERDUE BILLS WITH TRACEABILITY", size=10.5, color=AI, bold=True)
add_shot(s8, "09-ai-chat", 0.65, 2.0, 5.85, 4.2, crop=(0, 65, 735, 560), border_color=AI)

txt(s8, 6.83, 1.72, 5.8, 0.26, "2. EXPLICIT APPROVAL BEFORE ANY WRITE", size=10.5, color=AI, bold=True)
add_shot(s8, "10-ai-approval", 6.83, 2.0, 5.85, 4.2, crop=(260, 175, 960, 625), border_color=AI)

rect(s8, 0.65, 6.36, 12.03, 0.52, fill=AMBER_SOFT, line=AMBER, width=1.0)
txt(
    s8, 0.85, 6.48, 11.6, 0.3,
    "Every AI write executes through the exact same typed action (vouchers.post) as the UI — never raw SQL.",
    size=12.5, color=NAVY, bold=True,
)


# ==============================================================================
# SLIDE 9 — TECHNICAL CREDIBILITY & ARCHITECTURE
# ==============================================================================
s9 = header_chrome(
    deck.slides.add_slide(deck.slide_layouts[6]),
    "08 · Architecture & Proof",
    "One typed door into the books",
    "Sandboxed Electron UI · 29 typed actions · SQLite WAL · Bounded Tally XML parser.",
)

# Left column: Callers
for idx, (label_t, desc_t, bg, bd, fg) in enumerate([
    ("Desktop UI (React)", "Keyboard Gateway & screens\nNo Node, no SQLite access", ICE, BORDER, NAVY),
    ("AI Assistant (BYOK / Offline)", "OpenAI / Anthropic / MCP\nApproval-gated writes", AI_TINT, AI, AI),
]):
    y = 1.95 + idx * 2.05
    rect(s9, 0.65, y, 2.9, 1.55, fill=bg, line=bd, width=1.25)
    txt(s9, 0.85, y + 0.22, 2.5, 0.35, label_t, size=14.5, color=fg, bold=True)
    txt(s9, 0.85, y + 0.65, 2.5, 0.75, desc_t, size=11.5, color=INK, gap=3)
    arr = s9.shapes.add_shape(MSO_SHAPE.RIGHT_ARROW, Inches(3.68), Inches(y + 0.62), Inches(0.45), Inches(0.3))
    arr.fill.solid()
    arr.fill.fore_color.rgb = fg
    arr.line.fill.background()

# Center: Typed Action Registry
rect(s9, 4.25, 1.95, 2.65, 3.6, fill=NAVY)
rect(s9, 4.25, 1.95, 2.65, 0.1, fill=AMBER)
txt(s9, 4.45, 2.25, 2.25, 0.65, "Typed Action Registry", size=17, color=WHITE, bold=True)
txt(
    s9, 4.45, 3.0, 2.25, 2.3,
    "• 29 named actions\n• Schema-validated\n• Same seam for UI, CLI & AI\n• Traced & audited",
    size=12, color=RAIL, gap=6,
)

arr2 = s9.shapes.add_shape(MSO_SHAPE.RIGHT_ARROW, Inches(7.02), Inches(3.6), Inches(0.45), Inches(0.3))
arr2.fill.solid()
arr2.fill.fore_color.rgb = NAVY
arr2.line.fill.background()

# Right: Core + Store + Tally XML
blocks = [
    ("packages/core", "Paise math, posting rules, bill-wise & report engine", ICE, NAVY),
    ("packages/store", "SQLite WAL (company.db), migrations 0001–0004, audit log", ICE, BLUE),
    ("packages/tally-xml", "Read-only bounded parser (no DOCTYPE/XXE, no .900 internals)", BG_LIGHT, MUTED),
]
for idx, (pkg, desc, bg, accent) in enumerate(blocks):
    y = 1.95 + idx * 1.24
    rect(s9, 7.58, y, 5.1, 1.12, fill=bg, line=BORDER, width=1.0)
    rect(s9, 7.58, y, 0.1, 1.12, fill=accent)
    txt(s9, 7.82, y + 0.14, 4.7, 0.3, pkg, size=13.5, color=NAVY, bold=True, font=FONT_MONO)
    txt(s9, 7.82, y + 0.48, 4.7, 0.55, desc, size=11.5, color=INK)

# Bottom verification bar
rect(s9, 0.65, 5.88, 12.03, 0.85, fill=NAVY)
txt(
    s9, 0.9, 6.02, 11.5, 0.55,
    "Verified 5 Dec 2026:  163 automated tests passing (1 opt-in live test skipped)  ·  TypeScript strict pass  ·  29-action smoke & journey checks passing",
    size=13, color=AMBER, bold=True,
)


# ==============================================================================
# SLIDE 10 — HONEST STATUS TODAY VS. ROADMAP
# ==============================================================================
s10 = header_chrome(
    deck.slides.add_slide(deck.slide_layouts[6]),
    "09 · Honest Status",
    "What works today — and what comes next",
    "Stated plainly so nobody is surprised during a demo or evaluation.",
)

# Left: Working Today
rect(s10, 0.65, 1.8, 5.85, 4.95, fill=ICE, line=BORDER, width=1.0)
rect(s10, 0.65, 1.8, 5.85, 0.46, fill=NAVY)
txt(s10, 0.88, 1.9, 5.4, 0.28, "WORKING TODAY (TESTED & VERIFIED)", size=12, color=WHITE, bold=True)
working_items = [
    "• Company creation, open, and 28 predefined Indian groups",
    "• Ledgers, stock items, godowns, and moving-average inventory",
    "• 9 voucher types with per-FY numbering, alter revisions & reversals",
    "• Append-only audit trail for every master and voucher change",
    "• Trial Balance, Balance Sheet, P&L, Day Book & Stock Summary",
    "• Bill-wise receivables & payables with overdue ageing",
    "• Tally XML dry-run preview & read-only reconciliation",
    "• AI Setup, AI Chat, offline planner & approval-gated AI writes",
]
txt(s10, 0.88, 2.42, 5.4, 4.15, working_items, size=12.5, color=INK, gap=8)

# Right: Next Milestones
rect(s10, 6.83, 1.8, 5.85, 4.95, fill=WHITE, line=BORDER, width=1.0)
rect(s10, 6.83, 1.8, 5.85, 0.46, fill=AMBER)
txt(s10, 7.06, 1.9, 5.4, 0.28, "NEXT MILESTONES (NOT BUILT YET)", size=12, color=NAVY, bold=True)
next_items = [
    "• Keyboard voucher entry screen (Gateway 'Vouchers') + drill-down",
    "• Closing stock valuation wired into Balance Sheet & P&L",
    "• TallyPrime XML import writes (blocked on real Export Data XML)",
    "• GST returns (GSTR), TDS computation, payroll & banking / BRS",
    "• Confirmation prompt for external MCP server tools",
    "• Electron major-version upgrade & Windows installer packaging",
    "• Legal review of licence wording & product trademark clearance",
]
txt(s10, 7.06, 2.42, 5.4, 4.15, next_items, size=12.5, color=INK, gap=9)


# ==============================================================================
# SLIDE 11 — QUICK START ON WINDOWS
# ==============================================================================
s11 = header_chrome(
    deck.slides.add_slide(deck.slide_layouts[6]),
    "10 · Quick Start",
    "Try OpenTally on Windows in 60 seconds",
    "Requires Node.js 22.19+. The self-healing launcher handles dependencies, build, and startup.",
)

launch_steps = [
    ("1", "Launch the desktop app", "run.bat", "Checks Node.js, installs lockfile dependencies if missing, builds the Electron bundle, and opens OpenTally."),
    ("2", "Verify app health & tests", "run.bat smoke --yes   |   run.bat test --yes", "Runs the headless 29-action smoke check or the full TypeScript + 163-test suite."),
    ("3", "Optional: prefill AI Setup", "copy .env.example .env", "Set AI_BaseURL and AI_APIKey in .env (git-ignored) to prefill the AI: Setup screen."),
]

for idx, (num, title_t, cmd, desc) in enumerate(launch_steps):
    y = 1.85 + idx * 1.62
    rect(s11, 0.65, y, 12.03, 1.38, fill=ICE, line=BORDER, width=1.0)
    badge(s11, 0.9, y + 0.24, 0.55, 0.55, num, fill=NAVY, color=AMBER, size=18)
    txt(s11, 1.65, y + 0.18, 4.3, 0.35, title_t, size=16, color=NAVY, bold=True)
    txt(s11, 1.65, y + 0.58, 4.3, 0.65, desc, size=11.5, color=MUTED, gap=3)
    rect(s11, 6.2, y + 0.25, 6.2, 0.85, fill=NAVY)
    txt(s11, 6.42, y + 0.48, 5.75, 0.4, cmd, size=13.5, color=AMBER, bold=True, font=FONT_MONO)


# ==============================================================================
# SLIDE 12 — THE ASK & CONTACT
# ==============================================================================
s12 = deck.slides.add_slide(deck.slide_layouts[6])
set_bg(s12, NAVY)
rect(s12, 0, 0, 13.333, 0.1, fill=AMBER)

txt(s12, 0.75, 0.65, 11.8, 0.75, "Help shape the next release of OpenTally", size=34, color=WHITE, bold=True)
txt(s12, 0.75, 1.45, 11.8, 0.45, "Three ways Business Owners & Chartered Accountants can help right now:", size=17, color=AMBER, bold=True)

asks = [
    ("01 · Test the Build", "Run `run.bat` with a fictional company and tell us where keyboard flow or report columns feel unfamiliar."),
    ("02 · Share Fictional Tally Exports", "Export All Masters + Vouchers XML from TallyPrime (fictional data only) to unlock verified import writes."),
    ("03 · Request Priority Reports", "Tell us which GST, TDS, or MIS reports your practice needs first after voucher entry lands."),
]
for idx, (head, body) in enumerate(asks):
    x = 0.75 + idx * 4.02
    rect(s12, x, 2.2, 3.76, 2.35, fill=RGBColor(0x14, 0x29, 0x47), line=BLUE, width=1.0)
    rect(s12, x, 2.2, 3.76, 0.07, fill=AMBER)
    txt(s12, x + 0.22, 2.45, 3.3, 0.4, head, size=16, color=AMBER, bold=True)
    txt(s12, x + 0.22, 2.95, 3.3, 1.4, body, size=13, color=RAIL, gap=5)

# Contact footer card
rect(s12, 0.75, 5.0, 11.83, 1.45, fill=RGBColor(0x14, 0x29, 0x47), line=CTX, width=1.0)
txt(s12, 1.0, 5.2, 5.5, 0.4, OWNER, size=22, color=WHITE, bold=True)
txt(s12, 1.0, 5.68, 5.5, 0.5, "Chartered Accountant & Creator of OpenTally  ·  MRN: (pending)", size=12, color=CTX)
txt(
    s12, 6.8, 5.22, 5.5, 1.0,
    ["Email: myca@cgaca.in", "Web: https://cgaca.in/", "LinkedIn: https://www.linkedin.com/in/chetang007/"],
    size=13, color=WHITE, gap=5,
)

txt(
    s12, 0.75, 6.9, 11.8, 0.3,
    f"© 2026 {OWNER}. All rights reserved. Permission requests: myca@cgaca.in · 12 / 12",
    size=9.5, color=CTX,
)

deck.save(OUT)
print(OUT, len(deck.slides), "slides")
