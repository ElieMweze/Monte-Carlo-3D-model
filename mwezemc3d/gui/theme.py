"""Look & feel: a sky-blue menu bar over an elegant dark (or light) workspace."""
from __future__ import annotations

SKY = "#87CEEB"  # Blue Sky
SKY_LIGHT = "#B4E3F5"
SKY_DEEP = "#4FA9D6"
NAVY = "#0B2540"

DARK = {
    "bg": "#0F1724",
    "panel": "#152131",
    "panel2": "#1B2A3E",
    "border": "#26384F",
    "text": "#E6EEF7",
    "muted": "#8CA0B8",
    "accent": SKY,
    "accent2": "#4FC3F7",
    "select": "#2B5A80",
    "input": "#0F1A29",
    "viewport_top": "#2E5E8A",
    "viewport_bottom": "#0A1220",
    "slice_bg": "#0C1420",
}

LIGHT = {
    "bg": "#EEF4F9",
    "panel": "#FFFFFF",
    "panel2": "#F3F8FC",
    "border": "#CFDCE8",
    "text": "#1A2B3C",
    "muted": "#5F7389",
    "accent": "#2E9AD0",
    "accent2": "#1E88C8",
    "select": "#CDE9F7",
    "input": "#FFFFFF",
    "viewport_top": "#E9F6FD",
    "viewport_bottom": "#A9D4EC",
    "slice_bg": "#E4EDF4",
}

BACKGROUNDS = {
    "Midnight sky": ("#2E5E8A", "#0A1220"),
    "Blue sky": ("#BFE6F7", "#4FA9D6"),
    "Studio grey": ("#6B7684", "#22272E"),
    "Paper white": ("#FFFFFF", "#E3ECF3"),
    "Black": ("#000000", "#000000"),
}


def palette(name: str) -> dict:
    return LIGHT if name == "light" else DARK


