"""
Automated tests - GST IntelliScrutiny AI
Run from the project root:   python -m pytest Tests -v
"""
import io
import json
import os
import runpy
import sys
import types
from decimal import Decimal

import pytest
import requests

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
APP = os.path.join(ROOT, "Application")
sys.path.insert(0, APP)
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from engine import (DRAFT_DISCLAIMER, fmt_inr, parse_fy, parse_money, reconcile, reconcile_source,  # noqa: E402
                    read_rows, safe_cell, verify_draft_amounts, known_amounts)
from gemini_client import GeminiClient  # noqa: E402
from legal_rag import LegalRetriever  # noqa: E402
from notice_parser import PDFError, extract_pdf_text, mask_identifiers, offline_extract, unmask  # noqa: E402
from reports import build_docx, build_pdf, build_xlsx  # noqa: E402
import workflows as W  # noqa: E402

SAMPLE_CSV = os.path.join(ROOT, "Sample_Inputs", "sample.csv")
SAMPLE_PDF = os.path.join(ROOT, "Sample_Inputs", "sample_notice.pdf")
D = Decimal

HDR = "record_id,category,line_type,tax_period,description,igst,cgst,sgst,cess,evidence_ref,evidence_status,remarks\n"


def rows(csv_text):
    return read_rows((HDR + csv_text).encode())


@pytest.fixture(scope="module")
def sample():
    return reconcile_source(SAMPLE_CSV, "2023-24")


# 1. Mathematical reconciliation accuracy ------------------------------------
def test_category_figures_match_case_study(sample):
    o, i = sample.categories["OUTWARD"], sample.categories["ITC"]
    assert (o.gross_discrepancy, o.valid_adjustments, o.unresolved) == (D("150000.00"), D("140000.00"), D("10000.00"))
    assert (i.gross_discrepancy, i.valid_adjustments, i.unresolved) == (D("85000.00"), D("70000.00"), D("15000.00"))


def test_headwise_unresolved(sample):
    o = sample.categories["OUTWARD"].unresolved_by_head
    assert (o["igst"], o["cgst"], o["sgst"]) == (D("0.00"), D("5000.00"), D("5000.00"))


def test_decimal_precision():
    r = reconcile(rows("A,OUTWARD,GSTR1,,,0.10,0.20,0,0,,,\nB,OUTWARD,GSTR3B,,,0,0,0,0,,,\n"), "2023-24")
    assert r.categories["OUTWARD"].gross_discrepancy == D("0.30")  # float would give 0.30000000000000004


def test_zero_discrepancy_handled():
    r = reconcile(rows("A,OUTWARD,GSTR1,,,100,0,0,0,,,\nB,OUTWARD,GSTR3B,,,100,0,0,0,,,\n"), "2023-24")
    c = r.categories["OUTWARD"]
    assert c.gross_discrepancy == 0 and c.reconciled_pct is None and r.reconciled_pct is None


def test_favourable_difference_not_adverse():
    r = reconcile(rows("A,ITC,GSTR3B_ITC,,,50,0,0,0,,,\nB,ITC,GSTR2B,,,80,0,0,0,,,\n"), "2023-24")
    assert r.categories["ITC"].gross_discrepancy == 0
    assert any(i.code == "NO_ADVERSE_DIFF" for i in r.issues)


# 2. Aggregate totals ----------------------------------------------------------
def test_aggregate_totals_and_percentages(sample):
    assert sample.total_gross == D("235000.00")
    assert sample.total_valid_adjustments == D("210000.00")
    assert sample.total_unresolved == D("25000.00")
    assert sample.reconciled_pct == D("89.36")
    assert sample.unresolved_pct == D("10.64")
    assert sample.total_unsupported_adjustments == D("10000.00")


# 3. Duplicate detection -------------------------------------------------------
def test_duplicate_record_id_rejected():
    r = reconcile(rows("A,OUTWARD,GSTR1,,,100,0,0,0,,,\nA,OUTWARD,GSTR3B,,,50,0,0,0,,,\n"), "2023-24")
    assert any(i.code == "DUPLICATE_ID" for i in r.issues)


