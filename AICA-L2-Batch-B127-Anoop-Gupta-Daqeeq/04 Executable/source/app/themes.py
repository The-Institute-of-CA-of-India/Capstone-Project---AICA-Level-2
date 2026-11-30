"""Colour themes for the desktop app (v2.0) and the Windows title-bar colour.

Excel and PDF outputs always keep the standard navy house style; themes only
change the screen.
"""

import sys

THEMES = {
    "Navy & Teal": dict(side="#0B2545", side_hover="#13315C", accent="#13A89E", accent_hover="#0F8C84",
                        title="#0B2545", bg="#F4F7FB", card="#FFFFFF", text="#1E293B", muted="#64748B",
                        border="#E2E8F0", input="#FFFFFF", track="#E2E8F0", head="#0B2545", nav_text="#CBD5E1",
                        select="#CCF0EC", dark=False),
    "Midnight": dict(side="#0B1120", side_hover="#1E293B", accent="#38BDF8", accent_hover="#0EA5E9",
                     title="#E2E8F0", bg="#0F172A", card="#1E293B", text="#E2E8F0", muted="#94A3B8",
                     border="#334155", input="#0F172A", track="#334155", head="#0B1120", nav_text="#94A3B8",
                     select="#075985", dark=True),
    "Royal Maroon & Gold": dict(side="#5C0F1E", side_hover="#7A1A2C", accent="#C9A227", accent_hover="#B08A17",
                                title="#5C0F1E", bg="#FBF7F2", card="#FFFFFF", text="#2B1B17", muted="#7A6A62",
                                border="#EADFD3", input="#FFFFFF", track="#EADFD3", head="#5C0F1E",
                                nav_text="#E8D5D8", select="#F5E6B8", dark=False),
    "Emerald": dict(side="#064E3B", side_hover="#065F46", accent="#10B981", accent_hover="#059669",
                    title="#064E3B", bg="#F3FAF7", card="#FFFFFF", text="#1F2937", muted="#6B7280",
                    border="#D1E7DD", input="#FFFFFF", track="#D1E7DD", head="#064E3B", nav_text="#C7E9DC",
                    select="#C8F1E1", dark=False),
    "Slate & Violet": dict(side="#1E1B4B", side_hover="#312E81", accent="#7C3AED", accent_hover="#6D28D9",
                           title="#1E1B4B", bg="#F6F5FB", card="#FFFFFF", text="#1F2937", muted="#6B7280",
                           border="#E4E2F0", input="#FFFFFF", track="#E4E2F0", head="#1E1B4B", nav_text="#C7C5E8",
                           select="#E4D8FB", dark=False),
}
CUSTOM = "Custom accent"
THEME_NAMES = list(THEMES) + [CUSTOM]


def _shade(hex_colour, factor):
    h = hex_colour.lstrip("#")
    r, g, b = (int(h[i:i + 2], 16) for i in (0, 2, 4))
    if factor < 1:
        r, g, b = (int(x * factor) for x in (r, g, b))
    else:
        r, g, b = (int(x + (255 - x) * (factor - 1)) for x in (r, g, b))
    return f"#{r:02X}{g:02X}{b:02X}"


def theme(name, custom_accent="#13A89E"):
    if name == CUSTOM:
        t = dict(THEMES["Navy & Teal"])
        a = custom_accent or "#13A89E"
        t.update(side=_shade(a, 0.32), side_hover=_shade(a, 0.45), accent=a, accent_hover=_shade(a, 0.85),
                 title=_shade(a, 0.32), head=_shade(a, 0.32), select=_shade(a, 1.8))
        return t
    return dict(THEMES.get(name, THEMES["Navy & Teal"]))


