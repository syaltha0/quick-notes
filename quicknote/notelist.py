"""Rendered note rows keep the actual path available to keyboard and assistive tools."""

from PySide6.QtCore import QRect, QRectF, QSize, Qt
from PySide6.QtGui import QColor, QFont, QFontMetrics, QPainter, QPen
from PySide6.QtWidgets import QStyle, QStyledItemDelegate

from .style import icon


class NoteRow(QStyledItemDelegate):
    def __init__(self, picker):
        super().__init__(picker.notes)
        self.picker = picker
        c = picker.last_colors
        self.note = icon("note", c.muted)
        self.active_note = icon("note", c.accent)
        self.star = icon("star", c.accent)
        self.check = icon("check", c.accent)

    def sizeHint(self, option, index):
        # Five whole rows fit at the default panel size, including two-line rows.
        return QSize(160, 46)

    def paint(self, painter, option, index):
        name = index.data(Qt.ItemDataRole.UserRole)
        if not name:
            return
        category, _, title = name.rpartition("/")
        title = title.removesuffix(".md")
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
        if focused:
            painter.setBrush(Qt.BrushStyle.NoBrush)
            painter.setPen(QPen(QColor(c.accent), 1.4))
            painter.drawRoundedRect(QRectF(area).adjusted(1, 1, -1, -1), 8, 8)

        mid = area.center().y()
        left = area.left() + 12
        right = area.right() - 12
        mark = self.star if default else self.active_note if selected else self.note
        mark.paint(painter, QRect(left, mid - 9, 19, 19))
        left += 30
        if selected:
            self.check.paint(painter, QRect(right - 17, mid - 9, 18, 18))
            right -= 26

        detail = QFont(option.font)
        detail.setPixelSize(12)
        detail_width = QFontMetrics(detail)
        if default and right - left > 185:
            badge = "Varsayılan"
            badge_width = detail_width.horizontalAdvance(badge)
            painter.setFont(detail)
            painter.setPen(QColor(c.accent))
            painter.drawText(
                QRect(right - badge_width - 2, area.y(), badge_width + 2, area.height()),
                Qt.AlignmentFlag.AlignCenter,
                badge,
            )
            right -= badge_width + 16

        title_font = QFont(option.font)
        title_font.setPixelSize(14)
        if selected:
            title_font.setWeight(QFont.Weight.DemiBold)
        painter.setFont(title_font)
        painter.setPen(QColor(c.accent if selected else c.ink))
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
                detail_width.elidedText(
                    category.replace("/", "  /  "), Qt.TextElideMode.ElideLeft, width
                ),
            )
        painter.restore()
