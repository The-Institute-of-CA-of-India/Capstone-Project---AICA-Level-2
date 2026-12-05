"""Blinking-eye reminder, mini always-on-top reminder and the floating Pulse widget."""
from __future__ import annotations

import math
import time

from PySide6.QtCore import QEasingCurve, QPoint, QPointF, QPropertyAnimation, QRectF, Qt, QTimer, Signal
from PySide6.QtGui import QColor, QGuiApplication, QLinearGradient, QPainter, QPainterPath, QPen, QRadialGradient
from PySide6.QtWidgets import QHBoxLayout, QLabel, QPushButton, QVBoxLayout, QWidget

from ..analytics import fmt_duration
from . import theme


class EyeWidget(QWidget):
    """Animated eye that blinks every ~1.4 s and glances around."""

    def __init__(self, size: int = 96, parent=None):
        super().__init__(parent)
        self.setFixedSize(size, int(size * 0.7))
        self.open = 1.0
        self._t = 0.0
        self._look = 0.0
        timer = QTimer(self)
        timer.timeout.connect(self._step)
        timer.start(30)

    def _step(self):
        self._t += 0.03
        cycle = self._t % 1.4
        if cycle < 0.22:  # quick blink
            self.open = abs(math.cos(cycle / 0.22 * math.pi))
        else:
            self.open = 1.0
        self._look = math.sin(self._t * 1.3) * 0.35
        self.update()

    def paintEvent(self, e):
        t = theme.current()
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        w, h = self.width(), self.height()
        cx, cy = w / 2, h / 2
        ew, eh = w * 0.46, h * 0.42 * max(0.06, self.open)
        glow = QRadialGradient(QPointF(cx, cy), w * 0.55)
        g1 = QColor(t["accent"])
        g1.setAlpha(90)
        glow.setColorAt(0, g1)
        glow.setColorAt(1, QColor(0, 0, 0, 0))
        p.setPen(Qt.NoPen)
        p.setBrush(glow)
        p.drawEllipse(QPointF(cx, cy), w * 0.55, h * 0.6)
        eye = QPainterPath()
        eye.moveTo(cx - ew, cy)
        eye.quadTo(QPointF(cx, cy - eh * 2), QPointF(cx + ew, cy))
        eye.quadTo(QPointF(cx, cy + eh * 2), QPointF(cx - ew, cy))
        p.setBrush(QColor("#FFFFFF"))
        p.drawPath(eye)
        p.save()
        p.setClipPath(eye)
        ix = cx + self._look * ew * 0.6
        r = h * 0.25
        iris = QRadialGradient(QPointF(ix, cy), r)
        iris.setColorAt(0, QColor(t["accent2"]))
        iris.setColorAt(1, QColor(t["accent"]))
        p.setBrush(iris)
        p.drawEllipse(QPointF(ix, cy), r, r)
        p.setBrush(QColor("#0B0B14"))
        p.drawEllipse(QPointF(ix, cy), r * 0.45, r * 0.45)
        p.setBrush(QColor(255, 255, 255, 220))
        p.drawEllipse(QPointF(ix + r * 0.25, cy - r * 0.3), r * 0.16, r * 0.16)
        p.restore()
        p.setPen(QPen(QColor(t["accent"]), 3, Qt.SolidLine, Qt.RoundCap))
        p.setBrush(Qt.NoBrush)
        p.drawPath(eye)
        # lashes
        for k in (-0.6, 0, 0.6):
            x = cx + k * ew * 0.7
            y = cy - eh * 1.45 + abs(k) * eh * 0.5
            p.drawLine(QPointF(x, y), QPointF(x + k * 6, y - 7 * self.open))


