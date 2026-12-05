"""Custom-painted interactive charts (hover tooltips, theme-aware)."""
from __future__ import annotations

import math

from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtGui import QColor, QFont, QLinearGradient, QPainter, QPainterPath, QPen
from PySide6.QtWidgets import QToolTip, QWidget

from ..analytics import fmt_duration
from . import theme


def _font(px: int, bold: bool = False) -> QFont:
    f = QFont()
    f.setPixelSize(px)
    f.setBold(bold)
    return f


def _empty(p: QPainter, rect, text="No data yet — go do something 👀"):
    t = theme.current()
    p.setPen(QColor(t["muted"]))
    p.setFont(_font(12))
    p.drawText(rect, Qt.AlignCenter, text)


class _Hover(QWidget):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.setMouseTracking(True)
        self._hit: list[tuple[QRectF, str]] = []
        self.hover = -1

    def mouseMoveEvent(self, e):
        pos = e.position() if hasattr(e, "position") else QPointF(e.pos())
        idx = -1
        for i, (r, tip) in enumerate(self._hit):
            if r.contains(pos):
                idx = i
                QToolTip.showText(e.globalPosition().toPoint(), tip, self)
                break
        if idx == -1:
            QToolTip.hideText()
        if idx != self.hover:
            self.hover = idx
            self.update()

    def leaveEvent(self, e):
        self.hover = -1
        self.update()


class HBarChart(_Hover):
    """Horizontal bars: items = [(label, seconds, color|None, subtitle)]"""

    def __init__(self, parent=None, max_items: int = 8):
        super().__init__(parent)
        self.items: list[tuple] = []
        self.max_items = max_items
        self.setMinimumHeight(240)

    def set_data(self, items):
        self.items = list(items)[: self.max_items]
        self.setMinimumHeight(max(160, 34 * len(self.items) + 10))
        self.update()

    def paintEvent(self, e):
        t = theme.current()
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        self._hit = []
        if not self.items or not any(i[1] for i in self.items):
            return _empty(p, self.rect())
        maxv = max(i[1] for i in self.items) or 1
        label_w = min(170, int(self.width() * 0.32))
        val_w = 70
        row_h = (self.height() - 6) / max(1, len(self.items))
        bar_h = min(18, row_h * 0.55)
        palette = [t["accent"], t["accent3"], t["accent2"], t["good"], t["warn"], t["neutral"]]
        for i, it in enumerate(self.items):
            name, val = it[0], it[1]
            color = QColor(it[2] if len(it) > 2 and it[2] else palette[i % len(palette)])
            y = 3 + i * row_h
            p.setPen(QColor(t["text"]))
            p.setFont(_font(12, bold=i == self.hover))
            fm = p.fontMetrics()
            p.drawText(QRectF(0, y, label_w - 10, row_h), Qt.AlignVCenter | Qt.AlignLeft,
                       fm.elidedText(name, Qt.ElideRight, label_w - 12))
            track = QRectF(label_w, y + (row_h - bar_h) / 2, self.width() - label_w - val_w, bar_h)
            p.setPen(Qt.NoPen)
            p.setBrush(QColor(t["card2"]))
            p.drawRoundedRect(track, bar_h / 2, bar_h / 2)
            w = max(bar_h, track.width() * val / maxv)
            bar = QRectF(track.left(), track.top(), w, bar_h)
            g = QLinearGradient(bar.topLeft(), bar.topRight())
            c2 = QColor(color)
            c2 = c2.lighter(135) if i != self.hover else c2.lighter(160)
            g.setColorAt(0, color)
            g.setColorAt(1, c2)
            p.setBrush(g)
            p.drawRoundedRect(bar, bar_h / 2, bar_h / 2)
            p.setPen(QColor(t["muted"]))
            p.setFont(_font(11, True))
            p.drawText(QRectF(self.width() - val_w, y, val_w, row_h), Qt.AlignVCenter | Qt.AlignRight,
                       fmt_duration(val, True))
            sub = it[3] if len(it) > 3 and it[3] else ""
            self._hit.append((QRectF(0, y, self.width(), row_h), f"<b>{name}</b><br>{fmt_duration(val)}<br>{sub}"))


