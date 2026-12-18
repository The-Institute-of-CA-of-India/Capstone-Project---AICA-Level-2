"""Client screens: search list, client view, new client, add documents, bulk upload."""
from __future__ import annotations

from pathlib import Path

from PySide6.QtCore import QSize, Qt, QTimer, Signal
from PySide6.QtGui import QIcon
from PySide6.QtWidgets import (QCheckBox, QComboBox, QDialog, QDialogButtonBox, QFileDialog, QFormLayout,
                               QGridLayout, QGroupBox, QHBoxLayout, QLabel, QLineEdit, QMessageBox,
                               QPushButton, QTableWidget, QTableWidgetItem, QTabWidget, QTextEdit,
                               QVBoxLayout, QWidget)

from ..core import detect, naming, ocr
from ..core.detect import display_date
from ..core.ocr import SUPPORTED_EXTENSIONS
from ..core.security import format_aadhaar
from ..services.clients import (ClientError, ClientService, DeletedPAN, DocInput, DuplicatePAN, NameClash,
                                NewClient)
from ..services.context import AppContext, PermissionDenied
from ..services.export import ExportService
from .common import (DateEdit, badge, busy, confirm, danger, error, file_thumbnail, hbox, info, make_table,
                     open_path, pil_to_pixmap, primary, run_async, set_rows, warn)

FILE_FILTER = "Documents (" + " ".join(f"*{e}" for e in sorted(SUPPORTED_EXTENSIONS)) + ");;All files (*)"


# =================================================================== drop area / preview
class DropArea(QLabel):
    dropped = Signal(list)

    def __init__(self, text: str = "Drag and drop files here, or click Choose file", parent=None):
        super().__init__(text, parent)
        self.setAlignment(Qt.AlignCenter)
        self.setAcceptDrops(True)
        self.setMinimumSize(420, 300)
        self.setWordWrap(True)
        self.setStyleSheet("QLabel { border: 2px dashed #9fb3c8; border-radius: 8px; background: #fbfcfe;"
                           " color: #5f6b7a; }")

    def dragEnterEvent(self, e):
        if e.mimeData().hasUrls():
            e.acceptProposedAction()

    def dropEvent(self, e):
        paths = [u.toLocalFile() for u in e.mimeData().urls() if u.isLocalFile()]
        files = []
        for p in paths:
            pp = Path(p)
            if pp.is_dir():
                files += [str(x) for x in sorted(pp.iterdir()) if x.suffix.lower() in SUPPORTED_EXTENSIONS]
            elif pp.suffix.lower() in SUPPORTED_EXTENSIONS:
                files.append(p)
        if files:
            self.dropped.emit(files)

    def show_image(self, img):
        self.setPixmap(pil_to_pixmap(img, self.width() - 10, self.height() - 10))


def doc_type_combo(include_personal=True, include_business=True) -> QComboBox:
    cb = QComboBox()
    types = (naming.PERSONAL_TYPES if include_personal else []) + (naming.BUSINESS_TYPES if include_business else [])
    for t in types:
        cb.addItem(naming.DOC_DISPLAY_NAMES[t], t)
    return cb


def ask_replace_or_page(parent, display: str, count: int) -> str | None:
    box = QMessageBox(parent)
    box.setWindowTitle("Document already exists")
    box.setText(f"{display} already has {count} file(s) for this client.\n\n"
                "Replace: the old file is moved to the _ARCHIVE folder with the date-time added.\n"
                "Add as additional page: this file is saved as the next page (_2, _3 …).")
    rep = box.addButton("Replace", QMessageBox.AcceptRole)
    page = box.addButton("Add as additional page", QMessageBox.AcceptRole)
    box.addButton("Cancel", QMessageBox.RejectRole)
    box.exec()
    if box.clickedButton() is rep:
        return "replace"
    if box.clickedButton() is page:
        return "page"
    return None


def handle_aadhaar_relation(parent, svc: ClientService, code: str, fields: dict) -> None:
    """Fill empty DOB/gender/address from the Aadhaar, then spouse/father from its address prefix."""
    filled = svc.fill_from_aadhaar(code, fields)
    if filled:
        info(parent, "Filled from the Aadhaar (fields that were empty): " + ", ".join(filled))
    rel, name = fields.get("relation"), fields.get("relation_name")
    if not rel or not name:
        return
    client = svc.get(code)
    if rel == "WO":
        if client["spouse_name"] and client["spouse_name"].upper() == name.upper():
            return
        if confirm(parent, f"The Aadhaar address says W/O {name}.\n\nSave {name} as the Spouse's Name "
                           "(marked 'from Aadhaar')?", "Spouse's name from Aadhaar"):
            svc.set_spouse_from_aadhaar(code, name)
    elif rel == "CO":
        box = QMessageBox(parent)
        box.setWindowTitle("C/O name on Aadhaar")
        box.setText(f"The Aadhaar address says C/O {name}.\nC/O can mean husband or father. Who is this?")
        sp = box.addButton("Spouse", QMessageBox.AcceptRole)
        fa = box.addButton("Father", QMessageBox.AcceptRole)
        box.addButton("Ignore", QMessageBox.RejectRole)
        box.exec()
        if box.clickedButton() is sp:
            svc.set_spouse_from_aadhaar(code, name)
        elif box.clickedButton() is fa:
            svc.set_father_if_empty(code, name)
    elif rel in ("SO", "DO") and not client["father_name"]:
        svc.set_father_if_empty(code, name)


