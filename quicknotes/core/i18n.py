"""English source strings and their Turkish translations.

Every string shown to the user goes through `_`. `N_` marks a string that is stored now and
translated later. tests/test_i18n.py fails when a marked string has no translation.
"""

from PySide6.QtCore import QLocale

from .turkish import TURKISH

LANGUAGES = ("en", "tr")

_language = "en"


def current() -> str:
    return _language


def set_language(choice: str) -> None:
    global _language
    if choice not in LANGUAGES:
        turkish = QLocale.system().language() == QLocale.Language.Turkish
        choice = "tr" if turkish else "en"
    _language = choice


def _(text: str) -> str:
    return TURKISH.get(text, text) if _language == "tr" else text


def count_notes(count: int) -> str:
    return _("1 note") if count == 1 else _("{count} notes").format(count=count)


def N_(text: str) -> str:
    return text
