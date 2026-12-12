# Indian Economy MCQ Examination System
# Run: python stock? no - python mcq_exam.py
import sys, os, json, sqlite3, random, hashlib, secrets, shutil
from datetime import datetime, timedelta
from pathlib import Path
from openpyxl import Workbook, load_workbook
from PyQt6.QtCore import Qt, QTimer
from PyQt6.QtWidgets import (
    QApplication, QMainWindow, QWidget, QVBoxLayout, QHBoxLayout, QLabel,
    QPushButton, QLineEdit, QMessageBox, QTabWidget, QFormLayout, QSpinBox,
    QComboBox, QTableWidget, QTableWidgetItem, QHeaderView, QRadioButton,
    QButtonGroup, QGroupBox, QTextEdit, QFileDialog, QInputDialog, QCheckBox
)

APP_DIR = Path(__file__).resolve().parent
DB_PATH = APP_DIR / "mcq_exam.db"
BANK_PATH = APP_DIR / "question_bank.json"
RESULTS_PATH = APP_DIR / "exam_results.xlsx"
DURATION_SECONDS = 30 * 60
QUESTIONS_PER_EXAM = 10
DEFAULT_ADMIN_PASSWORD = "ChangeMe@123"

def db():
    con = sqlite3.connect(DB_PATH)
    con.row_factory = sqlite3.Row
    con.execute("PRAGMA foreign_keys=ON")
    return con

def hash_password(password, salt=None):
    salt = salt or secrets.token_hex(16)
    digest = hashlib.pbkdf2_hmac("sha256", password.encode(), salt.encode(), 200_000).hex()
    return salt, digest

def init_db():
    with db() as con:
        con.executescript("""
        CREATE TABLE IF NOT EXISTS questions(
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            question TEXT NOT NULL, options_json TEXT NOT NULL, answer TEXT NOT NULL,
            explanation TEXT, category TEXT NOT NULL, difficulty TEXT DEFAULT 'Medium',
            active INTEGER DEFAULT 1
        );
        CREATE TABLE IF NOT EXISTS students(
            id INTEGER PRIMARY KEY AUTOINCREMENT, name TEXT NOT NULL,
            email TEXT NOT NULL COLLATE NOCASE UNIQUE, created_at TEXT NOT NULL
        );
        CREATE TABLE IF NOT EXISTS exams(
            id INTEGER PRIMARY KEY AUTOINCREMENT, student_id INTEGER NOT NULL,
            started_at TEXT NOT NULL, submitted_at TEXT, total_questions INTEGER NOT NULL,
            attempted INTEGER DEFAULT 0, correct INTEGER DEFAULT 0, marks REAL DEFAULT 0,
            duration_seconds INTEGER DEFAULT 0, status TEXT DEFAULT 'In Progress',
            FOREIGN KEY(student_id) REFERENCES students(id)
        );
        CREATE TABLE IF NOT EXISTS exam_questions(
            id INTEGER PRIMARY KEY AUTOINCREMENT, exam_id INTEGER NOT NULL,
            question_id INTEGER NOT NULL, position INTEGER NOT NULL,
            selected_answer TEXT, is_correct INTEGER,
            FOREIGN KEY(exam_id) REFERENCES exams(id),
            FOREIGN KEY(question_id) REFERENCES questions(id)
        );
        CREATE TABLE IF NOT EXISTS settings(key TEXT PRIMARY KEY, value TEXT NOT NULL);
        """)
        count = con.execute("SELECT COUNT(*) FROM questions").fetchone()[0]
        if count == 0 and BANK_PATH.exists():
            items = json.loads(BANK_PATH.read_text(encoding="utf-8"))
            for q in items:
                con.execute("""INSERT INTO questions(question,options_json,answer,explanation,category,difficulty)
                    VALUES(?,?,?,?,?,?)""",
                    (q["question"], json.dumps(q["options"], ensure_ascii=False), q["answer"],
                     q.get("explanation",""), q["category"], q.get("difficulty","Medium")))
        if not con.execute("SELECT 1 FROM settings WHERE key='admin_salt'").fetchone():
            salt, digest = hash_password(DEFAULT_ADMIN_PASSWORD)
            con.execute("INSERT INTO settings VALUES('admin_salt',?)",(salt,))
            con.execute("INSERT INTO settings VALUES('admin_hash',?)",(digest,))
        con.commit()

