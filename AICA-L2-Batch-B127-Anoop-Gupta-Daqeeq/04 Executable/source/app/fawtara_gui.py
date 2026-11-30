"""Daqeeq (dqyq): Fawtara Master Data Control, desktop app (v3.0).

Tabs (v2.0)
  Analyse       load a customer, vendor or own-entity master; run the offline engine
  Dashboard     readiness, KPIs, charts; one-page steering committee PDF
  Findings      filter and search every finding, export a filtered workbook
  Duplicates    review duplicate clusters and plan merges
  Auto-Fix      approve safe corrections, export ERP update / corrected master
  VAT Check     verify VATINs on the OTA's official lookup page inside the app
  Cross-check   parties that are both customer and supplier; intercompany codes
  E-invoice XML validate invoices offline with the official OTA PINT OM rules
  Progress      compare runs: resolved, new, remaining; readiness trend
  Settings      thresholds, owners, theme, guided tour
  About         data protection (PDPL-Aligned), error catalogue

The OTA lookup page needs a CAPTCHA for every search, so verification is
assisted, not automated: the app fills the VATIN, you type the CAPTCHA and
press Verify on the OTA page, then record the outcome with one click.
"""

import json
import re
import sys
import time
import traceback
from datetime import date, datetime
from pathlib import Path

ROOT = Path(getattr(sys, "_MEIPASS", Path(__file__).resolve().parent.parent))
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(Path(__file__).resolve().parent))
PATCH = getattr(sys, "_daqeeq_patch", {})          # set by the launcher when a sealed patch is active
if PATCH.get("dir"):
    # keep the patch's code ahead of the copy built into the exe
    sys.path.insert(0, str(Path(PATCH["dir"]) / "app"))
    sys.path.insert(0, PATCH["dir"])

import pandas as pd  # noqa: E402
from openpyxl import Workbook  # noqa: E402
from openpyxl.styles import Alignment, Font, PatternFill  # noqa: E402
from openpyxl.utils import get_column_letter  # noqa: E402
from PySide6.QtCore import (QAbstractTableModel, QPoint, QPointF, QRect, QRectF, QSize, QUrlQuery, QDate, QModelIndex, QSortFilterProxyModel,  # noqa: E402
                            Qt, QThread, QTimer, QUrl, Signal)
from PySide6.QtGui import QBrush, QColor, QDesktopServices, QPainter, QPen, QFont, QGuiApplication, QIcon, QKeySequence, QPixmap, QShortcut  # noqa: E402
from PySide6.QtWidgets import (QSizePolicy, QDialog, QTreeWidget, QTreeWidgetItem, QToolButton, QToolTip, QAbstractItemView, QApplication, QButtonGroup, QCheckBox, QColorDialog, QComboBox,  # noqa: E402
                               QDateEdit, QFileDialog, QFormLayout, QInputDialog, QListWidget, QSpinBox, QScrollArea, QFrame, QGridLayout, QHBoxLayout,
                               QHeaderView, QLabel, QLineEdit, QMainWindow, QMessageBox, QProgressBar,
                               QPushButton, QSplitter, QStackedWidget, QTableView, QTabWidget,
                               QTableWidget, QTableWidgetItem, QVBoxLayout, QWidget)
from rapidfuzz import fuzz  # noqa: E402

try:
    from PySide6.QtWebEngineWidgets import QWebEngineView
    HAS_WEB = True
except Exception:          # QtWebEngine not installed: fall back to the system browser
    HAS_WEB = False

from fawtara_readiness import __version__  # noqa: E402
from fawtara_readiness import config  # noqa: E402
from fawtara_readiness.arabic import confidence, has_arabic, translate_name  # noqa: E402
from fawtara_readiness.catalogue import (CATALOGUE, CATEGORIES, DEFAULT_OWNERS, SEVERITY_ORDER,  # noqa: E402
                                         catalogue_rows, owner_of, set_owner_overrides)
from fawtara_readiness.engine import run as run_engine  # noqa: E402
from fawtara_readiness import history  # noqa: E402
from fawtara_readiness.autofix import corrected_master, erp_update_rows, propose_fixes  # noqa: E402
from fawtara_readiness.excel_rules import print_setup, sheet_link  # noqa: E402
from fawtara_readiness.loader import WrongFileError, guard_file, read_any, suggest_mapping  # noqa: E402
from fawtara_readiness import balances, crosscheck, einvoice, partycheck, refindex, tracker  # noqa: E402
from fawtara_readiness.steering import build_steering_pdf  # noqa: E402
from fawtara_readiness.security import mask_identifier  # noqa: E402
from themes import CUSTOM, THEME_NAMES, build_qss, colour_title_bar, theme  # noqa: E402
from fawtara_readiness.normalise import clean_vatin, name_key  # noqa: E402

APP_NAME = "Daqeeq"
APP_TAGLINE = "Fawtara Master Data Control"
OTA_URL = {"EN": "https://tms.taxoman.gov.om/portal/vatin-validation",
           "AR": "https://tms.taxoman.gov.om/portal/ar/vatin-validation"}
DEFAULT_OUT = Path.home() / "Documents" / "Daqeeq"
LEGACY_OUT = Path.home() / "Documents" / "Fawtara Readiness"
DATA_DIR = Path.home() / ".daqeeq"
SESSION_FILE = DEFAULT_OUT / "vat_check_session.csv"
ICON = ROOT / "app" / "assets" / "app_icon.png"

NAVY, TEAL, AMBER = "#0B2545", "#13A89E", "#F2A900"
SETTINGS_FILE = DEFAULT_OUT / "settings.json"
PHASES = {"Phase 1: 1 Apr 2027 (annual supplies above OMR 5 million)": date(2027, 4, 1),
          "Phase 2: 1 Oct 2027 (all other VAT-registered taxpayers)": date(2027, 10, 1)}
DEFAULT_SETTINGS = {"dormant_years": 3, "fuzzy": 92, "phase": next(iter(PHASES)), "minutes": 6,
                    "out_dir": str(DEFAULT_OUT), "owners": list(DEFAULT_OWNERS), "owner_map": {},
                    "theme": "Slate & Violet", "accent": "#7C3AED", "tour": True, "geometry": "",
                    "mappings": {}, "rcm_exempt": [], "user_name": "", "main_entity": ""}
OWNER_MAX = 60
SETTINGS = dict(DEFAULT_SETTINGS)


def load_settings():
    try:
        SETTINGS.update(json.loads(SETTINGS_FILE.read_text(encoding="utf-8")))
    except (OSError, ValueError):
        pass
    apply_settings()


def apply_settings():
    # owners: keep the list and the assignments consistent, then apply to the engine
    owners = [o for o in dict.fromkeys(str(x).strip() for x in SETTINGS.get("owners") or []) if o]
    omap = {k: v for k, v in (SETTINGS.get("owner_map") or {}).items() if k in CATALOGUE and v}
    for v in omap.values():
        if v not in owners:
            owners.append(v)
    SETTINGS["owners"] = owners or list(DEFAULT_OWNERS)
    SETTINGS["owner_map"] = omap
    set_owner_overrides(omap)
    config.DORMANT_YEARS = int(SETTINGS["dormant_years"])
    config.FUZZY_NAME_THRESHOLD = int(SETTINGS["fuzzy"])
    if SETTINGS["phase"] not in PHASES:
        SETTINGS["phase"] = next(iter(PHASES))
    if SETTINGS.get("theme") not in THEME_NAMES:
        SETTINGS["theme"] = "Slate & Violet"
    config.INTERMEDIARY_EXEMPT_COUNTRIES = set(SETTINGS.get("rcm_exempt") or [])
    config.MAIN_ENTITY = str(SETTINGS.get("main_entity") or "").strip()
    T.clear()
    T.update(theme(SETTINGS["theme"], SETTINGS.get("accent")))


def migrate_legacy():
    """First start of v3: carry over settings, owner list, history and VAT sessions from v2's folder."""
    if DEFAULT_OUT.exists() or not LEGACY_OUT.exists():
        return False
    import shutil
    try:
        shutil.copytree(LEGACY_OUT, DEFAULT_OUT, dirs_exist_ok=True)
        sf = DEFAULT_OUT / "settings.json"
        if sf.exists():
            d = json.loads(sf.read_text(encoding="utf-8"))
            if d.get("out_dir") in (str(LEGACY_OUT), ""):
                d["out_dir"] = str(DEFAULT_OUT)
            sf.write_text(json.dumps(d, indent=2), encoding="utf-8")
        return True
    except (OSError, ValueError):
        return False


def save_settings():
    try:
        SETTINGS_FILE.parent.mkdir(parents=True, exist_ok=True)
        SETTINGS_FILE.write_text(json.dumps(SETTINGS, indent=2), encoding="utf-8")
        return True
    except OSError:
        return False


T = theme("Slate & Violet")          # current screen theme (Excel / PDF keep the navy house style)
SEV_COLORS = {"Critical": "#F4CCCC", "High": "#FCE5CD", "Medium": "#FFF2CC", "Low": "#E2EFDA"}
KIND_COLORS = {"Auto": "#E2EFDA", "Review": "#FFF2CC"}
DECISION_COLORS = {"Merge confirmed": "#D9F2E6", "Not duplicates": "#E2E8F0", "Pending": "#FFFFFF"}
STATUS_COLORS = {"Verified - name matches": "#D9F2E6", "Verified - name differs": "#FFF2CC",
                 "Not found / invalid": "#F4CCCC"}

def qss():
    return build_qss(T)


# --------------------------------------------------------------------------- helpers
def card():
    f = QFrame()
    f.setObjectName("Card")
    return f


def label(text, obj=None, wrap=False):
    lb = QLabel(text)
    if obj:
        lb.setObjectName(obj)
    lb.setWordWrap(wrap)
    return lb


def open_path(p):
    QDesktopServices.openUrl(QUrl.fromLocalFile(str(p)))


def vat_format(v):
    """(ok, message) for an Oman VATIN, format only."""
    raw = "" if v is None else str(v)
    c = clean_vatin(raw)
    if not c:
        return False, "Blank"
    if config.VATIN_DUMMY_PATTERN.match(c):
        return False, "Dummy / placeholder"
    if not c.startswith("OM"):
        return False, "Must start with OM"
    if len(c) != 12:
        return False, f"Length {len(c)} (expected 12: OM + 10 digits, IBR-003-OM)"
    if not config.VATIN_PATTERN.match(c):
        return False, "Invalid characters"
    if c != raw.strip():
        return True, "Valid after cleaning"
    return True, "Valid format"


def style_header(ws, row, n):
    for j in range(1, n + 1):
        c = ws.cell(row=row, column=j)
        c.fill = PatternFill("solid", fgColor="1F3864")
        c.font = Font(color="FFFFFF", bold=True)
        c.alignment = Alignment(wrap_text=True, vertical="center")


class PandasModel(QAbstractTableModel):
    def __init__(self, df=None, color_col=None, colors=None):
        super().__init__()
        self.color_col, self.colors = color_col, colors or {}
        self.set_df(df if df is not None else pd.DataFrame())

    def set_df(self, df):
        self.beginResetModel()
        self.df = df.reset_index(drop=True)
        self._rows = [["" if pd.isna(v) else str(v) for v in r] for r in self.df.itertuples(index=False)]
        self._ci = list(self.df.columns).index(self.color_col) if self.color_col in self.df.columns else None
        self.endResetModel()

    def rowCount(self, parent=QModelIndex()):
        return len(self._rows)

    def columnCount(self, parent=QModelIndex()):
        return len(self.df.columns)

    def data(self, idx, role=Qt.DisplayRole):
        if not idx.isValid():
            return None
        v = self._rows[idx.row()][idx.column()]
        if role == Qt.ToolTipRole and getattr(self, "tips", None) and idx.column() in self.tips:
            t = self.tips[idx.column()]
            return t[idx.row()] if idx.row() < len(t) else v
        if role in (Qt.DisplayRole, Qt.ToolTipRole):
            return v
        if role in (Qt.BackgroundRole, Qt.ForegroundRole) and self._ci is not None:
            col = self.colors.get(self._rows[idx.row()][self._ci])
            if not col:
                return None
            return QColor(col) if role == Qt.BackgroundRole else QColor("#0F172A")
        return None

    def headerData(self, s, orient, role=Qt.DisplayRole):
        if role == Qt.DisplayRole:
            return str(self.df.columns[s]) if orient == Qt.Horizontal else str(s + 1)
        return None


class MultiFilter(QSortFilterProxyModel):
    def __init__(self):
        super().__init__()
        self.equals, self.text, self.text_cols = {}, "", []

    def set_filters(self, equals, text, text_cols):
        self.equals, self.text, self.text_cols = equals, text.lower().strip(), text_cols
        self.invalidateFilter()

    def filterAcceptsRow(self, r, parent):
        m = self.sourceModel()
        cols = list(m.df.columns)
        row = m._rows[r]
        for col, val in self.equals.items():
            if not val or col not in cols:
                continue
            cell = row[cols.index(col)]
            if (cell not in val) if isinstance(val, (tuple, set, list)) else (cell != val):
                return False
        if self.text:
            return any(self.text in row[cols.index(c)].lower() for c in self.text_cols if c in cols)
        return True


class InfoButton(QToolButton):
    """Small (i) beside a decision button: hover shows the explanation, click keeps it open."""

    def __init__(self, text, parent=None):
        super().__init__(parent)
        self.setText("i")
        self.setObjectName("Info")
        self.setToolTip(text)
        self.setCursor(Qt.PointingHandCursor)
        self.setFixedSize(20, 20)
        self._text = text
        self.clicked.connect(self._show)

    def _show(self):
        pop = QFrame(self, Qt.Popup)
        pop.setObjectName("InfoPop")
        lay = QVBoxLayout(pop)
        lay.setContentsMargins(12, 10, 12, 10)
        lab = QLabel(self._text)
        lab.setWordWrap(True)
        lab.setMaximumWidth(340)
        lay.addWidget(lab)
        pop.adjustSize()
        pop.move(self.mapToGlobal(QPoint(0, self.height() + 4)))
        pop.show()


def with_info(widget, text):
    box = QWidget()
    h = QHBoxLayout(box)
    h.setContentsMargins(0, 0, 0, 0)
    h.setSpacing(4)
    h.addWidget(widget, 1)
    h.addWidget(InfoButton(text))
    return box


def wrap_rows(view, max_rows=3000):
    """Wrap long text so it can be read in full (row heights grow); skipped on very large tables for speed."""
    view.setWordWrap(True)
    view.setTextElideMode(Qt.ElideNone)
    if view.model() is not None and view.model().rowCount() <= max_rows:
        view.resizeRowsToContents()


INFO = {
    "mask": "Creates a shareable copy: names and contacts become tokens; VAT, CR, Civil ID, passport and IBAN "
            "show only the last 4 characters. Use it for consultants, auditors and assessors.",
    "survivor": "Keep this record. The other records in the cluster are marked 'Merge into' this code in the "
                "merge plan.",
    "merge": "These records are the same party. In the merge plan the non-survivors are listed to merge into the "
             "survivor and then be blocked. Nothing changes in your ERP.",
    "notdup": "These records only look alike (for example different branches). They are marked 'Keep separate' "
              "in the merge plan and are not changed.",
    "balances": "Load a trial balance or AR/AP ageing (party code, entity, balance). In each cluster the code "
                "holding a balance becomes the survivor; if several codes hold balances they are flagged "
                "'Transfer balance before merge'. Only code, entity and balance are read.",
    "approve_auto": "Approves every mechanical fix with one right answer (spacing, VAT number format, country, "
                    "zone and identifier codes, IBAN spacing, phone, email). Review items stay unapproved.",
    "approve_sel": "Approves only the rows you selected. Approved rows go into the ERP update file and the "
                   "corrected master.",
    "erp": "Excel file with one row per party and only the approved new values, for your ERP team to upload. "
           "Nothing is written to the ERP by this app.",
    "corrected": "Your master with the approved fixes applied, so you can re-analyse it and see the findings fall.",
    "v_lookup": "Opens the OTA's official VAT lookup page for the selected row, with the VAT number already "
                "filled in. Type the CAPTCHA and press Search on the OTA page. Shortcut: Enter or double-click a row.",
    "v_capture": "Reads the registered name and effective date shown on the OTA result page and copies them into "
                 "the selected row, so you do not retype them. Check them before you record a status.",
    "v_translate": "Shows the Arabic name from the OTA page in English, to help you compare it with the English "
                   "name in your master. A reading aid only: nothing in your master is changed.",
    "v_match": "Verified - name matches: the OTA shows this VAT number as registered and the registered name matches "
               "your master. Nothing more is needed for this party. Shortcut Ctrl+1.",
    "v_differs": "Verified - name differs: the VAT number is registered, but the OTA's legal name differs from your "
                 "master. Update the legal name in the ERP to the OTA record, because e-invoices must carry the "
                 "registered name. Shortcut Ctrl+2.",
    "v_notfound": "Not found / invalid: the OTA has no registration for this VAT number, or it is not valid. Get the "
                  "correct VAT certificate from the party before issuing e-invoices, otherwise they will be "
                  "rejected. Shortcut Ctrl+3.",
    "del_runs": "Removes the ticked runs from the progress history and the trend chart, for example test runs "
                "on sample data. Your Excel reports and input files are not deleted.",
    "clear_runs": "Removes every run from the progress history so the readiness trend starts fresh, for example "
                  "before tracking your real go-live clean-up. Reports and input files are not deleted.",
    "patch_install": "Installs a Daqeeq patch file (.dqp) with the latest fixes, without a new exe. Daqeeq checks "
                     "the patch's digital seal first and refuses any file that was not made for this program or "
                     "has been changed. The patch is used from the next start.",
    "patch_remove": "Removes the installed patch and returns to the version built into this program, from the "
                    "next start. Use it if a patch causes a problem.",
    "main_entity": "When duplicate codes are equally complete and none holds a balance, the code used by this "
                   "entity is kept as the survivor. Leave blank if you have no main entity.",
    "own": "Optional: your group companies. Their VAT numbers identify intercompany parties so missing "
           "intercompany codes can be flagged.",
}


def table_view(model):
    tv = QTableView()
    tv.setModel(model)
    tv.setSelectionBehavior(QAbstractItemView.SelectRows)
    tv.setSelectionMode(QAbstractItemView.SingleSelection)
    tv.setAlternatingRowColors(False)
    tv.setSortingEnabled(True)
    tv.sortByColumn(-1, Qt.AscendingOrder)     # open in the data's own order; click a header to sort
    tv.verticalHeader().setVisible(False)
    tv.horizontalHeader().setStretchLastSection(True)
    tv.horizontalHeader().setSectionResizeMode(QHeaderView.Interactive)
    # Size columns from the first rows only: measuring all 44,000 findings froze the screen for seconds.
    tv.horizontalHeader().setResizeContentsPrecision(300)
    tv.verticalHeader().setDefaultSectionSize(tv.fontMetrics().height() + 10)
    return tv


# --------------------------------------------------------------------------- Analyse
class DropZone(QFrame):
    dropped = Signal(str)

    def __init__(self):
        super().__init__()
        self.setObjectName("Drop")
        self.setAcceptDrops(True)
        self.setMinimumHeight(130)
        lay = QVBoxLayout(self)
        self.text = label("Drag and drop a customer, vendor or own-entity master here\n"
                          "Excel (.xlsx, .xls) or CSV from your SAP or any other ERP")
        self.text.setAlignment(Qt.AlignCenter)
        self.text.setStyleSheet("font-size:10.5pt;")
        lay.addWidget(self.text)

    def _hover(self, on):
        self.setProperty("hover", "true" if on else "false")
        self.style().unpolish(self)
        self.style().polish(self)

    def dragEnterEvent(self, e):
        if e.mimeData().hasUrls():
            e.acceptProposedAction()
            self._hover(True)

    def dragLeaveEvent(self, e):
        self._hover(False)

    def dropEvent(self, e):
        self._hover(False)
        urls = e.mimeData().urls()
        if urls:
            self.dropped.emit(urls[0].toLocalFile())


class KpiCard(QFrame):
    def __init__(self, title, accent=None):
        super().__init__()
        self.setObjectName("Card")
        self.setMinimumWidth(170)
        lay = QVBoxLayout(self)
        lay.setContentsMargins(16, 12, 16, 12)
        self.t = label(title, "CardTitle")
        self.t.setWordWrap(True)
        self.v = label("-", "CardValue")
        if accent and accent not in (NAVY, TEAL):     # status colours stay; brand colours follow the theme
            self.v.setStyleSheet(f"color:{accent};")
        lay.addWidget(self.t)
        lay.addWidget(self.v)

    def set(self, value):
        self.v.setText(f"{value:,}" if isinstance(value, int) else str(value))