# =================================================================== add one document
class AddDocumentDialog(QDialog):
    def __init__(self, ctx: AppContext, code: str, preset_type: str | None = None,
                 business: bool | None = None, file_path: str | None = None, parent=None):
        super().__init__(parent)
        self.ctx, self.code = ctx, code
        self.svc = ClientService(ctx)
        self.client = self.svc.get(code)
        self.path: str | None = None
        self.rotation = 0
        self.text = ""
        self.fields: dict = {}
        self.user_chose_type = preset_type is not None
        self.setWindowTitle(f"Add document – {self.client['full_name'].title()} ({code})")
        lay = QHBoxLayout(self)

        left = QVBoxLayout()
        self.drop = DropArea()
        self.drop.dropped.connect(lambda files: self.load(files[0]))
        left.addWidget(self.drop)
        choose = QPushButton("Choose file…")
        choose.clicked.connect(self.choose)
        rl = QPushButton("⟲ Rotate left")
        rr = QPushButton("⟳ Rotate right")
        rescan = QPushButton("Rescan")
        rl.clicked.connect(lambda: self.rotate(-90))
        rr.clicked.connect(lambda: self.rotate(90))
        rescan.clicked.connect(self.scan)
        left.addLayout(hbox(choose, rl, rr, rescan))
        self.status = QLabel("")
        self.status.setObjectName("muted")
        self.status.setWordWrap(True)
        left.addWidget(self.status)
        lay.addLayout(left, 3)

        right = QVBoxLayout()
        form = QFormLayout()
        self.type = doc_type_combo(business is not True, business is not False)
        if preset_type:
            i = self.type.findData(preset_type)
            if i >= 0:
                self.type.setCurrentIndex(i)
        self.type.currentIndexChanged.connect(self._type_changed)
        self.type.activated.connect(lambda _: setattr(self, "user_chose_type", True))
        self.confidence = QLabel("")
        self.confidence.setObjectName("muted")
        self.desc = QLineEdit()
        self.desc.setPlaceholderText("e.g. Trade License, IEC, Partnership Deed")
        self.number = QLineEdit()
        self.trade = QLineEdit()
        self.issue = DateEdit()
        self.reg = DateEdit()
        self.expiry = DateEdit()
        self.name_on_doc = QLabel("")
        form.addRow("Document type", self.type)
        form.addRow("", self.confidence)
        form.addRow("Description", self.desc)
        form.addRow("Document number", self.number)
        form.addRow("Trade name", self.trade)
        form.addRow("Issue date", self.issue)
        form.addRow("Registration date", self.reg)
        form.addRow("Expiry / valid till", self.expiry)
        form.addRow("Name on document", self.name_on_doc)
        self.form = form
        right.addLayout(form)
        self.preview_name = QLabel("")
        self.preview_name.setWordWrap(True)
        right.addWidget(self.preview_name)
        right.addStretch(1)
        bb = QDialogButtonBox()
        self.save_btn = primary("Save document")
        self.save_btn.setEnabled(False)
        bb.addButton(self.save_btn, QDialogButtonBox.AcceptRole)
        bb.addButton(QDialogButtonBox.Cancel)
        self.save_btn.clicked.connect(self.save)
        bb.rejected.connect(self.reject)
        right.addWidget(bb)
        lay.addLayout(right, 2)
        self.desc.textChanged.connect(self._update_name_preview)
        self.resize(1050, 560)
        self._type_changed()
        if file_path:
            QTimer.singleShot(50, lambda: self.load(file_path))

    # ---- form visibility
    def _row(self, widget, visible: bool):
        self.form.setRowVisible(widget, visible)

    def _type_changed(self, *_):
        t = self.type.currentData()
        self._row(self.desc, t in naming.OTHER_TYPES)
        self._row(self.expiry, t in naming.EXPIRY_TYPES or t in naming.OTHER_TYPES)
        self._row(self.issue, t in ("PASSPORT", "DL", "OTHER_PERSONAL", "OTHER_BUSINESS"))
        self._row(self.reg, t in naming.BUSINESS_TYPES)
        self._row(self.trade, t in naming.BUSINESS_TYPES)
        self._update_name_preview()

    def _update_name_preview(self):
        t = self.type.currentData()
        if not self.path:
            self.preview_name.setText("")
            return
        label = naming.doc_label(t, self.desc.text() or "Document", self.ctx.db.labels())
        name = naming.file_name(label, naming.first_name(self.client["full_name"]), self.code,
                                Path(self.path).suffix, self.svc.include_code())
        self.preview_name.setText(f"Will be saved as: <b>{name}</b>")

    # ---- loading and OCR
    def choose(self):
        f, _ = QFileDialog.getOpenFileName(self, "Choose document", "", FILE_FILTER)
        if f:
            self.load(f)

    def load(self, path: str):
        self.path = path
        self.rotation = 0
        self.save_btn.setEnabled(True)
        self.scan()

    def rotate(self, deg: int):
        if self.path:
            self.rotation = (self.rotation + deg) % 360
            self.scan()

    def scan(self):
        if not self.path:
            return
        self.status.setText("Reading the document (offline OCR)…")
        busy(True)
        run_async(ocr.run, self._scanned, self._scan_failed, self.path, self.rotation)

    def _scan_failed(self, msg):
        busy(False)
        self.status.setText(msg)

    def _scanned(self, result: ocr.OCRResult):
        busy(False)
        if result.images:
            self.drop.show_image(result.images[0])
        self.text = result.text
        if result.error:
            self.status.setText(result.error + " You can still choose the type and save the file.")
            return
        det = detect.detect(result.text)
        chosen = self.type.currentData()
        if det.doc_type and not self.user_chose_type:
            i = self.type.findData(det.doc_type)
            if i >= 0:
                self.type.setCurrentIndex(i)
            self.confidence.setText(f"Detected: {naming.DOC_DISPLAY_NAMES[det.doc_type]} "
                                    f"({det.confidence}% confident) – change it if wrong")
        elif det.doc_type and det.doc_type != chosen:
            mismatch = detect.type_mismatch(chosen, result.text)
            if mismatch:
                self.confidence.setText(f"⚠ This looks like a {naming.DOC_DISPLAY_NAMES[mismatch]}, "
                                        f"not {naming.DOC_DISPLAY_NAMES[chosen]}.")
                warn(self, f"This looks like a {naming.DOC_DISPLAY_NAMES[mismatch]}, "
                           f"not {naming.DOC_DISPLAY_NAMES[chosen]}. Check the document type.")
        elif not det.doc_type:
            self.confidence.setText("Type not recognised – choose it from the list.")
        fields = detect.extract(self.type.currentData(), result.text)
        self.fields = fields
        number = fields.get("doc_number") or fields.get("aadhaar") or fields.get("pan") or ""
        if self.type.currentData() == "AADHAAR" and number:
            number = format_aadhaar(number)
        self.number.setText(number)
        self.trade.setText(fields.get("trade_name", ""))
        self.issue.set_iso(fields.get("issue_date"))
        self.expiry.set_iso(fields.get("expiry_date"))
        self.reg.set_iso(fields.get("registration_date"))
        self.name_on_doc.setText(fields.get("name_on_document") or fields.get("name") or
                                 fields.get("full_name") or "")
        self.status.setText("Check the details on the right, correct anything that is wrong, then Save.")
        self._update_name_preview()

    # ---- save
    def save(self):
        if not self.path:
            return
        t = self.type.currentData()
        if t in naming.OTHER_TYPES and not self.desc.text().strip():
            warn(self, "Type a short description for this Other document.")
            return
        for de, label in ((self.issue, "Issue date"), (self.expiry, "Expiry date"), (self.reg, "Registration date")):
            if de.text().strip() and not detect.parse_date(de.text()):
                warn(self, f"{label} must be DD/MM/YYYY.")
                return
        number = self.number.text().strip()
        if t == "AADHAAR":
            number = "".join(ch for ch in number if ch.isdigit())
            if number and not detect.verhoeff_valid(number):
                if not confirm(self, "The Aadhaar number does not pass the checksum (it may be misread). "
                                     "Save anyway?"):
                    return
        doc = DocInput(t, self.path, description=self.desc.text().strip(), doc_number=number,
                       trade_name=self.trade.text().strip(), issue_date=self.issue.iso(),
                       expiry_date=self.expiry.iso(), registration_date=self.reg.iso(),
                       source="OCR" if self.text else "Manual", name_on_document=self.name_on_doc.text())
        try:
            pc = self.svc.precheck(self.code, doc)
            if pc.warnings and not confirm(self, "\n\n".join(pc.warnings) + "\n\nSave anyway?", "Please check"):
                return
            mode = "new"
            if pc.existing_files:
                mode = ask_replace_or_page(self, naming.DOC_DISPLAY_NAMES[t], pc.existing_files)
                if not mode:
                    return
            name = self.svc.add_document(self.code, doc, mode)
        except (ClientError, PermissionDenied) as exc:
            warn(self, str(exc))
            return
        except Exception as exc:
            self.ctx.log.exception("add document failed")
            error(self, exc)
            return
        if t == "AADHAAR":
            handle_aadhaar_relation(self, self.svc, self.code, detect.extract("AADHAAR", self.text)
                                    if self.text else {})
        info(self, f"Saved as {name}")
        self.accept()


