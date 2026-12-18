"""Common base for every screen plus small reusable widgets."""
from __future__ import annotations

from PyQt6.QtCore import Qt
from PyQt6.QtWidgets import (QFrame, QHBoxLayout, QLabel, QPushButton, QScrollArea,
                             QVBoxLayout, QWidget)

from core.app_context import AppContext

# Toolbar action names; each screen decides which ones it supports.
ACTIONS = ("new", "save", "search", "delete", "clear", "print", "export_pdf", "preview")


class BasePage(QWidget):
    """A screen shown in the main area.

    Override handle_action() to react to toolbar buttons and has_unsaved_changes()
    so the app can warn before closing.
    """

    title = "Page"
    subtitle = ""

    def __init__(self, ctx: AppContext, parent: QWidget | None = None,
                 title: str | None = None, subtitle: str | None = None) -> None:
        super().__init__(parent)
        self.ctx = ctx
        if title is not None:
            self.title = title
        if subtitle is not None:
            self.subtitle = subtitle
        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        outer.setSpacing(0)
        outer.addWidget(PageHeader(self.title, self.subtitle))
        self.body = QWidget()
        self.body_layout = QVBoxLayout(self.body)
        self.body_layout.setContentsMargins(20, 16, 20, 16)
        self.body_layout.setSpacing(12)
        # The body sits in a scroll area: on small or scaled screens the screen keeps its
        # proper size and scrolls, instead of squeezing widgets on top of each other.
        self.scroll_area = make_scroll_area(self.body)
        outer.addWidget(self.scroll_area, 1)

    # ---- hooks for subclasses -------------------------------------------
    def handle_action(self, action: str) -> bool:
        """Run a toolbar action. Return False if not used on this screen."""
        return False

    def has_unsaved_changes(self) -> bool:
        return False

    def on_shown(self) -> None:
        """Called each time the screen becomes visible (refresh data here)."""


class PageHeader(QFrame):
    """Navy banner with a gold title at the top of each screen."""

    def __init__(self, title: str, subtitle: str = "") -> None:
        super().__init__()
        self.setObjectName("PageHeader")
        lay = QVBoxLayout(self)
        lay.setContentsMargins(20, 12, 20, 12)
        lay.setSpacing(2)
        t = QLabel(title)
        t.setObjectName("PageTitle")
        lay.addWidget(t)
        if subtitle:
            s = QLabel(subtitle)
            s.setObjectName("PageSubtitle")
            lay.addWidget(s)


def make_scroll_area(widget: QWidget) -> QScrollArea:
    """Frameless, transparent scroll area that grows *widget* to fill the space when there
    is room, and scrolls (comfortably fast with the mouse wheel) when there is not."""
    area = QScrollArea()
    area.setWidgetResizable(True)
    area.setFrameShape(QFrame.Shape.NoFrame)
    area.setWidget(widget)
    area.setStyleSheet("QScrollArea{background:transparent;}")
    area.viewport().setAutoFillBackground(False)
    widget.setAutoFillBackground(False)
    area.verticalScrollBar().setSingleStep(30)
    area.horizontalScrollBar().setSingleStep(30)
    return area


def section_title(text: str) -> QLabel:
    lbl = QLabel(text)
    lbl.setObjectName("SectionTitle")
    return lbl


def secondary_button(text: str, tooltip: str = "") -> QPushButton:
    """White button with navy outline (for less important actions)."""
    btn = QPushButton(text)
    btn.setProperty("secondary", True)
    btn.setCursor(Qt.CursorShape.PointingHandCursor)
    if tooltip:
        btn.setToolTip(tooltip)
    return btn


def action_button(text: str, tooltip: str = "") -> QPushButton:
    """Orange main action button."""
    btn = QPushButton(text)
    btn.setCursor(Qt.CursorShape.PointingHandCursor)
    if tooltip:
        btn.setToolTip(tooltip)
    return btn


class StatCard(QFrame):
    """White card showing a big number with a caption."""

    def __init__(self, label: str, value: str = "0") -> None:
        super().__init__()
        self.setObjectName("Card")
        lay = QVBoxLayout(self)
        lay.setContentsMargins(16, 12, 16, 12)
        self.value_lbl = QLabel(value)
        self.value_lbl.setObjectName("CardValue")
        cap = QLabel(label)
        cap.setObjectName("CardLabel")
        lay.addWidget(self.value_lbl)
        lay.addWidget(cap)

    def set_value(self, value: str) -> None:
        self.value_lbl.setText(value)


class ComingSoonPage(BasePage):
    """Placeholder for screens built in later phases."""

    def __init__(self, ctx: AppContext, title: str, phase: int, what: str) -> None:
        super().__init__(ctx, title=title, subtitle=what)
        box = QFrame()
        box.setObjectName("Card")
        lay = QHBoxLayout(box)
        lay.setContentsMargins(24, 24, 24, 24)
        msg = QLabel(f"This screen will be built in Phase {phase}.")
        msg.setStyleSheet("font-size: 12pt;")
        lay.addWidget(msg)
        self.body_layout.addWidget(box)
        self.body_layout.addStretch(1)
