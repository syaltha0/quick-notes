"""Inline theme choices. Radio buttons expose checked state and arrow-key navigation."""

from PySide6.QtCore import QEvent, QRect, QRectF, QSize, Qt, Signal
from PySide6.QtGui import QColor, QFont, QFontMetrics, QPainter, QPen
from PySide6.QtWidgets import QButtonGroup, QGridLayout, QLabel, QRadioButton, QSizePolicy, QWidget

from .components import Panel
from .storage import Options
from .style import ACCENTS, THEMES, colors, icon


class FontPreview(QLabel):
    """Keep the actual chosen type size even on a compact display."""

    def update_sample(self):
        space = self.width() - 24
        for sample in ("Aklında ne var?", "Hızlı not", "Aa"):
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
    def __init__(self, name, is_theme):
        super().__init__(name)
        self.is_theme = is_theme
        self.setAccessibleName(name)
        self.setToolTip(name)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        if is_theme:
            self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
        else:
            self.setFixedSize(36, 36)

    def sizeHint(self):
        return QSize(148, 42) if self.is_theme else QSize(36, 36)

    def minimumSizeHint(self):
        return QSize(104, 42) if self.is_theme else self.sizeHint()

    def hitButton(self, point):
        return self.rect().contains(point)

    def paintEvent(self, event):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        panel = self.window()
        assert isinstance(panel, Panel)
        c = panel.last_colors
        if self.is_theme:
            self.draw_theme(p, c)
        else:
            self.draw_accent(p, c)
        p.end()

    def draw_theme(self, p, c):
        choice = colors(Options("", theme=self.text()))
        selected = self.isChecked()
        ring = c.accent if selected or self.hasFocus() else c.muted if self.underMouse() else c.line
        p.setPen(QPen(QColor(ring), 2 if self.hasFocus() else 1.4 if selected else 1))
        p.setBrush(QColor(c.soft if selected else c.paper))
        p.drawRoundedRect(QRectF(self.rect()).adjusted(1, 1, -1, -1), 10, 10)

        # A small sheet shows the background, ink and accent together.
        p.setPen(QPen(QColor(choice.line), 1))
        p.setBrush(QColor(choice.paper))
        p.drawRoundedRect(QRectF(10, 9, 25, 24), 5, 5)
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(QColor(choice.accent))
        p.drawRoundedRect(QRectF(14, 14, 16, 4), 1.5, 1.5)
        p.setBrush(QColor(choice.muted))
        p.drawRoundedRect(QRectF(14, 21, 15, 1.5), 0.75, 0.75)
        p.drawRoundedRect(QRectF(14, 25, 10, 1.5), 0.75, 0.75)

        font = QFont(self.font())
        font.setPixelSize(13)
        if selected:
            font.setWeight(QFont.Weight.DemiBold)
        p.setFont(font)
        p.setPen(QColor(c.accent if selected else c.ink))
        metrics = QFontMetrics(font)
        area = self.rect().adjusted(43, 0, -8, 0)
        if selected and area.width() >= metrics.horizontalAdvance(self.text()) + 22:
            icon("check", c.accent).paint(p, QRect(self.width() - 26, 13, 16, 16))
            area.adjust(0, 0, -21, 0)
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
        if self.text() == "Otomatik":
            for i, pair in enumerate(ACCENTS.values()):
                p.setBrush(QColor(pair[int(c.dark)]))
                p.drawPie(dot, i * 90 * 16, 91 * 16)
        else:
            p.setBrush(QColor(ACCENTS[self.text()][int(c.dark)]))
            p.drawEllipse(dot)
        if self.isChecked():
            icon("check", c.button_ink).paint(p, QRect(10, 10, 16, 16))


class Swatches(QWidget):
    currentIndexChanged = Signal(int)

    def __init__(self, current, *, themes=False):
        super().__init__()
        self.setAccessibleName("Tema" if themes else "Vurgu rengi")
        self.themes = themes
        self.group = QButtonGroup(self)
        self.grid = QGridLayout(self)
        self.grid.setContentsMargins(0, 0, 0, 0)
        self.grid.setSpacing(6)
        names = [*THEMES, "Sistem"] if themes else ["Otomatik", *ACCENTS]
        self.columns = 3 if themes else len(names)
        for i, name in enumerate(names):
            control = Swatch(name, themes)
            self.group.addButton(control, i)
            self.grid.addWidget(control, i // self.columns, i % self.columns)
        if not themes:
            self.grid.setAlignment(Qt.AlignmentFlag.AlignLeft)
        index = names.index(current) if current in names else 0
        self.group.button(index).setChecked(True)
        self.group.idToggled.connect(self.changed)

    def resizeEvent(self, event):
        if self.themes:
            columns = 3 if self.width() >= 462 else 2 if self.width() >= 262 else 1
            if columns != self.columns:
                self.columns = columns
                for i, button in enumerate(self.group.buttons()):
                    self.grid.removeWidget(button)
                    self.grid.addWidget(button, i // columns, i % columns)
        super().resizeEvent(event)

    def changed(self, index, checked):
        if checked:
            self.currentIndexChanged.emit(index)

    def currentText(self):
        selected = self.group.checkedButton()
        assert selected is not None
        return selected.text()

    def setCurrentText(self, name):
        for control in self.group.buttons():
            if control.text() == name:
                control.setChecked(True)
                break
