"""First-run setup, sign-in / sign-up / verification / password reset, and the inactivity lock."""
from __future__ import annotations

from pathlib import Path

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (QCheckBox, QDialog, QDialogButtonBox, QFileDialog, QFormLayout, QHBoxLayout,
                               QLabel, QLineEdit, QPushButton, QSpinBox, QTabWidget, QVBoxLayout, QWidget)

from .. import APP_NAME
from ..core import ocr
from ..core.config import LocalConfig, default_tesseract_path
from ..services import mailer
from ..services.context import AppContext
from ..services.users import AccountError, UserService
from .common import PasswordBox, error, info, primary, warn


class StorageDialog(QDialog):
    """Choose the shared storage folder and the Tesseract path (saved on this PC)."""

    def __init__(self, config: LocalConfig, parent=None, first_run: bool = True):
        super().__init__(parent)
        self.config = config
        self.setWindowTitle(f"{APP_NAME} – Setup" if first_run else "Storage and OCR")
        lay = QVBoxLayout(self)
        intro = QLabel(
            "Choose the shared office folder where all client folders will be kept "
            "(for example \\\\OfficeServer\\KYC). Every staff PC must point to the same folder."
            if first_run else "Storage folder and OCR settings for this computer.")
        intro.setWordWrap(True)
        lay.addWidget(intro)
        form = QFormLayout()
        self.root = QLineEdit(config.storage_root)
        b1 = QPushButton("Browse…")
        b1.clicked.connect(self._pick_root)
        row1 = QHBoxLayout()
        row1.addWidget(self.root)
        row1.addWidget(b1)
        form.addRow("Storage root path", row1)
        self.tess = QLineEdit(config.tesseract_path or default_tesseract_path())
        b2 = QPushButton("Browse…")
        b2.clicked.connect(self._pick_tess)
        row2 = QHBoxLayout()
        row2.addWidget(self.tess)
        row2.addWidget(b2)
        form.addRow("Tesseract program", row2)
        lay.addLayout(form)
        hint = QLabel("Tesseract is the free offline OCR engine (install it with the English and Hindi "
                      "language packs). Usually: C:\\Program Files\\Tesseract-OCR\\tesseract.exe")
        hint.setObjectName("muted")
        hint.setWordWrap(True)
        lay.addWidget(hint)
        bb = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        bb.accepted.connect(self._ok)
        bb.rejected.connect(self.reject)
        lay.addWidget(bb)
        self.resize(640, 230)

    def _pick_root(self):
        d = QFileDialog.getExistingDirectory(self, "Choose the shared KYC folder", self.root.text())
        if d:
            self.root.setText(d)

    def _pick_tess(self):
        f, _ = QFileDialog.getOpenFileName(self, "Find tesseract", self.tess.text(),
                                           "Programs (*.exe);;All files (*)")
        if f:
            self.tess.setText(f)

    def _ok(self):
        root = self.root.text().strip()
        if not root or not Path(root).is_dir():
            warn(self, "This folder cannot be reached. Check the path and the network connection.")
            return
        self.config.storage_root = root
        self.config.tesseract_path = self.tess.text().strip()
        self.config.save()
        ocr.configure(self.config.tesseract_path)
        try:
            ocr.available_languages()
        except ocr.OCRUnavailable as exc:
            warn(self, f"{exc}\n\nYou can continue, but scanning will not work until this is fixed.")
        self.accept()


