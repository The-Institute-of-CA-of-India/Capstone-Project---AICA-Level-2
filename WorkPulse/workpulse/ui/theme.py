"""Theme palettes and the generated Qt stylesheet."""
from __future__ import annotations

THEMES: dict[str, dict] = {
    "neon": dict(name="Neon Night", emoji="🌙", dark=True,
                 bg="#0A0A12", bg2="#10101C", side="#0D0D18", card="#161626", card2="#1E1E33",
                 border="#2A2A44", text="#F4F3FF", muted="#9C9CBC", accent="#A855F7", accent2="#22D3EE",
                 accent3="#F472B6", good="#34D399", warn="#FBBF24", bad="#F87171",
                 productive="#34D399", neutral="#60A5FA", entertainment="#F472B6", idle="#64748B"),
    "sunset": dict(name="Sunset Drip", emoji="🌅", dark=True,
                   bg="#120A0E", bg2="#1A0F14", side="#150B10", card="#22131A", card2="#2C1922",
                   border="#432634", text="#FFF4F0", muted="#C9A3AE", accent="#FB7185", accent2="#FDBA74",
                   accent3="#C084FC", good="#4ADE80", warn="#FACC15", bad="#F87171",
                   productive="#4ADE80", neutral="#FDBA74", entertainment="#C084FC", idle="#7C6F75"),
    "pastel": dict(name="Pastel Cloud", emoji="☁️", dark=False,
                   bg="#F6F4FF", bg2="#FFFFFF", side="#EEEAFE", card="#FFFFFF", card2="#F3F0FF",
                   border="#E2DCFA", text="#1E1B3A", muted="#6E6A8C", accent="#8B5CF6", accent2="#06B6D4",
                   accent3="#EC4899", good="#10B981", warn="#F59E0B", bad="#EF4444",
                   productive="#10B981", neutral="#3B82F6", entertainment="#EC4899", idle="#94A3B8"),
    "navy": dict(name="Corporate Navy", emoji="💼", dark=False,
                 bg="#F1F5FB", bg2="#FFFFFF", side="#0F2547", card="#FFFFFF", card2="#EEF3FA",
                 border="#D6E0EF", text="#0F1E36", muted="#5B6B85", accent="#1D4ED8", accent2="#0EA5E9",
                 accent3="#6366F1", good="#16A34A", warn="#D97706", bad="#DC2626",
                 productive="#16A34A", neutral="#2563EB", entertainment="#DB2777", idle="#94A3B8",
                 side_text="#E6EEFB", side_muted="#93A9CC"),
}

_current = dict(THEMES["neon"])


def current() -> dict:
    return _current


def set_theme(key: str) -> dict:
    global _current
    _current = dict(THEMES.get(key, THEMES["neon"]))
    _current["key"] = key if key in THEMES else "neon"
    return _current


def kind_color(kind: str | None) -> str:
    return _current.get(kind or "neutral", _current["neutral"])


