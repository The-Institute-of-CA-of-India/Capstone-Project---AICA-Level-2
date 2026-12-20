"""TradeBooks - Stock Market to Tally & Tax Audit Assistant (PySide6 desktop app).

Run:  python app.py   [--demo]   (or double-click Start_TradeBooks.bat on Windows)
Everything runs offline on this computer; no data leaves the machine.
"""
from __future__ import annotations
import sys, os, math, traceback, subprocess
from pathlib import Path
import pandas as pd
from PySide6.QtCore import Qt, QAbstractTableModel, QModelIndex, QThread, Signal, QSortFilterProxyModel, QTimer, QPointF, QRectF, QSize, QElapsedTimer
from PySide6.QtGui import QFont, QColor, QPainter, QPen, QPainterPath, QBrush, QIcon, QPixmap
from PySide6.QtWidgets import (QApplication, QMainWindow, QWidget, QStackedWidget, QHBoxLayout, QVBoxLayout, QPushButton, QLabel, QFileDialog,
                               QTableView, QFormLayout, QLineEdit, QComboBox, QDoubleSpinBox, QCheckBox, QMessageBox, QGridLayout, QHeaderView,
                               QTextEdit, QProgressBar, QFrame, QButtonGroup, QSizePolicy, QScrollArea, QTabWidget, QTableWidget,
                               QTableWidgetItem, QPlainTextEdit, QAbstractSpinBox, QSpinBox, QInputDialog)
from PySide6.QtGui import QValidator
sys.path.insert(0, str(Path(__file__).resolve().parent))
from tradebooks.readers import load_folder, detect
from tradebooks import engine, reports, nce, pack, fs_excel, tally_live
from tradebooks.reports import fmt_inr, fmt_unit, UNITS
try:
    import qtawesome as qta
except Exception:                      # icons are optional; app works without them
    qta = None

APP = 'TradeBooks'
NAVY, BLUE, TEAL, AMBER, RED, PAGE = '#0C447C', '#185FA5', '#1D9E75', '#BA7517', '#A32D2D', '#F4F6FA'
CREDIT = 'by CA Amit Shah  |  Shah Amit & Associates, Chartered Accountants  |  ICAI AICA Level 2'

def icon(name, color='white'):
    if qta is None: return QIcon()
    try: return qta.icon(name, color=color)
    except Exception: return QIcon()

STYLE = f"""
QMainWindow, QWidget#page {{ background: {PAGE}; }}
QWidget {{ font-family: 'Segoe UI', 'Inter', 'Arial'; font-size: 10pt; color: #1F2937; }}
QFrame#side {{ background: {NAVY}; }}
QPushButton#nav {{ background: transparent; color: #B5D4F4; text-align: left; padding: 9px 12px; border: none; border-radius: 8px; font-size: 10.5pt; }}
QPushButton#nav:hover {{ background: {BLUE}; color: white; }}
QPushButton#nav:checked {{ background: #E6F1FB; color: {NAVY}; font-weight: 600; }}
QPushButton {{ background: {NAVY}; color: white; padding: 7px 14px; border-radius: 6px; border: none; }}
QPushButton:hover {{ background: {BLUE}; }}
QPushButton#ghost {{ background: white; color: {NAVY}; border: 1px solid #C9D1E0; }}
QPushButton#ghost:hover {{ background: #E6F1FB; }}
QFrame#card {{ background: white; border: 1px solid #DDE3EE; border-radius: 10px; }}
QFrame#kpi {{ background: white; border: 1px solid #DDE3EE; border-radius: 10px; }}
QLabel#h1 {{ font-size: 17pt; font-weight: 600; color: {NAVY}; }}
QLabel#sub {{ color: #6B7280; }}
QLabel#kname {{ color: #6B7280; font-size: 9pt; }}
QLabel#kval {{ font-size: 15pt; font-weight: 600; color: {NAVY}; }}
QLabel#sec {{ font-size: 11pt; font-weight: 600; color: {NAVY}; }}
QTableView {{ background: white; border: 1px solid #DDE3EE; border-radius: 6px; gridline-color: #EEF1F6; alternate-background-color: #F8FAFD; }}
QHeaderView::section {{ background: {NAVY}; color: white; padding: 5px; border: none; font-weight: 600; }}
QComboBox, QLineEdit, QDoubleSpinBox {{ background: white; border: 1px solid #C9D1E0; border-radius: 6px; padding: 4px 8px; min-height: 22px; }}
"""

# ------------------------------------------------------------------ mark & splash
def draw_mark(p: QPainter, rect: QRectF, frac=1.0, book='#E6F1FB', line='#5DCAA5', width=3.0):
    """Original TradeBooks mark: open ledger book + rising chart line; frac animates the drawing (0..1)."""
    s = rect.width() / 60.0
    def P(x, y): return QPointF(rect.x() + x * s, rect.y() + y * s)
    paths = []
    a = QPainterPath(P(10, 8)); a.lineTo(P(50, 8)); a.quadTo(P(56, 8), P(56, 14)); a.lineTo(P(56, 46)); a.quadTo(P(56, 52), P(50, 52))
    a.lineTo(P(10, 52)); a.quadTo(P(4, 52), P(4, 46)); a.lineTo(P(4, 14)); a.quadTo(P(4, 8), P(10, 8)); paths.append((a, book, 0.0, 0.45))
    b = QPainterPath(P(30, 8)); b.lineTo(P(30, 52)); paths.append((b, book, 0.35, 0.6))
    c = QPainterPath(P(10, 42))
    for x, y in ((18, 34), (24, 38), (34, 24), (42, 28), (50, 16)): c.lineTo(P(x, y))
    paths.append((c, line, 0.55, 1.0))
    p.setRenderHint(QPainter.Antialiasing)
    for path, col, t0, t1 in paths:
        f = min(max((frac - t0) / (t1 - t0), 0.0), 1.0)
        if f <= 0: continue
        pen = QPen(QColor(col), width * s / 1.2); pen.setCapStyle(Qt.RoundCap); pen.setJoinStyle(Qt.RoundJoin); p.setPen(pen)
        from PySide6.QtGui import QPolygonF
        n = 120; p.setBrush(Qt.NoBrush); p.drawPolyline(QPolygonF([path.pointAtPercent(i / n * f) for i in range(n + 1)]))

SPLASH_FEATURES = [
    'Reads Zerodha Tax P&L, tradebook, funds ledger, holdings and contract notes',
    'Classifies delivery (stock-in-trade), intraday (speculative) and F&O (non-speculative)',
    'Creates Tally masters and vouchers with inventory, ready to import',
    'Reconciles the broker ledger with Tally date-wise, including margins and open F&O',
    'Computes turnover per ICAI Guidance Note and checks s.44AB / s.44AD',
    'Prepares financial statements, notes and Form 3CD working in Excel, Word and PDF',
]

class Splash(QWidget):
    """Opening page: 3.5 s animation, then holds (default 30 s in total) so the
    audience can read it. Click or any key continues at once."""
    done = Signal()
    INTRO = 3500
    def __init__(self, ms=30000):
        super().__init__(None, Qt.FramelessWindowHint | Qt.WindowStaysOnTopHint | Qt.SplashScreen)
        self.setFixedSize(900, 580); self.t = 0; self.ms = max(ms, self.INTRO); self.closed = False
        self.setCursor(Qt.PointingHandCursor); self.setFocusPolicy(Qt.StrongFocus)
        self.clock = QElapsedTimer(); self.clock.start()
        self.timer = QTimer(self); self.timer.timeout.connect(self.tick); self.timer.start(16)
    def tick(self, step=None):
        self.t = self.t + step if step is not None else self.clock.elapsed(); self.update()
        if self.t >= self.ms: self.finish()
    def finish(self):
        if self.closed: return
        self.closed = True; self.timer.stop(); self.done.emit(); self.close()
    def mousePressEvent(self, e):
        if self.t > 800: self.finish()
    def keyPressEvent(self, e):
        if self.t > 800: self.finish()
    def paintEvent(self, e):
        W = self.width(); p = QPainter(self); p.setRenderHint(QPainter.Antialiasing)
        p.fillRect(self.rect(), QColor(NAVY))
        p.setPen(Qt.NoPen); p.setBrush(QColor('#0F4F8C')); p.drawEllipse(QPointF(W - 90, 60), 200, 200); p.drawEllipse(QPointF(70, 560), 160, 160)
        k = min(self.t / self.INTRO, 1.0)
        draw_mark(p, QRectF(W / 2 - 55, 34, 110, 110), min(k / 0.45, 1.0))
        a = min(max((k - 0.38) / 0.25, 0), 1)
        f = QFont('Segoe UI', 30, QFont.DemiBold); f.setLetterSpacing(QFont.AbsoluteSpacing, 14 * (1 - a) + 1); p.setFont(f)
        p.setPen(QColor(255, 255, 255, int(255 * a))); p.drawText(QRectF(0, 150, W, 56), Qt.AlignCenter, 'TradeBooks')
        a2 = min(max((k - 0.55) / 0.2, 0), 1)
        p.setFont(QFont('Segoe UI', 12)); p.setPen(QColor(181, 212, 244, int(255 * a2)))
        p.drawText(QRectF(0, 204, W, 26), Qt.AlignCenter, 'Stock market to Tally  ·  Financial statements  ·  Tax audit')
        # feature panel - lines appear one by one after the intro and stay on screen
        box = QRectF(110, 246, W - 220, 196)
        pa = min(max((self.t - self.INTRO + 300) / 500, 0), 1)
        p.setPen(QPen(QColor(255, 255, 255, int(40 * pa)))); p.setBrush(QColor(255, 255, 255, int(18 * pa))); p.drawRoundedRect(box, 12, 12)
        p.setFont(QFont('Segoe UI', 10, QFont.DemiBold)); p.setPen(QColor(93, 202, 165, int(255 * pa)))
        p.drawText(QRectF(box.x() + 24, box.y() + 12, box.width(), 22), Qt.AlignLeft | Qt.AlignVCenter, 'WHAT THIS TOOL DOES')
        for i, line in enumerate(SPLASH_FEATURES):
            la = min(max((self.t - self.INTRO - i * 700) / 450, 0), 1)
            if la <= 0: continue
            y = box.y() + 42 + i * 24; dx = 12 * (1 - la)
            p.setPen(Qt.NoPen); p.setBrush(QColor(29, 158, 117, int(255 * la))); p.drawEllipse(QPointF(box.x() + 30 + dx, y + 11), 4, 4)
            p.setFont(QFont('Segoe UI', 11)); p.setPen(QColor(255, 255, 255, int(235 * la)))
            p.drawText(QRectF(box.x() + 44 + dx, y, box.width() - 60, 22), Qt.AlignLeft | Qt.AlignVCenter, line)
        # progress over the whole hold period
        bx = W / 2 - 150; prog = min(self.t / self.ms, 1)
        p.setPen(Qt.NoPen); p.setBrush(QColor('#185FA5')); p.drawRoundedRect(QRectF(bx, 462, 300, 5), 2.5, 2.5)
        p.setBrush(QColor(TEAL)); p.drawRoundedRect(QRectF(bx, 462, 300 * prog, 5), 2.5, 2.5)
        p.setFont(QFont('Segoe UI', 9)); p.setPen(QColor(133, 183, 235, int(255 * a2)))
        steps = ['Loading broker readers', 'Preparing accounting engine', 'Connecting Tally exporter']
        left = max(0, int((self.ms - self.t) / 1000 + 0.999))
        msg = steps[min(int(k * 3), 2)] if k < 1 else f'Ready  ·  opening in {left} s  ·  click or press any key to continue'
        p.drawText(QRectF(0, 474, W, 22), Qt.AlignCenter, msg)
        p.setPen(QColor(93, 202, 165, int(255 * a2))); p.drawText(QRectF(0, 512, W, 22), Qt.AlignCenter, 'Offline  ·  client data never leaves this computer')
        p.setPen(QColor(133, 183, 235, int(255 * a2))); p.drawText(QRectF(0, 538, W, 22), Qt.AlignCenter, CREDIT)

class Logo(QWidget):
    def __init__(self, size=34):
        super().__init__(); self.setFixedSize(size, size)
    def paintEvent(self, e):
        p = QPainter(self); draw_mark(p, QRectF(0, 0, self.width(), self.height()))

