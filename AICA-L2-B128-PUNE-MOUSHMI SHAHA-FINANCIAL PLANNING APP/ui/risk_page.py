"""Risk Profile screen: 10-question questionnaire with live score, category,
advisor override (reason required) and history of past assessments."""
from __future__ import annotations

import logging
from datetime import datetime
from typing import Any

from PyQt6.QtCore import Qt
from PyQt6.QtWidgets import (QAbstractItemView, QButtonGroup, QCheckBox,
                             QFrame, QGroupBox, QHBoxLayout, QHeaderView, QLabel,
                             QMessageBox, QPlainTextEdit, QRadioButton, QScrollArea,
                             QTableWidget, QTableWidgetItem, QVBoxLayout, QWidget)

import config
from core import risk_profile as rp
from core.app_context import AppContext
from ui.base_page import (BasePage, action_button, make_scroll_area, secondary_button,
                          section_title)
from ui.client_picker import ClientPicker
from ui.dropdown import DropDown

log = logging.getLogger(__name__)


def _date(iso: str) -> str:
    try:
        return datetime.fromisoformat(iso).strftime("%d-%m-%Y")
    except (TypeError, ValueError):
        return ""


class RiskProfilePage(BasePage):
    title = "Risk Profile"
    subtitle = "10-question assessment of the client's ability and willingness to take risk"

    def __init__(self, ctx: AppContext) -> None:
        super().__init__(ctx)
        self.client: dict[str, Any] | None = None
        self.dirty = False
        self._loading = False
        self.groups: dict[str, QButtonGroup] = {}
        self.suggest_lbls: dict[str, QLabel] = {}

        self.scroll_area.setVerticalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.picker = ClientPicker(ctx, self._picker_info)
        self.picker.client_requested.connect(self._client_requested)
        self.body_layout.addWidget(self.picker)

        row = QHBoxLayout()
        row.setSpacing(14)
        self.body_layout.addLayout(row, 1)

        # ---------------- questions (left)
        qwrap = QWidget()
        ql = QVBoxLayout(qwrap)
        ql.setContentsMargins(0, 0, 8, 0)
        ql.setSpacing(8)
        for q in rp.QUESTIONS:
            ql.addWidget(self._question_box(q))
        ql.addStretch(1)
        scroll = make_scroll_area(qwrap)
        self.questions_area = scroll
        row.addWidget(scroll, 3)

        # ---------------- result (right) – its own scroll area, so nothing is squeezed
        right_w = QWidget()
        right = QVBoxLayout(right_w)
        right.setContentsMargins(0, 0, 6, 0)
        right.setSpacing(8)
        self.right_area = make_scroll_area(right_w)
        row.addWidget(self.right_area, 2)

        card = QFrame()
        card.setObjectName("Card")
        cl = QVBoxLayout(card)
        cl.setContentsMargins(16, 12, 16, 12)
        self.status_lbl = QLabel()
        self.status_lbl.setStyleSheet("color:#5B6B7F;")
        cl.addWidget(self.status_lbl)
        self.score_lbl = QLabel()
        self.score_lbl.setStyleSheet(f"font-size:13pt;color:{config.NAVY};font-weight:bold;")
        cl.addWidget(self.score_lbl)
        self.cat_lbl = QLabel()
        self.cat_lbl.setStyleSheet("font-size:20pt;font-weight:bold;")
        self.cat_lbl.setWordWrap(True)
        self.status_lbl.setWordWrap(True)
        cl.addWidget(self.cat_lbl)
        band = QHBoxLayout()
        band.setSpacing(3)
        self.band_cells: list[QLabel] = []
        for name, lo, hi, colour, _d in rp.CATEGORIES:
            cell = QLabel(f"{name.replace('Moderately ', 'Mod. ')}\n{lo}–{hi}")
            cell.setAlignment(Qt.AlignmentFlag.AlignCenter)
            cell.setWordWrap(True)
            cell.setMinimumHeight(46)
            cell.setToolTip(f"{name}: score {lo} to {hi}")
            self.band_cells.append(cell)
            band.addWidget(cell, 1)
        cl.addLayout(band)
        self.desc_lbl = QLabel()
        self.desc_lbl.setWordWrap(True)
        cl.addWidget(self.desc_lbl)
        right.addWidget(card)

        # Override
        ov = QGroupBox("Advisor override")
        ol = QVBoxLayout(ov)
        self.override_chk = QCheckBox("Change the category")
        self.override_chk.setToolTip("Use your judgement if the score does not reflect the "
                                     "client correctly. A reason is required.")
        self.override_chk.toggled.connect(self._override_toggled)
        ol.addWidget(self.override_chk)
        self.override_combo = DropDown()
        self.override_combo.addItems(rp.CATEGORY_NAMES)
        self.override_combo.setToolTip("Final category to use for recommendations")
        self.override_combo.currentTextChanged.connect(self._changed)
        ol.addWidget(self.override_combo)
        self.reason = QPlainTextEdit()
        self.reason.setPlaceholderText("Reason for the change (required), e.g. 'Client has "
                                       "large inherited assets and long experience'")
        self.reason.setToolTip("Why the category was changed – printed in the report")
        self.reason.setFixedHeight(60)
        self.reason.textChanged.connect(self._changed)
        ol.addWidget(self.reason)
        right.addWidget(ov)

        self.note = QPlainTextEdit()
        self.note.setPlaceholderText("Optional note about this assessment")
        self.note.setToolTip("Any remarks about the discussion with the client")
        self.note.setFixedHeight(48)
        self.note.textChanged.connect(self._changed)
        right.addWidget(self.note)

        btns = QHBoxLayout()
        self.btn_save = action_button("Save Assessment",
                                      "Save to the client's record (Ctrl+S). Earlier "
                                      "assessments are kept in the history.")
        self.btn_save.clicked.connect(self.save)
        reset = secondary_button("Start Afresh", "Clear answers and use suggestions from "
                                 "the client profile")
        reset.clicked.connect(lambda: self.handle_action("new"))
        btns.addWidget(self.btn_save)
        btns.addWidget(reset)
        btns.addStretch(1)
        right.addLayout(btns)

        right.addWidget(section_title("History"))
        self.history = QTableWidget(0, 4)
        self.history.setHorizontalHeaderLabels(["Date", "Score", "Category", "Override reason"])
        hh = self.history.horizontalHeader()
        hh.setSectionResizeMode(QHeaderView.ResizeMode.ResizeToContents)
        hh.setSectionResizeMode(3, QHeaderView.ResizeMode.Stretch)
        self.history.verticalHeader().setVisible(False)
        self.history.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        self.history.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        self.history.setToolTip("Double-click an earlier assessment to view its answers")
        self.history.cellDoubleClicked.connect(self._view_history)
        self.history.setMinimumHeight(140)
        right.addWidget(self.history, 1)

        ctx.current_client_changed.connect(self._load_client)
        ctx.data_dir_changed.connect(lambda: self._load_client(""))
        self._load_client(ctx.current_client_id)

    # ================================================================ building
    def _question_box(self, q: rp.Question) -> QGroupBox:
        box = QGroupBox(q.text)
        box.setToolTip(q.help)
        lay = QVBoxLayout(box)
        lay.setSpacing(2)
        top = QHBoxLayout()
        if q.help:
            h = QLabel(q.help)
            h.setStyleSheet("color:#5B6B7F;font-size:9pt;")
            h.setWordWrap(True)
            top.addWidget(h, 1)
        sug = QLabel()
        sug.setStyleSheet(f"color:{config.GREEN};font-size:9pt;font-weight:bold;")
        self.suggest_lbls[q.key] = sug
        top.addWidget(sug)
        lay.addLayout(top)
        group = QButtonGroup(box)
        group.setExclusive(not q.multi)
        for idx, (text, pts) in sorted(enumerate(q.options), key=lambda o: o[1][1]):
            btn = QCheckBox(text) if q.multi else QRadioButton(text)
            btn.setToolTip(f"{pts} point{'s' if pts != 1 else ''}")
            group.addButton(btn, idx)
            lay.addWidget(btn)
        group.idClicked.connect(self._changed)
        self.groups[q.key] = group
        return box

    def _picker_info(self, rec: dict[str, Any]) -> str:
        last = rp.latest(rec)
        if not last:
            return "No risk assessment yet"
        return f"Current profile: {last['final_category']}  (assessed {_date(last['date'])})"

    # ================================================================ state
    def answers(self) -> rp.Answers:
        out: rp.Answers = {}
        for q in rp.QUESTIONS:
            g = self.groups[q.key]
            ids = sorted(g.id(b) for b in g.buttons() if b.isChecked())
            if ids:
                out[q.key] = ids if q.multi else ids[0]
        return out

    def _set_answers(self, answers: rp.Answers) -> None:
        for q in rp.QUESTIONS:
            g = self.groups[q.key]
            chosen = rp.selected(q, answers)
            g.setExclusive(False)
            for b in g.buttons():
                b.setChecked(g.id(b) in chosen)
            g.setExclusive(not q.multi)

    def _show_suggestions(self, sug: dict[str, int]) -> None:
        for key, lbl in self.suggest_lbls.items():
            lbl.setText("✔ suggested from profile" if key in sug else "")

    def _load_client(self, client_id: str) -> None:
        self._loading = True
        self.client = self.ctx.clients.get(client_id) if client_id else None
        enabled = self.client is not None
        self.questions_area.setEnabled(enabled)
        self.btn_save.setEnabled(enabled)
        self.override_chk.setChecked(False)
        self.reason.clear()
        self.note.clear()
        if not enabled:
            self._set_answers({})
            self._show_suggestions({})
            self.status_lbl.setText("Select a client above to start.")
            self.history.setRowCount(0)
        else:
            last = rp.latest(self.client)
            sug = rp.suggest_from_client(self.client)
            if last:
                self._set_answers(last.get("answers", {}))
                self._show_suggestions({})
                if last.get("override_reason"):
                    self.override_chk.setChecked(True)
                    self.override_combo.setCurrentText(last["final_category"])
                    self.reason.setPlainText(last["override_reason"])
                self.note.setPlainText(last.get("note", ""))
                self.status_lbl.setText(f"Showing the assessment of {_date(last['date'])}. "
                                        "Change answers and save to record a new one.")
            else:
                self._set_answers(sug)
                self._show_suggestions(sug)
                self.status_lbl.setText("Not assessed yet. Some answers have been "
                                        "pre-filled from the client profile – please "
                                        "confirm them with the client.")
            self._fill_history()
        self._loading = False
        self.dirty = False
        self._update_result()

    def _fill_history(self) -> None:
        hist = list(reversed((self.client or {}).get("risk_profiles", [])))
        self.history.setRowCount(len(hist))
        for r, h in enumerate(hist):
            cat = h.get("final_category", "")
            if h.get("override_reason"):
                cat += f"  (score: {h.get('category')})"
            for c, text in enumerate([_date(h.get("date", "")),
                                      f"{h.get('score')}/{h.get('max_score', rp.MAX_SCORE)}",
                                      cat, h.get("override_reason", "")]):
                self.history.setItem(r, c, QTableWidgetItem(text))

    # ================================================================ live result
    def _changed(self, *_: Any) -> None:
        if not self._loading:
            self.dirty = True
        self._update_result()

    def _override_toggled(self, on: bool) -> None:
        self.override_combo.setEnabled(on)
        self.reason.setEnabled(on)
        if on and not self._loading:
            self.override_combo.setCurrentText(rp.category_for(rp.score(self.answers())))
        self._changed()

    def final_category(self) -> str:
        calc = rp.category_for(rp.score(self.answers()))
        return self.override_combo.currentText() if self.override_chk.isChecked() else calc

    def _update_result(self) -> None:
        self.override_combo.setEnabled(self.override_chk.isChecked())
        self.reason.setEnabled(self.override_chk.isChecked())
        ans = self.answers()
        total = rp.score(ans)
        missing = len(rp.QUESTIONS) - len(ans)
        calc = rp.category_for(total) if not missing else ""
        final = self.final_category() if not missing else ""
        self.score_lbl.setText(f"Score: {total} / {rp.MAX_SCORE}" +
                               (f"   ({missing} question{'s' if missing != 1 else ''} "
                                "still to answer)" if missing else ""))
        if final:
            _n, _lo, _hi, colour, desc = rp.category_info(final)
            text = final
            if final != calc:
                text += "  (changed by advisor)"
            self.cat_lbl.setText(text)
            self.cat_lbl.setStyleSheet(f"font-size:19pt;font-weight:bold;color:{colour};")
            self.desc_lbl.setText(desc + (f"\n\nScore alone suggests: {calc}."
                                          if final != calc else ""))
        else:
            self.cat_lbl.setText("—")
            self.cat_lbl.setStyleSheet("font-size:19pt;font-weight:bold;color:#8A96A8;")
            self.desc_lbl.setText("Answer all 10 questions to see the risk category.")
        for cell, (name, *_rest) in zip(self.band_cells, rp.CATEGORIES):
            colour = rp.category_info(name)[3]
            if name == final:
                cell.setStyleSheet(f"background:{colour};color:white;font-weight:bold;"
                                   "border-radius:4px;font-size:8.5pt;padding:2px;")
            else:
                cell.setStyleSheet(f"background:#EEF1F5;color:{colour};border-radius:4px;"
                                   "font-size:8.5pt;padding:2px;")

    # ================================================================ actions
    def save(self) -> bool:
        if self.client is None:
            QMessageBox.information(self, "Risk Profile", "Please select a client first.")
            return False
        ans = self.answers()
        missing = rp.unanswered(ans)
        if missing:
            QMessageBox.warning(self, "Questions not answered",
                                "Please answer all questions:\n\n" +
                                "\n".join("• " + m for m in missing))
            return False
        calc = rp.category_for(rp.score(ans))
        override = ""
        reason = ""
        if self.override_chk.isChecked() and self.override_combo.currentText() != calc:
            override = self.override_combo.currentText()
            reason = self.reason.toPlainText().strip()
            if len(reason) < 5:
                self.reason.setFocus()
                QMessageBox.warning(self, "Reason required",
                                    "Please write the reason for changing the category "
                                    f"from {calc} to {override}.")
                return False
        assessment = rp.make_assessment(ans, override, reason, self.note.toPlainText())
        rec = self.ctx.clients.get(self.client["id"])
        if rec is None:
            return False
        rec.setdefault("risk_profiles", []).append(assessment)
        try:
            self.ctx.clients.save(rec)
        except OSError as exc:
            QMessageBox.critical(self, "Could not save", str(exc))
            return False
        log.info("Risk profile saved for %s: %s (score %s)", rec["id"],
                 assessment["final_category"], assessment["score"])
        self.ctx.clients_changed.emit()
        self._load_client(rec["id"])
        self.status_lbl.setText(f"Saved ✔  Risk profile: {assessment['final_category']}")
        return True

    def _view_history(self, row: int, _col: int) -> None:
        hist = list(reversed((self.client or {}).get("risk_profiles", [])))
        if not (0 <= row < len(hist)):
            return
        h = hist[row]
        lines = [f"Assessment of {_date(h.get('date', ''))}",
                 f"Score {h.get('score')}/{h.get('max_score')}  →  {h.get('category')}"]
        if h.get("override_reason"):
            lines.append(f"Changed by advisor to {h.get('final_category')}: "
                         f"{h['override_reason']}")
        lines.append("")
        for q in rp.QUESTIONS:
            lines.append(f"{q.text}\n     {h.get('answer_text', {}).get(q.key, '-')}")
        if h.get("note"):
            lines += ["", "Note: " + h["note"]]
        QMessageBox.information(self, "Earlier assessment", "\n".join(lines))

    def _client_requested(self, client_id: str) -> None:
        if self.dirty:
            ans = QMessageBox.question(
                self, "Unsaved assessment",
                "The current answers have not been saved. Switch client anyway?")
            if ans != QMessageBox.StandardButton.Yes:
                return
        self.ctx.set_current_client(client_id)

    # ================================================================ BasePage hooks
    def handle_action(self, action: str) -> bool:
        if action == "save":
            self.save()
        elif action in ("new", "clear"):
            if self.client is None:
                return True
            if self.dirty and QMessageBox.question(
                    self, "Start afresh", "Discard the current answers?"
            ) != QMessageBox.StandardButton.Yes:
                return True
            self._loading = True
            sug = rp.suggest_from_client(self.client)
            self._set_answers(sug)
            self._show_suggestions(sug)
            self.override_chk.setChecked(False)
            self.reason.clear()
            self.note.clear()
            self._loading = False
            self.dirty = True
            self.status_lbl.setText("New assessment – answers pre-filled from the profile "
                                    "where possible.")
            self._update_result()
        elif action == "search":
            self.picker.combo.setFocus()
            self.picker.combo.showPopup()
        else:
            return False
        return True

    def has_unsaved_changes(self) -> bool:
        return self.dirty and self.client is not None

    def on_shown(self) -> None:
        if not self.dirty and (self.client or {}).get("id", "") != self.ctx.current_client_id:
            self._load_client(self.ctx.current_client_id)
