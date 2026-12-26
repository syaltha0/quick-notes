"""The common frame of a settings page: titled groups of rows, below an optional fixed part."""

from typing import TYPE_CHECKING, Any

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QComboBox,
    QFormLayout,
    QFrame,
    QHBoxLayout,
    QLayout,
    QScrollArea,
    QSpinBox,
    QVBoxLayout,
    QWidget,
)

from ...core.i18n import _
from ...core.options import RANGES
from ..controls import label

if TYPE_CHECKING:
    from .dialog import Settings


def combo(options: dict[str, str], current: str) -> QComboBox:
    control = QComboBox()
    for key, text in options.items():
        control.addItem(_(text), key)
    control.setCurrentIndex(max(0, control.findData(current)))
    return control


def number(name: str, value: int, unit: str, step: int = 1) -> QSpinBox:
    control = QSpinBox()
    control.setRange(*RANGES[name])
    control.setValue(value)
    control.setSuffix(unit)
    control.setSingleStep(step)
    return control


class Page(QWidget):
    """Subclasses add their rows in build() and return what the user chose from changes()."""

    title = ""
    glyph = ""

    def __init__(self, dialog: "Settings"):
        super().__init__()
        self.dialog = dialog
        self.config = dialog.config
        self.forms: list[QFormLayout] = []
        self.current: QFormLayout | None = None
        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        outer.setSpacing(12)
        # Stays in view while the rows below it scroll.
        self.fixed = QVBoxLayout()
        self.fixed.setContentsMargins(3, 0, 8, 0)
        outer.addLayout(self.fixed)
        self.area = QScrollArea()
        self.area.setFrameShape(QScrollArea.Shape.NoFrame)
        self.area.setWidgetResizable(True)
        # Page keys still scroll, because controls pass them on to the page.
        self.area.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.area.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        outer.addWidget(self.area, 1)
        self.area.verticalScrollBar().rangeChanged.connect(self.line_up)
        content = QWidget()
        content.setObjectName("page")
        self.column = QVBoxLayout(content)
        self.column.setContentsMargins(3, 0, 8, 6)
        self.column.setSpacing(8)
        self.area.setWidget(content)
        self.build()
        self.column.addStretch()

    def build(self) -> None:
        raise NotImplementedError

    def changes(self) -> dict[str, Any]:
        """Option names and their new values. Raises ValueError for input that cannot work."""
        return {}

    def refresh(self) -> None:
        """The colors of the dialog changed."""

    def set_narrow(self, narrow: bool) -> None:
        """A very narrow display puts every control below its label."""
        policy = QFormLayout.RowWrapPolicy
        for form in self.forms:
            form.setRowWrapPolicy(policy.WrapAllRows if narrow else policy.WrapLongRows)
            group = form.parentWidget()
            if group and group.objectName() == "group":
                form.setContentsMargins(*([10] * 4 if narrow else (16, 14, 16, 14)))

    def line_up(self, _low: int, high: int) -> None:
        """End the fixed part where the groups below it end."""
        self.fixed.setContentsMargins(3, 0, 24 if high else 8, 0)

    # Groups and rows

    def new_form(self, parent: QWidget) -> QFormLayout:
        form = QFormLayout(parent)
        form.setContentsMargins(0, 0, 0, 0)
        form.setHorizontalSpacing(16)
        form.setVerticalSpacing(12)
        form.setLabelAlignment(Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter)
        form.setFieldGrowthPolicy(QFormLayout.FieldGrowthPolicy.AllNonFixedFieldsGrow)
        form.setRowWrapPolicy(QFormLayout.RowWrapPolicy.WrapLongRows)
        self.forms.append(form)
        return form

    @property
    def form(self) -> QFormLayout:
        """The group that new rows go into."""
        if self.current is None:
            group = QFrame()
            group.setObjectName("group")
            self.current = self.new_form(group)
            self.column.addWidget(group)
        return self.current

    def heading(self, text: str):
        """Start a new group."""
        title = label(text, "field", True)
        title.setContentsMargins(4, 8 if self.column.count() else 0, 0, 0)
        self.bare(title)
        return title

    def bare(self, part: QWidget | QLayout) -> None:
        """Place something between the groups, on the plain background."""
        self.current = None
        if isinstance(part, QLayout):
            self.column.addLayout(part)
        else:
            self.column.addWidget(part)

    def show_row(self, control: QWidget, visible: bool) -> None:
        for form in self.forms:
            if form.indexOf(control) >= 0:
                form.setRowVisible(control, visible)

    def field(self, text: str, control: QWidget, form: QFormLayout | None = None):
        caption = label(text)
        caption.setBuddy(control)
        caption.setMinimumWidth(132)
        caption.setMinimumHeight(control.sizeHint().height())
        control.setAccessibleName(text)
        (form or self.form).addRow(caption, control)
        return control

    def left(self, *controls: QWidget, form: QFormLayout | None = None) -> None:
        """Controls that keep their own width instead of filling the row."""
        row = QHBoxLayout()
        for control in controls:
            row.addWidget(control)
        row.addStretch()
        (form or self.form).addRow(row)
