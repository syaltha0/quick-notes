"""Where a packaged copy runs from and what that changes.

A copy on Windows that has a folder named Data next to it is portable and keeps everything there.
"""

import os
import shutil
import sys
from pathlib import Path

DATA = "Data"
# Python inside a package looks for certificates where its build machine had them.
CERTIFICATES = (
    "/etc/ssl/certs/ca-certificates.crt",
    "/etc/pki/ca-trust/extracted/pem/tls-ca-bundle.pem",
    "/etc/pki/tls/certs/ca-bundle.crt",
    "/etc/ssl/ca-bundle.pem",
    "/etc/ssl/cert.pem",
)


def frozen() -> bool:
    return bool(getattr(sys, "frozen", False))


def portable_data() -> Path | None:
    if sys.platform != "win32" or not frozen():
        return None
    folder = Path(sys.executable).parent / DATA
    return folder if folder.is_dir() else None


def appimage() -> Path | None:
    """The AppImage file this copy runs from. Other AppImages pass their own variables on."""
    file, mount = os.environ.get("APPIMAGE"), os.environ.get("APPDIR")
    if not frozen() or not file or not mount:
        return None
    inside = Path(sys.executable).resolve().is_relative_to(Path(mount).resolve())
    return Path(file) if inside else None


def launch_args() -> list[str]:
    """The command that starts this copy again, also after the next login."""
    image = appimage()
    if image:
        return [str(image)]
    if frozen():
        return [sys.executable]
    interpreter = Path(sys.executable)
    if sys.platform == "win32":
        interpreter = interpreter.with_name("pythonw.exe")
    return [str(interpreter), str(Path(__file__).resolve().parents[2] / "main.py")]


def short_command() -> list[str]:
    """What a person types to start this copy."""
    packaged = Path(__file__).resolve().is_relative_to("/usr")
    return ["quick-notes"] if packaged and shutil.which("quick-notes") else launch_args()


def settle_environment() -> None:
    """Give programs started from a Linux package the system's libraries, not the bundled ones."""
    if not frozen() or not sys.platform.startswith("linux"):
        return
    original = os.environ.pop("LD_LIBRARY_PATH_ORIG", None)
    if original:
        os.environ["LD_LIBRARY_PATH"] = original
    else:
        os.environ.pop("LD_LIBRARY_PATH", None)
    found = next((path for path in CERTIFICATES if os.path.isfile(path)), None)
    if found:
        os.environ.setdefault("SSL_CERT_FILE", found)