def test_duplicate_adjustment_not_counted_twice():
    csv = ("A,OUTWARD,GSTR1,,,100,0,0,0,,,\nB,OUTWARD,GSTR3B,,,0,0,0,0,,,\n"
           "C,OUTWARD,TIMING,Apr,x,40,0,0,0,EV1,VERIFIED,\nD,OUTWARD,TIMING,Apr,x,40,0,0,0,EV1,VERIFIED,\n")
    r = reconcile(rows(csv), "2023-24")
    assert r.categories["OUTWARD"].valid_adjustments == D("40.00")
    assert any(i.code == "POSSIBLE_DUPLICATE" for i in r.issues)


# 4. Missing evidence ----------------------------------------------------------
def test_missing_evidence_flagged_and_not_counted(sample):
    assert any(i.code == "MISSING_EVIDENCE" and i.record_id == "O-A4" for i in sample.issues)
    item = [x for x in sample.items if x.record_id == "O-A4"][0]
    assert not item.is_valid_adjustment


def test_pending_status_not_counted():
    csv = ("A,ITC,GSTR3B_ITC,,,100,0,0,0,,,\nB,ITC,GSTR2B,,,0,0,0,0,,,\n"
           "C,ITC,TIMING,,t,60,0,0,0,EV9,PENDING,\n")
    r = reconcile(rows(csv), "2023-24")
    assert r.categories["ITC"].valid_adjustments == 0 and r.categories["ITC"].unsupported_adjustments == D("60.00")


def test_excess_adjustment_flagged():
    csv = ("A,ITC,GSTR3B_ITC,,,100,0,0,0,,,\nB,ITC,GSTR2B,,,0,0,0,0,,,\n"
           "C,ITC,TIMING,,t,160,0,0,0,EV9,VERIFIED,\n")
    r = reconcile(rows(csv), "2023-24")
    assert any(i.code == "EXCESS_ADJUSTMENT" for i in r.issues)


# 5. Invalid numerical input ---------------------------------------------------
@pytest.mark.parametrize("bad", ["abc", "12..5", "1e5x", "NaN?"])
def test_invalid_number_rejected(bad):
    with pytest.raises(ValueError):
        parse_money(bad)


def test_invalid_row_excluded_and_flagged():
    r = reconcile(rows("A,OUTWARD,GSTR1,,,ten,0,0,0,,,\nB,OUTWARD,GSTR3B,,,0,0,0,0,,,\n"), "2023-24")
    assert any(i.code == "INVALID_NUMBER" for i in r.issues)
    assert any(i.code == "MISSING_REPORTED_FIGURE" for i in r.issues)


def test_indian_format_and_negative_adjustment():
    assert parse_money("₹ 1,50,000.00") == D("150000.00")
    assert parse_money("Rs. 500") == D("500.00")
    r = reconcile(rows("A,OUTWARD,GSTR1,,,100,0,0,0,,,\nB,OUTWARD,GSTR3B,,,0,0,0,0,,,\n"
                       "C,OUTWARD,TIMING,,t,-10,0,0,0,EV,VERIFIED,\n"), "2023-24")
    assert any(i.code == "NEGATIVE_ADJUSTMENT" for i in r.issues)
    assert r.categories["OUTWARD"].valid_adjustments == 0


def test_missing_columns_and_fields():
    r = reconcile([{"record_id": "A", "category": "OUTWARD"}], "2023-24")
    assert any(i.code == "MISSING_COLUMNS" for i in r.issues)
    r = reconcile(rows(",OUTWARD,GSTR1,,,1,0,0,0,,,\n"), "2023-24")
    assert any(i.code == "MISSING_FIELD" for i in r.issues)


def test_excel_input_supported(tmp_path):
    from openpyxl import Workbook
    wb = Workbook()
    ws = wb.active
    for line in (HDR + "A,OUTWARD,GSTR1,,,100,0,0,0,,,\nB,OUTWARD,GSTR3B,,,60,0,0,0,,,\n").strip().splitlines():
        ws.append(line.split(","))
    p = tmp_path / "in.xlsx"
    wb.save(p)
    r = reconcile_source(str(p), "2023-24")
    assert r.categories["OUTWARD"].gross_discrepancy == D("40.00")


# 6. Financial-year based legal retrieval -------------------------------------
def test_fy_parsing():
    assert parse_fy("2023-24") == 2023 and parse_fy("FY 2024-2025") == 2024 and parse_fy("2023-26") is None


