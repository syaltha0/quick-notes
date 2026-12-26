"""Colors, vector artwork and Qt widget styles."""

import re
from dataclasses import dataclass, replace
from functools import lru_cache

from PySide6.QtCore import Qt
from PySide6.QtGui import QColor, QIcon, QPainter, QPalette, QPixmap
from PySide6.QtSvg import QSvgRenderer
from PySide6.QtWidgets import QApplication, QMenu, QWidget

from ..core.i18n import N_
from ..core.options import Options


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
    contrast: bool = False

    @property
    def warning(self) -> str:
        if self.contrast:
            return self.accent
        return "#ffb0a4" if self.dark else "#a13227"


THEMES = {
    "laurel": Colors("#fffef9", "#1b322b", "#53675f", "#dce4db", "#ebf2e9", "#23694f", "#ffffff"),
    "paper": Colors("#fff8eb", "#382b21", "#6f5b4a", "#e4d7c5", "#f4e9d6", "#8f422b", "#ffffff"),
    "lavender": Colors("#fcf9ff", "#32253e", "#6c5b78", "#e6ddeb", "#f1eafa", "#705093", "#ffffff"),
    "sky": Colors("#f9fcff", "#1c2b3a", "#52667a", "#d8e3ed", "#e7f0f8", "#1f5f99", "#ffffff"),
    "rose": Colors("#fff9f9", "#3b2329", "#7a5660", "#eddbdf", "#f9eaed", "#a03352", "#ffffff"),
    "night": Colors(
        "#1b2029", "#f3f6ff", "#b0bed1", "#394352", "#2a3443", "#9dc5ff", "#14273d", True
    ),
    "forest": Colors(
        "#17211d", "#edf6f0", "#a9bfb3", "#33463d", "#24332c", "#8edbb4", "#0f2a1d", True
    ),
    "plum": Colors(
        "#231c2b", "#f8f1fc", "#c3b2cf", "#463a52", "#352a40", "#dcb3f5", "#31163f", True
    ),
    "black": Colors(
        "#000000", "#f2f2f2", "#b4b4b4", "#333333", "#1c1c1c", "#f2f2f2", "#000000", True
    ),
    "contrast": Colors(
        "#000000", "#ffffff", "#ffffff", "#ffffff", "#222222", "#ffed41", "#000000", True, True
    ),
    "contrast-light": Colors(
        "#ffffff", "#000000", "#000000", "#000000", "#ececec", "#0000b8", "#ffffff", False, True
    ),
}
THEME_NAMES = {
    "laurel": N_("Laurel"),
    "paper": N_("Paper"),
    "lavender": N_("Lavender"),
    "sky": N_("Sky"),
    "rose": N_("Rose"),
    "night": N_("Night"),
    "forest": N_("Forest"),
    "plum": N_("Plum"),
    "black": N_("Black"),
    "contrast": N_("Dark contrast"),
    "contrast-light": N_("Light contrast"),
    "system": N_("Automatic"),
}
ACCENTS = {
    "green": ("#176348", "#8ee3bd"),
    "blue": ("#2058ab", "#99caff"),
    "purple": ("#7141a1", "#ddafff"),
    "coral": ("#a43e35", "#ffada0"),
    "amber": ("#855200", "#ffc966"),
    "pink": ("#a32a68", "#ffa8cf"),
}
ACCENT_NAMES = {
    "auto": N_("From the theme"),
    "green": N_("Green"),
    "blue": N_("Blue"),
    "purple": N_("Purple"),
    "coral": N_("Coral"),
    "amber": N_("Amber"),
    "pink": N_("Pink"),
    "custom": N_("Custom"),
}


def luminance(value: str) -> float:
    channels = [int(value[i : i + 2], 16) / 255 for i in (1, 3, 5)]
    red, green, blue = (
        c / 12.92 if c <= 0.04045 else ((c + 0.055) / 1.055) ** 2.4 for c in channels
    )
    return 0.2126 * red + 0.7152 * green + 0.0722 * blue


def contrast(a: str, b: str) -> float:
    high, low = sorted((luminance(a), luminance(b)), reverse=True)
    return (high + 0.05) / (low + 0.05)