# =================================================================== bulk upload
class BulkUploadDialog(QDialog):
    """Drop many files for one client; review detected types before saving."""

    def __init__(self, ctx: AppContext, code: str, files: list[str] | None = None, parent=None):
        super().__init__(parent)
        self.ctx, self.code = ctx, code
        self.svc = ClientService(ctx)
        self.items: list[dict] = []
        self.setWindowTitle(f"Add many files – client {code}")
        lay = QVBoxLayout(self)
        self.drop = DropArea("Drop several files or a whole folder here")
        self.drop.setMinimumSize(400, 110)
        self.drop.dropped.connect(self.add_files)
        lay.addWidget(self.drop)
        pick = QPushButton("Choose files…")
        pick.clicked.connect(self.choose)
        lay.addLayout(hbox(pick))
        self.table = QTableWidget(0, 4)
        self.table.setHorizontalHeaderLabels(["File", "Detected type", "Number", "Description (Other)"])
        self.table.horizontalHeader().setStretchLastSection(True)
        lay.addWidget(self.table)
        self.status = QLabel("")
        lay.addWidget(self.status)
        bb = QDialogButtonBox()
        self.save_btn = primary("Save all")
        bb.addButton(self.save_btn, QDialogButtonBox.AcceptRole)
        bb.addButton(QDialogButtonBox.Cancel)
        self.save_btn.clicked.connect(self.save)
        bb.rejected.connect(self.reject)
        lay.addWidget(bb)
        self.resize(900, 560)
        if files:
            QTimer.singleShot(50, lambda: self.add_files(files))

    def choose(self):
        files, _ = QFileDialog.getOpenFileNames(self, "Choose documents", "", FILE_FILTER)
        if files:
            self.add_files(files)

    def add_files(self, files: list[str]):
        busy(True)
        self.status.setText(f"Reading {len(files)} file(s)…")

        def work(paths):
            out = []
            for p in paths:
                r = ocr.run(p)
                det = detect.detect(r.text) if not r.error else detect.Detection(None, 0)
                out.append({"path": p, "type": det.doc_type, "fields": det.fields, "text": r.text})
            return out

        run_async(work, self._done, lambda m: (busy(False), warn(self, m)), files)

    def _done(self, results):
        busy(False)
        for res in results:
            row = self.table.rowCount()
            self.table.insertRow(row)
            self.table.setItem(row, 0, QTableWidgetItem(Path(res["path"]).name))
            cb = doc_type_combo()
            cb.insertItem(0, "— choose —", None)
            i = cb.findData(res["type"]) if res["type"] else 0
            cb.setCurrentIndex(max(i, 0))
            self.table.setCellWidget(row, 1, cb)
            f = res["fields"]
            num = f.get("doc_number") or f.get("aadhaar") or f.get("pan") or ""
            self.table.setItem(row, 2, QTableWidgetItem(num))
            self.table.setItem(row, 3, QTableWidgetItem(""))
            self.items.append(res)
        self.table.resizeColumnsToContents()
        self.status.setText("Check each detected type, then Save all. Files of the same type are saved as pages.")

    def save(self):
        saved, problems = 0, []
        seen: dict[tuple, int] = {}
        for row, res in enumerate(self.items):
            t = self.table.cellWidget(row, 1).currentData()
            if not t:
                problems.append(f"{Path(res['path']).name}: no type chosen – skipped")
                continue
            desc = (self.table.item(row, 3).text() or "").strip()
            if t in naming.OTHER_TYPES and not desc:
                problems.append(f"{Path(res['path']).name}: Other documents need a description – skipped")
                continue
            number = (self.table.item(row, 2).text() or "").strip()
            if t == "AADHAAR":
                number = "".join(ch for ch in number if ch.isdigit())
            doc = DocInput(t, res["path"], description=desc, doc_number=number,
                           expiry_date=res["fields"].get("expiry_date", ""),
                           issue_date=res["fields"].get("issue_date", ""),
                           trade_name=res["fields"].get("trade_name", ""))
            try:
                pc = self.svc.precheck(self.code, doc)
                if pc.duplicate_file:
                    problems.append(f"{Path(res['path']).name}: already saved as {pc.duplicate_file} – skipped")
                    continue
                key = (t, desc.upper())
                mode = "page" if (pc.existing_files and key in seen) else "new"
                if pc.existing_files and key not in seen:
                    mode = ask_replace_or_page(self, naming.DOC_DISPLAY_NAMES[t], pc.existing_files)
                    if not mode:
                        continue
                self.svc.add_document(self.code, doc, mode)
                seen[key] = seen.get(key, 0) + 1
                saved += 1
                if t == "AADHAAR":
                    handle_aadhaar_relation(self, self.svc, self.code, detect.extract("AADHAAR", res["text"]))
            except Exception as exc:
                problems.append(f"{Path(res['path']).name}: {exc}")
        msg = f"{saved} file(s) saved."
        if problems:
            msg += "\n\n" + "\n".join(problems)
        info(self, msg)
        self.accept()


