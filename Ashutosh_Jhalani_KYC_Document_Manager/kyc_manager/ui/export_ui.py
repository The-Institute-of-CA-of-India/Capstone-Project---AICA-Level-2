"""Data export page, pending items report and bulk import."""
from __future__ import annotations

from PySide6.QtWidgets import (QCheckBox, QComboBox, QDialog, QFileDialog, QGridLayout, QGroupBox, QInputDialog,
                               QLabel, QLineEdit, QPlainTextEdit, QPushButton, QRadioButton, QVBoxLayout,
                               QWidget)

from ..core import naming
from ..services.context import AppContext
from ..services.export import COLUMNS, CORE_KEYS, ExportError, ExportService, timestamped
from ..services.importer import import_clients, write_template
from .common import DateEdit, busy, error, hbox, info, open_path, primary, warn


class ExportPage(QWidget):
    def __init__(self, ctx: AppContext, parent=None):
        super().__init__(parent)
        self.ctx = ctx
        self.ex = ExportService(ctx)
        lay = QVBoxLayout(self)
        t = QLabel("Export client data")
        t.setObjectName("h1")
        lay.addWidget(t)

        g = QGroupBox("Columns (in this order)")
        grid = QGridLayout(g)
        self.checks = {}
        for i, (key, header) in enumerate(COLUMNS):
            cb = QCheckBox(header)
            cb.setChecked(key in CORE_KEYS)
            self.checks[key] = cb
            grid.addWidget(cb, i // 4, i % 4)
        self.template = QComboBox()
        self.template.addItem("— saved column sets —", None)
        self.template.currentIndexChanged.connect(self.load_template)
        save_t = QPushButton("Save column set…")
        save_t.clicked.connect(self.save_template)
        all_b = QPushButton("All")
        all_b.clicked.connect(lambda: [c.setChecked(True) for c in self.checks.values()])
        core_b = QPushButton("Core 9")
        core_b.clicked.connect(lambda: [c.setChecked(k in CORE_KEYS) for k, c in self.checks.items()])
        grid.addLayout(hbox(all_b, core_b, self.template, save_t), len(COLUMNS) // 4 + 1, 0, 1, 4)
        lay.addWidget(g)

        f = QGroupBox("Which clients")
        fl = QVBoxLayout(f)
        self.r_all = QRadioButton("All clients")
        self.r_all.setChecked(True)
        self.r_pending = QRadioButton("Only clients with pending items")
        self.r_codes = QRadioButton("Selected codes:")
        self.codes = QLineEdit()
        self.codes.setPlaceholderText("e.g. 000001, 000005, 000012")
        self.dfrom = DateEdit()
        self.dto = DateEdit()
        self.doc_type = QComboBox()
        self.doc_type.addItem("Any documents", "")
        for k, v in naming.DOC_DISPLAY_NAMES.items():
            self.doc_type.addItem(f"Has {v}", k)
        self.sort = QComboBox()
        self.sort.addItem("Sort by Code No.", "code")
        self.sort.addItem("Sort by name", "name")
        self.sort.addItem("Sort by date created", "created")
        fl.addLayout(hbox(self.r_all, self.r_pending, self.r_codes, self.codes))
        fl.addLayout(hbox(QLabel("Created from"), self.dfrom, QLabel("to"), self.dto, self.doc_type, self.sort))
        lay.addWidget(f)

        o = QGroupBox("Output")
        ol = QVBoxLayout(o)
        self.fmt = QComboBox()
        for label, val in (("Excel (.xlsx)", "xlsx"), ("PDF", "pdf"), ("CSV", "csv"), ("JSON", "json")):
            self.fmt.addItem(label, val)
        self.full = QCheckBox("Export full Aadhaar numbers (Admin only, reason required)")
        self.full.setEnabled(bool(ctx.user and ctx.user.is_admin))
        self.reason = QLineEdit()
        self.reason.setPlaceholderText("Reason (recorded in the audit log)")
        go = primary("Export")
        go.clicked.connect(self.export)
        pend = QPushButton("Pending items report")
        pend.clicked.connect(self.pending_report)
        ol.addLayout(hbox(QLabel("Format"), self.fmt, go, pend))
        ol.addLayout(hbox(self.full, self.reason))
        note = QLabel("Aadhaar numbers are masked (XXXX XXXX 1234) unless the full option is ticked.")
        note.setObjectName("muted")
        ol.addWidget(note)
        lay.addWidget(o)

        imp = QGroupBox("Bulk import of existing clients")
        il = QVBoxLayout(imp)
        b1 = QPushButton("Download Excel template")
        b1.clicked.connect(self.template_file)
        b2 = primary("Import from Excel…")
        b2.clicked.connect(self.do_import)
        il.addLayout(hbox(b1, b2))
        lay.addWidget(imp)
        lay.addStretch(1)
        self.reload_templates()

    def reload_templates(self):
        self.template.blockSignals(True)
        while self.template.count() > 1:
            self.template.removeItem(1)
        for name, cols in self.ex.templates().items():
            self.template.addItem(name, cols)
        self.template.blockSignals(False)

    def load_template(self):
        cols = self.template.currentData()
        if cols:
            for k, cb in self.checks.items():
                cb.setChecked(k in cols)

    def save_template(self):
        name, ok = QInputDialog.getText(self, "Save column set", "Name:")
        if ok and name.strip():
            self.ex.save_template(name.strip(), self._columns())
            self.reload_templates()

    def _columns(self):
        return [k for k, _ in COLUMNS if self.checks[k].isChecked()]

    def _filters(self):
        codes = None
        if self.r_codes.isChecked():
            codes = [c.strip().zfill(6) for c in self.codes.text().replace(";", ",").split(",") if c.strip()]
        return dict(codes=codes, only_incomplete=self.r_pending.isChecked(), date_from=self.dfrom.iso(),
                    date_to=self.dto.iso(), has_doc_type=self.doc_type.currentData(), sort=self.sort.currentData())

    def export(self, *_, columns=None, filters=None, name="KYC_Clients"):
        cols = columns or self._columns()
        if not cols:
            warn(self, "Tick at least one column.")
            return
        fmt = self.fmt.currentData()
        path, _ = QFileDialog.getSaveFileName(self, "Save export", f"{timestamped(name)}.{fmt}",
                                              f"{fmt.upper()} (*.{fmt})")
        if not path:
            return
        busy(True)
        try:
            out = self.ex.export(path, fmt, cols, full_aadhaar=self.full.isChecked(), reason=self.reason.text(),
                                 **(filters or self._filters()))
        except (ExportError, PermissionError) as exc:
            busy(False)
            warn(self, str(exc))
            return
        except Exception as exc:
            busy(False)
            error(self, exc)
            return
        busy(False)
        open_path(out)

    def pending_report(self):
        cols = ["code", "full_name", "pan", "mobile", "email", "pending"]
        self.export(columns=cols, filters=dict(only_incomplete=True), name="Pending_Items")

    def template_file(self):
        path, _ = QFileDialog.getSaveFileName(self, "Save template", "KYC_Import_Template.xlsx", "Excel (*.xlsx)")
        if path:
            open_path(write_template(path))

    def do_import(self):
        path, _ = QFileDialog.getOpenFileName(self, "Choose the filled template", "", "Excel (*.xlsx)")
        if not path:
            return
        busy(True)
        try:
            rep = import_clients(self.ctx, path)
        except Exception as exc:
            busy(False)
            error(self, exc)
            return
        busy(False)
        dlg = QDialog(self)
        dlg.setWindowTitle("Import report")
        v = QVBoxLayout(dlg)
        v.addWidget(QLabel(rep.summary()))
        txt = QPlainTextEdit()
        txt.setReadOnly(True)
        lines = ["Created:"] + [f"  Row {r}: {code}  {name}" for r, code, name in rep.created]
        lines += ["", "Rejected:"] + [f"  Row {r}: {why}" for r, why in rep.rejected]
        txt.setPlainText("\n".join(lines))
        v.addWidget(txt)
        dlg.resize(640, 420)
        dlg.exec()
