"""Build the Linux packages. Run from the repository root on the oldest system to support:

uv run tools/build_linux.py [destination]

Needs nfpm, appimagetool and the AppImage runtime, see .github/workflows/packages.yml.
The AppImage, .deb and .rpm bring their own Python and Qt, because many distributions have no
PySide6 or an old one. The Arch package uses the distribution's.
"""

import json
import os
import shutil
import subprocess
import sys
from pathlib import Path

os.environ["QT_QPA_PLATFORM"] = "offscreen"
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import PyInstaller.__main__
from PySide6.QtWidgets import QApplication

from install_linux import ENTRY
from quicknotes import __version__
from quicknotes.ui.style import logo, mark_svg

NAME = "quick-notes"
WORK = Path("build/linux")
HOME = f"/usr/lib/{NAME}"
# Part of every desktop. Graphics drivers need the system's own, often newer, copies of these.
FROM_SYSTEM = (
    "libstdc++.so*",
    "libgcc_s.so*",
    "libwayland-*.so*",
    "libxcb.so*",
    "libX11.so*",
    "libX11-xcb.so*",
    "libdrm.so*",
    "libfontconfig.so*",
    "libfreetype.so*",
    "libexpat.so*",
    "libz.so*",
    "libdbus-1.so*",
    "libsystemd.so*",
    "libgbm.so*",
    # The parts of GLib have to come from the same version, with what they need.
    "libglib-2.0.so*",
    "libgthread-2.0.so*",
    "libgobject-2.0.so*",
    "libgmodule-2.0.so*",
    "libgio-2.0.so*",
    "libpcre*.so*",
    "libmount.so*",
    "libblkid.so*",
    "libselinux.so*",
    # Only for libsystemd.
    "libgcrypt.so*",
    "libgpg-error.so*",
    "libcap.so*",
    "liblz4.so*",
)
# Shipped by the Qt hooks but never used by this app.
UNUSED = (
    "libQt6Pdf*",
    "libQt6Quick*",
    "libQt6Qml*",
    "libQt6VirtualKeyboard*",
    "libQt6EglF[sS]*",
    "libgtk-3*",
    "libgdk*",
    "plugins/imageformats/*pdf*",
    "plugins/platforms/libqeglfs*",
    "plugins/platforms/libqlinuxfb*",
    "plugins/platforms/libqminimal*",
    "plugins/platforms/libqvkkhrdisplay*",
    "plugins/platforms/libqvnc*",
    "plugins/platforminputcontexts/libqtvirtualkeyboard*",
    "plugins/platformthemes/libqgtk3*",
    "plugins/egldeviceintegrations",
    "plugins/networkinformation",
    "plugins/tls",
    "plugins/generic",
)


def trim(folder: Path) -> None:
    internal = folder / "_internal"
    qt = internal / "PySide6/Qt"
    for base, patterns in ((internal, FROM_SYSTEM + UNUSED), (qt, UNUSED), (qt / "lib", UNUSED)):
        for pattern in patterns:
            for path in base.glob(pattern):
                if path.is_dir():
                    shutil.rmtree(path)
                else:
                    path.unlink()
    for path in (qt / "translations").glob("*.qm"):
        if path.stem not in ("qtbase_tr", "qtbase_en"):
            path.unlink()


def freeze() -> Path:
    PyInstaller.__main__.run(
        [
            f"--name={NAME}",
            f"--distpath={WORK.resolve()}",
            "--onedir",
            "--strip",
            f"--add-data={Path('quicknotes/fonts').resolve()}:quicknotes/fonts",
            "--noconfirm",
            "--specpath=build",
            "--log-level=WARN",
            str(Path("main.py").resolve()),
        ]
    )
    trim(WORK / NAME)
    return WORK / NAME


def write_shared() -> dict[str, Path]:
    """The menu entry and the icons."""
    files = {
        "entry": WORK / f"{NAME}.desktop",
        "vector": WORK / f"{NAME}.svg",
        "image": WORK / f"{NAME}.png",
    }
    files["entry"].write_text(ENTRY.format(command=NAME), encoding="utf-8")
    files["vector"].write_text(mark_svg(), encoding="utf-8")
    if not logo(256).pixmap(256, 256).save(str(files["image"])):
        raise OSError("The icon could not be written.")
    return files


def appimage(program: Path, shared: dict[str, Path], out: Path) -> None:
    folder = WORK / "AppDir"
    shutil.rmtree(folder, ignore_errors=True)
    shutil.copytree(program, folder / HOME[1:], symlinks=True)
    for kind in ("entry", "image"):
        shutil.copy(shared[kind], folder)
    shutil.copy(shared["image"], folder / ".DirIcon")
    run = folder / "AppRun"
    run.write_text(
        f'#!/bin/sh\nexec "${{APPDIR:-$(dirname "$(readlink -f "$0")")}}{HOME}/{NAME}" "$@"\n'
    )
    run.chmod(0o755)
    target = out / "QuickNotes-x86_64.AppImage"
    subprocess.run(
        [
            os.environ.get("APPIMAGETOOL", "appimagetool"),
            "--no-appstream",
            "--runtime-file",
            os.environ["APPIMAGE_RUNTIME"],
            str(folder),
            str(target),
        ],
        check=True,
        env=os.environ | {"ARCH": "x86_64", "VERSION": __version__},
    )
    target.chmod(0o755)


