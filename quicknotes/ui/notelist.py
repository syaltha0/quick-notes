"""Rendered note rows keep the actual path available to keyboard and assistive tools."""

from PySide6.QtCore import QRect, QRectF, QSize, Qt
from PySide6.QtGui import QColor, QFont, QFontMetrics, QPainter, QPen
from PySide6.QtWidgets import QStyle, QStyledItemDelegate

from ..core.i18n import _, current
from ..core.keys import shown
from .style import icon

NAME = Qt.ItemDataRole.UserRole
CREATE = Qt.ItemDataRole.UserRole + 1
SLOT = Qt.ItemDataRole.UserRole + 2


class NoteRow(QStyledItemDelegate):
    def __init__(self, picker):
        super().__init__(picker.notes)
        self.picker = picker
        c = picker.last_colors
        self.note = icon("note", c.muted)
        self.active_note = icon("note", c.accent)
        self.star = icon("star", c.accent)
        self.plus = icon("plus", c.accent)
        self.check = icon("check", c.accent)

    def sizeHint(self, option, index):
        # Five whole rows fit at the default panel size, including two-line rows.
        return QSize(120, 46)

    def paint(self, painter, option, index):
        name = index.data(NAME)
        if not name:
            return
        create = bool(index.data(CREATE))
        category, _sep, title = name.rpartition("/")
        title = title.removesuffix(".md")
        if create:
            title = _("New note: {name}").format(name=title)
        default = name == self.picker.config.default_note
        c = self.picker.last_colors
        selected = bool(option.state & QStyle.StateFlag.State_Selected)
        hovered = bool(option.state & QStyle.StateFlag.State_MouseOver)
        focused = bool(option.state & QStyle.StateFlag.State_HasFocus)
        area = option.rect.adjusted(1, 2, -1, -2)
        painter.save()
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        painter.setClipRect(option.rect)
        if selected or hovered:
            fill = QColor(c.soft)
            if not selected:
                fill.setAlpha(145)
            painter.setPen(Qt.PenStyle.NoPen)
            painter.setBrush(fill)
            painter.drawRoundedRect(area, 9, 9)
        if focused or (selected and c.contrast):
            painter.setBrush(Qt.BrushStyle.NoBrush)
            painter.setPen(QPen(QColor(c.accent), 1.4))
            painter.drawRoundedRect(QRectF(area).adjusted(1, 1, -1, -1), 8, 8)

        mid = area.center().y()
        left = area.left() + 12
        right = area.right() - 12
        mark = (
            self.plus
            if create
            else self.star
            if default
            else self.active_note
            if selected
            else self.note
        )
        mark.paint(painter, QRect(left, mid - 9, 19, 19))
        left += 30
        if selected:
            self.check.paint(painter, QRect(right - 17, mid - 9, 18, 18))
            right -= 26

        detail = QFont(option.font)
        detail.setPixelSize(12)
        metrics = QFontMetrics(detail)
        slot = index.data(SLOT)
        badges = [_("Default")] if default else []
        char = next((k for k, v in self.picker.keys.items() if v == name), "")
        if char:
            badges.insert(0, f"Alt+{shown(char, current())}")
        elif slot:
            badges.insert(0, f"Ctrl+{slot}")
        if name in self.picker.formats:
            badges.insert(0, _("Own format"))
        for badge in badges:
            width = metrics.horizontalAdvance(badge)
            if right - left - width < 150:
                continue
            painter.setFont(detail)
            painter.setPen(QColor(c.accent if badge == badges[-1] and default else c.muted))
            painter.drawText(
                QRect(right - width - 2, area.y(), width + 2, area.height()),
                Qt.AlignmentFlag.AlignCenter,
                badge,
            )
            right -= width + 14

        title_font = QFont(option.font)
        title_font.setPixelSize(14)
        if selected:
            title_font.setWeight(QFont.Weight.DemiBold)
        painter.setFont(title_font)
        painter.setPen(QColor(c.accent if selected or create else c.ink))
        width = max(0, right - left)
        title_rect = QRect(left, mid - 11 - (9 if category else 0), width, 23)
        align = Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter
        painter.drawText(
            title_rect,
            align,
            QFontMetrics(title_font).elidedText(title, Qt.TextElideMode.ElideMiddle, width),
        )
        if category:
            painter.setFont(detail)
            painter.setPen(QColor(c.muted))
            painter.drawText(
                QRect(left, mid + 2, width, 19),
                align,
                metrics.elidedText(
                    category.replace("/", "  /  "), Qt.TextElideMode.ElideLeft, width
                ),
            )
        painter.restore()