class DonutChart(_Hover):
    """segments = [(label, value, color)]"""

    def __init__(self, parent=None):
        super().__init__(parent)
        self.segments: list[tuple] = []
        self.center_title = ""
        self.center_sub = ""
        self.setMinimumSize(220, 220)

    def set_data(self, segments, title="", sub=""):
        self.segments = [s for s in segments if s[1] > 0]
        self.center_title, self.center_sub = title, sub
        self.update()

    def paintEvent(self, e):
        t = theme.current()
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        self._hit = []
        total = sum(s[1] for s in self.segments)
        if not total:
            return _empty(p, self.rect())
        legend_w = 150 if self.width() > 360 else 0
        side = min(self.width() - legend_w, self.height()) - 16
        r = QRectF(8, (self.height() - side) / 2, side, side)
        thick = side * 0.17
        start = 90.0
        cx, cy = r.center().x(), r.center().y()
        for i, (name, val, color) in enumerate(self.segments):
            span = -360.0 * val / total
            pen_w = thick * (1.18 if i == self.hover else 1.0)
            p.setPen(QPen(QColor(color), pen_w, Qt.SolidLine, Qt.FlatCap))
            inset = thick / 2
            p.drawArc(r.adjusted(inset, inset, -inset, -inset), int(start * 16), int(span * 16) + (-8 if len(self.segments) > 1 else 0))
            mid = math.radians(start + span / 2)
            rad = side / 2 - inset
            hx, hy = cx + rad * math.cos(mid), cy - rad * math.sin(mid)
            self._hit.append((QRectF(hx - thick, hy - thick, thick * 2, thick * 2),
                              f"<b>{name}</b><br>{fmt_duration(val)} · {val / total * 100:.0f}%"))
            start += span
        p.setPen(QColor(t["text"]))
        p.setFont(_font(max(14, int(side * 0.13)), True))
        p.drawText(QRectF(r.left(), cy - side * 0.12, side, side * 0.16), Qt.AlignCenter, self.center_title)
        p.setPen(QColor(t["muted"]))
        p.setFont(_font(max(10, int(side * 0.065))))
        p.drawText(QRectF(r.left(), cy + side * 0.04, side, side * 0.1), Qt.AlignCenter, self.center_sub)
        if legend_w:
            x = r.right() + 18
            y = max(10.0, cy - len(self.segments) * 13)
            for i, (name, val, color) in enumerate(self.segments[:8]):
                p.setPen(Qt.NoPen)
                p.setBrush(QColor(color))
                p.drawRoundedRect(QRectF(x, y + 5, 10, 10), 3, 3)
                p.setPen(QColor(t["text"]))
                p.setFont(_font(11, i == self.hover))
                fm = p.fontMetrics()
                p.drawText(QPointF(x + 16, y + 14), fm.elidedText(name, Qt.ElideRight, int(legend_w - 70)))
                p.setPen(QColor(t["muted"]))
                p.drawText(QRectF(x, y, self.width() - x - 4, 20), Qt.AlignRight | Qt.AlignVCenter,
                           f"{val / total * 100:.0f}%")
                y += 26


