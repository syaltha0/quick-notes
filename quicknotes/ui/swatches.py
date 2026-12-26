"""Inline theme choices. Radio buttons expose checked state and arrow-key navigation."""

from PySide6.QtCore import QEvent, QRect, QRectF, QSize, Qt, Signal
from PySide6.QtGui import QColor, QFont, QFontMetrics, QPainter, QPen
from PySide6.QtWidgets import (
    QButtonGroup,
    QColorDialog,
    QGridLayout,
    QLabel,
    QRadioButton,
    QSizePolicy,
    QWidget,
)

from ..core.i18n import _
from ..core.options import Options
from .style import ACCENT_NAMES, ACCENTS, THEME_NAMES, active_colors, colors, icon


class FontPreview(QLabel):
    """Keep the actual chosen type size even on a compact display."""

    def update_sample(self):
        space = self.width() - 24
        for sample in (_("What's on your mind?"), _("Quick note"), "Aa"):
            if self.fontMetrics().horizontalAdvance(sample) <= space:
                self.setText(sample)
                break

    def resizeEvent(self, event):
        super().resizeEvent(event)
        self.update_sample()

    def changeEvent(self, event):
        super().changeEvent(event)
        if event.type() == QEvent.Type.FontChange:
            self.update_sample()


class Swatch(QRadioButton):
    def __init__(self, key, name, is_theme):
        super().__init__(name)
        self.key = key
        self.is_theme = is_theme
        self.custom = "#23694f"
        self.setAccessibleName(name)
        self.setToolTip(name)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        if is_theme:
            self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
        else:
            self.setFixedSize(36, 36)

    def sizeHint(self):
        return QSize(132, 44) if self.is_theme else QSize(36, 36)

    def minimumSizeHint(self):
        return QSize(104, 44) if self.is_theme else self.sizeHint()

    def hitButton(self, point):
        return self.rect().contains(point)

    def paintEvent(self, event):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        c = active_colors(self)
        if self.is_theme:
            self.draw_theme(p, c)
        else:
            self.draw_accent(p, c)
        p.end()

    def draw_theme(self, p, c):
        choice = colors(Options("", theme=self.key))
        selected = self.isChecked()
        ring = c.accent if selected or self.hasFocus() else c.muted if self.underMouse() else c.line
        p.setPen(QPen(QColor(ring), 2.4 if self.hasFocus() else 1.4 if selected else 1))
        p.setBrush(QColor(c.soft if selected else c.paper))
        p.drawRoundedRect(QRectF(self.rect()).adjusted(1.2, 1.2, -1.2, -1.2), 10, 10)

        # A small sheet shows the background, ink and accent together.
        p.setPen(QPen(QColor(choice.line), 1))
        p.setBrush(QColor(choice.paper))
        p.drawRoundedRect(QRectF(9, 10, 25, 24), 5, 5)
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(QColor(choice.accent))
        p.drawRoundedRect(QRectF(13, 15, 16, 4), 1.5, 1.5)
        p.setBrush(QColor(choice.muted))
        p.drawRoundedRect(QRectF(13, 22, 15, 1.5), 0.75, 0.75)
        p.drawRoundedRect(QRectF(13, 26, 10, 1.5), 0.75, 0.75)

        font = QFont(self.font())
        font.setPixelSize(13)
        if selected:
            font.setWeight(QFont.Weight.DemiBold)
        p.setFont(font)
        p.setPen(QColor(c.accent if selected else c.ink))
        metrics = QFontMetrics(font)
        area = self.rect().adjusted(41, 0, -6, 0)
        if selected and area.width() >= metrics.horizontalAdvance(self.text()) + 20:
            icon("check", c.accent).paint(p, QRect(self.width() - 24, 14, 16, 16))
            area.adjust(0, 0, -19, 0)
        p.drawText(area, Qt.AlignmentFlag.AlignVCenter | Qt.TextFlag.TextWordWrap, self.text())

    def draw_accent(self, p, c):
        if not self.isEnabled():
            p.setOpacity(0.35)
        if self.isChecked() or self.underMouse() or self.hasFocus():
            p.setPen(
                QPen(
                    QColor(c.accent if self.isChecked() else c.muted), 2 if self.hasFocus() else 1.4
                )
            )
            p.setBrush(Qt.BrushStyle.NoBrush)
            p.drawEllipse(QRectF(2, 2, 32, 32))
        p.setPen(Qt.PenStyle.NoPen)
        dot = QRectF(6, 6, 24, 24)
        if self.key == "auto":
            pairs = list(ACCENTS.values())
            for i, pair in enumerate(pairs):
                span = 5760 // len(pairs)
                p.setBrush(QColor(pair[int(c.dark)]))
                p.drawPie(dot, i * span, span + 16)
        elif self.key == "custom":
            p.setBrush(QColor(c.accent if self.isChecked() else c.soft))
            p.drawEllipse(dot)
            if not self.isChecked():
                icon("plus", c.muted).paint(p, QRect(10, 10, 16, 16))
        else:
            p.setBrush(QColor(ACCENTS[self.key][int(c.dark)]))
            p.drawEllipse(dot)
        if self.isChecked():
            icon("check", c.button_ink).paint(p, QRect(10, 10, 16, 16))


