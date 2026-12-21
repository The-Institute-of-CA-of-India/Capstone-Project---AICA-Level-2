"""
Automated tests for NyayaSim's Python logic (no API key or internet needed).
Run from the project folder:   python -m pytest -q tests
"""
import io
import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import pytest
from docx import Document

import ai_engine as ai
import demo_case as dc
import document_processor as dp
import hearing_engine as he
import report_generator as rg


@pytest.fixture(scope="module")
def pages():
    out = []
    for name, cat, data in dc.demo_documents():
        p, warnings = dp.extract_file(data, name, cat)
        assert not warnings
        out += p
    return out


class FakeClient:
    """Stands in for GeminiClient: returns a prepared JSON reply and records the prompt."""
    def __init__(self, reply):
        self.reply, self.calls, self.prompts = reply, 0, []

    def generate_json(self, prompt, system="", temperature=0.6, max_tokens=4096):
        self.calls += 1
        self.prompts.append(prompt)
        if isinstance(self.reply, Exception):
            raise self.reply
        return dict(self.reply)


# ---------------------------------------------------------------- documents
def test_pdf_extraction_keeps_page_references(pages):
    book = [p for p in pages if p["doc"] == "10_Paper_Book.pdf"]
    assert len(book) == 12
    assert "SALARY CERTIFICATE" in book[9]["text"]          # page 10
    assert dp.tag(book[11]) == "[DOCUMENT: 10_Paper_Book.pdf | PDF PAGE: 12]"


def test_scanned_pdf_warning():
    import pymupdf
    doc = pymupdf.open()
    doc.new_page()
    p, w = dp.extract_file(doc.tobytes(), "scan.pdf", "Other")
    assert p and "scanned" in w[0].lower()


def test_keyword_search(pages):
    hits = dp.search_pages(pages, "Lata fixed deposit affidavit")
    assert hits[0][0]["doc"] == "10_Paper_Book.pdf" and hits[0][0]["page"] == 12


# ---------------------------------------------------------------- contradictions
@pytest.mark.parametrize("text", [
    "The entire amount of Rs. 25 lakh was received in a single banking transaction.",
    "My client received the loan in one remittance.",
    "The uncle transferred Rs. 25,00,000 on 10th August 2021.",
    "It was a lump sum transfer from Dubai.",
])
def test_detects_single_remittance_claim(text, pages):
    res = he.check_submission(text, dc.DEMO_FACT_RULES, pages)
    assert [c["rule_id"] for c in res["contradictions"]] == ["remittance_count"]
    first = res["contradictions"][0]["evidence"][0]
    assert first == {"document": "05_Bank_Statement.pdf", "page": 1, "category": "Bank statement"}


@pytest.mark.parametrize("text", [
    "The loan was received in two tranches of Rs. 15 lakh and Rs. 10 lakh.",
    "Rs. 15,00,000 came on 10.08.2021 and Rs. 10,00,000 on 18.08.2021.",
    "It was not received in a single transaction.",
])
def test_accepts_correct_statement(text, pages):
    res = he.check_submission(text, dc.DEMO_FACT_RULES, pages)
    assert not res["contradictions"]


def test_nre_vs_nro(pages):
    res = he.check_submission("The funds came from his NRE account.", dc.DEMO_FACT_RULES, pages)
    assert res["contradictions"][0]["rule_id"] == "lender_account_type"


def test_unverified_amount(pages):
    res = he.check_submission("The lender earned Rs. 48,00,000 a year.", dc.DEMO_FACT_RULES, pages)
    assert res["unverified_amounts"] == ["Rs. 48,00,000"]


# ---------------------------------------------------------------- guards
def test_citation_guard_flags_unknown_authority(pages):
    flagged = he.unsupported_citations("As held in CIT v. Imaginary Traders (2010) 999 ITR 1, the loan is genuine.", pages)
    assert flagged


def test_reference_guard_removes_invented_pages(pages):
    good, bad = he.validate_references([{"document": "10_Paper_Book.pdf", "page": 6},
                                        {"document": "10_Paper_Book.pdf", "page": 99},
                                        {"document": "Imaginary.pdf", "page": 1}], pages)
    assert good == [{"document": "10_Paper_Book.pdf", "page": 6}] and len(bad) == 2


