import sys
import types
from datetime import datetime, timezone
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from docflow import auth, demo, documents  # noqa: E402
from docflow.config import Config  # noqa: E402
from docflow.constants import ARRIVAL_CHECKS  # noqa: E402
from docflow.db import Ctx, init_db  # noqa: E402


def make_world(home: Path, start=datetime(2026, 11, 2, 6, 0, tzinfo=timezone.utc)):
    cfg = Config.load(home)
    init_db(cfg)
    clock = demo.Clock(start)          # a Monday morning in Muscat
    ctx = Ctx(cfg, now_fn=clock)
    users = demo.seed_world(ctx)
    if not auth.get_user_by_name(ctx, "civil_junior"):
        auth.create_user(ctx, None, "civil_junior", "Junaid Civil-Junior", "civil", [], demo.DEMO_PASSWORD,
                         manager_id=users["civil_mgr"].id, must_change=False)
    users["civil_junior"] = auth.get_user_by_name(ctx, "civil_junior")
    return types.SimpleNamespace(cfg=cfg, ctx=ctx, clock=clock, u=users)


@pytest.fixture
def w(tmp_path):
    return make_world(tmp_path / "home")


def reg(w, doc_type="invoice", dc="dc1", grn=False, **kw):
    kw.setdefault("supplier", "Gulf Cement LLC")
    kw.setdefault("file_name", "scan.pdf")
    kw.setdefault("file_bytes", demo.make_pdf("TEST DOCUMENT"))
    kw.setdefault("checks_ok", ARRIVAL_CHECKS[doc_type])
    if doc_type == "invoice":
        kw.setdefault("amount", "750.000")                    # coordinator band (above 500, up to 1000)
        kw.setdefault("invoice_number", f"INV-{w.ctx.q1('SELECT COUNT(*) c FROM documents')['c'] + 1}")
        kw.setdefault("po_number", "PO-1")
        kw.setdefault("division", "civil")
    if grn:
        kw["extra_files"] = [("grn", "grn.pdf", demo.make_pdf("GRN"))]
    return documents.register(w.ctx, w.u[dc], doc_type=doc_type, **kw)
