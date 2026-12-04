"""
GST IntelliScrutiny AI - Local legal retrieval (the 'R' in RAG)
================================================================
TF-IDF retrieval (scikit-learn) over a curated knowledge base, filtered by
financial year. Falls back to keyword-overlap scoring if scikit-learn is
unavailable. The retrieved entries are passed to Gemini as the ONLY legal
context it may rely on.
"""
from __future__ import annotations

import json
import os
import re
from dataclasses import dataclass

from engine import parse_fy, fy_label

KB_PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)), "knowledge.json")

try:
    from sklearn.feature_extraction.text import TfidfVectorizer
    from sklearn.metrics.pairwise import cosine_similarity
    HAVE_SKLEARN = True
except Exception:  # pragma: no cover
    HAVE_SKLEARN = False


@dataclass
class Hit:
    entry: dict
    score: float
    fy_note: str = ""


def load_kb(path: str = KB_PATH) -> dict:
    with open(path, "r", encoding="utf-8") as f:
        return json.load(f)


def applies_to_fy(entry: dict, fy_start: int | None) -> bool:
    if fy_start is None:
        return True
    lo = entry.get("applicable_from_fy")
    hi = entry.get("applicable_to_fy")
    if lo is not None and fy_start < lo:
        return False
    if hi is not None and fy_start > hi:
        return False
    return True


def _doc_text(e: dict) -> str:
    kw = " ".join(e.get("keywords", []))
    # keywords and reference are weighted by repetition
    return f"{e['reference']} {e['reference']} {e['title']} {e['title']} {kw} {kw} {e['summary']}"


_TOKEN = re.compile(r"[a-z0-9()]+")


def _tokens(s: str) -> set:
    return set(_TOKEN.findall(s.lower()))


class LegalRetriever:
    def __init__(self, kb: dict | None = None):
        self.kb = kb or load_kb()
        self.entries = self.kb["entries"]
        self.docs = [_doc_text(e) for e in self.entries]
        self.method = "TF-IDF (scikit-learn)" if HAVE_SKLEARN else "Keyword overlap (fallback)"
        if HAVE_SKLEARN:
            self.vec = TfidfVectorizer(ngram_range=(1, 2), sublinear_tf=True,
                                       token_pattern=r"(?u)\b[\w()\-]+\b", lowercase=True)
            self.matrix = self.vec.fit_transform(self.docs)

    def search(self, query: str, financial_year: str | None = None, top_k: int = 5,
               min_score: float = 0.02) -> tuple[list[Hit], list[dict]]:
        """Return (hits applicable to FY, entries excluded because of FY)."""
        fy_start = parse_fy(financial_year)
        if not query or not query.strip():
            return [], []
        if HAVE_SKLEARN:
            qv = self.vec.transform([query])
            scores = cosine_similarity(qv, self.matrix)[0]
        else:
            qt = _tokens(query)
            scores = [len(qt & _tokens(d)) / (len(qt) or 1) for d in self.docs]

        ranked = sorted(range(len(self.entries)), key=lambda i: scores[i], reverse=True)
        hits, excluded = [], []
        for i in ranked:
            if scores[i] < min_score:
                break
            e = self.entries[i]
            if applies_to_fy(e, fy_start):
                if len(hits) < top_k:
                    hits.append(Hit(e, float(scores[i])))
            else:
                excluded.append(e)
        return hits, excluded[:5]


def context_block(hits: list[Hit]) -> str:
    """Format retrieved entries as numbered context for the LLM."""
    parts = []
    for n, h in enumerate(hits, 1):
        e = h.entry
        parts.append(
            f"[S{n}] {e['reference']} - {e['title']}\n"
            f"Summary: {e['summary']}\n"
            f"Applicability: FY {fy_label(e.get('applicable_from_fy'))} to "
            f"{'date' if e.get('applicable_to_fy') is None else 'FY ' + fy_label(e['applicable_to_fy'])}. "
            f"{e.get('effective_info', '')}\n"
            f"Verification status: {e['verification_status']}\nSource: {e['source_url']}"
        )
    return "\n\n".join(parts) if parts else "(No matching entries in the local knowledge base.)"


def offline_answer(query: str, hits: list[Hit], excluded: list[dict], financial_year: str | None) -> str:
    """Deterministic, non-AI research note built only from retrieved entries."""
    fy = parse_fy(financial_year)
    lines = [f"OFFLINE RETRIEVAL RESULT (no AI) - Query: {query}",
             f"Financial year considered: {fy_label(fy)}", ""]
    if not hits:
        lines.append("No relevant entry was found in the local knowledge base. Further legal "
                     "research and verification from official sources is required.")
    for n, h in enumerate(hits, 1):
        e = h.entry
        lines += [f"[S{n}] {e['reference']} - {e['title']} (relevance {h.score:.2f})",
                  f"    {e['summary']}",
                  f"    Status: {e['verification_status']}", ""]
    if excluded:
        lines.append("Entries matched but EXCLUDED as not applicable to the selected FY: " +
                     "; ".join(x["reference"] for x in excluded))
    lines.append("")
    lines.append("Note: These are preliminary research summaries, not verbatim statutory extracts. "
                 "Verify against India Code / CBIC before reliance.")
    return "\n".join(lines)