def test_parse_json_variants():
    assert ai.parse_json('```json\n{"a": 1}\n```') == {"a": 1}
    assert ai.parse_json('Sure! {"a": 2} hope this helps') == {"a": 2}
    assert ai.parse_json("not json") is None


# ---------------------------------------------------------------- hearing flow with a fake AI
def _hearing(pages):
    h = he.new_hearing("Professional", "Quick")
    he.open_hearing(h, dict(dc.DEMO_CASE_DETAILS), dc.offline_brief())
    return h


def test_live_turn_contradiction_forces_accountant_member_and_guards(pages):
    h = _hearing(pages)
    reply = {"speaker": "Judicial Member", "response": "Please reconcile. See CIT v. Imaginary Traders (2010) 999 ITR 1.",
             "hearing_stage": "Evidence examination",
             "source_references": [{"document": "05_Bank_Statement.pdf", "page": 1}, {"document": "05_Bank_Statement.pdf", "page": 7}],
             "pending_question": "Reconcile"}
    client = FakeClient(reply)
    res = he.process_action(h, dc.DEMO_CASE_DETAILS, dc.offline_brief(), pages, dc.DEMO_FACT_RULES, "submit",
                            "The whole Rs. 25 lakh came in a single transaction.", client=client)
    assert res["ok"] and client.calls == 1
    last = h["transcript"][-1]
    assert last["speaker"] == "Accountant Member"                     # forced by the fact checker
    assert last["refs"] == [{"document": "05_Bank_Statement.pdf", "page": 1}]   # page 7 removed
    assert any("not found" in w for w in last["warnings"])             # citation flagged
    assert "CONTRADICTION" in client.prompts[0] and "05_Bank_Statement.pdf page 1" in client.prompts[0]
    # correction is recorded
    client.reply = {"speaker": "Accountant Member", "response": "Correction noted.", "correction_acknowledged": True}
    he.process_action(h, dc.DEMO_CASE_DETAILS, dc.offline_brief(), pages, dc.DEMO_FACT_RULES, "submit",
                      "I correct myself: there were two credits of Rs. 15 lakh and Rs. 10 lakh.", client=client)
    c = h["contradictions"][0]
    assert c["status"] == "corrected" and c["acknowledged"]


def test_ai_failure_rolls_back_and_no_duplicates(pages):
    h = _hearing(pages)
    before = len(h["transcript"])
    res = he.process_action(h, dc.DEMO_CASE_DETAILS, dc.offline_brief(), pages, dc.DEMO_FACT_RULES, "submit",
                            "Opening submission.", client=FakeClient(ai.AIError("quota")))
    assert not res["ok"] and len(h["transcript"]) == before and h["user_turns"] == 0


def test_turn_cap(pages):
    h = _hearing(pages)
    h["user_turns"] = he.LENGTHS["Quick"]["cap"]
    res = he.process_action(h, {}, {}, pages, [], "submit", "More", client=FakeClient({"response": "x"}))
    assert not res["ok"]


# ---------------------------------------------------------------- scoring
def test_scorecard_normalisation():
    raw = {"criteria": [{"name": n, "score": m, "applicable": True} for n, m in ai.CRITERIA]}
    raw["criteria"][3] = {"name": "Use of judicial precedents", "score": 0, "applicable": False}
    raw["criteria"][0]["score"] = 25  # above the maximum: must be clipped to 20
    card = ai.normalise_scorecard(raw)
    assert card["applicable_max"] == 85 and card["raw_score"] == 85 and card["overall"] == 100.0
    assert ai.grade_for(card["overall"]) == "Outstanding" and ai.grade_for(49.9) == "Requires Improvement"


def test_indian_number_format():
    assert he.format_inr(2500000) == "25,00,000" and rg.format_inr(123456789) == "12,34,56,789"


# ---------------------------------------------------------------- reports
def test_word_reports_open_and_carry_disclaimer(pages):
    h = _hearing(pages)
    order = dc.offline_order(h, dc.DEMO_CASE_DETAILS, dc.offline_brief())
    data = rg.order_docx(order, dc.DEMO_CASE_DETAILS)
    doc = Document(io.BytesIO(data))
    header = doc.sections[0].header.paragraphs[0].text
    assert "NOT AN AUTHENTIC ITAT ORDER" in header
    assert doc.styles["Normal"].font.name == "Bookman Old Style"
    card = ai.normalise_scorecard(dc.offline_scorecard(h))
    Document(io.BytesIO(rg.scorecard_docx(card, dc.DEMO_CASE_DETAILS, h)))
    Document(io.BytesIO(rg.pressure_docx(dc.offline_pressure(), dc.DEMO_CASE_DETAILS)))
    Document(io.BytesIO(rg.transcript_docx(h, dc.DEMO_CASE_DETAILS)))


