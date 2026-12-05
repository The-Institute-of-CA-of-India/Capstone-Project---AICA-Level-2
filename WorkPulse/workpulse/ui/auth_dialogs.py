"""Sign-in, first-run admin setup, user editing and the transparent camera check-in."""
from __future__ import annotations

import time
from datetime import datetime
from pathlib import Path

from PySide6.QtCore import Qt, QTimer
from PySide6.QtWidgets import (QCheckBox, QComboBox, QDialog, QFormLayout, QHBoxLayout, QLabel, QLineEdit,
                               QPushButton, QVBoxLayout)

from ..auth import AuthError, AuthStore
from ..config import safe_name
from ..logger import get_logger
from .widgets import label

log = get_logger("auth_ui")


def _pw(placeholder: str) -> QLineEdit:
    e = QLineEdit()
    e.setEchoMode(QLineEdit.Password)
    e.setPlaceholderText(placeholder)
    return e


class _Base(QDialog):
    def __init__(self, title: str, parent=None, width: int = 440):
        super().__init__(parent)
        from .main_window import make_icon
        self.setWindowTitle(title)
        self.setWindowIcon(make_icon())
        self.setMinimumWidth(width)
        self.lay = QVBoxLayout(self)
        self.lay.setContentsMargins(28, 24, 28, 24)
        self.lay.setSpacing(12)
        self.err = label("", wrap=True, style="color: #F87171; font-weight: 600;")

    def fail(self, msg: str):
        self.err.setText("⚠️ " + msg)


class FirstRunDialog(_Base):
    """Shown once: create the first administrator account."""

    def __init__(self, auth: AuthStore, windows_user: str = "", full_name: str = "", parent=None):
        super().__init__("WorkPulse — create admin account", parent)
        self.auth = auth
        self.user = None
        self.lay.addWidget(label("set up your admin account 🔐", style="font-size: 22px; font-weight: 900;"))
        self.lay.addWidget(label("WorkPulse now supports several people on one PC. Each person signs in and only "
                                 "sees their own activity. The admin can add users and see everyone's logs.",
                                 "muted", wrap=True))
        f = QFormLayout()
        self.username = QLineEdit(safe_name(windows_user) if windows_user else "")
        self.name = QLineEdit(full_name or windows_user)
        self.pw1, self.pw2 = _pw("at least 6 characters, letters + numbers"), _pw("repeat password")
        f.addRow("Username", self.username)
        f.addRow("Display name", self.name)
        f.addRow("Password", self.pw1)
        f.addRow("Confirm", self.pw2)
        self.lay.addLayout(f)
        self.lay.addWidget(self.err)
        b = QPushButton("Create account 🚀")
        b.setObjectName("primary")
        b.clicked.connect(self._go)
        self.lay.addWidget(b)

    def _go(self):
        if self.pw1.text() != self.pw2.text():
            return self.fail("Passwords don't match.")
        try:
            self.user = self.auth.create_user(self.username.text(), self.pw1.text(), self.name.text(), "admin")
            self.auth.verify(self.username.text(), self.pw1.text())
            self.accept()
        except AuthError as exc:
            self.fail(str(exc))


class LoginDialog(_Base):
    def __init__(self, auth: AuthStore, parent=None):
        super().__init__("WorkPulse — sign in", parent, 400)
        self.auth = auth
        self.user = None
        self.lay.addWidget(label("welcome back 👋", style="font-size: 24px; font-weight: 900;"))
        self.lay.addWidget(label("Sign in to start tracking your session.", "muted"))
        self.username = QComboBox()
        self.username.setEditable(True)
        users = [u["username"] for u in auth.list_users() if u["active"]]
        self.username.addItems(users)
        last = auth.get_meta("last_user")
        if last in users:
            self.username.setCurrentText(last)
        self.pw = _pw("password")
        self.pw.returnPressed.connect(self._go)
        self.lay.addWidget(QLabel("Username"))
        self.lay.addWidget(self.username)
        self.lay.addWidget(QLabel("Password"))
        self.lay.addWidget(self.pw)
        self.auto = QCheckBox("Sign me in automatically on this PC")
        self.auto.setToolTip("Skips this screen at startup. Not recommended on shared computers.")
        self.lay.addWidget(self.auto)
        self.lay.addWidget(self.err)
        b = QPushButton("Sign in")
        b.setObjectName("primary")
        b.setDefault(True)
        b.clicked.connect(self._go)
        self.lay.addWidget(b)
        QTimer.singleShot(0, self.pw.setFocus)

    def _go(self):
        try:
            self.user = self.auth.verify(self.username.currentText(), self.pw.text())
            self.auth.set_meta("last_user", self.user["username"])
            self.auth.set_meta("auto_login_user", self.user["username"] if self.auto.isChecked() else None)
            self.accept()
        except AuthError as exc:
            self.pw.clear()
            self.fail(str(exc))