class Swatches(QWidget):
    changed = Signal()

    def __init__(self, current, *, themes=False):
        super().__init__()
        self.setAccessibleName(_("Theme") if themes else _("Accent color"))
        self.themes = themes
        self.custom = current if current.startswith("#") else ""
        self.group = QButtonGroup(self)
        self.grid = QGridLayout(self)
        self.grid.setContentsMargins(0, 0, 0, 0)
        self.grid.setSpacing(6 if themes else 3)
        self.names = THEME_NAMES if themes else ACCENT_NAMES
        self.columns = 0
        for i, (key, name) in enumerate(self.names.items()):
            self.group.addButton(Swatch(key, _(name), themes), i)
        self.arrange(4 if themes else len(self.names))
        if not themes:
            self.grid.setAlignment(Qt.AlignmentFlag.AlignLeft)
        # What a cancelled color dialog returns to.
        self.previous = "auto"
        self.set_value(current)
        self.group.idToggled.connect(self.toggled)
        if not themes:
            self.group.button(len(self.names) - 1).clicked.connect(self.pick)

    def arrange(self, columns):
        if columns != self.columns:
            self.columns = columns
            for i, control in enumerate(self.group.buttons()):
                self.grid.removeWidget(control)
                self.grid.addWidget(control, i // columns, i % columns)
            rows = -(-len(self.names) // columns)
            height = 44 if self.themes else 36
            self.setFixedHeight(rows * height + (rows - 1) * self.grid.verticalSpacing())

    def minimumSizeHint(self):
        # The grid would otherwise report its current column count and never shrink.
        return QSize(108, 44) if self.themes else QSize(120, 36)

    def resizeEvent(self, event):
        if self.themes:
            self.arrange(max(1, min(4, (self.width() + 6) // 134)))
        else:
            self.arrange(max(1, min(len(self.names), (self.width() + 3) // 39)))
        super().resizeEvent(event)

    def toggled(self, _index: int, checked: bool):
        if not checked:
            return
        if self.key() != "custom":
            self.previous = self.key()
        elif not self.custom:
            return  # Counts once a color was picked.
        self.changed.emit()

    def pick(self):
        start = QColor(self.custom or self.window().last_colors.accent)  # ty: ignore[missing-attribute]
        color = QColorDialog.getColor(start, self, _("Accent color"))
        if color.isValid():
            self.custom = color.name()
        elif not self.custom:
            self.set_value(self.previous)
            return
        self.changed.emit()

    def key(self) -> str:
        checked = self.group.checkedButton()
        assert isinstance(checked, Swatch)
        return checked.key

    def value(self) -> str:
        key = self.key()
        return self.custom or "auto" if key == "custom" else key

    def set_value(self, value):
        key = "custom" if value.startswith("#") else value
        if value.startswith("#"):
            self.custom = value
        keys = list(self.names)
        key = key if key in keys else keys[0]
        if key != "custom":
            self.previous = key
        self.group.button(keys.index(key)).setChecked(True)
