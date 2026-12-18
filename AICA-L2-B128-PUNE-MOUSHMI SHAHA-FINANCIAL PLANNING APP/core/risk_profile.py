"""
Risk profiling questionnaire: 10 questions, each answer scores 1 (most cautious) to
5 (most aggressive). Total 10-50 maps to five categories.

A saved assessment (stored in client["risk_profiles"], newest last) looks like:
{
  "date": "2026-12-14T12:30:00", "answers": {"age": 3, ...},   # option index per question
                                   # (a list of indexes for multiple-choice questions;
                                   # older records hold a single index there)
  "answer_text": {"age": "41 to 50", ...}, "score": 31, "max_score": 50,
  "category": "Moderate",            # from the score
  "final_category": "Moderate",      # after any advisor override
  "override_reason": "", "note": ""
}
"""
from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from typing import Any

from data.clients import age_from_dob, totals


@dataclass(frozen=True)
class Question:
    key: str
    text: str
    help: str
    # (answer text, score). Saved assessments refer to options by position, so add new
    # ones at the END and never reorder; the screen lists them by score.
    options: tuple[tuple[str, int], ...]
    multi: bool = False      # several answers allowed; the highest score counts


QUESTIONS: tuple[Question, ...] = (
    Question("age", "1. What is your age?",
             "Younger investors usually have more time to recover from market falls.",
             (("Above 60", 1), ("51 to 60", 2), ("41 to 50", 3), ("31 to 40", 4),
              ("Up to 30", 5))),
    Question("income", "2. How stable is your income?",
             "Stable income makes it easier to stay invested in a downturn.",
             (("No regular income (retired / dependent)", 1),
              ("Irregular – business or commission income", 2),
              ("Fairly stable, slow growth", 3),
              ("Stable with steady growth", 4),
              ("Very secure and growing fast", 5),
              ("Professional Income", 3))),
    Question("dependents", "3. How many people depend on you financially?",
             "More dependents usually means less room to take risk.",
             (("4 or more", 1), ("3", 2), ("2", 3), ("1", 4), ("None", 5))),
    Question("experience", "4. Which investments have you held before?",
             "Tick all that you have held for at least a year. The highest-risk one decides "
             "the score.",
             (("Bank deposits / post office", 1),
              ("PPF, insurance policies, gold", 2),
              ("Debt or hybrid mutual funds", 3),
              ("Equity mutual funds for several years", 4),
              ("Direct shares, actively", 5)),
             multi=True),
    Question("fall", "5. Your investments fall 20% in a few months. What would you do?",
             "Think about how you would actually feel, not what you should do.",
             (("Sell everything to stop further loss", 1),
              ("Sell some investments", 2),
              ("Do nothing and wait for recovery", 3),
              ("Invest a little more", 4),
              ("Invest a lot more – it's a buying opportunity", 5))),
    Question("horizon", "6. For how long can you stay invested without needing this money?",
             "Longer periods allow more equity exposure.",
             (("Less than 1 year", 1), ("1 to 3 years", 2), ("3 to 5 years", 3),
              ("5 to 10 years", 4), ("More than 10 years", 5))),
    Question("savings", "7. What part of your monthly income can you save?",
             "A higher savings rate gives a bigger cushion.",
             (("Less than 10%", 1), ("10% to 20%", 2), ("20% to 30%", 3),
              ("30% to 40%", 4), ("More than 40%", 5))),
    Question("objective", "8. What is your main goal for this money?",
             "",
             (("Keep my capital safe", 1), ("Regular income", 2),
              ("Balance of income and growth", 3), ("Long-term growth", 4),
              ("Maximum growth – I accept big ups and downs", 5),
              ("Wealth Creation", 4))),
    Question("emergency", "9. How many months of expenses do you have in savings or "
             "liquid funds?",
             "An emergency fund means investments need not be sold in a crisis.",
             (("None", 1), ("Less than 3 months", 2), ("3 to 6 months", 3),
              ("6 to 12 months", 4), ("More than 12 months", 5))),
    Question("tradeoff", "10. Which one-year result would you accept? (best case / worst case)",
             "Higher possible gains come with bigger possible losses.",
             (("Gain 8% / gain 4%", 1), ("Gain 12% / no loss", 2),
              ("Gain 18% / lose 5%", 3), ("Gain 25% / lose 12%", 4),
              ("Gain 35% / lose 20%", 5))),
)

MAX_SCORE = sum(max(s for _, s in q.options) for q in QUESTIONS)   # 50
MIN_SCORE = sum(min(s for _, s in q.options) for q in QUESTIONS)   # 10

