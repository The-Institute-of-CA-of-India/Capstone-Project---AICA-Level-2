"""
End-to-end check of a built .exe (or the source), run as:

    "Shaha & Associates Financial Consultants.exe" --self-check <test folder>

It uses ONLY the given test folder (never the real database), and writes the results to
<test folder>\\self_check_result.json. Run it twice: the second run confirms that the
client saved by the first run survived the restart.
"""
from __future__ import annotations

import json
import sys
import traceback
from pathlib import Path
from typing import Any, Callable


def run(folder: Path) -> int:
    folder.mkdir(parents=True, exist_ok=True)
    results: list[dict[str, Any]] = []
    out = folder / "self_check_result.json"

    def step(name: str, fn: Callable[[], Any]) -> Any:
        try:
            detail = fn()
            results.append({"step": name, "ok": True, "detail": str(detail)})
            return detail
        except Exception as exc:
            results.append({"step": name, "ok": False, "detail": f"{exc}",
                            "trace": traceback.format_exc()})
            return None

    from PyQt6.QtWidgets import QApplication
    app = QApplication.instance() or QApplication(sys.argv)

    import config
    from core.logging_setup import setup_logging
    from data.clients import ClientStore, empty_client
    from data.storage import Storage

    data_dir = folder / "data"
    storage = Storage(data_dir)
    def assets() -> str:
        missing = [p for p in ("assets/logo.png", "assets/app.ico")
                   if not config.resource_path(p).exists()]
        if missing:
            raise FileNotFoundError(f"missing: {missing}")
        return str(config.resource_path("assets"))

    step("bundled logo and icon present", assets)
    step("create data folders", lambda: (storage.ensure_structure(), storage.data_dir)[1])
    step("error log", lambda: (setup_logging(storage.log_file), storage.log_file.exists())[1])
    store = ClientStore(storage)

    def save_or_find() -> str:
        found = [c for c in store.all() if c["personal"]["full_name"] == "Self Check Client"]
        if found:
            return f"FOUND after restart: {found[0]['id']}"
        c = empty_client()
        c["personal"].update({"full_name": "Self Check Client", "dob": "01-01-1985",
                              "mobile": "9876543210"})
        c["cashflow"]["income"] = [{"type": "Salary", "description": "", "amount": 100000}]
        c["cashflow"]["expenses"] = [{"type": "Household", "description": "",
                                      "amount": 50000}]
        saved = store.save(c)
        return f"SAVED new client {saved['id']}"

    status = step("save client / find it after restart", save_or_find)
    client = next(c for c in store.all() if c["personal"]["full_name"] == "Self Check Client")

    from core.self_test import run_all
    step("calculation self-tests", lambda: _all_pass(run_all()))

    from reports.pdf_report import FONT, build_client_report, client_report_path
    pdf = step("client PDF report", lambda: build_client_report(
        storage, client, client_report_path(storage, client)))
    step("PDF font with rupee sign", lambda: FONT)

    from reports.pdf_render import page_count, print_pdf, render_pages
    if pdf:
        step("PDF pages render (preview)", lambda: f"{len(render_pages(Path(pdf), 0.5))} pages")

        def do_print() -> str:
            from ui.report_preview import make_printer
            from PyQt6.QtPrintSupport import QPrinter
            pr = make_printer()
            pr.setOutputFormat(QPrinter.OutputFormat.PdfFormat)
            target = folder / "printed_copy.pdf"
            pr.setOutputFileName(str(target))
            n = print_pdf(Path(pdf), pr)
            return f"printed {n} pages; printed copy has {page_count(target)} pages, " \
                   f"PDF has {page_count(Path(pdf))}"
        step("print (to PDF printer)", do_print)

    step("backup", lambda: storage.create_backup("manual").name)
    ok = all(r["ok"] for r in results)
    out.write_text(json.dumps({"all_ok": ok, "data_folder": str(storage.data_dir),
                               "client_status": status, "frozen": bool(getattr(sys, "frozen",
                                                                               False)),
                               "results": results}, indent=2), encoding="utf-8")
    del app
    return 0 if ok else 1


def _all_pass(results: list[Any]) -> str:
    passed = sum(1 for r in results if r.passed)
    if passed != len(results):
        raise AssertionError(f"only {passed} of {len(results)} passed")
    return f"{passed} of {len(results)} passed"