class _Floating(QWidget):
    """Frameless, translucent, always-on-top tool window that never steals focus."""

    def __init__(self):
        super().__init__(None, Qt.Tool | Qt.FramelessWindowHint | Qt.WindowStaysOnTopHint)
        self.setAttribute(Qt.WA_TranslucentBackground)
        self.setAttribute(Qt.WA_ShowWithoutActivating)
        self._drag: QPoint | None = None

    def _bg(self, p: QPainter, radius: float = 22):
        t = theme.current()
        r = QRectF(self.rect()).adjusted(6, 6, -6, -6)
        shadow = QColor(0, 0, 0, 90)
        p.setPen(Qt.NoPen)
        p.setBrush(shadow)
        p.drawRoundedRect(r.translated(0, 3), radius, radius)
        p.setBrush(QColor(t["card"]))
        p.drawRoundedRect(r, radius, radius)
        g = QLinearGradient(r.topLeft(), r.bottomRight())
        g.setColorAt(0, QColor(t["accent"]))
        g.setColorAt(0.5, QColor(t["accent3"]))
        g.setColorAt(1, QColor(t["accent2"]))
        p.setPen(QPen(g, 2))
        p.setBrush(Qt.NoBrush)
        p.drawRoundedRect(r, radius, radius)

    def place_bottom_right(self, offset_y: int = 0):
        screen = QGuiApplication.primaryScreen().availableGeometry()
        self.adjustSize()
        x = screen.right() - self.width() - 16
        y = screen.bottom() - self.height() - 16 - offset_y
        self.move(x, y)

    def mousePressEvent(self, e):
        if e.button() == Qt.LeftButton:
            self._drag = e.globalPosition().toPoint() - self.frameGeometry().topLeft()

    def mouseMoveEvent(self, e):
        if self._drag is not None:
            self.move(e.globalPosition().toPoint() - self._drag)

    def mouseReleaseEvent(self, e):
        self._drag = None


class EyeReminder(_Floating):
    acknowledged = Signal(int)
    snoozed = Signal(int)
    expired = Signal(int)

    def __init__(self, title: str, message: str, app: str | None, elapsed: float, log_id: int,
                 auto_hide: int = 90, snooze_label: str = "Snooze"):
        super().__init__()
        self.log_id = log_id
        self.base_elapsed = elapsed
        self.started = time.time()
        self.setFixedWidth(400)
        lay = QHBoxLayout(self)
        lay.setContentsMargins(24, 22, 24, 22)
        lay.setSpacing(14)
        self.eye = EyeWidget(92)
        lay.addWidget(self.eye, 0, Qt.AlignTop)
        col = QVBoxLayout()
        col.setSpacing(6)
        t = QLabel(title)
        t.setStyleSheet("font-size: 15px; font-weight: 800;")
        col.addWidget(t)
        m = QLabel(message)
        m.setWordWrap(True)
        m.setStyleSheet("font-size: 12.5px;")
        col.addWidget(m)
        self.live = QLabel("")
        self.live.setObjectName("muted")
        self.live.setStyleSheet("font-size: 11px;")
        col.addWidget(self.live)
        self.app = app
        btns = QHBoxLayout()
        ok = QPushButton("Got it 👍")
        ok.setObjectName("primary")
        ok.clicked.connect(self._ack)
        sn = QPushButton(snooze_label)
        sn.clicked.connect(self._snooze)
        btns.addWidget(ok)
        btns.addWidget(sn)
        col.addLayout(btns)
        lay.addLayout(col, 1)
        self._tick = QTimer(self)
        self._tick.timeout.connect(self._update_live)
        self._tick.start(1000)
        self._update_live()
        if auto_hide > 0:
            QTimer.singleShot(auto_hide * 1000, self._expire)
        self._glow = 0.0

    def _update_live(self):
        if self.app:
            self.live.setText(f"⏱ {self.app} · {fmt_duration(self.base_elapsed + time.time() - self.started)}")

    def show_animated(self, offset_y: int = 0):
        self.place_bottom_right(offset_y)
        end = self.pos()
        self.move(end + QPoint(0, 40))
        self.setWindowOpacity(0.0)
        self.show()
        self._a1 = QPropertyAnimation(self, b"pos")
        self._a1.setDuration(380)
        self._a1.setEndValue(end)
        self._a1.setEasingCurve(QEasingCurve.OutBack)
        self._a2 = QPropertyAnimation(self, b"windowOpacity")
        self._a2.setDuration(300)
        self._a2.setEndValue(1.0)
        self._a1.start()
        self._a2.start()

    def paintEvent(self, e):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        self._bg(p)

    def _ack(self):
        self.acknowledged.emit(self.log_id)
        self.close()

    def _snooze(self):
        self.snoozed.emit(self.log_id)
        self.close()

    def _expire(self):
        if self.isVisible():
            self.expired.emit(self.log_id)
            self.close()


class MiniReminder(_Floating):
    acknowledged = Signal(int)
    expired = Signal(int)

    def __init__(self, text: str, log_id: int, auto_hide: int = 30):
        super().__init__()
        self.log_id = log_id
        lay = QHBoxLayout(self)
        lay.setContentsMargins(20, 14, 14, 14)
        lab = QLabel("👁️  " + text)
        lab.setStyleSheet("font-size: 12.5px; font-weight: 600;")
        lay.addWidget(lab)
        b = QPushButton("✓")
        b.setFixedWidth(40)
        b.setObjectName("primary")
        b.clicked.connect(self._ack)
        lay.addWidget(b)
        if auto_hide > 0:
            QTimer.singleShot(auto_hide * 1000, self._expire)

    def paintEvent(self, e):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        self._bg(p, 20)

    def _ack(self):
        self.acknowledged.emit(self.log_id)
        self.close()

    def _expire(self):
        if self.isVisible():
            self.expired.emit(self.log_id)
            self.close()