class PasswordDialog(_Base):
    def __init__(self, auth: AuthStore, username: str, by: str, need_current: bool, parent=None):
        super().__init__(f"Change password — {username}", parent, 380)
        self.auth, self.username, self.by, self.need_current = auth, username, by, need_current
        f = QFormLayout()
        self.cur = _pw("current password")
        if need_current:
            f.addRow("Current", self.cur)
        self.pw1, self.pw2 = _pw("new password"), _pw("repeat")
        f.addRow("New", self.pw1)
        f.addRow("Confirm", self.pw2)
        self.lay.addLayout(f)
        self.lay.addWidget(self.err)
        b = QPushButton("Save password")
        b.setObjectName("primary")
        b.clicked.connect(self._go)
        self.lay.addWidget(b)

    def _go(self):
        if self.pw1.text() != self.pw2.text():
            return self.fail("Passwords don't match.")
        try:
            if self.need_current:
                self.auth.verify(self.username, self.cur.text())
            self.auth.change_password(self.username, self.pw1.text(), self.by)
            self.accept()
        except AuthError as exc:
            self.fail(str(exc))


class UserDialog(_Base):
    """Admin: add a new user."""

    def __init__(self, auth: AuthStore, by: str, parent=None):
        super().__init__("Add user", parent, 420)
        self.auth, self.by = auth, by
        f = QFormLayout()
        self.username = QLineEdit()
        self.name = QLineEdit()
        self.role = QComboBox()
        self.role.addItems(["user", "admin"])
        self.pw1, self.pw2 = _pw("temporary password"), _pw("repeat")
        self.photo = QCheckBox("Require a photo check-in when this user signs in")
        f.addRow("Username", self.username)
        f.addRow("Display name", self.name)
        f.addRow("Role", self.role)
        f.addRow("Password", self.pw1)
        f.addRow("Confirm", self.pw2)
        f.addRow("", self.photo)
        self.lay.addLayout(f)
        self.lay.addWidget(self.err)
        b = QPushButton("Create user")
        b.setObjectName("primary")
        b.clicked.connect(self._go)
        self.lay.addWidget(b)

    def _go(self):
        if self.pw1.text() != self.pw2.text():
            return self.fail("Passwords don't match.")
        try:
            self.auth.create_user(self.username.text(), self.pw1.text(), self.name.text(), self.role.currentText(),
                                  self.photo.isChecked(), by=self.by)
            self.accept()
        except AuthError as exc:
            self.fail(str(exc))