class SmtpForm(QWidget):
    """Firm mail account used only for verification and password emails."""

    def __init__(self, ctx: AppContext, parent=None):
        super().__init__(parent)
        self.ctx = ctx
        s = mailer.smtp_settings(ctx)
        form = QFormLayout(self)
        self.host = QLineEdit(s["host"])
        self.host.setPlaceholderText("smtp.gmail.com or smtp.office365.com")
        self.port = QSpinBox()
        self.port.setRange(1, 65535)
        self.port.setValue(s["port"])
        self.user = QLineEdit(s["user"])
        self.password = QLineEdit()
        self.password.setEchoMode(QLineEdit.Password)
        self.password.setPlaceholderText("App password (leave blank to keep the saved one)")
        self.tls = QCheckBox("Use TLS (STARTTLS)")
        self.tls.setChecked(s["tls"])
        self.sender = QLineEdit(s["sender"])
        self.firm = QLineEdit(ctx.db.get_setting("firm_name"))
        form.addRow("Firm name", self.firm)
        form.addRow("Mail server (SMTP)", self.host)
        form.addRow("Port", self.port)
        form.addRow("Mail account", self.user)
        form.addRow("Password", self.password)
        form.addRow("", self.tls)
        form.addRow("Sender address", self.sender)
        self.test_to = QLineEdit()
        self.test_to.setPlaceholderText("Send a test email to…")
        test = QPushButton("Send test email")
        test.clicked.connect(self.send_test)
        row = QHBoxLayout()
        row.addWidget(self.test_to)
        row.addWidget(test)
        form.addRow("Test", row)
        note = QLabel("Gmail: smtp.gmail.com, port 587, and an App Password. "
                      "Outlook/Microsoft 365: smtp.office365.com, port 587. "
                      "These emails never contain client data.")
        note.setObjectName("muted")
        note.setWordWrap(True)
        form.addRow(note)

    def save(self) -> bool:
        if not self.host.text().strip() or not self.user.text().strip():
            warn(self, "Enter the mail server and mail account.")
            return False
        mailer.save_smtp_settings(self.ctx, self.host.text(), self.port.value(), self.user.text(),
                                  self.password.text() or None, self.tls.isChecked(),
                                  self.sender.text() or self.user.text())
        self.ctx.db.set_setting("firm_name", self.firm.text().strip())
        return True

    def send_test(self):
        if not self.save():
            return
        to = self.test_to.text().strip() or self.user.text().strip()
        from ..core.security import valid_email

        if not valid_email(to):
            warn(self, f"'{to}' is not an email address. In the Test box, type the email address the "
                       "test should go to (or leave it blank to send it to the mail account).")
            return
        try:
            mailer.send(self.ctx, to, f"{APP_NAME}: test email", "Email is set up correctly.")
            info(self, f"Test email sent to {to}.")
        except Exception as exc:
            error(self, f"The test email could not be sent:\n{exc}")


class SmtpDialog(QDialog):
    def __init__(self, ctx: AppContext, parent=None):
        super().__init__(parent)
        self.setWindowTitle("Email setup")
        lay = QVBoxLayout(self)
        intro = QLabel("Before creating the first Admin, set up the firm's email account. "
                       "The app uses it to send verification and password-reset emails.")
        intro.setWordWrap(True)
        lay.addWidget(intro)
        self.form = SmtpForm(ctx)
        lay.addWidget(self.form)
        bb = QDialogButtonBox(QDialogButtonBox.Save | QDialogButtonBox.Cancel)
        bb.accepted.connect(lambda: self.form.save() and self.accept())
        bb.rejected.connect(self.reject)
        lay.addWidget(bb)
        self.resize(560, 420)


