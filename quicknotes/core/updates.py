"""Find, verify and install new releases from the project's GitHub page.

A download is used only when its SHA-256 matches the one GitHub publishes for the file.
"""

import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
import tarfile
import time
import urllib.error
import urllib.request
import zipfile
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path

from .. import __version__
from .i18n import _
from .log import log, reason

REPOSITORY = "https://github.com/syaltha0/quick-notes"
API = "https://api.github.com/repos/syaltha0/quick-notes/releases/latest"
MAX_DOWNLOAD = 300 * 1024 * 1024
APP = "QuickNotes"


class UpdateError(Exception):
    """The message is ready to be shown."""


@dataclass(frozen=True)
class Release:
    version: str
    page: str
    url: str = ""
    sha256: str = ""
    size: int = 0


def number(version: str) -> tuple[int, ...]:
    match = re.fullmatch(r"v?(\d+)\.(\d+)(?:\.(\d+))?", version.strip())
    return tuple(int(part or 0) for part in match.groups()) if match else ()


def install_kind() -> str:
    """How this copy was installed: "windows", "linux" or "manual" for a source checkout."""
    if sys.platform == "win32" and getattr(sys, "frozen", False):
        return "windows"
    home = Path(__file__).resolve().parents[2]
    if sys.platform.startswith("linux") and home.name == "quick-notes":
        return "manual" if (home / "pyproject.toml").exists() else "linux"
    return "manual"


ASSETS = {"windows": "QuickNotes-Windows.zip", "linux": "QuickNotes-Linux.tar.gz"}


def fetch(url: str, timeout: float = 15):
    if not url.startswith("https://"):
        raise UpdateError(_("The update has an unexpected address."))
    request = urllib.request.Request(
        url, headers={"User-Agent": "quick-notes", "Accept": "application/vnd.github+json, */*"}
    )
    return urllib.request.urlopen(request, timeout=timeout)  # noqa: S310


def find() -> Release | None:
    """The latest release when it is newer than this app, otherwise nothing."""
    try:
        with fetch(API) as reply:
            data = json.loads(reply.read(4 * 1024 * 1024))
    except urllib.error.HTTPError as error:
        if error.code == 404:
            return None  # Nothing has been released yet.
        raise UpdateError(_("GitHub did not answer. Try again later.")) from None
    except (OSError, ValueError) as error:
        log.info("Update check: %s", reason(error))
        raise UpdateError(_("GitHub could not be reached. Check your connection.")) from None
    if not isinstance(data, dict) or not isinstance(data.get("tag_name"), str):
        raise UpdateError(_("GitHub did not answer. Try again later."))
    version = data["tag_name"].removeprefix("v")
    if not number(version) or number(version) <= number(__version__):
        return None
    page = f"{REPOSITORY}/releases/tag/{data['tag_name']}"
    for asset in data.get("assets") or []:
        digest = str(asset.get("digest") or "")
        if asset.get("name") == ASSETS.get(install_kind()) and digest.startswith("sha256:"):
            return Release(
                version,
                page,
                str(asset.get("browser_download_url")),
                digest.removeprefix("sha256:").lower(),
                int(asset.get("size") or 0),
            )
    return Release(version, page)


def download(release: Release, folder: Path, progress: Callable[[int], object]) -> Path:
    """Save the verified archive. A file that does not match is deleted."""
    folder.mkdir(parents=True, exist_ok=True)
    archive = folder / ASSETS[install_kind()]
    checksum, done = hashlib.sha256(), 0
    try:
        with fetch(release.url, 30) as reply, archive.open("wb") as file:
            while block := reply.read(256 * 1024):
                done += len(block)
                if done > MAX_DOWNLOAD:
                    raise UpdateError(_("The update is larger than expected."))
                checksum.update(block)
                file.write(block)
                if release.size:
                    progress(min(100, done * 100 // release.size))
        if checksum.hexdigest() != release.sha256:
            raise UpdateError(_("The update does not match its checksum, so it was not used."))
    except UpdateError:
        archive.unlink(missing_ok=True)
        raise
    except OSError as error:
        archive.unlink(missing_ok=True)
        log.warning("Update download: %s", reason(error))
        raise UpdateError(_("The update could not be downloaded. Try again later.")) from None
    return archive


def unpack(archive: Path) -> Path:
    """Extract next to the archive and return the folder that holds the new version."""
    target = archive.parent / "new"
    shutil.rmtree(target, ignore_errors=True)
    target.mkdir()
    if archive.suffix == ".zip":
        with zipfile.ZipFile(archive) as file:
            root = target.resolve()
            for name in file.namelist():
                if not (target / name).resolve().is_relative_to(root):
                    raise UpdateError(_("The update is incomplete, so it was not used."))
            file.extractall(target)
        ready, needed = target / APP, f"{APP}.exe"
    else:
        with tarfile.open(archive) as file:
            file.extractall(target, filter="data")
        ready, needed = target / "quick-notes", "install_linux.py"
    archive.unlink()
    if not (ready / needed).is_file():
        raise UpdateError(_("The update is incomplete, so it was not used."))
    return ready


def prepare(release: Release, data: Path, progress: Callable[[int], object]) -> Path:
    return unpack(download(release, data / "update", progress))


def start(command: list[str], folder: Path) -> None:
    # A packaged app must not pass its own unpacking details on to another copy.
    environment = os.environ | {"PYINSTALLER_RESET_ENVIRONMENT": "1"}
    environment.pop("QT_SCALE_FACTOR", None)
    detached = sys.platform != "win32"
    subprocess.Popen(
        command, cwd=folder, env=environment, close_fds=True, start_new_session=detached
    )


def hand_over(ready: Path) -> None:
    """Start the installer of the new version. The caller must exit right after."""
    if install_kind() == "windows":
        target = Path(sys.executable).parent
        start([str(ready / f"{APP}.exe"), "--finish-update", str(target)], ready)
        return
    main = Path(__file__).resolve().parents[2] / "main.py"
    subprocess.run([sys.executable, "install_linux.py"], cwd=ready, check=True, timeout=120)
    start([sys.executable, str(main), "--background"], main.parent)


def beside(folder: Path) -> Path:
    return folder.with_name(folder.name + ".old")


def replace_folder(source: Path, target: Path, patience: float = 30) -> None:
    """Swap the program folder. The old one comes back when anything goes wrong."""
    kept = beside(target)
    deadline = time.monotonic() + patience
    while True:
        try:
            shutil.rmtree(kept, ignore_errors=True)
            target.rename(kept)
            break
        except OSError:
            # Windows holds the folder until the old process has fully ended.
            if time.monotonic() > deadline:
                raise
            time.sleep(0.3)
    try:
        shutil.copytree(source, target)
    except OSError:
        shutil.rmtree(target, ignore_errors=True)
        kept.rename(target)
        raise
    shutil.rmtree(kept, ignore_errors=True)


def finish(target: Path) -> None:
    """Runs inside the new Windows version, from its temporary folder."""
    source = Path(sys.executable).parent
    program = target / f"{APP}.exe"
    if not program.is_file() or source == target:
        raise UpdateError(_("The update is incomplete, so it was not used."))
    try:
        replace_folder(source, target)
    finally:
        # Either the new version or the restored old one.
        start([str(program), "--background"], target)


def clean(data: Path) -> None:
    """Remove what a finished update left behind."""
    shutil.rmtree(data / "update", ignore_errors=True)
    if install_kind() == "windows":
        # Left when the previous version was still closing during the swap.
        shutil.rmtree(beside(Path(sys.executable).parent), ignore_errors=True)
