"""The common frame of a settings page and the rows it is made of."""

from typing import TYPE_CHECKING, Any

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QComboBox,
    QFormLayout,
    QHBoxLayout,
    QScrollArea,
    QSpinBox,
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


class Page(QScrollArea):
    """Subclasses add their rows in build() and return what the user chose from changes()."""

    title = ""
    glyph = ""

    def __init__(self, dialog: "Settings"):
        super().__init__()
        self.dialog = dialog
        self.config = dialog.config
        self.setFrameShape(QScrollArea.Shape.NoFrame)
        self.setWidgetResizable(True)
        # Page keys still scroll, because controls pass them on to the page.
        self.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        content = QWidget()
        content.setObjectName("page")
        self.forms: list[QFormLayout] = []
        self.form = self.new_form(content)
        self.form.setContentsMargins(3, 3, 8, 5)
        self.setWidget(content)
        self.build()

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

    # Rows

    def new_form(self, parent: QWidget) -> QFormLayout:
        form = QFormLayout(parent)
        form.setContentsMargins(0, 0, 0, 0)
        form.setSpacing(10)
        form.setLabelAlignment(Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter)
        form.setFieldGrowthPolicy(QFormLayout.FieldGrowthPolicy.AllNonFixedFieldsGrow)
        form.setRowWrapPolicy(QFormLayout.RowWrapPolicy.WrapLongRows)
        self.forms.append(form)
        return form

    def heading(self, text: str):
        first = self.form.rowCount() == 0
        title = label(text, "field", True)
        title.setContentsMargins(0, 0 if first else 10, 0, 0)
        self.form.addRow(title)
        return title

    def field(self, text: str, control: QWidget, form: QFormLayout | None = None):
        caption = label(text)
        caption.setBuddy(control)
        caption.setMinimumWidth(112)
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
