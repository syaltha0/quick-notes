"""Install the app for the current Linux user, without modifying desktop settings."""

import os
import shutil
import sys
from pathlib import Path

from PySide6.QtWidgets import QApplication

from quicknote.desktop import desktop_quote
from quicknote.storage import atomic_write
from quicknote.style import logo


def install(data: Path, interpreter: str) -> Path:
    src = Path(__file__).resolve().parent
    dest = data / "quick-note"
    package = dest / "quicknote"
    package.mkdir(parents=True, exist_ok=True)
    for module in (src / "quicknote").glob("*.py"):
        shutil.copyfile(module, package / module.name)
    shutil.copyfile(src / "main.py", dest / "main.py")
    icon = dest / "quick-note.png"
    if not logo(128).pixmap(128, 128).save(str(icon)):
        raise OSError("Simge yazılamadı.")
    desktop = data / "applications/quick-note.desktop"
    desktop.parent.mkdir(parents=True, exist_ok=True)
    command = f"{desktop_quote(interpreter)} {desktop_quote(str(dest / 'main.py'))}"
    atomic_write(
        desktop,
        f"""[Desktop Entry]
Version=1.0
Type=Application
Name=Quick Note
GenericName=Hızlı not
Comment=Kısayolla not al ve seçtiğin klasöre kaydet
Exec={command}
Icon={icon}
Categories=Utility;TextEditor;
Terminal=false
StartupNotify=true
X-KDE-Shortcuts=Ctrl+Alt+N
""",
    )
    desktop.chmod(0o644)
    return desktop


if __name__ == "__main__":
    if not sys.platform.startswith("linux"):
        sys.exit("Bu kurucu Linux içindir.")
    if os.geteuid() == 0:
        sys.exit("Kurucuyu sudo olmadan kullanıcı hesabınla çalıştır.")
    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    app = QApplication([])
    data = Path(os.environ.get("XDG_DATA_HOME") or Path.home() / ".local/share")
    print(install(data, sys.executable))
    print("Kurulum tamamlandı. Uygulama menüsünden Quick Note'u aç.")
    print("Masaüstünün kısayol ayarlarından Quick Note için Ctrl+Alt+N atamasını kontrol et.")