@lru_cache(maxsize=64)
def readable(value: str, paper: str, soft: str, dark: bool) -> str:
    """Move a custom color toward black or white until text in that color is legible."""
    color = QColor(value)
    hue = max(0.0, color.hslHueF())
    saturation, lightness = color.hslSaturationF(), color.lightnessF()
    while min(contrast(color.name(), paper), contrast(color.name(), soft)) < 4.5:
        lightness += 0.02 if dark else -0.02
        if not 0 <= lightness <= 1:
            return "#ffffff" if dark else "#000000"
        color = QColor.fromHslF(hue, saturation, lightness)
    return color.name()


def active_colors(widget: QWidget) -> Colors:
    """The colors of the panel that a control was placed in."""
    found = getattr(widget.window(), "last_colors", None)
    assert isinstance(found, Colors)
    return found


def system_theme() -> str:
    hints = QApplication.styleHints()
    dark = hints.colorScheme() == Qt.ColorScheme.Dark
    # Available from Qt 6.10. Older versions keep the regular theme.
    accessibility = getattr(hints, "accessibility", None)
    if accessibility:
        preference = accessibility().contrastPreference()
        if preference == Qt.ContrastPreference.HighContrast:
            return "contrast" if dark else "contrast-light"
    return "night" if dark else "laurel"


def colors(config: Options) -> Colors:
    theme = system_theme() if config.theme == "system" else config.theme
    c = THEMES.get(theme, THEMES["laurel"])
    if c.contrast:
        return c
    if config.accent in ACCENTS:
        accent = ACCENTS[config.accent][int(c.dark)]
    elif re.fullmatch(r"#[0-9a-fA-F]{6}", config.accent):
        accent = config.accent
    else:
        return c
    accent = readable(accent, c.paper, c.soft, c.dark)
    ink = max(("#ffffff", "#101418"), key=lambda value: contrast(value, accent))
    return replace(c, accent=accent, button_ink=ink)


PATHS = {
    "search": "M17.5 10.5a7 7 0 1 1-14 0 7 7 0 1 1 14 0ZM16 16l5 5",
    "star": "M12 3l2.9 5.9 6.5.9-4.7 4.6 1.1 6.5-5.8-3.1-5.8 3.1 1.1-6.5-4.7-4.6 6.5-.9Z",
    "cloud": "M7 18h11a4 4 0 0 0 0-8 6 6 0 0 0-11.8-1A4.6 4.6 0 0 0 7 18Z",
    "folder": "M3 6a2 2 0 0 1 2-2h5l2 3h7a2 2 0 0 1 2 2v9a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2Z M3 10h18",
    "close": "M6 6l12 12M6 18L18 6",
    "settings": "M3 7h4m4 0h10M3 17h10m4 0h4 M11 7a2.5 2.5 0 1 1-5 0 2.5 2.5 0 1 1 5 0 "
    "M18 17a2.5 2.5 0 1 1-5 0 2.5 2.5 0 1 1 5 0",
    "note": "M5 3h14a1 1 0 0 1 1 1v11l-6 6H5a1 1 0 0 1-1-1V4a1 1 0 0 1 1-1Z M14 21v-6h6 "
    "M8 8h8 M8 12h5",
    "enter": "M20 5v8a2 2 0 0 1-2 2H4m5-5-5 5 5 5",
    "check": "M4 12l5 5L20 6",
    "down": "M5 9l7 7 7-7",
    "up": "M5 15l7-7 7 7",
    "plus": "M12 5v14M5 12h14",
    "minus": "M5 12h14",
    "pen": "M4 20l1-4L16 5l3 3L8 19Z M14 7l3 3",
    "palette": "M12 3a9 9 0 1 0 0 18c1.6 0 2-1 1.6-2.2-.5-1.6.4-2.8 2-2.8H18a3 3 0 0 0 3-3c0-5.6-4-10-9-10Z"
    " M8 10v.01M12 7.500v.01M16 10v.01M7.500 14v.01",
    "keyboard": "M4 6h16a1 1 0 0 1 1 1v10a1 1 0 0 1-1 1H4a1 1 0 0 1-1-1V7a1 1 0 0 1 1-1Z "
    "M7 10v.01M11 10v.01M15 10v.01M17.500 10v.01M8 14h8",
    "person": "M14 4.500a2 2 0 1 1-4 0 2 2 0 1 1 4 0Z M4 9c5 1.500 11 1.500 16 0M10 10v5l-2 6M14 10v5l2 6",
    "info": "M21 12a9 9 0 1 1-18 0 9 9 0 1 1 18 0ZM12 11v5M12 8v.01",
    "code": "M8 7l-5 5 5 5M16 7l5 5-5 5M14 4l-4 16",
    "scale": "M12 4v16M7 20h10M5 7h14M5 7l-3 7a3.200 3.200 0 0 0 6 0ZM19 7l-3 7a3.200 3.200 0 0 0 6 0Z",
    "list": "M8 6h12M8 12h12M8 18h12M4 6v.01M4 12v.01M4 18v.01",
    "bug": "M8 9a4 4 0 0 1 8 0v5a4 4 0 0 1-8 0ZM12 10v8M4 8l4 2M20 8l-4 2M3 14h5M16 14h5M5 20l4-3M19 20l-4-3M9 3l1.500 2M15 3l-1.500 2",
    "gift": "M4 11h16v9H4ZM3 7h18v4H3ZM12 7v13M12 7c-5 0-5-5-2-4 1.500.5 2 4 2 4Zm0 0c5 0 5-5 2-4-1.500.5-2 4-2 4Z",
    "eye": "M2.500 12S6 5.500 12 5.500 21.500 12 21.500 12 18 18.500 12 18.500 2.500 12 2.500 12Z"
    "M15 12a3 3 0 1 1-6 0 3 3 0 1 1 6 0Z",
    "image": "M5 4h14a2 2 0 0 1 2 2v12a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2V6a2 2 0 0 1 2-2Z"
    "M3 16l5-5 4 4 3-3 6 5M16 8.500v.01",
    "undo": "M4 9h10a5 5 0 0 1 0 10H9M8 5L4 9l4 4",
}