class StackedColumns(_Hover):
    """Columns with stacked series. labels=[...], series=[(name, color, [values...])]"""

    def __init__(self, parent=None, unit: str = "min"):
        super().__init__(parent)
        self.labels: list[str] = []
        self.series: list[tuple] = []
        self.unit = unit
        self.highlight = -1
        self.setMinimumHeight(220)

    def set_data(self, labels, series, highlight: int = -1):
        self.labels, self.series, self.highlight = list(labels), list(series), highlight
        self.update()

    def paintEvent(self, e):
        t = theme.current()
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        self._hit = []
        n = len(self.labels)
        totals = [sum(s[2][i] for s in self.series) for i in range(n)]
        if not n or not any(totals):
            return _empty(p, self.rect())
        maxv = max(totals) or 1
        left, bottom, top = 40, 24, 26
        plot = QRectF(left, top, self.width() - left - 6, self.height() - top - bottom)
        p.setFont(_font(10))
        for k in range(5):  # gridlines
            y = plot.bottom() - plot.height() * k / 4
            p.setPen(QPen(QColor(t["border"]), 1, Qt.DotLine))
            p.drawLine(QPointF(plot.left(), y), QPointF(plot.right(), y))
            p.setPen(QColor(t["muted"]))
            v = maxv * k / 4
            txt = fmt_duration(v, True) if k else "0"
            p.drawText(QRectF(0, y - 8, left - 6, 16), Qt.AlignRight | Qt.AlignVCenter, txt)
        slot = plot.width() / n
        bw = max(3.0, min(28.0, slot * 0.62))
        step = max(1, int(math.ceil(n / 12)))
        for i in range(n):
            x = plot.left() + slot * i + (slot - bw) / 2
            y = plot.bottom()
            tip = [f"<b>{self.labels[i]}</b>"]
            for name, color, vals in self.series:
                v = vals[i]
                if v <= 0:
                    continue
                h = plot.height() * v / maxv
                c = QColor(color)
                if i == self.hover or i == self.highlight:
                    c = c.lighter(125)
                p.setPen(Qt.NoPen)
                p.setBrush(c)
                path = QPainterPath()
                path.addRoundedRect(QRectF(x, y - h, bw, h), min(5, bw / 3), min(5, bw / 3))
                p.drawPath(path)
                y -= h
                tip.append(f"{name}: {fmt_duration(v)}")
            self._hit.append((QRectF(plot.left() + slot * i, plot.top(), slot, plot.height()), "<br>".join(tip)))
            if i % step == 0:
                p.setPen(QColor(t["muted"]))
                p.setFont(_font(10, i == self.highlight))
                p.drawText(QRectF(plot.left() + slot * i - 10, plot.bottom() + 4, slot + 20, 16), Qt.AlignCenter,
                           self.labels[i])
        lx = left
        p.setFont(_font(10))
        for name, color, _ in self.series:
            p.setPen(Qt.NoPen)
            p.setBrush(QColor(color))
            p.drawRoundedRect(QRectF(lx, 6, 10, 10), 3, 3)
            p.setPen(QColor(t["muted"]))
            p.drawText(QPointF(lx + 14, 15), name)
            lx += 22 + p.fontMetrics().horizontalAdvance(name)