def build_qss(t):
    return f"""
* {{ font-family: 'Segoe UI', 'Inter', Arial; font-size: 10pt; color: {t['text']}; }}
QMainWindow, QWidget#Content, QStackedWidget, QScrollArea, QScrollArea > QWidget > QWidget {{ background: {t['bg']}; }}
QFrame#Sidebar {{ background: {t['side']}; }}
QFrame#Sidebar QLabel {{ background: transparent; }}
QLabel#Brand {{ color: white; font-size: 13pt; font-weight: 700; }}
QLabel#BrandSub {{ color: {t['nav_text']}; font-size: 8.5pt; }}
QPushButton#Nav {{ color: {t['nav_text']}; background: transparent; border: none; text-align: left;
                   padding: 10px 18px; border-radius: 8px; font-size: 10.5pt; }}
QPushButton#Nav:hover {{ background: {t['side_hover']}; color: white; }}
QPushButton#Nav:checked {{ background: {t['accent']}; color: white; font-weight: 600; }}
QPushButton#Nav[tour="true"] {{ border: 2px solid #F2A900; }}
QPushButton#Pdpl {{ color: {t['nav_text']}; background: transparent; border: 1px solid {t['side_hover']};
                    border-radius: 8px; padding: 6px 8px; text-align: left; font-size: 8.5pt; }}
QPushButton#Pdpl:hover {{ color: white; border-color: {t['accent']}; }}
QLabel#PageTitle {{ font-size: 17pt; font-weight: 700; color: {t['title']}; }}
QLabel#PageSub {{ color: {t['muted']}; }}
QFrame#Card {{ background: {t['card']}; border: 1px solid {t['border']}; border-radius: 12px; }}
QFrame#Card QLabel {{ background: transparent; }}
QLabel#CardTitle {{ color: {t['muted']}; font-size: 9pt; }}
QLabel#CardValue {{ color: {t['title']}; font-size: 19pt; font-weight: 700; }}
QLabel#Section {{ font-size: 11.5pt; font-weight: 600; color: {t['title']}; }}
QFrame#Drop {{ background: {t['card']}; border: 2px dashed {t['muted']}; border-radius: 14px; }}
QFrame#Drop[hover="true"] {{ border-color: {t['accent']}; }}
QPushButton {{ background: {t['card']}; border: 1px solid {t['border']}; border-radius: 8px; padding: 7px 14px; }}
QPushButton:hover {{ border-color: {t['accent']}; color: {t['accent']}; }}
QPushButton:disabled {{ color: {t['muted']}; background: {t['bg']}; }}
QPushButton#Primary {{ background: {t['accent']}; color: white; border: none; font-weight: 600; padding: 9px 20px; }}
QPushButton#Primary:hover {{ background: {t['accent_hover']}; color: white; }}
QPushButton#Good {{ background: #16A34A; color: white; border: none; font-weight: 600; }}
QPushButton#Warn {{ background: #F2A900; color: #1E293B; border: none; font-weight: 600; }}
QPushButton#Bad {{ background: #DC2626; color: white; border: none; font-weight: 600; }}
QLineEdit, QComboBox, QDateEdit, QSpinBox {{ background: {t['input']}; border: 1px solid {t['border']};
                                            border-radius: 8px; padding: 6px 8px; }}
QLineEdit:focus, QComboBox:focus, QDateEdit:focus, QSpinBox:focus {{ border-color: {t['accent']}; }}
QComboBox QAbstractItemView {{ background: {t['card']}; selection-background-color: {t['select']}; }}
QTableView, QTableWidget, QListWidget {{ background: {t['card']}; border: 1px solid {t['border']}; border-radius: 10px;
                            gridline-color: {t['border']}; selection-background-color: {t['select']};
                            selection-color: {'#FFFFFF' if t['dark'] else '#0F172A'}; }}
QHeaderView::section {{ background: {t['head']}; color: white; padding: 6px; border: none; font-weight: 600; }}
QTableCornerButton::section {{ background: {t['head']}; border: none; }}
QTabWidget::pane {{ border: 1px solid {t['border']}; border-radius: 8px; }}
QTabBar::tab {{ background: {t['bg']}; padding: 7px 14px; border-top-left-radius: 8px; border-top-right-radius: 8px; }}
QTabBar::tab:selected {{ background: {t['card']}; color: {t['accent']}; font-weight: 600; }}
QProgressBar {{ border: none; background: {t['track']}; border-radius: 4px; height: 8px; }}
QProgressBar::chunk {{ background: {t['accent']}; border-radius: 4px; }}
QCheckBox {{ background: transparent; spacing: 8px; }}
QCheckBox::indicator {{ width: 16px; height: 16px; border: 1px solid {t['muted']}; border-radius: 4px; background: {t['input']}; }}
QCheckBox::indicator:checked {{ background: {t['accent']}; border-color: {t['accent']}; }}
QPushButton#Tiny {{ padding: 4px 0px; }}
QScrollArea#NavScroll, QScrollArea#NavScroll > QWidget, QWidget#NavBox {{ background: transparent; border: none; }}
QScrollArea#NavScroll QScrollBar:vertical {{ width: 6px; background: transparent; }}
QScrollArea#NavScroll QScrollBar::handle:vertical {{ background: {t['side_hover']}; border-radius: 3px; }}
QFrame#Step {{ background: {t['card']}; border: 1px solid {t['border']}; border-radius: 10px; }}
QFrame#Step QLabel {{ background: transparent; }}
QFrame#Step QLabel#StepIcon {{ background: {t['select']}; color: {t['accent']}; border-radius: 8px; font-size: 13pt; font-weight: 700; }}
QLabel#StepNum {{ color: {t['muted']}; font-size: 8pt; }}
QLabel#StepVerb {{ font-size: 12pt; font-weight: 600; color: {t['title']}; }}
QFrame#Step QLabel#StepTag {{ background: {t['select']}; color: {t['accent']}; border-radius: 5px; padding: 2px 8px; font-size: 8pt; }}
QLabel#Eyebrow {{ color: {t['accent']}; font-size: 9pt; letter-spacing: 1px; }}
QLabel#DpTitle {{ font-weight: 600; color: {t['title']}; }}
QLabel#NavSection {{ color: {t['nav_text']}; font-size: 7.5pt; letter-spacing: 1px; padding: 10px 6px 2px 8px; }}
QToolButton#Info {{ background: transparent; color: {t['accent']}; border: 1px solid {t['accent']};
                    border-radius: 10px; font-weight: 700; font-size: 8pt; font-style: italic; }}
QToolButton#Info:hover {{ background: {t['accent']}; color: white; }}
QFrame#InfoPop {{ background: {t['card']}; border: 1px solid {t['accent']}; border-radius: 8px; }}
QPushButton#Disclosure {{ text-align: left; font-size: 11.5pt; font-weight: 600; color: {t['title']};
                          background: {t['card']}; border: 1px solid {t['border']}; border-radius: 10px; padding: 10px 14px; }}
QTreeWidget {{ background: {t['card']}; border: 1px solid {t['border']}; border-radius: 10px; }}
QLabel#BadgeOk {{ background: #DCFCE7; color: #166534; border-radius: 8px; padding: 5px 10px; font-weight: 600; }}
QLabel#BadgeBad {{ background: #FEE2E2; color: #991B1B; border-radius: 8px; padding: 5px 10px; font-weight: 600; }}
QLabel#Hint {{ color: {t['text']}; background: {'#172554' if t['dark'] else '#EEF6FF'};
               border: 1px solid {'#1E3A8A' if t['dark'] else '#BFDBFE'}; border-radius: 8px; padding: 8px; }}
QFrame#Tour {{ background: {t['card']}; border: 2px solid {t['accent']}; border-radius: 14px; }}
QFrame#Tour QLabel {{ background: transparent; }}
QLabel#TourStep {{ color: {t['accent']}; font-weight: 700; font-size: 9pt; }}
QToolTip {{ background: {t['card']}; color: {t['text']}; border: 1px solid {t['border']}; }}
"""