def package(kind: str, target: Path, contents: list[dict], **more) -> None:
    """nfpm reads YAML, and JSON is YAML."""
    config = {
        "name": NAME,
        "version": __version__,
        "arch": "amd64",
        "section": "utils",
        "priority": "optional",
        "maintainer": "syaltha0 <syaltha0@users.noreply.github.com>",
        "description": "Quick capture for local and Nextcloud notes\n"
        "Press a shortcut, type, press Enter. The text is added to a Markdown note.",
        "homepage": "https://github.com/syaltha0/quick-notes",
        "license": "MIT",
        "contents": contents,
    } | more
    file = WORK / f"{kind}.json"
    file.write_text(json.dumps(config, indent=1), encoding="utf-8")
    subprocess.run(
        ["nfpm", "package", "--packager", kind, "--config", str(file), "--target", str(target)],
        check=True,
    )


def common(shared: dict[str, Path]) -> list[dict]:
    icons = "/usr/share/icons/hicolor"
    places = {
        shared["entry"]: f"/usr/share/applications/{NAME}.desktop",
        shared["vector"]: f"{icons}/scalable/apps/{NAME}.svg",
        shared["image"]: f"{icons}/256x256/apps/{NAME}.png",
        Path("LICENSE"): f"/usr/share/licenses/{NAME}/LICENSE",
    }
    return [
        {"src": str(source), "dst": place, "file_info": {"mode": 0o644}}
        for source, place in places.items()
    ]


def arch_program() -> list[dict]:
    """Only this app's own files. Python and Qt come from the distribution."""
    source = WORK / "source"
    shutil.rmtree(source, ignore_errors=True)
    hidden = shutil.ignore_patterns("__pycache__")
    shutil.copytree("quicknotes", source / "quicknotes", ignore=hidden)
    shutil.copy("main.py", source)
    starter = WORK / "starter"
    starter.write_text(f'#!/bin/sh\nexec /usr/bin/python {HOME}/main.py "$@"\n')
    return [
        {"src": str(source), "dst": HOME, "type": "tree"},
        {"src": str(starter), "dst": f"/usr/bin/{NAME}", "file_info": {"mode": 0o755}},
    ]


def build(out: Path) -> None:
    app = QApplication([])
    WORK.mkdir(parents=True, exist_ok=True)
    out.mkdir(parents=True, exist_ok=True)
    shared = write_shared()
    app.quit()
    program = freeze()
    appimage(program, shared, out)
    bundled = [
        {"src": str(program), "dst": HOME, "type": "tree"},
        {"src": f"{HOME}/{NAME}", "dst": f"/usr/bin/{NAME}", "type": "symlink"},
        *common(shared),
    ]
    package(
        "deb",
        out / f"{NAME}_amd64.deb",
        bundled,
        depends=[
            "libc6 (>= 2.35)",
            "libstdc++6",
            "libdbus-1-3",
            "libegl1",
            "libfontconfig1",
            "libfreetype6",
            "libgl1",
            "libglib2.0-0t64 | libglib2.0-0",
            "libwayland-client0",
            "libwayland-cursor0",
            "libwayland-egl1",
            "libx11-6",
            "libx11-xcb1",
            "libxcb1",
            "zlib1g",
        ],
        recommends=["libsecret-tools"],
    )
    libraries = (
        "libstdc++.so.6",
        "libdbus-1.so.3",
        "libEGL.so.1",
        "libGL.so.1",
        "libfontconfig.so.1",
        "libfreetype.so.6",
        "libglib-2.0.so.0",
        "libgthread-2.0.so.0",
        "libgobject-2.0.so.0",
        "libgio-2.0.so.0",
        "libwayland-client.so.0",
        "libwayland-cursor.so.0",
        "libwayland-egl.so.1",
        "libX11.so.6",
        "libX11-xcb.so.1",
        "libxcb.so.1",
        "libz.so.1",
    )
    package(
        "rpm",
        out / f"{NAME}.x86_64.rpm",
        bundled,
        depends=[f"{name}()(64bit)" for name in libraries],
        # Fedora and openSUSE keep it in packages with different names.
        recommends=["/usr/bin/secret-tool"],
    )
    package(
        "archlinux",
        out / f"{NAME}-any.pkg.tar.zst",
        [*arch_program(), *common(shared)],
        arch="all",
        depends=["python", "pyside6", "qt6-wayland", "libsecret"],
    )


if __name__ == "__main__":
    build(Path(sys.argv[1] if len(sys.argv) > 1 else "dist"))
