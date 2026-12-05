"""Test fixtures: a fake Claude client and a recording saver, so tests run offline."""

from __future__ import annotations

import sys
from pathlib import Path
from types import SimpleNamespace

import pytest
from fastapi.testclient import TestClient

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from app import main  # noqa: E402
from app.config import get_settings  # noqa: E402
from app.schemas import ClauseList, Comparison, IncidentExtraction  # noqa: E402
from app.storage import SaveResult  # noqa: E402

SAMPLES = ROOT.parents[1] / "samples"
BASE = SAMPLES / "property_policy_2025-26.pdf"
PRIOR = SAMPLES / "property_policy_2024-25.pdf"
VARIANT = SAMPLES / "property_policy_2025-26_variant.pdf"


def item(clause: str, page: int, ref: str | None = None, **fields) -> dict:
    return {"source_clause": clause, "page": page, "clause_ref": ref, **fields}


def sample_extraction(variant: bool = False) -> dict:
    """What a faithful extraction of the sample wording looks like (quotes copied from the PDFs)."""
    ded = "40,00,00,000 (INR 40 crore)" if variant else "25,00,00,000 (INR 25 crore)"
    days = 14 if variant else 30
    return {
        "policy_number": item("Policy number. IG/PAR/2025-26/0101", 1, "1.1", value="IG/PAR/2025-26/0101"),
        "insured": None,
        "insurer": None,
        "sum_insured": item("Total sum insured INR 12,500 crore", 1, "1.7", amount_inr=125_000_000_000, text="INR 12,500 crore", basis=None),
        "period": item(
            "1 April 2025 to 31 March 2026, both days inclusive (Indian Standard Time)", 1, "1.5",
            start_date="2025-04-01", end_date="2026-03-31", text="1 April 2025 to 31 March 2026",
        ),
        "deductibles": [
            item(f"INR {ded} each and every loss, applying to all perils and to all items combined.", 1, "1.8",
                 applies_to="each and every loss, all perils", amount_inr=(40 if variant else 25) * 10_000_000, text=f"INR {ded}")
        ],
        "sub_limits": [
            item("Earthquake (fire and shock). INR 2,500 crore in the annual aggregate.", 2, "3.1",
                 name="Earthquake (fire and shock)", amount_inr=25_000_000_000, limit_text="INR 2,500 crore in the annual aggregate"),
        ],
        "exclusions": [
            item("Loss or damage caused by any act of terrorism.", 3, "4.3", title="Terrorism", summary="Terrorism is not covered."),
        ],
        "warranties": [],
        "conditions": [],
        "claim_notification_period": item(f"{days} days from the occurrence of the loss.", 1, "1.10", days=days, text=f"{days} days"),
    }


INCIDENT_EMAIL = {
    "subject": "Incident report: fire at Suvarnarekha terminal, policy IG/OFF/2025-26/0001",
    "body": (
        "Dear Risk Team,\n\n"
        "A fire broke out in the pump house at the Suvarnarekha onshore receiving terminal, Gujarat coast, at about 02:30 on 10 March 2026. "
        "It started in a motor control panel, probably from an electrical short circuit. "
        "The terminal fire team put it out by 05:00. No one was hurt.\n\n"
        "Two crude transfer pumps, the control panel and cabling in the pump house were damaged. "
        "Our first estimate of the loss is INR 6.5 crore.\n\n"
        "Photos and the fire brigade report will follow.\n\nRegards,\nTerminal Manager (synthetic)"
    ),
    "sender": "terminal.manager@example.com",
    "sent_at": "Wed, 11 Mar 2026 09:15:00 +0530",
    "message_id": "<incident-0001@example.com>",
}


def sample_incident() -> dict:
    """A faithful extraction of INCIDENT_EMAIL (quotes copied from it)."""
    return {
        "date_of_loss": {"value": "2026-03-10", "as_written": "about 02:30 on 10 March 2026",
                         "source_text": "at about 02:30 on 10 March 2026."},
        "location": {"value": "Pump house, Suvarnarekha onshore receiving terminal, Gujarat coast",
                     "source_text": "the pump house at the Suvarnarekha onshore receiving terminal, Gujarat coast"},
        "cause": {"value": "Fire",
                  "source_text": "It started in a motor control panel, probably from an electrical short circuit."},
        "description": {"value": "Fire in the terminal pump house, put out by the terminal fire team. Two crude transfer pumps, a control panel and cabling were damaged; no injuries.",
                        "source_text": "Two crude transfer pumps, the control panel and cabling in the pump house were damaged."},
        "estimated_loss": {"value": 65_000_000, "as_written": "INR 6.5 crore",
                           "source_text": "Our first estimate of the loss is INR 6.5 crore."},
        "policy_reference": {"value": "IG/OFF/2025-26/0001", "source_text": "policy IG/OFF/2025-26/0001"},
    }


