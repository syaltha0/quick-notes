"""Build the Windows program folder. Run from the repository root:

uv run tools/build_windows.py [destination]
"""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import PyInstaller.__main__
from PySide6.QtWidgets import QApplication

from quicknotes import __version__
from quicknotes.ui.style import logo

# Shipped by the Qt hooks but never loaded by this app. The software OpenGL library alone is 20 MB.
UNUSED = (
    "opengl32sw.dll",
    "d3dcompiler*.dll",
    "Qt6Pdf.dll",
    "Qt6VirtualKeyboard.dll",
    "Qt6Quick.dll",
    "Qt6Qml*.dll",
    "Qt6OpenGL.dll",
    "plugins/imageformats/qtiff.dll",
    "plugins/imageformats/qwebp.dll",
    "plugins/imageformats/qicns.dll",
    "plugins/imageformats/qtga.dll",
    "plugins/imageformats/qwbmp.dll",
    "plugins/imageformats/qpdf.dll",
    "plugins/imageformats/qgif.dll",
    "plugins/platforms/qdirect2d.dll",
    "plugins/platforms/qminimal.dll",
    "plugins/networkinformation/*",
    "plugins/tls/*",
    "plugins/generic/*",
)
VERSION = """VSVersionInfo(
  ffi=FixedFileInfo(filevers={numbers}, prodvers={numbers}),
  kids=[
    StringFileInfo([StringTable('040904B0', [
      StringStruct('ProductName', 'Quick Notes'),
      StringStruct('FileDescription', 'Quick Notes'),
      StringStruct('FileVersion', '{text}'),
      StringStruct('ProductVersion', '{text}'),
      StringStruct('LegalCopyright', 'MIT License'),
    ])]),
    VarFileInfo([VarStruct('Translation', [1033, 1200])])
  ]
)
"""


def trim(folder: Path) -> None:
    root = folder / "_internal" / "PySide6"
    for pattern in UNUSED:
        for path in root.glob(pattern):
            path.unlink()
    for path in (root / "translations").glob("*.qm"):
        if path.stem not in ("qtbase_tr", "qtbase_en"):
            path.unlink()


def build(destination: Path) -> None:
    app = QApplication([])
    work = Path("build")
    work.mkdir(exist_ok=True)
    icon = work / "QuickNotes.ico"
    if not logo(256).pixmap(256, 256).save(str(icon), "ICO"):
        raise OSError("The icon could not be written.")
    app.quit()
    version = work / "version.txt"
    numbers = (*map(int, __version__.split(".")), 0)
    version.write_text(VERSION.format(numbers=numbers, text=__version__), encoding="utf-8")
    PyInstaller.__main__.run(
        [
            "--name=QuickNotes",
            f"--distpath={destination.resolve()}",
            "--windowed",
            "--onedir",
            "--collect-submodules=win32ctypes.core.ctypes",
            f"--add-data={Path('quicknotes/fonts').resolve()};quicknotes/fonts",
            "--noconfirm",
            f"--icon={icon.resolve()}",
            f"--version-file={version.resolve()}",
            "--specpath=build",
            "--log-level=WARN",
            str(Path("main.py").resolve()),
        ]
    )
    trim(destination / "QuickNotes")


if __name__ == "__main__":
    build(Path(sys.argv[1] if len(sys.argv) > 1 else "dist"))