class FloatingPulse(_Floating):
    """Small draggable desktop widget showing the live app and session time."""

    open_main = Signal()

    def __init__(self):
        super().__init__()
        self.setFixedSize(270, 74)
        self.app = "—"
        self.elapsed = 0.0
        self.state = "active"
        self.kind = "neutral"
        self._t = 0.0
        self._anim_timer = QTimer(self)
        self._anim_timer.timeout.connect(self._anim)

    def showEvent(self, e):
        self._anim_timer.start(50)
        super().showEvent(e)

    def hideEvent(self, e):
        self._anim_timer.stop()
        super().hideEvent(e)

    def _anim(self):
        self._t = (self._t + 0.04) % (2 * math.pi)
        self.update()

    def set_state(self, snap: dict):
        self.app = snap.get("app") or {"idle": "Idle 😴", "locked": "Locked 🔒", "paused": "Paused ⏸"}.get(
            snap.get("state"), "Desktop")
        self.elapsed = snap.get("elapsed") or 0.0
        self.state = snap.get("state")
        self.kind = snap.get("kind") or "neutral"

    def mouseDoubleClickEvent(self, e):
        self.open_main.emit()

    def paintEvent(self, e):
        t = theme.current()
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        self._bg(p, 30)
        c = QColor(theme.kind_color(self.kind) if self.state == "active" else t["warn"])
        r = 7 + 2 * math.sin(self._t)
        p.setPen(Qt.NoPen)
        halo = QColor(c)
        halo.setAlpha(70)
        p.setBrush(halo)
        p.drawEllipse(QPointF(32, 37), r + 6, r + 6)
        p.setBrush(c)
        p.drawEllipse(QPointF(32, 37), 7, 7)
        p.setPen(QColor(t["text"]))
        f = p.font()
        f.setPixelSize(13)
        f.setBold(True)
        p.setFont(f)
        fm = p.fontMetrics()
        p.drawText(QRectF(52, 16, 200, 20), Qt.AlignLeft | Qt.AlignVCenter, fm.elidedText(self.app, Qt.ElideRight, 196))
        f.setBold(False)
        f.setPixelSize(12)
        p.setFont(f)
        p.setPen(QColor(t["muted"]))
        p.drawText(QRectF(52, 38, 200, 20), Qt.AlignLeft | Qt.AlignVCenter,
                   f"⏱ {fmt_duration(self.elapsed)}  ·  WorkPulse")


class IdleReasonPopup(_Floating):
    """'Where were you?' — asked after returning from a long idle period."""

    chosen = Signal(int, str)
    REASONS = [("🗣️ Meeting", "Meeting"), ("☕ Break", "Break"), ("📝 Offline work", "Offline work"),
               ("📞 Phone call", "Phone call"), ("🙋 Personal", "Personal")]

    def __init__(self, idle_id: int, duration: float, auto_hide: int = 120):
        super().__init__()
        self.idle_id = idle_id
        self.setAttribute(Qt.WA_ShowWithoutActivating, False)  # it needs a click
        self.setFixedWidth(430)
        lay = QVBoxLayout(self)
        lay.setContentsMargins(24, 20, 24, 20)
        lay.setSpacing(10)
        t = QLabel("👋 welcome back! where were you?")
        t.setStyleSheet("font-size: 15px; font-weight: 800;")
        lay.addWidget(t)
        m = QLabel(f"You were away for {fmt_duration(duration, True)}. Tag it so your day adds up — "
                   "it shows in reports and the Excel log.")
        m.setWordWrap(True)
        m.setObjectName("muted")
        lay.addWidget(m)
        row1, row2 = QHBoxLayout(), QHBoxLayout()
        for i, (text, value) in enumerate(self.REASONS):
            b = QPushButton(text)
            b.clicked.connect(lambda _c=False, v=value: self._pick(v))
            (row1 if i < 3 else row2).addWidget(b)
        skip = QPushButton("Skip")
        skip.clicked.connect(self.close)
        row2.addWidget(skip)
        lay.addLayout(row1)
        lay.addLayout(row2)
        if auto_hide > 0:
            QTimer.singleShot(auto_hide * 1000, self.close)

    def _pick(self, value: str):
        self.chosen.emit(self.idle_id, value)
        self.close()

    def paintEvent(self, e):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        self._bg(p)