class LoginDialog(QDialog):
    """Sign in, Sign up, Verify email, Forgot password."""

    def __init__(self, ctx: AppContext, users: UserService, pending_url: str | None = None, parent=None):
        super().__init__(parent)
        self.ctx, self.users = ctx, users
        self.setWindowTitle(APP_NAME)
        self.setMinimumWidth(460)
        lay = QVBoxLayout(self)
        title = QLabel(APP_NAME)
        title.setObjectName("h1")
        lay.addWidget(title)
        self.tabs = QTabWidget()
        lay.addWidget(self.tabs)
        self._build_signin()
        self._build_signup()
        self._build_verify()
        self._build_reset()
        first = users.count() == 0
        if first:
            self.tabs.setCurrentIndex(1)
            self.signup_note.setText("No users yet. Create the first account – it becomes the Admin.")
        if pending_url:
            self.handle_url(pending_url)

    # ---- tabs
    def _build_signin(self):
        w = QWidget()
        f = QFormLayout(w)
        self.si_email = QLineEdit(self.ctx.config.last_email)
        self.si_pass = QLineEdit()
        self.si_pass.setEchoMode(QLineEdit.Password)
        self.si_pass.returnPressed.connect(self.do_signin)
        btn = primary("Sign in")
        btn.clicked.connect(self.do_signin)
        forgot = QPushButton("Forgot password?")
        forgot.setFlat(True)
        forgot.clicked.connect(lambda: self.tabs.setCurrentIndex(3))
        f.addRow("Email ID", self.si_email)
        f.addRow("Password", self.si_pass)
        f.addRow(btn)
        f.addRow(forgot)
        self.tabs.addTab(w, "Sign in")

    def _build_signup(self):
        w = QWidget()
        f = QFormLayout(w)
        self.signup_note = QLabel("Your Admin must add your email under Users before you can sign up.")
        self.signup_note.setWordWrap(True)
        self.signup_note.setObjectName("muted")
        self.su_name = QLineEdit()
        self.su_email = QLineEdit()
        self.su_pass = PasswordBox()
        self.su_pass2 = QLineEdit()
        self.su_pass2.setEchoMode(QLineEdit.Password)
        btn = primary("Create account and send verification email")
        btn.clicked.connect(self.do_signup)
        f.addRow(self.signup_note)
        f.addRow("Your name", self.su_name)
        f.addRow("Email ID", self.su_email)
        f.addRow("Password", self.su_pass)
        f.addRow("Confirm password", self.su_pass2)
        f.addRow(btn)
        self.tabs.addTab(w, "Sign up")

    def _build_verify(self):
        w = QWidget()
        f = QFormLayout(w)
        note = QLabel("Click the link in the verification email. If it does not open the app, "
                      "enter the 6-digit code from the email here.")
        note.setWordWrap(True)
        note.setObjectName("muted")
        self.v_email = QLineEdit()
        self.v_code = QLineEdit()
        self.v_code.setMaxLength(6)
        btn = primary("Verify")
        btn.clicked.connect(self.do_verify)
        resend = QPushButton("Resend verification email")
        resend.clicked.connect(self.do_resend)
        f.addRow(note)
        f.addRow("Email ID", self.v_email)
        f.addRow("6-digit code", self.v_code)
        f.addRow(btn)
        f.addRow(resend)
        self.tabs.addTab(w, "Verify email")

    def _build_reset(self):
        w = QWidget()
        f = QFormLayout(w)
        self.r_email = QLineEdit()
        send = QPushButton("Send reset email")
        send.clicked.connect(self.do_send_reset)
        self.r_code = QLineEdit()
        self.r_code.setMaxLength(6)
        self.r_pass = PasswordBox()
        self.r_token = ""
        btn = primary("Set new password")
        btn.clicked.connect(self.do_reset)
        f.addRow("Email ID", self.r_email)
        f.addRow(send)
        f.addRow("6-digit code", self.r_code)
        f.addRow("New password", self.r_pass)
        f.addRow(btn)
        self.tabs.addTab(w, "Forgot password")

    # ---- actions
    def do_signin(self):
        try:
            self.users.login(self.si_email.text(), self.si_pass.text())
        except AccountError as exc:
            if str(exc) == "UNVERIFIED":
                warn(self, "Your email is not verified yet. Click the link in the verification email, "
                           "or enter the code on the Verify email tab.")
                self.v_email.setText(self.si_email.text())
                self.tabs.setCurrentIndex(2)
                return
            warn(self, str(exc))
            return
        except Exception as exc:
            error(self, exc)
            return
        self.ctx.config.last_email = self.si_email.text().strip()
        self.ctx.config.save()
        self.accept()

    def do_signup(self):
        if self.su_pass.text() != self.su_pass2.text():
            warn(self, "The two passwords do not match.")
            return
        try:
            role = self.users.signup(self.su_email.text(), self.su_pass.text(), self.su_name.text())
        except (AccountError, mailer.MailNotConfigured) as exc:
            warn(self, str(exc))
            return
        except Exception as exc:
            error(self, f"The account was created but the email could not be sent:\n{exc}\n\n"
                        "Check Email settings, then use 'Resend verification email'.")
            self.v_email.setText(self.su_email.text())
            self.tabs.setCurrentIndex(2)
            return
        info(self, f"Account created ({role}). A verification email has been sent to "
                   f"{self.su_email.text().strip()}. Click its link or enter its code to activate.")
        self.v_email.setText(self.su_email.text())
        self.si_email.setText(self.su_email.text())
        self.tabs.setCurrentIndex(2)

    def do_verify(self):
        try:
            email = self.users.verify(email=self.v_email.text(), code=self.v_code.text())
        except AccountError as exc:
            warn(self, str(exc))
            return
        info(self, f"{email} is verified. You can sign in now.")
        self.si_email.setText(email)
        self.tabs.setCurrentIndex(0)

    def do_resend(self):
        try:
            self.users.send_token(self.v_email.text(), "verify")
            info(self, "A new verification email has been sent.")
        except Exception as exc:
            warn(self, str(exc))

    def do_send_reset(self):
        try:
            self.users.request_reset(self.r_email.text())
            info(self, "A reset email has been sent. Click its link or enter its code below.")
        except Exception as exc:
            warn(self, str(exc))

    def do_reset(self):
        try:
            if self.r_token:
                email = self.users.reset_password(self.r_pass.text(), token=self.r_token)
            else:
                email = self.users.reset_password(self.r_pass.text(), email=self.r_email.text(),
                                                  code=self.r_code.text())
        except AccountError as exc:
            warn(self, str(exc))
            return
        self.r_token = ""
        info(self, "Password changed. You can sign in now.")
        self.si_email.setText(email)
        self.tabs.setCurrentIndex(0)

    def handle_url(self, url: str):
        """kycmanager://activate?token=…  or  kycmanager://reset?token=…"""
        from urllib.parse import parse_qs, urlparse

        u = urlparse(url)
        token = (parse_qs(u.query).get("token") or [""])[0]
        if not token:
            return
        if u.netloc == "activate":
            try:
                email = self.users.verify(token=token)
                info(self, f"{email} is verified. You can sign in now.")
                self.si_email.setText(email)
                self.tabs.setCurrentIndex(0)
            except AccountError as exc:
                warn(self, str(exc))
        elif u.netloc == "reset":
            self.r_token = token
            self.tabs.setCurrentIndex(3)
            info(self, "Enter your new password and click 'Set new password'.")


