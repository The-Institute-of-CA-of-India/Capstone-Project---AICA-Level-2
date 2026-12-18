"""Shared state handed to every screen: the active Storage, the client being worked on,
and change notifications."""
from __future__ import annotations

from pathlib import Path

from PyQt6.QtCore import QObject, pyqtSignal

from data.clients import ClientStore
from data.storage import Storage


class AppContext(QObject):
    """One instance per running app. Screens listen to its signals to refresh."""

    data_dir_changed = pyqtSignal()        # database location switched
    settings_changed = pyqtSignal()        # business details / assumptions edited
    clients_changed = pyqtSignal()         # a client was added, edited or deleted
    current_client_changed = pyqtSignal(str)  # client id ('' = none selected)

    def __init__(self, storage: Storage) -> None:
        super().__init__()
        self.storage = storage
        self.current_client_id: str = ""

    @property
    def data_dir(self) -> Path:
        return self.storage.data_dir

    @property
    def clients(self) -> ClientStore:
        return ClientStore(self.storage)

    def set_current_client(self, client_id: str) -> None:
        if client_id != self.current_client_id:
            self.current_client_id = client_id
            self.current_client_changed.emit(client_id)

    def switch_storage(self, storage: Storage) -> None:
        self.storage = storage
        self.current_client_id = ""
        self.data_dir_changed.emit()
        self.settings_changed.emit()
        self.clients_changed.emit()
        self.current_client_changed.emit("")