class CameraCheckin(_Base):
    """Visible photo check-in: live preview, a 3-second countdown, one photo, saved locally.

    Never runs hidden: the dialog, the preview and the camera light are all on screen,
    and the person can see every stored photo in Users & Security."""

    def __init__(self, auth: AuthStore, username: str, photos_dir: Path, reason: str = "sign-in",
                 required: bool = False, parent=None):
        super().__init__("WorkPulse — photo check-in", parent, 520)
        self.setWindowFlag(Qt.WindowStaysOnTopHint, True)
        self.auth, self.username, self.reason, self.required = auth, username, reason, required
        self.photo_path: Path | None = None
        self.photos_dir = Path(photos_dir) / safe_name(username)
        self.lay.addWidget(label("📸 photo check-in", style="font-size: 22px; font-weight: 900;"))
        self.lay.addWidget(label(f"WorkPulse takes one photo at {reason} to record who is using this PC. "
                                 "It is stored only on this computer and is visible in Users & Security.",
                                 "muted", wrap=True))
        self.count = label("", style="font-size: 40px; font-weight: 900;")
        self.count.setAlignment(Qt.AlignCenter)
        self._seconds = 3
        self.camera = self.session = self.capture = None
        try:
            from PySide6.QtMultimedia import QCamera, QImageCapture, QMediaCaptureSession, QMediaDevices
            from PySide6.QtMultimediaWidgets import QVideoWidget
            devices = QMediaDevices.videoInputs()
            if not devices:
                raise RuntimeError("No camera found on this PC.")
            self.video = QVideoWidget()
            self.video.setMinimumSize(460, 300)
            self.lay.addWidget(self.video)
            self.camera = QCamera(devices[0])
            self.session = QMediaCaptureSession()
            self.session.setCamera(self.camera)
            self.session.setVideoOutput(self.video)
            self.capture = QImageCapture()
            self.session.setImageCapture(self.capture)
            self.capture.imageCaptured.connect(self._captured)
            self.capture.errorOccurred.connect(lambda *_a: self._no_camera("The camera could not take a photo."))
            self.camera.errorOccurred.connect(lambda *_a: self._no_camera("The camera is in use or unavailable."))
            self.camera.start()
        except Exception as exc:
            self._unavailable = str(exc)
            self.lay.addWidget(label(f"⚠️ {exc}", wrap=True, style="color: #FBBF24; font-weight: 600;"))
        self.lay.addWidget(self.count)
        row = QHBoxLayout()
        self.snap = QPushButton("Take photo now")
        self.snap.setObjectName("primary")
        self.snap.clicked.connect(self._shoot)
        skip = QPushButton("Skip" + (" (will be logged)" if required else ""))
        skip.clicked.connect(self._skip)
        row.addWidget(self.snap)
        row.addWidget(skip)
        self.lay.addLayout(row)
        if self.camera is not None:
            self._timer = QTimer(self)
            self._timer.timeout.connect(self._tick)
            QTimer.singleShot(1200, lambda: (self._tick(), self._timer.start(1000)))
        else:
            self.snap.setEnabled(False)

    def _tick(self):
        if self._seconds <= 0:
            self._timer.stop()
            self._shoot()
            return
        self.count.setText(str(self._seconds))
        self._seconds -= 1

    def _shoot(self):
        if self.capture is None or self.photo_path is not None:
            return
        try:
            self._timer.stop()
        except Exception:
            pass
        self.count.setText("📸")
        self.capture.capture()

    def _captured(self, _id, image):
        self.photos_dir.mkdir(parents=True, exist_ok=True)
        path = self.photos_dir / f"{datetime.now():%Y%m%d_%H%M%S}_{self.reason.replace(' ', '-')}.jpg"
        image.save(str(path), "JPG", 85)
        self.photo_path = path
        self.auth.log_event(self.username, "photo_checkin", self.reason, str(path))
        self._stop_camera()
        QTimer.singleShot(400, self.accept)

    def _no_camera(self, msg: str):
        self.count.setText("")
        self.fail(msg)
        self.snap.setEnabled(False)

    def _skip(self):
        why = getattr(self, "_unavailable", "") or "skipped by user"
        self.auth.log_event(self.username, "photo_skipped", f"{self.reason}: {why}")
        self._stop_camera()
        self.reject()

    def _stop_camera(self):
        try:
            if self.camera is not None:
                self.camera.stop()
        except Exception:
            pass

    def closeEvent(self, e):
        if self.photo_path is None:
            self.auth.log_event(self.username, "photo_skipped", f"{self.reason}: window closed")
        self._stop_camera()
        super().closeEvent(e)


def run_checkin(auth: AuthStore, user: dict, photos_dir: Path, reason: str, parent=None) -> Path | None:
    dlg = CameraCheckin(auth, user["username"], photos_dir, reason, bool(user.get("require_photo")), parent)
    dlg.exec()
    return dlg.photo_path


def photo_needed_at_login(auth: AuthStore, user: dict) -> bool:
    return bool(user.get("require_photo")) or bool(auth.get_meta("photo_on_login", False))


def stamp() -> float:
    return time.time()
