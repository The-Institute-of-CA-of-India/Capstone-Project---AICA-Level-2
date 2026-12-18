"""Recommendations screen: suggested asset allocation and product categories per goal,
editable by the advisor, then saved as Draft or Accepted for the report."""
from __future__ import annotations

import logging
from datetime import datetime
from typing import Any

from PyQt6.QtCore import Qt
from PyQt6.QtWidgets import (QAbstractItemView, QHBoxLayout, QHeaderView,
                             QLabel, QMessageBox, QPlainTextEdit, QSplitter, QTableWidget,
                             QTableWidgetItem, QVBoxLayout, QWidget)

import config
from core import recommendations as rc
from core.app_context import AppContext
from core.formatting import inr, inr_with_words
from data.clients import totals
from data.products import ASSET_CLASSES, ProductStore, product_label
from ui.base_page import BasePage, action_button, secondary_button, section_title
from ui.client_picker import ClientPicker
from ui.dropdown import DropDown
from ui.goals_page import FigureGrid
from ui.widgets import ChartCanvas, EditableTable, TableCol

log = logging.getLogger(__name__)


def _date(iso: str) -> str:
    try:
        return datetime.fromisoformat(iso).strftime("%d-%m-%Y")
    except (TypeError, ValueError):
        return ""


class RecommendationsPage(BasePage):
    title = "Recommendations"
    subtitle = ("Suggested asset allocation and product categories – review, edit and "
                "accept before generating the report")

    def __init__(self, ctx: AppContext) -> None:
        super().__init__(ctx)
        self.client: dict[str, Any] | None = None
        self.products: list[dict[str, Any]] = []
        self.plan: list[dict[str, Any]] = []
        self.dirty = False
        self._loading = False

        self.picker = ClientPicker(ctx)
        self.picker.client_requested.connect(self._client_requested)
        self.body_layout.addWidget(self.picker)

        bar = QHBoxLayout()
        self.cat_lbl = QLabel()
        self.cat_lbl.setStyleSheet(f"font-weight:bold;font-size:11pt;color:{config.NAVY};")
        bar.addWidget(self.cat_lbl)
        bar.addSpacing(20)
        bar.addWidget(QLabel("Fund goals by:"))
        self.funding = DropDown()
        self.funding.addItems(rc.FUNDING)
        self.funding.setToolTip("Suggest amounts as a monthly SIP, a step-up SIP (starting "
                                "amount) or a one-time lumpsum")
        bar.addWidget(self.funding)
        self.btn_generate = action_button("Generate Suggestions",
                                          "Work out a suggested plan from the risk profile, "
                                          "goals and allocation rules")
        self.btn_generate.clicked.connect(self.generate)
        bar.addWidget(self.btn_generate)
        bar.addStretch(1)
        self.status_badge = QLabel()
        self.status_badge.setMinimumWidth(130)
        self.status_badge.setAlignment(Qt.AlignmentFlag.AlignCenter)
        bar.addWidget(self.status_badge)
        self.body_layout.addLayout(bar)

        self.warn_lbl = QLabel()
        self.warn_lbl.setWordWrap(True)
        self.warn_lbl.setStyleSheet("background:#FFF6DB;color:#9A6B00;padding:6px;"
                                    "border-radius:4px;font-weight:bold;")
        self.warn_lbl.setVisible(False)
        self.body_layout.addWidget(self.warn_lbl)

        split = QSplitter(Qt.Orientation.Horizontal)
        left = QWidget()
        self.left_lay = QVBoxLayout(left)
        self.left_lay.setContentsMargins(0, 0, 6, 0)
        self.left_lay.addWidget(section_title("Recommended products and amounts "
                                              "(you can edit every row)"))
        self.table: EditableTable | None = None
        self.table_holder = QVBoxLayout()
        self.left_lay.addLayout(self.table_holder, 1)
        self.left_lay.addWidget(QLabel("Advisor's remarks for the report:"))
        self.notes = QPlainTextEdit()
        self.notes.setFixedHeight(60)
        self.notes.setToolTip("Printed with the recommendation in the client report")
        self.notes.textChanged.connect(self._changed)
        self.left_lay.addWidget(self.notes)
        split.addWidget(left)

        right = QWidget()
        rl = QVBoxLayout(right)
        rl.setContentsMargins(6, 0, 0, 0)
        self.pie = ChartCanvas()
        self.pie.setMinimumHeight(250)
        rl.addWidget(self.pie, 2)
        self.figs = FigureGrid()
        rl.addWidget(self.figs)
        rl.addWidget(section_title("Allocation used per goal"))
        self.plan_table = QTableWidget(0, 3 + len(ASSET_CLASSES))
        self.plan_table.setHorizontalHeaderLabels(["Goal", "Yrs", "Term"] +
                                                  [a[:6] + " %" for a in ASSET_CLASSES])
        hh = self.plan_table.horizontalHeader()
        hh.setSectionResizeMode(QHeaderView.ResizeMode.ResizeToContents)
        hh.setSectionResizeMode(0, QHeaderView.ResizeMode.Stretch)
        self.plan_table.verticalHeader().setVisible(False)
        self.plan_table.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        self.plan_table.setToolTip("From Settings > Allocation Rules, for the client's risk "
                                   "category and each goal's period")
        self.plan_table.setMinimumHeight(150)
        rl.addWidget(self.plan_table, 1)
        split.addWidget(right)
        split.setSizes([820, 480])
        self.body_layout.addWidget(split, 1)

        bottom = QHBoxLayout()
        self.btn_draft = secondary_button("Save as Draft", "Save without accepting (Ctrl+S)")
        self.btn_draft.clicked.connect(lambda: self.save("Draft"))
        self.btn_accept = action_button("Accept Recommendation",
                                        "Mark as final – this is what the report will show")
        self.btn_accept.clicked.connect(lambda: self.save("Accepted"))
        bottom.addWidget(self.btn_accept)
        bottom.addWidget(self.btn_draft)
        self.status_lbl = QLabel()
        self.status_lbl.setStyleSheet("color:#5B6B7F;")
        bottom.addWidget(self.status_lbl, 1)
        self.body_layout.addLayout(bottom)

        ctx.current_client_changed.connect(self._load_client)
        ctx.settings_changed.connect(self._settings_changed)
        ctx.data_dir_changed.connect(lambda: self._load_client(""))
        self._load_client(ctx.current_client_id)

    # ================================================================ table
    def _new_table(self) -> None:
        """(Re)create the editable table with this client's goals and eligible products."""
        if self.table is not None:
            self.table.setParent(None)
            self.table.deleteLater()
        goal_names = [g.get("name") or g.get("type", "") for g in
                      (self.client or {}).get("goals", [])]
        prods = rc.eligible_products(self.products, self.client) if self.client else []
        labels = [product_label(p) for p in sorted(
            prods, key=lambda p: (["Equity", "Debt", "Hybrid", "Gold", "Other",
                                   "Insurance"].index(p["asset_class"])
                                  if p["asset_class"] in ASSET_CLASSES + ["Insurance"] else 9,
                                  p.get("priority", 5)))]
        self.table = EditableTable([
            TableCol("goal", "Goal", "choice", goal_names + [rc.GENERAL, rc.PROTECTION],
                     "Which goal this investment is for"),
            TableCol("product", "Product category", "choice", labels or [""],
                     "Only products this client is eligible for are listed"),
            TableCol("sip", "Monthly SIP (₹)", "amount", tip="Monthly SIP amount"),
            TableCol("lumpsum", "Lumpsum (₹)", "amount", tip="One-time investment"),
            TableCol("cover", "Cover (₹)", "amount", tip="Sum assured for insurance rows"),
            TableCol("notes", "Notes", tip="Short remark shown in the report"),
        ], ("sip", "lumpsum"), "Add Row", min_height=260)
        hh = self.table.table.horizontalHeader()
        hh.setSectionResizeMode(QHeaderView.ResizeMode.Interactive)
        for col, width in enumerate((150, 290, 110, 110, 110, 200)):
            self.table.table.setColumnWidth(col, width)
        hh.setStretchLastSection(True)
        self.table.changed.connect(self._changed)
        self.table_holder.addWidget(self.table)
        self.table.show()

    # ================================================================ loading
    def _settings_changed(self) -> None:
        if not self.dirty:
            self._load_client(self.ctx.current_client_id)

    def _load_client(self, client_id: str) -> None:
        self._loading = True
        self.client = self.ctx.clients.get(client_id) if client_id else None
        self.products = ProductStore(self.ctx.storage).load()
        self._new_table()
        has = self.client is not None
        for w in (self.btn_generate, self.btn_accept, self.btn_draft, self.table, self.notes,
                  self.funding):
            w.setEnabled(has)
        self.warn_lbl.setVisible(False)
        self.plan = []
        if not has:
            self.cat_lbl.setText("Risk profile: –")
            self.status_lbl.setText("Select a client above to start.")
            self.status_badge.clear()
            self.notes.clear()
        else:
            cat, warning = rc.client_category(self.client)
            self.cat_lbl.setText(f"Risk profile: {cat}")
            saved = self.client.get("recommendation") or {}
            if saved.get("rows"):
                self.table.set_rows(saved["rows"])
                self.notes.setPlainText(saved.get("notes", ""))
                self.funding.setCurrentText(saved.get("funding", rc.FUNDING[0]))
                self.plan = saved.get("plan", [])
                self.status_lbl.setText(f"{saved.get('status', 'Draft')} on "
                                        f"{_date(saved.get('date', ''))}.")
                if saved.get("risk_category") and saved["risk_category"] != cat:
                    self._warn([f"The risk profile has changed since this recommendation "
                                f"({saved['risk_category']} → {cat}). Consider generating "
                                "fresh suggestions."])
            else:
                self.notes.clear()
                self.status_lbl.setText("No recommendation yet – click 'Generate "
                                        "Suggestions'.")
                if warning:
                    self._warn([warning])
            self._badge(saved.get("status", "") if saved.get("rows") else "")
        self._fill_plan()
        self._loading = False
        self.dirty = False
        self._refresh_figures()

    def _badge(self, status: str) -> None:
        if status == "Accepted":
            self.status_badge.setText("  ✔ ACCEPTED  ")
            self.status_badge.setStyleSheet(f"background:{config.GREEN};color:white;"
                                            "font-weight:bold;border-radius:4px;padding:4px;")
        elif status:
            self.status_badge.setText("  DRAFT  ")
            self.status_badge.setStyleSheet("background:#E5B79A;color:white;"
                                            "font-weight:bold;border-radius:4px;padding:4px;")
        else:
            self.status_badge.clear()
            self.status_badge.setStyleSheet("")

    def _warn(self, items: list[str]) -> None:
        self.warn_lbl.setText("\n".join("⚠  " + w for w in items))
        self.warn_lbl.setVisible(bool(items))

    def _fill_plan(self) -> None:
        self.plan_table.setRowCount(len(self.plan))
        for r, p in enumerate(self.plan):
            vals = [p["goal"], str(p["years"]), p["bucket"]] + \
                   [f"{p['allocation'].get(a, 0):g}" for a in ASSET_CLASSES]
            for c, v in enumerate(vals):
                it = QTableWidgetItem(v)
                if c:
                    it.setTextAlignment(Qt.AlignmentFlag.AlignCenter)
                self.plan_table.setItem(r, c, it)

    # ================================================================ live figures
    def _rows(self) -> list[dict[str, Any]] | None:
        try:
            return self.table.rows() if self.table else []
        except ValueError:
            return None

    def _changed(self, *_: Any) -> None:
        if self._loading:
            return
        self.dirty = True
        self.status_lbl.setText("Unsaved changes.")
        self._refresh_figures()

    def _refresh_figures(self) -> None:
        rows = self._rows()
        if rows is None or self.client is None:
            self.pie.clear_chart("Select a client" if self.client is None else "")
            self.figs.show_items([])
            return
        by = rc.totals_by_class(rows, self.products)
        vals = [by[a]["sip"] + by[a]["lumpsum"] for a in ASSET_CLASSES]
        self.pie.plot_pie(ASSET_CLASSES, vals, "Recommended asset allocation")
        sip = sum(float(r.get("sip") or 0) for r in rows)
        lump = sum(float(r.get("lumpsum") or 0) for r in rows)
        cover = sum(float(r.get("cover") or 0) for r in rows)
        surplus = totals(self.client)["surplus"]
        left = surplus - sip
        self.figs.show_items([
            ("Total monthly SIP", inr(sip), "key"),
            ("Monthly surplus", inr(surplus), ""),
            ("Surplus left after SIPs" if left >= 0 else "SIP exceeds surplus by",
             inr(abs(left)), "good" if left >= 0 else "bad"),
            ("Total lumpsum", inr_with_words(lump), ""),
            ("New insurance cover", inr_with_words(cover), ""),
        ], cols=2)

    # ================================================================ actions
    def generate(self) -> None:
        if self.client is None:
            return
        rows_now = self._rows() or []
        if rows_now and QMessageBox.question(
                self, "Replace rows", "Replace the current rows with fresh suggestions?"
        ) != QMessageBox.StandardButton.Yes:
            return
        self.client = self.ctx.clients.get(self.client["id"])   # latest goals / risk
        self.products = ProductStore(self.ctx.storage).load()
        rules = ProductStore(self.ctx.storage).allocation_rules()
        result = rc.build(self.client, self.products, rules, self.funding.currentText())
        self._loading = True
        self._new_table()
        self.table.set_rows(result["rows"])
        self.plan = result["plan"]
        self._fill_plan()
        self.cat_lbl.setText(f"Risk profile: {result['risk_category']}")
        self._loading = False
        self._warn(result["warnings"])
        self._badge("Draft")
        self._changed()
        self.status_lbl.setText(f"{len(result['rows'])} suggestions generated – review, "
                                "edit and accept.")

    def save(self, status: str) -> bool:
        if self.client is None:
            QMessageBox.information(self, "Recommendations", "Please select a client first.")
            return False
        rows = self._rows()
        if rows is None:
            try:
                self.table.rows()
            except ValueError as exc:
                QMessageBox.warning(self, "Please check", str(exc))
            return False
        rows = [r for r in rows if r.get("product")]
        if not rows:
            QMessageBox.warning(self, "Nothing to save",
                                "Add at least one product row (or click Generate "
                                "Suggestions).")
            return False
        for r in rows:
            p = rc.find_product(self.products, r["product"])
            r["asset_class"] = (p or {}).get("asset_class", "Other")
            r["notes"] = r.get("notes", "").replace("⚠ below minimum", "").strip()
            note = rc.min_investment_note(r, self.products)
            if note:
                r["notes"] = (r["notes"] + "  " + note).strip()
        if status == "Accepted":
            sip = sum(float(r.get("sip") or 0) for r in rows)
            surplus = totals(self.client)["surplus"]
            if sip > surplus and QMessageBox.question(
                    self, "SIP exceeds surplus",
                    f"Total SIP {inr(sip)} is more than the monthly surplus {inr(surplus)}."
                    "\n\nAccept anyway?") != QMessageBox.StandardButton.Yes:
                return False
        rec = self.ctx.clients.get(self.client["id"])
        if rec is None:
            return False
        cat, _ = rc.client_category(rec)
        rec["recommendation"] = {
            "date": datetime.now().isoformat(timespec="seconds"), "risk_category": cat,
            "funding": self.funding.currentText(), "status": status,
            "notes": self.notes.toPlainText().strip(), "rows": rows, "plan": self.plan,
            "allocation": {a: v["sip"] + v["lumpsum"] for a, v in
                           rc.totals_by_class(rows, self.products).items()},
        }
        try:
            self.ctx.clients.save(rec)
        except OSError as exc:
            QMessageBox.critical(self, "Could not save", str(exc))
            return False
        log.info("Recommendation %s for %s (%d rows)", status, rec["id"], len(rows))
        self.ctx.clients_changed.emit()
        self._load_client(rec["id"])
        self.status_lbl.setText(f"{status} ✔  saved {datetime.now():%d-%m-%Y %I:%M %p}")
        return True

    def _client_requested(self, client_id: str) -> None:
        if self.dirty and QMessageBox.question(
                self, "Unsaved recommendation", "Changes have not been saved. Switch "
                "client anyway?") != QMessageBox.StandardButton.Yes:
            return
        self.ctx.set_current_client(client_id)

    # ================================================================ BasePage hooks
    def handle_action(self, action: str) -> bool:
        if action == "save":
            self.save("Draft")
        elif action == "new":
            self.generate()
        elif action == "delete" and self.table is not None:
            self.table.remove_row()
        elif action == "search":
            self.picker.combo.setFocus()
            self.picker.combo.showPopup()
        else:
            return False
        return True

    def has_unsaved_changes(self) -> bool:
        return self.dirty and self.client is not None

    def on_shown(self) -> None:
        if not self.dirty:
            self._load_client(self.ctx.current_client_id)
