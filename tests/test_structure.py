"""Keep the layers apart, so the logic stays testable without windows."""

import ast
from pathlib import Path

import pytest

ROOT = Path(__file__).parents[1] / "quicknotes"


def imported(path: Path) -> set[str]:
    package = path.relative_to(ROOT.parent).parent.parts
    found = set()
    for node in ast.walk(ast.parse(path.read_text(encoding="utf-8"))):
        if isinstance(node, ast.Import):
            found |= {alias.name for alias in node.names}
        elif isinstance(node, ast.ImportFrom):
            base = package[: len(package) - node.level + 1] if node.level else ()
            found.add(".".join([*base, *([node.module] if node.module else [])]))
    return found


@pytest.mark.parametrize("layer", ["core", "system"])
def test_lower_layers_do_not_know_the_interface(layer):
    for path in (ROOT / layer).rglob("*.py"):
        for name in imported(path):
            assert not name.startswith("quicknotes.ui"), path.name
            if layer == "core":
                assert name != "PySide6.QtWidgets", path.name


def test_no_module_grows_out_of_hand():
    for path in ROOT.rglob("*.py"):
        lines = len(path.read_text(encoding="utf-8").splitlines())
        assert lines <= 700, f"{path.name} has {lines} lines. Split it."