def setting(key):
    with db() as con:
        r=con.execute("SELECT value FROM settings WHERE key=?",(key,)).fetchone()
        return r["value"] if r else ""

def save_setting(key,value):
    with db() as con:
        con.execute("INSERT OR REPLACE INTO settings VALUES(?,?)",(key,value))
        con.commit()

def ensure_excel():
    if not RESULTS_PATH.exists():
        wb=Workbook()
        ws=wb.active; ws.title="Exam Results"
        ws.append(["Exam ID","Student Name","Email","Exam Date","Questions","Attempted",
                   "Correct","Incorrect","Unattempted","Marks","Percentage","Time Taken (min)","Status"])
        ws.freeze_panes="A2"; ws.auto_filter.ref="A1:M1"
        for c in ws[1]:
            c.font = __import__("openpyxl").styles.Font(bold=True)
        wb.save(RESULTS_PATH)

def append_excel(exam_id):
    ensure_excel()
    with db() as con:
        r=con.execute("""SELECT e.*,s.name,s.email FROM exams e JOIN students s ON s.id=e.student_id WHERE e.id=?""",(exam_id,)).fetchone()
    if not r: return
    wb=load_workbook(RESULTS_PATH); ws=wb["Exam Results"]
    # Prevent duplicate rows if Excel append is retried.
    if any(ws.cell(row=i,column=1).value == exam_id for i in range(2,ws.max_row+1)):
        wb.close(); return
    incorrect=max(0,r["attempted"]-r["correct"])
    unattempted=max(0,r["total_questions"]-r["attempted"])
    pct=(r["marks"]/r["total_questions"]*100) if r["total_questions"] else 0
    ws.append([exam_id,r["name"],r["email"],r["submitted_at"],r["total_questions"],
               r["attempted"],r["correct"],incorrect,unattempted,r["marks"],round(pct,2),
               round(r["duration_seconds"]/60,2),r["status"]])
    wb.save(RESULTS_PATH); wb.close()

STYLE = """
QMainWindow, QWidget { background:#101827; color:#e8eef7; font-family:Segoe UI; font-size:10pt; }
QTabWidget::pane { border:1px solid #34445d; border-radius:8px; }
QTabBar::tab { background:#1d2b40; padding:10px 18px; margin:3px; border-radius:6px; }
QTabBar::tab:selected { background:#245b91; }
QLineEdit, QComboBox, QSpinBox, QTextEdit { background:#1b293c; color:#f5f7fb; border:1px solid #40536e; padding:8px; border-radius:5px; }
QPushButton { background:#2563a6; color:white; padding:9px 14px; border:0; border-radius:6px; font-weight:600; }
QPushButton:hover { background:#347cc5; }
QPushButton:disabled { background:#48566a; color:#b8c0cb; }
QGroupBox { border:1px solid #40536e; border-radius:8px; margin-top:12px; padding:12px; font-weight:600; }
QGroupBox::title { subcontrol-origin:margin; left:12px; padding:0 5px; }
QTableWidget { background:#172337; gridline-color:#34445d; }
QHeaderView::section { background:#263951; padding:7px; border:0; }
QRadioButton { padding:7px; }
"""