# =================================================================== new client
class NewClientDialog(QDialog):
    open_existing = Signal(str)

    def __init__(self, ctx: AppContext, parent=None):
        super().__init__(parent)
        self.ctx = ctx
        self.svc = ClientService(ctx)
        self.pan_path: str | None = None
        self.created_code: str | None = None
        self.reuse_deleted = True
        self.setWindowTitle("New client")
        lay = QVBoxLayout(self)
        top = QLabel("Upload the PAN card first. If the copy is not available, enter the details manually – "
                     "the client will show 'PAN copy pending' until it is uploaded.")
        top.setWordWrap(True)
        lay.addWidget(top)
        self.btn_upload = primary("Upload PAN card…")
        self.btn_manual = QPushButton("Enter details manually")
        self.btn_upload.clicked.connect(self.choose_pan)
        self.btn_manual.clicked.connect(self.manual)
        lay.addLayout(hbox(self.btn_upload, self.btn_manual))

        body = QHBoxLayout()
        self.drop = DropArea("Drop the PAN card here")
        self.drop.dropped.connect(lambda f: self.load_pan(f[0]))
        body.addWidget(self.drop, 3)
        form_box = QWidget()
        form = QFormLayout(form_box)
        self.pan = QLineEdit()
        self.pan.setMaxLength(10)
        self.pan.textChanged.connect(lambda t: self.pan.setText(t.upper()) if t != t.upper() else None)
        self.name = QLineEdit()
        self.father = QLineEdit()
        self.relation = QComboBox()
        for r in ("SO", "DO", "WO"):
            self.relation.addItem(r, r)
        rel_note = QLabel("Used in the folder name only if another client has the same name")
        rel_note.setObjectName("muted")
        rel_note.setWordWrap(True)
        self.dob = DateEdit()
        self.gender = QComboBox()
        self.gender.addItems(["", "Male", "Female", "Other"])
        self.spouse = QLineEdit()
        self.aadhaar = QLineEdit()
        self.aadhaar.setPlaceholderText("12 digits")
        self.address = QTextEdit()
        self.address.setFixedHeight(56)
        self.mobile = QLineEdit()
        self.mobile.setPlaceholderText("10 digits")
        self.email = QLineEdit()
        self.consent = QCheckBox("KYC consent received from the client")
        form.addRow(QLabel("<b>As per PAN</b>"))
        form.addRow("PAN number *", self.pan)
        form.addRow("Full name *", self.name)
        form.addRow("Father's name", self.father)
        form.addRow("Relation", self.relation)
        form.addRow("", rel_note)
        form.addRow("Date of birth", self.dob)
        form.addRow(QLabel("<b>Aadhaar and contact</b>"))
        form.addRow("Aadhaar number", self.aadhaar)
        form.addRow("Gender", self.gender)
        form.addRow("Address", self.address)
        form.addRow("Spouse's name", self.spouse)
        form.addRow("Mobile number", self.mobile)
        form.addRow("Email ID", self.email)
        form.addRow("", self.consent)
        body.addWidget(form_box, 2)
        lay.addLayout(body)
        self.status = QLabel("")
        self.status.setObjectName("muted")
        lay.addWidget(self.status)
        bb = QDialogButtonBox()
        self.save_btn = primary("Create client")
        bb.addButton(self.save_btn, QDialogButtonBox.AcceptRole)
        bb.addButton(QDialogButtonBox.Cancel)
        self.save_btn.clicked.connect(self.save)
        bb.rejected.connect(self.reject)
        lay.addWidget(bb)
        self.resize(1100, 640)

    def manual(self):
        self.pan_path = None
        self.drop.clear()
        self.drop.setText("Manual entry – no PAN copy.\nThe client will be flagged 'PAN copy pending'.")
        self.pan.setFocus()

    def choose_pan(self):
        f, _ = QFileDialog.getOpenFileName(self, "Choose the PAN card", "", FILE_FILTER)
        if f:
            self.load_pan(f)

    def load_pan(self, path: str):
        self.pan_path = path
        self.status.setText("Reading the PAN card…")
        busy(True)
        run_async(ocr.run, self._scanned, lambda m: (busy(False), self.status.setText(m)), path)

    def _scanned(self, r: ocr.OCRResult):
        busy(False)
        if r.images:
            self.drop.show_image(r.images[0])
        if r.error:
            self.status.setText(r.error + " Type the details from the card.")
            return
        det = detect.detect(r.text)
        if det.doc_type != "PAN":
            warn(self, "This does not look like a PAN card"
                 + (f" (it looks like a {naming.DOC_DISPLAY_NAMES[det.doc_type]})" if det.doc_type else "")
                 + ". Check the file, or type the PAN details.")
        f = detect.extract_pan(r.text)
        self.pan.setText(f.get("pan", ""))
        self.name.setText(f.get("full_name", ""))
        self.father.setText(f.get("father_name", ""))
        self.dob.set_iso(f.get("dob"))
        self.status.setText("Check every field against the card (OCR can be wrong), then Create client.")
        existing = self.svc.find_by_pan(self.pan.text()) if detect.valid_pan(self.pan.text()) else None
        if existing and not existing["deleted"]:  # a deleted client's PAN is simply reused
            self._duplicate(existing["code"], existing["full_name"])

    def _deleted(self, code: str, name: str) -> str | None:
        """Ask what to do with a PAN that belongs to a deleted client. Returns 'new', 'restore' or None."""
        box = QMessageBox(self)
        box.setWindowTitle("PAN of a deleted client")
        box.setText(f"This PAN belonged to {name.title()} (Code {code}), which was deleted and is in the "
                    "Recycle Bin.\n\n"
                    "Create as new client: a new code and folder are made; the deleted record stays in the "
                    "Recycle Bin.\n"
                    "Restore old client (Admin): brings back the old client with its code, folder and documents.")
        new_btn = box.addButton("Create as new client", QMessageBox.AcceptRole)
        restore_btn = box.addButton("Restore old client", QMessageBox.AcceptRole)
        box.addButton("Cancel", QMessageBox.RejectRole)
        box.exec()
        if box.clickedButton() is new_btn:
            return "new"
        if box.clickedButton() is restore_btn:
            try:
                self.svc.restore_client(code)
            except PermissionDenied:
                warn(self, "Only an Admin can restore a deleted client. Ask your Admin, or choose "
                           "'Create as new client'.")
                return None
            except ClientError as exc:
                warn(self, str(exc))
                return None
            info(self, f"Client {code} has been restored with its folder and documents.")
            self.open_existing.emit(code)
            self.reject()
            return "restore"
        return None

    def _duplicate(self, code: str, name: str):
        box = QMessageBox(self)
        box.setWindowTitle("PAN already exists")
        box.setText(f"PAN already exists – Client: {name.title()}, Code: {code}\n\nNothing has been saved.")
        open_btn = box.addButton("Open existing client", QMessageBox.AcceptRole)
        box.addButton("Close", QMessageBox.RejectRole)
        box.exec()
        if box.clickedButton() is open_btn:
            self.open_existing.emit(code)
            self.reject()

    def save(self):
        data = NewClient(pan=self.pan.text(), full_name=self.name.text(), father_name=self.father.text(),
                         relation=self.relation.currentData(), spouse_name=self.spouse.text().strip(),
                         dob=self.dob.iso(), gender=self.gender.currentText(),
                         address=self.address.toPlainText().strip(), aadhaar=self.aadhaar.text(),
                         mobile=self.mobile.text(), email=self.email.text().strip(),
                         consent=self.consent.isChecked(), pan_file=self.pan_path,
                         pan_source="OCR" if self.pan_path else "Manual")
        try:
            # A PAN that belonged to a deleted client is reused straight away (no prompt for now).
            # self._deleted() keeps the "Create new / Restore old" choice for a later version.
            code = self.svc.create_client(data, reuse_deleted=self.reuse_deleted)
        except DuplicatePAN as exc:
            self._duplicate(exc.code, exc.name)
            return
        except NameClash as exc:
            warn(self, str(exc))
            self.father.setFocus()
            return
        except ClientError as exc:
            warn(self, str(exc))
            return
        except Exception as exc:
            self.ctx.log.exception("create client failed")
            error(self, exc)
            return
        self.created_code = code
        c = self.svc.get(code)
        msg = f"Client created.\n\nCode: {code}\nFolder: {c['folder_name']}"
        if c["flag_names"]:
            msg += "\n\nPending: " + ", ".join(c["flag_names"])
        info(self, msg)
        self.accept()