def build_qss(t: dict) -> str:
    side_text = t.get("side_text", t["text"])
    side_muted = t.get("side_muted", t["muted"])
    return f"""
* {{ font-family: "Segoe UI Variable Display", "Segoe UI", "Inter", "Helvetica Neue", Arial; color: {t['text']}; }}
QMainWindow, QDialog, #root {{ background: {t['bg']}; }}
QWidget#page {{ background: {t['bg']}; }}
QScrollArea, QScrollArea > QWidget > QWidget {{ background: transparent; border: none; }}
QToolTip {{ background: {t['card2']}; color: {t['text']}; border: 1px solid {t['border']}; padding: 6px;
            border-radius: 8px; }}

#sidebar {{ background: {t['side']}; border-right: 1px solid {t['border']}; }}
#sidebar QLabel {{ color: {side_text}; }}
#brand {{ font-size: 19px; font-weight: 800; }}
#brandSub {{ color: {side_muted}; font-size: 11px; }}
QPushButton#nav {{ text-align: left; padding: 9px 14px; border: none; border-radius: 12px;
                   font-size: 13.5px; color: {side_muted}; background: transparent; }}
QPushButton#nav:hover {{ background: rgba(255,255,255,0.06); color: {side_text}; }}
QPushButton#nav:checked {{ background: qlineargradient(x1:0,y1:0,x2:1,y2:0, stop:0 {t['accent']}, stop:1 {t['accent3']});
                           color: white; font-weight: 700; }}

#topbar {{ background: {t['bg']}; }}
#pageTitle {{ font-size: 26px; font-weight: 800; }}
#pageSub {{ color: {t['muted']}; font-size: 12.5px; }}
#clock {{ font-size: 20px; font-weight: 700; font-family: "Cascadia Code", "Consolas", monospace; }}
#clockDate {{ color: {t['muted']}; font-size: 11px; }}

QFrame#card {{ background: {t['card']}; border: 1px solid {t['border']}; border-radius: 20px; }}
QFrame#cardFlat {{ background: {t['card2']}; border: none; border-radius: 14px; }}
QLabel#cardTitle {{ font-size: 14px; font-weight: 700; }}
QLabel#muted {{ color: {t['muted']}; }}
QLabel#statValue {{ font-size: 24px; font-weight: 800; }}
QLabel#statLabel {{ color: {t['muted']}; font-size: 12px; }}
QLabel#bigNumber {{ font-size: 44px; font-weight: 900; }}
QLabel#chip {{ background: {t['card2']}; border: 1px solid {t['border']}; border-radius: 10px; padding: 3px 10px;
               font-size: 11.5px; font-weight: 600; }}

QPushButton {{ background: {t['card2']}; border: 1px solid {t['border']}; border-radius: 12px; padding: 8px 16px;
               font-weight: 600; }}
QPushButton:hover {{ border-color: {t['accent']}; }}
QPushButton:pressed {{ background: {t['border']}; }}
QPushButton:disabled {{ color: {t['muted']}; }}
QPushButton#primary {{ background: qlineargradient(x1:0,y1:0,x2:1,y2:1, stop:0 {t['accent']}, stop:1 {t['accent3']});
                       color: white; border: none; }}
QPushButton#primary:hover {{ background: qlineargradient(x1:0,y1:0,x2:1,y2:1, stop:0 {t['accent3']}, stop:1 {t['accent']}); }}
QPushButton#primary:disabled {{ background: {t['card2']}; color: {t['muted']}; }}
QPushButton#danger {{ background: {t['bad']}; color: white; border: none; }}
QPushButton#pause {{ background: {t['warn']}; color: #1A1300; border: none; font-weight: 800; padding: 9px 18px;
                     border-radius: 14px; }}
QPushButton#resume {{ background: {t['good']}; color: #00170C; border: none; font-weight: 800; padding: 9px 18px;
                      border-radius: 14px; }}
QPushButton#pill {{ border-radius: 14px; padding: 6px 14px; }}
QPushButton#pill:checked {{ background: {t['accent']}; color: white; border-color: {t['accent']}; }}
QPushButton#mood {{ font-size: 24px; padding: 6px; border-radius: 16px; min-width: 52px; min-height: 48px; }}
QPushButton#mood:checked {{ background: {t['accent']}; }}

QLineEdit, QSpinBox, QDoubleSpinBox, QComboBox, QDateEdit, QTimeEdit, QPlainTextEdit {{
    background: {t['bg2']}; border: 1px solid {t['border']}; border-radius: 10px; padding: 6px 10px;
    selection-background-color: {t['accent']}; }}
QLineEdit:focus, QComboBox:focus, QSpinBox:focus {{ border-color: {t['accent']}; }}
QComboBox QAbstractItemView {{ background: {t['card']}; border: 1px solid {t['border']};
                               selection-background-color: {t['accent']}; }}
QCheckBox {{ spacing: 8px; }}
QCheckBox::indicator {{ width: 18px; height: 18px; border-radius: 6px; border: 1px solid {t['border']};
                        background: {t['bg2']}; }}
QCheckBox::indicator:checked {{ background: {t['accent']}; border-color: {t['accent']}; }}

QTableWidget {{ background: transparent; border: none; gridline-color: transparent;
                alternate-background-color: {t['card2']}; selection-background-color: {t['accent']};
                selection-color: white; }}
QTableWidget::item {{ padding: 6px; border: none; }}
QHeaderView::section {{ background: transparent; color: {t['muted']}; border: none;
                        border-bottom: 1px solid {t['border']}; padding: 8px 6px; font-weight: 700; font-size: 11.5px; }}
QHeaderView {{ background: transparent; border: none; }}
QComboBox {{ min-width: 130px; }}
QAbstractSpinBox::up-button, QAbstractSpinBox::down-button {{ width: 0px; border: none; }}
QTableCornerButton::section {{ background: transparent; border: none; }}
QListWidget {{ background: transparent; border: none; }}
QListWidget::item {{ padding: 8px; border-radius: 10px; }}
QListWidget::item:selected {{ background: {t['accent']}; color: white; }}

QTabWidget::pane {{ border: none; }}
QTabBar::tab {{ background: transparent; color: {t['muted']}; padding: 8px 16px; margin-right: 4px;
                border-radius: 12px; font-weight: 600; }}
QTabBar::tab:selected {{ background: {t['card2']}; color: {t['text']}; }}

QScrollBar:vertical {{ background: transparent; width: 10px; margin: 2px; }}
QScrollBar::handle:vertical {{ background: {t['border']}; border-radius: 4px; min-height: 30px; }}
QScrollBar::handle:vertical:hover {{ background: {t['accent']}; }}
QScrollBar::add-line, QScrollBar::sub-line {{ height: 0; width: 0; }}
QScrollBar:horizontal {{ background: transparent; height: 10px; margin: 2px; }}
QScrollBar::handle:horizontal {{ background: {t['border']}; border-radius: 4px; min-width: 30px; }}
QProgressBar {{ background: {t['card2']}; border: none; border-radius: 6px; height: 12px; text-align: center;
                font-size: 10px; color: {t['text']}; }}
QProgressBar::chunk {{ border-radius: 6px; background: qlineargradient(x1:0,y1:0,x2:1,y2:0,
                       stop:0 {t['accent']}, stop:1 {t['accent2']}); }}
QMenu {{ background: {t['card']}; border: 1px solid {t['border']}; border-radius: 10px; padding: 6px; }}
QMenu::item {{ padding: 6px 18px; border-radius: 6px; }}
QMenu::item:selected {{ background: {t['accent']}; color: white; }}
"""
