"""Run with uv run build_windows.py from the repository root."""

from pathlib import Path

import PyInstaller.__main__
from PySide6.QtWidgets import QApplication

from quicknote.style import logo


def build(destination: Path = Path("dist")):
    app = QApplication([])
    icon = Path("build/QuickNote.ico")
    icon.parent.mkdir(exist_ok=True)
    if not logo(256).pixmap(256, 256).save(str(icon), "ICO"):
        raise OSError("Simge yazılamadı.")
    app.quit()
    PyInstaller.__main__.run(
        [
            "--name",
            "QuickNote",
            "--distpath",
            str(destination.resolve()),
            "--windowed",
            "--onedir",
            "--collect-submodules",
            "win32ctypes.core.ctypes",
            "--noconfirm",
            "--icon",
            str(icon.resolve()),
            "--specpath",
            "build",
            "--log-level",
            "WARN",
            str(Path("main.py").resolve()),
        ]
    )


if __name__ == "__main__":
    build()
