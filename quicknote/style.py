"""Colors, vector artwork and Qt widget styles."""

from dataclasses import dataclass, replace

from PySide6.QtCore import Qt
from PySide6.QtGui import QColor, QIcon, QPainter, QPalette, QPixmap
from PySide6.QtSvg import QSvgRenderer
from PySide6.QtWidgets import QApplication

from .storage import Options


@dataclass(frozen=True)
class Colors:
    paper: str
    ink: str
    muted: str
    line: str
    soft: str
    accent: str
    button_ink: str
    dark: bool = False

    @property
    def warning(self) -> str:
        if self.paper == "#000000":
            return self.accent
        return "#ffb0a4" if self.dark else "#a13227"


THEMES = {
    "Defne": Colors("#fffef9", "#1b322b", "#53675f", "#dce4db", "#ebf2e9", "#23694f", "#ffffff"),
    "Gece": Colors(
        "#1b2029", "#f3f6ff", "#b0bed1", "#394352", "#2a3443", "#9dc5ff", "#14273d", True
    ),
    "Lavanta": Colors("#fcf9ff", "#32253e", "#6c5b78", "#e6ddeb", "#f1eafa", "#705093", "#ffffff"),
    "Kâğıt": Colors("#fff8eb", "#382b21", "#74604e", "#e4d7c5", "#f4e9d6", "#94452d", "#ffffff"),
    "Yüksek kontrast": Colors(
        "#000000", "#ffffff", "#ffffff", "#ffffff", "#222222", "#ffed41", "#000000", True
    ),
}
ACCENTS = {
    "Yeşil": ("#176348", "#8ee3bd"),
    "Mavi": ("#2058ab", "#99caff"),
    "Mor": ("#7141a1", "#ddafff"),
    "Mercan": ("#a43e35", "#ffada0"),
}


def colors(config: Options) -> Colors:
    theme = config.theme
    if theme == "Sistem":
        dark = QApplication.styleHints().colorScheme() == Qt.ColorScheme.Dark
        theme = "Gece" if dark else "Defne"
    c = THEMES.get(theme, THEMES["Defne"])
    if config.accent in ACCENTS and theme != "Yüksek kontrast":
        c = replace(c, accent=ACCENTS[config.accent][int(c.dark)])
    return c


PATHS = {
    "search": "M17.5 10.5a7 7 0 1 1-14 0 7 7 0 1 1 14 0ZM16 16l5 5",
    "star": "M12 3l2.9 5.9 6.5.9-4.7 4.6 1.1 6.5-5.8-3.1-5.8 3.1 1.1-6.5-4.7-4.6 6.5-.9Z",
    "cloud": "M7 18h11a4 4 0 0 0 0-8 6 6 0 0 0-11.8-1A4.6 4.6 0 0 0 7 18Z",
    "folder": "M3 6a2 2 0 0 1 2-2h5l2 3h7a2 2 0 0 1 2 2v9a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2Z M3 10h18",
    "close": "M6 6l12 12M6 18L18 6",
    "settings": "M3 7h4m4 0h10M3 17h10m4 0h4 M11 7a2.5 2.5 0 1 1-5 0 2.5 2.5 0 1 1 5 0 M18 17a2.5 2.5 0 1 1-5 0 2.5 2.5 0 1 1 5 0",
    "note": "M5 3h14a1 1 0 0 1 1 1v11l-6 6H5a1 1 0 0 1-1-1V4a1 1 0 0 1 1-1Z M14 21v-6h6 M8 8h8 M8 12h5",
    "enter": "M20 5v8a2 2 0 0 1-2 2H4m5-5-5 5 5 5",
    "check": "M4 12l5 5L20 6",
    "down": "M5 9l7 7 7-7",
    "up": "M5 15l7-7 7 7",
}


def icon(name: str, color: str, size: int = 20) -> QIcon:
    svg = f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 24 24"><path d="{PATHS[name]}" stroke="{color}" stroke-width="1.8" fill="none" stroke-linejoin="round" stroke-linecap="round"/></svg>'
    return render(svg, size)