# (category, lowest score, highest score, colour, description)
CATEGORIES: tuple[tuple[str, int, int, str, str], ...] = (
    ("Conservative", 10, 17, "#2E7D9E",
     "Safety of capital comes first. Mostly debt and fixed-income products; very little "
     "equity. Returns are lower but steadier."),
    ("Moderately Conservative", 18, 25, "#2E9E4F",
     "Mainly debt with a small equity portion for some growth. Short-term falls should "
     "be limited."),
    ("Moderate", 26, 33, "#C9A227",
     "A balance of growth and stability. Roughly equal weight to equity and debt; "
     "accepts moderate ups and downs."),
    ("Moderately Aggressive", 34, 41, "#F26A21",
     "Growth-focused with mostly equity. Accepts sizeable short-term falls for higher "
     "long-term returns."),
    ("Aggressive", 42, 50, "#C0392B",
     "Maximum long-term growth. High equity, including mid and small caps. Comfortable "
     "with large temporary losses."),
)
CATEGORY_NAMES: list[str] = [c[0] for c in CATEGORIES]


def category_for(score: int) -> str:
    for name, lo, hi, _colour, _desc in CATEGORIES:
        if lo <= score <= hi:
            return name
    return CATEGORIES[0][0] if score < MIN_SCORE else CATEGORIES[-1][0]


def category_info(name: str) -> tuple[str, int, int, str, str]:
    for c in CATEGORIES:
        if c[0] == name:
            return c
    return CATEGORIES[2]


Answers = dict[str, Any]     # question key -> option index, or list of indexes


def selected(q: Question, answers: Answers) -> list[int]:
    """Chosen option indexes for *q*; accepts a single index or a list."""
    val = answers.get(q.key)
    vals = val if isinstance(val, (list, tuple)) else [val]
    return [i for i in vals if isinstance(i, int) and 0 <= i < len(q.options)]


def question_score(q: Question, answers: Answers) -> int:
    """Score of one question; with several answers the highest-risk one counts."""
    return max((q.options[i][1] for i in selected(q, answers)), default=0)


def answer_text(q: Question, answers: Answers) -> str:
    return "; ".join(q.options[i][0] for i in selected(q, answers))


def score(answers: Answers) -> int:
    """Total score of the answered questions."""
    return sum(question_score(q, answers) for q in QUESTIONS)


def unanswered(answers: Answers) -> list[str]:
    return [q.text for q in QUESTIONS if not selected(q, answers)]


def suggest_from_client(client: dict[str, Any]) -> dict[str, int]:
    """Pre-select answers we can infer from the client profile (advisor can change)."""
    s: dict[str, int] = {}
    p = client.get("personal", {})
    age = age_from_dob(p.get("dob", ""))
    if age is not None:
        s["age"] = 0 if age > 60 else 1 if age > 50 else 2 if age > 40 else 3 if age > 30 else 4
    deps = len(p.get("dependents", []))
    s["dependents"] = {0: 4, 1: 3, 2: 2, 3: 1}.get(deps, 0)
    t = totals(client)
    if t["income"] > 0:
        r = t["savings_ratio"]
        s["savings"] = 0 if r < 10 else 1 if r < 20 else 2 if r < 30 else 3 if r < 40 else 4
        if t["expenses"] > 0:
            liquid = sum(float(a.get("value") or 0)
                         for a in client.get("assets", {}).get("other_assets", [])
                         if a.get("type") == "Bank balance")
            months = liquid / t["expenses"]
            s["emergency"] = (0 if months <= 0 else 1 if months < 3 else 2 if months < 6
                              else 3 if months < 12 else 4)
    occ = p.get("occupation", "")
    if occ == "Retired":
        s["income"] = 0
    elif occ in ("Business",):
        s["income"] = 1
    return s


def make_assessment(answers: Answers, override: str = "", reason: str = "",
                    note: str = "") -> dict[str, Any]:
    """Build the record saved in the client's history."""
    total = score(answers)
    cat = category_for(total)
    return {
        "date": datetime.now().isoformat(timespec="seconds"),
        "answers": dict(answers),
        "answer_text": {q.key: answer_text(q, answers) for q in QUESTIONS
                        if selected(q, answers)},
        "score": total, "max_score": MAX_SCORE,
        "category": cat,
        "final_category": override or cat,
        "override_reason": reason.strip() if override and override != cat else "",
        "note": note.strip(),
    }


def latest(client: dict[str, Any]) -> dict[str, Any] | None:
    hist = client.get("risk_profiles") or []
    return hist[-1] if hist else None
