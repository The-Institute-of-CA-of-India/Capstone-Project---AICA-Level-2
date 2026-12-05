"""Generates docs/architecture.png — run once: python3 docs/make_architecture_diagram.py"""
import os

import matplotlib.pyplot as plt
import matplotlib.patches as mpatches
from matplotlib.patches import FancyArrowPatch

NAVY = "#0A1F44"
GOLD = "#C9A227"
WHITE = "#FFFFFF"
GREY = "#5B6B88"

fig, ax = plt.subplots(figsize=(12, 7.5))
ax.set_xlim(0, 12)
ax.set_ylim(0, 9)
ax.axis("off")
fig.patch.set_facecolor("white")


def box(x, y, w, h, text, fc=WHITE, ec=NAVY, tc=NAVY, fontsize=10, weight="bold"):
    rect = mpatches.FancyBboxPatch((x, y), w, h, boxstyle="round,pad=0.08,rounding_size=0.08",
                                     linewidth=1.6, edgecolor=ec, facecolor=fc)
    ax.add_patch(rect)
    ax.text(x + w / 2, y + h / 2, text, ha="center", va="center", fontsize=fontsize,
            color=tc, weight=weight, wrap=True)
    return (x, y, w, h)


def arrow(b1, b2, side1="right", side2="left"):
    x1, y1, w1, h1 = b1
    x2, y2, w2, h2 = b2
    p1 = {"right": (x1 + w1, y1 + h1 / 2), "left": (x1, y1 + h1 / 2),
          "bottom": (x1 + w1 / 2, y1), "top": (x1 + w1 / 2, y1 + h1)}[side1]
    p2 = {"left": (x2, y2 + h2 / 2), "right": (x2 + w2, y2 + h2 / 2),
          "top": (x2 + w2 / 2, y2 + h2), "bottom": (x2 + w2 / 2, y2)}[side2]
    ax.add_patch(FancyArrowPatch(p1, p2, arrowstyle="-|>", mutation_scale=16,
                                   color=GREY, linewidth=1.4))


ax.text(6, 8.6, "AI-Powered CFO Finance Control Tower — Architecture", ha="center",
        fontsize=15, weight="bold", color=NAVY)
ax.text(6, 8.2, "ABC Industries Private Limited (synthetic demo data)", ha="center",
        fontsize=9.5, color=GREY, style="italic")

data_box = box(0.4, 6.2, 2.6, 1.3, "Data Sources\n\nExcel/CSV uploads\n(GL, P&L, Ageing,\nCash inputs)\n+ bundled\nsynthetic samples",
               fc="#F4F6FA", fontsize=8.5)

frontend_box = box(4.0, 6.2, 3.6, 1.3, "Streamlit Frontend\n\nHome Dashboard +\n4 Module Pages\n(navy/white/gold UI)",
                    fc=NAVY, tc=WHITE, fontsize=9.5)

gemini_box = box(8.4, 6.2, 3.2, 1.3, "Google Gemini API\n(google-genai SDK)\n\nCommentary ·\nExplanations ·\nCFO Chat Assistant",
                  fc="#FFF8E6", ec=GOLD, fontsize=8.5)

core_box = box(4.0, 4.0, 3.6, 1.6,
               "Python Core Engine (core/)\n\n1. journal_auditor.py\n2. mis_variance.py\n3. cashflow.py",
               fc=WHITE, fontsize=8.7)

ai_layer_box = box(8.4, 4.0, 3.2, 1.6, "core/ai_commentary.py\n\nPrompt construction ·\nOffline fallback\n(always safe, never\nraises on failure)",
                    fc=WHITE, fontsize=8.5)

db_box = box(0.4, 4.0, 2.6, 1.6, "core/db.py\n\nLocal SQLite\n(default, zero-setup)\n— or Supabase if\nSUPABASE_URL/KEY set",
             fc="#F4F6FA", fontsize=8.2)

user_box = box(4.0, 1.6, 3.6, 1.3, "Finance Team User\n\nCFO / Controller /\nFinance Manager\n(browser)",
               fc=NAVY, tc=WHITE, fontsize=9.5)

modules_note = box(0.4, 1.6, 3.2, 1.3,
                    "Reports & Downloads\n\nException report ·\nMIS report ·\nCash flow report\n(.xlsx, generated\non demand)",
                    fc="#F4F6FA", fontsize=8.2)

arrow(data_box, frontend_box)
arrow(frontend_box, gemini_box)
arrow(frontend_box, core_box, side1="bottom", side2="top")
arrow(core_box, ai_layer_box)
arrow(ai_layer_box, gemini_box, side1="top", side2="bottom")
arrow(core_box, db_box, side1="left", side2="right")
arrow(user_box, frontend_box, side1="top", side2="bottom")
arrow(core_box, modules_note, side1="bottom", side2="top")

plt.tight_layout()
out_path = os.path.join(os.path.dirname(__file__), "architecture.png")
plt.savefig(out_path, dpi=160, facecolor="white")
print(f"Saved {out_path}")
