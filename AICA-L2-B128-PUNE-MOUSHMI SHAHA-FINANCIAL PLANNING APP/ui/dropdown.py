"""The drop-down list used on every screen (use this instead of a plain QComboBox)."""
from __future__ import annotations

from PyQt6.QtCore import QEvent, QObject
from PyQt6.QtWidgets import QComboBox


class DropDown(QComboBox):
    """QComboBox whose list stays open until an option is clicked.

    A plain QComboBox opens its list when the mouse button is pressed, and closes it again
    when the button is released if that happens later than the Windows double-click time.
    On a PC with a fast double-click setting (e.g. 200 ms) a normal click is longer than
    that, so the list vanished at once. Here that release is ignored. Clicking an option,
    clicking elsewhere and pressing Esc are separate events and still close the list.
    """

    _popup: QObject | None = None

    def showPopup(self) -> None:
        super().showPopup()
        popup = self.view().parentWidget()      # the small window that holds the list
        if popup is not None and popup is not self._popup:
            popup.installEventFilter(self)
            self._popup = popup

    def eventFilter(self, obj: QObject | None, event: QEvent | None) -> bool:
        # Releases over an option go to the list itself; only those outside it come here.
        if obj is self._popup and event.type() == QEvent.Type.MouseButtonRelease:
            return True
        return super().eventFilter(obj, event)
