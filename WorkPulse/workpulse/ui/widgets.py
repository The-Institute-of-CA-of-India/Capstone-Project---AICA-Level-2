"""Reusable UI building blocks."""
from __future__ import annotations

import math
from typing import Callable, Iterable

from PySide6.QtCore import QPointF, QRectF, QRunnable, QObject, QThreadPool, Qt, QTimer, Signal
from PySide6.QtGui import QBrush, QColor, QConicalGradient, QFont, QLinearGradient, QPainter, QPainterPath, QPen, QPixmap
from PySide6.QtWidgets import (QAbstractItemView, QFrame, QGridLayout, QHBoxLayout, QHeaderView, QLabel,
                               QScrollArea, QSizePolicy, QTableWidget, QTableWidgetItem, QVBoxLayout, QWidget)

from . import theme


# async helper (keeps the UI responsive during DB work)
class _Signals(QObject):
    done = Signal(object)
    failed = Signal(str)


class _Job(QRunnable):
    def __init__(self, fn: Callable, signals: _Signals):
        super().__init__()
        self.fn, self.signals = fn, signals

    def run(self):
        try:
            self.signals.done.emit(self.fn())
        except Exception as exc:  # surfaced to the UI callback
            import logging
            logging.getLogger("workpulse.ui").exception("background job failed")
            self.signals.failed.emit(str(exc))


_keep: set = set()


def run_async(fn: Callable, on_done: Callable[[object], None], on_error: Callable[[str], None] | None = None):
    sig = _Signals()
    _keep.add(sig)

    def _done(res):
        _keep.discard(sig)
        on_done(res)

    def _fail(msg):
        _keep.discard(sig)
        if on_error:
            on_error(msg)

    sig.done.connect(_done)
    sig.failed.connect(_fail)
    QThreadPool.globalInstance().start(_Job(fn, sig))


# containers
class Card(QFrame):
    def __init__(self, title: str = "", subtitle: str = "", parent=None, flat: bool = False):
        super().__init__(parent)
        self.setObjectName("cardFlat" if flat else "card")
        self.lay = QVBoxLayout(self)
        self.lay.setContentsMargins(18, 16, 18, 16)
        self.lay.setSpacing(10)
        if title:
            head = QHBoxLayout()
            t = QLabel(title)
            t.setObjectName("cardTitle")
            head.addWidget(t)
            head.addStretch()
            self.head = head
            self.lay.addLayout(head)
            if subtitle:
                s = QLabel(subtitle)
                s.setObjectName("muted")
                s.setWordWrap(True)
                self.lay.addWidget(s)

    def add(self, w, stretch: int = 0):
        if isinstance(w, QWidget):
            self.lay.addWidget(w, stretch)
        else:
            self.lay.addLayout(w, stretch)
        return w


class StatCard(QFrame):
    def __init__(self, emoji: str, label: str, accent: str | None = None, parent=None):
        super().__init__(parent)
        self.setObjectName("card")
        self.accent = accent
        lay = QVBoxLayout(self)
        lay.setContentsMargins(16, 14, 16, 14)
        lay.setSpacing(2)
        top = QHBoxLayout()
        self.emoji = QLabel(emoji)
        self.emoji.setStyleSheet("font-size: 20px;")
        top.addWidget(self.emoji)
        top.addStretch()
        self.badge = QLabel("")
        self.badge.setObjectName("muted")
        self.badge.setStyleSheet("font-size: 11px;")
        top.addWidget(self.badge)
        lay.addLayout(top)
        self.value = QLabel("—")
        self.value.setObjectName("statValue")
        lay.addWidget(self.value)
        self.label = QLabel(label)
        self.label.setObjectName("statLabel")
        self.label.setWordWrap(True)
        lay.addWidget(self.label)
        self.setMinimumHeight(108)

    def set(self, value: str, badge: str = "", tooltip: str = ""):
        self.value.setText(value)
        self.badge.setText(badge)
        if tooltip:
            self.setToolTip(tooltip)

    def paintEvent(self, e):
        super().paintEvent(e)
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        c = QColor(self.accent or theme.current()["accent"])
        g = QLinearGradient(0, 0, self.width(), 0)
        g.setColorAt(0, c)
        c2 = QColor(c)
        c2.setAlpha(0)
        g.setColorAt(1, c2)
        p.setPen(Qt.NoPen)
        p.setBrush(g)
        p.drawRoundedRect(QRectF(18, 0, self.width() * 0.5, 3), 1.5, 1.5)


