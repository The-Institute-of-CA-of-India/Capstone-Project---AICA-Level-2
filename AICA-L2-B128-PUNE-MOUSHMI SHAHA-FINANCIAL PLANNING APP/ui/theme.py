"""Application-wide look: colours, fonts and the Qt style sheet."""
from __future__ import annotations

from config import (BG, GOLD, GREEN, GREEN_LIGHT, GREY_BORDER, NAVY, NAVY_LIGHT,
                    ORANGE, ORANGE_DARK, RED, TEXT, WHITE)

FONT_FAMILY = "Segoe UI"
FONT_SIZE = 10

STYLE_SHEET = f"""
QWidget {{
    font-family: "{FONT_FAMILY}";
    font-size: {FONT_SIZE}pt;
    color: {TEXT};
}}
QMainWindow, QDialog, QStackedWidget > QWidget {{
    background: {BG};
}}

/* ---------- Sidebar ---------- */
#Sidebar {{
    background: {NAVY};
}}
#Sidebar QLabel {{
    color: {WHITE};
}}
#SidebarLogo {{
    background: {WHITE};
    border-radius: 6px;
    padding: 6px;
}}
#SidebarList {{
    background: {NAVY};
    border: none;
    outline: none;
    color: {WHITE};
    font-size: 11pt;
}}
#SidebarList::item {{
    padding: 11px 14px;
    border-left: 4px solid transparent;
    color: {WHITE};
}}
#SidebarList::item:hover {{
    background: {NAVY_LIGHT};
}}
#SidebarList::item:selected {{
    background: {NAVY_LIGHT};
    border-left: 4px solid {GOLD};
    color: {GOLD};
    font-weight: bold;
}}

/* ---------- Page header banner ---------- */
#PageHeader {{
    background: {NAVY};
    border-bottom: 3px solid {GOLD};
}}
#PageTitle {{
    color: {GOLD};
    font-size: 16pt;
    font-weight: bold;
}}
#PageSubtitle {{
    color: #DCE3EE;
    font-size: 9.5pt;
}}
#SectionTitle {{
    color: {NAVY};
    font-size: 12pt;
    font-weight: bold;
    border-bottom: 2px solid {GOLD};
    padding-bottom: 3px;
}}

/* ---------- Cards ---------- */
#Card {{
    background: {WHITE};
    border: 1px solid {GREY_BORDER};
    border-radius: 8px;
}}
#CardValue {{
    color: {NAVY};
    font-size: 22pt;
    font-weight: bold;
}}
#CardLabel {{
    color: #5B6B7F;
    font-size: 9.5pt;
}}

/* ---------- Buttons ---------- */
QPushButton {{
    background: {ORANGE};
    color: {WHITE};
    border: none;
    border-radius: 5px;
    padding: 7px 16px;
    font-weight: bold;
}}
QPushButton:hover {{ background: {ORANGE_DARK}; }}
QPushButton:disabled {{ background: #E5B79A; color: #FFF6F0; }}
QPushButton[secondary="true"] {{
    background: {WHITE};
    color: {NAVY};
    border: 1px solid {NAVY};
}}
QPushButton[secondary="true"]:hover {{ background: #E8EDF5; }}

/* ---------- Toolbar ---------- */
QToolBar {{
    background: {WHITE};
    border-bottom: 1px solid {GREY_BORDER};
    spacing: 4px;
    padding: 4px;
}}
QToolButton {{
    color: {NAVY};
    padding: 5px 10px;
    border-radius: 4px;
    font-weight: 600;
}}
QToolButton:hover {{ background: #FCE3D3; color: {ORANGE_DARK}; }}

/* ---------- Inputs ---------- */
QLineEdit, QComboBox, QSpinBox, QDoubleSpinBox, QDateEdit, QTextEdit, QPlainTextEdit {{
    background: {WHITE};
    border: 1px solid {GREY_BORDER};
    border-radius: 4px;
    padding: 5px 6px;
}}
QLineEdit:focus, QComboBox:focus, QSpinBox:focus, QDoubleSpinBox:focus,
QDateEdit:focus, QTextEdit:focus, QPlainTextEdit:focus {{
    border: 1px solid {ORANGE};
}}
QLineEdit[invalid="true"] {{
    border: 1px solid {RED};
    background: #FDECEA;
}}
QLineEdit:read-only {{ background: #EEF1F5; }}

/* ---------- Tables ---------- */
QTableWidget, QTableView {{
    background: {WHITE};
    alternate-background-color: #F7F9FC;
    gridline-color: #E3E7ED;
    border: 1px solid {GREY_BORDER};
    selection-background-color: #FCE3D3;
    selection-color: {TEXT};
}}
QHeaderView::section {{
    background: {NAVY};
    color: {WHITE};
    padding: 6px;
    border: none;
    border-right: 1px solid {NAVY_LIGHT};
    font-weight: bold;
}}

/* ---------- Tabs ---------- */
QTabWidget::pane {{
    border: 1px solid {GREY_BORDER};
    background: {WHITE};
    border-radius: 4px;
}}
QTabBar::tab {{
    background: #E4E8EE;
    color: {NAVY};
    padding: 8px 18px;
    margin-right: 2px;
    border-top-left-radius: 4px;
    border-top-right-radius: 4px;
}}
QTabBar::tab:selected {{
    background: {WHITE};
    color: {NAVY};
    font-weight: bold;
    border-top: 3px solid {GOLD};
}}

QGroupBox {{
    border: 1px solid {GREY_BORDER};
    border-radius: 6px;
    margin-top: 14px;
    padding-top: 8px;
    background: {WHITE};
}}
QGroupBox::title {{
    subcontrol-origin: margin;
    left: 10px;
    padding: 0 4px;
    color: {NAVY};
    font-weight: bold;
}}

/* ---------- Status messages ---------- */
#Positive {{ color: {GREEN}; font-weight: bold; }}
#Negative {{ color: {RED}; font-weight: bold; }}
#SuccessBox {{
    background: {GREEN_LIGHT};
    border: 1px solid {GREEN};
    border-radius: 5px;
    padding: 8px;
}}
#PathBox {{
    background: #EEF1F5;
    border: 1px solid {GREY_BORDER};
    border-radius: 4px;
    padding: 6px;
    font-family: Consolas, "Segoe UI";
}}
QStatusBar {{
    background: {WHITE};
    border-top: 1px solid {GREY_BORDER};
}}
QToolTip {{
    background: #FFFBEA;
    color: {TEXT};
    border: 1px solid {GOLD};
    padding: 4px;
}}
"""