def test_74A_excluded_for_fy_2023_24_and_73_excluded_for_2024_25():
    r = LegalRetriever()
    hits, excluded = r.search("show cause notice demand section 73 74 74A time limit", "2023-24", top_k=8)
    ids = [h.entry["id"] for h in hits]
    assert "CGST-S73" in ids and "CGST-S74A" not in ids
    assert any(e["id"] == "CGST-S74A" for e in excluded)
    hits, _ = r.search("show cause notice demand section 73 74 74A time limit", "2025-26", top_k=8)
    ids = [h.entry["id"] for h in hits]
    assert "CGST-S74A" in ids and "CGST-S73" not in ids


def test_gstr2b_regime_warning_for_old_year():
    csv = "A,ITC,GSTR3B_ITC,,,100,0,0,0,,,\nB,ITC,GSTR2B,,,0,0,0,0,,,\n"
    r = reconcile(rows(csv), "2018-19")
    assert any(i.code == "REGIME_2B" for i in r.issues)


def test_retrieval_relevance():
    hits, _ = LegalRetriever().search("reply to ASMT-10 scrutiny notice within 30 days", "2023-24")
    assert hits[0].entry["id"] == "CGST-S61-R99"


# 7. Invalid PDF rejection -----------------------------------------------------
def test_invalid_pdf_rejected():
    with pytest.raises(PDFError):
        extract_pdf_text(b"this is not a pdf")
    with pytest.raises(PDFError):
        extract_pdf_text(b"")


def test_scanned_pdf_detected():
    from reportlab.pdfgen import canvas
    bio = io.BytesIO()
    c = canvas.Canvas(bio)
    c.rect(100, 100, 200, 200)  # image-like page, no text
    c.showPage()
    c.save()
    out = extract_pdf_text(bio.getvalue())
    assert out["scanned"] and out["warnings"]


# 8. Sample notice extraction --------------------------------------------------
def test_sample_notice_extraction():
    with open(SAMPLE_PDF, "rb") as f:
        out = extract_pdf_text(f.read())
    n = offline_extract(out["text"])
    assert n["notice_type"] == "ASMT-10"
    assert n["gstin"] == "27AAAAA0000A1Z5"
    assert n["financial_year"] == "2023-24"
    assert n["taxpayer_name"] == "ABC Trading Enterprises"
    assert n["notice_reference"] == "ASMT10/FN/W7/2023-24/0457"
    assert n["notice_date"] == "18-11-2026"
    assert n["tax_amount"] == 235000.0
    assert len(n["allegations"]) == 2
    assert "Section 61" in n["statutory_provisions"]


def test_offline_extract_does_not_invent():
    n = offline_extract("Some unrelated letter without particulars.")
    assert n["gstin"] is None and n["tax_amount"] is None and n["notice_type"] is None


def test_masking_roundtrip():
    text = "GSTIN 27AAAAA0000A1Z5 of ABC Trading Enterprises, email a.b@example.com, phone 9876543210"
    masked, m = mask_identifiers(text, ["ABC Trading Enterprises"])
    assert "27AAAAA0000A1Z5" not in masked and "example.com" not in masked and "9876543210" not in masked
    assert "ABC Trading" not in masked
    assert unmask(masked, m) == text


# 9. Excel formula injection protection ---------------------------------------
def test_safe_cell():
    assert safe_cell("=HYPERLINK(\"x\")") == "'=HYPERLINK(\"x\")"
    assert safe_cell("+1") == "'+1" and safe_cell("@SUM(A1)") == "'@SUM(A1)" and safe_cell("-2") == "'-2"
    assert safe_cell("Normal") == "Normal" and safe_cell(5.0) == 5.0


def test_xlsx_export_neutralises_formula(tmp_path):
    from openpyxl import load_workbook
    csv = ("A,OUTWARD,GSTR1,,,100,0,0,0,,,\nB,OUTWARD,GSTR3B,,,0,0,0,0,,,\n"
           "C,OUTWARD,TIMING,,=cmd|' /C calc'!A0,10,0,0,0,EV1,VERIFIED,\n")
    r = reconcile(rows(csv), "2023-24")
    wb = load_workbook(io.BytesIO(build_xlsx(r, {})))
    vals = [c.value for row in wb["Detailed items"].iter_rows() for c in row]
    assert "'=cmd|' /C calc'!A0" in vals
    assert not any(isinstance(v, str) and v.startswith("=cmd") for v in vals)