class LockDialog(QDialog):
    """Shown after inactivity; needs the current user's password."""

    def __init__(self, users: UserService, parent=None):
        super().__init__(parent, Qt.WindowTitleHint)
        self.users = users
        self.setWindowTitle("Locked")
        self.setModal(True)
        lay = QVBoxLayout(self)
        lay.addWidget(QLabel(f"The app was locked after inactivity.\nSigned in as {users.ctx.user_email}."))
        self.pw = QLineEdit()
        self.pw.setEchoMode(QLineEdit.Password)
        self.pw.setPlaceholderText("Password")
        self.pw.returnPressed.connect(self._unlock)
        lay.addWidget(self.pw)
        b = primary("Unlock")
        b.clicked.connect(self._unlock)
        out = QPushButton("Sign out")
        out.clicked.connect(self.reject)
        row = QHBoxLayout()
        row.addWidget(b)
        row.addWidget(out)
        lay.addLayout(row)
        self.tries = 0

    def _unlock(self):
        if self.users.check_password_again(self.pw.text()):
            self.accept()
        else:
            self.tries += 1
            self.pw.clear()
            if self.tries >= 5:
                self.reject()
            else:
                warn(self, "Wrong password.")

    def closeEvent(self, e):  # cannot close without unlocking
        e.ignore()