class FlowGrid(QWidget):
    """Cards that reflow into as many columns as fit (KPI tiles never push the window wider)."""

    def __init__(self, widgets, min_w=190, max_cols=6):
        super().__init__()
        self.widgets, self.min_w, self.max_cols, self._cols = list(widgets), min_w, max_cols, 0
        self.grid = QGridLayout(self)
        self.grid.setContentsMargins(0, 0, 0, 0)
        self.grid.setSpacing(10)
        self._place(min(self.max_cols, len(self.widgets)))

    def _place(self, cols):
        if cols == self._cols:
            return
        self._cols = cols
        for w in self.widgets:
            self.grid.removeWidget(w)
        for i, w in enumerate(self.widgets):
            self.grid.addWidget(w, i // cols, i % cols)
        for c in range(self.max_cols):
            self.grid.setColumnStretch(c, 1 if c < cols else 0)

    def minimumSizeHint(self):
        sh = super().minimumSizeHint()
        return QSize(self.min_w, sh.height())

    def resizeEvent(self, e):
        cols = max(1, min(self.max_cols, len(self.widgets), (e.size().width() + 10) // (self.min_w + 10)))
        self._place(cols)
        super().resizeEvent(e)


def header_signature(headers):
    return "|".join(sorted(" ".join(str(h).strip().lower().split()) for h in headers))


FIELD_LABELS = {
    "entity": "Entity / company", "customer_code": "Party code", "name_en": "Legal name (English)",
    "name_ar": "Legal name (Arabic)", "vatin": "VAT number", "cr_number": "CR number", "id_scheme": "Identifier type",
    "id_value": "Identifier value", "party_type": "Party type", "country": "Country", "zone": "Zone",
    "governorate": "Governorate", "city": "City", "address": "Address line 1", "address_line2": "Address line 2",
    "address_line3": "Address line 3", "postal_code": "Post code", "phone": "Phone", "email": "Email",
    "created_date": "Created date", "last_txn_date": "Last transaction date", "status": "Status", "iban": "IBAN",
    "bank_country": "Bank country", "reverse_charge": "Reverse charge", "wht_treatment": "WHT treatment",
    "intercompany": "Intercompany code", "beneficiary_swift": "Beneficiary SWIFT/BIC",
    "intermediary_bank": "Intermediary bank", "intermediary_swift": "Intermediary SWIFT/BIC",
}
VENDOR_ONLY = {"iban", "bank_country", "reverse_charge", "wht_treatment", "beneficiary_swift", "intermediary_bank",
               "intermediary_swift"}


class ColumnMappingDialog(QDialog):
    NOT = "(not in my file)"

    def __init__(self, parent, headers, sample, auto, master_type, reason=""):
        super().__init__(parent)
        self.setWindowTitle("Column mapping")
        self.mapping, self.save_name = {}, ""
        scr = QGuiApplication.primaryScreen().availableGeometry()
        self.resize(min(900, int(scr.width() * 0.8)), min(760, int(scr.height() * 0.85)))
        lay = QVBoxLayout(self)
        lay.addWidget(label("Match your columns to Daqeeq's fields", "Section"))
        if reason:
            lay.addWidget(label(reason, "Hint", wrap=True))
        lay.addWidget(label("Required: at least two of Legal name, VAT number and Party code. Fields marked * matter "
                            "most for Fawtara. Columns you do not map are not loaded.", "PageSub", wrap=True))
        sa = QScrollArea()
        sa.setWidgetResizable(True)
        body = QWidget()
        grid = QGridLayout(body)
        grid.setColumnStretch(2, 1)
        self.boxes = {}
        star = {"name_en", "vatin", "customer_code", "party_type", "country", "zone", "city", "address",
                "address_line2", "address_line3", "postal_code", "phone"}
        fields = [f for f in FIELD_LABELS if master_type == "Vendor" or f not in VENDOR_ONLY]
        for r, f in enumerate(fields):
            grid.addWidget(QLabel(FIELD_LABELS[f] + (" *" if f in star else "")), r, 0)
            cb = QComboBox()
            cb.addItems([self.NOT] + list(headers))
            if auto.get(f) in headers:
                cb.setCurrentText(auto[f])
            ex = QLabel()
            ex.setObjectName("PageSub")

            def upd(_=None, cb=cb, ex=ex):
                col = cb.currentText()
                if col == self.NOT or sample is None or col not in sample.columns:
                    ex.setText("")
                else:
                    vals = [str(v) for v in sample[col].tolist() if str(v) not in ("", "nan")][:3]
                    ex.setText("e.g. " + ";  ".join(v[:28] for v in vals))
            cb.currentIndexChanged.connect(upd)
            upd()
            grid.addWidget(cb, r, 1)
            grid.addWidget(ex, r, 2)
            self.boxes[f] = cb
        sa.setWidget(body)
        lay.addWidget(sa, 1)
        row = QHBoxLayout()
        self.name = QLineEdit()
        self.name.setPlaceholderText("Save as, for example SAP FBL5N export (leave blank for this file only)")
        row.addWidget(self.name, 1)
        ok = QPushButton("Use this mapping")
        ok.setObjectName("Primary")
        ok.clicked.connect(self._ok)
        cancel = QPushButton("Cancel")
        cancel.clicked.connect(self.reject)
        row.addWidget(ok)
        row.addWidget(cancel)
        lay.addLayout(row)
        self.err = label("", "BadgeBad")
        self.err.setVisible(False)
        lay.addWidget(self.err)

    def _ok(self):
        m = {f: ("" if cb.currentText() == self.NOT else cb.currentText()) for f, cb in self.boxes.items()}
        used = [v for v in m.values() if v]
        if sum(1 for f in ("name_en", "vatin", "customer_code") if m.get(f)) < 2:
            self.err.setText("Map at least two of Legal name, VAT number and Party code.")
            self.err.setVisible(True)
            return
        if len(used) != len(set(used)):
            self.err.setText("One of your columns is mapped to two fields. Each column can be used once.")
            self.err.setVisible(True)
            return
        self.mapping, self.save_name = m, self.name.text().strip()
        self.accept()


class Worker(QThread):
    done = Signal(dict)
    failed = Signal(str)
    stage = Signal(int, int, str)

    def __init__(self, kwargs):
        super().__init__()
        self.kwargs = kwargs

    def run(self):
        try:
            self.done.emit(run_engine(progress=lambda n, tot, txt: self.stage.emit(n, tot, txt), **self.kwargs))
        except WrongFileError as e:
            self.failed.emit(f"WRONGFILE:{e}")
        except Exception as e:  # noqa: BLE001
            self.failed.emit(f"{e}\n\n{traceback.format_exc(limit=3)}")


class AnalysePage(QWidget):
    analysed = Signal(dict)

    def __init__(self):
        super().__init__()
        self.input_path, self.result, self.worker = None, None, None
        self.before_run, self.mapping_file = None, None
        outer = QVBoxLayout(self)
        outer.setContentsMargins(28, 22, 28, 22)
        outer.setSpacing(14)
        outer.addWidget(label("Analyse master data", "PageTitle"))
        outer.addWidget(label("Runs fully offline. Network access is blocked while the analysis runs.", "PageSub"))

        top = QHBoxLayout()
        left = card()
        ll = QVBoxLayout(left)
        self.drop = DropZone()
        self.drop.dropped.connect(self.set_file)
        ll.addWidget(self.drop)
        row = QHBoxLayout()
        b = QPushButton("Browse for file...")
        b.clicked.connect(self.browse)
        row.addWidget(b)
        self.file_lbl = label("No file selected", "PageSub")
        row.addWidget(self.file_lbl, 1)
        self.map_btn = QPushButton("Review column mapping")
        self.map_btn.setVisible(False)
        self.map_btn.clicked.connect(lambda: self.edit_mapping(force=True))
        row.addWidget(self.map_btn)
        ll.addLayout(row)
        top.addWidget(left, 3)

        right = card()
        form = QFormLayout(right)
        form.setContentsMargins(16, 14, 16, 14)
        self.entity = QLineEdit("ENTITY-1")
        self.entity.setToolTip("Used only when the file has no Entity column")
        self.mtype = QComboBox()
        self.mtype.addItems(["Customer", "Vendor", "Own entity"])
        self.mtype.setToolTip("Customer = buyer rules (IBR-016/019-OM). Vendor = supplier, bank and tax rules. "
                              "Own entity = your group companies as seller (IBR-006/010/011-OM).")
        self.asof = QDateEdit(QDate.currentDate())
        self.asof.setCalendarPopup(True)
        self.asof.setDisplayFormat("dd-MMM-yyyy")
        self.mask = QCheckBox("Masked output (shareable)")
        self.mask_box = with_info(self.mask, INFO["mask"])
        out_row = QHBoxLayout()
        self.out = QLineEdit(str(DEFAULT_OUT))
        ob = QPushButton("...")
        ob.setObjectName("Tiny")
        ob.setFixedWidth(36)
        ob.clicked.connect(self.pick_out)
        out_row.addWidget(self.out)
        out_row.addWidget(ob)
        form.addRow("Entity (if no column)", self.entity)
        form.addRow("Master type", self.mtype)
        form.addRow("As-of date", self.asof)
        form.addRow("Save reports to", out_row)
        form.addRow("", self.mask_box)
        self.run_btn = QPushButton("Run analysis")
        self.run_btn.setObjectName("Primary")
        self.run_btn.setEnabled(False)
        self.run_btn.clicked.connect(self.start)
        form.addRow(self.run_btn)
        top.addWidget(right, 2)
        outer.addLayout(top)

        self.progress = QProgressBar()
        self.progress.setRange(0, 0)
        self.progress.setVisible(False)
        self.status = label("", "PageSub")
        outer.addWidget(self.progress)
        outer.addWidget(self.status)

        self.k = {
            "records": KpiCard("Records analysed"),
            "findings": KpiCard("Findings"),
            "fix": KpiCard("Fix before go-live", "#DC2626"),
            "block": KpiCard("Dormant: block, don't fix", "#B45309"),
            "dups": KpiCard("In duplicate clusters", TEAL),
        }
        outer.addWidget(FlowGrid(self.k.values(), min_w=170, max_cols=5))

        res = card()
        rl = QVBoxLayout(res)
        rl.addWidget(label("Findings by error category (active, in-use records / all records)", "Section"))
        self.cat_table = QTableWidget(0, 7)
        self.cat_table.setHorizontalHeaderLabels(["Error category"] + SEVERITY_ORDER + ["In use", "All"])
        self.cat_table.verticalHeader().setVisible(False)
        self.cat_table.horizontalHeader().setSectionResizeMode(0, QHeaderView.Stretch)
        self.cat_table.setEditTriggers(QAbstractItemView.NoEditTriggers)
        self.cat_table.setMinimumHeight(300)
        rl.addWidget(self.cat_table)
        btns = QHBoxLayout()
        self.open_rep = QPushButton("Open Excel report")
        self.open_dir = QPushButton("Open output folder")
        for bb in (self.open_rep, self.open_dir):
            bb.setEnabled(False)
            btns.addWidget(bb)
        btns.addStretch(1)
        self.open_rep.clicked.connect(lambda: open_path(self.result["output"]))
        self.open_dir.clicked.connect(lambda: open_path(Path(self.result["output"]).parent))
        rl.addLayout(btns)
        outer.addWidget(res, 1)

    def browse(self):
        f, _ = QFileDialog.getOpenFileName(self, "Select master file", str(Path.home()),
                                           "Master data (*.xlsx *.xls *.xlsm *.csv)")
        if f:
            self.set_file(f)

    def pick_out(self):
        d = QFileDialog.getExistingDirectory(self, "Save reports to", self.out.text())
        if d:
            self.out.setText(d)

    def set_file(self, f):
        p = Path(f)
        if p.suffix.lower() not in (".xlsx", ".xls", ".xlsm", ".csv"):
            QMessageBox.warning(self, APP_NAME, "Please choose an Excel or CSV file.")
            return
        try:
            guard_file(p)
        except WrongFileError as e:
            QMessageBox.warning(self, APP_NAME, f"This file cannot be analysed.\n\n{e}")
            return
        if not self.prepare_mapping(p):
            return
        self.input_path = p
        self.file_lbl.setText(p.name)
        self.drop.text.setText(f"Ready: {p.name}\n{p.stat().st_size / 1024:,.0f} KB")
        self.run_btn.setEnabled(True)

    def prepare_mapping(self, p):
        """Saved mapping for these headers, else automatic; if headers are not recognised, ask once."""
        self.mapping_file, self._headers, self._sample = None, [], None
        try:
            raw = read_any(p)
        except Exception as e:  # noqa: BLE001
            QMessageBox.warning(self, APP_NAME, f"The file could not be opened.\n\n{e}")
            return False
        self._headers = [str(c) for c in raw.columns]
        self._sample = raw.head(3)
        sig = header_signature(self._headers)
        saved = next(((n, m) for n, m in (SETTINGS.get("mappings") or {}).items() if m.get("sig") == sig), None)
        auto = suggest_mapping(raw.columns)
        self.map_btn.setVisible(True)
        if saved:
            self._write_mapping(saved[1]["map"])
            self.map_note = f"Using saved column mapping '{saved[0]}'."
            return True
        if sum(1 for f in ("name_en", "vatin", "customer_code") if f in auto) < 2:
            return self.edit_mapping(auto=auto, reason="The column names in this file were not recognised. "
                                                       "Match them once; Daqeeq can remember them for next time.")
        self.map_note = ""
        return True

    def _write_mapping(self, mapping):
        d = DATA_DIR / "mappings"
        d.mkdir(parents=True, exist_ok=True)
        f = d / "current_mapping.json"
        f.write_text(json.dumps(mapping, indent=1), encoding="utf-8")
        self.mapping_file = f

    def edit_mapping(self, force=False, auto=None, reason=""):
        if not self._headers:
            return False
        if auto is None:
            auto = suggest_mapping(self._headers)
            if self.mapping_file and Path(self.mapping_file).exists():
                auto = {k: v for k, v in json.loads(Path(self.mapping_file).read_text(encoding="utf-8")).items() if v}
        dlg = ColumnMappingDialog(self, self._headers, self._sample, auto, self.mtype.currentText(), reason)
        if dlg.exec() != QDialog.Accepted:
            if not force:
                self.input_path = None
                self.file_lbl.setText("No file selected")
                self.run_btn.setEnabled(False)
            return False
        self._write_mapping(dlg.mapping)
        if dlg.save_name:
            SETTINGS.setdefault("mappings", {})[dlg.save_name] = {"sig": header_signature(self._headers),
                                                                  "map": dlg.mapping,
                                                                  "saved": datetime.now().strftime("%Y-%m-%d")}
            save_settings()
        self.map_note = f"Using column mapping '{dlg.save_name}'." if dlg.save_name else "Using your column mapping."
        if force:
            self.status.setText(self.map_note)
        return True

    def start(self):
        if not self.input_path:
            return
        if self.before_run and not self.before_run():
            return
        self.run_btn.setEnabled(False)
        self.progress.setRange(0, 0)
        self.progress.setVisible(True)
        self._t0 = time.monotonic()
        self._stage_txt = "Starting"
        self._stage_no, self._stage_tot = 0, 5
        if not hasattr(self, "_tick"):
            self._tick = QTimer(self)
            self._tick.setInterval(1000)
            self._tick.timeout.connect(self._show_stage)
        self._tick.start()
        self._show_stage()
        self.worker = Worker(dict(
            input_path=self.input_path, out_dir=self.out.text() or SETTINGS["out_dir"], mask=self.mask.isChecked(),
            as_of=self.asof.date().toString("yyyy-MM-dd"), default_entity=self.entity.text() or "ENTITY-1",
            master_type=self.mtype.currentText(), mapping_file=self.mapping_file))
        self.worker.done.connect(self.finished)
        self.worker.failed.connect(self.failed)
        self.worker.stage.connect(self._on_stage)
        self.worker.start()
        if getattr(self, "map_note", ""):
            self.status.setText(self.status.text() + "  " + self.map_note)

    def _on_stage(self, n, tot, txt):
        self._stage_no, self._stage_tot, self._stage_txt = n, tot, txt
        if self.progress.maximum() == 0:
            self.progress.setRange(0, tot)
        self.progress.setValue(n - 1)
        self._show_stage()

    def _show_stage(self):
        secs = int(time.monotonic() - getattr(self, "_t0", time.monotonic()))
        step = f"Step {self._stage_no} of {self._stage_tot}: " if self._stage_no else ""
        name = self.input_path.name if self.input_path else ""
        self.status.setText(f"Analysing {name}   |   {step}{self._stage_txt} ...   {secs // 60}:{secs % 60:02d}\n"
                            "A 30,000-record master takes about 1 to 3 minutes on a typical laptop. "
                            "Please keep this window open.")

    def failed(self, msg):
        if hasattr(self, "_tick"):
            self._tick.stop()
        self.progress.setVisible(False)
        self.run_btn.setEnabled(True)
        self.status.setText("Analysis stopped." if msg.startswith("WRONGFILE:") else "Analysis failed.")
        if msg.startswith("WRONGFILE:"):
            QMessageBox.warning(self, APP_NAME, "This file does not look like a master data file.\n\n" + msg[10:])
            return
        QMessageBox.critical(self, APP_NAME, f"The analysis could not finish:\n\n{msg}")

    def finished(self, res):
        if hasattr(self, "_tick"):
            self._tick.stop()
        self.status.setText("Analysis complete. Preparing the screens ...")
        QApplication.processEvents()
        self.result = res
        self.progress.setVisible(False)
        self.run_btn.setEnabled(True)
        f, r, c = res["findings_df"], res["records_df"], res["clusters_df"]
        self.k["records"].set(int(res["records"]))
        self.k["findings"].set(int(res["findings"]))
        self.k["fix"].set(int((r["action"] == "Fix before go-live").sum()))
        self.k["block"].set(int((r["action"] == "Block (dormant): do not clean").sum()))
        self.k["dups"].set(int(len(c)) if not c.empty else 0)
        live = set(r.loc[r["active"] & ~r["dormant"], "record_id"])
        cats = list(CATEGORIES.values())
        self.cat_table.setRowCount(len(cats))
        for i, cat in enumerate(cats):
            sub = f[f["category"] == cat]
            lsub = sub[sub["record_id"].isin(live)]
            vals = [cat] + [int((lsub["severity"] == s).sum()) for s in SEVERITY_ORDER] + [len(lsub), len(sub)]
            for j, v in enumerate(vals):
                it = QTableWidgetItem(f"{v:,}" if isinstance(v, int) else v)
                if j:
                    it.setTextAlignment(Qt.AlignRight | Qt.AlignVCenter)
                self.cat_table.setItem(i, j, it)
        self.open_rep.setEnabled(True)
        self.open_dir.setEnabled(True)
        self.status.setText(f"Done in {res['seconds']} s. Report saved: {res['output']}")
        self.analysed.emit(res)


# --------------------------------------------------------------------------- Findings
class FindingsPage(QWidget):
    def __init__(self):
        super().__init__()
        self.result = None
        outer = QVBoxLayout(self)
        outer.setContentsMargins(28, 22, 28, 22)
        outer.addWidget(label("Findings", "PageTitle"))
        outer.addWidget(label("Filter by category, severity or entity, then export the filtered list for the team that owns it.", "PageSub"))
        bar = QHBoxLayout()
        self.cat, self.sev, self.ent, self.use = QComboBox(), QComboBox(), QComboBox(), QComboBox()
        self.own = QComboBox()
        self.cat.addItems(["All categories"] + list(CATEGORIES.values()))
        self.sev.addItems(["All severities"] + SEVERITY_ORDER)
        self.ent.addItem("All entities")
        self.own.addItem("All owners")
        self.use.addItems(["All records", "Active, in-use only"])
        self.search = QLineEdit()
        self.search.setPlaceholderText("Search record, code, customer code or value...")
        for w in (self.cat, self.sev, self.ent, self.own, self.use):
            w.currentIndexChanged.connect(self.apply)
            bar.addWidget(w)
        self.search.textChanged.connect(self.apply)
        bar.addWidget(self.search, 1)
        exp = QPushButton("Export filtered to Excel")
        exp.setObjectName("Primary")
        exp.clicked.connect(self.export)
        bar.addWidget(exp)
        outer.addLayout(bar)
        self.count = label("Run an analysis first.", "PageSub")
        outer.addWidget(self.count)
        self.model = PandasModel(color_col="severity", colors=SEV_COLORS)
        self.proxy = MultiFilter()
        self.proxy.setSourceModel(self.model)
        self.view = table_view(self.proxy)
        outer.addWidget(self.view, 1)

    def load(self, res):
        self.result = res
        f = res["findings_df"].copy()
        r = res["records_df"]
        live = set(r.loc[r["active"] & ~r["dormant"], "record_id"])
        f.insert(3, "in_use", f["record_id"].isin(live).map({True: "Yes", False: "No"}))
        self.model.set_df(f)
        self.ent.blockSignals(True)
        self.ent.clear()
        self.ent.addItems(["All entities"] + sorted(f["entity"].unique().tolist()))
        self.ent.blockSignals(False)
        self.own.blockSignals(True)
        self.own.clear()
        self.own.addItems(["All owners"] + sorted(f["owner"].unique().tolist()))
        self.own.blockSignals(False)
        self.view.resizeColumnsToContents()
        for i in range(self.model.columnCount()):
            if self.view.columnWidth(i) > 320:
                self.view.setColumnWidth(i, 320)
        wrap_rows(self.view)
        self.apply()

    def apply(self):
        eq = {"category": "" if self.cat.currentIndex() == 0 else self.cat.currentText(),
              "severity": "" if self.sev.currentIndex() == 0 else self.sev.currentText(),
              "entity": "" if self.ent.currentIndex() <= 0 else self.ent.currentText(),
              "owner": "" if self.own.currentIndex() <= 0 else self.own.currentText(),
              "in_use": "Yes" if self.use.currentIndex() == 1 else ""}
        self.proxy.set_filters(eq, self.search.text(),
                               ["record_id", "customer_code", "code", "current_value", "error", "field"])
        self.count.setText(f"{self.proxy.rowCount():,} of {self.model.rowCount():,} findings shown")

    def export(self):
        if not self.result or self.proxy.rowCount() == 0:
            QMessageBox.information(self, APP_NAME, "Nothing to export yet.")
            return
        rows = [self.proxy.mapToSource(self.proxy.index(i, 0)).row() for i in range(self.proxy.rowCount())]
        df = self.model.df.iloc[rows]
        out = Path(self.result["output"]).parent / f"Findings_filtered_{datetime.now():%Y%m%d_%H%M%S}.xlsx"
        wb = Workbook()
        ws = wb.active
        ws.title = "Summary"
        det = wb.create_sheet("Findings")
        det.append(list(df.columns))
        for rr in df.itertuples(index=False):
            det.append(["" if pd.isna(v) else v for v in rr])
        style_header(det, 1, len(df.columns))
        det.freeze_panes = "A2"
        det.auto_filter.ref = f"A1:{get_column_letter(len(df.columns))}{len(df) + 1}"
        for i, c in enumerate(df.columns, 1):
            det.column_dimensions[get_column_letter(i)].width = 16 if c not in ("error", "how_to_fix") else 45
        print_setup(det, landscape=True)
        sheet_link(det.cell(row=1, column=len(df.columns) + 2), "Summary", text="Back to Summary")
        sev_col = get_column_letter(list(df.columns).index("severity") + 1)
        cat_col = get_column_letter(list(df.columns).index("category") + 1)
        ws["A1"] = "Filtered findings: summary"
        ws["A1"].font = Font(size=14, bold=True, color="1F3864")
        ws["A2"] = "Filters: " + " | ".join(x for x in (self.cat.currentText(), self.sev.currentText(),
                                                       self.ent.currentText(), self.own.currentText(),
                                                       self.use.currentText(),
                                                       self.search.text()) if x)
        for j, h in enumerate(["Category"] + SEVERITY_ORDER + ["Total"], 1):
            ws.cell(row=4, column=j, value=h)
        style_header(ws, 4, 6)
        r = 4
        for cat in df["category"].unique():
            r += 1
            ws.cell(row=r, column=1, value=cat)
            for j, s in enumerate(SEVERITY_ORDER, 2):
                ws.cell(row=r, column=j, value=f'=COUNTIFS(Findings!${cat_col}:${cat_col},$A{r},Findings!${sev_col}:${sev_col},"{s}")')
            ws.cell(row=r, column=6, value=f"=SUM(B{r}:E{r})")
        r += 1
        ws.cell(row=r, column=1, value="Total").font = Font(bold=True)
        for j in range(2, 7):
            col = get_column_letter(j)
            ws.cell(row=r, column=j, value=f"=SUM({col}5:{col}{r - 1})").font = Font(bold=True)
        sheet_link(ws.cell(row=r + 2, column=1), "Findings", text="Open the findings list")
        ws.column_dimensions["A"].width = 40
        print_setup(ws, landscape=True, title_rows="1:2")
        wb.save(out)
        open_path(out)


# --------------------------------------------------------------------------- VAT Check
VAT_COLS = ["VATIN", "Customer name", "Entity", "Format check", "OTA status", "OTA registered name",
            "English name (translated)", "Effective date", "Name match %", "Checked on", "Notes"]
TRANSLATE_URL = "https://translate.google.com/"

FILL_JS = r"""
(function(v){
  var ins = Array.prototype.slice.call(document.querySelectorAll('input')).filter(function(i){
      return !i.type || ['text','search','tel','number'].indexOf(i.type) >= 0; });
  function tag(i){ return ((i.name||'')+' '+(i.id||'')+' '+(i.placeholder||'')+' '+(i.getAttribute('aria-label')||'')).toLowerCase(); }
  var isCap = function(i){ return /captcha|verif|code|picture|text verification/.test(tag(i)); };
  var t = ins.filter(function(i){ return /vat|tin|tax|number|search/.test(tag(i)) && !isCap(i); })[0] || ins.filter(function(i){ return !isCap(i); })[0];
  if (!t) return 'no-field';
  var setter = Object.getOwnPropertyDescriptor(HTMLInputElement.prototype, 'value').set;
  setter.call(t, v);
  t.dispatchEvent(new Event('input', {bubbles:true}));
  t.dispatchEvent(new Event('change', {bubbles:true}));
  var cap = ins.filter(isCap)[0];
  (cap || t).focus();
  return 'filled';
})(%s);
"""


class VatCheckPage(QWidget):
    def __init__(self):
        super().__init__()
        self.df = pd.DataFrame(columns=VAT_COLS)
        self.last_result = None
        self.pending_fill = None
        self.lang = "EN"
        outer = QVBoxLayout(self)
        outer.setContentsMargins(28, 22, 28, 22)
        outer.addWidget(label("VAT number check", "PageTitle"))
        outer.addWidget(label("Format check runs offline. Registration is confirmed on the OTA's official lookup page. "
                              "Only the VATIN is entered there; nothing is sent automatically.", "PageSub", wrap=True))

        split = QSplitter(Qt.Horizontal)
        outer.addWidget(split, 1)

        # ---- left: single check + list
        left = QWidget()
        ll = QVBoxLayout(left)
        ll.setContentsMargins(0, 0, 8, 0)
        one = card()
        ol = QGridLayout(one)
        self.vin = QLineEdit()
        self.vin.setPlaceholderText("Enter a VATIN, e.g. OM1100012379")
        self.vin.returnPressed.connect(self.check_single)
        self.badge = QLabel("")
        chk = QPushButton("Check format")
        chk.clicked.connect(self.check_single)
        look = QPushButton("Look up on OTA")
        look.setObjectName("Primary")
        look.clicked.connect(lambda: self.lookup(self.vin.text()))
        add = QPushButton("Add to list")
        add.clicked.connect(self.add_single)
        ol.addWidget(self.vin, 0, 0, 1, 3)
        ol.addWidget(chk, 1, 0)
        ol.addWidget(look, 1, 1)
        ol.addWidget(add, 1, 2)
        ol.addWidget(self.badge, 2, 0, 1, 3)
        ll.addWidget(one)

        tb = QHBoxLayout()
        for text, fn in (("Load list...", self.load_file), ("Flagged from analysis", lambda: self.from_analysis(True)),
                         ("All from analysis", lambda: self.from_analysis(False)), ("Export to Excel", self.export),
                         ("Clear", self.clear)):
            b = QPushButton(text)
            b.clicked.connect(fn)
            tb.addWidget(b)
        ll.addLayout(tb)
        self.prog = label("", "PageSub")
        ll.addWidget(self.prog)
        self.model = PandasModel(self.df, color_col="OTA status", colors=STATUS_COLORS)
        self.view = table_view(self.model)
        self.view.setSortingEnabled(False)
        self.view.selectionModel().currentRowChanged.connect(self.row_selected)
        self.view.doubleClicked.connect(lambda _: self.lookup_selected())
        ll.addWidget(self.view, 1)

        rec = card()
        rl = QGridLayout(rec)
        self.sel_lbl = label("Select a row, then Look up (Enter or double-click).", "Section")
        self.reg_name = QLineEdit()
        self.reg_name.setPlaceholderText("Registered name shown by OTA")
        self.eff_date = QLineEdit()
        self.eff_date.setPlaceholderText("Effective date")
        self.notes = QLineEdit()
        self.notes.setPlaceholderText("Notes")
        self.eng_name = QLineEdit()
        self.eng_name.setPlaceholderText("English name (if OTA shows Arabic)")
        lk = QPushButton("Look up")
        lk.setObjectName("Primary")
        lk.clicked.connect(self.lookup_selected)
        cap = QPushButton("Capture")
        cap.setToolTip("Reads the OTA result page and fills name and date. Check before saving.")
        cap.clicked.connect(self.capture)
        b1 = QPushButton("Name matches")
        b1.setToolTip("Verified - name matches (Ctrl+1)")
        b1.setObjectName("Good")
        b2 = QPushButton("Name differs")
        b2.setToolTip("Verified - name differs (Ctrl+2)")
        b2.setObjectName("Warn")
        b3 = QPushButton("Not found")
        b3.setToolTip("Not found / invalid (Ctrl+3)")
        b3.setObjectName("Bad")
        nx = QPushButton("Next")
        nx.setToolTip("Next row (Ctrl+N)")
        b1.clicked.connect(lambda: self.mark("Verified - name matches"))
        b2.clicked.connect(lambda: self.mark("Verified - name differs"))
        b3.clicked.connect(lambda: self.mark("Not found / invalid"))
        nx.clicked.connect(self.next_row)
        rl.addWidget(self.sel_lbl, 0, 0, 1, 4)
        rl.addWidget(self.reg_name, 1, 0, 1, 2)
        rl.addWidget(self.eng_name, 1, 2, 1, 2)
        rl.addWidget(self.eff_date, 2, 0)
        rl.addWidget(self.notes, 2, 1, 1, 3)
        rl.addWidget(with_info(lk, INFO["v_lookup"]), 3, 0)
        rl.addWidget(with_info(cap, INFO["v_capture"]), 3, 1)
        tr = QPushButton("Translate")
        tr.clicked.connect(self.translate_current)
        rl.addWidget(with_info(tr, INFO["v_translate"]), 3, 2)
        rl.addWidget(nx, 3, 3)
        rl.addWidget(with_info(b1, INFO["v_match"]), 4, 0, 1, 2)
        rl.addWidget(with_info(b2, INFO["v_differs"]), 4, 2)
        rl.addWidget(with_info(b3, INFO["v_notfound"]), 4, 3)
        ll.addWidget(rec)
        split.addWidget(left)

        # ---- right: OTA page and translator
        self.right_tabs = QTabWidget()
        right = QWidget()
        rlay = QVBoxLayout(right)
        rlay.setContentsMargins(8, 8, 8, 0)
        bar = QHBoxLayout()
        self.hint = label("OTA lookup: the VATIN is filled for you. Type the CAPTCHA characters, press Verify, "
                          "then record the result on the left.", "Hint", wrap=True)
        rlay.addWidget(self.hint)
        for text, fn in (("English / Arabic", self.toggle_lang), ("Reload", self.reload),
                         ("Open in browser", lambda: QDesktopServices.openUrl(QUrl(OTA_URL[self.lang])))):
            b = QPushButton(text)
            b.clicked.connect(fn)
            bar.addWidget(b)
        bar.addStretch(1)
        rlay.addLayout(bar)
        if HAS_WEB:
            self.web = QWebEngineView()
            self.web.loadFinished.connect(self.page_loaded)
            self.web.setUrl(QUrl(OTA_URL[self.lang]))
            rlay.addWidget(self.web, 1)
        else:
            self.web = None
            fb = label("The built-in browser is not available in this build.\n"
                       "Look up opens the OTA page in your default browser and copies the VATIN to the clipboard.",
                       "Hint", wrap=True)
            rlay.addWidget(fb, 1)
        self.right_tabs.addTab(right, "OTA lookup")
        self.right_tabs.addTab(self.build_translate_tab(), "Translate Arabic name")
        split.addWidget(self.right_tabs)
        split.setSizes([620, 700])
        self.online_ok = False

        for key, fn in (("Ctrl+1", lambda: self.mark("Verified - name matches")),
                        ("Ctrl+2", lambda: self.mark("Verified - name differs")),
                        ("Ctrl+3", lambda: self.mark("Not found / invalid")),
                        ("Ctrl+N", self.next_row), ("Ctrl+L", self.lookup_selected)):
            QShortcut(QKeySequence(key), self, activated=fn)
        self.restore_session()

    # ---- translate tab
    def build_translate_tab(self):
        w = QWidget()
        lay = QVBoxLayout(w)
        lay.setContentsMargins(8, 8, 8, 0)
        lay.addWidget(label("Arabic company name to English. Offline translation uses a business glossary and "
                            "transliteration; nothing leaves this computer.", "Hint", wrap=True))
        self.tr_src = QLineEdit()
        self.tr_src.setPlaceholderText("Paste or type an Arabic name, e.g. شركة النور للمقاولات ش م م")
        self.tr_src.setLayoutDirection(Qt.RightToLeft)
        self.tr_src.returnPressed.connect(self.translate_offline)
        lay.addWidget(self.tr_src)
        row = QHBoxLayout()
        for text, fn, obj in (("Use selected row", self.fill_from_row, None),
                              ("Translate offline", self.translate_offline, "Primary"),
                              ("Translate online (Google)", self.translate_online, None),
                              ("Save English name to row", self.save_english, "Good")):
            b = QPushButton(text)
            if obj:
                b.setObjectName(obj)
            b.clicked.connect(fn)
            row.addWidget(b)
        lay.addLayout(row)
        self.tr_out = QLineEdit()
        self.tr_out.setPlaceholderText("English result (you can edit it before saving)")
        f = self.tr_out.font()
        f.setPointSize(12)
        self.tr_out.setFont(f)
        lay.addWidget(self.tr_out)
        self.tr_conf = label("", "PageSub")
        lay.addWidget(self.tr_conf)
        self.tr_table = QTableWidget(0, 3)
        self.tr_table.setHorizontalHeaderLabels(["Arabic word", "English", "Method"])
        self.tr_table.verticalHeader().setVisible(False)
        self.tr_table.horizontalHeader().setSectionResizeMode(QHeaderView.Stretch)
        self.tr_table.setEditTriggers(QAbstractItemView.NoEditTriggers)
        self.tr_table.setMaximumHeight(220)
        lay.addWidget(self.tr_table)
        if HAS_WEB:
            self.tr_web = QWebEngineView()
            self.tr_web.setVisible(False)
            lay.addWidget(self.tr_web, 1)
        else:
            self.tr_web = None
            lay.addStretch(1)
        return w

    def fill_from_row(self):
        i = self.view.currentIndex().row()
        if not (0 <= i < len(self.df)):
            return
        r = self.df.iloc[i]
        for cand in (self.reg_name.text(), r["OTA registered name"], r["Customer name"]):
            if has_arabic(cand):
                self.tr_src.setText(str(cand))
                self.translate_offline()
                return
        self.tr_conf.setText("The selected row has no Arabic name to translate.")

    def translate_offline(self):
        eng, parts = translate_name(self.tr_src.text())
        self.tr_out.setText(eng)
        self.tr_conf.setText(f"Confidence: {confidence(parts)}" if parts else "No Arabic text found.")
        self.tr_table.setRowCount(len(parts))
        for k, (a, e, how) in enumerate(parts):
            for j, v in enumerate((a, e, how)):
                self.tr_table.setItem(k, j, QTableWidgetItem(v))
        if self.tr_web:
            self.tr_web.setVisible(False)
            self.tr_table.setVisible(True)

    def translate_online(self):
        text = self.tr_src.text().strip()
        if not text:
            return
        if not self.online_ok:
            ans = QMessageBox.question(
                self, APP_NAME, "Online translation sends this name to Google Translate over the internet.\n\n"
                "Use it only for company names, not for individuals or other personal data. Continue?")
            if ans != QMessageBox.Yes:
                return
            self.online_ok = True
        url = QUrl(TRANSLATE_URL)
        q = QUrlQuery()
        for k, v in (("sl", "ar"), ("tl", "en"), ("text", text), ("op", "translate")):
            q.addQueryItem(k, v)
        url.setQuery(q)
        self.right_tabs.setCurrentIndex(1)
        if self.tr_web:
            self.tr_table.setVisible(False)
            self.tr_web.setVisible(True)
            self.tr_web.setUrl(url)
            self.tr_conf.setText("Online result shown below. Copy the English text into the box above, then save.")
        else:
            QDesktopServices.openUrl(url)

    def save_english(self):
        i = self.view.currentIndex().row()
        if 0 <= i < len(self.df) and self.tr_out.text().strip():
            df = self.df.copy()
            df.at[i, "English name (translated)"] = self.tr_out.text().strip()
            self.eng_name.setText(self.tr_out.text().strip())
            self.set_df(df, keep_pos=True)

    def translate_current(self):
        self.right_tabs.setCurrentIndex(1)
        self.fill_from_row()

    # ---- list handling
    def set_df(self, df, keep_pos=False):
        cur = self.view.currentIndex().row() if keep_pos else -1
        self.df = df.reset_index(drop=True)
        self.model.set_df(self.df)
        self.view.resizeColumnsToContents()
        if 0 <= cur < len(self.df):
            self.view.selectRow(cur)
        done = int((self.df["OTA status"].fillna("") != "").sum()) if len(self.df) else 0
        self.prog.setText(f"{len(self.df):,} VATINs in list, {done:,} checked")
        self.save_session()

    def make_rows(self, vatins, names, entities):
        rows = []
        for v, n, e in zip(vatins, names, entities):
            ok, msg = vat_format(v)
            n = "" if pd.isna(n) else str(n)
            rows.append({"VATIN": clean_vatin(v) if ok else str(v).strip(), "Customer name": n, "Entity": e,
                         "Format check": msg, "OTA status": "", "OTA registered name": "",
                         "English name (translated)": translate_name(n)[0] if has_arabic(n) else "",
                         "Effective date": "", "Name match %": "", "Checked on": "", "Notes": ""})
        new = pd.DataFrame(rows, columns=VAT_COLS)
        merged = pd.concat([self.df, new], ignore_index=True)
        return merged.drop_duplicates(subset=["VATIN", "Customer name", "Entity"], keep="first")

    def load_file(self):
        f, _ = QFileDialog.getOpenFileName(self, "Load VATIN list", str(Path.home()),
                                           "Excel or CSV (*.xlsx *.xls *.xlsm *.csv)")
        if f:
            self.load_path(f)

    def load_path(self, f):
        raw = read_any(Path(f))
        m = suggest_mapping(raw.columns)
        vcol = m.get("vatin") or raw.columns[0]
        names = raw[m["name_en"]] if m.get("name_en") else [""] * len(raw)
        ents = raw[m["entity"]] if m.get("entity") else [""] * len(raw)
        vats = raw[vcol].fillna("").astype(str)
        keep = vats.str.strip() != ""
        self.set_df(self.make_rows(vats[keep], pd.Series(names)[keep.values].fillna(""),
                                   pd.Series(ents)[keep.values].fillna("")))

    def from_analysis(self, flagged):
        if not self.last_result:
            QMessageBox.information(self, APP_NAME, "Run an analysis on the Analyse tab first.")
            return
        r = self.last_result["records_df"]
        if r["vatin"].astype(str).str.contains(r"\*").any():
            QMessageBox.warning(self, APP_NAME, "The last analysis used masked output, so VATINs are hidden. "
                                                "Run it again without masking to check VATINs.")
            return
        sub = r[r["vatin"].astype(str).str.startswith("OM") & r["active"]]
        if flagged:
            sub = sub[sub["codes"].str.contains("VAT-|DUP-03", regex=True)]
        self.set_df(self.make_rows(sub["vatin"], sub["name_en"], sub["entity"]))

    def add_single(self):
        v = self.vin.text().strip()
        if v:
            self.set_df(self.make_rows([v], [""], [""]))

    def clear(self):
        if len(self.df) and QMessageBox.question(self, APP_NAME, "Clear the whole list?") != QMessageBox.Yes:
            return
        self.set_df(pd.DataFrame(columns=VAT_COLS))

    # ---- format check and lookup
    def check_single(self):
        ok, msg = vat_format(self.vin.text())
        self.badge.setObjectName("BadgeOk" if ok else "BadgeBad")
        self.badge.setText(("Format OK: " if ok else "Format problem: ") + msg + (f"  ->  {clean_vatin(self.vin.text())}" if ok else ""))
        self.badge.style().unpolish(self.badge)
        self.badge.style().polish(self.badge)

    def lookup(self, v):
        v = clean_vatin(v)
        if not v:
            return
        QGuiApplication.clipboard().setText(v)
        if not self.web:
            QDesktopServices.openUrl(QUrl(OTA_URL[self.lang]))
            self.hint.setText(f"{v} copied. Paste it on the OTA page in your browser.")
            return
        self.pending_fill = v
        if "vatin-validation" in self.web.url().toString():
            self.web.reload()          # fresh page and CAPTCHA for each lookup
        else:
            self.web.setUrl(QUrl(OTA_URL[self.lang]))
        self.hint.setText(f"Looking up {v}. Type the CAPTCHA and press Verify. (VATIN also copied to clipboard.)")

    def page_loaded(self, ok):
        if ok and self.pending_fill:
            v = self.pending_fill
            for delay in (500, 1500, 3000):
                QTimer.singleShot(delay, lambda v=v: self.web.page().runJavaScript(FILL_JS % repr(v), self.after_fill))

    def after_fill(self, res):
        if res == "filled":
            self.pending_fill = None
        elif res == "no-field" and self.pending_fill:
            self.hint.setText(f"Could not find the VATIN box automatically. Paste {self.pending_fill} (already copied).")

    def toggle_lang(self):
        self.lang = "AR" if self.lang == "EN" else "EN"
        if self.web:
            self.web.setUrl(QUrl(OTA_URL[self.lang]))

    def reload(self):
        if self.web:
            self.web.reload()

    # ---- recording results
    def row_selected(self, cur, _prev=None):
        i = cur.row()
        if 0 <= i < len(self.df):
            r = self.df.iloc[i]
            self.sel_lbl.setText(f"{r['VATIN']}   {r['Customer name'] or ''}")
            self.reg_name.setText(str(r["OTA registered name"] or ""))
            self.eff_date.setText(str(r["Effective date"] or ""))
            self.notes.setText(str(r["Notes"] or ""))
            self.eng_name.setText(str(r["English name (translated)"] or ""))

    def lookup_selected(self):
        i = self.view.currentIndex().row()
        if 0 <= i < len(self.df):
            self.lookup(self.df.iloc[i]["VATIN"])

    def capture(self):
        if not self.web:
            return
        self.web.page().runJavaScript("document.body ? document.body.innerText : ''", self.parse_page)

    def parse_page(self, text):
        text = text or ""
        lines = [ln.strip() for ln in text.splitlines() if ln.strip()]
        name, eff = "", ""
        for k, ln in enumerate(lines):
            low = ln.lower()
            if not name and (low.startswith("name") or ln.startswith("الاسم")):
                parts = re.split(r"[:：]", ln, maxsplit=1)
                name = parts[1].strip() if len(parts) > 1 and parts[1].strip() else (lines[k + 1] if k + 1 < len(lines) else "")
            if not eff and ("effective" in low or "تاريخ" in ln):
                m = re.search(r"\d{1,2}[/-]\d{1,2}[/-]\d{2,4}|\d{4}-\d{2}-\d{2}", ln + " " + (lines[k + 1] if k + 1 < len(lines) else ""))
                eff = m.group(0) if m else ""
        if name:
            self.reg_name.setText(name)
            if has_arabic(name):
                self.eng_name.setText(translate_name(name)[0])
        if eff:
            self.eff_date.setText(eff)
        if not name and re.search(r"not found|no data|no record|invalid|غير", text, re.I):
            self.notes.setText("OTA page shows no record")
        self.hint.setText("Captured from page. Check the fields, then choose a result button."
                          if name or eff else "Nothing recognised on the page. Type the name and date manually.")

    def mark(self, status):
        i = self.view.currentIndex().row()
        if not (0 <= i < len(self.df)):
            return
        df = self.df.copy()
        reg, cust = self.reg_name.text().strip(), str(df.at[i, "Customer name"] or "")
        df.at[i, "OTA status"] = status
        df.at[i, "OTA registered name"] = reg
        eng = self.eng_name.text().strip() or (translate_name(reg)[0] if has_arabic(reg) else "")
        df.at[i, "English name (translated)"] = eng
        if has_arabic(cust) and not has_arabic(reg):
            cust = translate_name(cust)[0]
        if has_arabic(reg):
            reg = eng
        df.at[i, "Effective date"] = self.eff_date.text().strip()
        df.at[i, "Notes"] = self.notes.text().strip()
        df.at[i, "Checked on"] = datetime.now().strftime("%Y-%m-%d %H:%M")
        df.at[i, "Name match %"] = str(int(fuzz.token_set_ratio(name_key(reg), name_key(cust)))) if reg and cust else ""
        self.set_df(df, keep_pos=True)
        self.next_row()

    def next_row(self):
        i = self.view.currentIndex().row()
        if i + 1 < len(self.df):
            self.view.selectRow(i + 1)
            self.reg_name.clear()
            self.eff_date.clear()
            self.notes.clear()
            self.eng_name.clear()

    # ---- session and export
    def save_session(self):
        try:
            SESSION_FILE.parent.mkdir(parents=True, exist_ok=True)
            self.df.to_csv(SESSION_FILE, index=False, encoding="utf-8-sig")
        except OSError:
            pass

    def restore_session(self):
        if SESSION_FILE.exists():
            try:
                df = pd.read_csv(SESSION_FILE, dtype=str, keep_default_na=False)
                for c in VAT_COLS:
                    if c not in df.columns:
                        df[c] = ""
                df = df[VAT_COLS]
                if len(df):
                    self.set_df(df)
                    self.prog.setText(self.prog.text() + "  (previous session restored)")
            except Exception:  # noqa: BLE001
                pass

    def export(self):
        if not len(self.df):
            QMessageBox.information(self, APP_NAME, "The list is empty.")
            return
        DEFAULT_OUT.mkdir(parents=True, exist_ok=True)
        out = DEFAULT_OUT / f"VAT_Check_{datetime.now():%Y%m%d_%H%M%S}.xlsx"
        wb = Workbook()
        s = wb.active
        s.title = "Summary"
        d = wb.create_sheet("VAT Check")
        cols = VAT_COLS + ["Format OK (formula)", "OTA lookup"]
        d.append(cols)
        for i, r in enumerate(self.df.itertuples(index=False), start=2):
            d.append(list(r) + [f'=AND(LEFT(A{i},2)="OM",LEN(A{i})=12,ISNUMBER(--MID(A{i},3,9)))',
                                f'=HYPERLINK("{OTA_URL["EN"]}","Open OTA lookup")'])
        style_header(d, 1, len(cols))
        d.freeze_panes = "B2"
        d.auto_filter.ref = f"A1:{get_column_letter(len(cols))}{len(self.df) + 1}"
        for j, w in enumerate([16, 36, 16, 20, 24, 36, 36, 14, 12, 16, 30, 14, 18], 1):
            d.column_dimensions[get_column_letter(j)].width = w
        print_setup(d, landscape=True)
        sheet_link(d.cell(row=1, column=len(cols) + 2), "Summary", text="Back to Summary")
        n = len(self.df) + 1
        s["A1"] = "VAT number check: summary"
        s["A1"].font = Font(size=14, bold=True, color="1F3864")
        s["A2"] = f"Source: OTA VATIN validation page {OTA_URL['EN']}  |  exported {date.today():%d-%b-%Y}"
        s["A4"], s["B4"] = "Measure", "Count"
        style_header(s, 4, 2)
        rows = [("VATINs in list", f"=COUNTA('VAT Check'!A2:A{n})"),
                ("Valid format (formula check)", f"=COUNTIF('VAT Check'!L2:L{n},TRUE)"),
                ("Checked on OTA", f'=COUNTIF(\'VAT Check\'!E2:E{n},"?*")'),
                ("Verified - name matches", f'=COUNTIF(\'VAT Check\'!E2:E{n},"Verified - name matches")'),
                ("Verified - name differs", f'=COUNTIF(\'VAT Check\'!E2:E{n},"Verified - name differs")'),
                ("Not found / invalid", f'=COUNTIF(\'VAT Check\'!E2:E{n},"Not found / invalid")'),
                ("Not yet checked", "=B5-B7")]
        for k, (lbl_, f) in enumerate(rows, start=5):
            s.cell(row=k, column=1, value=lbl_)
            s.cell(row=k, column=2, value=f)
        sheet_link(s.cell(row=5 + len(rows) + 1, column=1), "VAT Check", text="Open the VAT check list")
        s.column_dimensions["A"].width = 36
        s.column_dimensions["B"].width = 14
        print_setup(s, landscape=False, title_rows="1:2")
        wb.save(out)
        open_path(out)


# --------------------------------------------------------------------------- About
APPROACH = [("01", "⌕", "Detect", "Finds every error across customer, supplier and own-entity masters", "Analyse"),
            ("02", "≡", "Analyse", "Groups findings by error type, severity and owner team", "Dashboard  ·  Findings"),
            ("03", "✓", "Qualify", "Verifies VAT numbers with the OTA and validates e-invoice XML",
             "VAT Check  ·  E-invoice XML"),
            ("04", "✕", "Eliminate", "Merges duplicates, applies safe fixes and blocks dormant codes",
             "Duplicates  ·  Auto-Fix"),
            ("05", "▣", "Ensure", "Stops new errors before a code is created", "New Party Check"),
            ("06", "↗", "Quantify", "Readiness score, trend and the steering committee pack",
             "Progress  ·  Go-live")]
DATA_CONTROLS = [
    ("Local processing", "Runs on this PC; network access is blocked during every run."),
    ("Data minimisation", "Only the fields needed are loaded (up to 30); every other column is dropped."),
    ("Masked output", "Names become tokens; VAT, CR, Civil ID, passport and IBAN show the last 4 characters only."),
    ("Pseudonymisation", "Tokens use a secret key kept on this PC (HMAC-SHA256)."),
    ("New Party Check reference", "A minimal copy, encrypted with your Windows login; clear it in Settings."),
    ("Accountability", "Every run is logged (time, file hash, counts) without any record data."),
    ("Purpose limitation", "VAT Check sends nothing automatically; one VAT number at a time on the OTA page."),
    ("Counts-only outputs", "Steering PDF, snapshots and the Action Tracker hold codes and counts only."),
]
DAQEEQ = [("D", "Detect", "Find every error in the customer, vendor and own-entity masters"),
          ("A", "Analyse", "Group findings by error type, severity and owner team"),
          ("Q", "Qualify", "Verify VAT numbers on the OTA page and validate e-invoice XML"),
          ("E", "Eliminate", "Merge duplicates, apply fixes and block dormant codes"),
          ("E", "Ensure", "New Party Check stops new errors before codes are created"),
          ("Q", "Quantify", "Readiness score, progress trend and the steering committee PDF")]


class AboutPage(QWidget):
    def __init__(self):
        super().__init__()
        holder = QVBoxLayout(self)
        holder.setContentsMargins(0, 0, 0, 0)
        self.scroll = QScrollArea()
        self.scroll.setWidgetResizable(True)
        self.scroll.setFrameShape(QFrame.NoFrame)
        body = QWidget()
        self.scroll.setWidget(body)
        holder.addWidget(self.scroll)
        outer = QVBoxLayout(body)
        outer.setContentsMargins(28, 22, 28, 22)
        outer.setSpacing(12)
        head = QHBoxLayout()
        logo = QLabel()
        if ICON.exists():
            logo.setPixmap(QPixmap(str(ICON)).scaled(72, 72, Qt.KeepAspectRatio, Qt.SmoothTransformation))
        head.addWidget(logo)
        t = QVBoxLayout()
        t.addWidget(label(f"{APP_NAME} (دقيق)  v{__version__}", "PageTitle"))
        t.addWidget(label(f"{APP_TAGLINE}.", "PageSub", wrap=True))
        t.addWidget(label("Independent tool, not affiliated with the Oman Tax Authority. "
                          f"Rule set: {config.PINT_VERSION}", "PageSub", wrap=True))
        head.addLayout(t, 1)
        outer.addLayout(head)
        # ---- Our approach: six equal cards, 3 x 2
        ap = card()
        al = QVBoxLayout(ap)
        al.setContentsMargins(20, 16, 20, 16)
        top = QHBoxLayout()
        tt = QVBoxLayout()
        tt.setSpacing(0)
        tt.addWidget(label("OUR APPROACH", "Eyebrow"))
        tt.addWidget(label("From legacy master data to Fawtara-ready", "Section"))
        tt.addWidget(label("Six steps, run offline on your PC", "PageSub"))
        top.addLayout(tt, 1)
        nm = label("Daqeeq  دقيق", "PageSub")
        nm.setAlignment(Qt.AlignRight | Qt.AlignTop)
        top.addWidget(nm)
        al.addLayout(top)
        grid = QGridLayout()
        grid.setSpacing(10)
        for k, (num, icon, verb, what, tabs) in enumerate(APPROACH):
            st = QFrame()
            st.setObjectName("Step")
            sv = QVBoxLayout(st)
            sv.setContentsMargins(14, 12, 14, 12)
            sv.setSpacing(6)
            r1 = QHBoxLayout()
            ic = QLabel(icon)
            ic.setObjectName("StepIcon")
            ic.setFixedSize(32, 32)
            ic.setAlignment(Qt.AlignCenter)
            r1.addWidget(ic)
            r1.addStretch(1)
            r1.addWidget(label(num, "StepNum"))
            sv.addLayout(r1)
            vb = QLabel(f"<span style='color:{T['accent']}'>{verb[0]}</span>{verb[1:]}")
            vb.setObjectName("StepVerb")
            sv.addWidget(vb)
            sv.addWidget(label(what, "PageSub", wrap=True))
            sv.addStretch(1)
            sv.addWidget(label(tabs, "StepTag"), 0, Qt.AlignLeft)
            st.setMinimumHeight(150)
            grid.addWidget(st, k // 3, k % 3)
        for c_ in range(3):
            grid.setColumnStretch(c_, 1)
        al.addLayout(grid)
        al.addSpacing(6)
        al.addWidget(label("<b>Objective:</b> every in-use customer, supplier and group-company record accepted by the "
                           "OTA platform on the first attempt.", "PageSub", wrap=True))
        outer.addWidget(ap)
        # ---- data protection: eight controls in two even columns
        self.dp = card()
        sl = QVBoxLayout(self.dp)
        sl.setContentsMargins(20, 16, 20, 16)
        sl.addWidget(label("Data protection: PDPL-Aligned", "Section"))
        sl.addWidget(label("Built to support the controls of Oman's Personal Data Protection Law (Royal Decree 6/2022) "
                           "and its Executive Regulations (Ministerial Decision 34/2024). A design statement, not a "
                           "certification.", "PageSub", wrap=True))
        dg = QGridLayout()
        dg.setHorizontalSpacing(24)
        dg.setVerticalSpacing(10)
        for k, (ttl, txt) in enumerate(DATA_CONTROLS):
            box = QVBoxLayout()
            box.setSpacing(1)
            box.addWidget(label(ttl, "DpTitle"))
            box.addWidget(label(txt, "PageSub", wrap=True))
            dg.addLayout(box, k // 2, k % 2)
        dg.setColumnStretch(0, 1)
        dg.setColumnStretch(1, 1)
        sl.addLayout(dg)
        sl.addWidget(label("Not legal advice. Confirm your obligations with your data protection officer.", "PageSub"))
        outer.addWidget(self.dp)
        # ---- error catalogue: closed at every start; opens on request
        n_cat = len({d.category for d in CATALOGUE.values()})
        self.cat_btn = QPushButton()
        self.cat_btn.setObjectName("Disclosure")
        self.cat_btn.setCheckable(True)
        self._cat_caption = f"Error catalogue: {len(CATALOGUE)} checks in {n_cat} categories"
        self.cat_btn.toggled.connect(self.toggle_catalogue)
        outer.addWidget(self.cat_btn)
        self.cat_box = QWidget()
        cb = QVBoxLayout(self.cat_box)
        cb.setContentsMargins(0, 0, 0, 0)
        self.cat_search = QLineEdit()
        self.cat_search.setPlaceholderText("Search a code, rule or keyword (for example IBAN or IBR-019)")
        self.cat_search.textChanged.connect(self.filter_catalogue)
        cb.addWidget(self.cat_search)
        self.tree = QTreeWidget()
        self.tree.setColumnCount(6)
        self.tree.setHeaderLabels(["Code", "Severity", "Error", "Official rule", "How to fix", "Owner"])
        self.tree.setWordWrap(True)
        self.tree.setUniformRowHeights(False)
        self.tree.setMinimumHeight(460)
        cb.addWidget(self.tree)
        outer.addWidget(self.cat_box)
        outer.addStretch(1)
        self.refresh()
        self.toggle_catalogue(False)

    def toggle_catalogue(self, on):
        self.cat_btn.setText(("\u25be  " if on else "\u25b8  ") + self._cat_caption + ("   (Hide)" if on else "   (Show)"))
        self.cat_box.setVisible(on)

    def show_data_protection(self):
        QTimer.singleShot(50, lambda: self.scroll.ensureWidgetVisible(self.dp, 0, 0))

    def show_code(self, code):
        self.cat_btn.setChecked(True)
        self.cat_search.clear()
        for i in range(self.tree.topLevelItemCount()):
            top = self.tree.topLevelItem(i)
            for j in range(top.childCount()):
                ch = top.child(j)
                if ch.text(0) == code:
                    top.setExpanded(True)
                    self.tree.setCurrentItem(ch)
                    QTimer.singleShot(80, lambda c=ch: (self.tree.scrollToItem(c),
                                                        self.scroll.ensureWidgetVisible(self.tree, 0, 0)))
                    return

    def refresh(self):
        rows = catalogue_rows()
        self.tree.clear()
        bycat = {}
        for r in rows:
            bycat.setdefault(r["Category"], []).append(r)
        for cat, items in bycat.items():
            top = QTreeWidgetItem([f"{cat} ({len(items)})"])
            f = top.font(0)
            f.setBold(True)
            top.setFont(0, f)
            for r in items:
                ch = QTreeWidgetItem([r["Code"], r["Severity"], r["Error"], r["Official rule"], r["How to fix"], r["Owner"]])
                col = SEV_COLORS.get(r["Severity"])
                if col:
                    ch.setBackground(1, QColor(col))
                    ch.setForeground(1, QColor("#0F172A"))
                for k in range(6):
                    ch.setToolTip(k, r["Error"] + "\n" + r["How to fix"])
                top.addChild(ch)
            self.tree.addTopLevelItem(top)
            top.setFirstColumnSpanned(True)
        for k, w in enumerate((80, 80, 320, 170, 360, 130)):
            self.tree.setColumnWidth(k, w)
        self.filter_catalogue(self.cat_search.text())

    def filter_catalogue(self, text):
        t = text.strip().lower()
        for i in range(self.tree.topLevelItemCount()):
            top = self.tree.topLevelItem(i)
            shown = 0
            for j in range(top.childCount()):
                ch = top.child(j)
                hit = not t or any(t in ch.text(k).lower() for k in range(6))
                ch.setHidden(not hit)
                shown += hit
            top.setHidden(shown == 0)
            top.setExpanded(bool(t) and shown > 0)


# --------------------------------------------------------------------------- charts
class Gauge(QWidget):
    def __init__(self, caption="Readiness"):
        super().__init__()
        self.value, self.caption = 0.0, caption
        self.setMinimumSize(220, 200)

    def set(self, v):
        self.value = max(0.0, min(100.0, float(v)))
        self.update()

    def paintEvent(self, _e):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        side = min(self.width(), self.height()) - 24
        rect = QRectF((self.width() - side) / 2, (self.height() - side) / 2 + 6, side, side)
        pen = QPen(QColor(T["track"]), 18)
        pen.setCapStyle(Qt.RoundCap)
        p.setPen(pen)
        p.drawArc(rect, 225 * 16, -270 * 16)
        col = "#DC2626" if self.value < 60 else AMBER if self.value < 85 else "#16A34A"
        pen.setColor(QColor(col))
        p.setPen(pen)
        p.drawArc(rect, 225 * 16, int(-270 * 16 * self.value / 100))
        f = QFont("Segoe UI")
        f.setPointSize(max(10, int(side / 7)))
        f.setBold(True)
        p.setFont(f)
        p.setPen(QColor(T["title"]))
        p.drawText(rect, Qt.AlignCenter, f"{self.value:.0f}%")
        f.setPointSize(9)
        f.setBold(False)
        p.setFont(f)
        p.setPen(QColor(T["muted"]))
        inner = rect.adjusted(side * 0.22, side * 0.64, -side * 0.22, -side * 0.06)
        p.drawText(inner, Qt.AlignHCenter | Qt.AlignTop | Qt.TextWordWrap, self.caption)


class BarChart(QWidget):
    """Horizontal bars: [(label, value, colour)], optional suffix for values."""

    def __init__(self, suffix="", max_value=None, label_width=240):
        super().__init__()
        self.data, self.suffix, self.max_value, self.label_width = [], suffix, max_value, label_width
        self.setMinimumHeight(60)

    def set_data(self, data):
        self.data = data
        self.setMinimumHeight(26 * len(data) + 16)
        self.update()

    def paintEvent(self, _e):
        if not self.data:
            return
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        lw = min(self.label_width, int(self.width() * 0.5))
        vw = 70
        top = max(v for _, v, _ in self.data) if self.max_value is None else self.max_value
        f0 = QFont("Segoe UI")
        f0.setPointSize(9)
        p.setFont(f0)
        fm = p.fontMetrics()
        lw = min(max(fm.horizontalAdvance(str(lab)) for lab, _, _ in self.data) + 14, int(self.width() * 0.55))
        top = top or 1
        f = QFont("Segoe UI")
        f.setPointSize(9)
        p.setFont(f)
        for i, (lab, v, col) in enumerate(self.data):
            y = 8 + i * 26
            p.setPen(QColor(T["text"]))
            p.drawText(QRectF(0, y, lw - 8, 20), Qt.AlignRight | Qt.AlignVCenter, str(lab))
            w = (self.width() - lw - vw) * (v / top)
            p.setPen(Qt.NoPen)
            p.setBrush(QBrush(QColor(col)))
            p.drawRoundedRect(QRectF(lw, y + 3, max(w, 2), 14), 4, 4)
            p.setPen(QColor(T["text"]))
            txt = (f"{v:,.0f}" if float(v).is_integer() and not self.suffix else f"{v:,.1f}{self.suffix}" if isinstance(v, float) else f"{v:,}{self.suffix}")
            p.drawText(QRectF(lw + w + 6, y, vw, 20), Qt.AlignLeft | Qt.AlignVCenter, txt)


class ColumnChart(QWidget):
    """Vertical columns for a trend: [(label, value)], 0-100 % scale, value on top, label below."""

    def __init__(self, target=85.0):
        super().__init__()
        self.data, self.target, self.tips, self._slots = [], target, [], []
        self.setMinimumHeight(270)
        self.setMouseTracking(True)

    def set_data(self, data, tips=None):
        """data: [(file name, date text, value)] or [(label, value)]; tips: full text per column."""
        self.data = [(d[0], d[1], d[2]) if len(d) == 3 else (d[0], "", d[1]) for d in data]
        self.tips = list(tips or [])
        self.update()

    def mouseMoveEvent(self, e):
        for i, (x0, x1) in enumerate(self._slots):
            if x0 <= e.position().x() <= x1 and i < len(self.tips):
                QToolTip.showText(e.globalPosition().toPoint(), self.tips[i], self)
                return
        QToolTip.hideText()

    def paintEvent(self, _e):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        f = QFont("Segoe UI")
        f.setPointSize(8)
        p.setFont(f)
        left, right, top, bottom = 44, 16, 22, 54
        w, h = self.width() - left - right, self.height() - top - bottom
        if w < 40 or h < 40:
            return
        for pct in (0, 25, 50, 75, 100):
            y = top + h - h * pct / 100
            p.setPen(QPen(QColor(T["border"]), 1))
            p.drawLine(left, int(y), left + w, int(y))
            p.setPen(QColor(T["muted"]))
            p.drawText(QRectF(0, y - 8, left - 6, 16), Qt.AlignRight | Qt.AlignVCenter, f"{pct}%")
        ty = top + h - h * self.target / 100
        pen = QPen(QColor("#16A34A"), 1.5, Qt.DashLine)
        p.setPen(pen)
        p.drawLine(left, int(ty), left + w, int(ty))
        p.drawText(QRectF(left + w - 120, ty - 18, 118, 16), Qt.AlignRight, f"Target {self.target:.0f}%")
        if not self.data:
            p.setPen(QColor(T["muted"]))
            p.drawText(QRectF(left, top, w, h), Qt.AlignCenter, "Run two or more analyses to see the trend")
            return
        n = len(self.data)
        slot = w / n
        bw = min(70, slot * 0.6)
        self._slots = [(left + i * slot, left + (i + 1) * slot) for i in range(n)]
        tilt = slot < 92
        for i, (lab, when, v) in enumerate(self.data):
            x = left + i * slot + (slot - bw) / 2
            bh = h * max(0.0, min(100.0, v)) / 100
            last = i == n - 1
            p.setPen(Qt.NoPen)
            p.setBrush(QBrush(QColor(T["accent"] if last else T["select"])))
            p.drawRoundedRect(QRectF(x, top + h - bh, bw, bh), 4, 4)
            p.setPen(QColor(T["text"]))
            fb = QFont(f)
            fb.setBold(True)
            p.setFont(fb)
            p.drawText(QRectF(x - 20, top + h - bh - 18, bw + 40, 16), Qt.AlignHCenter | Qt.AlignBottom, f"{v:.1f}%")
            p.setFont(f)
            p.setPen(QColor(T["muted"]))
            fm = p.fontMetrics()
            cx = left + i * slot + slot / 2
            if tilt:
                p.save()
                p.translate(cx, top + h + 8)
                p.rotate(30)
                txt = fm.elidedText(f"{when}  {lab}" if when else str(lab), Qt.ElideRight, 150)
                p.drawText(QPointF(0, fm.ascent()), txt)
                p.restore()
            else:
                name = fm.elidedText(str(lab), Qt.ElideMiddle, int(slot - 10))
                p.drawText(QRectF(left + i * slot + 2, top + h + 6, slot - 4, 16), Qt.AlignHCenter | Qt.AlignTop, name)
                if when:
                    p.drawText(QRectF(left + i * slot + 2, top + h + 22, slot - 4, 16), Qt.AlignHCenter | Qt.AlignTop,
                               when)


def page_shell(title, sub):
    w = QWidget()
    outer = QVBoxLayout(w)
    outer.setContentsMargins(28, 22, 28, 22)
    outer.setSpacing(12)
    outer.addWidget(label(title, "PageTitle"))
    outer.addWidget(label(sub, "PageSub", wrap=True))
    return w, outer


def write_df(ws, df, start_row=1):
    for j, c in enumerate(df.columns, 1):
        ws.cell(row=start_row, column=j, value=str(c))
    for i, r in enumerate(df.itertuples(index=False), start_row + 1):
        for j, v in enumerate(r, 1):
            ws.cell(row=i, column=j, value=None if (isinstance(v, float) and pd.isna(v)) else v)
    style_header(ws, start_row, len(df.columns))
    ws.freeze_panes = ws.cell(row=start_row + 1, column=1)
    if len(df):
        ws.auto_filter.ref = f"A{start_row}:{get_column_letter(len(df.columns))}{start_row + len(df)}"
    for j, c in enumerate(df.columns, 1):
        ws.column_dimensions[get_column_letter(j)].width = 40 if c in ("name_en", "rule", "Customer Name", "match_basis") else 18


def out_folder():
    d = Path(SETTINGS.get("out_dir") or DEFAULT_OUT)
    d.mkdir(parents=True, exist_ok=True)
    return d


# --------------------------------------------------------------------------- Dashboard
class DashboardPage(QWidget):
    def __init__(self):
        super().__init__()
        lay = QVBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QFrame.NoFrame)
        body, outer = page_shell("Readiness dashboard",
                                 "Where the master stands against the go-live date. Active, in-use records only "
                                 "(dormant and blocked records excluded).")
        scroll.setWidget(body)
        lay.addWidget(scroll)
        self.empty = label("Run an analysis on the Analyse tab to fill the dashboard.", "Hint")
        outer.addWidget(self.empty)
        top = QHBoxLayout()
        gcard = card()
        gl = QVBoxLayout(gcard)
        gl.addWidget(label("Readiness score", "Section"))
        self.gauge = Gauge("ready")
        gl.addWidget(self.gauge)
        self.gauge_note = label("", "PageSub", wrap=True)
        gl.addWidget(self.gauge_note)
        top.addWidget(gcard, 2)
        self.k = {
            "days": KpiCard("Days to go-live", NAVY), "fix": KpiCard("Records to fix (in use)", "#DC2626"),
            "effort": KpiCard("Effort (person-days)", "#B45309"), "rate": KpiCard("Needed per week", TEAL),
            "auto": KpiCard("Auto-fixable findings", "#16A34A"), "dups": KpiCard("Duplicate clusters", NAVY),
        }
        top.addWidget(FlowGrid(self.k.values(), min_w=170, max_cols=3), 5)
        outer.addLayout(top)
        pdf_row = QHBoxLayout()
        self.pdf_btn = QPushButton("Steering committee PDF (one page)")
        self.pdf_btn.setObjectName("Primary")
        self.pdf_btn.setEnabled(False)
        self.pdf_btn.setToolTip("Counts only, no names or VATINs: safe to circulate")
        self.pdf_btn.clicked.connect(self.make_pdf)
        pdf_row.addWidget(self.pdf_btn)
        pdf_row.addStretch(1)
        outer.addLayout(pdf_row)
        self.phase_lbl = label("", "PageSub", wrap=True)
        outer.addWidget(self.phase_lbl)
        row = QGridLayout()
        c1 = card()
        l1 = QVBoxLayout(c1)
        l1.addWidget(label("Findings on in-use records, by category", "Section"))
        self.cat_chart = BarChart()
        l1.addWidget(self.cat_chart)
        l1.addStretch(1)
        row.addWidget(c1, 0, 0)
        c2 = card()
        l2 = QVBoxLayout(c2)
        l2.addWidget(label("Readiness by entity", "Section"))
        self.ent_chart = BarChart("%", 100)
        l2.addWidget(self.ent_chart)
        l2.addStretch(1)
        row.addWidget(c2, 0, 1)
        row.setColumnStretch(0, 1)
        row.setColumnStretch(1, 1)
        outer.addLayout(row)
        c3 = card()
        l3 = QVBoxLayout(c3)
        l3.addWidget(label("Top error codes on in-use records", "Section"))
        self.code_chart = BarChart(label_width=420)
        l3.addWidget(self.code_chart)
        outer.addWidget(c3)
        outer.addStretch(1)

    def make_pdf(self):
        if not getattr(self, "res", None):
            return
        snaps = history.list_snapshots(out_folder())
        trend = [(m["when"][5:10], float(m["readiness"])) for _, m in snaps[-9:-1]]
        out = out_folder() / f"Daqeeq_Steering_{datetime.now():%Y%m%d_%H%M%S}.pdf"
        try:
            build_steering_pdf(self.res, out, trend=trend,
                               golive=tracker.golive_summary(tracker.load_golive(out_folder())))
        except Exception as e:  # noqa: BLE001
            QMessageBox.critical(self, APP_NAME, f"Could not create the PDF:\n{e}")
            return
        open_path(out)

    def load(self, res):
        self.res = res
        self.pdf_btn.setEnabled(True)
        self.empty.setVisible(False)
        f, r = res["findings_df"], res["records_df"]
        use = history.in_use_ids(r)
        fu = f[f["record_id"].isin(use)]
        score = history.readiness(r, f)
        self.gauge.set(score)
        bad = fu.loc[fu["severity"].isin(["Critical", "High"]), "record_id"].nunique()
        self.gauge_note.setText(f"{len(use) - bad:,} of {len(use):,} in-use records have no Critical or High issue.")
        golive = PHASES[SETTINGS["phase"]]
        days = (golive - date.today()).days
        weeks = max(days / 7, 1)
        manual = fu.loc[fu["auto_fixable"] == "No", "record_id"].nunique()
        hours = manual * float(SETTINGS["minutes"]) / 60
        self.k["days"].set(int(days))
        self.k["fix"].set(int(manual))
        self.k["effort"].set(f"{hours / 7:,.1f}")
        self.k["rate"].set(int(round(manual / weeks)))
        self.k["auto"].set(int((fu["auto_fixable"] == "Yes").sum()))
        self.k["dups"].set(int(res["clusters_df"]["cluster_id"].nunique()) if not res["clusters_df"].empty else 0)
        self.phase_lbl.setText(f"Go-live: {SETTINGS['phase']}. Effort assumes {SETTINGS['minutes']} minutes per record "
                               f"and 7-hour person-days ({hours:,.0f} hours). Change these on the Settings tab.")
        palette = ["#3B82F6", "#13A89E", "#F2A900", "#DC2626", "#7C3AED", "#0EA5E9", "#16A34A", "#B45309"]
        self.cat_chart.set_data([(c, int((fu["category"] == c).sum()), palette[i % 8])
                                 for i, c in enumerate(CATEGORIES.values())])
        ents = []
        for e in sorted(r["entity"].unique()):
            ids = use & set(r.loc[r["entity"] == e, "record_id"])
            if ids:
                b = fu.loc[fu["record_id"].isin(ids) & fu["severity"].isin(["Critical", "High"]), "record_id"].nunique()
                v = round(100 * (len(ids) - b) / len(ids), 1)
                ents.append((e, v, "#16A34A" if v >= 85 else AMBER if v >= 60 else "#DC2626"))
        self.ent_chart.set_data(ents)
        top = fu.groupby(["code", "error"]).size().sort_values(ascending=False).head(8)
        self.code_chart.set_data([(f"{c}  {e if len(e) <= 52 else e[:50] + '...'}", int(n), TEAL)
                                  for (c, e), n in top.items()])


# --------------------------------------------------------------------------- Duplicates
class DuplicatesPage(QWidget):
    def __init__(self):
        super().__init__()
        self.members = pd.DataFrame()
        self.decisions = {}
        self.dirty = False
        self.bal_info = ""
        outer = QVBoxLayout(self)
        outer.setContentsMargins(28, 22, 28, 22)
        outer.addWidget(label("Duplicate review", "PageTitle"))
        outer.addWidget(label("Review each cluster, choose the surviving record, then confirm the merge or mark "
                              "it as not duplicates. Export the merge plan for the master data team.", "PageSub", wrap=True))
        bar = QHBoxLayout()
        self.ftype, self.fdec = QComboBox(), QComboBox()
        self.ftype.addItems(["All types", "Exact", "Probable", "Check CR"])
        self.fdec.addItems(["All decisions", "Pending", "Merge confirmed", "Not duplicates"])
        self.fent = QLineEdit()
        self.fent.setPlaceholderText("Filter by entity or name...")
        for w_ in (self.ftype, self.fdec):
            w_.currentIndexChanged.connect(self.apply)
            bar.addWidget(w_)
        self.fent.textChanged.connect(self.apply)
        bar.addWidget(self.fent, 1)
        bal = QPushButton("Load balances...")
        bal.clicked.connect(self.load_balances)
        bar.addWidget(with_info(bal, INFO["balances"]))
        exp = QPushButton("Export merge plan")
        exp.setObjectName("Primary")
        exp.clicked.connect(self.export)
        bar.addWidget(exp)
        outer.addLayout(bar)
        self.count = label("Run an analysis first.", "PageSub")
        outer.addWidget(self.count)
        split = QSplitter(Qt.Horizontal)
        self.sum_model = PandasModel(color_col="decision", colors=DECISION_COLORS)
        self.proxy = MultiFilter()
        self.proxy.setSourceModel(self.sum_model)
        self.sum_view = table_view(self.proxy)
        self.sum_view.selectionModel().currentRowChanged.connect(self.show_cluster)
        split.addWidget(self.sum_view)
        right = QWidget()
        rl = QVBoxLayout(right)
        rl.setContentsMargins(8, 0, 0, 0)
        self.cl_title = label("Select a cluster", "Section")
        rl.addWidget(self.cl_title)
        self.mem_model = PandasModel(color_col="role", colors={"Survivor": "#D9F2E6"})
        self.mem_view = table_view(self.mem_model)
        self.mem_view.setSortingEnabled(False)
        rl.addWidget(self.mem_view, 1)
        btns = QHBoxLayout()
        sv = QPushButton("Set selected as survivor")
        sv.clicked.connect(self.set_survivor)
        mg = QPushButton("Confirm merge  (Ctrl+M)")
        mg.setObjectName("Good")
        mg.clicked.connect(lambda: self.decide("Merge confirmed"))
        nd = QPushButton("Not duplicates  (Ctrl+K)")
        nd.setObjectName("Warn")
        nd.clicked.connect(lambda: self.decide("Not duplicates"))
        for b, key in ((sv, "survivor"), (mg, "merge"), (nd, "notdup")):
            btns.addWidget(with_info(b, INFO[key]))
        rl.addLayout(btns)
        split.addWidget(right)
        split.setSizes([560, 760])
        outer.addWidget(split, 1)
        QShortcut(QKeySequence("Ctrl+M"), self, activated=lambda: self.decide("Merge confirmed"))
        QShortcut(QKeySequence("Ctrl+K"), self, activated=lambda: self.decide("Not duplicates"))

    def pending_count(self):
        return sum(1 for d in self.decisions.values() if d["decision"] != "Pending") if self.dirty else 0

    def load_balances(self):
        if self.members.empty or "cluster_id" not in self.members or not len(self.members):
            QMessageBox.information(self, APP_NAME, "Run an analysis first, then load the balances.")
            return
        f, _ = QFileDialog.getOpenFileName(self, "Balances file (party code, entity, balance)", str(Path.home()),
                                           "Excel or CSV (*.xlsx *.xls *.csv)")
        if not f:
            return
        try:
            bal = balances.load_balances(f)
        except Exception as e:  # noqa: BLE001
            QMessageBox.warning(self, APP_NAME, f"The balances file could not be read.\n\n{e}")
            return
        self.members = balances.apply_balances(self.members, bal)
        for cid, g in self.members.groupby("cluster_id"):
            surv = g.loc[g["suggested_survivor"] == "Yes", "record_id"]
            if len(surv) and self.decisions[cid]["decision"] == "Pending":
                self.decisions[cid]["survivor"] = surv.iloc[0]
        withbal = int((self.members["balance_status"] == "Has balance").sum())
        nodata = int((self.members["balance_status"] == "No balance data").sum())
        transfer = int((self.members["survivor_reason"] == "Transfer balance before merge").sum())
        self.bal_info = (f"Balances loaded from {Path(f).name}: {withbal} code(s) with a balance, "
                         f"{transfer} to transfer before merge, {nodata} not in the file.")
        self.refresh_summary()
        self.show_cluster()

    def load(self, res):
        c = res["clusters_df"]
        self.members = c.copy() if not c.empty else pd.DataFrame(columns=["cluster_id"])
        self.decisions = {}
        self.dirty = False
        self.bal_info = ""
        for cid, g in self.members.groupby("cluster_id"):
            surv = g.loc[g["suggested_survivor"] == "Yes", "record_id"]
            self.decisions[cid] = {"decision": "Pending", "survivor": surv.iloc[0] if len(surv) else g["record_id"].iloc[0]}
        self.refresh_summary()

    def refresh_summary(self):
        rows = []
        for cid, g in self.members.groupby("cluster_id", sort=False):
            d = self.decisions[cid]
            sv = g.loc[g["record_id"] == d["survivor"]]
            rows.append({"cluster_id": cid, "type": g["type"].iloc[0], "records": len(g),
                         "entities": ", ".join(sorted(g["entity"].unique())),
                         "name": sv["name_en"].iloc[0] if len(sv) else "", "match_basis": g["match_basis"].iloc[0],
                         "survivor_code": sv["customer_code"].iloc[0] if len(sv) else "", "decision": d["decision"]})
        cur = self.sum_view.currentIndex().row()
        self.sum_model.set_df(pd.DataFrame(rows, columns=["cluster_id", "type", "records", "entities", "name",
                                                          "match_basis", "survivor_code", "decision"]))
        self.sum_view.resizeColumnsToContents()
        self.apply()
        if cur >= 0 and cur < self.proxy.rowCount():
            self.sum_view.selectRow(cur)

    def apply(self):
        self.proxy.set_filters({"type": "" if self.ftype.currentIndex() == 0 else self.ftype.currentText(),
                                "decision": "" if self.fdec.currentIndex() == 0 else self.fdec.currentText()},
                               self.fent.text(), ["entities", "name", "cluster_id"])
        done = sum(1 for d in self.decisions.values() if d["decision"] != "Pending")
        self.count.setText(f"{self.proxy.rowCount():,} of {len(self.decisions):,} clusters shown, {done:,} decided"
                           + (f"   |   {self.bal_info}" if self.bal_info else ""))

    def current_cid(self):
        i = self.sum_view.currentIndex()
        if not i.isValid():
            return None
        row = self.proxy.mapToSource(i).row()
        return self.sum_model.df.iloc[row]["cluster_id"]

    def show_cluster(self, *_):
        cid = self.current_cid()
        if not cid:
            return
        g = self.members[self.members["cluster_id"] == cid].copy()
        d = self.decisions[cid]
        g.insert(0, "role", ["Survivor" if rid == d["survivor"] else "Merge into survivor" for rid in g["record_id"]])
        if "balance" in g.columns:
            g["balance"] = [("" if pd.isna(v) else f"{v:,.3f}") for v in g["balance"]]
        self.mem_model.set_df(g.drop(columns=["cluster_id", "suggested_survivor"]))
        self.mem_view.resizeColumnsToContents()
        self.cl_title.setText(f"Cluster {cid}: {g['type'].iloc[0]}, {len(g)} records, matched on {g['match_basis'].iloc[0]}"
                              f"  |  Decision: {d['decision']}")

    def set_survivor(self):
        cid = self.current_cid()
        i = self.mem_view.currentIndex().row()
        if cid and i >= 0:
            self.decisions[cid]["survivor"] = self.mem_model.df.iloc[i]["record_id"]
            self.dirty = True
            self.show_cluster()
            self.refresh_summary()

    def decide(self, decision):
        cid = self.current_cid()
        if not cid:
            return
        self.decisions[cid]["decision"] = decision
        self.dirty = True
        row = self.sum_view.currentIndex().row()
        self.refresh_summary()
        if row + 1 < self.proxy.rowCount():
            self.sum_view.selectRow(row + 1)

    def plan(self):
        rows = []
        for m in self.members.to_dict("records"):
            d = self.decisions[m["cluster_id"]]
            surv = self.members[self.members["record_id"] == d["survivor"]]["customer_code"].iloc[0]
            if d["decision"] == "Not duplicates":
                role = "Keep separate"
            elif m["record_id"] == d["survivor"]:
                role = "Survivor"
            else:
                role = f"Merge into {surv}" + ("" if d["decision"] == "Merge confirmed" else " (pending)")
            bal_v = m.get("balance") if "balance" in m else None
            bal_v = None if bal_v is None or (isinstance(bal_v, float) and pd.isna(bal_v)) else float(bal_v)
            transfer = (bal_v if (bal_v and m["record_id"] != d["survivor"] and d["decision"] != "Not duplicates")
                        else 0.0)
            reason = m.get("survivor_reason", "") if m["record_id"] == d["survivor"] else ""
            if m["record_id"] == d["survivor"] and not reason:
                reason = "Chosen by reviewer" if "survivor_reason" in m else "Most complete record"
            rows.append({"cluster_id": m["cluster_id"], "type": m["type"], "decision": d["decision"], "role": role,
                         "record_id": m["record_id"], "entity": m["entity"], "customer_code": m["customer_code"],
                         "name_en": m["name_en"], "vatin": m["vatin"], "city": m["city"],
                         "last_txn_date": m["last_txn_date"], "match_basis": m["match_basis"],
                         "balance": "" if bal_v is None else round(bal_v, 3),
                         "balance_to_transfer": round(transfer, 3) if transfer else "",
                         "survivor_reason": reason or ("Transfer balance before merge" if transfer else "")})
        return pd.DataFrame(rows)

    def export(self):
        if self.members.empty:
            QMessageBox.information(self, APP_NAME, "No duplicate clusters to export.")
            return
        plan = self.plan()
        out = out_folder() / f"Daqeeq_Merge_Plan_{datetime.now():%Y%m%d_%H%M%S}_CONFIDENTIAL.xlsx"
        wb = Workbook()
        s = wb.active
        s.title = "Summary"
        d = wb.create_sheet("Merge plan")
        write_df(d, plan)
        print_setup(d, landscape=True)
        sheet_link(d.cell(row=1, column=len(plan.columns) + 2), "Summary", text="Back to Summary")
        n = len(plan) + 1
        s["A1"] = "Duplicate merge plan: summary"
        s["A1"].font = Font(size=14, bold=True, color="1F3864")
        s["A2"] = "Live formulas on the Merge plan sheet."
        s["A4"], s["B4"], s["C4"] = "Measure", "Records", "Clusters"
        style_header(s, 4, 3)
        items = [("All records in clusters", "*"), ("Merge confirmed", "Merge confirmed"),
                 ("Not duplicates", "Not duplicates"), ("Pending", "Pending")]
        for k, (lab, crit) in enumerate(items, start=5):
            s.cell(row=k, column=1, value=lab)
            s.cell(row=k, column=2, value=f"=COUNTIF('Merge plan'!$C$2:$C${n},\"{crit}\")")
            s.cell(row=k, column=3, value=f"=SUMPRODUCT(1/COUNTIF('Merge plan'!$A$2:$A${n},'Merge plan'!$A$2:$A${n}&\"\"))"
                   if crit == "*" else
                   f"=COUNTIFS('Merge plan'!$C$2:$C${n},\"{crit}\",'Merge plan'!$D$2:$D${n},\"Survivor\")"
                   if crit != "Not duplicates" else
                   f"=SUMPRODUCT(('Merge plan'!$C$2:$C${n}=\"Not duplicates\")/COUNTIF('Merge plan'!$A$2:$A${n},'Merge plan'!$A$2:$A${n}&\"\"))")
        s.cell(row=10, column=1, value="Records to block after merge")
        s.cell(row=10, column=2, value=f"=COUNTIFS('Merge plan'!$C$2:$C${n},\"Merge confirmed\",'Merge plan'!$D$2:$D${n},\"Merge into*\")")
        s.cell(row=11, column=1, value="Total balance in duplicate clusters")
        s.cell(row=11, column=2, value=f"=SUM('Merge plan'!$M$2:$M${n})").number_format = "#,##0.000"
        s.cell(row=12, column=1, value="Balance to transfer before merge")
        s.cell(row=12, column=2, value=f"=SUM('Merge plan'!$N$2:$N${n})").number_format = "#,##0.000"
        s.cell(row=13, column=1, value="Codes with zero or no balance: block straight away")
        s.cell(row=13, column=2, value=f"=COUNTIFS('Merge plan'!$D$2:$D${n},\"Merge into*\",'Merge plan'!$N$2:$N${n},\"\")")
        sheet_link(s.cell(row=15, column=1), "Merge plan", text="Open the merge plan")
        s.column_dimensions["A"].width = 34
        print_setup(s, landscape=False, title_rows="1:2")
        wb.save(out)
        self.dirty = False
        open_path(out)


# --------------------------------------------------------------------------- Auto-Fix
class AutoFixPage(QWidget):
    analyse_file = Signal(str)

    def __init__(self):
        super().__init__()
        self.res, self.fixes = None, pd.DataFrame()
        self.dirty = False
        outer = QVBoxLayout(self)
        outer.setContentsMargins(28, 22, 28, 22)
        outer.addWidget(label("Auto-fix and corrections", "PageTitle"))
        outer.addWidget(label("Auto = mechanical clean-ups with one right answer. Review = a person must confirm. "
                              "Approve, then export an ERP update file or a corrected master to re-test. "
                              "Nothing is written to your ERP.", "PageSub", wrap=True))
        bar = QHBoxLayout()
        self.fkind, self.frule, self.fapp = QComboBox(), QComboBox(), QComboBox()
        self.fkind.addItems(["All kinds", "Auto", "Review"])
        self.frule.addItem("All rules")
        self.fapp.addItems(["All", "Approved", "Not approved"])
        for w_ in (self.fkind, self.frule, self.fapp):
            w_.currentIndexChanged.connect(self.apply)
            bar.addWidget(w_)
        self.search = QLineEdit()
        self.search.setPlaceholderText("Search customer code, name or value...")
        self.search.textChanged.connect(self.apply)
        bar.addWidget(self.search, 1)
        outer.addLayout(bar)
        acts = QHBoxLayout()
        for text, fn, obj in (("Approve all Auto", self.approve_auto, "Good"),
                              ("Approve selected", lambda: self.set_selected("Yes"), None),
                              ("Un-approve selected", lambda: self.set_selected("No"), None),
                              ("Export ERP update file", self.export_update, "Primary"),
                              ("Export corrected master", self.export_master, None),
                              ("Analyse corrected master", self.reanalyse, None)):
            b = QPushButton(text)
            if obj:
                b.setObjectName(obj)
            b.clicked.connect(fn)
            key = {"Approve all Auto": "approve_auto", "Approve selected": "approve_sel",
                   "Export ERP update file": "erp", "Export corrected master": "corrected"}.get(text)
            acts.addWidget(with_info(b, INFO[key]) if key else b)
        acts.addStretch(1)
        outer.addLayout(acts)
        self.count = label("Run an analysis first.", "PageSub")
        outer.addWidget(self.count)
        self.model = PandasModel(color_col="kind", colors=KIND_COLORS)
        self.proxy = MultiFilter()
        self.proxy.setSourceModel(self.model)
        self.view = table_view(self.proxy)
        self.view.setSelectionMode(QAbstractItemView.ExtendedSelection)
        outer.addWidget(self.view, 1)
        self.last_master = None

    def pending_count(self):
        return int((self.fixes["approved"] == "Yes").sum()) if self.dirty and len(self.fixes) else 0

    def load(self, res):
        self.res = res
        self.dirty = False
        self.fixes = propose_fixes(res["prepared_df"], res["findings_df"], res["records_df"])
        self.frule.blockSignals(True)
        self.frule.clear()
        self.frule.addItems(["All rules"] + sorted(self.fixes["rule"].unique().tolist()))
        self.frule.blockSignals(False)
        self.refresh()

    def refresh(self):
        self.model.set_df(self.fixes)
        self.view.resizeColumnsToContents()
        for i in range(self.model.columnCount()):
            self.view.setColumnWidth(i, min(self.view.columnWidth(i), 300))
        self.apply()

    def apply(self):
        app_v = {0: "", 1: "Yes", 2: "No"}[self.fapp.currentIndex()]
        self.proxy.set_filters({"kind": "" if self.fkind.currentIndex() == 0 else self.fkind.currentText(),
                                "rule": "" if self.frule.currentIndex() <= 0 else self.frule.currentText(),
                                "approved": app_v}, self.search.text(),
                               ["customer_code", "name_en", "current_value", "proposed_value"])
        ok = int((self.fixes["approved"] == "Yes").sum()) if len(self.fixes) else 0
        self.count.setText(f"{self.proxy.rowCount():,} of {len(self.fixes):,} proposals shown, {ok:,} approved")

    def approve_auto(self):
        if len(self.fixes):
            self.fixes.loc[self.fixes["kind"] == "Auto", "approved"] = "Yes"
            self.dirty = True
            self.refresh()

    def set_selected(self, val):
        rows = sorted({self.proxy.mapToSource(i).row() for i in self.view.selectionModel().selectedRows()})
        if not rows:
            return
        self.fixes.loc[self.fixes.index[rows], "approved"] = val
        self.dirty = True
        self.refresh()
        # keep the same rows selected so the next action applies to them too
        from PySide6.QtCore import QItemSelection, QItemSelectionModel
        sel = QItemSelection()
        for r in rows:
            pi = self.proxy.mapFromSource(self.model.index(r, 0))
            if pi.isValid():
                sel.select(pi, pi)
        self.view.selectionModel().select(sel, QItemSelectionModel.ClearAndSelect | QItemSelectionModel.Rows)

    def _need(self):
        if not self.res or not len(self.fixes):
            QMessageBox.information(self, APP_NAME, "Run an analysis first.")
            return False
        if not (self.fixes["approved"] == "Yes").any():
            QMessageBox.information(self, APP_NAME, "Approve at least one proposal first.")
            return False
        return True

    def export_update(self):
        if not self._need():
            return
        out = out_folder() / f"Daqeeq_ERP_Update_{datetime.now():%Y%m%d_%H%M%S}_CONFIDENTIAL.xlsx"
        wb = Workbook()
        s = wb.active
        s.title = "Summary"
        ch = wb.create_sheet("Changes")
        write_df(ch, self.fixes)
        print_setup(ch, landscape=True)
        sheet_link(ch.cell(row=1, column=len(self.fixes.columns) + 2), "Summary", text="Back to Summary")
        up = erp_update_rows(self.fixes)
        u = wb.create_sheet("ERP upload")
        write_df(u, up)
        print_setup(u, landscape=True)
        sheet_link(u.cell(row=1, column=len(up.columns) + 2), "Summary", text="Back to Summary")
        n = len(self.fixes) + 1
        s["A1"] = "Proposed master data corrections: summary"
        s["A1"].font = Font(size=14, bold=True, color="1F3864")
        s["A2"] = "Live formulas on the Changes sheet. The ERP upload sheet holds approved changes only."
        s["A4"], s["B4"], s["C4"], s["D4"] = "Rule", "Kind", "Proposed", "Approved"
        style_header(s, 4, 4)
        rules = self.fixes[["rule", "kind"]].drop_duplicates().sort_values(["kind", "rule"])
        r = 4
        for rr in rules.itertuples(index=False):
            r += 1
            s.cell(row=r, column=1, value=rr.rule)
            s.cell(row=r, column=2, value=rr.kind)
            s.cell(row=r, column=3, value=f"=COUNTIF(Changes!$H$2:$H${n},$A{r})")
            s.cell(row=r, column=4, value=f'=COUNTIFS(Changes!$H$2:$H${n},$A{r},Changes!$J$2:$J${n},"Yes")')
        r += 1
        s.cell(row=r, column=1, value="Total").font = Font(bold=True)
        s.cell(row=r, column=3, value=f"=SUM(C5:C{r - 1})").font = Font(bold=True)
        s.cell(row=r, column=4, value=f"=SUM(D5:D{r - 1})").font = Font(bold=True)
        s.cell(row=r + 1, column=1, value="Records in the ERP upload")
        s.cell(row=r + 1, column=4, value=f"=COUNTA('ERP upload'!$B$2:$B${len(up) + 1})")
        sheet_link(s.cell(row=r + 3, column=1), "Changes", text="Open all proposed changes")
        sheet_link(s.cell(row=r + 4, column=1), "ERP upload", text="Open the ERP upload sheet")
        s.column_dimensions["A"].width = 48
        print_setup(s, landscape=False, title_rows="1:2")
        wb.save(out)
        self.dirty = False
        open_path(out)

    def export_master(self):
        if not self._need():
            return None
        cm = corrected_master(self.res["prepared_df"], self.fixes)
        stem = Path(self.res.get("input", "master")).stem
        out = out_folder() / f"{stem}_corrected_{datetime.now():%Y%m%d_%H%M%S}.xlsx"
        wb = Workbook()
        ws = wb.active
        ws.title = "Customer Master"
        write_df(ws, cm)
        for row in ws.iter_rows(min_row=2):
            for c in row:
                c.number_format = "@"
        print_setup(ws, landscape=True)
        wb.save(out)
        self.dirty = False
        self.last_master = out
        open_path(out.parent)
        return out

    def reanalyse(self):
        out = self.last_master or self.export_master()
        if out:
            self.analyse_file.emit(str(out))


# --------------------------------------------------------------------------- Progress
class ProgressPage(QWidget):
    def __init__(self):
        super().__init__()
        self.det, self.summ = None, None
        outer = QVBoxLayout(self)
        outer.setContentsMargins(28, 22, 28, 22)
        outer.addWidget(label("Clean-up progress", "PageTitle"))
        outer.addWidget(label("Every analysis saves a snapshot (codes only, no names or VATINs). Compare a baseline "
                              "with a later run to see what was resolved, what is new and how readiness moved.",
                              "PageSub", wrap=True))
        top = QHBoxLayout()
        runs = card()
        rl = QVBoxLayout(runs)
        rl.addWidget(label("Analysis runs", "Section"))
        frow = QHBoxLayout()
        frow.addWidget(QLabel("Show runs for"))
        self.group = QComboBox()
        self.group.setMinimumContentsLength(28)
        self.group.setSizeAdjustPolicy(QComboBox.AdjustToMinimumContentsLengthWithIcon)
        self.group.currentIndexChanged.connect(self.show_runs)
        frow.addWidget(self.group, 1)
        rl.addLayout(frow)
        self.runs = QTableWidget(0, 6)
        self.runs.setHorizontalHeaderLabels(["", "When", "Input file", "Records", "Findings", "Readiness %"])
        self.runs.verticalHeader().setVisible(False)
        self.runs.horizontalHeader().setSectionResizeMode(2, QHeaderView.Stretch)
        self.runs.horizontalHeader().setSectionResizeMode(0, QHeaderView.ResizeToContents)
        self.runs.horizontalHeader().setSectionResizeMode(1, QHeaderView.ResizeToContents)
        self.runs.setEditTriggers(QAbstractItemView.NoEditTriggers)
        rl.addWidget(self.runs)
        sel = QGridLayout()
        self.base, self.cur = QComboBox(), QComboBox()
        for cb in (self.base, self.cur):
            cb.setMinimumContentsLength(18)
            cb.setSizeAdjustPolicy(QComboBox.AdjustToMinimumContentsLengthWithIcon)
        sel.addWidget(QLabel("Baseline"), 0, 0)
        sel.addWidget(self.base, 0, 1)
        sel.addWidget(QLabel("Compare with"), 0, 2)
        sel.addWidget(self.cur, 0, 3)
        sel.setColumnStretch(1, 1)
        sel.setColumnStretch(3, 1)
        brow = QHBoxLayout()
        go = QPushButton("Compare")
        go.setObjectName("Primary")
        go.clicked.connect(self.compare)
        rf = QPushButton("Refresh")
        rf.clicked.connect(self.refresh)
        ex = QPushButton("Export comparison")
        ex.clicked.connect(self.export)
        for b in (go, rf, ex):
            brow.addWidget(b)
        brow.addStretch(1)
        dl = QPushButton("Delete selected runs")
        dl.clicked.connect(self.delete_selected)
        ca = QPushButton("Clear all history")
        ca.clicked.connect(self.clear_all)
        brow.addWidget(with_info(dl, INFO["del_runs"]))
        brow.addWidget(with_info(ca, INFO["clear_runs"]))
        rl.addLayout(sel)
        rl.addLayout(brow)
        self.runs.setMinimumHeight(170)
        top.addWidget(runs, 1)
        outer.addLayout(top)
        tc = card()
        tl = QVBoxLayout(tc)
        tl.addWidget(label("Readiness trend (last 10 runs; the latest run is highlighted)", "Section"))
        self.trend = ColumnChart()
        tl.addWidget(self.trend)
        outer.addWidget(tc)
        self.k = {"res": KpiCard("Resolved", "#16A34A"), "new": KpiCard("New", "#DC2626"),
                  "rem": KpiCard("Remaining", NAVY), "ready": KpiCard("Readiness change", TEAL)}
        outer.addWidget(FlowGrid(self.k.values(), min_w=170, max_cols=4))
        self.table = QTableWidget(0, 6)
        self.table.setHorizontalHeaderLabels(["Error category", "Before", "After", "Resolved", "New", "Change %"])
        self.table.verticalHeader().setVisible(False)
        self.table.horizontalHeader().setSectionResizeMode(0, QHeaderView.Stretch)
        self.table.setEditTriggers(QAbstractItemView.NoEditTriggers)
        self.table.setMinimumHeight(330)
        outer.addWidget(self.table, 1)
        self.snaps = []

    def refresh(self):
        self.all_snaps = history.list_snapshots(out_folder())
        groups = list(dict.fromkeys(history.run_group(m) for _, m in self.all_snaps))
        keep = self.group.currentText()
        self.group.blockSignals(True)
        self.group.clear()
        self.group.addItems(["All files"] + groups)
        if keep in groups:
            self.group.setCurrentText(keep)          # otherwise "All files": monthly exports often have new names
        self.group.blockSignals(False)
        self.show_runs()

    def show_runs(self):
        g = self.group.currentText()
        self.snaps = [s for s in getattr(self, "all_snaps", [])
                      if g in ("", "All files") or history.run_group(s[1]) == g]
        self.runs.setRowCount(len(self.snaps))
        self.base.clear()
        self.cur.clear()
        for i, (pth, m) in enumerate(self.snaps):
            tick = QTableWidgetItem()
            tick.setFlags(Qt.ItemIsUserCheckable | Qt.ItemIsEnabled)
            tick.setCheckState(Qt.Unchecked)
            self.runs.setItem(i, 0, tick)
            for j, v in enumerate((m["when"], m["input"], f"{m['records']:,}", f"{m['findings']:,}", f"{m['readiness']}"), 1):
                self.runs.setItem(i, j, QTableWidgetItem(v))
            name = f"{m['when']}  {m['input']}"
            self.base.addItem(name)
            self.cur.addItem(name)
        if self.snaps:
            self.base.setCurrentIndex(0)
            self.cur.setCurrentIndex(len(self.snaps) - 1)
        last = self.snaps[-10:]
        self.trend.set_data([(Path(m["input"]).stem, m["when"][5:16].replace("T", " "), float(m["readiness"]))
                             for _, m in last],
                            [f"{m['input']}\n{m['when'][:16].replace('T', ' ')}\n{m.get('records', '')} records, "
                             f"readiness {float(m['readiness']):.1f}%" for _, m in last])

    def ticked(self):
        return [self.snaps[i][0] for i in range(self.runs.rowCount())
                if self.runs.item(i, 0) and self.runs.item(i, 0).checkState() == Qt.Checked]

    def delete_selected(self):
        paths = self.ticked()
        if not paths:
            QMessageBox.information(self, APP_NAME, "Tick the runs to delete in the first column.")
            return
        if QMessageBox.question(self, APP_NAME, f"Delete {len(paths)} selected run(s) from the history?\n\n"
                                "Only the progress records are removed. Your Excel reports and input files are "
                                "not touched.") != QMessageBox.Yes:
            return
        history.delete_snapshots(paths)
        self.det = None
        self.refresh()

    def clear_all(self):
        if not getattr(self, "all_snaps", []):
            QMessageBox.information(self, APP_NAME, "There are no runs in the history.")
            return
        if QMessageBox.question(self, APP_NAME, f"Delete all {len(self.all_snaps)} runs from the history and start "
                                "the readiness trend fresh?\n\nYour Excel reports and input files are not "
                                "touched.") != QMessageBox.Yes:
            return
        history.delete_snapshots([pth for pth, _ in self.all_snaps])
        self.det = None
        self.refresh()

    def compare(self):
        if len(self.snaps) < 2:
            QMessageBox.information(self, APP_NAME, "Run at least two analyses to compare progress.")
            return
        (bp, bm), (cp, cm) = self.snaps[self.base.currentIndex()], self.snaps[self.cur.currentIndex()]
        self.det, self.summ = history.compare(bp, cp)
        self.meta = (bm, cm)
        vc = self.det["status"].value_counts()
        self.k["res"].set(int(vc.get("Resolved", 0)))
        self.k["new"].set(int(vc.get("New", 0)))
        self.k["rem"].set(int(vc.get("Remaining", 0)))
        self.k["ready"].set(f"{cm['readiness'] - bm['readiness']:+.1f} pts")
        self.table.setRowCount(len(self.summ))
        for i, r in enumerate(self.summ.itertuples(index=False)):
            for j, v in enumerate(r):
                it = QTableWidgetItem(f"{v:,}" if isinstance(v, int) else f"{v:+.1f}%" if isinstance(v, float) else str(v))
                if j:
                    it.setTextAlignment(Qt.AlignRight | Qt.AlignVCenter)
                self.table.setItem(i, j, it)

    def export(self):
        if self.det is None:
            QMessageBox.information(self, APP_NAME, "Compare two runs first.")
            return
        bm, cm = self.meta
        out = out_folder() / f"Progress_{datetime.now():%Y%m%d_%H%M%S}.xlsx"
        wb = Workbook()
        s = wb.active
        s.title = "Summary"
        d = wb.create_sheet("Detail")
        det = self.det[["status", "entity", "customer_code", "code", "category", "severity", "in_use"]]
        write_df(d, det)
        print_setup(d, landscape=True)
        sheet_link(d.cell(row=1, column=len(det.columns) + 2), "Summary", text="Back to Summary")
        n = len(det) + 1
        s["A1"] = "Clean-up progress"
        s["A1"].font = Font(size=14, bold=True, color="1F3864")
        s["A2"] = f"Baseline: {bm['when']} {bm['input']} (readiness {bm['readiness']}%)   |   " \
                  f"Compared: {cm['when']} {cm['input']} (readiness {cm['readiness']}%)"
        heads = ["Error category", "Resolved", "New", "Remaining", "Before", "After", "Change %"]
        for j, h in enumerate(heads, 1):
            s.cell(row=4, column=j, value=h)
        style_header(s, 4, len(heads))
        r = 4
        for cat in CATEGORIES.values():
            r += 1
            s.cell(row=r, column=1, value=cat)
            for j, st in ((2, "Resolved"), (3, "New"), (4, "Remaining")):
                s.cell(row=r, column=j, value=f'=COUNTIFS(Detail!$A$2:$A${n},"{st}",Detail!$E$2:$E${n},$A{r})')
            s.cell(row=r, column=5, value=f"=B{r}+D{r}")
            s.cell(row=r, column=6, value=f"=C{r}+D{r}")
            s.cell(row=r, column=7, value=f"=IF(E{r}=0,0,(F{r}-E{r})/E{r})")
            s.cell(row=r, column=7).number_format = "0.0%"
        r += 1
        s.cell(row=r, column=1, value="Total").font = Font(bold=True)
        for j in range(2, 7):
            col = get_column_letter(j)
            s.cell(row=r, column=j, value=f"=SUM({col}5:{col}{r - 1})").font = Font(bold=True)
        s.cell(row=r, column=7, value=f"=IF(E{r}=0,0,(F{r}-E{r})/E{r})").number_format = "0.0%"
        s.cell(row=r + 2, column=1, value="Readiness score before / after (%)")
        s.cell(row=r + 2, column=2, value=bm["readiness"])
        s.cell(row=r + 2, column=3, value=cm["readiness"])
        s.cell(row=r + 2, column=4, value=f"=C{r + 2}-B{r + 2}")
        sheet_link(s.cell(row=r + 4, column=1), "Detail", text="Open the detail (each finding and its status)")
        s.column_dimensions["A"].width = 36
        print_setup(s, landscape=True, title_rows="1:2")
        wb.save(out)
        open_path(out)


# --------------------------------------------------------------------------- Settings
class OwnerEditor(QFrame):
    """Edit the Owner list of values and assign an owner to each error code."""

    def __init__(self):
        super().__init__()
        self.setObjectName("Card")
        lay = QHBoxLayout(self)
        lay.setContentsMargins(16, 14, 16, 14)
        left = QVBoxLayout()
        left.addWidget(label("Owner list (LOV)", "Section"))
        left.addWidget(label("Teams or people who clear findings.", "PageSub", wrap=True))
        self.lst = QListWidget()
        self.lst.setMinimumHeight(260)
        left.addWidget(self.lst, 1)
        r1 = QHBoxLayout()
        for text, fn in (("Add...", self.add), ("Rename...", self.rename), ("Delete", self.delete)):
            b = QPushButton(text)
            b.clicked.connect(fn)
            r1.addWidget(b)
        left.addLayout(r1)
        rs = QPushButton("Reset owners to defaults")
        rs.clicked.connect(self.reset)
        left.addWidget(rs)
        lay.addLayout(left, 2)
        right = QVBoxLayout()
        right.addWidget(label("Owner for each error code", "Section"))
        bulk = QHBoxLayout()
        bulk.addWidget(QLabel("Assign selected codes to"))
        self.bulk = QComboBox()
        bulk.addWidget(self.bulk, 1)
        ab = QPushButton("Apply")
        ab.clicked.connect(self.assign_selected)
        bulk.addWidget(ab)
        right.addLayout(bulk)
        self.tbl = QTableWidget(0, 4)
        self.tbl.setHorizontalHeaderLabels(["Code", "Severity", "Error", "Owner"])
        self.tbl.verticalHeader().setVisible(False)
        self.tbl.setSelectionBehavior(QAbstractItemView.SelectRows)
        self.tbl.setEditTriggers(QAbstractItemView.NoEditTriggers)
        self.tbl.horizontalHeader().setSectionResizeMode(2, QHeaderView.Stretch)
        self.tbl.setMinimumHeight(30 * len(CATALOGUE) + 40)   # all codes visible; the page scrolls
        right.addWidget(self.tbl, 1)
        lay.addLayout(right, 5)
        self.owners, self.assign = [], {}
        self.load_values()

    # state <-> widgets
    def load_values(self):
        self.owners = list(SETTINGS["owners"])
        self.assign = {code: (SETTINGS["owner_map"].get(code) or CATALOGUE[code].owner) for code in CATALOGUE}
        for o in self.assign.values():
            if o not in self.owners:
                self.owners.append(o)
        self.render()

    def render(self):
        self.lst.clear()
        for o in self.owners:
            n = sum(1 for v in self.assign.values() if v == o)
            self.lst.addItem(f"{o}   ({n} codes)")
        self.bulk.clear()
        self.bulk.addItems(self.owners)
        self.tbl.setRowCount(len(CATALOGUE))
        for i, (code, d) in enumerate(CATALOGUE.items()):
            for j, v in enumerate((code, d.severity, d.title)):
                it = QTableWidgetItem(v)
                if j == 1:
                    it.setBackground(QColor(SEV_COLORS[d.severity]))
                self.tbl.setItem(i, j, it)
            cb = QComboBox()
            cb.addItems(self.owners)
            cb.setCurrentText(self.assign[code])
            cb.currentTextChanged.connect(lambda val, c=code: self._set(c, val))
            self.tbl.setCellWidget(i, 3, cb)
        self.tbl.setColumnWidth(0, 70)
        self.tbl.setColumnWidth(1, 80)
        self.tbl.setColumnWidth(3, 230)

    def _set(self, code, val):
        if val:
            self.assign[code] = val
            for i, o in enumerate(self.owners):
                n = sum(1 for v in self.assign.values() if v == o)
                self.lst.item(i).setText(f"{o}   ({n} codes)")

    def result(self):
        """(owners list, map of codes whose owner differs from the default)."""
        omap = {c: o for c, o in self.assign.items() if o != CATALOGUE[c].owner}
        return list(self.owners), omap

    # actions
    def _ask_name(self, title, text=""):
        name, ok = QInputDialog.getText(self, title, "Owner name:", text=text)
        name = (name or "").strip()
        if not ok or not name:
            return None
        if len(name) > OWNER_MAX:
            QMessageBox.warning(self, APP_NAME, f"Keep owner names under {OWNER_MAX} characters.")
            return None
        if name.lower() in (o.lower() for o in self.owners if o != text):
            QMessageBox.warning(self, APP_NAME, f"'{name}' is already in the list.")
            return None
        return name

    def _selected_owner(self):
        i = self.lst.currentRow()
        return (i, self.owners[i]) if 0 <= i < len(self.owners) else (-1, None)

    def add(self):
        name = self._ask_name("Add owner")
        if name:
            self.owners.append(name)
            self.render()
            self.lst.setCurrentRow(len(self.owners) - 1)

    def rename(self):
        i, old = self._selected_owner()
        if old is None:
            QMessageBox.information(self, APP_NAME, "Select an owner in the list first.")
            return
        name = self._ask_name("Rename owner", old)
        if name and name != old:
            self.owners[i] = name
            self.assign = {c: (name if o == old else o) for c, o in self.assign.items()}
            self.render()
            self.lst.setCurrentRow(i)

    def delete(self):
        i, old = self._selected_owner()
        if old is None:
            QMessageBox.information(self, APP_NAME, "Select an owner in the list first.")
            return
        if len(self.owners) == 1:
            QMessageBox.warning(self, APP_NAME, "Keep at least one owner.")
            return
        used = [c for c, o in self.assign.items() if o == old]
        if used:
            others = [o for o in self.owners if o != old]
            repl, ok = QInputDialog.getItem(self, "Delete owner",
                                            f"'{old}' owns {len(used)} error codes. Reassign them to:", others, 0, False)
            if not ok:
                return
            self.assign = {c: (repl if o == old else o) for c, o in self.assign.items()}
        self.owners.pop(i)
        self.render()

    def assign_selected(self):
        rows = sorted({ix.row() for ix in self.tbl.selectionModel().selectedRows()})
        if not rows:
            QMessageBox.information(self, APP_NAME, "Select one or more error codes in the table first.")
            return
        target = self.bulk.currentText()
        for r in rows:
            self.tbl.cellWidget(r, 3).setCurrentText(target)

    def reset(self):
        self.owners = list(DEFAULT_OWNERS)
        self.assign = {c: d.owner for c, d in CATALOGUE.items()}
        self.render()


class SettingsPage(QWidget):
    saved = Signal()
    theme_changed = Signal()
    take_tour = Signal()

    def _swatch(self):
        self.accent_sw.setStyleSheet(f"background:{SETTINGS.get('accent', '#13A89E')}; border-radius:6px;")
        self.accent_btn.setEnabled(self.theme.currentText() == CUSTOM)

    def preview_theme(self, name):
        SETTINGS["theme"] = name
        apply_settings()
        save_settings()
        self._swatch()
        self.theme_changed.emit()

    def pick_accent(self):
        c = QColorDialog.getColor(QColor(SETTINGS.get("accent", "#13A89E")), self, "Accent colour")
        if c.isValid():
            SETTINGS["accent"] = c.name()
            self.preview_theme(CUSTOM)

    def set_tour(self, on):
        SETTINGS["tour"] = bool(on)
        save_settings()

    def __init__(self):
        super().__init__()
        holder = QVBoxLayout(self)
        holder.setContentsMargins(0, 0, 0, 0)
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QFrame.NoFrame)
        body = QWidget()
        scroll.setWidget(body)
        holder.addWidget(scroll)
        outer = QVBoxLayout(body)
        outer.setContentsMargins(28, 22, 28, 22)
        outer.addWidget(label("Settings", "PageTitle"))
        outer.addWidget(label("Saved on this computer and applied to the next analysis.", "PageSub"))
        c = card()
        form = QFormLayout(c)
        form.setContentsMargins(18, 16, 18, 16)
        self.dorm = QSpinBox()
        self.dorm.setRange(1, 10)
        self.dorm.setSuffix(" years")
        self.fuzzy = QSpinBox()
        self.fuzzy.setRange(80, 100)
        self.fuzzy.setSuffix(" % name similarity")
        self.phase = QComboBox()
        self.phase.addItems(list(PHASES))
        self.minutes = QSpinBox()
        self.minutes.setRange(1, 120)
        self.minutes.setSuffix(" minutes per record")
        orow = QHBoxLayout()
        self.out = QLineEdit()
        ob = QPushButton("...")
        ob.setObjectName("Tiny")
        ob.setFixedWidth(36)
        ob.clicked.connect(self.pick)
        orow.addWidget(self.out)
        orow.addWidget(ob)
        form.addRow("Dormant after no transaction for", self.dorm)
        form.addRow("Probable duplicate threshold", self.fuzzy)
        self.main_ent = QLineEdit()
        self.main_ent.setPlaceholderText("Entity code, for example OPCO-TRADING (optional)")
        form.addRow("Main entity (duplicate survivor tie-break)", with_info(self.main_ent, INFO["main_entity"]))
        form.addRow("Go-live phase for countdown", self.phase)
        form.addRow("Effort estimate", self.minutes)
        form.addRow("Default output folder", orow)
        outer.addWidget(c)
        btns = QHBoxLayout()
        sv = QPushButton("Save settings")
        sv.setObjectName("Primary")
        sv.clicked.connect(self.save)
        rs = QPushButton("Reset these to defaults")
        rs.clicked.connect(self.reset)
        btns.addWidget(sv)
        btns.addWidget(rs)
        btns.addStretch(1)
        outer.addLayout(btns)
        self.msg = label("", "PageSub")
        outer.addWidget(self.msg)
        outer.addWidget(label("Lower the duplicate threshold to catch more possible duplicates (more to review); raise it "
                              "for fewer, stronger matches. Phase dates follow Tax Authority Decision No. 189/2026.",
                              "Hint", wrap=True))
        outer.addSpacing(8)
        outer.addWidget(label("Payments, New Party Check and column mappings", "PageTitle"))
        pc = card()
        pf = QFormLayout(pc)
        pf.setContentsMargins(18, 16, 18, 16)
        self.exempt = QLineEdit(", ".join(SETTINGS.get("rcm_exempt") or []))
        self.exempt.setPlaceholderText("Country codes Treasury confirmed need no intermediary bank, e.g. AE, SA")
        pf.addRow("No intermediary bank needed for", self.exempt)
        self.user_name = QLineEdit(SETTINGS.get("user_name", ""))
        self.user_name.setPlaceholderText("Shown on New Party Check PDFs as 'Checked by'")
        pf.addRow("Your name", self.user_name)
        clr = QPushButton("Clear New Party Check reference data")
        clr.clicked.connect(self.clear_reference)
        pf.addRow("", clr)
        self.map_list = QListWidget()
        self.map_list.setMaximumHeight(120)
        mrow = QHBoxLayout()
        ren = QPushButton("Rename")
        ren.clicked.connect(self.rename_mapping)
        dele = QPushButton("Delete")
        dele.clicked.connect(self.delete_mapping)
        mrow.addWidget(ren)
        mrow.addWidget(dele)
        mrow.addStretch(1)
        pf.addRow("Saved column mappings", self.map_list)
        pf.addRow("", mrow)
        outer.addWidget(pc)
        self.fill_mappings()
        outer.addSpacing(8)
        outer.addWidget(label("Software updates", "PageTitle"))
        up = card()
        uf = QFormLayout(up)
        uf.setContentsMargins(18, 16, 18, 16)
        self.ver_lbl = label("", "PageSub", wrap=True)
        uf.addRow("Installed version", self.ver_lbl)
        urow = QHBoxLayout()
        ins = QPushButton("Install patch...")
        ins.clicked.connect(self.install_patch)
        rem = QPushButton("Remove patch")
        rem.clicked.connect(self.remove_patch)
        urow.addWidget(with_info(ins, INFO["patch_install"]))
        urow.addWidget(with_info(rem, INFO["patch_remove"]))
        urow.addStretch(1)
        uf.addRow("", urow)
        outer.addWidget(up)
        self.show_version()
        outer.addSpacing(8)
        outer.addWidget(label("Appearance and guided tour", "PageTitle"))
        ap = card()
        af = QFormLayout(ap)
        af.setContentsMargins(18, 16, 18, 16)
        self.theme = QComboBox()
        self.theme.addItems(THEME_NAMES)
        self.theme.setCurrentText(SETTINGS.get("theme", "Navy & Teal"))
        self.theme.currentTextChanged.connect(self.preview_theme)
        arow = QHBoxLayout()
        self.accent_btn = QPushButton("Choose accent colour...")
        self.accent_btn.clicked.connect(self.pick_accent)
        self.accent_sw = QLabel()
        self.accent_sw.setFixedSize(26, 26)
        arow.addWidget(self.accent_btn)
        arow.addWidget(self.accent_sw)
        arow.addStretch(1)
        self.tour_chk = QCheckBox("Show the guided tour every time the app starts")
        self.tour_chk.setChecked(bool(SETTINGS.get("tour", True)))
        self.tour_chk.toggled.connect(self.set_tour)
        tour_btn = QPushButton("Take the tour now")
        tour_btn.clicked.connect(lambda: self.take_tour.emit())
        af.addRow("Theme", self.theme)
        af.addRow("Custom accent", arow)
        af.addRow("", self.tour_chk)
        af.addRow("", tour_btn)
        af.addRow(label("Themes change the screen only. Excel reports and the steering PDF keep the standard navy "
                        "house style so printed packs look the same for every user.", "PageSub", wrap=True))
        outer.addWidget(ap)
        self._swatch()
        outer.addSpacing(8)
        outer.addWidget(label("Owners", "PageTitle"))
        outer.addWidget(label("The Owner column in every report, findings sheet and export comes from here. "
                              "Click Save settings to keep changes; they apply to the next analysis.", "PageSub", wrap=True))
        self.owners = OwnerEditor()
        outer.addWidget(self.owners)
        sv2 = QPushButton("Save settings")
        sv2.setObjectName("Primary")
        sv2.clicked.connect(self.save)
        r2 = QHBoxLayout()
        r2.addWidget(sv2)
        r2.addStretch(1)
        outer.addLayout(r2)
        outer.addStretch(1)
        self.show_values()

    def show_values(self):
        self.dorm.setValue(int(SETTINGS["dormant_years"]))
        self.fuzzy.setValue(int(SETTINGS["fuzzy"]))
        self.main_ent.setText(SETTINGS.get("main_entity", ""))
        self.phase.setCurrentText(SETTINGS["phase"])
        self.minutes.setValue(int(SETTINGS["minutes"]))
        self.out.setText(SETTINGS["out_dir"])

    def pick(self):
        d = QFileDialog.getExistingDirectory(self, "Default output folder", self.out.text())
        if d:
            self.out.setText(d)

    def fill_mappings(self):
        self.map_list.clear()
        for n, m in (SETTINGS.get("mappings") or {}).items():
            self.map_list.addItem(f"{n}   (saved {m.get('saved', '')})")

    def _sel_mapping(self):
        i = self.map_list.currentRow()
        names = list((SETTINGS.get("mappings") or {}).keys())
        return names[i] if 0 <= i < len(names) else None

    def rename_mapping(self):
        n = self._sel_mapping()
        if not n:
            return
        new, ok = QInputDialog.getText(self, APP_NAME, "New name", text=n)
        if ok and new.strip() and new.strip() != n:
            SETTINGS["mappings"][new.strip()] = SETTINGS["mappings"].pop(n)
            save_settings()
            self.fill_mappings()

    def delete_mapping(self):
        n = self._sel_mapping()
        if n and QMessageBox.question(self, APP_NAME, f"Delete the saved mapping '{n}'?") == QMessageBox.Yes:
            SETTINGS["mappings"].pop(n, None)
            save_settings()
            self.fill_mappings()

    def show_version(self):
        built = getattr(sys, "_daqeeq_built", __version__)
        if PATCH.get("dir"):
            txt = f"Daqeeq {PATCH.get('version') or __version__} (patch installed on the built-in {built})"
        elif PATCH.get("failed"):
            txt = (f"Daqeeq {built} (built-in). The installed patch {PATCH.get('version', '')} could not start and "
                   f"was skipped: {PATCH['failed']}. Remove it, or install a newer patch.")
        else:
            txt = f"Daqeeq {built} (built-in, no patch installed)"
        self.ver_lbl.setText(txt)

    def install_patch(self):
        import patching
        f, _ = QFileDialog.getOpenFileName(self, "Install Daqeeq patch", str(Path.home() / "Downloads"),
                                           "Daqeeq patch (*.dqp)")
        if not f:
            return
        built = getattr(sys, "_daqeeq_built", __version__)
        try:
            m = patching.read_patch(f, patching.public_key(ROOT), built)
        except patching.PatchError as e:
            QMessageBox.warning(self, APP_NAME, f"The patch was not installed.\n\n{e}")
            return
        if QMessageBox.question(self, APP_NAME, f"Install Daqeeq patch {m.get('version')}?\n\n"
                                f"{m.get('notes', '')}\n\nIt takes effect the next time you start Daqeeq.") != QMessageBox.Yes:
            return
        try:
            patching.install(f, patching.public_key(ROOT), built)
        except (patching.PatchError, OSError) as e:
            QMessageBox.warning(self, APP_NAME, f"The patch was not installed.\n\n{e}")
            return
        self.ver_lbl.setText(f"Patch {m.get('version')} installed. Close and restart Daqeeq to use it.")

    def remove_patch(self):
        import patching
        if not patching.ACTIVE.exists():
            QMessageBox.information(self, APP_NAME, "No patch is installed.")
            return
        if QMessageBox.question(self, APP_NAME, "Remove the installed patch and go back to the version built into "
                                "this program? It takes effect the next time you start Daqeeq.") != QMessageBox.Yes:
            return
        patching.remove()
        self.ver_lbl.setText("Patch removed. Close and restart Daqeeq to use the built-in version.")

    def clear_reference(self):
        if QMessageBox.question(self, APP_NAME, "Delete the reference copies used by New Party Check? "
                                "They are rebuilt the next time you analyse a master.") == QMessageBox.Yes:
            n = refindex.clear_all()
            self.msg.setText(f"Reference data cleared ({n} file(s)).")

    def save(self):
        owners, omap = self.owners.result()
        SETTINGS.update({"dormant_years": self.dorm.value(), "fuzzy": self.fuzzy.value(),
                         "phase": self.phase.currentText(), "minutes": self.minutes.value(),
                         "out_dir": self.out.text() or str(DEFAULT_OUT), "owners": owners, "owner_map": omap,
                         "rcm_exempt": [c.strip().upper() for c in self.exempt.text().replace(";", ",").split(",")
                                        if c.strip()],
                         "user_name": self.user_name.text().strip(),
                         "main_entity": self.main_ent.text().strip()})
        apply_settings()
        if save_settings():
            self.msg.setText(f"Saved {datetime.now():%H:%M:%S}. Applies to the next analysis.")
        else:
            self.msg.setText("Could not save the settings file.")
        self.saved.emit()

    def reset(self):
        """Resets the general settings; owners have their own reset button."""
        for k in ("dormant_years", "fuzzy", "phase", "minutes", "out_dir"):
            SETTINGS[k] = DEFAULT_SETTINGS[k]
        self.show_values()
        self.save()


# --------------------------------------------------------------------------- Cross-check
class FilePick(QWidget):
    def __init__(self, caption, filt="Master data (*.xlsx *.xls *.xlsm *.csv)"):
        super().__init__()
        self.path, self.filt = None, filt
        lay = QHBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        self.edit = QLineEdit()
        self.edit.setPlaceholderText(caption)
        self.edit.setReadOnly(True)
        b = QPushButton("Browse...")
        b.clicked.connect(self.browse)
        lay.addWidget(self.edit, 1)
        lay.addWidget(b)

    def browse(self):
        f, _ = QFileDialog.getOpenFileName(self, self.edit.placeholderText(), str(Path.home()), self.filt)
        if f:
            try:
                guard_file(f)
            except WrongFileError as e:
                QMessageBox.warning(self, APP_NAME, str(e))
                return
            self.path = Path(f)
            self.edit.setText(self.path.name)


class FnWorker(QThread):
    done = Signal(object)
    failed = Signal(str)

    def __init__(self, fn, *a, **k):
        super().__init__()
        self.fn, self.a, self.k = fn, a, k

    def run(self):
        try:
            self.done.emit(self.fn(*self.a, **self.k))
        except Exception as e:  # noqa: BLE001
            self.failed.emit(str(e))


class CrossCheckPage(QWidget):
    def __init__(self):
        super().__init__()
        self.res, self.worker = None, None
        outer = QVBoxLayout(self)
        outer.setContentsMargins(28, 22, 28, 22)
        outer.setSpacing(12)
        outer.addWidget(label("Customer-vendor cross-check", "PageTitle"))
        outer.addWidget(label("Finds parties held in both masters (matched on VATIN, then CR, then legal name) and flags "
                              "conflicting VATINs or names and missing intercompany codes. Runs offline.",
                              "PageSub", wrap=True))
        c = card()
        f = QFormLayout(c)
        f.setContentsMargins(18, 16, 18, 16)
        self.cust, self.vend = FilePick("Customer master"), FilePick("Vendor master")
        self.own = FilePick("Own entities (optional: identifies group companies)")
        self.mask = QCheckBox("Masked output (shareable)")
        f.addRow("Customer master", self.cust)
        f.addRow("Vendor master", self.vend)
        f.addRow("Own entities", with_info(self.own, INFO["own"]))
        f.addRow("", self.mask)
        self.go_btn = QPushButton("Run cross-check")
        self.go_btn.setObjectName("Primary")
        self.go_btn.clicked.connect(self.start)
        f.addRow(self.go_btn)
        outer.addWidget(c)
        self.progress = QProgressBar()
        self.progress.setRange(0, 0)
        self.progress.setVisible(False)
        outer.addWidget(self.progress)
        self.k = {"pairs": KpiCard("Matched pairs"), "review": KpiCard("To review", "#DC2626"),
                  "vat": KpiCard("VATIN conflicts", "#B45309"), "ic": KpiCard("Intercompany code missing", "#B45309")}
        outer.addWidget(FlowGrid(self.k.values(), min_w=170, max_cols=4))
        self.model = PandasModel(color_col="Action", colors={"Review": "#FFF2CC"})
        self.view = table_view(self.model)
        self.view.setMinimumHeight(320)
        outer.addWidget(self.view, 1)
        row = QHBoxLayout()
        self.open_btn = QPushButton("Open Excel report")
        self.open_btn.setEnabled(False)
        self.open_btn.clicked.connect(lambda: open_path(self.res["output"]))
        row.addWidget(self.open_btn)
        row.addStretch(1)
        outer.addLayout(row)

    def start(self):
        if not (self.cust.path and self.vend.path):
            QMessageBox.information(self, APP_NAME, "Choose both the customer and the vendor master.")
            return
        self.go_btn.setEnabled(False)
        self.progress.setVisible(True)
        self.worker = FnWorker(crosscheck.run_crosscheck, self.cust.path, self.vend.path, out_folder(),
                               mask=self.mask.isChecked(), own_file=self.own.path)
        self.worker.done.connect(self.finished)
        self.worker.failed.connect(self.failed)
        self.worker.start()

    def failed(self, msg):
        self.go_btn.setEnabled(True)
        self.progress.setVisible(False)
        QMessageBox.critical(self, APP_NAME, f"The cross-check could not finish:\n\n{msg}")

    def finished(self, res):
        self.res = res
        self.go_btn.setEnabled(True)
        self.progress.setVisible(False)
        df = res["df"]
        self.k["pairs"].set(int(res["matches"]))
        self.k["review"].set(int(res["review"]))
        self.k["vat"].set(int(df["Issue"].str.contains("VATIN").sum()) if len(df) else 0)
        self.k["ic"].set(int(df["Issue"].str.contains("Intercompany").sum()) if len(df) else 0)
        show = df.drop(columns=["Customer record", "Vendor record"], errors="ignore")
        if len(show):
            show = show.sort_values("Action", ascending=False, kind="stable")
        self.model.set_df(show)
        self.view.resizeColumnsToContents()
        for i in range(self.model.columnCount()):
            self.view.setColumnWidth(i, min(self.view.columnWidth(i), 300))
        wrap_rows(self.view)
        self.open_btn.setEnabled(True)


# --------------------------------------------------------------------------- E-invoice XML
class EInvoicePage(QWidget):
    def __init__(self):
        super().__init__()
        self.files, self.results, self.report, self.worker = [], [], None, None
        outer = QVBoxLayout(self)
        outer.setContentsMargins(28, 22, 28, 22)
        outer.setSpacing(12)
        outer.addWidget(label("E-invoice XML check", "PageTitle"))
        outer.addWidget(label("Validates UBL invoices, credit notes, self-billing documents and Tax Data Documents with "
                              f"the official OTA validation files ({config.PINT_VERSION.split('(')[0].strip()}). "
                              "Files are checked on this PC only. Use it on ERP test invoices before UAT.",
                              "PageSub", wrap=True))
        bar = QHBoxLayout()
        add = QPushButton("Add XML files...")
        add.clicked.connect(self.add_files)
        addd = QPushButton("Add a folder...")
        addd.clicked.connect(self.add_folder)
        clr = QPushButton("Clear")
        clr.clicked.connect(self.clear)
        self.go_btn = QPushButton("Validate")
        self.go_btn.setObjectName("Primary")
        self.go_btn.clicked.connect(self.start)
        for b in (add, addd, clr, self.go_btn):
            bar.addWidget(b)
        self.count_lbl = label("No files", "PageSub")
        bar.addWidget(self.count_lbl, 1)
        outer.addLayout(bar)
        if not einvoice.available():
            outer.addWidget(label("The XML engine (Saxon-HE) is not installed in this build.", "BadgeBad"))
            self.go_btn.setEnabled(False)
        self.progress = QProgressBar()
        self.progress.setVisible(False)
        outer.addWidget(self.progress)
        self.k = {"files": KpiCard("Files checked"), "ok": KpiCard("Accepted", "#16A34A"),
                  "warn": KpiCard("Accepted with warnings", "#B45309"), "bad": KpiCard("Rejected", "#DC2626")}
        outer.addWidget(FlowGrid(self.k.values(), min_w=170, max_cols=4))
        split = QSplitter(Qt.Vertical)
        self.fmodel = PandasModel(color_col="Verdict", colors={"Rejected": "#F4CCCC", "Accepted with warnings": "#FFF2CC",
                                                                "Accepted": "#D9F2E6"})
        self.fview = table_view(self.fmodel)
        self.fview.selectionModel().currentRowChanged.connect(self.show_issues)
        self.imodel = PandasModel(color_col="Flag", colors={"fatal": "#F4CCCC", "warning": "#FFF2CC"})
        self.iview = table_view(self.imodel)
        split.addWidget(self.fview)
        split.addWidget(self.iview)
        split.setMinimumHeight(380)
        outer.addWidget(split, 1)
        row = QHBoxLayout()
        self.open_btn = QPushButton("Open Excel report")
        self.open_btn.setEnabled(False)
        self.open_btn.clicked.connect(lambda: open_path(self.report))
        row.addWidget(self.open_btn)
        row.addStretch(1)
        outer.addLayout(row)

    def _set_files(self, files):
        self.files = list(dict.fromkeys(self.files + [Path(f) for f in files]))
        self.count_lbl.setText(f"{len(self.files)} file(s) ready")

    def add_files(self):
        fs, _ = QFileDialog.getOpenFileNames(self, "E-invoice XML files", str(Path.home()), "XML (*.xml)")
        self._set_files(fs)

    def add_folder(self):
        d = QFileDialog.getExistingDirectory(self, "Folder with XML files", str(Path.home()))
        if d:
            self._set_files(sorted(Path(d).rglob("*.xml")))

    def clear(self):
        self.files = []
        self.count_lbl.setText("No files")

    def start(self):
        if not self.files:
            QMessageBox.information(self, APP_NAME, "Add one or more XML files first.")
            return
        self.go_btn.setEnabled(False)
        self.progress.setVisible(True)
        self.progress.setRange(0, len(self.files))
        self.worker = FnWorker(einvoice.validate_many, self.files, out_folder())
        self.worker.done.connect(self.finished)
        self.worker.failed.connect(self.failed)
        self.worker.start()

    def failed(self, msg):
        self.go_btn.setEnabled(True)
        self.progress.setVisible(False)
        QMessageBox.critical(self, APP_NAME, f"Validation could not finish:\n\n{msg}")

    def finished(self, out):
        self.results, self.report = out
        self.go_btn.setEnabled(True)
        self.progress.setVisible(False)
        r = self.results
        self.k["files"].set(len(r))
        self.k["ok"].set(sum(x["verdict"] == "Accepted" for x in r))
        self.k["warn"].set(sum(x["verdict"] == "Accepted with warnings" for x in r))
        self.k["bad"].set(sum(x["verdict"] == "Rejected" for x in r))
        self.fmodel.set_df(pd.DataFrame([{"File": x["file"], "Document": x["document"], "Verdict": x["verdict"],
                                          "Fatal": x["fatal"], "Warnings": x["warning"]} for x in r]))
        self.fview.resizeColumnsToContents()
        self.open_btn.setEnabled(bool(self.report))
        if r:
            self.fview.selectRow(0)
            self.show_issues(self.fmodel.index(0, 0))

    def show_issues(self, cur, _prev=None):
        if not cur.isValid() or not self.results:
            return
        row = self.fview.model().data(self.fview.model().index(cur.row(), 0))
        res = next((x for x in self.results if x["file"] == row), None)
        iss = pd.DataFrame(res["issues"] if res else [], columns=["rule", "flag", "message", "location"])
        iss["short"] = iss["location"].map(_short_xpath)
        self.imodel.set_df(iss.rename(columns={"rule": "Rule", "flag": "Flag", "message": "Message",
                                               "short": "Location"})[["Rule", "Flag", "Message", "Location"]])
        self._full_xpath = list(iss["location"])
        self.imodel.tips = {3: self._full_xpath}
        self.iview.setColumnWidth(0, 110)
        self.iview.setColumnWidth(1, 70)
        self.iview.setColumnWidth(2, max(420, self.iview.viewport().width() - 110 - 70 - 300))
        wrap_rows(self.iview)


# --------------------------------------------------------------------------- New Party Check
class NewPartyPage(QWidget):
    need_index = Signal()

    def __init__(self):
        super().__init__()
        self.result, self.alt_index = None, None
        outer = QVBoxLayout(self)
        outer.setContentsMargins(28, 22, 28, 22)
        outer.setSpacing(10)
        outer.addWidget(label("New party check", "PageTitle"))
        outer.addWidget(label("Check a new customer or supplier before it is created in the ERP: the same rules as a "
                              "full analysis, plus a search for existing codes. Runs offline.", "PageSub", wrap=True))
        top = QHBoxLayout()
        top.addWidget(QLabel("Party type"))
        self.mtype = QComboBox()
        self.mtype.addItems(["Customer", "Vendor", "Own entity"])
        self.mtype.currentTextChanged.connect(self.build_form)
        top.addWidget(self.mtype)
        self.ref_lbl = label("", "PageSub", wrap=True)
        top.addWidget(self.ref_lbl, 1)
        other = QPushButton("Use another file...")
        other.clicked.connect(self.use_other)
        top.addWidget(other)
        outer.addLayout(top)
        self.form_card = card()
        self.form = QGridLayout(self.form_card)
        self.form.setContentsMargins(18, 14, 18, 14)
        self.form.setHorizontalSpacing(14)
        outer.addWidget(self.form_card)
        row = QHBoxLayout()
        chk = QPushButton("Check party")
        chk.setObjectName("Primary")
        chk.clicked.connect(self.check)
        clr = QPushButton("Clear form")
        clr.clicked.connect(lambda: [e.clear() for e in self.inputs.values()])
        self.pdf_btn = QPushButton("Save PDF evidence")
        self.pdf_btn.setEnabled(False)
        self.pdf_btn.clicked.connect(self.save_pdf)
        for b in (chk, clr, self.pdf_btn):
            row.addWidget(b)
        row.addStretch(1)
        outer.addLayout(row)
        self.verdict = label("", "Section")
        outer.addWidget(self.verdict)
        self.iss_model = PandasModel(color_col="Severity", colors=SEV_COLORS)
        self.iss_view = table_view(self.iss_model)
        self.iss_view.setMinimumHeight(150)
        outer.addWidget(label("Data checks", "Section"))
        outer.addWidget(self.iss_view)
        self.match_model = PandasModel(color_col="Strength", colors={"Strong": "#F4CCCC", "Possible": "#FFF2CC"})
        self.match_view = table_view(self.match_model)
        self.match_view.setMinimumHeight(150)
        outer.addWidget(label("Existing codes that may be the same party", "Section"))
        outer.addWidget(self.match_view)
        self.inputs = {}
        self.build_form("Customer")
        self.refresh_index()

    def build_form(self, mt):
        old = {f: e.text() for f, e in self.inputs.items()}
        while self.form.count():
            w = self.form.takeAt(0).widget()
            if w:
                w.deleteLater()
        self.inputs = {}
        fields = partycheck.form_fields(mt)
        half = (len(fields) + 1) // 2
        for k, (f, lab) in enumerate(fields):
            col, row = (0, k) if k < half else (2, k - half)
            self.form.addWidget(QLabel(lab), row, col)
            e = QLineEdit(old.get(f, ""))
            self.form.addWidget(e, row, col + 1)
            self.inputs[f] = e
        self.form.setColumnStretch(1, 1)
        self.form.setColumnStretch(3, 1)
        self.refresh_index()

    def refresh_index(self):
        mt = self.mtype.currentText() if hasattr(self, "mtype") else "Customer"
        ix = self.alt_index if self.alt_index and self.alt_index.get("mt") == mt else refindex.load_index(mt)
        self.index = ix
        if ix is None:
            self.ref_lbl.setText(f"No {mt.lower()} master analysed yet. Run it once on the Analyse tab, or use another "
                                 "file, so new parties can be checked for duplicates.")
            return
        warn = f"  Out of date ({ix['age_days']} days): re-run the Analyse tab with a fresh export." if ix["stale"] else ""
        self.ref_lbl.setText(f"Checking against: {ix['source']}, {ix['records']:,} records, saved "
                             f"{ix['saved']:%d %b %Y}" + (f" ({ix['age_days']} days old)." if ix['age_days'] else ".")
                             + warn)

    def use_other(self):
        f, _ = QFileDialog.getOpenFileName(self, "Master to check against", str(Path.home()),
                                           "Master data (*.xlsx *.xls *.xlsm *.csv)")
        if not f:
            return
        try:
            ix = refindex.index_from_file(f, self.mtype.currentText())
        except Exception as e:  # noqa: BLE001
            QMessageBox.warning(self, APP_NAME, f"That file could not be used.\n\n{e}")
            return
        ix["mt"] = self.mtype.currentText()
        self.alt_index = ix
        self.refresh_index()

    def check(self):
        vals = {f: e.text().strip() for f, e in self.inputs.items()}
        if not vals.get("name_en") and not vals.get("vatin"):
            QMessageBox.information(self, APP_NAME, "Enter at least the legal name or the VAT number.")
            return
        mt = self.mtype.currentText()
        other_mt = {"Customer": "Vendor", "Vendor": "Customer"}.get(mt)
        other = refindex.load_index(other_mt) if other_mt else None
        self.result = partycheck.check_party(vals, mt, self.index, other)
        r = self.result
        col = {"Ready to create": "#16A34A", "Create after review": "#B45309"}.get(r["verdict"], "#DC2626")
        self.verdict.setText(f"Result: {r['verdict']}")
        self.verdict.setStyleSheet(f"color:{col}; font-size:14pt;")
        self.iss_model.set_df(pd.DataFrame(r["issues"], columns=["Code", "Severity", "Problem", "Rule", "Field",
                                                                 "How to fix"]))
        self.iss_view.resizeColumnsToContents()
        wrap_rows(self.iss_view)
        m = pd.DataFrame(r["matches"] + r["other_side"], columns=["Strength", "Entity", "Code", "Name", "VAT number",
                                                                    "Signal"])
        if len(m):
            m["VAT number"] = m["VAT number"].map(lambda v: mask_identifier(v) if v else "")
        self.match_model.set_df(m)
        self.match_view.resizeColumnsToContents()
        wrap_rows(self.match_view)
        self.pdf_btn.setEnabled(True)

    def save_pdf(self):
        if not self.result:
            return
        out = out_folder() / f"Daqeeq_NewParty_Check_{datetime.now():%Y%m%d_%H%M%S}.pdf"
        try:
            partycheck.write_evidence_pdf(self.result, out, SETTINGS.get("user_name", ""))
        except Exception as e:  # noqa: BLE001
            QMessageBox.critical(self, APP_NAME, f"Could not create the PDF:\n{e}")
            return
        open_path(out)


# --------------------------------------------------------------------------- Action Tracker
class ActionTrackerPage(QWidget):
    def __init__(self):
        super().__init__()
        outer = QVBoxLayout(self)
        outer.setContentsMargins(28, 22, 28, 22)
        outer.setSpacing(10)
        outer.addWidget(label("Action tracker", "PageTitle"))
        outer.addWidget(label("Findings on in-use records become tasks for each owner team. Dormant records are blocked, "
                              "not tracked. Items close by themselves when the next analysis no longer finds them.",
                              "PageSub", wrap=True))
        bar = QHBoxLayout()
        self.mt, self.fown, self.fstat = QComboBox(), QComboBox(), QComboBox()
        self.mt.addItems(["Customer", "Vendor", "Own entity"])
        self.fstat.addItems(["Open and in progress", "All", "Overdue", "Fixed", "Won't fix"])
        for w_ in (self.mt, self.fown, self.fstat):
            w_.currentIndexChanged.connect(self.apply)
            bar.addWidget(w_)
        self.mt.currentIndexChanged.connect(self.refresh)
        self.search = QLineEdit()
        self.search.setPlaceholderText("Search code, entity or party code...")
        self.search.textChanged.connect(self.apply)
        bar.addWidget(self.search, 1)
        outer.addLayout(bar)
        self.k = {"open": KpiCard("Open"), "overdue": KpiCard("Overdue", "#DC2626"),
                  "done": KpiCard("Fixed", "#16A34A"), "pct": KpiCard("Completed", TEAL)}
        outer.addWidget(FlowGrid(self.k.values(), min_w=150, max_cols=4))
        team = card()
        tl = QVBoxLayout(team)
        tl.addWidget(label("Open items by owner team", "Section"))
        self.team_chart = BarChart()
        tl.addWidget(self.team_chart)
        outer.addWidget(team)
        acts = QHBoxLayout()
        self.set_status = QComboBox()
        self.set_status.addItems(["Open", "In progress", "Fixed", "Won't fix"])
        ap = QPushButton("Set status of selected")
        ap.clicked.connect(self.apply_status)
        self.set_owner = QComboBox()
        self.set_owner.addItems(SETTINGS.get("owners") or list(DEFAULT_OWNERS))
        ao = QPushButton("Reassign selected")
        ao.clicked.connect(self.apply_owner)
        self.due = QDateEdit(QDate.currentDate().addDays(30))
        self.due.setCalendarPopup(True)
        self.due.setDisplayFormat("dd-MMM-yyyy")
        ad = QPushButton("Set due date")
        ad.clicked.connect(self.apply_due)
        ex = QPushButton("Export per team")
        ex.setObjectName("Primary")
        ex.clicked.connect(self.export)
        for w_ in (self.set_status, ap, self.set_owner, ao, self.due, ad):
            acts.addWidget(w_)
        acts.addStretch(1)
        acts.addWidget(ex)
        outer.addLayout(acts)
        self.model = PandasModel(color_col="Status", colors={"Open": "#FDE2E2", "In progress": "#FFF2CC",
                                                             "Fixed": "#D9F2E6", "Fixed (auto)": "#D9F2E6",
                                                             "Won't fix": "#E5E7EB"})
        self.proxy = MultiFilter()
        self.proxy.setSourceModel(self.model)
        self.view = table_view(self.proxy)
        self.view.setSelectionMode(QAbstractItemView.ExtendedSelection)
        self.view.setMinimumHeight(320)
        outer.addWidget(self.view, 1)
        self.df = pd.DataFrame()
        self.refresh()

    def refresh(self):
        self.df = tracker.actions_frame(out_folder(), self.mt.currentText())
        if len(self.df):
            self.df["title"] = self.df["code"].map(lambda c: CATALOGUE[c].title if c in CATALOGUE else "")
            self.df["overdue"] = self.df["overdue"].map(lambda v: "Yes" if v else "")
            self.df = self.df[["key", "status", "overdue", "due", "owner", "severity", "entity", "party_code", "code",
                               "title", "opened", "closed", "note"]]
            self.df.columns = ["key", "Status", "Overdue", "Due", "Owner", "Severity", "Entity", "Party code", "Code",
                               "Error", "Opened", "Closed", "Note"]
        self.fown.blockSignals(True)
        cur = self.fown.currentText()
        self.fown.clear()
        self.fown.addItems(["All owners"] + (sorted(self.df["Owner"].unique()) if len(self.df) else []))
        if cur:
            self.fown.setCurrentText(cur)
        self.fown.blockSignals(False)
        self.model.set_df(self.df.drop(columns=["key"]) if len(self.df) else self.df)
        self.view.resizeColumnsToContents()
        self.apply()

    def apply(self):
        st = self.fstat.currentText()
        filt = {"Owner": "" if self.fown.currentIndex() <= 0 else self.fown.currentText()}
        if st == "Open and in progress":
            filt["Status"] = ("Open", "In progress")
        if st == "Fixed":
            filt["Status"] = ("Fixed", "Fixed (auto)")
        if st == "Won't fix":
            filt["Status"] = "Won't fix"
        if st == "Overdue":
            filt["Overdue"] = "Yes"
        self.proxy.set_filters(filt, self.search.text(), ["Code", "Entity", "Party code", "Error"])

        d = self.df
        if len(d):
            live = d[d["Status"].isin(["Open", "In progress"])]
            done = d[d["Status"].isin(["Fixed", "Fixed (auto)", "Won't fix"])]
            self.k["open"].set(len(live))
            self.k["overdue"].set(int((live["Overdue"] == "Yes").sum()))
            self.k["done"].set(len(done))
            self.k["pct"].v.setText(f"{100 * len(done) / len(d):.0f}%")
            tc = live.groupby("Owner").size().sort_values(ascending=False)
            self.team_chart.set_data([(o, float(n), T["accent"]) for o, n in tc.items()])
        else:
            for k in ("open", "overdue", "done"):
                self.k[k].set(0)
            self.k["pct"].v.setText("-")
            self.team_chart.set_data([])

    def _selected_keys(self):
        rows = sorted({self.proxy.mapToSource(i).row() for i in self.view.selectionModel().selectedRows()})
        return [self.df.iloc[r]["key"] for r in rows]

    def _update(self, **ch):
        keys = self._selected_keys()
        if not keys:
            QMessageBox.information(self, APP_NAME, "Select one or more items first.")
            return
        tracker.update_items(out_folder(), self.mt.currentText(), keys, **ch)
        self.refresh()

    def apply_status(self):
        self._update(status=self.set_status.currentText())

    def apply_owner(self):
        self._update(owner=self.set_owner.currentText())

    def apply_due(self):
        self._update(due=self.due.date().toString("yyyy-MM-dd"))

    def export(self):
        d = self.df[self.df["Status"].isin(["Open", "In progress"])] if len(self.df) else self.df
        if not len(d):
            QMessageBox.information(self, APP_NAME, "There are no open items to export.")
            return
        folder = out_folder() / f"Daqeeq_Actions_{self.mt.currentText().replace(' ', '')}_{datetime.now():%Y%m%d_%H%M%S}"
        folder.mkdir(parents=True, exist_ok=True)
        for owner, g in d.groupby("Owner"):
            wb = Workbook()
            s = wb.active
            s.title = "Summary"
            it = wb.create_sheet("Items")
            g2 = g.drop(columns=["key"]).reset_index(drop=True)
            write_df(it, g2)
            print_setup(it, landscape=True)
            n = len(g2) + 1
            sheet_link(it.cell(row=1, column=len(g2.columns) + 2), "Summary", text="Back to Summary")
            s["A1"] = f"Action list: {owner}"
            s["A1"].font = Font(size=14, bold=True, color="1F3864")
            s["A2"] = f"{self.mt.currentText()} master. Exported {datetime.now():%d %b %Y %H:%M}. Live formulas on Items."
            s["A4"], s["B4"] = "Measure", "Count"
            style_header(s, 4, 2)
            rows = [("Items", f"=COUNTA(Items!$A$2:$A${n})"),
                    ("Open", f'=COUNTIF(Items!$A$2:$A${n},"Open")'),
                    ("In progress", f'=COUNTIF(Items!$A$2:$A${n},"In progress")'),
                    ("Overdue", f'=COUNTIF(Items!$B$2:$B${n},"Yes")'),
                    ("Critical", f'=COUNTIF(Items!$E$2:$E${n},"Critical")'),
                    ("High", f'=COUNTIF(Items!$E$2:$E${n},"High")')]
            for k, (a, f) in enumerate(rows, 5):
                s.cell(row=k, column=1, value=a)
                s.cell(row=k, column=2, value=f)
            sheet_link(s.cell(row=12, column=1), "Items", text="Open the item list")
            s.column_dimensions["A"].width = 28
            print_setup(s, landscape=False, title_rows="1:2")
            safe = "".join(ch for ch in owner if ch.isalnum() or ch in " -_").strip() or "Unassigned"
            wb.save(folder / f"Actions_{safe}.xlsx")
        open_path(folder)


# --------------------------------------------------------------------------- Go-live Checklist
class GoLivePage(QWidget):
    def __init__(self):
        super().__init__()
        outer = QVBoxLayout(self)
        outer.setContentsMargins(28, 22, 28, 22)
        outer.setSpacing(10)
        outer.addWidget(label("Go-live checklist", "PageTitle"))
        outer.addWidget(label("Fawtara readiness beyond master data. Master data rows update from your latest analysis; "
                              "set the others yourself. The steering committee PDF includes this checklist.",
                              "PageSub", wrap=True))
        self.k = {"pct": KpiCard("Done or green"), "red": KpiCard("Red", "#DC2626"), "amber": KpiCard("Amber", "#B45309"),
                  "ns": KpiCard("Not started")}
        outer.addWidget(FlowGrid(self.k.values(), min_w=150, max_cols=4))
        self.table = QTableWidget(0, 6)
        self.table.setHorizontalHeaderLabels(["Area", "Item", "Owner", "Status", "Due", "Note"])
        self.table.verticalHeader().setVisible(False)
        self.table.horizontalHeader().setStretchLastSection(True)
        self.table.setWordWrap(True)
        self.table.setMinimumHeight(480)
        outer.addWidget(self.table, 1)
        row = QHBoxLayout()
        add = QPushButton("Add item")
        add.clicked.connect(self.add_item)
        sv = QPushButton("Save")
        sv.setObjectName("Primary")
        sv.clicked.connect(self.save)
        ex = QPushButton("Export to Excel")
        ex.clicked.connect(self.export)
        for b in (add, sv, ex):
            row.addWidget(b)
        row.addStretch(1)
        self.msg = label("", "PageSub")
        row.addWidget(self.msg)
        outer.addLayout(row)
        self.items = []
        self.refresh()

    def refresh(self):
        self.items = tracker.load_golive(out_folder())
        self._fill()

    def _fill(self):
        self.table.blockSignals(True)
        self.table.setRowCount(len(self.items))
        for r, it in enumerate(self.items):
            for c, key in enumerate(["area", "item", "owner"]):
                self.table.setItem(r, c, QTableWidgetItem(it.get(key, "")))
            cb = QComboBox()
            cb.addItems(tracker.RAG)
            cb.setCurrentText(it.get("status", "Not started"))
            cb.currentTextChanged.connect(lambda v, r=r: self._status(r, v))
            self.table.setCellWidget(r, 3, cb)
            self.table.setItem(r, 4, QTableWidgetItem(it.get("due", "")))
            self.table.setItem(r, 5, QTableWidgetItem(it.get("note", "")))
            self._paint(r, it.get("status", ""))
        for c, w in enumerate((110, 420, 140, 120, 100)):
            self.table.setColumnWidth(c, w)
        self.table.resizeRowsToContents()
        self.table.blockSignals(False)
        self._kpis()

    def _paint(self, r, status):
        col = {"Red": "#F4CCCC", "Amber": "#FFF2CC", "Green": "#D9F2E6", "Done": "#D9F2E6"}.get(status)
        for c in (0, 1, 2, 4, 5):
            it = self.table.item(r, c)
            if it is not None:
                it.setBackground(QColor(col) if col else QColor(0, 0, 0, 0))
                if col:
                    it.setForeground(QColor("#0F172A"))

    def _status(self, r, v):
        self.items[r]["status"] = v
        self._paint(r, v)
        self._kpis()

    def _kpis(self):
        sm = tracker.golive_summary(self.items)
        self.k["pct"].v.setText(f"{sm['pct']:.0f}%")
        self.k["red"].set(sm["red"])
        self.k["amber"].set(sm["amber"])
        self.k["ns"].set(sm["not_started"])

    def _collect(self):
        for r, it in enumerate(self.items):
            for c, key in ((0, "area"), (1, "item"), (2, "owner"), (4, "due"), (5, "note")):
                x = self.table.item(r, c)
                it[key] = x.text() if x else ""

    def add_item(self):
        self._collect()
        self.items.append({"area": "Other", "item": "New item", "owner": "", "status": "Not started", "due": "",
                           "note": ""})
        self._fill()

    def save(self):
        self._collect()
        tracker.save_golive(out_folder(), self.items)
        self.msg.setText(f"Saved {datetime.now():%H:%M:%S}")

    def refresh_auto(self, res):
        """Master data rows follow the latest analysis: Green at or above 85% readiness, Amber 60-85, Red below."""
        mt = res.get("master_type", "Customer")
        v = history.readiness(res["records_df"], res["findings_df"])
        status = "Green" if v >= 85 else ("Amber" if v >= 60 else "Red")
        target = {"Customer": "Customer master", "Vendor": "Vendor master", "Own entity": "Own-entity"}[mt]
        self.items = tracker.load_golive(out_folder())
        for it in self.items:
            if it["area"] == "Master data" and it["item"].startswith(target):
                if it.get("status") != "Done":
                    it["status"] = status
                it["note"] = f"Readiness {v:.1f}% on {datetime.now():%d %b %Y} (auto)"
        tracker.save_golive(out_folder(), self.items)
        self._fill()

    def export(self):
        self._collect()
        out = out_folder() / f"Daqeeq_GoLive_Checklist_{datetime.now():%Y%m%d_%H%M%S}.xlsx"
        df = pd.DataFrame(self.items)[["area", "item", "owner", "status", "due", "note"]]
        df.columns = ["Area", "Item", "Owner", "Status", "Due", "Note"]
        wb = Workbook()
        s = wb.active
        s.title = "Summary"
        d = wb.create_sheet("Checklist")
        write_df(d, df)
        print_setup(d, landscape=True)
        sheet_link(d.cell(row=1, column=8), "Summary", text="Back to Summary")
        n = len(df) + 1
        s["A1"] = "Fawtara go-live checklist"
        s["A1"].font = Font(size=14, bold=True, color="1F3864")
        s["A4"], s["B4"] = "Status", "Items"
        style_header(s, 4, 2)
        for k, st in enumerate(tracker.RAG, 5):
            s.cell(row=k, column=1, value=st)
            s.cell(row=k, column=2, value=f'=COUNTIF(Checklist!$D$2:$D${n},"{st}")')
        s.cell(row=11, column=1, value="Done or green (%)")
        s.cell(row=11, column=2, value=f"=IF(COUNTA(Checklist!$A$2:$A${n})=0,0,(B8+B9)/COUNTA(Checklist!$A$2:$A${n}))")
        s.cell(row=11, column=2).number_format = "0%"
        sheet_link(s.cell(row=13, column=1), "Checklist", text="Open the checklist")
        s.column_dimensions["A"].width = 26
        print_setup(s, landscape=False, title_rows="1:2")
        wb.save(out)
        open_path(out)


def _short_xpath(xp):
    """'/*:Invoice[...]/*:AccountingCustomerParty[...]/*:PostalAddress[1]' -> '.../AccountingCustomerParty/PostalAddress'"""
    import re as _re
    parts = [_re.sub(r"\[.*?\]", "", p).split(":")[-1] for p in str(xp).split("/") if p]
    parts = [p for p in parts if p]
    return ("\u2026/" + "/".join(parts[-2:])) if len(parts) > 2 else "/".join(parts)


# --------------------------------------------------------------------------- guided tour
TOUR = [
    ("Analyse", "Welcome to Daqeeq (\u062f\u0642\u064a\u0642)",
     "Daqeeq takes your master data from legacy to Fawtara-ready in six steps: Detect, Analyse, Qualify, "
     "Eliminate, Ensure and Quantify. This tour takes about a minute. Everything runs offline on this PC."),
    ("Analyse", "1. Analyse a master",
     "Drop a customer, vendor or own-entity master exported from SAP or any other ERP. If the column names are not "
     "recognised, you match them once and Daqeeq remembers."),
    ("Dashboard", "2. Dashboard", "Readiness score, days to go-live and effort. The steering committee PDF holds counts only."),
    ("Findings", "3. Findings", "Every finding with its error code, the official PINT OM rule, the fix and the owner. "
                                "Double-click a code to open it in the error catalogue."),
    ("Duplicates", "4. Duplicates", "One party under 4 or 5 codes? Review each cluster, load balances so the code with "
                                    "the balance survives, and export a merge plan."),
    ("Auto-Fix", "5. Auto-Fix", "Approve safe corrections and export an ERP update file or a corrected master."),
    ("Action Tracker", "6. Action Tracker", "Findings become tasks for each owner team, with due dates. Items close "
                                            "by themselves when the next analysis no longer finds them."),
    ("VAT Check", "7. VAT Check", "Check VAT numbers on the OTA's official lookup page inside the app."),
    ("Cross-check", "8. Cross-check", "Parties that are both customer and supplier, conflicting VAT numbers and "
                                      "missing intercompany codes."),
    ("E-invoice XML", "9. E-invoice XML", "Validate test invoices from your ERP against the official OTA rules."),
    ("New Party Check", "10. New Party Check", "Check a new customer or supplier before it is created, against your "
                                               "last analysed master. Stops duplicates and IBAN fraud at the gate."),
    ("Progress", "11. Progress", "Compare runs: resolved, new and remaining findings, and the readiness trend."),
    ("Go-live Checklist", "12. Go-live Checklist", "Everything else Fawtara needs beyond master data, with "
                                                   "Red / Amber / Green status for the steering committee."),
    ("Settings", "13. Settings", "Thresholds, owner teams, saved column mappings, theme and this tour."),
    ("Analyse", "Ready when you are", "Choose your own master file to start. Use a masked or test extract first if "
                                      "you are trying Daqeeq for the first time."),
]


class TourOverlay(QFrame):
    sample = Signal()

    def __init__(self, win):
        super().__init__(win)
        self.win, self.i = win, 0
        self.setObjectName("Tour")
        self.setFixedWidth(420)
        lay = QVBoxLayout(self)
        lay.setContentsMargins(20, 16, 20, 14)
        self.step = label("", "TourStep")
        self.title = label("", "Section")
        self.text = label("", wrap=True)
        self.chk = QCheckBox("Show this tour at startup")
        self.chk.setChecked(bool(SETTINGS.get("tour", True)))
        self.chk.toggled.connect(self._remember)
        btns = QHBoxLayout()
        self.skip = QPushButton("Skip")
        self.back = QPushButton("Back")
        self.next = QPushButton("Next")
        self.next.setObjectName("Primary")
        self.try_btn = QPushButton("Choose my file")
        self.try_btn.setObjectName("Primary")
        self.skip.clicked.connect(self.finish)
        self.back.clicked.connect(lambda: self.show_step(self.i - 1))
        self.next.clicked.connect(self._next)
        self.try_btn.clicked.connect(self._try)
        btns.addWidget(self.skip)
        btns.addStretch(1)
        for b in (self.back, self.try_btn, self.next):
            btns.addWidget(b)
        for w in (self.step, self.title, self.text):
            lay.addWidget(w)
        lay.addSpacing(6)
        lay.addWidget(self.chk)
        lay.addLayout(btns)
        self.hide()

    def _remember(self, on):
        SETTINGS["tour"] = bool(on)
        save_settings()
        self.win.settings.tour_chk.setChecked(bool(on))

    def start(self):
        self.chk.setChecked(bool(SETTINGS.get("tour", True)))
        self.show_step(0)
        self.show()
        self.raise_()

    def show_step(self, i):
        self.i = max(0, min(i, len(TOUR) - 1))
        page, title, text = TOUR[self.i]
        self.win.show_page(page)
        for name, b in self.win.nav_buttons.items():
            b.setProperty("tour", "true" if name == page and 0 < self.i < len(TOUR) - 1 else "false")
            b.style().unpolish(b)
            b.style().polish(b)
        self.step.setText(f"STEP {self.i + 1} OF {len(TOUR)}")
        self.title.setText(title)
        self.text.setText(text)
        last = self.i == len(TOUR) - 1
        self.back.setEnabled(self.i > 0)
        self.next.setText("Finish" if last else "Next")
        self.next.setObjectName("" if last else "Primary")
        self.next.style().unpolish(self.next)
        self.next.style().polish(self.next)
        self.try_btn.setVisible(last)
        self.adjustSize()
        self.place()

    def place(self):
        """Bottom-right of the page so the area being explained stays visible; centred for welcome and finish."""
        side = 250
        if 0 < self.i < len(TOUR) - 1:
            x = self.win.width() - self.width() - 28
            y = self.win.height() - self.height() - 28
        else:
            x = side + (self.win.width() - side - self.width()) // 2
            y = (self.win.height() - self.height()) // 2
        self.move(max(side, x), max(10, y))

    def _next(self):
        if self.i >= len(TOUR) - 1:
            self.finish()
        else:
            self.show_step(self.i + 1)

    def _try(self):
        self.finish()
        self.sample.emit()

    def finish(self):
        for b in self.win.nav_buttons.values():
            b.setProperty("tour", "false")
            b.style().unpolish(b)
            b.style().polish(b)
        self.hide()


def fit_to_screen(win):
    """First launch and every launch: the window fits the screen it opens on (any resolution or scaling)."""
    scr = QGuiApplication.screenAt(QGuiApplication.primaryScreen().geometry().center()) or QGuiApplication.primaryScreen()
    avail = scr.availableGeometry()
    win.setMinimumSize(min(960, avail.width() - 40), min(600, avail.height() - 40))
    saved = SETTINGS.get("geometry") or ""
    if saved:
        try:
            x, y, w, h = (int(v) for v in saved.split(","))
            r = QRect(x, y, w, h)
            if any(s.availableGeometry().contains(r.center()) and s.availableGeometry().width() >= w * 0.6
                   for s in QGuiApplication.screens()):
                win.setGeometry(r.intersected(avail) if avail.contains(r.center()) else r)
                return False
        except (ValueError, TypeError):
            pass
    w = min(1440, int(avail.width() * 0.92))
    h = min(900, int(avail.height() * 0.90))
    win.resize(w, h)
    win.move(avail.x() + (avail.width() - w) // 2, avail.y() + (avail.height() - h) // 2)
    return avail.width() < 1280 or avail.height() < 740       # small or highly scaled screen: maximise


def scrolled(page):
    sa = QScrollArea()
    sa.setWidgetResizable(True)
    sa.setFrameShape(QFrame.NoFrame)
    sa.setWidget(page)
    return sa


# --------------------------------------------------------------------------- main window
class MainWindow(QMainWindow):
    def __init__(self):
        super().__init__()
        self.setWindowTitle(f"{APP_NAME}  |  {APP_TAGLINE}")
        if ICON.exists():
            self.setWindowIcon(QIcon(str(ICON)))
        root = QWidget()
        root.setObjectName("Content")
        lay = QHBoxLayout(root)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(0)

        side = QFrame()
        side.setObjectName("Sidebar")
        side.setFixedWidth(244)
        sl = QVBoxLayout(side)
        sl.setContentsMargins(12, 16, 12, 12)
        sl.setSpacing(2)
        brand = QHBoxLayout()
        lg = QLabel()
        if ICON.exists():
            lg.setPixmap(QPixmap(str(ICON)).scaled(40, 40, Qt.KeepAspectRatio, Qt.SmoothTransformation))
        brand.addWidget(lg)
        bt = QVBoxLayout()
        bt.setSpacing(0)
        for txt, obj in (("Daqeeq", "Brand"), ("\u200eMaster Data Control  |  \u062f\u0642\u064a\u0642", "BrandSub")):
            lb = label(txt, obj)
            lb.setLayoutDirection(Qt.LeftToRight)       # Arabic text must not flip the line to right-aligned
            lb.setAlignment(Qt.AlignLeft | Qt.AlignVCenter)
            lb.setMinimumHeight(lb.fontMetrics().height() + 4)
            bt.addWidget(lb)
        brand.addLayout(bt, 1)
        brand.setAlignment(lg, Qt.AlignVCenter)
        sl.addLayout(brand)
        sl.addSpacing(10)
        nav_scroll = QScrollArea()
        nav_scroll.setObjectName("NavScroll")
        nav_scroll.setWidgetResizable(True)
        nav_scroll.setFrameShape(QFrame.NoFrame)
        nav_scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        nav_box = QWidget()
        nav_box.setObjectName("NavBox")
        navl = QVBoxLayout(nav_box)
        navl.setContentsMargins(0, 0, 0, 0)
        navl.setSpacing(1)
        nav_scroll.setWidget(nav_box)

        self.stack = QStackedWidget()
        self.analyse, self.dashboard, self.findings = AnalysePage(), DashboardPage(), FindingsPage()
        self.duplicates, self.autofix, self.vat = DuplicatesPage(), AutoFixPage(), VatCheckPage()
        self.progress, self.settings, self.about = ProgressPage(), SettingsPage(), AboutPage()
        self.cross, self.xml = CrossCheckPage(), EInvoicePage()
        self.newparty, self.actions, self.golive = NewPartyPage(), ActionTrackerPage(), GoLivePage()
        self.pages = {"Analyse": self.analyse, "Dashboard": self.dashboard, "Findings": self.findings,
                      "Duplicates": self.duplicates, "Auto-Fix": self.autofix, "Action Tracker": self.actions,
                      "VAT Check": self.vat, "Cross-check": self.cross, "E-invoice XML": self.xml,
                      "New Party Check": self.newparty, "Progress": self.progress, "Go-live Checklist": self.golive,
                      "Settings": self.settings, "About": self.about}
        sections = {"Analyse": "ANALYSE", "Duplicates": "CLEAN", "VAT Check": "VALIDATE", "Progress": "TRACK",
                    "Settings": "SETUP"}
        new_tabs = {"Action Tracker", "New Party Check", "Go-live Checklist"}
        show_new = int(SETTINGS.get("launches", 0)) < 5
        group = QButtonGroup(self)
        self.nav_buttons = {}
        own_scroll = (self.dashboard, self.settings, self.about, self.vat)
        for i, (name, page) in enumerate(self.pages.items()):
            self.stack.addWidget(page if page in own_scroll else scrolled(page))
            if name in sections:
                h = label(sections[name], "NavSection")
                h.setMinimumHeight(h.fontMetrics().height() + 12)
                navl.addWidget(h)
            b = QPushButton(f"  {name}" + ("   \u2022 new" if show_new and name in new_tabs else ""))
            self.nav_buttons[name] = b
            b.setObjectName("Nav")
            b.setCheckable(True)
            b.setChecked(i == 0)
            b.setSizePolicy(QSizePolicy.Preferred, QSizePolicy.Fixed)
            b.setMinimumHeight(b.fontMetrics().height() + 16)   # never clip letters at 125% / 150% scaling
            group.addButton(b, i)
            navl.addWidget(b)
        navl.addStretch(1)
        sl.addWidget(nav_scroll, 1)
        group.idClicked.connect(self.go)
        self.nav = group
        sl.addWidget(label("Offline analysis", "BrandSub"))
        pd_btn = QPushButton("PDPL-Aligned  \u203a")
        pd_btn.setObjectName("Pdpl")
        pd_btn.setToolTip("Oman Personal Data Protection Law (Royal Decree 6/2022): see how the app protects data")
        pd_btn.clicked.connect(self.show_pdpl)
        sl.addWidget(pd_btn)
        sl.addWidget(label(f"v{__version__}", "BrandSub"))
        lay.addWidget(side)
        lay.addWidget(self.stack, 1)
        self.setCentralWidget(root)
        self.analyse.analysed.connect(self.on_analysed)
        self.autofix.analyse_file.connect(self.run_file)
        self.settings.saved.connect(lambda: self.analyse.out.setText(SETTINGS["out_dir"]))
        self.settings.saved.connect(self.about.refresh)
        self.analyse.out.setText(SETTINGS["out_dir"])
        self.settings.theme_changed.connect(self.apply_theme)
        self.settings.take_tour.connect(lambda: self.tour.start())
        self.tour = TourOverlay(self)
        self.tour.sample.connect(lambda: (self.show_page("Analyse"), self.analyse.browse()))
        self.analyse.before_run = self.confirm_pending
        self.newparty.need_index.connect(lambda: self.show_page("Analyse"))
        self.findings_code_link()
        self.progress.refresh()
        self.maximise = fit_to_screen(self)

    def apply_theme(self):
        QApplication.instance().setStyleSheet(qss())
        colour_title_bar(self, T)
        for w in self.findChildren(QWidget):
            w.update()

    def show_pdpl(self):
        self.show_page("About")
        self.about.show_data_protection()

    def findings_code_link(self):
        """Double-click an error code in Findings to open its catalogue entry on About."""
        v = getattr(self.findings, "view", None)
        if v is None:
            return

        def go(idx):
            m = v.model()
            for c in range(m.columnCount()):
                if str(m.headerData(c, Qt.Horizontal)).lower() == "code":
                    code = m.data(m.index(idx.row(), c))
                    if code in CATALOGUE:
                        self.show_page("About")
                        self.about.show_code(code)
                    return
        v.doubleClicked.connect(go)

    def pending(self):
        d = self.duplicates.pending_count()
        a = self.autofix.pending_count()
        return d, a

    def confirm_pending(self, closing=False):
        d, a = self.pending()
        if not d and not a:
            return True
        parts = []
        if d:
            parts.append(f"{d} duplicate decision(s)")
        if a:
            parts.append(f"{a} approved fix(es)")
        what = " and ".join(parts)
        box = QMessageBox(self)
        box.setWindowTitle(APP_NAME)
        box.setIcon(QMessageBox.Warning)
        box.setText(f"You have {what} that are not exported yet.\n\n"
                    + ("They will be lost if you close now." if closing else
                       "A new analysis clears them."))
        exp = box.addButton("Export and close" if closing else "Export and continue", QMessageBox.AcceptRole)
        go_on = box.addButton("Close without exporting" if closing else "Continue without exporting",
                              QMessageBox.DestructiveRole)
        box.addButton("Cancel", QMessageBox.RejectRole)
        box.exec()
        clicked = box.clickedButton()
        if clicked is exp:
            if d:
                self.duplicates.export()
            if a:
                self.autofix.export_update()
            return True
        return clicked is go_on

    def showEvent(self, e):
        super().showEvent(e)
        colour_title_bar(self, T)

    def resizeEvent(self, e):
        super().resizeEvent(e)
        if self.tour.isVisible():
            self.tour.place()

    def closeEvent(self, e):
        if not getattr(self, "_closing_ok", False) and not self.confirm_pending(closing=True):
            e.ignore()
            return
        if not self.isMaximized():
            g = self.geometry()
            SETTINGS["geometry"] = f"{g.x()},{g.y()},{g.width()},{g.height()}"
            save_settings()
        super().closeEvent(e)

    def go(self, i):
        self.stack.setCurrentIndex(i)
        w = self.stack.widget(i)
        if isinstance(w, QScrollArea) and not isinstance(w.widget(), type(None)):
            w.verticalScrollBar().setValue(0)
        self.nav.button(i).setChecked(True)
        if self.pages[list(self.pages)[i]] is self.progress:
            self.progress.refresh()

    def show_page(self, name):
        self.go(list(self.pages).index(name))

    def run_file(self, path):
        self.show_page("Analyse")
        self.analyse.set_file(path)
        self.analyse.start()

    def on_analysed(self, res):
        try:
            history.save_snapshot(Path(res["output"]).parent, Path(str(res.get("input", "master"))).name,
                                  res["findings_df"], res["records_df"], res.get("master_type", "Customer"))
        except OSError:
            pass
        self.findings.load(res)
        self.dashboard.load(res)
        self.duplicates.load(res)
        self.autofix.load(res)
        self.vat.last_result = res
        self.progress.refresh()
        mt = res.get("master_type", "Customer")
        try:
            refindex.save_index(res["prepared_df"], mt, Path(str(res.get("input", "master"))).name)
        except Exception:  # noqa: BLE001  (reference copy is a convenience; never block the analysis)
            pass
        try:
            tracker.sync_run(Path(res["output"]).parent, mt, res["findings_df"], res["records_df"])
        except Exception:  # noqa: BLE001
            pass
        self.newparty.refresh_index()
        self.actions.refresh()
        self.golive.refresh_auto(res)
        self.show_page("Dashboard")


def main():
    if sys.platform == "win32":
        try:
            import ctypes
            ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID("AG.Daqeeq")
        except Exception:  # noqa: BLE001
            pass
    QGuiApplication.setHighDpiScaleFactorRoundingPolicy(Qt.HighDpiScaleFactorRoundingPolicy.PassThrough)
    app = QApplication(sys.argv)
    app.setApplicationName(APP_NAME)
    migrate_legacy()
    load_settings()
    app.setStyleSheet(qss())
    app.setFont(QFont("Segoe UI", 10))
    if ICON.exists():
        app.setWindowIcon(QIcon(str(ICON)))
    SETTINGS["launches"] = int(SETTINGS.get("launches", 0)) + 1
    save_settings()
    w = MainWindow()
    if w.maximise:
        w.showMaximized()
    else:
        w.show()
    if SETTINGS.get("tour", True) and "--no-tour" not in sys.argv:
        QTimer.singleShot(700, w.tour.start)
    if PATCH.get("failed"):
        QTimer.singleShot(900, lambda: QMessageBox.warning(
            w, APP_NAME, f"The installed patch {PATCH.get('version', '')} could not start, so Daqeeq is running the "
            "version built into the program. You can remove the patch in Settings > Software updates."))
    sys.exit(app.exec())


if __name__ == "__main__":
    main()