# =================================================================== edit details
class EditDetailsDialog(QDialog):
    def __init__(self, ctx: AppContext, code: str, parent=None):
        super().__init__(parent)
        self.ctx, self.code = ctx, code
        self.svc = ClientService(ctx)
        c = self.svc.get(code, reveal_aadhaar=True)
        self.orig = c
        self.setWindowTitle(f"Edit details – {code}")
        form = QFormLayout(self)
        admin = bool(ctx.user and ctx.user.is_admin)
        self.name = QLineEdit(c["full_name"].title())
        self.pan = QLineEdit(c["pan"])
        self.father = QLineEdit((c["father_name"] or "").title())
        for w in (self.name, self.pan, self.father):
            w.setEnabled(admin)
        self.spouse = QLineEdit(c["spouse_name"] or "")
        self.dob = DateEdit()
        self.dob.set_iso(c["dob"])
        self.gender = QComboBox()
        self.gender.addItems(["", "Male", "Female", "Other"])
        self.gender.setCurrentText(c["gender"] or "")
        self.aadhaar = QLineEdit(format_aadhaar(c["aadhaar"]))
        self.address = QTextEdit(c["address"])
        self.address.setFixedHeight(60)
        self.mobile = QLineEdit(c["mobile"])
        self.email = QLineEdit(c["email"])
        self.consent = QCheckBox("KYC consent received")
        self.consent.setChecked(bool(c["consent"]))
        form.addRow("Full name (Admin only)", self.name)
        form.addRow("PAN (Admin only)", self.pan)
        form.addRow("Father's name (Admin only)", self.father)
        form.addRow("Spouse's name", self.spouse)
        form.addRow("Date of birth", self.dob)
        form.addRow("Gender", self.gender)
        form.addRow("Aadhaar number", self.aadhaar)
        form.addRow("Address", self.address)
        form.addRow("Mobile", self.mobile)
        form.addRow("Email", self.email)
        form.addRow("", self.consent)
        note = QLabel("The folder keeps its name and code even if the client's name is corrected.")
        note.setObjectName("muted")
        form.addRow(note)
        bb = QDialogButtonBox(QDialogButtonBox.Save | QDialogButtonBox.Cancel)
        bb.accepted.connect(self.save)
        bb.rejected.connect(self.reject)
        form.addRow(bb)
        self.resize(520, 520)

    def save(self):
        c = self.orig
        new = {
            "full_name": self.name.text().strip(), "pan": self.pan.text().strip().upper(),
            "father_name": self.father.text().strip(), "spouse_name": self.spouse.text().strip(),
            "dob": self.dob.iso(), "gender": self.gender.currentText(),
            "aadhaar": "".join(ch for ch in self.aadhaar.text() if ch.isdigit()),
            "address": self.address.toPlainText().strip(), "mobile": self.mobile.text().strip(),
            "email": self.email.text().strip(), "consent": self.consent.isChecked(),
        }
        old = {
            "full_name": c["full_name"].title(), "pan": c["pan"], "father_name": (c["father_name"] or "").title(),
            "spouse_name": c["spouse_name"] or "", "dob": c["dob"] or "", "gender": c["gender"] or "",
            "aadhaar": c["aadhaar"] or "", "address": c["address"] or "", "mobile": c["mobile"] or "",
            "email": c["email"] or "", "consent": bool(c["consent"]),
        }
        changes = {k: v for k, v in new.items() if v != old[k]}
        if "full_name" in changes and changes["full_name"].upper() == c["full_name"].upper():
            changes.pop("full_name")
        if not changes:
            self.reject()
            return
        try:
            self.svc.update_client(self.code, changes)
        except (ClientError, PermissionDenied) as exc:
            warn(self, str(exc))
            return
        self.accept()


