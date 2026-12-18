"""'Client:' drop-down shown at the top of Risk Profile, Goals, Recommendations and
Reports. It always shows the app's current client (shared across screens)."""
from __future__ import annotations

from typing import Callable

from PyQt6.QtCore import pyqtSignal
from PyQt6.QtWidgets import QFrame, QHBoxLayout, QLabel

import config
from core.app_context import AppContext
from data.storage import CorruptDataError
from ui.dropdown import DropDown


class ClientPicker(QFrame):
    """Emits client_requested(id) when the user picks a client. The owning screen
    decides (e.g. after an unsaved-changes check) and calls ctx.set_current_client."""

    client_requested = pyqtSignal(str)

    def __init__(self, ctx: AppContext, extra_info: Callable[[dict], str] | None = None
                 ) -> None:
        super().__init__()
        self.ctx = ctx
        self.extra_info = extra_info
        self.setObjectName("Card")
        lay = QHBoxLayout(self)
        lay.setContentsMargins(12, 6, 12, 6)
        lbl = QLabel("Client:")
        lbl.setStyleSheet(f"font-weight:bold;color:{config.NAVY};")
        lay.addWidget(lbl)
        self.combo = DropDown()
        self.combo.setMinimumWidth(360)
        self.combo.setToolTip("Choose the client to work on. The same client is used on "
                              "the Clients, Risk Profile, Goals and Reports screens.")
        self.combo.activated.connect(self._picked)
        lay.addWidget(self.combo)
        self.info = QLabel()
        self.info.setStyleSheet("color:#5B6B7F;")
        lay.addWidget(self.info, 1)
        ctx.clients_changed.connect(self.reload)
        ctx.current_client_changed.connect(self._sync)
        self.reload()

    def reload(self) -> None:
        self.combo.blockSignals(True)
        self.combo.clear()
        self.combo.addItem("— Select a client —", "")
        try:
            clients = sorted(self.ctx.clients.all(),
                             key=lambda c: c.get("personal", {}).get("full_name", "").lower())
        except CorruptDataError:
            clients = []
        for c in clients:
            p = c.get("personal", {})
            self.combo.addItem(f"{p.get('full_name', '')}   ({c.get('id')})", c.get("id"))
        self.combo.blockSignals(False)
        self._sync(self.ctx.current_client_id)

    def _sync(self, client_id: str) -> None:
        idx = max(0, self.combo.findData(client_id))
        self.combo.blockSignals(True)
        self.combo.setCurrentIndex(idx)
        self.combo.blockSignals(False)
        rec = self.ctx.clients.get(client_id) if client_id else None
        if rec and self.extra_info:
            self.info.setText(self.extra_info(rec))
        elif rec:
            p = rec["personal"]
            bits = [p.get("city", ""), p.get("mobile", ""), p.get("residential_status", "")]
            self.info.setText("   ".join(b for b in bits if b))
        else:
            self.info.setText("Pick a client, or add one on the Clients screen.")

    def _picked(self, _index: int) -> None:
        cid = self.combo.currentData() or ""
        if cid != self.ctx.current_client_id:
            self.client_requested.emit(cid)
            self._sync(self.ctx.current_client_id)   # reflect the final decision
