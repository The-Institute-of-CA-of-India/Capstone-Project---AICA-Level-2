"""Drives the Streamlit screens like a user (Streamlit's AppTest): sign in, open every page, act on a document."""
import os
import sys
from pathlib import Path

import pytest
from streamlit.testing.v1 import AppTest

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
APP = str(ROOT / "app.py")


@pytest.fixture
def home(tmp_path, monkeypatch):
    monkeypatch.setenv("DOCFLOW_HOME", str(tmp_path / "data"))
    import streamlit as st
    st.cache_resource.clear()
    return tmp_path / "data"


def sign_in(username_label_part: str) -> AppTest:
    at = AppTest.from_file(APP, default_timeout=90).run()
    assert not at.exception, at.exception
    sel = at.selectbox[0]
    sel.select(next(o for o in sel.options if o.startswith(username_label_part))).run()
    next(b for b in at.button if b.label == "Sign in as this user").click().run()
    assert not at.exception, at.exception
    return at


def go(at: AppTest, page: str) -> AppTest:
    at.sidebar.radio[0].set_value(page).run()
    assert not at.exception, (page, at.exception)
    return at


def test_every_page_opens_for_every_kind_of_user(home):
    for who in ("Document Controller 1", "Civil Coordinator", "Civil Manager", "Stores Officer", "Accountant 1",
                "Finance Head", "General Manager", "Procurement Officer"):
        at = sign_in(who)
        pages = list(at.sidebar.radio[0].options)
        assert "My work" in pages
        for p in pages:
            go(at, p)


def test_login_refuses_wrong_password(home):
    at = AppTest.from_file(APP, default_timeout=60).run()
    at.text_input[0].set_value("dc1")
    at.text_input[1].set_value("wrong")
    at.button[0].click().run()
    assert any("Wrong username" in e.value for e in at.error)


def test_workflow_page_shows_amount_matrix(home):
    at = go(sign_in("Finance Head"), "Workflows")
    assert any("Approval matrix" in s.value for s in at.subheader)
    assert any("more than 1000" in m.value and "Division manager approval" in m.value for m in at.markdown)


def test_status_board_and_audit_trail(home):
    at = go(sign_in("Finance Head"), "Status board")
    assert any("Where documents are now" in s.value for s in at.subheader)
    at = go(at, "Audit trail")
    assert any("intact" in s.value for s in at.success)


def test_act_on_a_document_through_the_screen(home):
    """DC verifies a 320 OMR invoice on screen: it skips the division tiers and lands with Accounts."""
    import streamlit as st
    from docflow import demo, documents, engine
    from docflow.config import Config
    from docflow.db import Ctx
    at = sign_in("Document Controller 1")           # creates the sample data in `home`
    c = Ctx(Config.load(str(home)))
    from docflow import auth
    dc = auth.get_user_by_name(c, "dc1")
    did = documents.register(c, dc, doc_type="invoice", supplier="UI Test Trading", file_name="s.pdf",
                             file_bytes=demo.make_pdf("INV UI-1"), checks_ok=["Proper tax invoice", "PO number is mentioned",
                             "Delivery order (DO) is attached"], division="civil", po_number="PO-UI", invoice_number="UI-1",
                             doc_date="2026-11-20", amount="320.000",
                             extra_files=[("grn", "g.pdf", demo.make_pdf("GRN", total="320.000"))])
    c.x("UPDATE documents SET grn_number='G-UI', grn_amount='320.000' WHERE id=?", (did,))
    at.session_state["doc_id"] = did
    at.session_state["goto"] = "Document"
    at.run()
    assert not at.exception, at.exception
    assert any("UI Test Trading" in m.value for m in at.markdown)
    for cb in at.checkbox:
        cb.check()
    next(b for b in at.button if b.label == "Complete this step").click().run()
    assert not at.exception, at.exception
    doc = engine.get_doc(Ctx(Config.load(str(home))), did)
    v = engine.open_visit(Ctx(Config.load(str(home))), doc)
    assert v["step_key"] == "accounts"