# =================================================================== client view
class ClientDialog(QDialog):
    changed = Signal()

    def __init__(self, ctx: AppContext, code: str, parent=None):
        super().__init__(parent)
        self.ctx, self.code = ctx, code
        self.svc = ClientService(ctx)
        self.setWindowTitle(f"Client {code}")
        self.setAcceptDrops(True)
        self.lay = QVBoxLayout(self)
        self.header = QVBoxLayout()
        self.lay.addLayout(self.header)
        self.details = QGroupBox("Details")
        self.grid = QGridLayout(self.details)
        self.lay.addWidget(self.details)
        btns = []
        for text, fn in (("Edit details", self.edit), ("Show Aadhaar", self.show_aadhaar),
                         ("Change history", self.history), ("KYC summary PDF", self.summary),
                         ("Open folder", self.open_folder)):
            b = QPushButton(text)
            b.clicked.connect(fn)
            btns.append(b)
        if ctx.user and ctx.user.is_admin:
            d = danger("Delete client")
            d.clicked.connect(self.delete_client)
            btns.append(d)
        self.lay.addLayout(hbox(*btns))
        self.tabs = QTabWidget()
        self.tables = {}
        for key, title in (("personal", "Personal documents"), ("business", "Business documents")):
            w = QWidget()
            v = QVBoxLayout(w)
            t = make_table(["", "Document", "File name", "Number", "Expiry", "Uploaded by", "Uploaded on"])
            t.setSelectionMode(QTableWidget.ExtendedSelection)
            t.setIconSize(QSize(84, 52))
            t.doubleClicked.connect(self.open_selected)
            self.tables[key] = t
            add = primary("Add document")
            add.clicked.connect(lambda _=False, k=key: self.add_doc(k))
            many = QPushButton("Add many files / folder")
            many.clicked.connect(lambda _=False: self.add_many())
            op = QPushButton("Open")
            op.clicked.connect(self.open_selected)
            cp = QPushButton("Copy to…")
            cp.clicked.connect(lambda: self.copy_out(False))
            zp = QPushButton("Zip export")
            zp.clicked.connect(lambda: self.copy_out(True))
            row = [add, many, op, cp, zp]
            if ctx.user and ctx.user.is_admin:
                de = danger("Delete")
                de.clicked.connect(self.delete_docs)
                row.append(de)
            v.addLayout(hbox(*row))
            v.addWidget(t)
            self.tabs.addTab(w, title)
        self.show_archived = QCheckBox("Show archived files")
        self.show_archived.toggled.connect(self.refresh)
        self.lay.addWidget(self.tabs, 1)
        self.lay.addWidget(self.show_archived)
        self.aadhaar_label: QLabel | None = None
        self.resize(1150, 760)
        self.refresh()

    # ---- drag files straight onto the client
    def dragEnterEvent(self, e):
        if e.mimeData().hasUrls():
            e.acceptProposedAction()

    def dropEvent(self, e):
        files = [u.toLocalFile() for u in e.mimeData().urls() if u.isLocalFile()]
        if len(files) == 1 and Path(files[0]).is_file():
            self._run(AddDocumentDialog(self.ctx, self.code, file_path=files[0], parent=self))
        elif files:
            expanded = []
            for f in files:
                p = Path(f)
                expanded += ([str(x) for x in sorted(p.iterdir()) if x.suffix.lower() in SUPPORTED_EXTENSIONS]
                             if p.is_dir() else [f])
            self._run(BulkUploadDialog(self.ctx, self.code, expanded, parent=self))

    def _clear(self, layout):
        while layout.count():
            item = layout.takeAt(0)
            if item.widget():
                item.widget().deleteLater()
            elif item.layout():
                self._clear(item.layout())

    def refresh(self):
        try:
            c = self.svc.get(self.code)
        except ClientError as exc:
            warn(self, str(exc))
            self.reject()
            return
        self._clear(self.header)
        title = QLabel(f"{c['full_name'].title()}   ·   Code {self.code}   ·   PAN {c['pan']}")
        title.setObjectName("h1")
        self.header.addWidget(title)
        flags = [badge(f) for f in c["flag_names"]] or [badge("Complete", ok=True)]
        folder = QLabel(f"Folder: {c['folder_name']}")
        folder.setObjectName("muted")
        self.header.addLayout(hbox(*flags, folder))
        self._clear(self.grid)
        spouse = (c["spouse_name"] or "") + (" (from Aadhaar)" if c["spouse_source"] == "Aadhaar" else "")
        b = c["business"]
        pairs = [
            ("Father's name", (c["father_name"] or "").title()), ("Spouse's name", spouse.title() if spouse else "—"),
            ("Date of birth", display_date(c["dob"]) or "—"), ("Gender", c["gender"] or "—"),
            ("Aadhaar", c["aadhaar_display"] or "—"), ("Mobile", c["mobile"] or "—"),
            ("Email", c["email"] or "—"), ("KYC consent", "Yes, " + display_date(c["consent_date"])
                                           if c["consent"] else "No"),
            ("GSTIN", b.get("gstin") or "—"), ("Udyam", b.get("udyam_no") or "—"),
            ("Trade name", b.get("trade_name") or "—"), ("Address", c["address"] or "—"),
        ]
        for i, (k, v) in enumerate(pairs):
            r, col = divmod(i, 3)
            lk = QLabel(k)
            lk.setObjectName("muted")
            lv = QLabel(str(v))
            lv.setWordWrap(True)
            lv.setTextInteractionFlags(Qt.TextSelectableByMouse)
            if k == "Aadhaar":
                self.aadhaar_label = lv
            self.grid.addWidget(lk, r, col * 2)
            self.grid.addWidget(lv, r, col * 2 + 1)
        docs = self.svc.documents(self.code, include_archived=self.show_archived.isChecked())
        for key, types in (("personal", naming.PERSONAL_TYPES), ("business", naming.BUSINESS_TYPES)):
            t = self.tables[key]
            t.setRowCount(0)
            for d in [d for d in docs if d["doc_type"] in types]:
                row = t.rowCount()
                t.insertRow(row)
                icon_item = QTableWidgetItem()
                pm = file_thumbnail(self.svc.file_path(d))
                if pm:
                    icon_item.setIcon(QIcon(pm))
                icon_item.setData(Qt.UserRole, d["id"])
                t.setItem(row, 0, icon_item)
                name = naming.DOC_DISPLAY_NAMES.get(d["doc_type"], d["doc_type"])
                if d["description"]:
                    name += f" – {d['description']}"
                if d["page"]:
                    name += f" (page {d['page']})"
                if d["archived"]:
                    name += " [archived]"
                number = d["doc_number"] or ""
                if d["doc_type"] == "AADHAAR" and number:
                    number = "XXXX XXXX " + number[-4:]
                vals = [name, d["file_name"], number, display_date(d["expiry_date"]),
                        d["uploaded_by"] or "", (d["uploaded_on"] or "").replace("T", " ")[:16]]
                for i, v in enumerate(vals, start=1):
                    t.setItem(row, i, QTableWidgetItem(v))
                t.setRowHeight(row, 56)
            t.resizeColumnsToContents()
            t.setColumnWidth(0, 96)

    def _selected_ids(self) -> list[int]:
        t = self.tables["personal" if self.tabs.currentIndex() == 0 else "business"]
        rows = sorted({i.row() for i in t.selectedIndexes()})
        return [t.item(r, 0).data(Qt.UserRole) for r in rows]

    def _run(self, dlg):
        if dlg.exec():
            self.refresh()
            self.changed.emit()

    def add_doc(self, key):
        self._run(AddDocumentDialog(self.ctx, self.code, business=(key == "business"), parent=self))

    def add_many(self):
        self._run(BulkUploadDialog(self.ctx, self.code, parent=self))

    def open_selected(self, *_):
        ids = self._selected_ids()
        if not ids:
            return
        with self.ctx.db.read() as c:
            for i in ids[:5]:
                d = c.execute("SELECT * FROM documents WHERE id=?", (i,)).fetchone()
                path = self.svc.file_path(d)
                if path.exists():
                    open_path(path)
                    self.ctx.audit("document opened", self.code, naming.DOC_DISPLAY_NAMES.get(d["doc_type"], ""))
                else:
                    warn(self, f"{d['file_name']} is missing from the folder. Run the Folder check tool.")

    def open_folder(self):
        open_path(self.svc.folder(self.code))
        self.ctx.audit("folder opened", self.code)

    def copy_out(self, as_zip: bool):
        ids = self._selected_ids()
        if not ids:
            warn(self, "Select one or more documents first.")
            return
        d = QFileDialog.getExistingDirectory(self, "Copy to folder")
        if not d:
            return
        try:
            out = self.svc.copy_out(ids, d, as_zip)
            info(self, f"Copied to {out}\n\nCopies carry the client code in their names.")
        except Exception as exc:
            error(self, exc)

    def delete_docs(self):
        ids = self._selected_ids()
        if not ids or not confirm(self, f"Move {len(ids)} document(s) to the Recycle Bin? "
                                        "They can be restored for 30 days."):
            return
        try:
            for i in ids:
                self.svc.delete_document(i)
        except Exception as exc:
            error(self, exc)
        self.refresh()
        self.changed.emit()

    def delete_client(self):
        if not confirm(self, f"Move client {self.code} and the whole folder to the Recycle Bin?\n"
                             "It can be restored by an Admin for 30 days."):
            return
        try:
            self.svc.delete_client(self.code)
        except Exception as exc:
            error(self, exc)
            return
        self.changed.emit()
        self.accept()

    def edit(self):
        self._run(EditDetailsDialog(self.ctx, self.code, parent=self))

    def show_aadhaar(self):
        c = self.svc.get(self.code, reveal_aadhaar=True)
        if not c["aadhaar"]:
            info(self, "No Aadhaar number is saved for this client.")
            return
        self.ctx.audit("aadhaar viewed", self.code)
        if self.aadhaar_label:
            self.aadhaar_label.setText(c["aadhaar_display"])
            QTimer.singleShot(10_000, self.refresh)

    def history(self):
        rows = self.svc.history(self.code)
        dlg = QDialog(self)
        dlg.setWindowTitle(f"Change history – {self.code}")
        v = QVBoxLayout(dlg)
        t = make_table(["Date-time", "Field", "Old value", "New value", "Changed by"])
        set_rows(t, [[r["changed_on"].replace("T", " "), r["field"], r["old_value"], r["new_value"],
                      r["changed_by"]] for r in rows])
        v.addWidget(t)
        dlg.resize(760, 420)
        dlg.exec()

    def summary(self):
        path, _ = QFileDialog.getSaveFileName(self, "Save KYC summary", f"KYC_Summary_{self.code}.pdf", "PDF (*.pdf)")
        if path:
            try:
                open_path(ExportService(self.ctx).client_summary_pdf(self.code, path))
            except Exception as exc:
                error(self, exc)


