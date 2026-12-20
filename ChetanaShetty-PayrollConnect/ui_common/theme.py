"""Branding and the shared Qt style sheet (navy / white / teal)."""

PRODUCT = "Payroll Connect"
TAGLINE = "Intelligent Payroll & Tax Compliance System"
DEVELOPER = "Developed by CA Chetana Shetty"
FIRM = "Chetana & Associates, Chartered Accountants"
VERSION = "1.0.0"

NAVY = "#1F3A5F"
NAVY_DARK = "#152a46"
TEAL = "#1B998B"
TEAL_LIGHT = "#e3f4f2"
GREY = "#f4f6f9"
BORDER = "#d5dbe3"
RED = "#c0392b"
AMBER = "#b9770e"
GREEN = "#1e8449"

STYLE = f"""
QWidget {{ font-family: 'Segoe UI'; font-size: 10pt; color: #1b2430; }}
QMainWindow, QDialog {{ background: white; }}
#Sidebar {{ background: {NAVY}; border: none; }}
#Sidebar QListWidget {{ background: {NAVY}; border: none; color: white; outline: 0; }}
#Sidebar QListWidget::item {{ padding: 9px 14px; color: #dfe7f1; }}
#Sidebar QListWidget::item:selected {{ background: {TEAL}; color: white; }}
#Sidebar QListWidget::item:hover {{ background: {NAVY_DARK}; }}
#Brand {{ color: white; font-size: 15pt; font-weight: 600; padding: 14px 14px 0 14px; }}
#BrandSub {{ color: #a9c4e0; font-size: 8pt; padding: 0 14px 10px 14px; }}
#PageTitle {{ font-size: 15pt; font-weight: 600; color: {NAVY}; }}
#PageHint {{ color: #5b6b7d; }}
#Card {{ background: {GREY}; border: 1px solid {BORDER}; border-radius: 8px; }}
#CardValue {{ font-size: 17pt; font-weight: 600; color: {NAVY}; }}
#CardLabel {{ color: #5b6b7d; font-size: 9pt; }}
#Banner {{ background: {TEAL_LIGHT}; border: 1px solid {TEAL}; border-radius: 6px; padding: 6px 10px; }}
#Warn {{ background: #fdf2e3; border: 1px solid {AMBER}; border-radius: 6px; padding: 6px 10px; }}
QPushButton {{ background: white; border: 1px solid {BORDER}; border-radius: 5px; padding: 6px 14px; }}
QPushButton:hover {{ border-color: {TEAL}; }}
QPushButton:disabled {{ color: #9aa5b1; }}
QPushButton#Primary {{ background: {TEAL}; color: white; border: 1px solid {TEAL}; font-weight: 600; }}
QPushButton#Primary:hover {{ background: #168377; }}
QPushButton#Danger {{ background: white; color: {RED}; border: 1px solid {RED}; }}
QLineEdit, QComboBox, QSpinBox, QDateEdit, QPlainTextEdit, QTextEdit, QDoubleSpinBox {{
    border: 1px solid {BORDER}; border-radius: 4px; padding: 4px; background: white; }}
QLineEdit:focus, QComboBox:focus, QSpinBox:focus {{ border-color: {TEAL}; }}
QTableView {{ gridline-color: #e6eaf0; selection-background-color: {TEAL_LIGHT}; selection-color: #1b2430;
    alternate-background-color: #fafbfd; }}
QHeaderView::section {{ background: {NAVY}; color: white; padding: 5px; border: none;
    border-right: 1px solid {NAVY_DARK}; font-weight: 600; }}
QTabWidget::pane {{ border: 1px solid {BORDER}; }}
QTabBar::tab {{ padding: 6px 14px; }}
QTabBar::tab:selected {{ color: {NAVY}; font-weight: 600; border-bottom: 2px solid {TEAL}; }}
QGroupBox {{ border: 1px solid {BORDER}; border-radius: 6px; margin-top: 12px; padding-top: 6px; }}
QGroupBox::title {{ subcontrol-origin: margin; left: 10px; color: {NAVY}; font-weight: 600; }}
QStatusBar {{ background: {GREY}; color: #5b6b7d; }}
"""