class GroupedBars(_Hover):
    """labels, series=[(name,color,[vals])] side by side."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self.labels, self.series = [], []
        self.setMinimumHeight(220)

    def set_data(self, labels, series):
        self.labels, self.series = list(labels), list(series)
        self.update()

    def paintEvent(self, e):
        t = theme.current()
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        self._hit = []
        n = len(self.labels)
        allv = [v for s in self.series for v in s[2]]
        if not n or not any(allv):
            return _empty(p, self.rect())
        maxv = max(allv) or 1
        left, bottom, top = 40, 24, 26
        plot = QRectF(left, top, self.width() - left - 6, self.height() - top - bottom)
        p.setFont(_font(10))
        for k in range(5):
            y = plot.bottom() - plot.height() * k / 4
            p.setPen(QPen(QColor(t["border"]), 1, Qt.DotLine))
            p.drawLine(QPointF(plot.left(), y), QPointF(plot.right(), y))
            p.setPen(QColor(t["muted"]))
            p.drawText(QRectF(0, y - 8, left - 6, 16), Qt.AlignRight | Qt.AlignVCenter,
                       fmt_duration(maxv * k / 4, True) if k else "0")
        slot = plot.width() / n
        m = len(self.series)
        bw = min(22.0, slot * 0.7 / m)
        for i in range(n):
            x0 = plot.left() + slot * i + (slot - bw * m) / 2
            tip = [f"<b>{self.labels[i]}</b>"]
            for j, (name, color, vals) in enumerate(self.series):
                h = plot.height() * vals[i] / maxv
                c = QColor(color)
                if i == self.hover:
                    c = c.lighter(125)
                p.setPen(Qt.NoPen)
                p.setBrush(c)
                p.drawRoundedRect(QRectF(x0 + j * bw + 1, plot.bottom() - h, bw - 2, h), 4, 4)
                tip.append(f"{name}: {fmt_duration(vals[i])}")
            self._hit.append((QRectF(plot.left() + slot * i, plot.top(), slot, plot.height()), "<br>".join(tip)))
            p.setPen(QColor(t["muted"]))
            p.drawText(QRectF(plot.left() + slot * i, plot.bottom() + 4, slot, 16), Qt.AlignCenter, self.labels[i])
        lx = left
        for name, color, _ in self.series:
            p.setPen(Qt.NoPen)
            p.setBrush(QColor(color))
            p.drawRoundedRect(QRectF(lx, 6, 10, 10), 3, 3)
            p.setPen(QColor(t["muted"]))
            p.drawText(QPointF(lx + 14, 15), name)
            lx += 22 + p.fontMetrics().horizontalAdvance(name)


class LineChart(_Hover):
    """labels, series=[(name,color,[vals])] smooth lines with area fill."""

    def __init__(self, parent=None, percent: bool = False):
        super().__init__(parent)
        self.labels, self.series = [], []
        self.percent = percent
        self.setMinimumHeight(220)

    def set_data(self, labels, series):
        self.labels, self.series = list(labels), list(series)
        self.update()

    def _fmt(self, v):
        return f"{v:.0f}%" if self.percent else fmt_duration(v, True)

    def paintEvent(self, e):
        t = theme.current()
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        self._hit = []
        n = len(self.labels)
        allv = [v for s in self.series for v in s[2]]
        if n < 2 or not any(allv):
            return _empty(p, self.rect())
        maxv = (100 if self.percent else max(allv)) or 1
        left, bottom, top = 44, 24, 26
        plot = QRectF(left, top, self.width() - left - 10, self.height() - top - bottom)
        p.setFont(_font(10))
        for k in range(5):
            y = plot.bottom() - plot.height() * k / 4
            p.setPen(QPen(QColor(t["border"]), 1, Qt.DotLine))
            p.drawLine(QPointF(plot.left(), y), QPointF(plot.right(), y))
            p.setPen(QColor(t["muted"]))
            p.drawText(QRectF(0, y - 8, left - 6, 16), Qt.AlignRight | Qt.AlignVCenter,
                       self._fmt(maxv * k / 4) if k else "0")

        def pt(i, v):
            return QPointF(plot.left() + plot.width() * i / (n - 1), plot.bottom() - plot.height() * v / maxv)

        for name, color, vals in self.series:
            pts = [pt(i, v) for i, v in enumerate(vals)]
            path = QPainterPath(pts[0])
            for a, b in zip(pts, pts[1:]):
                mx = (a.x() + b.x()) / 2
                path.cubicTo(QPointF(mx, a.y()), QPointF(mx, b.y()), b)
            area = QPainterPath(path)
            area.lineTo(QPointF(pts[-1].x(), plot.bottom()))
            area.lineTo(QPointF(pts[0].x(), plot.bottom()))
            g = QLinearGradient(0, plot.top(), 0, plot.bottom())
            c = QColor(color)
            c.setAlpha(70)
            g.setColorAt(0, c)
            c2 = QColor(color)
            c2.setAlpha(0)
            g.setColorAt(1, c2)
            p.fillPath(area, g)
            p.setPen(QPen(QColor(color), 2.4))
            p.setBrush(Qt.NoBrush)
            p.drawPath(path)
            if self.hover >= 0:
                q = pts[self.hover]
                p.setBrush(QColor(color))
                p.drawEllipse(q, 4, 4)
        slot = plot.width() / (n - 1)
        step = max(1, int(math.ceil(n / 10)))
        for i in range(n):
            tip = [f"<b>{self.labels[i]}</b>"] + [f"{s[0]}: {self._fmt(s[2][i])}" for s in self.series]
            self._hit.append((QRectF(plot.left() + slot * (i - 0.5), plot.top(), slot, plot.height()), "<br>".join(tip)))
            if i % step == 0:
                p.setPen(QColor(t["muted"]))
                q = pt(i, 0)
                p.drawText(QRectF(q.x() - 30, plot.bottom() + 4, 60, 16), Qt.AlignCenter, self.labels[i])
        lx = left
        for name, color, _ in self.series:
            p.setPen(Qt.NoPen)
            p.setBrush(QColor(color))
            p.drawRoundedRect(QRectF(lx, 6, 10, 10), 3, 3)
            p.setPen(QColor(t["muted"]))
            p.drawText(QPointF(lx + 14, 15), name)
            lx += 22 + p.fontMetrics().horizontalAdvance(name)
