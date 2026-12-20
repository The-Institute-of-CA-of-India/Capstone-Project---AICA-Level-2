"""First-run setup, login and the idle session lock."""
from __future__ import annotations

from PySide6.QtCore import QEvent, QObject, QTimer, Qt
from PySide6.QtWidgets import (QDialog, QDialogButtonBox, QFormLayout, QLabel, QLineEdit, QVBoxLayout, QApplication)

from services.auth import AuthError, AuthService, Session
from ui_common import theme
from ui_common.widgets import warn


def _brand(lay: QVBoxLayout, sub: str) -> None:
    t = QLabel(f"<span style='font-size:17pt;font-weight:600;color:{theme.NAVY}'>{theme.PRODUCT}</span><br>"
               f"<span style='color:{theme.TEAL}'>{theme.TAGLINE}</span><br>"
               f"<span style='color:#5b6b7d;font-size:9pt'>{sub}</span>")
    t.setTextFormat(Qt.RichText)
    lay.addWidget(t)


class FirstRunDialog(QDialog):
    def __init__(self, auth: AuthService, app_title: str, parent=None):
        super().__init__(parent)
        self.auth = auth
        self.session: Session | None = None
        self.setWindowTitle(f"{app_title} - first-time setup")
        self.setMinimumWidth(480)
        lay = QVBoxLayout(self)
        _brand(lay, f"{app_title} - create the administrator account")
        note = QLabel("This password protects the encryption key for PAN and bank details on this computer. "
                      "It is never stored; if it is forgotten, encrypted fields cannot be recovered. "
                      "Use at least 8 characters with letters and digits.")
        note.setWordWrap(True)
        note.setObjectName("PageHint")
        lay.addWidget(note)
        form = QFormLayout()
        self.username = QLineEdit("admin")
        self.full_name = QLineEdit()
        self.pw1 = QLineEdit()
        self.pw1.setEchoMode(QLineEdit.Password)
        self.pw2 = QLineEdit()
        self.pw2.setEchoMode(QLineEdit.Password)
        form.addRow("Username", self.username)
        form.addRow("Full name", self.full_name)
        form.addRow("Password", self.pw1)
        form.addRow("Confirm password", self.pw2)
        lay.addLayout(form)
        bb = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        bb.accepted.connect(self._ok)
        bb.rejected.connect(self.reject)
        lay.addWidget(bb)

    def _ok(self):
        if self.pw1.text() != self.pw2.text():
            warn(self, "Passwords do not match.")
            return
        if not self.username.text().strip():
            warn(self, "Enter a username.")
            return
        try:
            self.session = self.auth.create_admin(self.username.text().strip(),
                                                  self.full_name.text().strip() or self.username.text().strip(),
                                                  self.pw1.text())
        except AuthError as exc:
            warn(self, str(exc))
            return
        self.accept()


class LoginDialog(QDialog):
    def __init__(self, auth: AuthService, app_title: str, parent=None):
        super().__init__(parent)
        self.auth = auth
        self.session: Session | None = None
        self.setWindowTitle(f"{app_title} - sign in")
        self.setMinimumWidth(420)
        lay = QVBoxLayout(self)
        _brand(lay, f"{app_title}<br>{theme.DEVELOPER} | {theme.FIRM}")
        form = QFormLayout()
        self.username = QLineEdit()
        self.password = QLineEdit()
        self.password.setEchoMode(QLineEdit.Password)
        form.addRow("Username", self.username)
        form.addRow("Password", self.password)
        lay.addLayout(form)
        bb = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        bb.button(QDialogButtonBox.Ok).setText("Sign in")
        bb.accepted.connect(self._ok)
        bb.rejected.connect(self.reject)
        lay.addWidget(bb)

    def _ok(self):
        try:
            self.session = self.auth.login(self.username.text(), self.password.text())
        except AuthError as exc:
            self.password.clear()
            warn(self, str(exc))
            return
        self.accept()


class LockDialog(QDialog):
    """Shown after inactivity; only the signed-in user's password unlocks it."""

    def __init__(self, auth: AuthService, session: Session, parent=None):
        super().__init__(parent)
        self.auth, self.session = auth, session
        self.attempts = 0
        self.setWindowTitle("Session locked")
        self.setWindowFlag(Qt.WindowCloseButtonHint, False)
        self.setModal(True)
        lay = QVBoxLayout(self)
        lay.addWidget(QLabel(f"The session was locked after inactivity.\nEnter the password for "
                             f"'{session.username}' to continue."))
        self.password = QLineEdit()
        self.password.setEchoMode(QLineEdit.Password)
        lay.addWidget(self.password)
        bb = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Close)
        bb.button(QDialogButtonBox.Ok).setText("Unlock")
        bb.button(QDialogButtonBox.Close).setText("Exit application")
        bb.accepted.connect(self._ok)
        bb.rejected.connect(self._exit)
        lay.addWidget(bb)

    def _ok(self):
        if self.auth.verify(self.session, self.password.text()):
            self.accept()
            return
        self.attempts += 1
        self.password.clear()
        if self.attempts >= 5:
            QApplication.quit()
        warn(self, "Incorrect password.")

    def _exit(self):
        QApplication.quit()

    def reject(self):          # Esc does not unlock
        pass


class IdleLock(QObject):
    """Application-wide event filter: locks the window after `minutes` without keyboard or mouse input."""

    def __init__(self, window, auth: AuthService, session: Session, minutes: int = 10):
        super().__init__(window)
        self.window, self.auth, self.session = window, auth, session
        self.timer = QTimer(self)
        self.timer.setSingleShot(True)
        self.timer.timeout.connect(self.lock)
        self.set_minutes(minutes)
        self.locked = False
        QApplication.instance().installEventFilter(self)

    def set_minutes(self, minutes: int) -> None:
        self.minutes = max(1, int(minutes))
        self.timer.start(self.minutes * 60 * 1000)

    def eventFilter(self, obj, event):
        if not self.locked and event.type() in (QEvent.KeyPress, QEvent.MouseButtonPress, QEvent.MouseMove,
                                                QEvent.Wheel):
            self.timer.start(self.minutes * 60 * 1000)
        return False

    def lock(self):
        if self.locked:
            return
        self.locked = True
        self.window.setEnabled(False)
        dlg = LockDialog(self.auth, self.session, self.window)
        dlg.exec()
        self.window.setEnabled(True)
        self.locked = False
        self.timer.start(self.minutes * 60 * 1000)