@lru_cache(maxsize=256)
def icon(name: str, color: str, size: int = 20) -> QIcon:
    svg = (
        '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 24 24">'
        f'<path d="{PATHS[name]}" stroke="{color}" stroke-width="1.8" fill="none" '
        'stroke-linejoin="round" stroke-linecap="round"/></svg>'
    )
    return render(svg, size)


def render(svg: str, size: int) -> QIcon:
    pixmap = QPixmap(size * 3, size * 3)
    pixmap.fill(Qt.GlobalColor.transparent)
    painter = QPainter(pixmap)
    QSvgRenderer(svg.encode()).render(painter)
    painter.end()
    pixmap.setDevicePixelRatio(3)
    return QIcon(pixmap)


# The mark is a folded note whose last line is the Enter key: type, press Enter, done.
MARK = """<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 64 64">
    <defs><linearGradient id="g" x1="0" y1="0" x2="1" y2="1">
    <stop offset="0" stop-color="{top}"/><stop offset="1" stop-color="{bottom}"/>
    </linearGradient></defs>
    <rect width="64" height="64" rx="15" fill="url(#g)"/>
    <g transform="translate(-4.65 -4.8) scale(1.15)">
    <path d="M18 11h19l12 12v25a5 5 0 0 1-5 5H18a5 5 0 0 1-5-5V16a5 5 0 0 1 5-5Z" fill="{paper}"/>
    <path d="M37 11l12 12h-8a4 4 0 0 1-4-4Z" fill="{fold}"/>
    <path d="M21 23h9" stroke="{line}" stroke-width="4.500" stroke-linecap="round" fill="none"/>
    <path d="M41 31v5a4 4 0 0 1-4 4H22m6-6.500L21.500 40l6.500 6.500" stroke="{line}"
    stroke-width="4.500" stroke-linecap="round" stroke-linejoin="round" fill="none"/>
    </g></svg>"""


def mark_svg(theme: Colors | None = None) -> str:
    if theme is None:
        return MARK.format(
            top="#2f8a68", bottom="#164a39", paper="#fffdf2", fold="#bfe0cb", line="#1d6049"
        )
    sheet_color, ink = QColor(theme.button_ink), QColor(theme.accent)
    fold = QColor(
        (2 * sheet_color.red() + ink.red()) // 3,
        (2 * sheet_color.green() + ink.green()) // 3,
        (2 * sheet_color.blue() + ink.blue()) // 3,
    ).name()
    return MARK.format(
        top=theme.accent,
        bottom=theme.accent,
        paper=theme.button_ink,
        fold=fold,
        line=theme.accent,
    )