class ExamWidget(QWidget):
    def __init__(self, refresh_callback):
        super().__init__(); self.refresh_callback=refresh_callback
        self.exam_id=None; self.questions=[]; self.index=0; self.started=None
        self.remaining=DURATION_SECONDS; self.selected={}
        self.timer=QTimer(self); self.timer.timeout.connect(self.tick)
        self.build()

    def build(self):
        root=QVBoxLayout(self)
        title=QLabel("INDIAN ECONOMY | STUDENT EXAMINATION")
        title.setStyleSheet("font-size:20pt;font-weight:700;color:#8ec5ff;padding:8px;")
        root.addWidget(title)
        self.registration=QGroupBox("Student registration")
        form=QFormLayout(self.registration)
        self.name=QLineEdit(); self.name.setPlaceholderText("Enter student's full name")
        self.email=QLineEdit(); self.email.setPlaceholderText("student@example.com")
        form.addRow("Student name",self.name); form.addRow("Email address",self.email)
        self.start_btn=QPushButton("Start examination")
        self.start_btn.clicked.connect(self.start_exam)
        form.addRow(self.start_btn); root.addWidget(self.registration)
        self.exam_panel=QGroupBox("Examination")
        panel=QVBoxLayout(self.exam_panel)
        top=QHBoxLayout(); self.progress=QLabel("Question 1 of 10")
        self.clock=QLabel("30:00"); self.clock.setStyleSheet("font-size:18pt;font-weight:bold;color:#ffd166;")
        top.addWidget(self.progress); top.addStretch(); top.addWidget(QLabel("TIME LEFT")); top.addWidget(self.clock)
        panel.addLayout(top)
        self.category=QLabel(""); self.category.setStyleSheet("color:#8ec5ff;font-weight:bold;")
        panel.addWidget(self.category)
        self.question_text=QLabel(""); self.question_text.setWordWrap(True)
        self.question_text.setStyleSheet("font-size:14pt;padding:16px 4px;")
        panel.addWidget(self.question_text)
        self.options_box=QGroupBox("Select one answer")
        self.options_layout=QVBoxLayout(self.options_box); panel.addWidget(self.options_box)
        nav=QHBoxLayout()
        self.prev_btn=QPushButton("← Previous"); self.prev_btn.clicked.connect(lambda:self.show_question(self.index-1))
        self.next_btn=QPushButton("Next →"); self.next_btn.clicked.connect(lambda:self.show_question(self.index+1))
        self.submit_btn=QPushButton("Submit examination"); self.submit_btn.clicked.connect(self.confirm_submit)
        nav.addWidget(self.prev_btn); nav.addWidget(self.next_btn); nav.addStretch(); nav.addWidget(self.submit_btn)
        panel.addLayout(nav); root.addWidget(self.exam_panel); self.exam_panel.hide()
        self.result_box=QGroupBox("Examination result"); self.result_layout=QVBoxLayout(self.result_box)
        root.addWidget(self.result_box); self.result_box.hide()
        root.addStretch()

    def start_exam(self):
        name=self.name.text().strip(); email=self.email.text().strip()
        if len(name)<2 or "@" not in email or "." not in email.split("@")[-1]:
            QMessageBox.warning(self,"Check details","Please enter a valid student name and email address."); return
        with db() as con:
            categories=[r[0] for r in con.execute("SELECT DISTINCT category FROM questions WHERE active=1").fetchall()]
            if len(categories)<QUESTIONS_PER_EXAM:
                QMessageBox.critical(self,"Question bank incomplete","At least 10 active categories are required."); return
            # Exactly one question from each of 10 different categories.
            chosen_categories=random.sample(categories,QUESTIONS_PER_EXAM)
            chosen=[]
            for cat in chosen_categories:
                rows=con.execute("SELECT * FROM questions WHERE active=1 AND category=? ORDER BY RANDOM() LIMIT 1",(cat,)).fetchall()
                if rows: chosen.append(rows[0])
            if len(chosen)!=QUESTIONS_PER_EXAM:
                QMessageBox.critical(self,"Question bank error","Could not select 10 questions from distinct categories."); return
            s=con.execute("SELECT id FROM students WHERE email=?",(email,)).fetchone()
            if s:
                student_id=s["id"]
                con.execute("UPDATE students SET name=? WHERE id=?",(name,student_id))
            else:
                cur=con.execute("INSERT INTO students(name,email,created_at) VALUES(?,?,?)",(name,email,datetime.now().isoformat(timespec="seconds")))
                student_id=cur.lastrowid
            cur=con.execute("INSERT INTO exams(student_id,started_at,total_questions) VALUES(?,?,?)",
                            (student_id,datetime.now().isoformat(timespec="seconds"),QUESTIONS_PER_EXAM))
            self.exam_id=cur.lastrowid
            random.shuffle(chosen)
            for pos,q in enumerate(chosen):
                con.execute("INSERT INTO exam_questions(exam_id,question_id,position) VALUES(?,?,?)",
                            (self.exam_id,q["id"],pos))
            con.commit()
            self.questions=[]
            for q in chosen:
                item=dict(q); item["options"]=json.loads(item["options_json"])
                random.shuffle(item["options"]); self.questions.append(item)
        self.index=0; self.selected={}; self.remaining=DURATION_SECONDS; self.started=datetime.now()
        self.registration.hide(); self.result_box.hide(); self.exam_panel.show()
        self.show_question(0); self.timer.start(1000)

    def show_question(self,index):
        if not self.questions: return
        if index<0 or index>=len(self.questions): return
        self.capture_selection(); self.index=index
        q=self.questions[index]
        self.progress.setText(f"Question {index+1} of {len(self.questions)}")
        self.category.setText("CATEGORY: "+q["category"]+"   |   LEVEL: "+q["difficulty"])
        self.question_text.setText(q["question"])
        while self.options_layout.count():
            item=self.options_layout.takeAt(0)
            if item.widget(): item.widget().deleteLater()
        self.group=QButtonGroup(self)
        for i,opt in enumerate(q["options"]):
            rb=QRadioButton(opt); self.group.addButton(rb,i); self.options_layout.addWidget(rb)
            if self.selected.get(q["id"])==opt: rb.setChecked(True)
        self.prev_btn.setEnabled(index>0); self.next_btn.setEnabled(index<len(self.questions)-1)
        self.next_btn.setText("Next →" if index<len(self.questions)-1 else "Last question")

    def capture_selection(self):
        if not self.questions or not hasattr(self,"group"): return
        q=self.questions[self.index]
        checked=self.group.checkedButton()
        if checked: self.selected[q["id"]]=checked.text()

    def tick(self):
        self.remaining-=1
        self.clock.setText(f"{self.remaining//60:02d}:{self.remaining%60:02d}")
        if self.remaining<=300: self.clock.setStyleSheet("font-size:18pt;font-weight:bold;color:#ff7777;")
        if self.remaining<=0:
            self.timer.stop()
            QMessageBox.information(self,"Time over","The 30-minute examination time has expired. Your exam will be submitted automatically.")
            self.submit_exam()

    def confirm_submit(self):
        self.capture_selection()
        attempted=len(self.selected)
        reply=QMessageBox.question(self,"Submit examination",
            f"You have attempted {attempted} of 10 questions. Submit now?",
            QMessageBox.StandardButton.Yes|QMessageBox.StandardButton.No)
        if reply==QMessageBox.StandardButton.Yes: self.submit_exam()

    def submit_exam(self):
        if not self.exam_id: return
        self.capture_selection(); self.timer.stop()
        attempted=0; correct=0
        with db() as con:
            for q in self.questions:
                answer=self.selected.get(q["id"])
                is_correct=(answer==q["answer"]) if answer is not None else None
                if answer is not None: attempted+=1
                if is_correct: correct+=1
                con.execute("""UPDATE exam_questions SET selected_answer=?,is_correct=?
                               WHERE exam_id=? AND question_id=?""",
                            (answer, None if is_correct is None else int(is_correct),self.exam_id,q["id"]))
            elapsed=DURATION_SECONDS-self.remaining
            con.execute("""UPDATE exams SET submitted_at=?,attempted=?,correct=?,marks=?,duration_seconds=?,status='Completed'
                           WHERE id=?""",
                        (datetime.now().isoformat(timespec="seconds"),attempted,correct,float(correct),elapsed,self.exam_id))
            con.commit()
        append_excel(self.exam_id)
        self.exam_panel.hide()
        while self.result_layout.count():
            it=self.result_layout.takeAt(0)
            if it.widget(): it.widget().deleteLater()
        pct=correct/QUESTIONS_PER_EXAM*100
        headline=QLabel(f"Your score: {correct} / {QUESTIONS_PER_EXAM}   ({pct:.0f}%)")
        headline.setStyleSheet("font-size:22pt;font-weight:bold;color:#8ec5ff;padding:12px;")
        self.result_layout.addWidget(headline)
        self.result_layout.addWidget(QLabel(f"Attempted: {attempted}    Correct: {correct}    Incorrect: {attempted-correct}    Unattempted: {10-attempted}"))
        self.result_layout.addWidget(QLabel(f"Time taken: {elapsed//60} min {elapsed%60} sec"))
        review=QTextEdit(); review.setReadOnly(True)
        for i,q in enumerate(self.questions,1):
            chosen=self.selected.get(q["id"],"Not attempted")
            review.append(f"{i}. {q['question']}\nYour answer: {chosen}\nCorrect answer: {q['answer']}\nExplanation: {q['explanation']}\n")
        self.result_layout.addWidget(review)
        self.result_box.show()
        self.exam_id=None; self.questions=[]
        self.refresh_callback()

    def reset_for_next(self):
        self.registration.show(); self.name.clear(); self.email.clear()
        self.result_box.hide(); self.clock.setStyleSheet("font-size:18pt;font-weight:bold;color:#ffd166;")