def test_private_guide_not_in_ai_context(pages):
    """The private demonstration guide must never be part of the material sent to the AI."""
    assert all("DEMO_GUIDE" not in p["doc"].upper() for p in pages)
    assert not any(os.path.basename(f).upper().startswith("DEMO_GUIDE") for f in os.listdir(dc.DEMO_DIR))


# ---------------------------------------------------------------- save / resume
def test_save_and_restore_round_trip_without_api_key(pages):
    h = _hearing(pages)
    he.process_action(h, dc.DEMO_CASE_DETAILS, dc.offline_brief(), pages, dc.DEMO_FACT_RULES, "submit",
                      "My key is TEST-KEY-123456789-FAKE and the loan came in one remittance.",
                      offline_fn=dc.offline_turn)
    state = {"is_demo": True, "case": dc.DEMO_CASE_DETAILS, "brief": dc.offline_brief(), "brief_approved": True,
             "fact_rules": dc.DEMO_FACT_RULES, "pages": pages, "hearing": h, "order": None, "scorecard": None,
             "pressure": None}
    raw = he.export_session(state, api_key="TEST-KEY-123456789-FAKE")
    assert b"TEST-KEY-123456789-FAKE" not in raw and b"api_key" not in raw
    data, err = he.validate_import(raw)
    assert err is None and len(data["hearing"]["transcript"]) == len(h["transcript"])
    assert data["hearing"]["contradictions"][0]["status"] == "open"
    assert he.validate_import(b"{}")[1] and he.validate_import(b"garbage")[1]


def test_outcome_mapping():
    assert ai.match_outcome("partly allowed") == "Appeal partly allowed"
    assert ai.match_outcome("Restored to the AO") == "Matter restored for further verification"
    assert ai.match_outcome("Appeal is dismissed") == "Appeal dismissed"


# ---------------------------------------------------------------- error messages and prose checks
@pytest.mark.parametrize("code,msg,expected", [
    (400, "API key not valid. Please pass a valid API key.", "rejected"),
    (403, "permission denied", "rejected"),
    (404, "models/gemini-x is not found for API version", "not available"),
    (429, "RESOURCE_EXHAUSTED quota", "quota"),
    (503, "overloaded", "temporarily unavailable"),
    (None, "getaddrinfo failed", "internet"),
])
def test_friendly_error_messages(code, msg, expected):
    exc = Exception(msg)
    exc.code = code
    assert expected in str(ai.GeminiClient._friendly(exc, "gemini-x")).lower()


def test_prose_page_check(pages):
    assert he.prose_page_check("Kindly see page 6 of the paper book.", pages) == []
    assert he.prose_page_check("As shown at page 14 of the paper book.", pages)
    assert he.prose_page_check("See 05_Bank_Statement.pdf, page 3.", pages)


def test_duplicate_submission_blocked(pages):
    h = _hearing(pages)
    args = (h, dc.DEMO_CASE_DETAILS, dc.offline_brief(), pages, dc.DEMO_FACT_RULES, "submit", "Same text.")
    assert he.process_action(*args, offline_fn=dc.offline_turn)["ok"]
    assert not he.process_action(*args, offline_fn=dc.offline_turn)["ok"]


def test_prompt_carries_hearing_memory(pages):
    """Each AI turn receives the earlier submissions, pending questions and the contradictions log."""
    h = _hearing(pages)
    client = FakeClient({"speaker": "Judicial Member", "response": "Noted.", "pending_question": "Explain Rule 29 delay"})
    for t in ["FIRST-POINT: identity is accepted by the CIT(A).", "It came as a lump sum.", "THIRD-POINT on salary."]:
        he.process_action(h, dc.DEMO_CASE_DETAILS, dc.offline_brief(), pages, dc.DEMO_FACT_RULES, "submit", t, client=client)
    last_prompt = client.prompts[-1]
    assert "FIRST-POINT" in last_prompt and "lump sum" in last_prompt
    assert "Explain Rule 29 delay" in last_prompt and "Contradictions log" in last_prompt