class FlowStrip(QWidget):
    """Simple picture of the process: broker files -> classify & reconcile -> vouchers -> Tally / statements."""
    def __init__(self):
        super().__init__(); self.setMinimumHeight(86); self.items = [('mdi6.file-excel-outline', 'Zerodha reports', ''), ('mdi6.cog-sync-outline', 'Classify & reconcile', ''),
                                                                    ('mdi6.book-open-page-variant-outline', 'Double-entry vouchers', ''), ('mdi6.database-export-outline', 'Tally XML & statements', '')]
    def set_values(self, vals): self.items = [(i, t, v) for (i, t, _), v in zip(self.items, vals)]; self.update()
    def paintEvent(self, e):
        p = QPainter(self); p.setRenderHint(QPainter.Antialiasing); w = self.width(); n = len(self.items); bw = (w - (n - 1) * 34) / n
        for i, (ic, t, v) in enumerate(self.items):
            x = i * (bw + 34); r = QRectF(x, 4, bw, 76)
            p.setPen(QPen(QColor('#DDE3EE'))); p.setBrush(QColor('white')); p.drawRoundedRect(r, 10, 10)
            p.setPen(Qt.NoPen); p.setBrush(QColor('#E6F1FB')); p.drawEllipse(QPointF(x + 30, 42), 18, 18)
            if qta: icon(ic, NAVY).paint(p, int(x + 18), 30, 24, 24)
            p.setPen(QColor(NAVY)); p.setFont(QFont('Segoe UI', 9, QFont.DemiBold)); p.drawText(QRectF(x + 56, 20, bw - 60, 22), Qt.AlignLeft | Qt.AlignVCenter, t)
            p.setPen(QColor('#6B7280')); p.setFont(QFont('Segoe UI', 9)); p.drawText(QRectF(x + 56, 42, bw - 60, 22), Qt.AlignLeft | Qt.AlignVCenter, v)
            if i < n - 1:
                p.setPen(QPen(QColor(TEAL), 2)); ax = x + bw + 6; p.drawLine(QPointF(ax, 42), QPointF(ax + 22, 42))
                p.drawLine(QPointF(ax + 22, 42), QPointF(ax + 16, 37)); p.drawLine(QPointF(ax + 22, 42), QPointF(ax + 16, 47))

# ------------------------------------------------------------------ table model
class DFModel(QAbstractTableModel):
    def __init__(self, df=None): super().__init__(); self.df = df if df is not None else pd.DataFrame(); self.unit = 'RUPEES'
    def set(self, df): self.beginResetModel(); self.df = df.reset_index(drop=True); self.endResetModel()
    def rowCount(self, p=QModelIndex()): return len(self.df)
    def columnCount(self, p=QModelIndex()): return len(self.df.columns)
    def data(self, idx, role=Qt.DisplayRole):
        v = self.df.iat[idx.row(), idx.column()]
        if role == Qt.DisplayRole:
            if isinstance(v, float): return fmt_inr(v) if abs(v) >= 1 or v == 0 else f'{v:.4f}'
            return '' if v is None else str(v)
        if role == Qt.TextAlignmentRole and isinstance(v, (int, float)) and not isinstance(v, bool): return int(Qt.AlignRight | Qt.AlignVCenter)
        if role == Qt.BackgroundRole and str(self.df.columns[0]) in ('Level', 'Status'):
            s = str(self.df.iat[idx.row(), 0])
            return QColor({'Blocking': '#F8CBAD', 'Review': '#FFF2CC', 'Info': '#E2EFDA', 'PASS': '#E2EFDA', 'REVIEW': '#FFF2CC', 'Warning': '#FFF2CC'}.get(s, '#FFFFFF'))
        if role == Qt.UserRole: return v
        return None
    def headerData(self, s, o, role=Qt.DisplayRole):
        if role == Qt.DisplayRole: return str(self.df.columns[s]) if o == Qt.Horizontal else str(s + 1)
        return None

def table_view():
    v = QTableView(); v.setSortingEnabled(True); v.setAlternatingRowColors(True); v.verticalHeader().setVisible(False)
    v.horizontalHeader().setSectionResizeMode(QHeaderView.Interactive); v.horizontalHeader().setStretchLastSection(True)
    m = DFModel(); proxy = QSortFilterProxyModel(); proxy.setSourceModel(m); proxy.setFilterCaseSensitivity(Qt.CaseInsensitive); proxy.setFilterKeyColumn(-1)
    v.setModel(proxy); v._m = m; v._p = proxy
    return v

def filtered_df(view):
    p, m = view._p, view._m
    rows = [p.mapToSource(p.index(i, 0)).row() for i in range(p.rowCount())]
    return m.df.iloc[rows].reset_index(drop=True)

def card(title=None):
    f = QFrame(); f.setObjectName('card'); lay = QVBoxLayout(f); lay.setContentsMargins(16, 12, 16, 12)
    if title: t = QLabel(title); t.setObjectName('sec'); lay.addWidget(t)
    return f, lay

class Worker(QThread):
    done = Signal(object, object); failed = Signal(str)
    def __init__(self, files, settings): super().__init__(); self.files = files; self.settings = settings
    def run(self):
        try:
            d = load_folder(self.files); r = engine.run(d, self.settings); self.done.emit(d, r)
        except Exception:
            self.failed.emit(traceback.format_exc())

class TallyWorker(QThread):
    line = Signal(str); ok = Signal(object); failed = Signal(str)
    def __init__(self, fn): super().__init__(); self.fn = fn
    def run(self):
        import time as _t
        t0 = _t.time()
        try:
            res = self.fn(self.line.emit); self.line.emit(f'  finished in {_t.time() - t0:.1f} s'); self.ok.emit(res)
        except tally_live.TallyError as e:
            self.failed.emit(str(e))
        except Exception:
            self.failed.emit(traceback.format_exc()[-1500:])

# ------------------------------------------------------------------ main window
STEPS = [('Import reports', 'mdi6.file-upload-outline'), ('Client & tax settings', 'mdi6.tune-variant'), ('Dashboard', 'mdi6.view-dashboard-outline'),
         ('Exceptions for CA', 'mdi6.alert-outline'), ('Workings & books', 'mdi6.book-open-variant'), ('Export: Tally & reports', 'mdi6.export-variant'),
         ('Financial statements', 'mdi6.file-document-outline'), ('Tax audit report', 'mdi6.file-certificate-outline'), ('Tally live', 'mdi6.lan-connect'),
         ('About', 'mdi6.information-outline')]
NSTEP = len(STEPS) - 1
PROFILE_DIR = Path.home() / '.tradebooks'

class INRSpin(QDoubleSpinBox):
    """Amount input in Indian grouping (10,00,000.00), no arrow buttons."""
    def __init__(self, mx=1e13, dec=2, allow_blank=False):
        super().__init__(); self.setRange(-1 if allow_blank else 0, mx); self.setDecimals(dec); self.setButtonSymbols(QAbstractSpinBox.NoButtons)
        self.setAlignment(Qt.AlignRight | Qt.AlignVCenter); self.setMinimumWidth(170)
        if allow_blank: self.setSpecialValueText('Not entered'); self.setValue(-1)
    def textFromValue(self, v): return fmt_inr(v).replace('(', '-').replace(')', '')
    def valueFromText(self, t):
        try: return float(t.replace(',', '').strip() or 0)
        except ValueError: return 0.0
    def validate(self, t, pos):
        x = t.replace(',', '').strip()
        if x in ('', '-', '.') or t == self.specialValueText(): return (QValidator.Intermediate, t, pos)
        try: float(x); return (QValidator.Acceptable, t, pos)
        except ValueError: return (QValidator.Invalid, t, pos)

def tw_table(cols, stretch=0, wrap=False):
    t = QTableWidget(0, len(cols)); t.setHorizontalHeaderLabels(cols); t.verticalHeader().setVisible(False); t.setAlternatingRowColors(True)
    t.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeToContents); t.horizontalHeader().setSectionResizeMode(stretch, QHeaderView.Stretch)
    t.setEditTriggers(QTableWidget.NoEditTriggers); t.setWordWrap(wrap); t.verticalHeader().setDefaultSectionSize(27)
    return t

def tw_fill(t, rows, styles=None, right=()):
    t.setRowCount(0); styles = styles or [None] * len(rows)
    for r_, (row, st) in enumerate(zip(rows, styles)):
        t.insertRow(r_)
        for c, v in enumerate(row):
            it = QTableWidgetItem('' if v is None else str(v))
            if c in right: it.setTextAlignment(Qt.AlignRight | Qt.AlignVCenter)
            if st in ('bold', 'total', 'section', 'sub'):
                f = it.font(); f.setBold(True); it.setFont(f)
            if st == 'total': it.setBackground(QColor('#E6F1FB'))
            if st == 'section': it.setBackground(QColor('#F2F2F2'))
            t.setItem(r_, c, it)
    if t.wordWrap(): t.resizeRowsToContents()
    for c in right:
        if t.horizontalHeader().sectionResizeMode(c) != QHeaderView.Stretch:
            t.horizontalHeader().setSectionResizeMode(c, QHeaderView.Interactive); t.resizeColumnToContents(c); t.setColumnWidth(c, t.columnWidth(c) + 40)

