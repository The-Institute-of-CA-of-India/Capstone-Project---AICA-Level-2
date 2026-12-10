import sys, os, sqlite3, json, webbrowser, time, hashlib
from datetime import datetime
from decimal import Decimal, InvalidOperation
from PyQt6.QtWidgets import (
    QApplication, QMainWindow, QWidget, QVBoxLayout, QHBoxLayout, QFormLayout,
    QLineEdit, QPushButton, QTableWidget, QTableWidgetItem, QMessageBox,
    QTabWidget, QComboBox, QDoubleSpinBox, QLabel, QTextEdit, QFileDialog,
    QHeaderView, QAbstractItemView, QDialog, QDialogButtonBox, QCheckBox
)
from PyQt6.QtCore import Qt, QThread, QTimer, pyqtSignal

APP_DIR = os.path.dirname(os.path.abspath(__file__))
DB_PATH = os.path.join(APP_DIR, "data", "challan_manager.db")
CHALLAN_DIR = os.path.join(APP_DIR, "challans")
os.makedirs(os.path.dirname(DB_PATH), exist_ok=True)
os.makedirs(CHALLAN_DIR, exist_ok=True)
PORTAL_LOGIN_URL = "https://eportal.incometax.gov.in/iec/foservices/#/login"
DEFAULT_BODY = ("Sir/Madam,\n\nPlease find attached the Income Tax Challan for your reference "
                "and necessary payment.\n\nRegards,\nAccounts Department")

def db():
    con = sqlite3.connect(DB_PATH)
    con.row_factory = sqlite3.Row
    return con

def init_db():
    with db() as con:
        con.execute("""CREATE TABLE IF NOT EXISTS clients(
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            name TEXT NOT NULL, pan TEXT NOT NULL UNIQUE,
            password TEXT DEFAULT '', mobile TEXT DEFAULT '', email TEXT DEFAULT ''
        )""")
        con.execute("""CREATE TABLE IF NOT EXISTS challans(
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            client_id INTEGER NOT NULL, tax_year TEXT NOT NULL,
            minor_head TEXT NOT NULL, tax REAL DEFAULT 0, surcharge REAL DEFAULT 0,
            cess REAL DEFAULT 0, interest REAL DEFAULT 0, penalty REAL DEFAULT 0,
            others REAL DEFAULT 0, total REAL DEFAULT 0, pdf_path TEXT DEFAULT '',
            status TEXT DEFAULT 'Draft', created_at TEXT NOT NULL,
            FOREIGN KEY(client_id) REFERENCES clients(id)
        )""")
        con.execute("""CREATE TABLE IF NOT EXISTS email_logs(
            id INTEGER PRIMARY KEY AUTOINCREMENT, challan_id INTEGER,
            recipient TEXT, subject TEXT, sent_at TEXT, status TEXT,
            FOREIGN KEY(challan_id) REFERENCES challans(id)
        )""")