def render(svg: str, size: int) -> QIcon:
    pixmap = QPixmap(size * 3, size * 3)
    pixmap.fill(Qt.GlobalColor.transparent)
    painter = QPainter(pixmap)
    QSvgRenderer(svg.encode()).render(painter)
    painter.end()
    pixmap.setDevicePixelRatio(3)
    return QIcon(pixmap)


def logo(size: int = 64, theme: Colors | None = None) -> QIcon:
    cover = theme.accent if theme else "#19624d"
    paper = theme.button_ink if theme else "#fffde9"
    return render(
        f"""<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 64 64">
    <rect width="64" height="64" rx="18" fill="{cover}"/>
    <path d="M15 15Q15 12 19 12H45Q49 12 49 16V38L35 52H19Q15 52 15 48Z" fill="{paper}"/>
    <path d="M35 52V42Q35 38 39 38H49Z" fill="{cover}" fill-opacity="0.35"/>
    <path d="M23 23H40M23 31H34" stroke="{cover}" stroke-width="4" stroke-linecap="round"/>
    </svg>""",
        size,
    )


def palette(c: Colors) -> QPalette:
    p = QPalette()
    roles = QPalette.ColorRole
    for role, value in {
        roles.Window: c.paper,
        roles.Base: c.paper,
        roles.Button: c.soft,
        roles.WindowText: c.ink,
        roles.Text: c.ink,
        roles.ButtonText: c.ink,
        roles.Mid: c.muted,
        roles.Dark: c.muted,
        roles.Light: c.line,
        roles.PlaceholderText: c.muted,
        roles.Highlight: c.accent,
        roles.HighlightedText: c.button_ink,
        roles.ToolTipBase: c.paper,
        roles.ToolTipText: c.ink,
        roles.Link: c.accent,
    }.items():
        p.setColor(role, QColor(value))
    return p


def indicators(c: Colors, directory: str) -> str:
    # Qt stylesheets require file URLs for custom control images.
    def url(name: str, color: str) -> str:
        path = f"{directory}/{name}-{color[1:]}.png"
        icon(name, color).pixmap(36, 36).save(path)
        return f'url("{path}")'

    down = url("down", c.muted)
    return f"""
    QComboBox::down-arrow {{ image: {down}; width: 16px; height: 16px; }}
    QSpinBox::up-arrow {{ image: {url("up", c.muted)}; width: 12px; height: 12px; }}
    QSpinBox::down-arrow {{ image: {down}; width: 12px; height: 12px; }}
    """