class Main(QMainWindow):
    def __init__(self):
        super().__init__(); self.setWindowTitle('TradeBooks - Stock Market to Tally & Tax Audit Assistant'); self.resize(1440, 880)
        self.files = []; self.d = None; self.r = None; self.done_steps = set()
        root = QWidget(); lay = QHBoxLayout(root); lay.setContentsMargins(0, 0, 0, 0); lay.setSpacing(0)
        lay.addWidget(self.sidebar())
        self.stack = QStackedWidget()
        self.info = nce.AuditInfo.load(PROFILE_DIR / 'ca_profile.json'); self.inputs = nce.Inputs(); self.fs = None; self.comp = None
        for page in (self.page_import(), self.page_settings(), self.page_dash(), self.page_exc(), self.page_work(), self.page_export(),
                     self.page_fs(), self.page_audit(), self.page_tally(), self.page_about()):
            page.setObjectName('page'); self.stack.addWidget(page)
        lay.addWidget(self.stack, 1); self.setCentralWidget(root)
        self.status = self.statusBar(); self.prog = QProgressBar(); self.prog.setMaximumWidth(200); self.prog.setVisible(False)
        self.status.addPermanentWidget(self.prog); self.status.showMessage('Offline mode - no data leaves this computer')
        self.go(0)

    def sidebar(self):
        f = QFrame(); f.setObjectName('side'); f.setFixedWidth(250); v = QVBoxLayout(f); v.setContentsMargins(14, 18, 14, 14); v.setSpacing(4)
        h = QHBoxLayout(); h.addWidget(Logo(38)); t = QLabel("<span style='color:white;font-size:14pt;font-weight:600'>TradeBooks</span><br>"
                                                             "<span style='color:#85B7EB;font-size:8.5pt'>Broker to Tally · Audit</span>"); h.addWidget(t); h.addStretch()
        v.addLayout(h); v.addSpacing(12)
        self.navs = []; grp = QButtonGroup(self); grp.setExclusive(True)
        for i, (name, ic) in enumerate(STEPS):
            b = QPushButton((f'   {name}' if i == len(STEPS) - 1 else f'  {i + 1}   {name}').replace('&', '&&')); b.setObjectName('nav'); b.setCheckable(True)
            if i == 6: v.addSpacing(4); sep = QLabel("<span style='color:#85B7EB;font-size:8pt;letter-spacing:1px'>&nbsp;&nbsp;REPORTS &amp; TALLY</span>"); v.addWidget(sep)
            b.setIcon(icon(ic, '#B5D4F4')); b.setIconSize(QSize(18, 18)); b.clicked.connect(lambda _, k=i: self.go(k)); grp.addButton(b)
            v.addWidget(b); self.navs.append(b)
            if i == len(STEPS) - 2: v.addSpacing(8)
        v.addStretch(1)
        cardw = QFrame(); cardw.setStyleSheet(f'background:{BLUE}; border-radius:10px;'); cv = QVBoxLayout(cardw); cv.setContentsMargins(12, 10, 12, 10)
        self.lbl_client = QLabel("<span style='color:white'>No client loaded</span>"); self.lbl_client.setStyleSheet('background:transparent')
        self.client_prog = QProgressBar(); self.client_prog.setRange(0, NSTEP); self.client_prog.setTextVisible(False); self.client_prog.setFixedHeight(6)
        self.client_prog.setStyleSheet(f'QProgressBar{{background:{NAVY};border:none;border-radius:3px}} QProgressBar::chunk{{background:{TEAL};border-radius:3px}}')
        self.lbl_step = QLabel(f"<span style='color:#B5D4F4;font-size:8.5pt'>Step 1 of {NSTEP}</span>"); self.lbl_step.setStyleSheet('background:transparent')
        cv.addWidget(self.lbl_client); cv.addWidget(self.client_prog); cv.addWidget(self.lbl_step); v.addWidget(cardw); v.addSpacing(6)
        off = QLabel("<span style='color:#85B7EB;font-size:8.5pt'>🔒 Offline · data stays on this PC</span>"); v.addWidget(off)
        return f

    def go(self, k):
        self.stack.setCurrentIndex(k); self.navs[k].setChecked(True)
        if k == 7 and hasattr(self, 't_3cd'): QTimer.singleShot(0, self.t_3cd.resizeRowsToContents)
        for i, b in enumerate(self.navs):
            name, ic = STEPS[i]
            if i in self.done_steps and i != k: b.setIcon(icon('mdi6.check-circle', TEAL))
            else: b.setIcon(icon(ic, NAVY if i == k else '#B5D4F4'))
        if k < NSTEP:
            self.client_prog.setValue(k + 1); self.lbl_step.setText(f"<span style='color:#B5D4F4;font-size:8.5pt'>Step {k + 1} of {NSTEP} · {STEPS[k][0]}</span>")

    def header(self, text, sub=''):
        w = QWidget(); l = QVBoxLayout(w); l.setContentsMargins(0, 0, 0, 6); h = QLabel(text); h.setObjectName('h1'); l.addWidget(h)
        if sub: s = QLabel(sub); s.setObjectName('sub'); s.setWordWrap(True); l.addWidget(s)
        return w

    def page_import(self):
        w = QWidget(); l = QVBoxLayout(w); l.setContentsMargins(28, 22, 28, 22)
        l.addWidget(self.header('Import broker reports', 'Add the Zerodha Console exports: Tax P&L, tradebook, funds ledger, holdings (31 March of this year and, if available, the previous year) '
                                'and contract notes. Files are recognised by content. Originals are never modified.'))
        c, cl = card(); hb = QHBoxLayout()
        for txt, fn, ic in (('Add files', self.add_files, 'mdi6.file-plus-outline'), ('Add folder', self.add_folder, 'mdi6.folder-plus-outline'),
                            ('Load demo 1 (HUF, F&&O loss)', self.load_demo, 'mdi6.play-circle-outline'),
                            ('Load demo 2 (audit above Rs 10 crore)', lambda: self.load_demo('DEMO02'), 'mdi6.play-circle-outline'), ('Clear', self.clear_files, 'mdi6.close')):
            b = QPushButton(txt); b.setIcon(icon(ic, NAVY if txt != 'Add files' else 'white')); b.clicked.connect(fn)
            if txt != 'Add files': b.setObjectName('ghost')
            hb.addWidget(b)
        hb.addStretch(); cl.addLayout(hb)
        self.tv_files = table_view(); cl.addWidget(self.tv_files, 1); l.addWidget(c, 1)
        self.btn_run = QPushButton('  Process files'); self.btn_run.setIcon(icon('mdi6.arrow-right-circle-outline')); self.btn_run.clicked.connect(self.run_engine)
        l.addWidget(self.btn_run, alignment=Qt.AlignRight)
        return w

    def page_settings(self):
        outer = QWidget(); ol = QVBoxLayout(outer); ol.setContentsMargins(0, 0, 0, 0)
        sa = QScrollArea(); sa.setWidgetResizable(True); sa.setFrameShape(QFrame.NoFrame); ol.addWidget(sa)
        w = QWidget(); w.setObjectName('page'); sa.setWidget(w); l = QVBoxLayout(w); l.setContentsMargins(28, 22, 28, 22)
        l.addWidget(self.header('Client & tax settings', 'Delivery trades are BUSINESS (stock-in-trade). Intraday = speculative; F&O = non-speculative. '
                                'Fields marked * drive the s.44AB / s.44AD decision. CA and assessee details flow into the financial statements, Form 3CB / 3CD and the computation.'))
        g1, f1l = card('Entity'); f = QFormLayout(); f1l.addLayout(f)
        self.e_name = QLineEdit(); self.e_name.setPlaceholderText('Client name as per PAN (blank = from the Tax P&L header)')
        self.e_pan = QLineEdit(); self.e_type = QComboBox(); self.e_type.addItems(['HUF', 'Individual', 'Firm', 'LLP'])
        f.addRow('Name of assessee', self.e_name); f.addRow('PAN', self.e_pan); f.addRow('Status', self.e_type)
        g2, f2l = card('Accounting policy'); f2 = QFormLayout(); f2l.addLayout(f2)
        self.e_val = QComboBox(); self.e_val.addItems(['COST - FIFO / broker average cost', 'LCM - lower of cost or market (scrip-wise)'])
        self.e_tm = QComboBox(); self.e_tm.addItems(['TRADEWISE - absolute difference per closed trade', 'SUMMARY - broker scrip-wise summary'])
        self.e_marg = QCheckBox('Post broker margin block / release lines to Tally'); self.e_marg.setChecked(True); self.e_marg.setToolTip('Narration exactly as printed in the broker ledger')
        self.e_bank = QCheckBox('Bank account is part of these books'); self.e_bank.setToolTip('If unticked, money moved between bank and broker is treated as capital introduced / withdrawn')
        f2.addRow('Closing stock valuation', self.e_val); f2.addRow('Intraday / F&&O turnover method', self.e_tm); f2.addRow('Margins', self.e_marg); f2.addRow('Bank', self.e_bank)
        g3, f3l = card('Tax audit inputs (s.44AB / s.44AD)'); f3 = QFormLayout(); f3l.addLayout(f3)
        self.e_cr = INRSpin(100, allow_blank=True); self.e_cp = INRSpin(100, allow_blank=True); self.e_oth = INRSpin(); self.e_inc = INRSpin()
        self.e_bel = INRSpin(); self.e_bel.setValue(300000)
        self.e_hist = QComboBox(); self.e_hist.addItems(['Unknown', 'Never opted', 'Opted in last 5 yrs and opted out'])
        f3.addRow('* Cash receipts (% of total receipts)', self.e_cr); f3.addRow('* Cash payments (% of total payments)', self.e_cp)
        f3.addRow('Other business turnover (Rs)', self.e_oth); f3.addRow('* s.44AD history (last 5 years)', self.e_hist)
        f3.addRow('Other income of assessee (Rs)', self.e_inc); f3.addRow('Basic exemption limit (Rs)', self.e_bel)
        g4, f4l = card('Output and Tally'); f4 = QFormLayout(); f4l.addLayout(f4)
        self.e_co = QLineEdit(); self.e_co.setPlaceholderText('Tally company name (blank = currently open company)')
        lh = QHBoxLayout(); self.e_lh = QLineEdit(); self.e_lh.setPlaceholderText('Firm letterhead .docx (e.g. ShahAmit_Letterhead_v3.docx)')
        bl = QPushButton('Browse'); bl.setObjectName('ghost'); bl.clicked.connect(self.pick_letterhead); lh.addWidget(self.e_lh, 1); lh.addWidget(bl)
        self.e_unit = QComboBox(); self.e_unit.addItems(['RUPEES', 'LAKHS', 'CRORES'])
        f4.addRow('Tally company', self.e_co); f4.addRow('Letterhead for Word', lh); f4.addRow('Amounts in statements', self.e_unit)
        g5, f5l = card('CA / auditor details'); f5 = QFormLayout(); f5l.addLayout(f5)
        self.c_firm, self.c_frn, self.c_partner, self.c_mno, self.c_addr, self.c_contact, self.c_place, self.c_date, self.c_udin = [QLineEdit() for _ in range(9)]
        for lab, wdg in (('Firm name', self.c_firm), ('FRN', self.c_frn), ('Partner / proprietor', self.c_partner), ('Membership No.', self.c_mno),
                         ('Firm address', self.c_addr), ('Phone / e-mail', self.c_contact), ('Place of signing', self.c_place), ('Date of report (dd/mm/yyyy)', self.c_date), ('UDIN', self.c_udin)):
            f5.addRow(lab, wdg)
        g6, f6l = card('Assessee details for Form 3CD and computation'); f6 = QFormLayout(); f6l.addLayout(f6)
        self.a_addr, self.a_father, self.a_dob, self.a_books = QLineEdit(), QLineEdit(), QLineEdit(), QLineEdit()
        self.a_res = QComboBox(); self.a_res.addItems(['Resident', 'Resident but not ordinarily resident', 'Non-resident'])
        self.a_gst = QLineEdit(); self.a_gst.setPlaceholderText('No  (or GSTIN)')
        self.a_prev = QCheckBox('Accounts of the previous year were audited')
        for lab, wdg in (('Address', self.a_addr), ("Father's name", self.a_father), ('Date of birth', self.a_dob), ('Residential status', self.a_res),
                         ('Books kept at (address)', self.a_books), ('GST registration', self.a_gst), ('Previous year', self.a_prev)):
            f6.addRow(lab, wdg)
        grid = QGridLayout(); grid.setSpacing(14)
        for lay_ in (f1l, f2l, f3l, f4l, f5l, f6l): lay_.addStretch(1)
        for i, g in enumerate((g1, g2, g3, g4, g5, g6)): grid.addWidget(g, i // 2, i % 2)
        l.addLayout(grid)
        hb = QHBoxLayout(); hb.addStretch()
        sv = QPushButton('  Save CA details as default'); sv.setObjectName('ghost'); sv.setIcon(icon('mdi6.content-save-outline', NAVY)); sv.clicked.connect(self.save_profile)
        x = QPushButton('  Apply settings and recalculate'); x.setIcon(icon('mdi6.refresh')); x.clicked.connect(self.run_engine)
        hb.addWidget(sv); hb.addWidget(x); l.addLayout(hb); l.addStretch()
        self.info_to_form()
        return outer

    def info_to_form(self):
        i = self.info
        for wdg, v in ((self.c_firm, i.firm_name), (self.c_frn, i.firm_frn), (self.c_partner, i.partner), (self.c_mno, i.membership_no), (self.c_addr, i.firm_address),
                       (self.c_contact, i.firm_contact), (self.c_place, i.place), (self.c_date, i.report_date), (self.c_udin, i.udin), (self.a_addr, i.assessee_address),
                       (self.a_father, i.father_name), (self.a_dob, i.dob), (self.a_books, i.books_address), (self.a_gst, '' if i.gst_registered == 'No' else i.gst_registered)):
            wdg.setText(v or '')
        self.a_res.setCurrentText(i.residential_status); self.a_prev.setChecked(i.prev_year_audited)

    def collect_info(self):
        i = self.info
        i.firm_name, i.firm_frn, i.partner, i.membership_no = self.c_firm.text().strip(), self.c_frn.text().strip(), self.c_partner.text().strip(), self.c_mno.text().strip()
        i.firm_address, i.firm_contact, i.place, i.report_date, i.udin = self.c_addr.text().strip(), self.c_contact.text().strip(), self.c_place.text().strip(), self.c_date.text().strip(), self.c_udin.text().strip()
        i.assessee_address, i.father_name, i.dob, i.books_address = self.a_addr.text().strip(), self.a_father.text().strip(), self.a_dob.text().strip(), self.a_books.text().strip()
        i.residential_status = self.a_res.currentText(); i.prev_year_audited = self.a_prev.isChecked(); i.gst_registered = self.a_gst.text().strip() or 'No'
        return i

    def save_profile(self):
        self.collect_info(); PROFILE_DIR.mkdir(exist_ok=True)
        p = nce.AuditInfo(**{k: getattr(self.info, k) for k in ('firm_name', 'firm_frn', 'partner', 'membership_no', 'firm_address', 'firm_contact', 'place')})
        p.save(PROFILE_DIR / 'ca_profile.json'); self.status.showMessage(f'CA details saved to {PROFILE_DIR / "ca_profile.json"}')

    def pick_letterhead(self):
        fn, _ = QFileDialog.getOpenFileName(self, 'Select firm letterhead (Word)', '', 'Word (*.docx)')
        if fn: self.e_lh.setText(fn)

    def settings(self):
        v = lambda s: None if s.value() < 0 else s.value()
        return engine.Settings(entity_name=self.e_name.text().strip(), pan=self.e_pan.text().strip(), entity_type=self.e_type.currentText(),
                               stock_valuation=self.e_val.currentText().split(' ')[0], fno_turnover_method=self.e_tm.currentText().split(' ')[0],
                               bank_in_books=self.e_bank.isChecked(), post_margins=self.e_marg.isChecked(), cash_receipts_pct=v(self.e_cr), cash_payments_pct=v(self.e_cp),
                               other_business_turnover=max(self.e_oth.value(), 0), presumptive_44ad_history=self.e_hist.currentText(),
                               other_income_total=max(self.e_inc.value(), 0), basic_exemption=max(self.e_bel.value(), 0),
                               tally_company=self.e_co.text().strip(), letterhead_docx=self.e_lh.text().strip(), unit=self.e_unit.currentText())

    def page_dash(self):
        outer = QWidget(); ol = QVBoxLayout(outer); ol.setContentsMargins(0, 0, 0, 0)
        sa = QScrollArea(); sa.setWidgetResizable(True); sa.setFrameShape(QFrame.NoFrame); ol.addWidget(sa)
        w = QWidget(); w.setObjectName('page'); sa.setWidget(w); l = QVBoxLayout(w); l.setContentsMargins(28, 20, 28, 20); l.setSpacing(12)
        top = QHBoxLayout(); hl = QVBoxLayout(); self.lbl_title = QLabel('Dashboard'); self.lbl_title.setObjectName('h1')
        self.lbl_greet = QLabel('Process broker files to see results'); self.lbl_greet.setObjectName('sub'); hl.addWidget(self.lbl_title); hl.addWidget(self.lbl_greet)
        top.addLayout(hl); top.addStretch()
        top.addWidget(QLabel('Show amounts in')); self.cb_unit = QComboBox(); self.cb_unit.addItems(['Rupees', 'Lakhs', 'Crores']); self.cb_unit.currentIndexChanged.connect(self.refresh_dash)
        top.addWidget(self.cb_unit); top.addSpacing(10); top.addWidget(QLabel('Closing stock')); self.cb_val = QComboBox(); self.cb_val.addItems(['At cost', 'Lower of cost or market'])
        self.cb_val.currentIndexChanged.connect(self.dash_valuation_changed); top.addWidget(self.cb_val)
        self.badge = QLabel(''); top.addSpacing(10); top.addWidget(self.badge); l.addLayout(top)
        self.flow = FlowStrip(); l.addWidget(self.flow)
        self.kgrid = QGridLayout(); self.kgrid.setSpacing(10); l.addLayout(self.kgrid)
        self.lbl_audit = QLabel(''); self.lbl_audit.setWordWrap(True); l.addWidget(self.lbl_audit)
        two = QHBoxLayout(); two.setSpacing(12)
        c1, c1l = card('Balance Sheet (summary)'); self.tv_bs = table_view(); self.tv_bs.setMinimumHeight(220); c1l.addWidget(self.tv_bs)
        c2, c2l = card('Statement of Profit & Loss (summary)'); self.tv_pl = table_view(); self.tv_pl.setMinimumHeight(220); c2l.addWidget(self.tv_pl)
        two.addWidget(c1); two.addWidget(c2); l.addLayout(two)
        c3, c3l = card('Control checks'); self.tv_ctrl = table_view(); self.tv_ctrl.setMinimumHeight(300); c3l.addWidget(self.tv_ctrl); l.addWidget(c3)
        return outer

    def page_exc(self):
        w = QWidget(); l = QVBoxLayout(w); l.setContentsMargins(28, 22, 28, 22)
        l.addWidget(self.header('Exceptions for CA review', 'Nothing is forced or plugged. Red = blocking, amber = review, green = information.'))
        h = QHBoxLayout(); self.f_exc = QLineEdit(); self.f_exc.setPlaceholderText('Filter exceptions...'); h.addWidget(self.f_exc, 1)
        self.tv_exc = table_view(); self.f_exc.textChanged.connect(self.tv_exc._p.setFilterFixedString)
        for fmt, ic in (('xlsx', 'mdi6.microsoft-excel'), ('docx', 'mdi6.microsoft-word'), ('pdf', 'mdi6.file-pdf-box')):
            b = QPushButton(f' {fmt.upper()}'); b.setObjectName('ghost'); b.setIcon(icon(ic, NAVY)); b.clicked.connect(lambda _, f=fmt: self.export_view(self.tv_exc, 'Exceptions for CA review', f)); h.addWidget(b)
        l.addLayout(h); l.addWidget(self.tv_exc, 1)
        return w

    def page_work(self):
        w = QWidget(); l = QVBoxLayout(w); l.setContentsMargins(28, 22, 28, 22); l.addWidget(self.header('Workings & books', 'Choose a schedule, filter it, and export exactly what you see.'))
        h = QHBoxLayout(); self.cb_work = QComboBox(); self.cb_work.setMinimumWidth(300); self.cb_work.currentTextChanged.connect(self.show_work)
        self.f_work = QLineEdit(); self.f_work.setPlaceholderText('Filter rows (scrip, date, ledger...)')
        h.addWidget(QLabel('Schedule')); h.addWidget(self.cb_work); h.addWidget(self.f_work, 1)
        for fmt, ic in (('xlsx', 'mdi6.microsoft-excel'), ('docx', 'mdi6.microsoft-word'), ('pdf', 'mdi6.file-pdf-box')):
            b = QPushButton(f' {fmt.upper()}'); b.setObjectName('ghost'); b.setIcon(icon(ic, NAVY)); b.clicked.connect(lambda _, f=fmt: self.export_view(self.tv_work, self.cb_work.currentText(), f)); h.addWidget(b)
        l.addLayout(h); self.tv_work = table_view(); self.f_work.textChanged.connect(self.tv_work._p.setFilterFixedString); l.addWidget(self.tv_work, 1)
        return w

    def page_export(self):
        w = QWidget(); l = QVBoxLayout(w); l.setContentsMargins(28, 22, 28, 22)
        l.addWidget(self.header('Export: Tally XML & reports', '01 Excel workings, 02 financial statements with Notes 1-20 (Word + PDF), 03 PDF client summary, '
                                '04 Tally XML (masters + vouchers, inventory-enabled), 05 tax audit pack - cover, computation, Form 3CB, Form 3CD, Annexures A-E and statements (Word + PDF), '
                                '06 formula-linked Excel workbook. Import the XML into a TEST company first, or use step 9 to post live.'))
        c, cl = card('Output folder'); h = QHBoxLayout(); self.e_out = QLineEdit(str(Path.home() / 'TradeBooks_Output')); b = QPushButton('Browse'); b.setObjectName('ghost'); b.clicked.connect(self.pick_out)
        h.addWidget(self.e_out, 1); h.addWidget(b); cl.addLayout(h)
        h2 = QHBoxLayout(); self.btn_exp = QPushButton('  Export all outputs'); self.btn_exp.setIcon(icon('mdi6.export-variant')); self.btn_exp.clicked.connect(self.export)
        b2 = QPushButton('  Open output folder'); b2.setObjectName('ghost'); b2.setIcon(icon('mdi6.folder-open-outline', NAVY)); b2.clicked.connect(self.open_out)
        h2.addWidget(self.btn_exp); h2.addWidget(b2); h2.addStretch(); cl.addLayout(h2); l.addWidget(c)
        c2, c2l = card('Result'); self.txt_exp = QTextEdit(); self.txt_exp.setReadOnly(True); c2l.addWidget(self.txt_exp); l.addWidget(c2, 1)
        return w

    def page_about(self):
        w = QWidget(); l = QVBoxLayout(w); l.setContentsMargins(28, 22, 28, 22); l.addWidget(self.header('About TradeBooks'))
        c, cl = card(); t = QLabel('ICAI AICA Level 2 capstone by CA Amit Shah (M.No. 401265), Shah Amit & Associates, Chartered Accountants (FRN 021348C), Batch 82, Jaipur.<br><br>'
                   'TradeBooks converts Zerodha Console reports into double-entry books (TallyPrime XML with inventory), reconciles the broker ledger including margin lines and '
                   'open F&O positions, computes intraday / F&O / delivery turnover, gives a s.44AB decision aid, and drafts non-corporate financial statements, notes and a Form 3CD working.<br><br>'
                   '<b>Disclaimer:</b> accounting-automation tool, not investment advice; it gives no recommendation to buy or sell any security and places no orders. '
                   'All outputs are draft working papers subject to independent review by a Chartered Accountant. Never publish confidential client data.')
        t.setWordWrap(True); cl.addWidget(t); l.addWidget(c); l.addStretch(); return w

    # ---------------- step 7: financial statements
    def page_fs(self):
        w = QWidget(); l = QVBoxLayout(w); l.setContentsMargins(28, 20, 28, 20); l.setSpacing(10)
        top = QHBoxLayout(); hl = QVBoxLayout(); t = QLabel('Financial statements'); t.setObjectName('h1'); hl.addWidget(t)
        self.lbl_fs_src = QLabel('Process broker files first. Format: ICAI Guidance Note for non-corporate entities; notes numbered 1 to 20.'); self.lbl_fs_src.setObjectName('sub'); self.lbl_fs_src.setWordWrap(True)
        hl.addWidget(self.lbl_fs_src); top.addLayout(hl, 1)
        top.addWidget(QLabel('Show amounts in')); self.cb_fs_unit = QComboBox(); self.cb_fs_unit.addItems(['RUPEES', 'LAKHS', 'CRORES']); self.cb_fs_unit.currentIndexChanged.connect(self.show_fs)
        top.addWidget(self.cb_fs_unit); l.addLayout(top)
        tb = QHBoxLayout()
        for txt, fn, ic, ghost in (('Create input template', self.make_template, 'mdi6.file-excel-outline', True),
                                   ('Load trial balance / inputs', self.load_template, 'mdi6.file-import-outline', True),
                                   ('Broker books only', self.clear_template, 'mdi6.backup-restore', True),
                                   ('Word', lambda: self.export_fs('docx'), 'mdi6.file-word-outline', False), ('PDF', lambda: self.export_fs('pdf'), 'mdi6.file-pdf-box', False),
                                   ('Excel (formulas)', lambda: self.export_fs('xlsx'), 'mdi6.microsoft-excel', False)):
            b = QPushButton('  ' + txt); b.setIcon(icon(ic, NAVY if ghost else 'white')); b.clicked.connect(fn)
            if ghost: b.setObjectName('ghost')
            tb.addWidget(b)
            if txt == 'Broker books only':
                tb.addSpacing(12); tb.addWidget(QLabel('Note numbers')); self.cb_nmode = QComboBox(); self.cb_nmode.addItems(['Auto - only lines with figures', 'Reference format (3, 4, 4A, 5 ...)'])
                self.cb_nmode.currentIndexChanged.connect(self.note_mode_changed); tb.addWidget(self.cb_nmode)
                rb = QPushButton('  Renumber'); rb.setObjectName('ghost'); rb.setIcon(icon('mdi6.format-list-numbered', NAVY)); rb.setToolTip('Clear typed note numbers and number again automatically')
                rb.clicked.connect(self.renumber); tb.addWidget(rb); tb.addStretch()
        l.addLayout(tb)
        self.lbl_fs_warn = QLabel(''); self.lbl_fs_warn.setWordWrap(True); self.lbl_fs_warn.setVisible(False); l.addWidget(self.lbl_fs_warn)
        self.fs_tabs = QTabWidget()
        self.t_bs = tw_table(['Particulars', 'Note No.', 'Amount']); self.t_pl = tw_table(['Particulars', 'Note No.', 'Amount'])
        for t_ in (self.t_bs, self.t_pl):
            t_.cellDoubleClicked.connect(lambda r_, c_, tt=t_: self.open_note(tt.item(r_, 0).data(Qt.UserRole) if (c_ != 1 and tt.item(r_, 0)) else ''))
            t_.itemChanged.connect(self.note_edited)
        nw = QWidget(); nl = QVBoxLayout(nw); hn = QHBoxLayout(); hn.addWidget(QLabel('Note')); self.cb_note = QComboBox(); self.cb_note.setMinimumWidth(380)
        self.cb_note.currentIndexChanged.connect(self.show_note); hn.addWidget(self.cb_note); hn.addStretch(); nl.addLayout(hn)
        self.t_note = tw_table(['Particulars', 'Amount']); nl.addWidget(self.t_note)
        self.t_cap = tw_table(['Particulars', 'Amount', 'Particulars', 'Amount'], 0); self.t_cap.horizontalHeader().setSectionResizeMode(2, QHeaderView.Stretch)
        pw = QWidget(); pl_ = QVBoxLayout(pw)
        pl_.addWidget(QLabel('<b>Note 1 - Brief about the entity</b>')); self.ed_brief = QPlainTextEdit(); self.ed_brief.setMaximumHeight(70); pl_.addWidget(self.ed_brief)
        pl_.addWidget(QLabel('<b>Note 2A - Significant accounting policies</b> (one paragraph per policy, separated by a blank line)'))
        self.ed_pol = QPlainTextEdit(); pl_.addWidget(self.ed_pol, 1)
        pl_.addWidget(QLabel('<b>Note 2B - Notes to accounts</b>')); self.ed_notes = QPlainTextEdit(); pl_.addWidget(self.ed_notes, 1)
        hp = QHBoxLayout(); hp.addStretch()
        b1 = QPushButton('  Reset to standard text'); b1.setObjectName('ghost'); b1.clicked.connect(self.reset_policies)
        b2 = QPushButton('  Apply and save policies'); b2.setIcon(icon('mdi6.content-save-outline')); b2.clicked.connect(self.save_policies)
        hp.addWidget(b1); hp.addWidget(b2); pl_.addLayout(hp)
        self.fs_tabs.addTab(self.t_bs, icon('mdi6.scale-balance', NAVY), 'Balance Sheet'); self.fs_tabs.addTab(self.t_pl, icon('mdi6.chart-line', NAVY), 'Profit && Loss')
        self.fs_tabs.addTab(nw, icon('mdi6.format-list-numbered', NAVY), 'Notes'); self.fs_tabs.addTab(self.t_cap, icon('mdi6.account-cash-outline', NAVY), "Owners' capital account")
        self.fs_tabs.addTab(pw, icon('mdi6.text-box-edit-outline', NAVY), 'Policies && notes (editable)')
        l.addWidget(self.fs_tabs, 1)
        return w

    def unit_fs(self): return self.cb_fs_unit.currentText()

    def rebuild_fs(self):
        if self.r is None: return
        self.collect_info()
        try:
            self.fs = nce.build_fs(self.r, self.d, self.inputs); self.comp = nce.computation(self.r, self.d, self.fs, self.info, self.inputs)
        except Exception:
            QMessageBox.critical(self, APP, 'Statements could not be built:\n\n' + traceback.format_exc()[-1500:]); return
        self.show_fs(); self.show_audit()

    def show_fs(self):
        fs = self.fs
        if fs is None: return
        unit = self.unit_fs(); U = lambda v: pack.U(v, unit); end = nce.nice_date(self.d.fy_end)
        self.lbl_fs_src.setText(f'<b>Source:</b> {fs.source}.  Net profit Rs {fmt_inr(fs.profit)}.  Double-click a line to open its note; double-click a note number to change it.  Amounts {pack.unit_word(unit)}.')
        ok = abs(fs.total_assets - fs.total_liabilities) < 0.5
        nm = nce.note_map(fs, self.info); self.nm = nm; dup = nce.duplicate_numbers(nm)
        msgs = [w for w in fs.warnings if not (ok and w.startswith('Balance Sheet does not agree'))] + [f'Note number {x} is used twice - change it in the Note No. column.' for x in dup]
        if not ok and not any(w.startswith('Balance Sheet does not agree') for w in msgs): msgs.insert(0, f'Balance Sheet does not agree - difference Rs {fmt_inr(fs.total_assets - fs.total_liabilities)}')
        info = fs.info_msgs
        self.lbl_fs_warn.setVisible(bool(msgs or info))
        self.lbl_fs_warn.setText('<br>'.join(['• ' + m for m in msgs] + [f"<span style='color:#185FA5'>ℹ {m}</span>" for m in info]))
        bad = (not ok) or bool(dup)
        self.lbl_fs_warn.setStyleSheet(f"background:{'#FCEBEB' if bad else ('#FFF2CC' if msgs else '#E6F1FB')}; color:{RED if bad else '#854F0B'}; border-radius:8px; padding:8px; font-size:9pt")
        self.cb_nmode.blockSignals(True); self.cb_nmode.setCurrentIndex(0 if self.info.note_mode != 'FIXED' else 1); self.cb_nmode.blockSignals(False)
        self.t_bs.setHorizontalHeaderLabels(['Particulars', 'Note No.', f'As at {end}'])
        tw_fill(self.t_bs, [[lab, nm.get(n, '') if (a is not None and abs(a) > 0.004) else '', U(a) if a is not None else ''] for lab, n, a, st in fs.bs],
                [{'section': 'section', 'sub': 'sub', 'total': 'total'}.get(st) for *_, st in fs.bs], right=(2,))
        self.note_cells(self.t_bs, [n for _, n, a, _ in fs.bs], [a for *_, a, _ in fs.bs])
        self.t_pl.setHorizontalHeaderLabels(['Particulars', 'Note No.', f'Year ended {end}'])
        tw_fill(self.t_pl, [[lab, nm.get(n, '') if (a is not None and abs(a) > 0.004) else '', U(a) if a is not None else ''] for lab, n, a, st in fs.pl],
                [{'sub': 'sub', 'total': 'total', 'subtotal': 'bold'}.get(st) for *_, st in fs.pl], right=(2,))
        self.note_cells(self.t_pl, [n for _, n, a, _ in fs.pl], [a for *_, a, _ in fs.pl])
        cur = self.cb_note.currentData(); self.cb_note.blockSignals(True); self.cb_note.clear()
        codes = [c for c in nm if c not in ('1', '2', '3', '8(a)')]
        def key(c):
            v = nm[c]; m_ = __import__('re').match(r'(\d+)(.*)', v)
            return (int(m_.group(1)), m_.group(2)) if m_ else (999, v)
        for code in sorted(codes, key=key):
            if code == '20' or fs.notes.get(code): self.cb_note.addItem(f'Note {nm[code]}  {nce.NOTE_TITLES[code]}', code)
        i = self.cb_note.findData(cur); self.cb_note.setCurrentIndex(max(i, 0)); self.cb_note.blockSignals(False); self.show_note()
        to = [(f'To {l}', a) for l, a, sd in fs.capital if sd == 'To']; by = [(f'By {l}', a) for l, a, sd in fs.capital if sd == 'By']
        (to if fs.capital_close >= 0 else by).append(('To Balance carried forward' if fs.capital_close >= 0 else 'By Balance carried forward (debit)', abs(fs.capital_close)))
        n = max(len(to), len(by)); rows = []
        for k in range(n):
            a_ = to[k] if k < len(to) else ('', None); b_ = by[k] if k < len(by) else ('', None)
            rows.append([a_[0], U(a_[1]) if a_[1] is not None else '', b_[0], U(b_[1]) if b_[1] is not None else ''])
        rows.append(['Total', U(sum(a for _, a in to)), 'Total', U(sum(a for _, a in by))])
        tw_fill(self.t_cap, rows, [None] * (len(rows) - 1) + ['total'], right=(1, 3))
        pa, nb = nce.policies(self.r, self.d, fs, self.info)
        self.ed_brief.setPlainText(self.info.brief or nce.default_brief(self.r, self.d, fs, self.info))
        self.ed_pol.setPlainText('\n\n'.join(pa)); self.ed_notes.setPlainText('\n\n'.join(nb))
        self.done_steps.add(6)

    def show_note(self):
        fs = self.fs; code = self.cb_note.currentData()
        if fs is None or code is None: return
        U = lambda v: pack.U(v, self.unit_fs())
        if code == '20':
            t = self.r.turnover
            rows = [['Delivery sales (stock-in-trade)', U(t.get('Delivery sales (stock-in-trade) - sale value', 0))], ['Intraday turnover (ICAI Guidance Note)', U(t.get('Intraday turnover used', 0))],
                    ['F&O turnover (ICAI Guidance Note)', U(t.get('F&O turnover used', 0))], ['Aggregate turnover for s.44AB', U(t.get('Aggregate business turnover for s.44AB', 0))]]
            tw_fill(self.t_note, rows, [None, None, None, 'total'], right=(1,)); return
        lines = fs.notes.get(code, [])
        if code == '15': tw_fill(self.t_note, [[l, U(a)] for l, a in lines], [None, None, 'total'], right=(1,)); return
        nm = getattr(self, 'nm', {}) or nce.note_map(fs, self.info)
        rows = [[nce.line_label(l, nm), U(a)] for l, a in lines] + [['Total', U(fs.totals.get(code, 0))]]
        if code == '8':
            sw = nce.scripwise_stock(self.r)
            rows += [['', ''], [f"Scrip-wise (Note {nm.get('8(a)', '8(a)')}): scrip | quantity | cost | market value", '']] + \
                    [[f'{x.Scrip}  |  {x.Quantity:,.0f}  |  {U(x.Cost)}  |  {U(x["Market value"])}', U(x['Carrying value'])] for _, x in sw.iterrows()]
        tw_fill(self.t_note, rows, [None] * len(lines) + ['total'] + [None] * (len(rows) - len(lines) - 1), right=(1,))

    def note_cells(self, t, codes, amts):
        """Note No. column is editable; the internal note code is kept with the cell."""
        t.blockSignals(True)
        for i, (c, a) in enumerate(zip(codes, amts)):
            for j in range(t.columnCount()):
                it = t.item(i, j)
                if it is None: continue
                it.setData(Qt.UserRole, c)
                editable = j == 1 and c and a is not None and abs(a) > 0.004
                it.setFlags((it.flags() | Qt.ItemIsEditable) if editable else (it.flags() & ~Qt.ItemIsEditable))
                if editable:
                    it.setToolTip('Double-click to type your own note number'); it.setTextAlignment(Qt.AlignCenter)
                    if c in self.info.note_overrides: it.setBackground(QColor('#FFF2CC'))
        t.setEditTriggers(QTableWidget.DoubleClicked | QTableWidget.EditKeyPressed); t.blockSignals(False)

    def note_edited(self, item):
        if item.column() != 1: return
        code = item.data(Qt.UserRole); v = item.text().strip()
        if not code: return
        if v and v != getattr(self, 'nm', {}).get(code): self.info.note_overrides[code] = v
        elif not v: self.info.note_overrides.pop(code, None)
        QTimer.singleShot(0, self.notes_changed)

    def notes_changed(self):
        self.save_client_info(); self.show_fs(); self.show_audit()

    def note_mode_changed(self, i):
        self.info.note_mode = 'FIXED' if i == 1 else 'AUTO'; self.info.note_overrides = {}; self.notes_changed()

    def renumber(self):
        self.info.note_mode = 'AUTO'; self.info.note_overrides = {}; self.notes_changed(); self.status.showMessage('Notes renumbered automatically')

    def open_note(self, code):
        if not code: return
        if code == '3': self.fs_tabs.setCurrentIndex(3); return
        i = self.cb_note.findData(code)
        if i >= 0: self.cb_note.setCurrentIndex(i); self.fs_tabs.setCurrentIndex(2)

    def save_policies(self):
        split = lambda t: [x.strip().replace('\n', ' ') for x in t.split('\n\n') if x.strip()]
        self.info.policies_a = split(self.ed_pol.toPlainText()); self.info.notes_b = split(self.ed_notes.toPlainText()); self.info.brief = self.ed_brief.toPlainText().strip()
        self.save_client_info(); self.status.showMessage('Policies and notes saved for this client')

    def reset_policies(self):
        self.info.policies_a, self.info.notes_b, self.info.brief = [], [], ''; self.show_fs()

    def client_file(self):
        pan = (self.r.settings.pan if self.r else '') or 'default'
        return PROFILE_DIR / f'client_{pan}.json'

    def save_client_info(self):
        PROFILE_DIR.mkdir(exist_ok=True); self.collect_info().save(self.client_file())

    def make_template(self):
        fn, _ = QFileDialog.getSaveFileName(self, 'Create input template', str(Path(self.e_out.text()) / 'TradeBooks_Inputs_Template.xlsx'), 'Excel (*.xlsx)')
        if fn: Path(fn).parent.mkdir(parents=True, exist_ok=True); nce.write_template(fn); self.status.showMessage(f'Template created: {fn}')

    def load_template(self):
        fn, _ = QFileDialog.getOpenFileName(self, 'Load trial balance / inputs', '', 'Excel (*.xlsx)')
        if not fn: return
        try: self.inputs = nce.read_template(fn)
        except Exception: QMessageBox.critical(self, APP, traceback.format_exc()[-1500:]); return
        self.rebuild_fs(); self.status.showMessage(f'Inputs loaded from {Path(fn).name}')

    def clear_template(self):
        self.inputs = nce.Inputs(); self.rebuild_fs()

    def export_fs(self, fmt):
        if self.fs is None: QMessageBox.information(self, APP, 'Process files first.'); return
        self.collect_info(); unit = self.unit_fs(); r, d = self.r, self.d
        default = {'docx': '02_Financial_Statements_and_Notes.docx', 'pdf': '02_Financial_Statements_and_Notes.pdf', 'xlsx': '06_Financial_Statements_and_Audit_Workbook.xlsx'}[fmt]
        fn, _ = QFileDialog.getSaveFileName(self, 'Save financial statements', str(Path(self.e_out.text()) / default), f'*.{fmt}')
        if not fn: return
        Path(fn).parent.mkdir(parents=True, exist_ok=True)
        try:
            if fmt == 'xlsx': fs_excel.build(r, d, self.fs, self.info, self.inputs, fn, unit)
            else:
                B = pack.fs_blocks(r, d, self.fs, self.info, unit)
                (pack.render_docx(B, fn, r, d, self.info, self.e_lh.text().strip()) if fmt == 'docx' else pack.render_pdf(B, fn, r, d, self.info))
        except Exception:
            QMessageBox.critical(self, APP, traceback.format_exc()[-1500:]); return
        self.status.showMessage(f'Saved {fn}')

    # ---------------- step 8: tax audit report
    def page_audit(self):
        w = QWidget(); l = QVBoxLayout(w); l.setContentsMargins(28, 20, 28, 20); l.setSpacing(10)
        l.addWidget(self.header('Tax audit report - Form 3CB / 3CD', 'Cover page, draft computation of income, Form 3CB with observations, Form 3CD clauses 1 to 44, '
                                'Annexures A to E and the financial statements with Notes 1 to 20, in one pack. Edit any 3CD reply by double-clicking it.'))
        tb = QHBoxLayout()
        self.lbl_aud = QLabel(''); self.lbl_aud.setWordWrap(True); tb.addWidget(self.lbl_aud, 1)
        for txt, fmt, ic in (('Complete pack - Word', 'docx', 'mdi6.file-word-outline'), ('PDF', 'pdf', 'mdi6.file-pdf-box'), ('Excel', 'xlsx', 'mdi6.microsoft-excel')):
            b = QPushButton('  ' + txt); b.setIcon(icon(ic)); b.clicked.connect(lambda _, f=fmt: self.export_audit(f)); tb.addWidget(b)
        l.addLayout(tb)
        self.au_tabs = QTabWidget()
        self.t_comp = tw_table(['Particulars', 'Amount (Rs)'])
        cbw = QWidget(); cbl = QVBoxLayout(cbw)
        self.lbl_3cb = QLabel(''); self.lbl_3cb.setWordWrap(True); self.lbl_3cb.setTextInteractionFlags(Qt.TextSelectableByMouse)
        sa = QScrollArea(); sa.setWidgetResizable(True); sa.setWidget(self.lbl_3cb); sa.setMinimumHeight(220); cbl.addWidget(sa, 1)
        cbl.addWidget(QLabel('<b>Observations / qualifications (paragraph 5)</b>'))
        self.ob_chk = {}
        for k, lab in (('clause44', 'Clause 44 - GST-wise expenditure break-up not maintained'), ('opening', 'Opening balances unaudited (previous year not audited)'),
                       ('broker_books', 'Books recorded from broker statements (refer Note 2B)')):
            c = QCheckBox(lab); c.setChecked(True); c.stateChanged.connect(self.update_obs); self.ob_chk[k] = c; cbl.addWidget(c)
        cbl.addWidget(QLabel('Additional observations (one per line)')); self.ed_obs = QPlainTextEdit(); self.ed_obs.setMaximumHeight(80); cbl.addWidget(self.ed_obs)
        bo = QPushButton('  Apply observations'); bo.clicked.connect(self.update_obs); cbl.addWidget(bo, alignment=Qt.AlignRight)
        self.t_3cd = tw_table(['Clause', 'Particulars', 'Reply'], 2, wrap=True); self.t_3cd.horizontalHeader().setSectionResizeMode(1, QHeaderView.Interactive); self.t_3cd.setColumnWidth(1, 380)
        self.t_3cd.setEditTriggers(QTableWidget.DoubleClicked | QTableWidget.EditKeyPressed); self.t_3cd.itemChanged.connect(self.cd_edited)
        anw = QWidget(); anl = QVBoxLayout(anw)
        anl.addWidget(QLabel('<b>Annexure D - clause 40</b>')); self.t_and = tw_table(['Particulars', 'Previous year (Rs)', '%', 'Preceding previous year (Rs)', '%']); self.t_and.setMaximumHeight(190); anl.addWidget(self.t_and)
        anl.addWidget(QLabel('<b>Annexure E - clause 35(a): quantitative details of shares (numbers)</b>'))
        self.t_ane = tw_table(['Scrip', 'ISIN', 'Opening', 'Purchases', 'Sales', 'Closing', 'Short / excess'], 0); anl.addWidget(self.t_ane, 1)
        self.lbl_anbc = QLabel(''); anl.addWidget(self.lbl_anbc)
        self.au_tabs.addTab(self.t_comp, icon('mdi6.calculator-variant-outline', NAVY), 'Computation (draft)')
        self.au_tabs.addTab(cbw, icon('mdi6.file-sign', NAVY), 'Form 3CB'); self.au_tabs.addTab(self.t_3cd, icon('mdi6.format-list-checks', NAVY), 'Form 3CD (1 - 44)')
        self.au_tabs.addTab(anw, icon('mdi6.paperclip', NAVY), 'Annexures A - E')
        self.au_tabs.currentChanged.connect(lambda i: self.t_3cd.resizeRowsToContents() if i == 2 else None)
        l.addWidget(self.au_tabs, 1)
        return w

    def show_audit(self):
        if self.fs is None: return
        r, d, fs, info = self.r, self.d, self.fs, self.info
        c = self.comp
        self.lbl_aud.setText(f"<b>{r.settings.entity_name}</b>  ·  PAN {r.settings.pan}  ·  A.Y. {nce.ay_text(d)}  ·  Clause 8: {nce.clause8_text(r)}<br>"
                             f"Total income Rs {fmt_inr(c['ti'])}  ·  tax liability Rs {fmt_inr(c['tax'])}  ·  TDS Rs {fmt_inr(c['tds'])}  ·  "
                             f"{'payable' if c['balance'] >= 0 else 'refundable'} Rs {fmt_inr(abs(c['balance']))}  ·  CA: {info.firm_name or 'enter in Settings'}")
        tw_fill(self.t_comp, [[lab, '' if a is None else fmt_inr(round(a))] for lab, a, st in c['rows']],
                [{'head': 'sub', 'subtotal': 'bold', 'total': 'total'}.get(st) for *_, st in c['rows']], right=(1,))
        for k, cbx in self.ob_chk.items(): cbx.blockSignals(True); cbx.setChecked(k in info.observations); cbx.blockSignals(False)
        self.ed_obs.setPlainText('\n'.join(info.custom_observations)); self.render_3cb()
        self.t_3cd.blockSignals(True)
        rows = nce.form3cd(r, d, fs, info, self.inputs, c)
        tw_fill(self.t_3cd, [[a, b, x] for a, b, x in rows], ['section' if a in ('Part A', 'Part B') else None for a, *_ in rows])
        for i in range(self.t_3cd.rowCount()):
            for j in (0, 1): it = self.t_3cd.item(i, j); it.setFlags(it.flags() & ~Qt.ItemIsEditable)
            if self.t_3cd.item(i, 0).text() in info.clause_overrides: self.t_3cd.item(i, 2).setBackground(QColor('#FFF2CC'))
        self.t_3cd.resizeRowsToContents(); self.t_3cd.blockSignals(False)
        an = nce.annexures(r, d, fs, info, self.inputs)
        tw_fill(self.t_and, [[lab, fmt_inr(cy), '' if cp is None else f'{cp:.2f}', fmt_inr(py), '' if pp is None else f'{pp:.2f}'] for lab, cy, cp, py, pp in an['D']], right=(1, 2, 3, 4))
        E = an['E']
        tw_fill(self.t_ane, [[x.Scrip, x.ISIN] + [f'{v:,.0f}' for v in list(x)[2:]] for _, x in E.iterrows()], right=(2, 3, 4, 5, 6))
        self.lbl_anbc.setText(f"Annexure A: books maintained (standard list).  Annexure B (31(a)): {len(an['B'])} loan(s).  Annexure C (31(c)): {len(an['C'])} repayment(s).  "
                              f"Load loans in the input template (step 7) to fill B and C.")
        self.done_steps.add(7)

    def render_3cb(self):
        paras, obs = nce.form3cb(self.r, self.d, self.fs, self.info)
        self.lbl_3cb.setText('<br><br>'.join(paras) + '<br><br>' + '<br>'.join(f'<b>{i}.</b> {o}' for i, (_, o) in enumerate(obs, 1)))

    def update_obs(self, *_):
        if self.fs is None: return
        self.info.observations = [k for k, c in self.ob_chk.items() if c.isChecked()]
        self.info.custom_observations = [x.strip() for x in self.ed_obs.toPlainText().split('\n') if x.strip()]
        self.render_3cb()

    def cd_edited(self, item):
        if item.column() != 2: return
        clause = self.t_3cd.item(item.row(), 0).text(); self.info.clause_overrides[clause] = item.text(); item.setBackground(QColor('#FFF2CC'))

    def export_audit(self, fmt):
        if self.fs is None: QMessageBox.information(self, APP, 'Process files first.'); return
        self.collect_info(); self.update_obs(); unit = self.unit_fs(); r, d = self.r, self.d
        default = {'docx': '05_Tax_Audit_Report_3CB_3CD_Pack.docx', 'pdf': '05_Tax_Audit_Report_3CB_3CD_Pack.pdf', 'xlsx': '06_Financial_Statements_and_Audit_Workbook.xlsx'}[fmt]
        fn, _ = QFileDialog.getSaveFileName(self, 'Save tax audit report', str(Path(self.e_out.text()) / default), f'*.{fmt}')
        if not fn: return
        Path(fn).parent.mkdir(parents=True, exist_ok=True)
        try:
            if fmt == 'xlsx': fs_excel.build(r, d, self.fs, self.info, self.inputs, fn, unit)
            else:
                B, _ = pack.audit_blocks(r, d, self.fs, self.info, self.inputs, unit)
                (pack.render_docx(B, fn, r, d, self.info, self.e_lh.text().strip()) if fmt == 'docx' else pack.render_pdf(B, fn, r, d, self.info))
        except Exception:
            QMessageBox.critical(self, APP, traceback.format_exc()[-1500:]); return
        self.save_client_info(); self.status.showMessage(f'Saved {fn}')

    # ---------------- step 9: live Tally
    def page_tally(self):
        w = QWidget(); l = QVBoxLayout(w); l.setContentsMargins(28, 20, 28, 20); l.setSpacing(10)
        l.addWidget(self.header('Tally live connection', 'Connects to TallyPrime on this computer or the office network through its XML server. Existing masters are re-used '
                                '(matched by name; shares also by ISIN alias), only missing masters are created and vouchers already in Tally are skipped. '
                                'Nothing in Tally is altered or deleted; vouchers dated before 1 April 2025 are never posted.'))
        c1, c1l = card('Connection'); g = QGridLayout(); c1l.addLayout(g)
        self.e_host = QLineEdit('localhost'); self.e_port = QSpinBox(); self.e_port.setRange(1, 65535); self.e_port.setValue(9000); self.e_port.setButtonSymbols(QAbstractSpinBox.NoButtons)
        self.e_tout = QSpinBox(); self.e_tout.setRange(10, 900); self.e_tout.setValue(120); self.e_tout.setSuffix(' s'); self.e_tout.setButtonSymbols(QAbstractSpinBox.NoButtons)
        bt = QPushButton('  Test connection'); bt.setIcon(icon('mdi6.lan-connect')); bt.clicked.connect(self.tally_test)
        self.lamp = QLabel('●  not connected'); self.lamp.setStyleSheet('color:#9CA3AF; font-weight:600')
        self.cb_tco = QComboBox(); self.cb_tco.setMinimumWidth(300); self.cb_tco.setPlaceholderText('Test the connection, then choose the company')
        g.addWidget(QLabel('Host'), 0, 0); g.addWidget(self.e_host, 0, 1); g.addWidget(QLabel('Port'), 0, 2); g.addWidget(self.e_port, 0, 3)
        g.addWidget(QLabel('Wait up to'), 0, 4); g.addWidget(self.e_tout, 0, 5); g.addWidget(bt, 0, 6); g.addWidget(self.lamp, 0, 7)
        g.addWidget(QLabel('Company'), 1, 0); g.addWidget(self.cb_tco, 1, 1, 1, 3); g.setColumnStretch(8, 1)
        hlp = QLabel('In TallyPrime: F1 Help > Settings > Connectivity > Client/Server configuration > TallyPrime acts as = Both, Port = 9000. Open the company and '
                     'leave Tally at the Gateway - while a report, voucher screen or message box is open Tally does not answer and the request times out. Take a backup before posting.')
        hlp.setObjectName('sub'); hlp.setWordWrap(True); c1l.addWidget(hlp)
        l.addWidget(c1)
        c2, c2l = card('Actions'); h = QHBoxLayout(); self.tally_btns = []
        for txt, fn, ic in (('Compare masters and vouchers', self.tally_compare, 'mdi6.compare-horizontal'), ('Post missing masters and new vouchers', self.tally_push, 'mdi6.upload-outline'),
                            ('Pull trial balance and refresh statements', self.tally_pull, 'mdi6.download-outline'), ('Diagnose connection', self.tally_diagnose, 'mdi6.stethoscope')):
            b = QPushButton('  ' + txt); b.setIcon(icon(ic)); b.clicked.connect(fn); h.addWidget(b); self.tally_btns.append(b)
            if txt.startswith('Diagnose'): b.setObjectName('ghost'); b.setIcon(icon(ic, NAVY))
        h.addStretch(); c2l.addLayout(h)
        h2 = QHBoxLayout(); self.ck_auto = QCheckBox('Keep statements in step with Tally - pull the trial balance every'); self.sp_auto = QSpinBox(); self.sp_auto.setRange(1, 60)
        self.sp_auto.setValue(2); self.sp_auto.setSuffix(' min'); self.sp_auto.setButtonSymbols(QAbstractSpinBox.NoButtons); self.lbl_auto = QLabel(''); self.lbl_auto.setObjectName('sub')
        self.ck_auto.toggled.connect(self.auto_toggle); h2.addWidget(self.ck_auto); h2.addWidget(self.sp_auto); h2.addWidget(self.lbl_auto); h2.addStretch(); c2l.addLayout(h2)
        self.auto_timer = QTimer(self); self.auto_timer.timeout.connect(lambda: self.tally_pull(auto=True))
        l.addWidget(c2)
        c3, c3l = card('Log'); self.txt_tally = QTextEdit(); self.txt_tally.setReadOnly(True); c3l.addWidget(self.txt_tally); l.addWidget(c3, 1)
        self.tworker = None; self.last_tb = None
        return w

    def tlog(self, m): self.txt_tally.append(m)

    def tclient(self, trace=None):
        return tally_live.TallyClient(self.e_host.text().strip() or 'localhost', self.e_port.value(), self.e_tout.value(), trace)

    def fy_range(self): return self.d.fy_start.replace('-', ''), self.d.fy_end.replace('-', '')

    def tally_run(self, title, fn, on_ok):
        """Run a Tally request in the background so the window stays responsive; every step is written to the log."""
        if self.tworker is not None and self.tworker.isRunning():
            self.tlog('A Tally request is still running - please wait.'); return
        for b in self.tally_btns: b.setEnabled(False)
        self.tlog(f'<b>{title}</b>'); self.status.showMessage(title + ' ...')
        self.tworker = TallyWorker(fn); self.tworker.line.connect(self.tlog)
        def done(res):
            for b in self.tally_btns: b.setEnabled(True)
            self.status.showMessage(title + ' - done'); on_ok(res)
        def fail(msg):
            for b in self.tally_btns: b.setEnabled(True)
            self.tlog(f"<span style='color:{RED}'>{msg}</span>"); self.status.showMessage(title + ' - failed')
            self.lamp.setText('●  no reply'); self.lamp.setStyleSheet(f'color:{RED}; font-weight:600')
        self.tworker.ok.connect(done); self.tworker.failed.connect(fail); self.tworker.start()

    def tally_test(self):
        def job(log):
            c = self.tclient(log); ok, msg = c.ping(); log(f'{c.url}: {msg}')
            return (ok, c.companies() if ok else [])
        def ok(res):
            okk, cos = res
            self.cb_tco.clear(); self.cb_tco.addItems(cos)
            want = self.e_co.text().strip()
            if want and want in cos: self.cb_tco.setCurrentText(want)
            elif len(cos) == 1: self.cb_tco.setCurrentIndex(0)
            else: self.cb_tco.setCurrentIndex(-1)
            self.tlog(f'Companies open: {", ".join(cos) or "none"}' + ('  - choose the company above.' if len(cos) > 1 else ''))
            self.lamp.setText('●  connected' if okk else '●  not reachable'); self.lamp.setStyleSheet(f"color:{TEAL if okk else RED}; font-weight:600")
        self.tally_run('Test connection', job, ok)

    def tally_ready(self):
        if self.r is None: QMessageBox.information(self, APP, 'Process the broker files first (step 1).'); return False
        if not self.cb_tco.currentText(): QMessageBox.information(self, APP, 'Test the connection and choose the company first.'); return False
        return True

    def log_plan(self, p):
        self.tlog(f"Company {p['company']}: ledgers to create {len(p['new_ledgers'])} (already present {p['existing_ledgers']}); stock items to create "
                  f"{len(p['new_stock_items'])} (matched {len(p['matched_stock_items'])}); groups to create {len(p['new_groups'])}; "
                  f"vouchers to post {len(p['vouchers_to_post'])}; already in Tally {p['duplicates_skipped']}; before cut-off {p['old_skipped']}.")
        if not p['opening_with_masters']: self.tlog('Company already has ledgers: opening balances are not re-posted. Check opening differences in Tally.')

    def tally_compare(self):
        if not self.tally_ready(): return
        co, (f, t) = self.cb_tco.currentText(), self.fy_range()
        self.tally_run(f'Compare with {co}', lambda log: tally_live.plan_push(self.tclient(log), co, self.r, f, t, log), self.log_plan)

    def tally_push(self):
        if not self.tally_ready(): return
        co, (f, t) = self.cb_tco.currentText(), self.fy_range()
        def after_plan(p):
            self.log_plan(p)
            if not p['vouchers_to_post'] and not p['new_ledgers'] and not p['new_stock_items']:
                self.tlog('Nothing new to post.'); return
            if QMessageBox.question(self, APP, f"Post to Tally company '{p['company']}'?\n\nMasters to create: {len(p['new_ledgers'])} ledgers, {len(p['new_stock_items'])} stock items, "
                                    f"{len(p['new_groups'])} groups.\nVouchers to post: {len(p['vouchers_to_post'])} (skipping {p['duplicates_skipped']} already present).\n\n"
                                    'Nothing existing will be altered. Take a backup first.') != QMessageBox.Yes: return
            self.tally_run('Posting to Tally', lambda log: tally_live.push(self.tclient(log), self.r, p, log=log),
                           lambda out: (self.tlog(f"Done: vouchers created {out['vouchers']['created']}, errors {out['vouchers']['errors']}"
                                                  + ''.join(f'\n  {m}' for m in out['vouchers']['messages'][:10])), self.done_steps.add(8)))
        self.tally_run(f'Compare with {co}', lambda log: tally_live.plan_push(self.tclient(log), co, self.r, f, t, log), after_plan)

    def tally_pull(self, auto=False):
        if auto and (self.tworker is not None and self.tworker.isRunning()): return
        if not auto and not self.tally_ready(): return
        if auto and (self.r is None or not self.cb_tco.currentText()): return
        co, (f, t) = self.cb_tco.currentText(), self.fy_range()
        def ok(tb):
            ch = tally_live.tb_changes(self.last_tb, tb, limit=0); first = self.last_tb is None; self.last_tb = tb
            self.inputs.tb = tb; self.inputs.tb_source = f'Trial balance pulled live from TallyPrime ({co}) at {pd.Timestamp.now():%d-%m-%Y %H:%M}'
            old = self.fs.profit if self.fs else None; self.rebuild_fs()
            stamp = f'{pd.Timestamp.now():%H:%M:%S}'
            if first or ch or not auto:
                self.tlog(f'{stamp}  Pulled {len(tb)} ledgers. Net profit {fmt_inr(self.fs.profit)}' + (f' (was {fmt_inr(old)})' if old is not None else '') +
                          f'; Balance Sheet difference {fmt_inr(self.fs.total_assets - self.fs.total_liabilities)}. Steps 7 and 8 refreshed.')
                for k, a, b in ch[:15]: self.tlog(f'   changed: {k}  {fmt_inr(a)}  ->  {fmt_inr(b)}')
                if len(ch) > 15: self.tlog(f'   ... and {len(ch) - 15} more ledgers changed')
            self.lbl_auto.setText(f'last pulled {stamp}')
        self.tally_run(('Auto refresh' if auto else 'Pull trial balance') + f' from {co}', lambda log: self.tclient(log).trial_balance(co, f, t), ok)

    def auto_toggle(self, on):
        if on:
            if not self.tally_ready(): self.ck_auto.setChecked(False); return
            self.auto_timer.start(self.sp_auto.value() * 60000); self.tally_pull(auto=True)
        else:
            self.auto_timer.stop(); self.lbl_auto.setText('')

    def tally_diagnose(self):
        co = self.cb_tco.currentText()
        f, t = self.fy_range() if self.d else ('20250401', '20260331')
        folder = Path(self.e_out.text()) / f'Tally_Diagnostics_{pd.Timestamp.now():%Y%m%d_%H%M%S}'
        def ok(rep):
            for a, b, c, d in rep: self.tlog(f'{a:22s} {b:6.1f} s   {c}   {d}')
            self.tlog(f'Raw replies and report saved in {folder}')
        self.tally_run('Diagnose connection', lambda log: self.tclient(log).diagnose(co, f, t, folder), ok)

    # ---------------- actions
    def refresh_files(self):
        rows = []
        for f in self.files:
            try: k = detect(Path(f))
            except Exception as e: k = f'error: {e}'
            rows.append({'File': Path(f).name, 'Detected as': k, 'Folder': str(Path(f).parent)})
        self.tv_files._m.set(pd.DataFrame(rows)); self.tv_files.resizeColumnsToContents()
    def add_files(self):
        fs, _ = QFileDialog.getOpenFileNames(self, 'Select broker reports', '', 'Excel (*.xlsx *.xlsm)')
        self.files += [f for f in fs if f not in self.files]; self.refresh_files()
    def add_folder(self):
        d = QFileDialog.getExistingDirectory(self, 'Select folder with broker reports')
        if d: self.files += [str(p) for p in sorted(Path(d).glob('*.xlsx')) if str(p) not in self.files]; self.refresh_files()
    def load_demo(self, which='DEMO01'):
        """DEMO01: synthetic HUF (sample_data). DEMO02: individual trader, turnover above Rs 10 crore, long- and short-term trades (sample_data/DEMO02)."""
        here = Path(__file__).resolve().parent
        base = next((p for p in (here / 'sample_data', here.parent / '03_Sample_Data') if p.exists()), here)
        d = base / 'DEMO02' if which == 'DEMO02' else base
        self.files = [str(p) for p in sorted(d.glob('*.xlsx'))]; self.refresh_files()
        self.e_name.setText(''); self.e_pan.setText(''); self.e_type.setCurrentText('Individual' if which == 'DEMO02' else 'HUF')
        self.inputs = nce.Inputs()
        inp = base / 'inputs'
        if which != 'DEMO02' and (inp / 'Demo_Inputs.xlsx').exists(): self.inputs = nce.read_template(inp / 'Demo_Inputs.xlsx')
        if (inp / 'ca_profile_demo.json').exists():
            self.info = nce.AuditInfo.load(inp / 'ca_profile_demo.json'); self._info_loaded = 'demo'
            if which == 'DEMO02': self.info.assessee_address = self.info.books_address = ''
            self.info_to_form()
    def clear_files(self): self.files = []; self.refresh_files()

    def run_engine(self, settings=None):
        if not self.files: QMessageBox.information(self, APP, 'Add broker report files first (or load the demo data).'); return
        self.btn_run.setEnabled(False); self.prog.setVisible(True); self.prog.setRange(0, 0); self.status.showMessage('Processing...')
        self.worker = Worker(self.files, settings or self.settings()); self.worker.done.connect(self.on_done); self.worker.failed.connect(self.on_fail); self.worker.start()

    def on_fail(self, tb):
        self.btn_run.setEnabled(True); self.prog.setVisible(False); QMessageBox.critical(self, APP, 'Processing failed:\n\n' + tb[-2000:])

    def dash_valuation_changed(self, i):
        if self.r is None: return
        self.e_val.setCurrentIndex(i); self.run_engine()

    def on_done(self, d, r):
        self.d, self.r = d, r; self.btn_run.setEnabled(True); self.prog.setVisible(False); self.done_steps |= {0, 1}
        self.status.showMessage(f'Processed {len(d.sources)} files: {len(r.vouchers)} vouchers, {len(r.exceptions)} exceptions')
        self.lbl_client.setText(f"<span style='color:white;font-weight:600'>{r.settings.entity_name}</span><br>"
                                f"<span style='color:#B5D4F4;font-size:8.5pt'>FY {d.fy_start[:4]}-{d.fy_end[2:4]} · {d.client_id}</span>")
        self.cb_val.blockSignals(True); self.cb_val.setCurrentIndex(0 if r.settings.stock_valuation == 'COST' else 1); self.cb_val.blockSignals(False)
        self.work = {'Trading account - scrip-wise': r.trading, 'Purchases (tradebook)': r.purchases, 'Sales (Tax P&L exits)': r.sales,
                     'IPO / OFS / bonus additions': r.other_adds, 'Intraday (speculative)': r.intraday, 'F&O (non-speculative)': r.fno,
                     'Journal / day book': r.journal, 'Trial balance': r.tb, 'Broker recon - by settlement date': r.recon_by_date,
                     'Broker recon - ledger categories': r.recon,
                     'Broker recon - summary': pd.DataFrame(list(r.recon_summary.items()), columns=['Item', 'Amount']),
                     'Charges grouping': pd.DataFrame(reports.charge_rows(r), columns=['Item', 'Amount']),
                     'Turnover & 44AB': pd.DataFrame([(k, v) for k, v in r.turnover.items()], columns=['Item', 'Value']),
                     'Tax bridge': pd.DataFrame(r.tax_bridge, columns=['Item', 'Amount']), 'Form 3CD working': reports.form3cd(r, d),
                     'Broker ledger (source)': d.ledger, 'Tradebook (source)': d.tradebook, 'Tax P&L exits (source)': d.exits}
        self.cb_work.clear(); self.cb_work.addItems(list(self.work))
        self.tv_exc._m.set(pd.DataFrame(sorted(r.exceptions, key=lambda e: {'Blocking': 0, 'Review': 1, 'Warning': 2}.get(e[0], 3)), columns=['Level', 'Item', 'Exception / action']))
        self.tv_exc.resizeColumnsToContents(); self.refresh_dash(); self.done_steps.add(2)
        if not self.e_name.text().strip(): self.e_name.setText(r.settings.entity_name)
        if not self.e_pan.text().strip(): self.e_pan.setText(r.settings.pan)
        if r.settings.entity_name.strip().upper() in ('ZERODHA', 'ZERODHA BROKING LTD', 'ZERODHA BROKING LIMITED'):
            QMessageBox.warning(self, APP, 'The entity name is the broker name. Enter the client (assessee) name in step 2.')
        if self.client_file().exists() and getattr(self, '_info_loaded', '') not in (self.client_file().name, 'demo'):
            prof = self.info; self.info = nce.AuditInfo.load(self.client_file()); self._info_loaded = self.client_file().name
            for k in ('firm_name', 'firm_frn', 'partner', 'membership_no', 'firm_address', 'firm_contact', 'place'):
                if not getattr(self.info, k): setattr(self.info, k, getattr(prof, k))
            self.info_to_form()
        self.rebuild_fs(); self.go(2)

    def refresh_dash(self):
        r, d = self.r, self.d
        if r is None: return
        unit = ['RUPEES', 'LAKHS', 'CRORES'][self.cb_unit.currentIndex()]; U = lambda v: fmt_unit(v, unit); suf = {'RUPEES': '₹', 'LAKHS': '₹ lakh', 'CRORES': '₹ crore'}[unit]
        p = r.pnl; to = r.turnover; ok = sum(1 for c in r.controls if c[1]); n = len(r.controls)
        self.lbl_title.setText(f'{r.settings.entity_name}'); self.lbl_greet.setText(f"FY {d.fy_start} to {d.fy_end}  ·  PAN {r.settings.pan}  ·  Client ID {d.client_id}  ·  amounts in {suf}")
        good = ok == n
        self.badge.setText(f"  {'✔' if good else '!'}  {ok} of {n} controls passed  ")
        self.badge.setStyleSheet(f"background:{'#E2EFDA' if good else '#FFF2CC'}; color:{'#3B6D11' if good else '#854F0B'}; border-radius:8px; padding:6px; font-weight:600")
        self.flow.set_values([f'{len(d.sources)} files read', f'{len(d.exits):,} exits · {len(d.ledger):,} ledger lines', f'{len(r.vouchers):,} vouchers', f'{len(r.trading)} stock items'])
        while self.kgrid.count(): self.kgrid.takeAt(0).widget().deleteLater()
        items = [('mdi6.cart-arrow-up', 'Sales of shares', p['Sales of shares (stock-in-trade)'], None), ('mdi6.chart-line', 'Gross profit - delivery', p['Gross profit on delivery trading'], None),
                 ('mdi6.flash-outline', 'Intraday (speculative)', p['Speculative profit/(loss) - intraday'], None), ('mdi6.chart-bell-curve-cumulative', 'F&O (non-speculative)', p['F&O profit/(loss)'], None),
                 ('mdi6.cash-plus', 'Dividend + SLB + other', p['Dividend income'] + p['Other income (SLB fees / broker credits)'], None), ('mdi6.receipt-text-outline', 'Charges & STT', p['Total expenses'], None),
                 ('mdi6.trophy-outline', 'Net profit / (loss)', p['Net profit/(loss)'], True), ('mdi6.scale-balance', 'Turnover u/s 44AB', to['Aggregate business turnover for s.44AB'], None),
                 ('mdi6.package-variant-closed', f"Closing stock ({'cost' if r.settings.stock_valuation == 'COST' else 'LCM'})", p['Closing stock'], None),
                 ('mdi6.bank-outline', 'Broker balance (Zerodha)', d.ledger_closing, None)]
        for i, (ic, k, v, hi) in enumerate(items):
            f = QFrame(); f.setObjectName('kpi'); hl = QHBoxLayout(f); hl.setContentsMargins(12, 10, 12, 10)
            il = QLabel(); il.setPixmap(icon(ic, TEAL if (hi and v >= 0) else (RED if hi else BLUE)).pixmap(26, 26)); il.setFixedWidth(34); hl.addWidget(il)
            vl = QVBoxLayout(); a = QLabel(k); a.setObjectName('kname'); b = QLabel(U(v)); b.setObjectName('kval')
            if v < 0: b.setStyleSheet(f'color:{RED}')
            elif hi: b.setStyleSheet(f'color:#3B6D11')
            vl.addWidget(a); vl.addWidget(b); hl.addLayout(vl); self.kgrid.addWidget(f, i // 5, i % 5)
        dec = r.audit['decision']; col = {'REQUIRED': ('#FCEBEB', RED), 'NOT REQUIRED': ('#E2EFDA', '#3B6D11')}.get(dec, ('#FFF2CC', '#854F0B'))
        self.lbl_audit.setText(f"<b>Tax audit u/s 44AB: {dec}</b><br>" + '<br>'.join(r.audit['reasons']) + f"<br><i>{r.audit['note']}</i>")
        self.lbl_audit.setStyleSheet(f'background:{col[0]}; color:{col[1]}; border-radius:10px; padding:12px; font-size:9.5pt')
        b = r.bs; tl = '_' * 0
        bs = [('Capital account', b['liabilities']['Capital account'])] + [(k, v) for k, v in b['liabilities'].items() if k != 'Capital account' and abs(v) > 0.004] + \
             [('TOTAL EQUITY & LIABILITIES', b['total_liabilities'])] + [(k, v) for k, v in b['assets'].items() if abs(v) > 0.004] + [('TOTAL ASSETS', b['total_assets'])]
        self.tv_bs._m.set(pd.DataFrame([(k, U(v)) for k, v in bs], columns=['Particulars', f'Amount ({suf})']))
        rev, oth, exp = reports.pnl_rows(r)
        pl = rev + oth + [('TOTAL INCOME', sum(v for _, v in rev + oth))] + exp + [('TOTAL EXPENSES', sum(v for _, v in exp)), ('NET PROFIT / (LOSS)', p['Net profit/(loss)'])]
        self.tv_pl._m.set(pd.DataFrame([(k, U(v)) for k, v in pl], columns=['Particulars', f'Amount ({suf})']))
        for tv in (self.tv_bs, self.tv_pl): tv.horizontalHeader().setSectionResizeMode(0, QHeaderView.Stretch); tv.horizontalHeader().setSectionResizeMode(1, QHeaderView.ResizeToContents)
        self.tv_ctrl._m.set(pd.DataFrame([{'Status': 'PASS' if ok_ else 'REVIEW', 'Control': nm, 'Detail': det} for nm, ok_, det in r.controls]))
        self.tv_ctrl.resizeColumnsToContents()

    def show_work(self, name):
        if self.r is None or name not in getattr(self, 'work', {}): return
        self.tv_work._m.set(self.work[name]); self.tv_work.resizeColumnsToContents(); self.done_steps.add(4)

    def export_view(self, view, title, fmt):
        if self.r is None: QMessageBox.information(self, APP, 'Process files first.'); return
        df = filtered_df(view)
        fn, _ = QFileDialog.getSaveFileName(self, f'Export {title}', str(Path(self.e_out.text()) / f"{title.replace('/', '-')}.{fmt}"), f'*.{fmt}')
        if not fn: return
        flt = (self.f_work.text() if view is self.tv_work else self.f_exc.text()) or 'none'
        meta = f"{self.r.settings.entity_name} | PAN {self.r.settings.pan} | FY {self.d.fy_start} to {self.d.fy_end} | filter: {flt} | {len(df)} rows"
        reports.export_table(df, title, meta, fn, fmt); self.status.showMessage(f'Exported {fn}')

    def pick_out(self):
        d = QFileDialog.getExistingDirectory(self, 'Output folder')
        if d: self.e_out.setText(d)
    def open_out(self):
        p = self.e_out.text()
        if not Path(p).exists(): return
        if sys.platform.startswith('win'): os.startfile(p)
        else: subprocess.Popen(['xdg-open' if sys.platform.startswith('linux') else 'open', p])
    def export(self):
        if self.r is None: QMessageBox.information(self, APP, 'Process files first.'); return
        try:
            self.collect_info(); self.update_obs()
            out = reports.export_all(self.r, self.d, self.e_out.text(), self.info, self.inputs, self.unit_fs())
        except Exception:
            QMessageBox.critical(self, APP, traceback.format_exc()[-2000:]); return
        m = out['tally']; self.done_steps.add(5)
        self.txt_exp.setPlainText(f"Exported to {out['folder']}\n\n01_TradeBooks_Workings.xlsx\n02_Financial_Statements_and_Notes.docx / .pdf\n03_Client_Summary.pdf\n04_Tally_XML/\n"
                                  f"05_Tax_Audit_Report_3CB_3CD_Pack.docx / .pdf\n06_Financial_Statements_and_Audit_Workbook.xlsx (formula-linked)\n\n"
                                  f"Net profit Rs {fmt_inr(out['profit'])}; Balance Sheet difference Rs {fmt_inr(out['bs_difference'])}; draft tax payable / (refund) Rs {fmt_inr(out['tax'])}\n\n"
                                  f"Tally: {m['masters']['stock_items']} stock items, {m['masters']['ledgers']} ledgers, {m['vouchers']} vouchers {m['by_type']}\n"
                                  f"Opening stock Rs {fmt_inr(m['masters']['opening_stock'])}; capital opening Rs {fmt_inr(m['masters']['capital_opening'])}\n"
                                  f"Total voucher debits Rs {fmt_inr(m['total_debits'])}\n\nImport steps:\n- " + '\n- '.join(m['import_steps']))
        self.status.showMessage('Export complete')

def main():
    app = QApplication(sys.argv); app.setStyleSheet(STYLE); app.setFont(QFont('Segoe UI', 10))
    w = Main()
    def start():
        w.showMaximized() if '--max' in sys.argv else w.show()
        if '--demo2' in sys.argv: w.load_demo('DEMO02'); w.run_engine()
        elif '--demo' in sys.argv: w.load_demo(); w.run_engine()
    if '--no-splash' in sys.argv:
        start()
    else:
        secs = 30
        for a in sys.argv:
            if a.startswith('--splash-seconds='):
                try: secs = float(a.split('=', 1)[1])
                except ValueError: pass
        s = Splash(int(secs * 1000)); s.done.connect(start); scr = app.primaryScreen().availableGeometry(); s.move(scr.center() - s.rect().center()); s.show(); s.activateWindow(); s.setFocus()
    sys.exit(app.exec())

if __name__ == '__main__':
    main()
