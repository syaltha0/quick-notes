"""Install or remove Quick Notes for the current Linux user. Nothing needs root."""

import os
import shutil
import sys
from pathlib import Path

from PySide6.QtWidgets import QApplication

from quicknotes.desktop import desktop_quote, startup_file
from quicknotes.storage import atomic_write
from quicknotes.style import logo, mark_svg

ENTRY = """[Desktop Entry]
Version=1.0
Type=Application
Name=Quick Notes
GenericName=Quick capture
GenericName[tr]=Hızlı not
Comment=Press a shortcut, type, press Enter
Comment[tr]=Kısayola bas, yaz, Enter'la kaydet
Keywords=note;capture;nextcloud;markdown;
Keywords[tr]=not;hızlı not;nextcloud;markdown;
Exec={command}
Icon=quick-notes
Categories=Utility;TextEditor;
Terminal=false
StartupNotify=true
StartupWMClass=quick-notes
X-KDE-Shortcuts=Ctrl+Alt+N
Actions=settings;

[Desktop Action settings]
Name=Settings
Name[tr]=Ayarlar
Exec={command} --settings
"""


def places(data: Path) -> dict[str, Path]:
    return {
        "app": data / "quick-notes",
        "entry": data / "applications/quick-notes.desktop",
        "vector": data / "icons/hicolor/scalable/apps/quick-notes.svg",
        "image": data / "icons/hicolor/128x128/apps/quick-notes.png",
    }


def install(data: Path, interpreter: str) -> Path:
    source = Path(__file__).resolve().parent
    where = places(data)
    package = where["app"] / "quicknotes"
    # Modules removed from a newer version must not stay behind.
    shutil.rmtree(package, ignore_errors=True)
    package.mkdir(parents=True)
    for module in (source / "quicknotes").glob("*.py"):
        shutil.copyfile(module, package / module.name)
    shutil.copyfile(source / "main.py", where["app"] / "main.py")
    for name in ("entry", "vector", "image"):
        where[name].parent.mkdir(parents=True, exist_ok=True)
    atomic_write(where["vector"], mark_svg())
    if not logo(128).pixmap(128, 128).save(str(where["image"])):
        raise OSError("The icon could not be written.")
    program = desktop_quote(str(where["app"] / "main.py"))
    atomic_write(where["entry"], ENTRY.format(command=f"{desktop_quote(interpreter)} {program}"))
    where["entry"].chmod(0o644)
    where["vector"].chmod(0o644)
    return where["entry"]


def uninstall(data: Path) -> None:
    where = places(data)
    shutil.rmtree(where["app"], ignore_errors=True)
    for name in ("entry", "vector", "image"):
        where[name].unlink(missing_ok=True)
    startup_file().unlink(missing_ok=True)


if __name__ == "__main__":
    if not sys.platform.startswith("linux"):
        sys.exit("This installer is for Linux.")
    if os.geteuid() == 0:
        sys.exit("Run this as your own user, without sudo.")
    data = Path(os.environ.get("XDG_DATA_HOME") or Path.home() / ".local/share")
    if "--uninstall" in sys.argv:
        uninstall(data)
        print("Quick Notes was removed. Your notes, settings and drafts were kept.")
        sys.exit()
    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    app = QApplication([])
    print(install(data, sys.executable))
    print("Installed. Open Quick Notes from the application menu.")
    print("If Ctrl+Alt+N does not open it, assign the key in your desktop's shortcut settings.")
