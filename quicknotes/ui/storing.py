"""Settings that reach beyond the app: the shortcut, the startup entry and the file."""

from pathlib import Path

from ..core.notes import prepare_folder
from ..core.options import Options, save_options
from ..system.desktop import Hotkey, set_startup, starts_at_login


def store_settings(path: Path, hotkey: Hotkey, config: Options, login: bool) -> None:
    """Change all of them or none. A failure takes the system changes back."""
    if not config.remote:
        prepare_folder(Path(config.folder))
    previous = hotkey.current
    was_enabled = starts_at_login()
    hotkey.bind(config.hotkey)
    try:
        if login != was_enabled:
            set_startup(login)
        save_options(path, config)
    except OSError:
        if previous:
            hotkey.bind(previous)
        else:
            hotkey.unbind()
        if login != was_enabled and starts_at_login() != was_enabled:
            set_startup(was_enabled)
        raise