def money_words(n):
    # Indian numbering, integer rupees; paise are omitted in words.
    n = int(round(float(n)))
    if n == 0: return "Zero Rupees"
    ones = ["", "One", "Two", "Three", "Four", "Five", "Six", "Seven", "Eight", "Nine",
            "Ten", "Eleven", "Twelve", "Thirteen", "Fourteen", "Fifteen", "Sixteen",
            "Seventeen", "Eighteen", "Nineteen"]
    tens = ["", "", "Twenty", "Thirty", "Forty", "Fifty", "Sixty", "Seventy", "Eighty", "Ninety"]
    def two(x):
        if x < 20: return ones[x]
        return tens[x//10] + ((" " + ones[x%10]) if x%10 else "")
    def three(x):
        return (ones[x//100] + " Hundred" + ((" " + two(x%100)) if x%100 else "")) if x>=100 else two(x)
    parts=[]
    for value, label in [(n//10000000,"Crore"),((n//100000)%100,"Lakh"),((n//1000)%100,"Thousand"),((n//100)%10,"Hundred")]:
        if value:
            parts.append((three(value) if label in ("Crore","Lakh","Thousand") and value < 1000 else two(value)) + " " + label)
    rem=n%100
    if rem: parts.append(two(rem))
    return " ".join(parts) + " Rupees"

class PortalWorker(QThread):
    """Runs a visible browser session: auto-fills PAN + password on the Income Tax portal,
    then watches for the challan PDF the user downloads and hands it back to the app.
    OTP / CAPTCHA and the challan form itself stay manual."""
    status = pyqtSignal(str)
    downloaded = pyqtSignal(int, str)   # challan_id, temp pdf path
    failed = pyqtSignal(str)

    def __init__(self, pan, password, challan_id):
        super().__init__()
        self.pan, self.password, self.challan_id = pan, password, challan_id
        self._stop = False
        self._proc = None

    def stop(self):
        self._stop = True

    def _launch(self, p):
        args = ["--start-maximized", "--disable-blink-features=AutomationControlled"]
        for channel in ("chrome", "msedge"):          # prefer the real installed browser
            try:
                return p.chromium.launch(headless=False, channel=channel, args=args)
            except Exception:
                continue
        return p.chromium.launch(headless=False, args=args)  # bundled Chromium fallback

    def _start_real_chrome(self):
        """Start the installed Chrome/Edge as a normal browser (no automation flags) with a debug port,
        so the portal's bot protection sees an ordinary browser. Returns the port or None."""
        import subprocess, socket, shutil
        cands = [r"C:\Program Files\Google\Chrome\Application\chrome.exe",
                 r"C:\Program Files (x86)\Google\Chrome\Application\chrome.exe",
                 os.path.expandvars(r"%LOCALAPPDATA%\Google\Chrome\Application\chrome.exe"),
                 r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe",
                 r"C:\Program Files\Microsoft\Edge\Application\msedge.exe",
                 shutil.which("chrome"), shutil.which("google-chrome"), shutil.which("msedge")]
        exe = next((c for c in cands if c and os.path.exists(c)), None)
        if not exe:
            return None
        with socket.socket() as sk:
            sk.bind(("127.0.0.1", 0)); port = sk.getsockname()[1]
        profile = os.path.join(APP_DIR, "data", "chrome_profile")
        os.makedirs(profile, exist_ok=True)
        self._proc = subprocess.Popen([exe, f"--remote-debugging-port={port}", f"--user-data-dir={profile}",
                                       "--no-first-run", "--no-default-browser-check", "about:blank"])
        end = time.time() + 25
        while time.time() < end:
            try:
                with socket.create_connection(("127.0.0.1", port), timeout=1):
                    return port
            except OSError:
                time.sleep(0.5)
        return None

    def _on_download(self, d):
        try:
            tmp = os.path.join(CHALLAN_DIR, f"_tmp_{self.challan_id}_{datetime.now():%H%M%S%f}.pdf")
            d.save_as(tmp)
            with open(tmp, "rb") as f:
                is_pdf = f.read(4) == b"%PDF"
            if not is_pdf:
                os.remove(tmp)
                self.status.emit("A non-PDF file was downloaded and ignored.")
                return
            self.downloaded.emit(self.challan_id, tmp)
        except Exception as e:
            self.status.emit(f"Could not capture download: {e}")

    def _first_visible(self, page, selectors, timeout=45000):
        """Return the first locator (from a list of selectors) that becomes visible."""
        end = datetime.now().timestamp() + timeout / 1000
        while datetime.now().timestamp() < end:
            for sel in selectors:
                try:
                    loc = page.locator(sel).first
                    if loc.is_visible():
                        return loc
                except Exception:
                    pass
            page.wait_for_timeout(400)
        raise TimeoutError("none of these fields appeared: " + ", ".join(selectors))

    def _type_into(self, page, loc, text):
        # Angular forms only register real key events, so click + type instead of fill()
        loc.click()
        loc.press("Control+A"); loc.press("Delete")
        loc.press_sequentially(text, delay=60)
        page.wait_for_timeout(300)

    def _click_continue(self, page, field):
        btn = page.get_by_role("button", name="Continue")
        try:
            btn.first.wait_for(state="visible", timeout=8000)
            page.wait_for_timeout(500)
            btn.first.click(timeout=8000)
        except Exception:
            field.press("Enter")      # fallback if the button is not clickable

    def _dump_debug(self, page):
        try:
            d = os.path.join(APP_DIR, "data", "debug"); os.makedirs(d, exist_ok=True)
            stamp = datetime.now().strftime("%H%M%S")
            page.screenshot(path=os.path.join(d, f"login_{stamp}.png"))
            info = page.evaluate("""() => ({url: location.href, title: document.title,
                iframes: document.querySelectorAll('iframe').length,
                inputs: [...document.querySelectorAll('input')].map(i => ({id:i.id,name:i.name,type:i.type,
                    placeholder:i.placeholder,fc:i.getAttribute('formcontrolname'),visible:!!i.offsetParent}))})""")
            with open(os.path.join(d, f"login_{stamp}.json"), "w", encoding="utf-8") as f:
                json.dump(info, f, indent=2)
            return d
        except Exception:
            return ""

    def _login(self, page):
        self.status.emit("Loading Income Tax portal...")
        page.goto(PORTAL_LOGIN_URL, wait_until="domcontentloaded", timeout=60000)
        try: page.wait_for_load_state("networkidle", timeout=20000)
        except Exception: pass

        self.status.emit("Entering PAN...")
        pan_box = self._first_visible(page, [
            "#panAdhaarUserId", "input[name='panAdhaarUserId']",
            "input[formcontrolname='panAdhaarUserId']", "input[type='text']:visible"])
        self._type_into(page, pan_box, self.pan)
        self._click_continue(page, pan_box)

        self.status.emit("Entering password...")
        pw_box = self._first_visible(page, [
            "#loginPasswordField", "input[type='password']", "input[formcontrolname='password']"], timeout=30000)
        try:   # mandatory "secure access message" tick-box (Angular Material hides the real input)
            page.locator(".mat-checkbox-inner-container").first.click(timeout=5000)
        except Exception:
            try: page.get_by_role("checkbox").first.check(force=True, timeout=5000)
            except Exception: pass
        self._type_into(page, pw_box, self.password)
        self._click_continue(page, pw_box)
        try:   # "already logged in elsewhere" screen
            page.get_by_role("button", name="Login Here").click(timeout=6000)
        except Exception:
            pass

    def run(self):
        try:
            from playwright.sync_api import sync_playwright
        except ImportError:
            self.failed.emit("Playwright is not installed.\nRun:  pip install playwright   then   playwright install chromium")
            return
        try:
            with sync_playwright() as p:
                browser = None
                port = self._start_real_chrome()
                if port:
                    try:
                        browser = p.chromium.connect_over_cdp(f"http://127.0.0.1:{port}")
                        ctx = browser.contexts[0]
                        page = ctx.pages[0] if ctx.pages else ctx.new_page()
                    except Exception:
                        browser = None
                if browser is None:                      # fallback: Playwright-launched browser
                    browser = self._launch(p)
                    ctx = browser.new_context(accept_downloads=True, no_viewport=True)
                    page = ctx.new_page()
                ctx.on("page", lambda pg: pg.on("download", self._on_download))
                for pg in ctx.pages:
                    pg.on("download", self._on_download)
                try:
                    self._login(page)
                    self.status.emit("PAN and password submitted. Complete OTP/CAPTCHA in the browser if asked, "
                                     "then open e-Pay Tax, fill the challan and download the PDF. "
                                     "The PDF will be captured automatically.")
                except Exception as e:
                    d = self._dump_debug(page)
                    self.status.emit(f"Auto-fill stopped: {type(e).__name__}: {str(e)[:200]}. "
                                     "Finish login manually in the browser; PDF capture is still active."
                                     + (f" Diagnostics saved in {d}" if d else ""))
                while not self._stop and browser.is_connected() and ctx.pages:
                    try:
                        ctx.pages[-1].wait_for_timeout(500)
                    except Exception:
                        break
                try: browser.close()
                except Exception: pass
                if getattr(self, '_proc', None):
                    try: self._proc.terminate()
                    except Exception: pass
        except Exception as e:
            self.failed.emit(f"Browser session error: {e}")

class ClientDialog(QDialog):
    def __init__(self, parent=None, row=None):
        super().__init__(parent)
        self.setWindowTitle("Client Details")
        self.setMinimumWidth(420)
        self.row = row
        layout=QVBoxLayout(self); form=QFormLayout()
        self.name=QLineEdit(); self.pan=QLineEdit(); self.pan.setMaxLength(10)
        self.password=QLineEdit(); self.password.setEchoMode(QLineEdit.EchoMode.Password)
        self.show=QCheckBox("Show password")
        self.show.toggled.connect(lambda v: self.password.setEchoMode(QLineEdit.EchoMode.Normal if v else QLineEdit.EchoMode.Password))
        self.mobile=QLineEdit(); self.email=QLineEdit()
        for label, widget in [("Client Name",self.name),("PAN",self.pan),("Password",self.password),("Mobile",self.mobile),("Email ID",self.email)]:
            form.addRow(label,widget)
        form.addRow("",self.show); layout.addLayout(form)
        buttons=QDialogButtonBox(QDialogButtonBox.StandardButton.Save|QDialogButtonBox.StandardButton.Cancel)
        buttons.accepted.connect(self.accept); buttons.rejected.connect(self.reject); layout.addWidget(buttons)
        if row:
            self.name.setText(row["name"]); self.pan.setText(row["pan"])
            self.password.setText(row["password"] or ""); self.mobile.setText(row["mobile"] or "")
            self.email.setText(row["email"] or "")
    def values(self):
        return [self.name.text().strip(), self.pan.text().strip().upper(),
                self.password.text(), self.mobile.text().strip(), self.email.text().strip()]

class MainWindow(QMainWindow):
    def __init__(self):
        super().__init__()
        self.setWindowTitle("Income Tax Challan Manager")
        self.resize(1180, 760)
        self.current_pdf = ""
        self.worker = None
        self.watch_timer = QTimer(self); self.watch_timer.timeout.connect(self.poll_downloads)
        self.watch_cid = None
        tabs=self.tabs=QTabWidget(); self.setCentralWidget(tabs)
        self.client_tab=QWidget(); self.challan_tab=QWidget(); self.email_tab=QWidget()
        tabs.addTab(self.client_tab,"Client Master")
        tabs.addTab(self.challan_tab,"Challan Entry")
        tabs.addTab(self.email_tab,"Email & Gmail")
        self.build_clients(); self.build_challan(); self.build_email()
        self.refresh_clients(); self.refresh_challan_clients()

    def closeEvent(self, e):
        if self.worker and self.worker.isRunning():
            self.worker.stop(); self.worker.wait(8000)
        super().closeEvent(e)

    def build_clients(self):
        layout=QVBoxLayout(self.client_tab)
        top=QHBoxLayout(); title=QLabel("Client Master"); title.setStyleSheet("font-size:20px;font-weight:bold")
        self.client_search=QLineEdit(); self.client_search.setPlaceholderText("Search by name or PAN...")
        self.client_search.textChanged.connect(self.refresh_clients)
        add=QPushButton("Add Client"); add.clicked.connect(self.add_client)
        edit=QPushButton("Edit Selected"); edit.clicked.connect(self.edit_client)
        delete=QPushButton("Delete Selected"); delete.clicked.connect(self.delete_client)
        top.addWidget(title); top.addStretch(); top.addWidget(self.client_search); top.addWidget(add); top.addWidget(edit); top.addWidget(delete)
        layout.addLayout(top)
        self.client_table=QTableWidget(0,5)
        self.client_table.setHorizontalHeaderLabels(["Name","PAN","Password","Mobile","Email ID"])
        self.client_table.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeMode.Stretch)
        self.client_table.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        self.client_table.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        layout.addWidget(self.client_table)
        note=QLabel("Passwords are displayed masked in the list. Protect this Windows user account and application folder.")
        note.setStyleSheet("color:#666"); layout.addWidget(note)

    def refresh_clients(self):
        q=self.client_search.text().strip() if hasattr(self,"client_search") else ""
        with db() as con:
            rows=con.execute("SELECT * FROM clients WHERE name LIKE ? OR pan LIKE ? ORDER BY name",(f"%{q}%",f"%{q}%")).fetchall()
        self.client_table.setRowCount(0)
        for r in rows:
            i=self.client_table.rowCount(); self.client_table.insertRow(i)
            vals=[r["name"],r["pan"],"••••••••" if r["password"] else "",r["mobile"],r["email"]]
            for c,v in enumerate(vals):
                item=QTableWidgetItem(str(v or "")); item.setData(Qt.ItemDataRole.UserRole,r["id"])
                self.client_table.setItem(i,c,item)

    def selected_client_id(self):
        row=self.client_table.currentRow()
        if row<0: return None
        return self.client_table.item(row,0).data(Qt.ItemDataRole.UserRole)

    def add_client(self):
        dlg=ClientDialog(self)
        if dlg.exec():
            vals=dlg.values()
            if not vals[0] or len(vals[1])!=10:
                QMessageBox.warning(self,"Validation","Enter client name and a valid 10-character PAN."); return
            try:
                with db() as con: con.execute("INSERT INTO clients(name,pan,password,mobile,email) VALUES(?,?,?,?,?)",vals)
                self.refresh_clients(); self.refresh_challan_clients()
            except sqlite3.IntegrityError:
                QMessageBox.warning(self,"Duplicate PAN","A client with this PAN already exists.")

    def edit_client(self):
        cid=self.selected_client_id()
        if not cid: QMessageBox.information(self,"Select Client","Please select a client."); return
        with db() as con: row=con.execute("SELECT * FROM clients WHERE id=?",(cid,)).fetchone()
        dlg=ClientDialog(self,row)
        if dlg.exec():
            vals=dlg.values()
            if not vals[0] or len(vals[1])!=10:
                QMessageBox.warning(self,"Validation","Enter client name and a valid 10-character PAN."); return
            try:
                with db() as con: con.execute("UPDATE clients SET name=?,pan=?,password=?,mobile=?,email=? WHERE id=?",(*vals,cid))
                self.refresh_clients(); self.refresh_challan_clients()
            except sqlite3.IntegrityError:
                QMessageBox.warning(self,"Duplicate PAN","Another client already uses this PAN.")

    def delete_client(self):
        cid=self.selected_client_id()
        if not cid: QMessageBox.information(self,"Select Client","Please select a client."); return
        ans=QMessageBox.question(self,"Delete Client","Delete this client? Existing challan records may prevent deletion.")
        if ans==QMessageBox.StandardButton.Yes:
            try:
                with db() as con: con.execute("DELETE FROM clients WHERE id=?",(cid,))
                self.refresh_clients(); self.refresh_challan_clients()
            except sqlite3.IntegrityError:
                QMessageBox.warning(self,"Cannot Delete","This client has challan records. Keep the client record.")

    def build_challan(self):
        layout=QVBoxLayout(self.challan_tab)
        title=QLabel("Challan Entry"); title.setStyleSheet("font-size:20px;font-weight:bold"); layout.addWidget(title)
        form=QFormLayout()
        self.ch_client=QComboBox(); self.tax_year=QComboBox()
        self.tax_year.addItems(["2026-27","2027-28","2025-26","2024-25"])
        self.minor=QComboBox(); self.minor.addItem("100 - Advance Tax","100"); self.minor.addItem("300 - Self-Assessment Tax","300")
        form.addRow("Client",self.ch_client); form.addRow("Tax Year",self.tax_year); form.addRow("Type of Payment (Minor Head)",self.minor)
        layout.addLayout(form)
        self.amounts={}
        amount_form=QFormLayout()
        for key,label in [("tax","(a) Tax"),("surcharge","(b) Surcharge"),("cess","(c) Cess"),("interest","(d) Interest"),("penalty","(e) Penalty"),("others","(f) Others")]:
            spin=QDoubleSpinBox(); spin.setMaximum(99999999999.99); spin.setDecimals(2); spin.setPrefix("₹ "); spin.valueChanged.connect(self.update_total)
            self.amounts[key]=spin; amount_form.addRow(label,spin)
        layout.addLayout(amount_form)
        self.total_label=QLabel("Total: ₹ 0.00"); self.total_label.setStyleSheet("font-size:16px;font-weight:bold")
        self.words_label=QLabel("In words: Zero Rupees"); self.words_label.setWordWrap(True)
        layout.addWidget(self.total_label); layout.addWidget(self.words_label)
        buttons=QHBoxLayout()
        buttons.setSpacing(8)
        save=QPushButton("Save as Draft"); save.clicked.connect(self.save_challan)
        manual_btn=QPushButton("Open Portal Manually"); manual_btn.clicked.connect(self.open_portal)
        copy_pan=QPushButton("Copy PAN"); copy_pan.clicked.connect(lambda: self.copy_cred("pan"))
        copy_pw=QPushButton("Copy Password (clears in 30s)"); copy_pw.clicked.connect(lambda: self.copy_cred("password"))
        self.watch_btn=QPushButton("Watch Downloads Folder for Challan PDF"); self.watch_btn.setCheckable(True)
        self.watch_btn.toggled.connect(self.set_watch)
        for btn in (save, manual_btn, copy_pan, copy_pw, self.watch_btn):
            buttons.addWidget(btn)
        layout.addLayout(buttons)
        self.portal_status=QLabel("Select a saved challan. Click Open Portal Manually to open the portal."); self.portal_status.setWordWrap(True); layout.addWidget(self.portal_status)
        self.challan_table=QTableWidget(0,7); self.challan_table.setHorizontalHeaderLabels(["ID","Client","Tax Year","Minor Head","Total","Status","PDF"])
        self.challan_table.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeMode.Stretch)
        self.challan_table.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        layout.addWidget(QLabel("Saved Challans")); layout.addWidget(self.challan_table)
        bottom=QHBoxLayout()
        edit_challan=QPushButton("Edit Challan"); edit_challan.clicked.connect(self.edit_selected_challan)
        attach=QPushButton("Attach Downloaded Challan PDF"); attach.clicked.connect(self.attach_pdf)
        delete_draft=QPushButton("Delete Selected Draft"); delete_draft.clicked.connect(self.delete_draft)
        delete_draft.setObjectName("dangerButton")
        bottom.addWidget(edit_challan); bottom.addWidget(attach); bottom.addWidget(delete_draft); bottom.addStretch(); layout.addLayout(bottom)
        self.challan_table.itemSelectionChanged.connect(self.load_selected_challan)
        self.challan_table.cellClicked.connect(self.challan_cell_clicked)
        self.editing_challan_id = None
        self.set_challan_form_enabled(True)

    def refresh_challan_clients(self):
        if not hasattr(self,"ch_client"): return
        self.ch_client.clear()
        with db() as con: rows=con.execute("SELECT id,name,pan FROM clients ORDER BY name").fetchall()
        for r in rows: self.ch_client.addItem(f'{r["name"]} ({r["pan"]})',r["id"])
        self.refresh_challans()

    def update_total(self):
        total=sum(x.value() for x in self.amounts.values())
        self.total_label.setText(f"Total: ₹ {total:,.2f}")
        self.words_label.setText("In words: "+money_words(total))

    def save_challan(self):
        cid=self.ch_client.currentData()
        if not cid:
            QMessageBox.warning(self,"Client Required","Please add/select a client first.")
            return
        vals={k:v.value() for k,v in self.amounts.items()}
        total=sum(vals.values())
        if total<=0:
            QMessageBox.warning(self,"Amount Required","Enter an amount greater than zero.")
            return

        if self.editing_challan_id is not None:
            challan_id = self.editing_challan_id
            with db() as con:
                row = con.execute("SELECT status FROM challans WHERE id=?", (challan_id,)).fetchone()
                if not row:
                    QMessageBox.warning(self, "Cannot Update", "The selected challan record no longer exists.")
                    self.editing_challan_id = None
                    self.set_challan_form_enabled(False)
                    return
                # Any saved challan can be corrected. If a PDF was attached or an
                # email was sent, reset the record to Draft because the old PDF may
                # no longer match the corrected amounts.
                con.execute("""UPDATE challans SET client_id=?, tax_year=?, minor_head=?,
                    tax=?, surcharge=?, cess=?, interest=?, penalty=?, others=?, total=?,
                    status='Draft', pdf_path=NULL
                    WHERE id=?""",
                    (cid,self.tax_year.currentText(),self.minor.currentData(),
                     vals["tax"],vals["surcharge"],vals["cess"],vals["interest"],
                     vals["penalty"],vals["others"],total,challan_id))
            self.editing_challan_id = None
            self.set_challan_form_enabled(False)
            self.refresh_challans()
            QMessageBox.information(self,"Updated",f"Challan #{challan_id} updated successfully. Its status has been reset to Draft and the previous PDF attachment has been cleared. Entry fields are locked again.")
            return

        with db() as con:
            cur=con.execute("""INSERT INTO challans(client_id,tax_year,minor_head,tax,surcharge,cess,interest,penalty,others,total,status,created_at)
            VALUES(?,?,?,?,?,?,?,?,?,?,?,?)""",(cid,self.tax_year.currentText(),self.minor.currentData(),vals["tax"],vals["surcharge"],vals["cess"],vals["interest"],vals["penalty"],vals["others"],total,"Draft",datetime.now().isoformat(timespec="seconds")))
            self.last_challan_id=cur.lastrowid
        self.refresh_challans()
        self.set_challan_form_enabled(False)
        QMessageBox.information(self,"Saved","Challan saved as Draft. The entry fields are now locked. Select the draft and click Edit Challan to make corrections.")

    def refresh_challans(self):
        if not hasattr(self,"challan_table"):
            return
        with db() as con:
            rows=con.execute("""SELECT c.*,cl.name FROM challans c JOIN clients cl ON cl.id=c.client_id ORDER BY c.id DESC""").fetchall()
        self.challan_table.setRowCount(0)
        for r in rows:
            i=self.challan_table.rowCount()
            self.challan_table.insertRow(i)
            vals=[r["id"],r["name"],r["tax_year"],r["minor_head"],f'₹ {r["total"]:,.2f}',r["status"],os.path.basename(r["pdf_path"]) if r["pdf_path"] else ""]
            for c,v in enumerate(vals):
                item=QTableWidgetItem(str(v))
                item.setData(Qt.ItemDataRole.UserRole,r["id"])
                if c == 0:
                    item.setForeground(Qt.GlobalColor.blue)
                    font = item.font()
                    font.setUnderline(True)
                    item.setFont(font)
                    item.setToolTip("Click to open attached challan PDF, or load the draft for review.")
                self.challan_table.setItem(i,c,item)

    def set_challan_form_enabled(self, enabled):
        widgets = [self.ch_client, self.tax_year, self.minor, *self.amounts.values()]
        for widget in widgets:
            widget.setEnabled(enabled)
        if hasattr(self, "editing_challan_id") and self.editing_challan_id is not None:
            self.portal_status.setText(f"Editing saved challan #{self.editing_challan_id}. Save as Draft to update it.")
        elif not enabled:
            self.portal_status.setText("Challan fields are locked. Select any saved challan and click Edit Challan to make corrections.")

    def load_challan_into_form(self, challan_id):
        with db() as con:
            r = con.execute("SELECT * FROM challans WHERE id=?", (challan_id,)).fetchone()
        if not r:
            return
        self.ch_client.setCurrentIndex(self.ch_client.findData(r["client_id"]))
        self.tax_year.setCurrentText(r["tax_year"])
        self.minor.setCurrentIndex(max(0, self.minor.findData(str(r["minor_head"]))))
        for key in ("tax", "surcharge", "cess", "interest", "penalty", "others"):
            self.amounts[key].setValue(float(r[key] or 0))
        self.update_total()

    def challan_cell_clicked(self, row, column):
        if column != 0:
            return
        item = self.challan_table.item(row, 0)
        if not item:
            return
        challan_id = int(item.text())
        with db() as con:
            r = con.execute("SELECT pdf_path,status FROM challans WHERE id=?", (challan_id,)).fetchone()
        if not r:
            return
        if r["pdf_path"] and os.path.exists(r["pdf_path"]):
            try:
                from PyQt6.QtGui import QDesktopServices
                from PyQt6.QtCore import QUrl
                QDesktopServices.openUrl(QUrl.fromLocalFile(os.path.abspath(r["pdf_path"])))
            except Exception as e:
                QMessageBox.warning(self, "Open Challan", f"Could not open PDF: {e}")
        else:
            self.load_challan_into_form(challan_id)
            QMessageBox.information(self, "Challan Loaded", f"Challan #{challan_id} loaded. Click Edit Challan to make corrections.")

    def selected_challan_id(self):
        row=self.challan_table.currentRow()
        if row<0: return None
        return int(self.challan_table.item(row,0).text())

    def load_selected_challan(self):
        cid=self.selected_challan_id()
        if not cid:
            return
        self.prefill_email(cid)
        if self.editing_challan_id is None:
            self.set_challan_form_enabled(False)

    def prefill_email(self,cid):
        with db() as con: r=con.execute("SELECT client_id,tax_year,pdf_path FROM challans WHERE id=?",(cid,)).fetchone()
        if not r: return
        self.current_pdf=r["pdf_path"] or ""; self.email_challan_id=cid
        self.email_subject.setText(f'Income Tax Challan – Tax Year {r["tax_year"]}')
        self.email_body.setPlainText(DEFAULT_BODY)
        self.email_challan_label.setText(os.path.basename(self.current_pdf) if self.current_pdf else "No PDF attached yet")
        self.refresh_email_client(r["client_id"])

    def edit_selected_challan(self):
        challan_id = self.selected_challan_id()
        if not challan_id:
            QMessageBox.information(self, "Select Challan", "Select a challan first.")
            return
        with db() as con:
            r = con.execute("SELECT status FROM challans WHERE id=?", (challan_id,)).fetchone()
        if not r:
            QMessageBox.warning(self, "Not Found", "Selected challan was not found.")
            return
        self.load_challan_into_form(challan_id)
        self.editing_challan_id = challan_id
        self.set_challan_form_enabled(True)
        self.portal_status.setText(f"Editing saved challan #{challan_id}. Save as Draft to update the same record. If saved, its previous PDF attachment/status will be cleared.")
        self.ch_client.setFocus()

    def delete_draft(self):
        challan_id = self.selected_challan_id()
        if not challan_id:
            QMessageBox.information(self, "Select Draft", "Please select a saved draft first.")
            return

        with db() as con:
            record = con.execute(
                "SELECT status, pdf_path FROM challans WHERE id=?", (challan_id,)
            ).fetchone()

        if not record:
            QMessageBox.warning(self, "Not Found", "The selected challan record was not found.")
            return

        if record["status"] != "Draft":
            QMessageBox.warning(
                self, "Cannot Delete",
                "Only challans with Draft status can be deleted. Attached or emailed challans are protected."
            )
            return

        answer = QMessageBox.question(
            self, "Confirm Delete",
            "Permanently delete the selected draft?",
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
            QMessageBox.StandardButton.No
        )
        if answer != QMessageBox.StandardButton.Yes:
            return

        with db() as con:
            con.execute("DELETE FROM challans WHERE id=?", (challan_id,))

        self.current_pdf = ""
        self.email_challan_id = None
        self.editing_challan_id = None
        self.set_challan_form_enabled(False)
        self.email_challan_label.setText("No PDF attached")
        self.refresh_challans()
        QMessageBox.information(self, "Draft Deleted", "The selected draft has been deleted.")

    def attach_pdf_file(self,cid,src):
        import shutil
        dest=os.path.join(CHALLAN_DIR,f"challan_{cid}.pdf")
        if os.path.abspath(src)!=os.path.abspath(dest): shutil.copy2(src,dest)
        with db() as con: con.execute("UPDATE challans SET pdf_path=?,status=? WHERE id=?",(dest,"Challan PDF Attached",cid))
        self.refresh_challans(); self.prefill_email(cid)
        return dest

    def attach_pdf(self):
        cid=self.selected_challan_id()
        if not cid: QMessageBox.information(self,"Select Challan","Select a saved challan first."); return
        path,_=QFileDialog.getOpenFileName(self,"Select downloaded challan PDF","","PDF Files (*.pdf)")
        if not path: return
        self.attach_pdf_file(cid,path)
        QMessageBox.information(self,"Attached","PDF attached to this challan record.")

    # ---------- Downloaded challan PDF handling ----------
    def on_portal_download(self,cid,tmp_path,delete_src=True):
        try:
            dest=os.path.join(CHALLAN_DIR,f"challan_{cid}.pdf")
            def h(path):
                with open(path,"rb") as f: return hashlib.md5(f.read()).hexdigest()
            if os.path.exists(dest) and h(dest)==h(tmp_path): return   # same PDF already attached
            dest=self.attach_pdf_file(cid,tmp_path)
        except Exception as e:
            QMessageBox.critical(self,"Attach Error",str(e)); return
        finally:
            if delete_src:
                try: os.remove(tmp_path)
                except OSError: pass
        self.portal_status.setText(f"Challan PDF captured and attached to challan #{cid}: {os.path.basename(dest)}. "
                                   "Review it on the 'Email & Gmail' tab and click Verify & Send.")
        self.tabs.setCurrentWidget(self.email_tab); self.raise_(); self.activateWindow()

    def copy_cred(self,field):
        cid=self.selected_challan_id()
        if not cid: QMessageBox.information(self,"Select Challan","Select a saved challan first."); return
        with db() as con:
            r=con.execute("SELECT cl.pan,cl.password FROM challans c JOIN clients cl ON cl.id=c.client_id WHERE c.id=?",(cid,)).fetchone()
        val=(r[field] if r else "") or ""
        if not val: QMessageBox.warning(self,"Missing","No "+field+" saved for this client."); return
        cb=QApplication.clipboard(); cb.setText(val)
        if field=="password":
            QTimer.singleShot(30000,lambda: cb.clear() if cb.text()==val else None)
            self.portal_status.setText("Password copied. Paste it with Ctrl+V; clipboard clears in 30 seconds.")
        else:
            self.portal_status.setText("PAN copied. Paste it with Ctrl+V.")

    def set_watch(self,on):
        if not on:
            self.watch_timer.stop(); return
        cid=self.selected_challan_id() or self.watch_cid
        if not cid:
            QMessageBox.information(self,"Select Challan","Select a saved challan first."); self.watch_btn.setChecked(False); return
        self.watch_cid=cid; self.watch_start=time.time()-1; self.watch_sizes={}; self.watch_done=set()
        self.watch_timer.start(2000)
        self.portal_status.setText(self.portal_status.text()+"  [Watching your Downloads folder for the challan PDF]")

    def poll_downloads(self):
        d=os.path.join(os.path.expanduser("~"),"Downloads")
        try: names=os.listdir(d)
        except OSError: return
        for n in names:
            if not n.lower().endswith(".pdf"): continue
            path=os.path.join(d,n)
            if path in self.watch_done: continue
            try: st=os.stat(path)
            except OSError: continue
            if st.st_mtime<self.watch_start: continue
            if st.st_size==0 or self.watch_sizes.get(path)!=st.st_size:
                self.watch_sizes[path]=st.st_size; continue      # wait until the size is stable
            try:
                with open(path,"rb") as f: ok=f.read(4)==b"%PDF"
            except OSError: continue
            self.watch_done.add(path)
            if ok: self.on_portal_download(self.watch_cid,path,delete_src=False)

    def open_portal(self):
        webbrowser.open("https://www.incometax.gov.in/iec/foportal/")
        QMessageBox.information(self,"Portal Opened","The portal has been opened in your default browser (manual login, no PDF capture). Use the Auto-Login button for automatic PAN/password entry and PDF capture.")

    def build_email(self):
        layout=QVBoxLayout(self.email_tab)
        title=QLabel("Gmail – Email Verification"); title.setStyleSheet("font-size:20px;font-weight:bold"); layout.addWidget(title)
        form=QFormLayout()
        self.email_client=QComboBox(); self.email_client.currentIndexChanged.connect(self.email_client_changed)
        self.email_to=QLineEdit(); self.email_subject=QLineEdit("Income Tax Challan")
        self.email_body=QTextEdit(); self.email_body.setPlainText(DEFAULT_BODY)
        form.addRow("Client",self.email_client); form.addRow("To",self.email_to); form.addRow("Subject",self.email_subject); form.addRow("Message",self.email_body)
        layout.addLayout(form)
        self.email_challan_label=QLabel("No PDF attached"); layout.addWidget(self.email_challan_label)
        buttons=QHBoxLayout()
        auth=QPushButton("Connect Gmail (OAuth)"); auth.clicked.connect(self.connect_gmail)
        send=QPushButton("Verify & Send Email"); send.clicked.connect(self.send_email)
        buttons.addWidget(auth); buttons.addStretch(); buttons.addWidget(send); layout.addLayout(buttons)
        self.gmail_status=QLabel("Gmail not connected. Add Google OAuth Desktop credentials as credentials.json.")
        self.gmail_status.setWordWrap(True); layout.addWidget(self.gmail_status)
        self.email_challan_id=None

    def refresh_email_client(self, client_id=None):
        self.email_client.blockSignals(True); self.email_client.clear()
        with db() as con: rows=con.execute("SELECT id,name,email FROM clients ORDER BY name").fetchall()
        for r in rows: self.email_client.addItem(r["name"],(r["id"],r["email"]))
        if client_id is not None:
            idx=self.email_client.findData((client_id, next((r["email"] for r in rows if r["id"]==client_id),"")))
            if idx>=0: self.email_client.setCurrentIndex(idx)
        self.email_client.blockSignals(False); self.email_client_changed()

    def email_client_changed(self):
        data=self.email_client.currentData()
        if data: self.email_to.setText(data[1] or "")

    def gmail_service(self):
        from google.oauth2.credentials import Credentials
        from google_auth_oauthlib.flow import InstalledAppFlow
        from google.auth.transport.requests import Request
        from googleapiclient.discovery import build
        scopes=["https://www.googleapis.com/auth/gmail.send"]
        token_path=os.path.join(APP_DIR,"token.json")
        creds=None
        if os.path.exists(token_path): creds=Credentials.from_authorized_user_file(token_path,scopes)
        if creds and creds.expired and creds.refresh_token:
            try: creds.refresh(Request())
            except Exception:
                creds=None
                try: os.remove(token_path)
                except OSError: pass
        if not creds or not creds.valid:
            cred_path=os.path.join(APP_DIR,"credentials.json")
            if not os.path.exists(cred_path):
                raise FileNotFoundError("credentials.json not found. Create a Google OAuth Desktop app and place credentials.json beside main.py.")
            flow=InstalledAppFlow.from_client_secrets_file(cred_path,scopes)
            creds=flow.run_local_server(port=0)
            with open(token_path,"w",encoding="utf-8") as f: f.write(creds.to_json())
        return build("gmail","v1",credentials=creds)

    def connect_gmail(self):
        try:
            self._gmail=self.gmail_service()
            self.gmail_status.setText("Gmail connected successfully through Google OAuth.")
            QMessageBox.information(self,"Gmail Connected","Gmail authorization completed.")
        except Exception as e:
            QMessageBox.critical(self,"Gmail Connection",str(e))

    def send_email(self):
        cid=self.email_challan_id
        if not cid:
            QMessageBox.warning(self,"Select Challan","First select a challan and attach its downloaded PDF."); return
        if not self.current_pdf or not os.path.exists(self.current_pdf):
            QMessageBox.warning(self,"PDF Missing","Attach the downloaded challan PDF first."); return
        to=self.email_to.text().strip()
        if not to or "@" not in to:
            QMessageBox.warning(self,"Email Required","Enter a valid recipient email address."); return
        confirm=QMessageBox.question(self,"Final Email Verification",f"Send this email to {to} with {os.path.basename(self.current_pdf)} attached?")
        if confirm!=QMessageBox.StandardButton.Yes: return
        try:
            import base64
            from email.message import EmailMessage
            service=getattr(self,"_gmail",None) or self.gmail_service()
            msg=EmailMessage(); msg["To"]=to; msg["Subject"]=self.email_subject.text().strip()
            msg.set_content(self.email_body.toPlainText())
            with open(self.current_pdf,"rb") as f: data=f.read()
            msg.add_attachment(data,maintype="application",subtype="pdf",filename=os.path.basename(self.current_pdf))
            raw=base64.urlsafe_b64encode(msg.as_bytes()).decode()
            result=service.users().messages().send(userId="me",body={"raw":raw}).execute()
            with db() as con:
                con.execute("INSERT INTO email_logs(challan_id,recipient,subject,sent_at,status) VALUES(?,?,?,?,?)",
                    (cid,to,self.email_subject.text().strip(),datetime.now().isoformat(timespec="seconds"),"Sent; Gmail message ID "+result.get("id","")))
                con.execute("UPDATE challans SET status='Email Sent' WHERE id=?",(cid,))
            self.refresh_challans()
            QMessageBox.information(self,"Email Sent","Email submitted to Gmail successfully.")
        except Exception as e:
            QMessageBox.critical(self,"Email Error",str(e))

def main():
    init_db()
    app=QApplication(sys.argv)
    app.setStyle("Fusion")
    app.setStyleSheet("""
        QWidget {
            font-family: "Segoe UI";
            font-size: 10pt;
            color: #203047;
            background-color: #f2f6fc;
        }
        QMainWindow { background-color: #eaf1f9; }
        QTabWidget::pane {
            background: #ffffff;
            border: 1px solid #cbd8e8;
            border-radius: 8px;
            top: -1px;
        }
        QTabBar::tab {
            background: #d8e7f6;
            color: #17466f;
            padding: 11px 24px;
            margin-right: 3px;
            border-top-left-radius: 7px;
            border-top-right-radius: 7px;
            font-weight: 600;
        }
        QTabBar::tab:selected {
            background: #155b91;
            color: #ffffff;
        }
        QPushButton {
            background-color: #1876b9;
            color: white;
            border: none;
            border-radius: 6px;
            padding: 9px 15px;
            font-weight: 600;
        }
        QPushButton:hover { background-color: #105b91; }
        QPushButton:pressed { background-color: #0c456f; }
        QPushButton#dangerButton { background-color: #c94b52; }
        QPushButton#dangerButton:hover { background-color: #a9363d; }
        QLineEdit, QComboBox, QDoubleSpinBox, QTextEdit {
            background: #ffffff;
            border: 1px solid #c5d3e3;
            border-radius: 5px;
            padding: 7px;
            selection-background-color: #9bc9ef;
        }
        QLineEdit:focus, QComboBox:focus, QDoubleSpinBox:focus, QTextEdit:focus {
            border: 1px solid #2784c5;
        }
        QTableWidget {
            background: #ffffff;
            alternate-background-color: #edf4fb;
            gridline-color: #dce5ef;
            border: 1px solid #d2deeb;
            border-radius: 6px;
        }
        QHeaderView::section {
            background: #236b9e;
            color: white;
            padding: 9px;
            border: none;
            font-weight: 600;
        }
        QLabel { background: transparent; }
        QCheckBox { background: transparent; }
    """)
    w=MainWindow(); w.show()
    sys.exit(app.exec())

if __name__=="__main__": main()
