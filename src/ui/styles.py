"""Themes (dark "Graphite" and light) and the application style sheet.

Every color lives in `Colors`, switched in place by `set_theme()`. The whole UI
is styled by ONE style sheet (`Styles.app()`, by object name) plus a few
custom-painted widgets that read `Colors` when they paint: switching theme is
just "set the style sheet again and repaint".
"""

import sys

from PySide6.QtGui import QColor, QPalette


def get_system_font() -> str:
    """Get the appropriate system font for the current platform"""
    if sys.platform == "darwin":
        return ".AppleSystemUIFont"
    if sys.platform == "win32":
        return "Segoe UI"
    return "Sans"


SYSTEM_FONT = get_system_font()

DARK = "dark"
LIGHT = "light"

_THEMES = {
    DARK: {
        "BG": "#101114",            # window / preview background
        "SIDEBAR": "#16171B",
        "SURFACE": "#1A1C20",       # photo tiles
        "CONTROL": "#1E2025",       # secondary buttons
        "CONTROL_HOVER": "#262931",
        "CHIP": "#2A2D35",          # selected segment
        "INSET": "#0E0F12",         # segmented control track
        "BORDER": "#24262C",
        "BORDER_STRONG": "#343741",
        "TEXT": "#ECEDEF",
        "TEXT_SECONDARY": "#B8BCC4",
        "TEXT_MUTED": "#9BA1AB",
        "PRIMARY": "#5B5FE8",
        "PRIMARY_HOVER": "#4C50D6",
        "PRIMARY_TEXT": "#C7CAFF",  # accent used as text
        "PRIMARY_SOFT": "#23253A",
        "DANGER": "#F28B82",
        "DANGER_SOFT": "#3A2326",
        "SUCCESS": "#3DD68C",
        "OVERLAY": "#000000B3",
        "ON_OVERLAY": "#FFFFFF",
    },
    LIGHT: {
        "BG": "#F4F5F7",
        "SIDEBAR": "#FFFFFF",
        "SURFACE": "#FFFFFF",
        "CONTROL": "#FFFFFF",
        "CONTROL_HOVER": "#F0F1F5",
        "CHIP": "#FFFFFF",
        "INSET": "#ECEEF2",
        "BORDER": "#E3E5EA",
        "BORDER_STRONG": "#D0D3DA",
        "TEXT": "#17181C",
        "TEXT_SECONDARY": "#3F434B",
        "TEXT_MUTED": "#5F6570",
        "PRIMARY": "#4F53DE",
        "PRIMARY_HOVER": "#4246C8",
        "PRIMARY_TEXT": "#3D41C4",
        "PRIMARY_SOFT": "#E8E9FD",
        "DANGER": "#C62828",
        "DANGER_SOFT": "#FDECEC",
        "SUCCESS": "#1E9E62",
        "OVERLAY": "#000000A6",
        "ON_OVERLAY": "#FFFFFF",
    },
}


class Colors:
    """Current theme colors (class attributes, replaced by set_theme)."""
    THEME = DARK


def set_theme(name: str) -> None:
    name = name if name in _THEMES else DARK
    Colors.THEME = name
    for key, value in _THEMES[name].items():
        setattr(Colors, key, value)


set_theme(DARK)


def qcolor(hex_color: str, alpha: int = None) -> QColor:
    """QColor from '#RRGGBB' or '#RRGGBBAA' (CSS order)."""
    h = hex_color.lstrip('#')
    color = QColor(int(h[0:2], 16), int(h[2:4], 16), int(h[4:6], 16))
    if len(h) == 8:
        color.setAlpha(int(h[6:8], 16))
    if alpha is not None:
        color.setAlpha(alpha)
    return color


def _rgba(hex_color: str) -> str:
    """'#RRGGBBAA' -> Qt style sheet rgba()."""
    c = qcolor(hex_color)
    return f"rgba({c.red()}, {c.green()}, {c.blue()}, {c.alpha()})"


def palette() -> QPalette:
    """Fusion palette matching the theme (message boxes, menus, tooltips...)."""
    c = Colors
    p = QPalette()
    for role, value in (
        (QPalette.ColorRole.Window, c.SIDEBAR), (QPalette.ColorRole.WindowText, c.TEXT),
        (QPalette.ColorRole.Base, c.BG), (QPalette.ColorRole.AlternateBase, c.SURFACE),
        (QPalette.ColorRole.Text, c.TEXT), (QPalette.ColorRole.Button, c.CONTROL),
        (QPalette.ColorRole.ButtonText, c.TEXT), (QPalette.ColorRole.ToolTipBase, c.SIDEBAR),
        (QPalette.ColorRole.ToolTipText, c.TEXT), (QPalette.ColorRole.Highlight, c.PRIMARY),
        (QPalette.ColorRole.HighlightedText, "#FFFFFF"), (QPalette.ColorRole.PlaceholderText, c.TEXT_MUTED),
        (QPalette.ColorRole.Link, c.PRIMARY_TEXT),
    ):
        p.setColor(role, qcolor(value))
    p.setColor(QPalette.ColorGroup.Disabled, QPalette.ColorRole.ButtonText, qcolor(c.TEXT_MUTED))
    p.setColor(QPalette.ColorGroup.Disabled, QPalette.ColorRole.Text, qcolor(c.TEXT_MUTED))
    return p


