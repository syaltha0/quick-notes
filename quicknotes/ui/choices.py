"""Choice popups keep Qt's combobox model, keyboard handling and accessibility."""

from PySide6.QtCore import QEvent, QPoint, QRect, QRectF, QSize, Qt
from PySide6.QtGui import QColor, QFont, QFontMetrics, QIcon, QPainter, QPen
from PySide6.QtWidgets import QComboBox, QFontComboBox, QListView, QStyle, QStyledItemDelegate

from . import motion
from .style import icon


class OptionRow(QStyledItemDelegate):
    def __init__(self, box: QComboBox, panel):
        super().__init__(box)
        self.box = box
        self.panel = panel

    def sizeHint(self, option, index):
        return QSize(160, max(36, self.box.fontMetrics().height() + 16))

    def paint(self, painter, option, index):
        c = self.panel.last_colors
        name = index.data(Qt.ItemDataRole.DisplayRole)
        selected = index.row() == self.box.currentIndex() and name == self.box.currentText()
        highlighted = option.state & (
            QStyle.StateFlag.State_Selected | QStyle.StateFlag.State_MouseOver
        )
        painter.save()
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        area = option.rect.adjusted(0, 1, 0, -1)
        if highlighted or selected:
            painter.setPen(Qt.PenStyle.NoPen)
            painter.setBrush(QColor(c.soft))
            painter.drawRoundedRect(area, 7, 7)
        if highlighted:
            painter.setPen(QPen(QColor(c.accent), 1))
            painter.setBrush(Qt.BrushStyle.NoBrush)
            painter.drawRoundedRect(QRectF(area).adjusted(0.5, 0.5, -0.5, -0.5), 7, 7)

        text_rect = area.adjusted(11, 0, -36, 0)
        art = index.data(Qt.ItemDataRole.DecorationRole)
        if isinstance(art, QIcon) and not art.isNull():
            art.paint(painter, QRect(text_rect.left(), area.center().y() - 9, 18, 18))
            text_rect.adjust(26, 0, 0, 0)
        font = QFont(self.box.font())
        font.setPixelSize(14)
        if isinstance(self.box, QFontComboBox):
            sample = QFont(font)
            sample.setFamily(name)
            painter.setFont(sample)
            painter.setPen(QColor(c.muted))
            painter.drawText(text_rect, Qt.AlignmentFlag.AlignVCenter, "Aa")
            text_rect.adjust(36, 0, 0, 0)
        if selected:
            font.setWeight(QFont.Weight.DemiBold)
            icon("check", c.accent).paint(
                painter, QRect(area.right() - 26, area.center().y() - 9, 18, 18)
            )
        painter.setFont(font)
        painter.setPen(QColor(c.accent if selected else c.ink))
        text = QFontMetrics(font).elidedText(name, Qt.TextElideMode.ElideMiddle, text_rect.width())
        painter.drawText(text_rect, Qt.AlignmentFlag.AlignVCenter, text)
        painter.restore()


class ChoiceList(QListView):
    """Draw the separate popup window as well as its rows, even on a dark Windows desktop."""

    def __init__(self, box, panel):
        super().__init__(box)
        self.box = box
        self.panel = panel
        self.setUniformItemSizes(True)
        self.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.setMouseTracking(True)
        box.setMaxVisibleItems(7)
        box.setView(self)
        box.setItemDelegate(OptionRow(box, panel))
        popup = self.window()
        popup.setWindowFlag(Qt.WindowType.FramelessWindowHint)
        popup.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
        popup.setObjectName("choicePopup")
        popup.setStyleSheet("""
            QFrame#choicePopup { border: 0; padding: 6px; background: transparent; }
            QListView { outline: 0; border: 0; padding: 0; background: transparent; }
        """)
        popup.installEventFilter(self)

    def showEvent(self, event):
        # Replacing Qt's default view disconnects its initial current index. Restore
        # it on every open, including after dismissing a tentative choice with Esc.
        super().showEvent(event)
        row = self.box.currentIndex()
        if row >= 0:
            index = self.box.model().index(row, self.box.modelColumn())
            self.setCurrentIndex(index)
            self.scrollTo(index, QListView.ScrollHint.PositionAtCenter)

    def leave_a_gap(self, popup):
        """Keep the box itself visible, also when the list has to open upwards."""
        top = self.box.mapToGlobal(self.box.rect().topLeft()).y()
        below = popup.y() >= top
        popup.move(popup.x(), popup.y() + (4 if below else -4))

    def eventFilter(self, obj, event):
        if event.type() == QEvent.Type.Show and obj is self.window():
            # QFontComboBox reserves extra width for native font previews. Our
            # delegate uses a fixed sample column and elides long family names.
            obj.setFixedWidth(self.box.width())
            self.leave_a_gap(obj)
            motion.prepare(obj)
            motion.enter(obj, offset=QPoint(0, 0))
        if event.type() == QEvent.Type.Hide and obj is self.window():
            motion.stop(obj, "float")
        if event.type() == QEvent.Type.Paint and obj is self.window():
            c = self.panel.last_colors
            painter = QPainter(obj)
            painter.setRenderHint(QPainter.RenderHint.Antialiasing)
            painter.setBrush(QColor(c.paper))
            painter.setPen(QPen(QColor(c.line), 1.2))
            painter.drawRoundedRect(QRectF(obj.rect()).adjusted(0.7, 0.7, -0.7, -0.7), 12, 12)
            painter.end()
            return True
        return super().eventFilter(obj, event)