class GradientHero(QFrame):
    """Big gradient banner card."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self.lay = QHBoxLayout(self)
        self.lay.setContentsMargins(26, 22, 26, 22)
        self.lay.setSpacing(20)
        self.setMinimumHeight(150)
        self._phase = 0.0
        self._timer = QTimer(self)
        self._timer.timeout.connect(self._tick)   # runs only while visible (see show/hideEvent)

    def showEvent(self, e):
        self._timer.start(60)
        super().showEvent(e)

    def hideEvent(self, e):
        self._timer.stop()
        super().hideEvent(e)

    def _tick(self):
        self._phase = (self._phase + 0.004) % 1.0
        self.update()

    def paintEvent(self, e):
        t = theme.current()
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        r = QRectF(self.rect()).adjusted(0.5, 0.5, -0.5, -0.5)
        shift = math.sin(self._phase * 2 * math.pi) * 0.25
        g = QLinearGradient(r.topLeft(), r.bottomRight())
        g.setColorAt(0.0, QColor(t["accent"]))
        g.setColorAt(max(0.05, min(0.95, 0.55 + shift)), QColor(t["accent3"]))
        g.setColorAt(1.0, QColor(t["accent2"]))
        path = QPainterPath()
        path.addRoundedRect(r, 24, 24)
        p.fillPath(path, g)
        # glossy blobs
        p.setPen(Qt.NoPen)
        p.setBrush(QColor(255, 255, 255, 28))
        p.drawEllipse(QPointF(r.width() * (0.85 + shift * 0.2), r.height() * 0.1), 110, 110)
        p.setBrush(QColor(255, 255, 255, 16))
        p.drawEllipse(QPointF(r.width() * 0.62, r.height() * 1.1), 90, 90)


class PulseDot(QWidget):
    def __init__(self, parent=None, size: int = 14):
        super().__init__(parent)
        self.setFixedSize(size * 2, size * 2)
        self.color = QColor(theme.current()["good"])
        self._t = 0.0
        self.animate = True
        self._timer = QTimer(self)
        self._timer.timeout.connect(self._step)   # runs only while visible

    def showEvent(self, e):
        self._timer.start(40)
        super().showEvent(e)

    def hideEvent(self, e):
        self._timer.stop()
        super().hideEvent(e)

    def set_color(self, c: str, animate: bool = True):
        self.color = QColor(c)
        self.animate = animate
        self.update()

    def _step(self):
        if self.animate:
            self._t = (self._t + 0.03) % 1.0
            self.update()

    def paintEvent(self, e):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        c = QPointF(self.width() / 2, self.height() / 2)
        base = self.width() / 4
        if self.animate:
            halo = QColor(self.color)
            halo.setAlphaF(0.5 * (1 - self._t))
            p.setPen(Qt.NoPen)
            p.setBrush(halo)
            rr = base + base * 1.0 * self._t
            p.drawEllipse(c, rr, rr)
        p.setBrush(self.color)
        p.setPen(Qt.NoPen)
        p.drawEllipse(c, base, base)


class Avatar(QWidget):
    def __init__(self, size: int = 44, parent=None):
        super().__init__(parent)
        self.setFixedSize(size, size)
        self.text = "?"
        self.pixmap: QPixmap | None = None

    def set(self, text: str, image_path: str | None = None):
        self.text = text
        self.pixmap = None
        if image_path:
            pm = QPixmap(image_path)
            if not pm.isNull():
                self.pixmap = pm
        self.update()

    def paintEvent(self, e):
        t = theme.current()
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        p.setRenderHint(QPainter.SmoothPixmapTransform)
        r = QRectF(2, 2, self.width() - 4, self.height() - 4)
        ring = QConicalGradient(r.center(), 90)
        ring.setColorAt(0, QColor(t["accent"]))
        ring.setColorAt(0.5, QColor(t["accent2"]))
        ring.setColorAt(1, QColor(t["accent"]))
        p.setPen(QPen(QBrush(ring), 2.5))
        p.setBrush(Qt.NoBrush)
        p.drawEllipse(r)
        inner = r.adjusted(4, 4, -4, -4)
        path = QPainterPath()
        path.addEllipse(inner)
        if self.pixmap:
            p.setClipPath(path)
            pm = self.pixmap.scaled(int(inner.width()), int(inner.height()), Qt.KeepAspectRatioByExpanding,
                                    Qt.SmoothTransformation)
            p.drawPixmap(inner.toRect(), pm)
            return
        g = QLinearGradient(inner.topLeft(), inner.bottomRight())
        g.setColorAt(0, QColor(t["accent"]))
        g.setColorAt(1, QColor(t["accent3"]))
        p.fillPath(path, g)
        p.setPen(QColor("white"))
        f = QFont()
        f.setBold(True)
        f.setPixelSize(int(inner.height() * 0.38))
        p.setFont(f)
        p.drawText(inner, Qt.AlignCenter, self.text)


class RingProgress(QWidget):
    def __init__(self, size: int = 120, thickness: int = 12, parent=None):
        super().__init__(parent)
        self.setMinimumSize(size, size)
        self.thickness = thickness
        self.value = 0.0          # 0..1
        self.center_text = ""
        self.sub_text = ""
        self.colors: tuple[str, str] | None = None
        self.on_gradient = False   # white text + translucent track for use on hero banners

    def set(self, value: float, text: str = "", sub: str = "", colors: tuple[str, str] | None = None,
            on_gradient: bool | None = None):
        self.value = max(0.0, min(1.0, value))
        self.center_text, self.sub_text = text, sub
        self.colors = colors
        if on_gradient is not None:
            self.on_gradient = on_gradient
        self.update()

    def paintEvent(self, e):
        t = theme.current()
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        side = min(self.width(), self.height()) - self.thickness - 4
        r = QRectF((self.width() - side) / 2, (self.height() - side) / 2, side, side)
        track = QColor(255, 255, 255, 60) if self.on_gradient else QColor(t["card2"])
        p.setPen(QPen(track, self.thickness, Qt.SolidLine, Qt.RoundCap))
        p.drawArc(r, 0, 360 * 16)
        c1, c2 = self.colors or (t["accent"], t["accent2"])
        g = QConicalGradient(r.center(), 90)
        g.setColorAt(0, QColor(c1))
        g.setColorAt(1, QColor(c2))
        p.setPen(QPen(QBrush(g), self.thickness, Qt.SolidLine, Qt.RoundCap))
        if self.value > 0:
            p.drawArc(r, 90 * 16, int(-self.value * 360 * 16))
        p.setPen(QColor("white") if self.on_gradient else QColor(t["text"]))
        f = QFont()
        f.setBold(True)
        f.setPixelSize(max(12, int(side * 0.22)))
        p.setFont(f)
        tr = QRectF(r.left(), r.top() + side * 0.28, r.width(), side * 0.3)
        p.drawText(tr, Qt.AlignCenter, self.center_text)
        if self.sub_text:
            f.setBold(False)
            f.setPixelSize(max(9, int(side * 0.1)))
            p.setFont(f)
            p.setPen(QColor(255, 255, 255, 215) if self.on_gradient else QColor(t["muted"]))
            p.drawText(QRectF(r.left(), tr.bottom(), r.width(), side * 0.18), Qt.AlignCenter, self.sub_text)


def label(text: str = "", obj: str = "", wrap: bool = False, style: str = "") -> QLabel:
    lab = QLabel(text)
    if obj:
        lab.setObjectName(obj)
    lab.setWordWrap(wrap)
    if style:
        lab.setStyleSheet(style)
    return lab


def chip(text: str, color: str | None = None) -> QLabel:
    c = QLabel(text)
    c.setObjectName("chip")
    if color:
        c.setStyleSheet(f"border-color: {color}; color: {color};")
    return c


def make_table(headers: list[str], stretch_col: int = 0) -> QTableWidget:
    tb = QTableWidget(0, len(headers))
    tb.setHorizontalHeaderLabels(headers)
    tb.verticalHeader().setVisible(False)
    tb.setEditTriggers(QAbstractItemView.NoEditTriggers)
    tb.setSelectionBehavior(QAbstractItemView.SelectRows)
    tb.setSelectionMode(QAbstractItemView.SingleSelection)
    tb.setAlternatingRowColors(True)
    tb.setShowGrid(False)
    tb.setWordWrap(False)
    hh = tb.horizontalHeader()
    hh.setSectionResizeMode(QHeaderView.ResizeToContents)
    hh.setSectionResizeMode(stretch_col, QHeaderView.Stretch)
    hh.setHighlightSections(False)
    tb.verticalHeader().setDefaultSectionSize(34)
    tb.setMinimumHeight(180)
    return tb


def fill_table(tb: QTableWidget, rows: Iterable[Iterable], align_right_from: int | None = None,
               data: list | None = None):
    rows = list(rows)
    tb.setSortingEnabled(False)
    tb.setRowCount(len(rows))
    for i, row in enumerate(rows):
        for j, val in enumerate(row):
            item = QTableWidgetItem(str(val))
            if align_right_from is not None and j >= align_right_from:
                item.setTextAlignment(Qt.AlignRight | Qt.AlignVCenter)
            if data is not None and j == 0:
                item.setData(Qt.UserRole, data[i])
            tb.setItem(i, j, item)


def scroll_page(inner: QWidget) -> QScrollArea:
    sa = QScrollArea()
    sa.setWidgetResizable(True)
    sa.setFrameShape(QFrame.NoFrame)
    sa.setWidget(inner)
    return sa


def grid(widgets: list[QWidget], cols: int, spacing: int = 14) -> QGridLayout:
    g = QGridLayout()
    g.setSpacing(spacing)
    for i, w in enumerate(widgets):
        g.addWidget(w, i // cols, i % cols)
    for c in range(cols):
        g.setColumnStretch(c, 1)
    return g


def hbox(*items, spacing: int = 12, margins=(0, 0, 0, 0)) -> QHBoxLayout:
    lay = QHBoxLayout()
    lay.setSpacing(spacing)
    lay.setContentsMargins(*margins)
    for it in items:
        if it is None:
            lay.addStretch()
        elif isinstance(it, QWidget):
            lay.addWidget(it)
        else:
            lay.addLayout(it)
    return lay


def vbox(*items, spacing: int = 12, margins=(0, 0, 0, 0)) -> QVBoxLayout:
    lay = QVBoxLayout()
    lay.setSpacing(spacing)
    lay.setContentsMargins(*margins)
    for it in items:
        if it is None:
            lay.addStretch()
        elif isinstance(it, QWidget):
            lay.addWidget(it)
        else:
            lay.addLayout(it)
    return lay


def expanding(w: QWidget) -> QWidget:
    w.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Expanding)
    return w