class Styles:
    """QSS for the application"""

    @staticmethod
    def app() -> str:
        c = Colors
        return f"""
            QWidget {{
                font-family: '{SYSTEM_FONT}';
                font-size: 13px;
                color: {c.TEXT};
            }}
            QMainWindow, QWidget#central, QWidget#content, QWidget#gridContainer, QWidget#grid {{
                background: {c.BG};
            }}
            QToolTip {{
                background: {c.SIDEBAR}; color: {c.TEXT};
                border: 1px solid {c.BORDER_STRONG}; padding: 6px 8px; border-radius: 6px;
            }}

            /* ---------- sidebar ---------- */
            QFrame#sidebar {{
                background: {c.SIDEBAR};
                border: none;
                border-right: 1px solid {c.BORDER};
            }}
            QWidget#sidebarInner, QWidget#sidebarFooter {{ background: transparent; }}
            QLabel#appTitle {{ font-size: 16px; font-weight: 700; }}
            QLabel#appSubtitle, QLabel#mutedLabel {{ font-size: 12px; color: {c.TEXT_MUTED}; }}
            QLabel#sectionLabel {{
                font-size: 11px; font-weight: 600; letter-spacing: 1px; color: {c.TEXT_MUTED};
            }}
            QLabel#summary {{ font-size: 13px; color: {c.TEXT_SECONDARY}; }}
            QLabel#hint {{ font-size: 13px; color: {c.TEXT_SECONDARY}; }}
            QFrame#dropZone {{
                border: 2px dashed {c.BORDER_STRONG};
                border-radius: 12px;
                background: transparent;
            }}
            QFrame#dropZone[active="true"] {{
                border-color: {c.PRIMARY};
                background: {c.PRIMARY_SOFT};
            }}

            /* ---------- buttons ---------- */
            QPushButton {{
                background: {c.CONTROL}; color: {c.TEXT};
                border: 1px solid {c.BORDER_STRONG}; border-radius: 9px;
                padding: 0 14px; min-height: 40px; font-weight: 600;
            }}
            QPushButton:hover {{ background: {c.CONTROL_HOVER}; }}
            QPushButton:focus {{ border-color: {c.PRIMARY}; }}
            QPushButton:disabled {{ color: {c.TEXT_MUTED}; }}
            QPushButton#primary, QPushButton#export {{
                background: {c.PRIMARY}; color: #FFFFFF; border: none;
            }}
            QPushButton#primary:hover, QPushButton#export:hover {{ background: {c.PRIMARY_HOVER}; }}
            QPushButton#primary:focus, QPushButton#export:focus {{ border: 2px solid {c.PRIMARY_TEXT}; }}
            QPushButton#export {{ min-height: 52px; font-size: 15px; border-radius: 11px; }}
            QPushButton#export:disabled {{ background: {c.CHIP}; color: {c.TEXT_MUTED}; }}
            QPushButton#dangerLink {{
                background: transparent; border: none; color: {c.DANGER};
                padding: 0 8px; min-height: 34px; font-weight: 500;
            }}
            QPushButton#dangerLink:hover {{ background: {c.DANGER_SOFT}; }}
            QPushButton#dangerLink:disabled {{ color: {c.TEXT_MUTED}; background: transparent; }}

            /* segmented controls (size, language, theme) */
            QFrame#segmentGroup {{
                background: {c.INSET}; border: 1px solid {c.BORDER}; border-radius: 10px;
            }}
            QFrame#segmentGroup QPushButton {{
                background: transparent; border: none; border-radius: 7px;
                color: {c.TEXT_SECONDARY}; font-weight: 500; min-height: 34px; padding: 0 8px;
            }}
            QFrame#segmentGroup QPushButton:hover {{ color: {c.TEXT}; }}
            QFrame#segmentGroup QPushButton:checked {{
                background: {c.CHIP}; color: {c.TEXT}; font-weight: 600;
                border: 1px solid {c.BORDER if Colors.THEME == LIGHT else c.CHIP};
            }}
            QFrame#segmentGroup QPushButton:focus {{ border: 1px solid {c.PRIMARY}; }}
            QFrame#segmentGroup[small="true"] QPushButton {{ min-height: 28px; font-size: 12px; }}

            /* ---------- preview header ---------- */
            QWidget#header {{ background: {c.BG}; border-bottom: 1px solid {c.BORDER}; }}
            QLabel#previewTitle {{ font-size: 18px; font-weight: 600; }}
            QFrame#selectionPill {{
                background: {c.CONTROL}; border: 1px solid {c.BORDER_STRONG}; border-radius: 10px;
            }}
            QLabel#selectionLabel {{ color: {c.PRIMARY_TEXT}; font-weight: 600; }}
            QPushButton#iconBtn, QPushButton#iconDanger {{
                background: {c.CHIP}; border: none; border-radius: 8px;
                min-width: 36px; max-width: 36px; min-height: 36px; max-height: 36px; padding: 0;
            }}
            QPushButton#iconBtn:hover {{ background: {c.PRIMARY}; }}
            QPushButton#iconDanger:hover {{ background: {c.DANGER_SOFT}; }}
            QPushButton#iconBtn:focus, QPushButton#iconDanger:focus {{ border: 1px solid {c.PRIMARY}; }}

            /* ---------- grid ---------- */
            QScrollArea {{ background: {c.BG}; border: none; }}
            QPushButton#loadMore {{
                background: {c.SURFACE}; border: 2px dashed {c.BORDER_STRONG}; border-radius: 12px;
                min-height: 56px; font-weight: 500;
            }}
            QPushButton#loadMore:hover {{ border-color: {c.PRIMARY}; color: {c.PRIMARY_TEXT}; }}
            QPushButton#loadMore[dragHover="true"] {{
                border: 2px solid {c.PRIMARY}; background: {c.PRIMARY_SOFT}; color: {c.PRIMARY_TEXT};
            }}
            QLabel#emptyTitle {{ font-size: 18px; font-weight: 600; }}
            QLabel#emptyText {{ font-size: 13px; color: {c.TEXT_MUTED}; }}
            QPushButton#cardAction {{
                background: {_rgba(c.OVERLAY)}; color: {c.ON_OVERLAY}; border: none; border-radius: 8px;
                min-height: 32px; max-height: 32px; padding: 0;
            }}
            QPushButton#cardAction:hover {{ background: {c.PRIMARY}; }}

            /* ---------- scroll bars ---------- */
            QScrollBar:vertical {{ background: transparent; width: 10px; margin: 2px; }}
            QScrollBar::handle:vertical {{ background: {c.BORDER_STRONG}; min-height: 30px; border-radius: 3px; }}
            QScrollBar::handle:vertical:hover {{ background: {c.TEXT_MUTED}; }}
            QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical {{ height: 0; }}
            QScrollBar::add-page:vertical, QScrollBar::sub-page:vertical {{ background: transparent; }}
            QScrollBar:horizontal {{ height: 0; }}

            /* ---------- dialogs ---------- */
            QMessageBox, QProgressDialog {{ background: {c.SIDEBAR}; }}
            QMessageBox QPushButton, QProgressDialog QPushButton {{ min-width: 90px; }}
            QProgressBar {{
                border: none; border-radius: 6px; background: {c.INSET};
                min-height: 12px; max-height: 12px; text-align: center; color: transparent;
            }}
            QProgressBar::chunk {{ background: {c.PRIMARY}; border-radius: 6px; }}
        """

    @staticmethod
    def viewer() -> str:
        c = Colors
        return f"""
            QFrame#viewerFrame {{
                background: {c.SIDEBAR}; border-radius: 16px; border: 1px solid {c.BORDER_STRONG};
            }}
            QFrame#viewerImage {{ background: {c.BG}; border-radius: 12px; }}
            QLabel {{ background: transparent; color: {c.TEXT}; }}
            QLabel#viewerTitle {{ font-size: 14px; font-weight: 600; }}
            QLabel#viewerInfo {{ font-size: 12px; color: {c.TEXT_MUTED}; }}
            QLabel#viewerError {{ color: {c.DANGER}; font-size: 15px; }}
            QPushButton {{
                background: {c.CONTROL}; color: {c.TEXT}; border: 1px solid {c.BORDER_STRONG};
                border-radius: 9px; min-height: 38px; padding: 0 16px; font-weight: 600;
            }}
            QPushButton:hover {{ background: {c.CONTROL_HOVER}; }}
            QPushButton#primary {{ background: {c.PRIMARY}; color: #FFFFFF; border: none; }}
            QPushButton#primary:hover {{ background: {c.PRIMARY_HOVER}; }}
            QPushButton#closeX {{
                border-radius: 19px; min-width: 38px; max-width: 38px; min-height: 38px; max-height: 38px;
                padding: 0; font-size: 20px; color: {c.TEXT_SECONDARY};
            }}
            QPushButton#closeX:hover {{ background: {c.DANGER_SOFT}; color: {c.DANGER}; }}
        """
