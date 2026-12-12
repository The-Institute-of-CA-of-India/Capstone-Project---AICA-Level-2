"""Streamlit smoke test - drives app.py headlessly with streamlit.testing.v1.AppTest.

Covers: boot without exceptions, demo load, Tier 1 acceptance, zero confirmation, warning acknowledgement, flag
explanation, narrative confirmation, engine-level (simulated) approval in demonstration mode, re-verification of the
recorded approval, API-key scrubbing of the exported working paper and DEMONSTRATION banner on the exports.
No network call is made: the AI assistant is never enabled in this test.
"""
import io
import os
import sys

import pytest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

st_testing = pytest.importorskip("streamlit.testing.v1")
AppTest = st_testing.AppTest


def _run(at):
    at.run()
    assert not at.exception, [str(e.value)[:400] for e in at.exception]


@pytest.fixture(scope="module")
def approved_app():
    cwd = os.getcwd()
    os.chdir(ROOT)
    try:
        at = AppTest.from_file(os.path.join(ROOT, "app.py"), default_timeout=240)
        _run(at)
        [b for b in at.sidebar.button if "sample auditor" in b.label.lower()][0].click(); _run(at)
        [b for b in at.button if b.label.startswith("Accept all")][0].click(); _run(at)
        [b for b in at.button if "verified nil" in b.label][0].click(); _run(at)
        for b in [b for b in at.button if "reviewed these warnings" in b.label]:
            b.click(); _run(at)
        for t in [t for t in at.text_area if t.label.startswith("Explanation with evidence")]:
            t.set_value("Reviewed with the engagement partner: NIM compression is structural (WP E-2); management marks rest on documented board conduct (WP M-1 to M-6).")
        for b in [b for b in at.button if b.label.startswith("Record explanation")]:
            b.click()
        _run(at)
        [b for b in at.button if b.label.startswith("Confirm narrative")][0].click(); _run(at)
        [t for t in at.text_input if t.label.startswith("Approving partner")][0].set_value("CA Demo Partner")
        [t for t in at.text_input if t.label.startswith("Designation")][0].set_value("Partner, M.No. 000000 (fictional)")
        ab = [b for b in at.button if b.label.startswith("Approve and lock")]
        assert ab and not ab[0].disabled
        ab[0].click(); _run(at)
        yield at
    finally:
        os.chdir(cwd)


def test_app_boots_loads_demo_and_reaches_simulated_approval(approved_app):
    at = approved_app
    s = at.session_state["s"]
    assert s["stage"] == "approved"
    assert (s.get("approval") or {}).get("mode") == "demonstration"
    assert not at.error


def test_recorded_approval_survives_independent_reverification(approved_app):
    from engine.approval import approved_assessment, file_sha256
    from engine.scoring import load_framework
    s = approved_app.session_state["s"]
    FW = load_framework(os.path.join(ROOT, "config", "framework_camelsc_ucb_2005.json"))
    AA = approved_assessment(FW, s, file_sha256(os.path.join(ROOT, "config", "framework_camelsc_ucb_2005.json")),
                             file_sha256(os.path.join(ROOT, "config", "regulatory_tables.json")))
    assert AA["approved"], AA["approval_reason"]
    assert AA["composite"]["grade"] == "B" and round(AA["composite"]["weighted_average"], 2) == 68.96


def test_exported_working_paper_has_no_secrets_and_reports_carry_demo_banner(approved_app):
    import docx as _docx
    import openpyxl as _ox
    from engine.approval import approved_assessment, file_sha256
    from engine.export_excel import build_workbook
    from engine.report_docx import build_report
    from engine.scoring import load_framework
    from engine.session_store import to_json
    s = approved_app.session_state["s"]
    assert "sk-ant" not in to_json(s)
    FW = load_framework(os.path.join(ROOT, "config", "framework_camelsc_ucb_2005.json"))
    AA = approved_assessment(FW, s, file_sha256(os.path.join(ROOT, "config", "framework_camelsc_ucb_2005.json")),
                             file_sha256(os.path.join(ROOT, "config", "regulatory_tables.json")))
    assert AA["approved"], AA["approval_reason"]
    rep = build_report(s)                      # the builder re-assesses and re-verifies by itself
    text = "\n".join(p.text for p in _docx.Document(io.BytesIO(rep)).paragraphs)
    assert "DEMONSTRATION ONLY" in text and "Simulated approval" in text
    wb = _ox.load_workbook(io.BytesIO(build_workbook(s)))
    assert "DEMONSTRATION ONLY" in str(wb["Composite Rating"]["A4"].value)
    # a key injected into the session is scrubbed from the export, and - because settings are part of the snapshot -
    # the stored approval no longer re-verifies, so exports fall back to DRAFT
    import copy
    s2 = copy.deepcopy(s); s2["settings"]["api_key"] = "sk-ant-never-exported"
    assert "sk-ant" not in to_json(s2)
    assert not approved_assessment(FW, s2, file_sha256(os.path.join(ROOT, "config", "framework_camelsc_ucb_2005.json")),
                                   file_sha256(os.path.join(ROOT, "config", "regulatory_tables.json")))["approved"]
