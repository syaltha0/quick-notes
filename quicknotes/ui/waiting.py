"""The question about entries that Nextcloud keeps refusing."""

from PySide6.QtWidgets import QMessageBox, QWidget

from ..core.i18n import _


def wants_entry_back(parent: QWidget, problem: str) -> bool:
    """Explain the problem. True when the user wants to edit the oldest waiting entry."""
    box = QMessageBox(parent)
    box.setIcon(QMessageBox.Icon.Warning)
    box.setWindowTitle(_("Entries are still waiting"))
    box.setText(problem)
    take = box.addButton(_("Edit the first one"), QMessageBox.ButtonRole.ActionRole)
    box.addButton(QMessageBox.StandardButton.Close)
    box.exec()
    return box.clickedButton() is take