# =================================================================== client list page
class ClientsPage(QWidget):
    def __init__(self, ctx: AppContext, main, parent=None):
        super().__init__(parent)
        self.ctx, self.main = ctx, main
        self.svc = ClientService(ctx)
        lay = QVBoxLayout(self)
        title = QLabel("Clients")
        title.setObjectName("h1")
        lay.addWidget(title)
        self.search = QLineEdit()
        self.search.setPlaceholderText("Search by name, code, PAN, mobile, GSTIN or Udyam number…")
        self.search.setClearButtonEnabled(True)
        self.timer = QTimer(self)
        self.timer.setSingleShot(True)
        self.timer.timeout.connect(self.refresh)
        self.search.textChanged.connect(lambda: self.timer.start(300))
        self.incomplete = QCheckBox("Pending items only")
        self.incomplete.toggled.connect(self.refresh)
        new = primary("New client")
        new.clicked.connect(self.main.new_client)
        lay.addLayout(hbox(self.search, self.incomplete, new, stretch_end=False))
        doc_cols = ["PAN", "Aadhaar", "Bank", "DL", "Voter", "Passport", "GST", "Udyam"]
        self.table = make_table(["Code", "Name", "Father's name", "PAN No."] + doc_cols + ["Status", "Pending"])
        self.table.doubleClicked.connect(self.open_selected)
        lay.addWidget(self.table, 1)
        self.count = QLabel("")
        self.count.setObjectName("muted")
        lay.addWidget(self.count)

    def refresh(self):
        rows = self.svc.search(self.search.text(), self.incomplete.isChecked())
        groups = [("PAN",), ("AADHAAR",), ("CANCELLED_CHEQUE", "PASSBOOK", "BANK_STATEMENT"), ("DL",),
                  ("VOTER_ID",), ("PASSPORT",), ("GST",), ("UDYAM",)]
        data = []
        for r in rows:
            ticks = ["✓" if any(t in r["documents"] for t in g) else "" for g in groups]
            data.append([r["code"], r["full_name"].title(), r["father_name"].title(), r["pan"], *ticks,
                         r["status"], ", ".join(r["flags"])])
        set_rows(self.table, data, [r["code"] for r in rows])
        for i in range(self.table.rowCount()):
            st = self.table.item(i, 12)
            if st and st.text() != "Complete":
                st.setForeground(Qt.darkRed)
        self.count.setText(f"{len(rows)} client(s)")

    def open_selected(self, *_):
        r = self.table.currentRow()
        if r >= 0:
            self.main.open_client(self.table.item(r, 0).data(Qt.UserRole))