def stylesheet(name: str = "dark") -> str:
    c = palette(name)
    return f"""
* {{
    font-family: "Ubuntu", "Noto Sans", "Inter", "DejaVu Sans", sans-serif;
    font-size: 10pt;
    color: {c['text']};
}}
QMainWindow, QDialog {{ background: {c['bg']}; }}
QWidget#Central {{ background: {c['bg']}; }}
QToolTip {{
    background: {c['panel2']}; color: {c['text']};
    border: 1px solid {c['accent']}; padding: 4px 6px; border-radius: 4px;
}}

/* ------------------------------------------------------------ Blue Sky menu bar */
QMenuBar {{
    background: qlineargradient(x1:0, y1:0, x2:0, y2:1, stop:0 {SKY_LIGHT}, stop:1 {SKY});
    border-bottom: 1px solid {SKY_DEEP};
    padding: 3px 6px;
}}
QMenuBar::item {{
    background: transparent; color: {NAVY};
    padding: 5px 12px; margin: 0 1px; border-radius: 6px; font-weight: 600;
}}
QMenuBar::item:selected {{ background: rgba(255,255,255,0.55); }}
QMenuBar::item:pressed {{ background: #FFFFFF; }}
QMenu {{
    background: {c['panel']}; border: 1px solid {c['border']};
    padding: 6px; border-radius: 8px;
}}
QMenu::item {{ padding: 6px 28px 6px 26px; border-radius: 5px; }}
QMenu::item:selected {{ background: {SKY}; color: {NAVY}; }}
QMenu::item:disabled {{ color: {c['muted']}; }}
QMenu::separator {{ height: 1px; background: {c['border']}; margin: 5px 8px; }}
QMenu::icon {{ padding-left: 6px; }}

/* ------------------------------------------------------------ tool bar */
QToolBar {{
    background: {c['panel']}; border: none; border-bottom: 1px solid {c['border']};
    spacing: 3px; padding: 4px 6px;
}}
QToolBar::separator {{ width: 1px; background: {c['border']}; margin: 4px 6px; }}
QToolButton {{
    background: transparent; border: 1px solid transparent; border-radius: 7px;
    padding: 5px; margin: 0px;
}}
QToolButton:hover {{ background: {c['panel2']}; border-color: {c['border']}; }}
QToolButton:checked {{ background: {c['select']}; border-color: {c['accent']}; }}
QToolButton:pressed {{ background: {c['select']}; }}

/* ------------------------------------------------------------ docks & panels */
QDockWidget {{ titlebar-close-icon: none; }}
QDockWidget::title {{
    background: {c['panel']}; padding: 8px 10px; text-align: left;
    border-bottom: 2px solid {c['accent']}; font-weight: 700; letter-spacing: 0.5px;
}}
QDockWidget > QWidget {{ background: {c['panel']}; }}
QScrollArea, QScrollArea > QWidget > QWidget {{ background: {c['panel']}; border: none; }}
QGroupBox {{
    background: {c['panel2']}; border: 1px solid {c['border']}; border-radius: 10px;
    margin-top: 14px; padding: 12px 10px 10px 10px; font-weight: 600;
}}
QGroupBox::title {{
    subcontrol-origin: margin; left: 12px; padding: 0 6px;
    color: {c['accent']}; background: transparent;
}}
QLabel#Muted {{ color: {c['muted']}; }}
QLabel#H1 {{ font-size: 22pt; font-weight: 800; color: {c['text']}; }}
QLabel#H2 {{ font-size: 12pt; font-weight: 600; color: {c['muted']}; }}
QLabel#Badge {{
    background: {SKY}; color: {NAVY}; border-radius: 8px; padding: 2px 8px; font-weight: 700;
}}
QFrame#Card {{
    background: {c['panel']}; border: 1px solid {c['border']}; border-radius: 14px;
}}
QFrame#InfoCard {{
    background: {c['panel2']}; border: 1px solid {c['border']}; border-radius: 10px;
}}

/* ------------------------------------------------------------ inputs */
QLineEdit, QSpinBox, QDoubleSpinBox, QComboBox, QPlainTextEdit, QTextBrowser {{
    background: {c['input']}; border: 1px solid {c['border']}; border-radius: 6px;
    padding: 4px 6px; selection-background-color: {c['accent2']};
}}
QLineEdit:focus, QSpinBox:focus, QDoubleSpinBox:focus, QComboBox:focus {{ border-color: {c['accent']}; }}
QComboBox::drop-down {{ border: none; width: 18px; }}
QComboBox QAbstractItemView {{
    background: {c['panel']}; border: 1px solid {c['border']};
    selection-background-color: {SKY}; selection-color: {NAVY};
}}
QPushButton {{
    background: {c['panel2']}; border: 1px solid {c['border']}; border-radius: 7px;
    padding: 6px 14px; font-weight: 600;
}}
QPushButton:hover {{ border-color: {c['accent']}; }}
QPushButton:pressed {{ background: {c['select']}; }}
QPushButton:disabled {{ color: {c['muted']}; }}
QPushButton#Primary {{
    background: qlineargradient(x1:0, y1:0, x2:0, y2:1, stop:0 {SKY_LIGHT}, stop:1 {SKY});
    color: {NAVY}; border: 1px solid {SKY_DEEP};
}}
QPushButton#Primary:hover {{ background: {SKY_LIGHT}; }}
QPushButton#Big {{
    padding: 12px 18px; font-size: 11pt; text-align: left; border-radius: 10px;
}}
QCheckBox, QRadioButton {{ spacing: 7px; }}
QCheckBox::indicator, QRadioButton::indicator {{
    width: 15px; height: 15px; border: 1px solid {c['border']}; background: {c['input']};
}}
QCheckBox::indicator {{ border-radius: 4px; }}
QRadioButton::indicator {{ border-radius: 8px; }}
QCheckBox::indicator:checked, QRadioButton::indicator:checked {{
    background: {SKY}; border-color: {SKY_DEEP};
}}
QSlider::groove:horizontal {{ height: 5px; background: {c['border']}; border-radius: 2px; }}
QSlider::sub-page:horizontal {{ background: {SKY}; border-radius: 2px; }}
QSlider::handle:horizontal {{
    background: #FFFFFF; border: 2px solid {SKY_DEEP}; width: 12px; height: 12px;
    margin: -6px 0; border-radius: 8px;
}}

/* ------------------------------------------------------------ trees & tables */
QTreeView, QTreeWidget, QListWidget, QTableWidget {{
    background: {c['input']}; border: 1px solid {c['border']}; border-radius: 8px;
    alternate-background-color: {c['panel2']}; outline: none;
}}
QTreeView::item, QListWidget::item {{ padding: 3px 2px; border-radius: 4px; }}
QTreeView::item:hover, QListWidget::item:hover {{ background: {c['panel2']}; }}
QTreeView::item:selected, QListWidget::item:selected {{ background: {c['select']}; color: {c['text']}; }}
QHeaderView::section {{
    background: {c['panel2']}; border: none; border-bottom: 1px solid {c['border']};
    padding: 5px; font-weight: 600; color: {c['muted']};
}}
QTabWidget::pane {{ border: 1px solid {c['border']}; border-radius: 8px; top: -1px; }}
QTabBar::tab {{
    background: transparent; padding: 7px 14px; margin-right: 2px;
    border-top-left-radius: 7px; border-top-right-radius: 7px; color: {c['muted']}; font-weight: 600;
}}
QTabBar::tab:selected {{ background: {c['panel2']}; color: {c['text']}; border-bottom: 2px solid {c['accent']}; }}
QTabBar::tab:hover {{ color: {c['text']}; }}

QScrollBar:vertical {{ background: transparent; width: 10px; margin: 2px; }}
QScrollBar::handle:vertical {{ background: {c['border']}; border-radius: 4px; min-height: 24px; }}
QScrollBar::handle:vertical:hover {{ background: {c['muted']}; }}
QScrollBar:horizontal {{ background: transparent; height: 10px; margin: 2px; }}
QScrollBar::handle:horizontal {{ background: {c['border']}; border-radius: 4px; min-width: 24px; }}
QScrollBar::add-line, QScrollBar::sub-line {{ width: 0; height: 0; }}

QSplitter::handle {{ background: {c['border']}; }}
QSplitter::handle:horizontal {{ width: 3px; }}
QStatusBar {{
    background: {c['panel']}; border-top: 1px solid {c['border']}; color: {c['muted']};
}}
QStatusBar QLabel {{ color: {c['muted']}; padding: 0 6px; }}
QProgressBar {{
    background: {c['input']}; border: 1px solid {c['border']}; border-radius: 6px;
    text-align: center; height: 14px; color: {c['text']};
}}
QProgressBar::chunk {{
    background: qlineargradient(x1:0, y1:0, x2:1, y2:0, stop:0 {SKY_DEEP}, stop:1 {SKY});
    border-radius: 5px;
}}
"""
