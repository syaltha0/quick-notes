"""Build the Windows program folder. Run from the repository root:

uv run tools/build_windows.py [destination] [--packages]

With --packages, the installer and the portable archive are made too. That needs Inno Setup 6.
"""

import os
import shutil
import struct
import subprocess
import sys
from pathlib import Path

# Offscreen, a picture has as many pixels as asked for, whatever the scale of this display.
os.environ["QT_QPA_PLATFORM"] = "offscreen"
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import PyInstaller.__main__
from PySide6.QtWidgets import QApplication

from quicknotes import __version__
from quicknotes.ui.style import logo
from quicknotes.ui.thumbnails import png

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


PORTABLE = """This folder makes this copy of Quick Notes portable.

Settings, drafts, waiting entries and the log are kept here. Your notes stay in the folder you
choose, and a Nextcloud app password stays in Windows Credential Manager.
"""


def write_icon(path: Path) -> None:
    """One sharp picture for every size Windows asks for."""
    pictures = []
    for size in (16, 20, 24, 32, 40, 48, 64, 128, 256):
        picture = logo(size).pixmap(size, size).toImage()
        if picture.width() != size:
            raise OSError("The icon could not be written.")
        pictures.append((size % 256, png(picture)))
    offset = 6 + 16 * len(pictures)
    head, body = struct.pack("<3H", 0, 1, len(pictures)), b""
    for size, data in pictures:
        head += struct.pack("<4B2H2I", size, size, 0, 0, 1, 32, len(data), offset + len(body))
        body += data
    path.write_bytes(head + body)


def compiler() -> str:
    found = shutil.which("ISCC")
    places = [os.environ.get("LOCALAPPDATA", "") + r"\Programs", os.environ["ProgramFiles(x86)"]]
    for place in places:
        found = found or shutil.which("ISCC", path=place + r"\Inno Setup 6")
    if not found:
        raise SystemExit("Inno Setup 6 is missing. Get it from https://jrsoftware.org/isdl.php")
    return found


def pack(destination: Path) -> None:
    source = (destination / "QuickNotes").resolve()
    out = destination.resolve()
    subprocess.run(
        [
            compiler(),
            "/Q",
            f"/DVersion={__version__}",
            f"/DSource={source}",
            f"/DOut={out}",
            str(Path("packaging/windows.iss").resolve()),
        ],
        check=True,
    )
    portable = Path("build/portable")
    shutil.rmtree(portable, ignore_errors=True)
    shutil.copytree(source, portable / "QuickNotes")
    (portable / "QuickNotes/Data").mkdir()
    (portable / "QuickNotes/Data/README.txt").write_text(PORTABLE, encoding="utf-8")
    shutil.make_archive(str(out / "QuickNotes-Portable"), "zip", portable, "QuickNotes")
    shutil.rmtree(portable)


def build(destination: Path) -> None:
    app = QApplication([])
    work = Path("build")
    work.mkdir(exist_ok=True)
    icon = work / "QuickNotes.ico"
    write_icon(icon)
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
    places = [a for a in sys.argv[1:] if not a.startswith("--")]
    destination = Path(places[0] if places else "dist")
    build(destination)
    if "--packages" in sys.argv:
        pack(destination)