class AdminWidget(QWidget):
    def __init__(self,refresh_callback):
        super().__init__(); self.refresh_callback=refresh_callback; self.authenticated=False
        root=QVBoxLayout(self)
        title=QLabel("ADMINISTRATION"); title.setStyleSheet("font-size:19pt;font-weight:bold;color:#8ec5ff;")
        root.addWidget(title)
        auth=QGroupBox("Administrator login"); form=QFormLayout(auth)
        self.password=QLineEdit(); self.password.setEchoMode(QLineEdit.EchoMode.Password)
        self.login_btn=QPushButton("Login"); self.login_btn.clicked.connect(self.login)
        form.addRow("Password",self.password); form.addRow(self.login_btn); root.addWidget(auth)
        self.panel=QWidget(); pl=QVBoxLayout(self.panel)
        controls=QHBoxLayout()
        self.stats=QLabel(); controls.addWidget(self.stats); controls.addStretch()
        export=QPushButton("Export results to Excel"); export.clicked.connect(self.export_excel)
        change=QPushButton("Change admin password"); change.clicked.connect(self.change_password)
        backup=QPushButton("Backup database"); backup.clicked.connect(self.backup_db)
        controls.addWidget(export); controls.addWidget(change); controls.addWidget(backup); pl.addLayout(controls)
        self.table=QTableWidget(0,8); self.table.setHorizontalHeaderLabels(["Exam ID","Student","Email","Date","Attempted","Correct","Marks","Status"])
        self.table.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeMode.Stretch); pl.addWidget(self.table)
        qbox=QGroupBox("Question bank management"); ql=QVBoxLayout(qbox)
        qrow=QHBoxLayout()
        self.search=QLineEdit(); self.search.setPlaceholderText("Search question or category")
        self.search.textChanged.connect(self.load_questions)
        add=QPushButton("Import question bank JSON"); add.clicked.connect(self.import_json)
        qrow.addWidget(self.search); qrow.addWidget(add); ql.addLayout(qrow)
        self.qtable=QTableWidget(0,4); self.qtable.setHorizontalHeaderLabels(["ID","Category","Question","Active"])
        self.qtable.horizontalHeader().setSectionResizeMode(2,QHeaderView.ResizeMode.Stretch)
        self.qtable.horizontalHeader().setSectionResizeMode(1,QHeaderView.ResizeMode.ResizeToContents)
        ql.addWidget(self.qtable); pl.addWidget(qbox)
        self.panel.hide(); root.addWidget(self.panel)

    def login(self):
        salt=setting("admin_salt"); expected=setting("admin_hash")
        _,actual=hash_password(self.password.text(),salt)
        if secrets.compare_digest(actual,expected):
            self.authenticated=True; self.panel.show(); self.password.clear(); self.refresh()
            self.refresh_callback()
        else: QMessageBox.warning(self,"Login failed","Incorrect administrator password.")

    def refresh(self):
        if not self.authenticated:return
        with db() as con:
            rows=con.execute("""SELECT e.id,s.name,s.email,e.submitted_at,e.attempted,e.correct,e.marks,e.status
                FROM exams e JOIN students s ON s.id=e.student_id ORDER BY e.id DESC LIMIT 500""").fetchall()
            total=con.execute("SELECT COUNT(*) FROM questions WHERE active=1").fetchone()[0]
            students=con.execute("SELECT COUNT(*) FROM students").fetchone()[0]
            exams=con.execute("SELECT COUNT(*) FROM exams WHERE status='Completed'").fetchone()[0]
        self.stats.setText(f"Active questions: {total}   |   Students: {students}   |   Completed exams: {exams}")
        self.table.setRowCount(len(rows))
        for i,r in enumerate(rows):
            vals=[r["id"],r["name"],r["email"],r["submitted_at"] or "",r["attempted"],r["correct"],r["marks"],r["status"]]
            for j,v in enumerate(vals): self.table.setItem(i,j,QTableWidgetItem(str(v)))
        self.load_questions()

    def load_questions(self):
        if not self.authenticated:return
        term=self.search.text().strip()
        with db() as con:
            rows=con.execute("""SELECT id,category,question,active FROM questions
                WHERE question LIKE ? OR category LIKE ? ORDER BY category,id LIMIT 1000""",(f"%{term}%",f"%{term}%")).fetchall()
        self.qtable.setRowCount(len(rows))
        for i,r in enumerate(rows):
            for j,v in enumerate([r["id"],r["category"],r["question"],"Yes" if r["active"] else "No"]):
                self.qtable.setItem(i,j,QTableWidgetItem(str(v)))

    def import_json(self):
        path,_=QFileDialog.getOpenFileName(self,"Select question bank JSON","","JSON files (*.json)")
        if not path:return
        try:
            items=json.loads(Path(path).read_text(encoding="utf-8"))
            added=0
            with db() as con:
                for q in items:
                    if not all(k in q for k in ("question","options","answer","category")): continue
                    if len(q["options"])!=4 or q["answer"] not in q["options"]: continue
                    con.execute("""INSERT INTO questions(question,options_json,answer,explanation,category,difficulty)
                        VALUES(?,?,?,?,?,?)""",(q["question"],json.dumps(q["options"],ensure_ascii=False),q["answer"],
                        q.get("explanation",""),q["category"],q.get("difficulty","Medium")))
                    added+=1
                con.commit()
            QMessageBox.information(self,"Import complete",f"Imported {added} questions. Existing questions were retained.")
            self.refresh()
        except Exception as e: QMessageBox.critical(self,"Import failed",str(e))

    def export_excel(self):
        ensure_excel()
        path,_=QFileDialog.getSaveFileName(self,"Save results workbook",str(RESULTS_PATH),"Excel Workbook (*.xlsx)")
        if path:
            if not path.lower().endswith(".xlsx"):path+=".xlsx"
            shutil.copy2(RESULTS_PATH,path)
            QMessageBox.information(self,"Export complete",f"Results exported to:\n{path}")

    def change_password(self):
        old,ok=QInputDialog.getText(self,"Verify password","Current password:",QLineEdit.EchoMode.Password)
        if not ok:return
        _,actual=hash_password(old,setting("admin_salt"))
        if not secrets.compare_digest(actual,setting("admin_hash")):
            QMessageBox.warning(self,"Password","Current password is incorrect.");return
        new,ok=QInputDialog.getText(self,"New password","Enter a new password (minimum 8 characters):",QLineEdit.EchoMode.Password)
        if not ok:return
        if len(new)<8:
            QMessageBox.warning(self,"Password","Use at least 8 characters.");return
        salt,digest=hash_password(new);save_setting("admin_salt",salt);save_setting("admin_hash",digest)
        QMessageBox.information(self,"Password","Administrator password updated.")

    def backup_db(self):
        path,_=QFileDialog.getSaveFileName(self,"Save database backup",str(APP_DIR/"mcq_exam_backup.db"),"SQLite Database (*.db)")
        if path:
            shutil.copy2(DB_PATH,path); QMessageBox.information(self,"Backup","Database backup created.")

class MainWindow(QMainWindow):
    def __init__(self):
        super().__init__(); self.setWindowTitle("Indian Economy MCQ Examination System")
        self.resize(1100,780)
        tabs=QTabWidget(); self.exam=ExamWidget(self.refresh_admin); self.admin=AdminWidget(self.refresh_admin)
        tabs.addTab(self.exam,"Student Examination"); tabs.addTab(self.admin,"Administrator")
        self.setCentralWidget(tabs)
        self.statusBar().showMessage(f"Database: {DB_PATH.name} | Results: {RESULTS_PATH.name}")

    def refresh_admin(self):
        if self.admin.authenticated:self.admin.refresh()

def main():
    init_db(); ensure_excel()
    app=QApplication(sys.argv); app.setStyleSheet(STYLE)
    win=MainWindow(); win.show()
    sys.exit(app.exec())

if __name__=="__main__": main()