def sheet(c: Colors) -> str:
    hover = (
        QColor(c.accent).darker(113).name() if not c.dark else QColor(c.accent).lighter(110).name()
    )
    return f"""
    QMenu, QMessageBox, QInputDialog, QWidget#page, QScrollArea {{ background: {c.paper}; color: {c.ink}; }}
    QDialog {{ color: {c.ink}; }}
    QDialog QLabel, QDialog QLineEdit, QDialog QComboBox, QDialog QSpinBox, QDialog QPushButton, QListWidget {{ font-size: 14px; }}
    QFrame#segments {{ background: {c.soft}; border-radius: 11px; }}
    QPushButton#segment {{ background: transparent; color: {c.muted}; border: 1px solid transparent; padding: 7px 3px; border-radius: 8px; font-weight: 500; }}
    QPushButton#segment:checked {{ background: {c.paper}; border: 1px solid {c.line}; color: {c.accent}; font-weight: 600; }}
    QPushButton#segment:focus {{ border-color: {c.accent}; }}
    QPushButton#segment:hover {{ color: {c.accent}; }}
    QFrame#destinations {{ border: 0; background: transparent; }}
    QPushButton#destination {{ background: {c.paper}; color: {c.ink}; padding: 10px 3px;
        border: 1px solid {c.line}; border-radius: 10px; font-weight: 500; }}
    QPushButton#destination:hover {{ border-color: {c.muted}; }}
    QPushButton#destination:checked {{ color: {c.accent}; background: {c.soft};
        border: 1px solid {c.accent}; font-weight: 600; }}
    QPushButton#destination:focus {{ border: 2px solid {c.accent}; padding: 9px 2px; }}
    QLabel#heading {{ font-weight: 600; font-size: 20px; }}
    QLabel#field {{ font-weight: 600; color: {c.accent}; }}
    QLabel#keycap, QLabel#badge {{ color: {c.accent}; font-weight: 600; font-size: 12px; background: {c.soft}; padding: 4px 9px; border-radius: 6px; }}
    QComboBox QAbstractItemView {{ background: {c.paper}; color: {c.ink}; selection-color: {c.button_ink}; selection-background-color: {c.accent}; outline: 0; }}
    QComboBox QLineEdit {{ background: transparent; border: 0; padding: 0; }}
    QLineEdit {{ placeholder-text-color: {c.muted}; }}
    QScrollBar:vertical {{ width: 16px; background: transparent; margin: 0; border: 0; }}
    QScrollBar::handle:vertical {{ background: {c.muted}; margin: 2px 4px 2px 6px; border-radius: 3px; min-height: 32px; }}
    QScrollBar::handle:vertical:hover, QScrollBar::handle:vertical:pressed {{ background: {c.accent}; }}
    QScrollBar::sub-line:vertical, QScrollBar::add-line:vertical {{ height: 0; }}
    QScrollBar::add-page:vertical, QScrollBar::sub-page:vertical {{ background: transparent; }}
    QFrame#card {{ background: {c.paper}; border: 1px solid {c.line}; border-radius: 20px; }}
    QLabel, QCheckBox, QRadioButton {{ color: {c.ink}; background: transparent; }}
    QDialog QCheckBox {{ font-size: 14px; }}
    QLabel#brand {{ font-size: 18px; font-weight: 600; }}
    QLabel#secondary {{ color: {c.muted}; font-size: 13px; }}
    QFrame#rule {{ background: {c.line}; border: none; }}
    QListWidget#notes {{ background: {c.paper}; border: 1px solid {c.line}; border-radius: 12px; padding: 5px; outline: 0; }}
    QLineEdit#search {{ padding: 9px 8px; border-radius: 10px; }}
    QPushButton#primary:disabled {{ background: {c.soft}; color: {c.muted}; }}
    QPlainTextEdit {{ background: transparent; color: {c.ink}; placeholder-text-color: {c.muted}; border: 0; padding: 0; }}
    QPushButton, QToolButton {{ color: {c.ink}; background: {c.soft};
        border: 2px solid transparent; border-radius: 9px; padding: 6px 12px; font-weight: 500; }}
    QToolButton {{ padding: 4px; background: transparent; }}
    QPushButton:hover, QToolButton:hover {{ background: {c.soft}; color: {c.accent}; }}
    QPushButton#primary {{ background: {c.accent}; color: {c.button_ink};
        font-size: 14px; font-weight: 600; padding: 7px 14px; }}
    QPushButton#primary:hover {{ background: {hover}; }}
    QPushButton:focus, QToolButton:focus {{ border: 2px solid {c.accent}; }}
    QPushButton#primary:focus {{ border: 2px solid {c.button_ink}; }}
    QLineEdit, QSpinBox, QComboBox {{ border: 1px solid {c.line}; border-radius: 6px;
        padding: 6px; background: {c.paper}; color: {c.ink}; min-height: 20px; }}
    QLineEdit:focus, QSpinBox:focus, QComboBox:focus {{ border: 1px solid {c.accent}; }}
    QComboBox::drop-down {{ border: 0; width: 26px; }}
    QSpinBox::up-button, QSpinBox::down-button {{ border: 0; width: 20px; }}
    QMenu {{ border: 1px solid {c.line}; padding: 5px; }}
    QMenu::item {{ padding: 7px 16px; border-radius: 5px; }}
    QMenu::item:selected {{ background: {c.accent}; color: {c.button_ink}; }}
    QToolTip {{ background: {c.paper}; color: {c.ink}; border: 1px solid {c.line}; padding: 4px; }}
    """