def colour_title_bar(widget, t):
    """Windows 11: paint the caption in the theme colour. Windows 10: dark caption for dark themes.
    Silently does nothing on other systems or older Windows builds."""
    if sys.platform != "win32":
        return False
    try:
        import ctypes
        from ctypes import wintypes
        hwnd = wintypes.HWND(int(widget.winId()))
        dwm = ctypes.windll.dwmapi

        def setattr_(attr, value):
            v = ctypes.c_int(value)
            return dwm.DwmSetWindowAttribute(hwnd, attr, ctypes.byref(v), ctypes.sizeof(v)) == 0

        def colorref(hex_colour):
            h = hex_colour.lstrip("#")
            r, g, b = int(h[0:2], 16), int(h[2:4], 16), int(h[4:6], 16)
            return r | (g << 8) | (b << 16)

        setattr_(20, 1)                                     # DWMWA_USE_IMMERSIVE_DARK_MODE (light caption buttons)
        ok = setattr_(35, colorref(t["side"]))              # DWMWA_CAPTION_COLOR (Windows 11 22000+)
        setattr_(36, colorref("#FFFFFF"))                   # DWMWA_TEXT_COLOR
        setattr_(34, colorref(t["side"]))                   # DWMWA_BORDER_COLOR
        return ok
    except Exception:  # noqa: BLE001
        return False