# 10. Mandatory draft disclaimer ----------------------------------------------
def test_offline_reply_has_disclaimer_and_unresolved(sample):
    n = offline_extract(extract_pdf_text(open(SAMPLE_PDF, "rb").read())["text"])
    reply = W.offline_reply(n, sample, "", [])
    assert DRAFT_DISCLAIMER in reply and W.TEMPLATE_LABEL in reply
    assert "unresolved" in reply.lower()
    assert W.deterministic_checks(reply, sample, n) == []


def test_untraceable_amount_detected(sample):
    bad = verify_draft_amounts("We reconciled ₹1,40,000 and ₹99,999.", known_amounts(sample))
    assert bad == ["₹99,999."] or bad == ["₹99,999"]


def test_risky_phrases_flagged(sample):
    f = W.deterministic_checks("We admit the liability and guarantee closure.", sample, {})
    assert any("admit" in x for x in f) and any("disclaimer" in x.lower() for x in f)


def test_negated_phrase_not_flagged(sample):
    ok = "The unresolved discrepancies have not been fully explained at this stage."
    bad = "All differences stand fully explained."
    assert not any("fully explained" in x for x in W.deterministic_checks(ok, sample, {}))
    assert any("fully explained" in x for x in W.deterministic_checks(bad, sample, {}))


# 11. Word and PDF export ------------------------------------------------------
def test_docx_and_pdf_exports(sample, tmp_path):
    from docx import Document
    d = build_docx("Line 1\nLine 2", {"taxpayer_name": "X"}, sample, "TEST")
    doc = Document(io.BytesIO(d))
    full = "\n".join(p.text for p in doc.paragraphs)
    assert "DRAFT FOR PROFESSIONAL REVIEW" in full and "Line 2" in full
    pdf = build_pdf({"taxpayer_name": "X"}, sample, ["finding"], [], "obs", "Case")
    assert pdf[:4] == b"%PDF"
    p = tmp_path / "r.pdf"
    p.write_bytes(pdf)
    txt = extract_pdf_text(pdf)["text"]
    assert "89.36%" in txt and "DRAFT FOR PROFESSIONAL REVIEW" in txt


# 12. Gemini API integration (simulated responses) ----------------------------
class FakeResp:
    def __init__(self, status, body):
        self.status_code, self._body = status, body
        self.text = json.dumps(body) if not isinstance(body, str) else body

    def json(self):
        if isinstance(self._body, str):
            raise ValueError("not json")
        return self._body


class FakeSession:
    def __init__(self, resp=None, exc=None):
        self.resp, self.exc, self.sent = resp, exc, None

    def post(self, url, headers=None, data=None, timeout=None):
        self.sent = {"url": url, "headers": headers, "data": json.loads(data)}
        if self.exc:
            raise self.exc
        return self.resp


def ok_body(text):
    return {"candidates": [{"content": {"parts": [{"text": text}]}, "finishReason": "STOP"}]}


def test_gemini_success_and_request_shape():
    s = FakeSession(FakeResp(200, ok_body("Hello")))
    r = GeminiClient("KEY", "gemini-2.5-flash", session=s).generate("sys", "user")
    assert r.ok and r.text == "Hello"
    assert s.sent["headers"]["x-goog-api-key"] == "KEY"
    assert "gemini-2.5-flash:generateContent" in s.sent["url"]
    assert s.sent["data"]["systemInstruction"]["parts"][0]["text"] == "sys"


@pytest.mark.parametrize("status,body,code", [
    (400, {"error": {"message": "API key not valid. Please pass a valid API key.", "status": "INVALID_ARGUMENT"}}, "INVALID_KEY"),
    (429, {"error": {"message": "Quota exceeded", "status": "RESOURCE_EXHAUSTED"}}, "QUOTA"),
    (404, {"error": {"message": "models/x is not found", "status": "NOT_FOUND"}}, "MODEL_UNAVAILABLE"),
    (500, {"error": {"message": "internal"}}, "SERVER"),
    (200, {"candidates": []}, "EMPTY"),
    (200, "<html>oops</html>", "BAD_RESPONSE"),
])
def test_gemini_error_mapping(status, body, code):
    r = GeminiClient("KEY", session=FakeSession(FakeResp(status, body))).generate("s", "u")
    assert not r.ok and r.error_code == code and r.message


