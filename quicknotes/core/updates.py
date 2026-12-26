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
import tempfile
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
from .packaged import DATA, appimage, frozen, portable_data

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
    """How this copy was installed, which decides how it is updated.

    "manual" copies belong to a package manager or a source checkout, so only the page is offered.
    """
    if sys.platform == "win32":
        if not frozen():
            return "manual"
        installed = (Path(sys.executable).parent / "unins000.exe").is_file()
        return "setup" if installed else "portable"
    image = appimage()
    if image:
        return "appimage" if os.access(image.parent, os.W_OK) else "manual"
    home = Path(__file__).resolve().parents[2]
    own = home.name == "quick-notes" and not (home / "pyproject.toml").exists()
    return "linux" if own and not frozen() and os.access(home, os.W_OK) else "manual"


ASSETS = {
    "setup": "QuickNotes-Setup.exe",
    "portable": "QuickNotes-Portable.zip",
    "appimage": "QuickNotes-x86_64.AppImage",
    "linux": "QuickNotes-Linux.tar.gz",
}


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


def staging(data: Path) -> Path:
    # The data of a portable copy lies inside the folder that is about to be replaced.
    return Path(tempfile.gettempdir()) / "QuickNotes-update" if portable_data() else data / "update"


def prepare(release: Release, data: Path, progress: Callable[[int], object]) -> Path:
    file = download(release, staging(data), progress)
    return unpack(file) if file.name.endswith((".zip", ".tar.gz")) else file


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
    kind = install_kind()
    if kind == "setup":
        # Keeps the folder and the choices of the first installation and starts the app again.
        start([str(ready), "/SILENT", "/SUPPRESSMSGBOXES", "/NORESTART", "/UPDATE"], ready.parent)
        return
    if kind == "portable":
        target = Path(sys.executable).parent
        start([str(ready / f"{APP}.exe"), "--finish-update", str(target)], ready)
        return
    image = appimage()
    if image:
        replace_image(ready, image)
        start([str(image), "--background"], image.parent)
        return
    main = Path(__file__).resolve().parents[2] / "main.py"
    subprocess.run([sys.executable, "install_linux.py"], cwd=ready, check=True, timeout=120)
    start([sys.executable, str(main), "--background"], main.parent)


def replace_image(ready: Path, image: Path) -> None:
    """Swap the file in one step. The running copy keeps the old one open until it ends."""
    fresh = image.with_name(image.name + ".new")
    try:
        shutil.copyfile(ready, fresh)
        fresh.chmod(0o755)
        fresh.replace(image)
    finally:
        fresh.unlink(missing_ok=True)


def beside(folder: Path) -> Path:
    return folder.with_name(folder.name + ".old")


def drop(kept: Path) -> None:
    """Delete a replaced version, unless an interrupted update left the user's data in it."""
    if (kept / DATA).is_dir():
        kept.rename(kept.with_name(f"{kept.name}-{time.time_ns()}"))
    else:
        shutil.rmtree(kept, ignore_errors=True)


def replace_folder(source: Path, target: Path, patience: float = 30) -> None:
    """Swap the program folder. The old one comes back when anything goes wrong."""
    kept = beside(target)
    deadline = time.monotonic() + patience
    while True:
        try:
            drop(kept)
            target.rename(kept)
            break
        except OSError:
            # Windows holds the folder until the old process has fully ended.
            if time.monotonic() > deadline:
                raise
            time.sleep(0.3)
    try:
        shutil.copytree(source, target)
        if (kept / DATA).is_dir():
            shutil.rmtree(target / DATA, ignore_errors=True)
            (kept / DATA).rename(target / DATA)
    except OSError:
        shutil.rmtree(target, ignore_errors=True)
        kept.rename(target)
        raise
    drop(kept)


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
    shutil.rmtree(staging(data), ignore_errors=True)
    kept = beside(Path(sys.executable).parent)
    if install_kind() == "portable" and not (kept / DATA).is_dir():
        # Left when the previous version was still closing during the swap.
        shutil.rmtree(kept, ignore_errors=True)
