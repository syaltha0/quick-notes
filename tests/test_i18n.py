import ast
import re
from pathlib import Path

import pytest

from quicknotes.core import i18n
from quicknotes.core.options import Options
from quicknotes.ui.style import ACCENTS, THEMES, colors, contrast

SOURCES = sorted((Path(__file__).parents[1] / "quicknotes").rglob("*.py"))


def marked() -> set[str]:
    found: set[str] = set()
    for path in SOURCES:
        for node in ast.walk(ast.parse(path.read_text(encoding="utf-8"))):
            if (
                isinstance(node, ast.Call)
                and isinstance(node.func, ast.Name)
                and node.func.id in ("_", "N_")
                and isinstance(node.args[0], ast.Constant)
                and isinstance(node.args[0].value, str)
            ):
                found.add(node.args[0].value)
    return found


def test_every_string_is_translated_and_no_translation_is_stale():
    assert marked() == set(i18n.TURKISH)


def test_placeholders_survive_translation():
    for english, turkish in i18n.TURKISH.items():
        expected = {token.replace("date", "tarih") for token in re.findall(r"{\w+}", english)}
        assert set(re.findall(r"{\w+}", turkish)) == expected, english


def test_turkish_follows_the_house_style():
    for text in i18n.TURKISH.values():
        assert "..." not in text and "’" not in text
        assert not re.search(r"\b(hala|kagit|ruzgar|dukkan)\b", text, re.I)
        assert text == text.strip() or text == " satır"


def test_no_turkish_outside_the_translation_table():
    for path in SOURCES:
        if path.name in ("turkish.py", "keys.py"):
            continue
        text = path.read_text(encoding="utf-8")
        for allowed in ("Türkçe", "{yıl}", '"İ"', '"ı"'):
            text = text.replace(allowed, "")
        assert not re.search("[çğıöşüÇĞİÖŞÜ]", text), path.name


@pytest.mark.parametrize("theme", THEMES)
def test_text_contrast_meets_wcag_aa(app, theme):
    custom = ["#ffff00", "#000000", "#ffffff", "#7f7f7f", "#ff0000"]
    for accent in ["auto", *ACCENTS, *custom]:
        c = colors(Options("", theme=theme, accent=accent))
        for back in (c.paper, c.soft):
            assert contrast(c.ink, back) >= 7, (accent, back)
            assert contrast(c.muted, back) >= 4.5, (accent, back)
            assert contrast(c.accent, back) >= 4.5, (accent, back)
            assert contrast(c.warning, back) >= 4.5
        assert contrast(c.button_ink, c.accent) >= 4.5, accent
