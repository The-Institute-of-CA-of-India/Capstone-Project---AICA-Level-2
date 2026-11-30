"""Responsible-AI data minimisation: masking and construction of the AI payload.

Only structured exception data leaves the machine. Party names are replaced with tokens, identifiers
(PAN, GSTIN, e-mail, phone, account numbers) are scrubbed, and raw narrations are excluded unless the
user explicitly authorises them. Tokens are re-identified locally after the response is received.
"""
from __future__ import annotations

import re

import pandas as pd

PATTERNS = [
    (re.compile(r"\b[A-Z]{5}[0-9]{4}[A-Z]\b", re.IGNORECASE), "[PAN]"),
    (re.compile(r"\b\d{2}[A-Z]{5}\d{4}[A-Z][A-Z0-9]Z[A-Z0-9]\b", re.IGNORECASE), "[GSTIN]"),
    (re.compile(r"[\w.+-]+@[\w-]+\.[\w.]+"), "[EMAIL]"),
    (re.compile(r"(?<!\d)(?:\+91[\s-]?)?[6-9]\d{9}(?!\d)"), "[PHONE]"),
    (re.compile(r"\b[A-Z]{4}0[A-Z0-9]{6}\b", re.IGNORECASE), "[IFSC]"),
    (re.compile(r"(?<!\d)\d{9,18}(?!\d)"), "[ACCOUNT_NO]"),
]


def scrub_identifiers(text: str) -> str:
    """Remove common Indian identifiers from free text."""
    if not text:
        return text
    for pattern, token in PATTERNS:
        text = pattern.sub(token, text)
    return text


class PartyMasker:
    """Consistent, reversible pseudonymisation of party names (Party-001, Party-002 ...)."""

    def __init__(self):
        self.forward: dict[str, str] = {}
        self.reverse: dict[str, str] = {}

    def mask(self, name: str) -> str:
        name = (name or "").strip()
        if not name:
            return ""
        key = name.lower()
        if key not in self.forward:
            token = f"Party-{len(self.forward) + 1:03d}"
            self.forward[key] = token
            self.reverse[token] = name
        return self.forward[key]

    def mask_text(self, text: str) -> str:
        """Replace any known party name occurring inside free text, then scrub identifiers."""
        if not text:
            return text
        for key in sorted(self.forward, key=len, reverse=True):
            text = re.sub(re.escape(key), self.forward[key], text, flags=re.IGNORECASE)
        return scrub_identifiers(text)

    def unmask_text(self, text: str) -> str:
        """Local re-identification of tokens in AI output (never sent anywhere)."""
        if not text:
            return text
        return re.sub(r"Party-\d{3}", lambda m: self.reverse.get(m.group(0), m.group(0)), text)


def build_ai_payload(findings: pd.DataFrame, summary: dict, period: tuple, include_narrations: bool = False,
                     max_findings: int = 40) -> tuple[dict, PartyMasker]:
    """Return the minimum structured data needed for interpretation, plus the masker for re-identification."""
    masker = PartyMasker()
    for name in findings["party"].dropna().unique():
        masker.mask(name)

    top = findings.head(max_findings)  # register is already sorted by risk, then amount
    items = []
    for _, f in top.iterrows():
        item = {
            "finding_id": f["finding_id"],
            "category": f["category_label"],
            "risk": f["risk"],
            "amount_inr": round(float(f["amount"]), 2),
            "date": f["date"].strftime("%Y-%m-%d"),
            "ledger": masker.mask_text(f["ledger"]),
            "party": masker.mask(f["party"]) or "(not recorded)",
            "flags_on_same_transaction": int(f["exceptions_on_txn"]),
            "rule_reason": masker.mask_text(f["reason"]),
        }
        if include_narrations:
            item["narration"] = masker.mask_text(f["narration"]) or "(blank)"
        items.append(item)

    payload = {
        "period": {"from": str(period[0]), "to": str(period[1])},
        "computed_metrics": {
            "total_transactions": summary["total_transactions"],
            "total_transaction_value_inr": round(summary["total_value"], 2),
            "unique_transactions_flagged": summary["flagged_transactions"],
            "total_exceptions": summary["total_exceptions"],
            "high_risk_exceptions": summary["high_risk_exceptions"],
            "medium_risk_exceptions": summary["medium_risk_exceptions"],
            "low_risk_exceptions": summary["low_risk_exceptions"],
            "unique_financial_exposure_inr": round(summary["unique_exposure"], 2),
            "transactions_with_multiple_flags": summary["multi_exception_transactions"],
        },
        "exceptions_by_category": [
            {"category": c["category_label"], "findings": int(c["findings"]), "gross_amount_inr": round(c["amount"], 2)}
            for c in summary["by_category"]
        ],
        "findings_sample_note": f"Top {len(items)} of {len(findings)} findings, ordered by risk then amount.",
        "findings": items,
        "narrations_included": include_narrations,
    }
    return payload, masker