def sample_comparison() -> dict:
    return {
        "changes": [
            {
                "field": "claim_notification_period", "old": "30 days", "new": "14 days", "direction": "narrower", "rating": "Medium",
                "reason": "Less time to notify a loss.",
                "old_source_clause": "30 days from the occurrence of the loss.", "old_page": 1,
                "new_source_clause": "14 days from the occurrence of the loss.", "new_page": 1,
            },
            {
                "field": "deductibles.all_perils", "old": "INR 25 crore", "new": "INR 40 crore", "direction": "narrower", "rating": "High",
                "reason": "The company bears INR 15 crore more of every loss.",
                "old_source_clause": "INR 25,00,00,000 (INR 25 crore) each and every loss", "old_page": 1,
                "new_source_clause": "INR 40,00,00,000 (INR 40 crore) each and every loss", "new_page": 3,  # wrong page on purpose
            },
        ]
    }


def to_clauses(grouped: dict) -> dict:
    """Turn a grouped extraction (response shape) into the flat list Claude returns."""
    out = []

    def clause(cat, item, name, text, **extra):
        base = {"detail": None, "amount_inr": None, "days": None, "start_date": None, "end_date": None}
        out.append({**base, **extra, "category": cat, "name": name, "text": text, "source_clause": item["source_clause"],
                    "page": item["page"], "clause_ref": item["clause_ref"] or ""})

    for cat in ("policy_number", "insured", "insurer"):
        if (it := grouped.get(cat)):
            clause(cat, it, cat, it["value"])
    if (it := grouped.get("sum_insured")):
        clause("sum_insured", it, "sum insured", it["text"], amount_inr=it["amount_inr"], detail=it["basis"])
    if (it := grouped.get("period")):
        clause("period", it, "period", it["text"], start_date=it["start_date"], end_date=it["end_date"])
    for it in grouped["deductibles"]:
        clause("deductible", it, it["applies_to"], it["text"], amount_inr=it["amount_inr"])
    for it in grouped["sub_limits"]:
        clause("sub_limit", it, it["name"], it["limit_text"], amount_inr=it["amount_inr"])
    for cat, key in (("exclusion", "exclusions"), ("warranty", "warranties"), ("condition", "conditions")):
        for it in grouped[key]:
            clause(cat, it, it["title"], it["summary"])
    if (it := grouped.get("claim_notification_period")):
        clause("claim_notification_period", it, "notification", it["text"], days=it["days"])
    return {"clauses": out}


class FakeStream:
    def __init__(self, message):
        self.message = message

    async def __aenter__(self):
        return self

    async def __aexit__(self, *exc):
        return False

    async def get_final_message(self):
        if isinstance(self.message, Exception):
            raise self.message
        return self.message


class FakeClaude:
    """Mimics client.beta.messages.stream(...). Records every call."""

    def __init__(self):
        self.calls: list[dict] = []
        self.extraction_override = None  # callable(user_text) -> dict
        self.incident_override = None  # callable(user_text) -> dict
        self.stop_reason = "end_turn"
        self.error: Exception | None = None
        self.beta = SimpleNamespace(messages=SimpleNamespace(stream=self._stream))

    def _stream(self, **kwargs):
        self.calls.append(kwargs)
        if self.error:
            return FakeStream(self.error)
        out = kwargs["output_format"]
        user = kwargs["messages"][0]["content"]
        if out is ClauseList:
            data = self.extraction_override(user) if self.extraction_override else sample_extraction("Option B" in user)
            parsed = ClauseList.model_validate(to_clauses(data))
        elif out is Comparison:
            parsed = Comparison.model_validate(sample_comparison())
        elif out is IncidentExtraction:
            data = self.incident_override(user) if self.incident_override else sample_incident()
            parsed = IncidentExtraction.model_validate(data)
        else:
            raise AssertionError(out)
        msg = SimpleNamespace(
            model=kwargs["model"],
            stop_reason=self.stop_reason,
            usage=SimpleNamespace(input_tokens=1000, output_tokens=500, cache_read_input_tokens=0),
            parsed_output=parsed if self.stop_reason == "end_turn" else None,
            _request_id="req_test",
        )
        return FakeStream(msg)


class RecordingSaver:
    def __init__(self):
        self.calls: list[tuple] = []

    def __call__(self, settings, analysis, policy_id):
        self.calls.append((analysis, policy_id))
        return SaveResult(True, analysis_id="00000000-0000-4000-8000-0000000000aa", policy_id=policy_id or "matched")


@pytest.fixture
def fake_claude():
    return FakeClaude()


@pytest.fixture
def recorder():
    return RecordingSaver()


@pytest.fixture
def client(fake_claude, recorder):
    main.app.dependency_overrides[main.claude_factory] = lambda: (lambda: fake_claude)
    main.app.dependency_overrides[main.saver] = lambda: recorder
    with TestClient(main.app) as c:
        yield c
    main.app.dependency_overrides.clear()


@pytest.fixture
def settings():
    return get_settings()
