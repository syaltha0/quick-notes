"""Windows hotkey registration, session startup and desktop activation."""

import os
import subprocess
import sys
from collections.abc import Callable
from pathlib import Path

from PySide6.QtCore import QAbstractNativeEventFilter, QTimer
from PySide6.QtWidgets import QApplication

from ..core.files import atomic_write
from ..core.i18n import _

WINDOWS = sys.platform == "win32"
if WINDOWS:
    import ctypes
    import winreg
    from ctypes import wintypes

    user32 = ctypes.windll.user32
    RUN = r"Software\Microsoft\Windows\CurrentVersion\Run"


def key_codes(shortcut: str) -> tuple[int, int]:
    *modifiers, key = shortcut.split("+")
    codes = {"Alt": 1, "Ctrl": 2, "Shift": 4, "Meta": 8}
    if len(key) == 1 and key.isascii() and key.isalnum() and modifiers:
        vk = ord(key.upper())
    elif key in {f"F{i}" for i in range(1, 25)} - {"F12"}:
        vk = 111 + int(key[1:])
    elif key == "Space" and modifiers:
        vk = 32
    else:
        raise ValueError(
            _("Use Ctrl, Alt or Win with a letter, a digit or Space. F keys also work, except F12.")
        )
    if set(modifiers) - codes.keys() or set(modifiers) == {"Shift"}:
        raise ValueError(_("Pick a shortcut that includes Ctrl, Alt or Win."))
    return 0x4000 | sum(codes[m] for m in set(modifiers)), vk


class Hotkey(QAbstractNativeEventFilter):
    def __init__(self, callback: Callable[[], None]):
        super().__init__()
        self.callback = callback
        self.current = ""
        self.identifier = 0x410
        if WINDOWS:
            app = QApplication.instance()
            if app is None:
                raise RuntimeError("QApplication is not running")
            app.installNativeEventFilter(self)

    def bind(self, shortcut: str):
        if not WINDOWS or self.current == shortcut:
            return
        flags, vk = key_codes(shortcut)
        new_id = self.identifier ^ 1
        if not user32.RegisterHotKey(None, new_id, flags, vk):
            raise ValueError(
                _("{shortcut} is taken. Pick another shortcut in Settings.").format(
                    shortcut=shortcut
                )
            )
        self.unbind()
        self.identifier = new_id
        self.current = shortcut

    def unbind(self):
        if WINDOWS and self.current:
            user32.UnregisterHotKey(None, self.identifier)
            self.current = ""

    def nativeEventFilter(self, eventType, message):
        if WINDOWS and bytes(eventType) in (b"windows_generic_MSG", b"windows_dispatcher_MSG"):
            event = wintypes.MSG.from_address(int(message))
            if event.message == 0x0312 and event.wParam == self.identifier:
                QTimer.singleShot(0, self.callback)
                return True, 0
        return False, 0


def startup_file() -> Path:
    return (
        Path(os.environ.get("XDG_CONFIG_HOME") or Path.home() / ".config")
        / "autostart/quick-notes.desktop"
    )


def starts_at_login() -> bool:
    if WINDOWS:
        try:
            with winreg.OpenKey(winreg.HKEY_CURRENT_USER, RUN) as key:
                return bool(winreg.QueryValueEx(key, "QuickNotes")[0])
        except FileNotFoundError:
            return False
    return startup_file().is_file()


def launch_args() -> list[str]:
    if getattr(sys, "frozen", False):
        return [sys.executable]
    interpreter = Path(sys.executable)
    if WINDOWS:
        interpreter = interpreter.with_name("pythonw.exe")
    return [str(interpreter), str(Path(__file__).resolve().parents[1] / "main.py")]


def desktop_quote(value: str) -> str:
    escaped = value.replace("%", "%%")
    for char in ("\\", '"', "$", "\x60"):
        escaped = escaped.replace(char, "\\" + char)
    return '"' + escaped.replace("\\", "\\\\") + '"'


def set_startup(enabled: bool):
    args = [*launch_args(), "--background"]
    if WINDOWS:
        with winreg.CreateKey(winreg.HKEY_CURRENT_USER, RUN) as key:
            if enabled:
                winreg.SetValueEx(
                    key, "QuickNotes", 0, winreg.REG_SZ, subprocess.list2cmdline(args)
                )
            else:
                winreg.DeleteValue(key, "QuickNotes")
    elif enabled:
        path = startup_file()
        path.parent.mkdir(parents=True, exist_ok=True)
        command = " ".join(map(desktop_quote, args))
        atomic_write(
            path,
            f"[Desktop Entry]\nType=Application\nName=Quick Notes\nExec={command}\nTerminal=false\n",
        )
    else:
        startup_file().unlink(missing_ok=True)


def focus(window):
    window.showNormal()
    window.raise_()
    if WINDOWS:
        user32.SetForegroundWindow(wintypes.HWND(int(window.winId())))
    window.activateWindow()
    if window.windowHandle():
        window.windowHandle().requestActivate()


def reduced_motion() -> bool:
    """Respect the system-wide switch that turns interface animations off."""
    if not WINDOWS:
        return False
    enabled = wintypes.BOOL(True)
    user32.SystemParametersInfoW(0x1042, 0, ctypes.byref(enabled), 0)
    return not enabled.value