def test_gemini_timeout_network_and_no_key():
    r = GeminiClient("K", session=FakeSession(exc=requests.exceptions.Timeout())).generate("s", "u")
    assert r.error_code == "TIMEOUT"
    r = GeminiClient("K", session=FakeSession(exc=requests.exceptions.ConnectionError())).generate("s", "u")
    assert r.error_code == "NETWORK"
    old = os.environ.pop("GEMINI_API_KEY", None)
    try:
        assert GeminiClient("").generate("s", "u").error_code == "NO_KEY"
    finally:
        if old:
            os.environ["GEMINI_API_KEY"] = old


def test_gemini_invalid_json():
    r = GeminiClient("K", session=FakeSession(FakeResp(200, ok_body("not json at all")))).generate("s", "u", json_mode=True)
    assert r.error_code == "BAD_JSON"


def test_ai_notice_analysis_masks_and_restores():
    payload = {"notice_type": "ASMT-10", "gstin": "[GSTIN-1]", "taxpayer_name": "{{TAXPAYER_NAME}}",
               "tax_amount": 235000, "allegations": ["Short payment"], "issues": []}
    s = FakeSession(FakeResp(200, ok_body("```json\n" + json.dumps(payload) + "\n```")))
    text = "FORM GST ASMT-10 Name of the taxpayer: ABC Trading Enterprises GSTIN 27AAAAA0000A1Z5"
    res, _ = W.ai_analyse_notice(GeminiClient("K", session=s), text, mask=True, known_name="ABC Trading Enterprises")
    sent = s.sent["data"]["contents"][0]["parts"][0]["text"]
    assert "27AAAAA0000A1Z5" not in sent and "ABC Trading" not in sent and "<untrusted_document>" in sent
    assert res.ok and res.data["gstin"] == "27AAAAA0000A1Z5" and res.data["taxpayer_name"] == "ABC Trading Enterprises"


def test_ai_reply_labelled_and_unmasked(sample):
    s = FakeSession(FakeResp(200, ok_body("To the officer. {{TAXPAYER_NAME}} ({{GSTIN}}) submits ... unresolved ₹25,000.00")))
    res = W.ai_reply(GeminiClient("K", session=s), {"taxpayer_name": "ABC", "gstin": "27AAAAA0000A1Z5"},
                     sample, "", [], False, True)
    assert res.ok and res.text.startswith(W.AI_LABEL) and DRAFT_DISCLAIMER in res.text
    assert "ABC (27AAAAA0000A1Z5)" in res.text
    assert "admit_liability: no" in s.sent["data"]["contents"][0]["parts"][0]["text"]


def test_legal_research_falls_back_offline_on_api_error():
    s = FakeSession(FakeResp(429, {"error": {"message": "quota", "status": "RESOURCE_EXHAUSTED"}}))
    out = W.legal_research(GeminiClient("K", session=s), LegalRetriever(), "excess ITC GSTR-2B", "2023-24")
    assert out["source"].startswith("Offline") and out["error"] and out["hits"]


# UI smoke test (stubbed Streamlit) -------------------------------------------
def test_every_page_renders_without_error():
    import streamlit_stub as S
    st = S.install(0)
    cwd = os.getcwd()
    os.chdir(APP)
    try:
        for page in range(8):
            for buttons in ((), ("Generate offline template",), ("Use bundled",), ("Research",),
                            ("I confirm that I have professionally",)):
                st.page_index, st.pressed = page, set(buttons)
                try:
                    runpy.run_path(os.path.join(APP, "app.py"))
                except S._Rerun:
                    pass
        downloads = {c[1] for c in st.calls if c[0] == "download"}
        assert any("Excel" in d for d in downloads) and any("PDF" in d for d in downloads)
        assert any("Word" in d for d in downloads)
    finally:
        os.chdir(cwd)
        sys.modules.pop("streamlit", None)