@lru_cache(maxsize=32)
def logo(size: int = 64, theme: Colors | None = None) -> QIcon:
    return render(mark_svg(theme), size)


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
    """


def mix(a: str, b: str, amount: float) -> str:
    """A color between two others, as a name for style sheets."""
    first, second = QColor(a), QColor(b)
    parts = zip(first.getRgb()[:3], second.getRgb()[:3], strict=True)  # ty: ignore
    return QColor(*(round(x + (y - x) * amount) for x, y in parts)).name()


def sheet(c: Colors) -> str:
    accent = QColor(c.accent)
    hover = (accent.lighter(110) if c.dark else accent.darker(113)).name()
    # Groups sit between the background and the softer fill of chosen items.
    group = c.paper if c.contrast else mix(c.paper, c.soft, 0.5)
    edge = c.line if c.contrast else mix(c.paper, c.line, 0.7)
    return f"""
    QMessageBox, QInputDialog, QWidget#page, QScrollArea {{ background: {c.paper}; color: {c.ink}; }}
    QDialog {{ color: {c.ink}; }}
    QDialog QLabel, QDialog QLineEdit, QDialog QComboBox, QDialog QSpinBox, QDialog QKeySequenceEdit,
    QDialog QPushButton, QListWidget {{ font-size: 14px; }}
    QLabel, QCheckBox, QRadioButton {{ color: {c.ink}; background: transparent; }}
    QDialog QCheckBox {{ font-size: 14px; }}
    QLabel#heading {{ font-weight: 600; font-size: 21px; }}
    QLabel#brand {{ font-size: 18px; font-weight: 600; }}
    QLabel#field {{ font-weight: 600; font-size: 13px; color: {c.muted}; }}
    QLabel#secondary {{ color: {c.muted}; font-size: 13px; }}
    QLabel#sample {{ background: {group}; border: 1px solid {edge}; border-radius: 14px;
        padding: 12px 16px; font-size: 14px; }}
    QLabel#keycap, QLabel#badge {{ color: {c.accent}; font-weight: 600; font-size: 12px;
        background: {c.soft}; padding: 4px 9px; border-radius: 7px; }}

    QFrame#group {{ background: {group}; border: 1px solid {edge}; border-radius: 14px; }}
    QFrame#segments {{ background: {c.paper}; border: 1px solid {edge}; border-radius: 11px; }}
    QPushButton#segment {{ background: transparent; color: {c.muted}; border: 2px solid transparent;
        padding: 6px 2px; border-radius: 8px; font-weight: 500; }}
    QPushButton#segment:checked {{ color: {c.accent}; font-weight: 600; }}
    QPushButton#segment:hover {{ color: {c.accent}; }}
    QPushButton#nav {{ text-align: left; background: transparent; color: {c.muted};
        border: 2px solid transparent; border-radius: 9px; padding: 0 9px; font-weight: 500; }}
    QPushButton#nav:checked {{ color: {c.accent}; font-weight: 600; }}
    QPushButton#nav:hover {{ color: {c.accent}; }}
    QFrame#cards {{ border: 0; background: transparent; }}
    QPushButton#card {{ background: {group}; color: {c.ink}; padding: 11px 3px;
        border: 2px solid {edge}; border-radius: 12px; font-weight: 500; }}
    QPushButton#card:hover {{ border-color: {c.muted}; }}
    QPushButton#card:checked {{ color: {c.accent}; background: {c.soft};
        border-color: {c.accent}; font-weight: 600; }}
    QPushButton#link {{ background: transparent; color: {c.accent}; padding: 4px 8px 4px 0;
        border-radius: 7px; }}
    QPushButton#link:hover {{ background: {c.soft}; }}

    QPushButton, QToolButton {{ color: {c.ink}; background: {c.soft};
        border: 2px solid transparent; border-radius: 10px; padding: 6px 13px; font-weight: 500; }}
    QToolButton {{ padding: 4px; background: transparent; }}
    QPushButton:hover, QToolButton:hover {{ background: {c.soft}; color: {c.accent}; }}
    QPushButton:pressed, QToolButton:pressed {{ background: {mix(c.soft, c.accent, 0.22)}; }}
    QPushButton:disabled {{ color: {c.muted}; }}
    QPushButton#primary {{ background: {c.accent}; color: {c.button_ink};
        font-size: 14px; font-weight: 600; padding: 7px 16px; }}
    QPushButton#primary:hover {{ background: {hover}; }}
    QPushButton#primary:pressed {{ background: {mix(hover, c.paper, 0.2)}; }}
    QPushButton#primary:disabled {{ background: {c.soft}; color: {c.muted}; }}

    QLineEdit, QSpinBox, QComboBox {{ border: 2px solid {edge}; border-radius: 10px;
        padding: 6px 10px; background: {c.paper}; color: {c.ink}; min-height: 20px; }}
    QLineEdit:hover, QSpinBox:hover, QComboBox:hover {{ border-color: {c.line}; }}
    QLineEdit:focus, QSpinBox:focus {{ border-color: {c.muted}; }}
    QLineEdit {{ placeholder-text-color: {c.muted}; }}
    QLineEdit#search {{ padding: 8px; }}
    QLineEdit#key {{ padding: 6px 2px; font-weight: 600; color: {c.accent}; }}
    QComboBox QLineEdit {{ background: transparent; border: 0; padding: 0; }}
    QComboBox QAbstractItemView {{ background: {c.paper}; color: {c.ink};
        selection-color: {c.button_ink}; selection-background-color: {c.accent}; outline: 0; }}
    /* Zero opens the list below the box instead of over it. */
    QComboBox {{ combobox-popup: 0; }}
    QComboBox::drop-down {{ border: 0; width: 30px; }}
    QSpinBox#number {{ padding-right: 70px; }}
    QToolButton#step {{ background: {c.soft}; border: 0; border-radius: 8px; padding: 0; }}
    QToolButton#step:hover {{ background: {mix(c.soft, c.accent, 0.22)}; }}
    QToolButton#step:pressed {{ background: {c.accent}; }}
    QToolButton#step:disabled {{ background: transparent; }}

    /* Set by FocusWatch, only while the keyboard is in use. */
    QPushButton#nav[keyboard="true"]:focus, QPushButton#segment[keyboard="true"]:focus,
    QPushButton#card[keyboard="true"]:focus, QPushButton#link[keyboard="true"]:focus,
    QPushButton[keyboard="true"]:focus, QToolButton[keyboard="true"]:focus,
    QLineEdit[keyboard="true"]:focus, QSpinBox[keyboard="true"]:focus,
    QComboBox[keyboard="true"]:focus {{ border: 2px solid {c.accent}; }}
    QPushButton#card[keyboard="true"]:focus {{ border-color: {c.ink}; }}
    QPushButton#primary[keyboard="true"]:focus {{ border: 2px solid {c.button_ink}; }}

    QScrollBar:vertical {{ width: 16px; background: transparent; margin: 0; border: 0; }}
    QScrollBar::handle:vertical {{ background: {mix(c.paper, c.muted, 1 if c.contrast else 0.55)};
        margin: 2px 4px 2px 6px; border-radius: 3px; min-height: 32px; }}
    QScrollBar::handle:vertical:hover, QScrollBar::handle:vertical:pressed {{ background: {c.accent}; }}
    QScrollBar::sub-line:vertical, QScrollBar::add-line:vertical {{ height: 0; }}
    QScrollBar::add-page:vertical, QScrollBar::sub-page:vertical {{ background: transparent; }}

    QFrame#rule {{ background: {c.line}; border: none; }}
    QListWidget#notes {{ background: {c.paper}; border: 1px solid {edge}; border-radius: 14px;
        padding: 6px; outline: 0; }}
    QPlainTextEdit {{ background: transparent; color: {c.ink}; placeholder-text-color: {c.muted};
        border: 0; padding: 0; }}
    QPlainTextEdit#peek {{ background: {group}; border: 1px solid {edge}; border-radius: 14px;
        padding: 10px 6px 10px 12px; }}
    QToolTip {{ background: {c.paper}; color: {c.ink}; border: 1px solid {c.line}; padding: 4px; }}
    """ + menu_sheet(c)


def menu_sheet(c: Colors) -> str:
    return f"""
    QMenu {{ background: {c.paper}; color: {c.ink}; border: 1px solid {c.line};
        border-radius: 12px; padding: 6px; font-size: 14px; }}
    QMenu::item {{ padding: 8px 18px 8px 10px; margin: 1px 0; border-radius: 8px; }}
    QMenu::item:selected {{ background: {c.soft}; color: {c.accent}; }}
    QMenu::item:disabled {{ color: {c.muted}; background: transparent; }}
    QMenu::icon {{ padding-left: 10px; }}
    QMenu::separator {{ height: 1px; background: {c.line}; margin: 6px 10px; }}
    """


def dress_menu(menu: QMenu, c: Colors) -> None:
    """Rounded and themed, like the other windows. System menus ignore the app's colors."""
    menu.setWindowFlags(
        Qt.WindowType.Popup
        | Qt.WindowType.FramelessWindowHint
        | Qt.WindowType.NoDropShadowWindowHint
    )
    menu.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
    menu.setPalette(palette(c))
    menu.setStyleSheet(menu_sheet(c))
