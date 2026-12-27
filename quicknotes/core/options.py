"""The user's preferences. They never live in the synchronized folder."""

import json
from dataclasses import asdict, dataclass, field, fields, replace
from datetime import datetime
from pathlib import Path

from .files import atomic_write
from .i18n import N_, _
from .keys import valid_keys
from .names import expand_name, note_name

# Settings store language-neutral identifiers. The labels are translated when shown.
CHOICES: dict[str, dict[str, str]] = {
    "language": {"system": N_("System"), "tr": "Türkçe", "en": "English"},
    "position": {
        "center": N_("Center"),
        "top": N_("Top"),
        "corner": N_("Bottom right"),
        "cursor": N_("Near the pointer"),
        "last": N_("Where I left it"),
    },
    "stamp": {"off": N_("Off"), "time": N_("Time"), "datetime": N_("Date and time")},
    "stamp_place": {"above": N_("Own line"), "inline": N_("Same line")},
    "date_format": {
        "dmy": N_("Day.Month.Year"),
        "ymd": N_("Year-Month-Day"),
        "mdy": N_("Month/Day/Year"),
    },
    "entry": {"plain": N_("Plain"), "bullet": N_("Bullet"), "task": N_("Checkbox")},
    "gap": {"blank": N_("Blank line"), "none": N_("None"), "rule": N_("Divider")},
    "insert": {"end": N_("End"), "start": N_("Beginning")},
}
DATE_PATTERNS = {"dmy": "%d.%m.%Y", "ymd": "%Y-%m-%d", "mdy": "%m/%d/%Y"}
# How an entry looks and where it goes. A single note can have its own values for these.
FORMAT = ("entry", "gap", "insert", "stamp", "stamp_place", "date_format", "clock12")
RANGES = {
    "size": (10, 40),
    "width": (360, 1200),
    "lines": (2, 16),
    "corners": (0, 28),
    "opacity": (60, 100),
    "scale": (75, 250),
}


@dataclass(frozen=True)
class Options:
    folder: str
    language: str = "system"
    hotkey: str = "Ctrl+Alt+N"
    theme: str = "laurel"
    accent: str = "auto"
    family: str = ""
    size: int = 14
    width: int = 580
    lines: int = 4
    position: str = "center"
    corners: int = 20
    opacity: int = 100
    scale: int = 100
    animate: bool = True
    hints: bool = True
    enter: bool = True
    drafts: bool = True
    updates: bool = True
    on_top: bool = True
    hide_on_blur: bool = False
    notify: bool = False
    default_note: str = "Quick Notes.md"
    stamp: str = "off"
    stamp_place: str = "above"
    date_format: str = "dmy"
    clock12: bool = False
    entry: str = "plain"
    gap: str = "blank"
    insert: str = "end"
    remote: bool = False
    server: str = ""
    username: str = ""
    note_keys: dict[str, str] = field(default_factory=dict)
    note_keys_everywhere: bool = True
    note_formats: dict[str, dict] = field(default_factory=dict)


def default_folder() -> Path:
    cloud = Path.home() / "Nextcloud"
    if cloud.is_dir():
        for name in ("Notlar", "Notes"):
            if (cloud / name).is_dir():
                return cloud / name
        return cloud / "Notes"
    return Path.home() / "Quick Notes"


def default_options() -> Options:
    return Options(str(default_folder()), default_note=_("Quick Notes") + ".md")


def format_key(config: Options, name: str, now: datetime) -> str:
    """The name that holds a note's own format. Today's daily note belongs to its pattern."""
    if name in config.note_formats:
        return name
    patterns = (key for key in config.note_formats if expand_name(key, now) == name)
    return next(patterns, name)


def for_note(config: Options, name: str, now: datetime) -> Options:
    """The settings with the note's own format in place of the general one."""
    return replace(config, **config.note_formats.get(format_key(config, name, now), {}))


def usable(name: str, value: object, default: object) -> bool:
    if type(value) is not type(default):
        return False
    if name in CHOICES and value not in CHOICES[name]:
        return False
    return name not in RANGES or RANGES[name][0] <= value <= RANGES[name][1]  # ty: ignore


def valid_formats(values: dict, defaults: Options, *, remote: bool) -> dict[str, dict]:
    """Drop entries that a damaged or edited settings file may contain."""
    found = {}
    for name, own in values.items():
        if not isinstance(own, dict):
            continue
        own = {k: own[k] for k in FORMAT if k in own and usable(k, own[k], getattr(defaults, k))}
        try:
            if own:
                found[note_name(name, remote=remote)] = own
        except ValueError:
            continue
    return found


def load_options(path: Path) -> Options:
    """Keep every valid preference. One bad value must not cost the user the others."""
    defaults = default_options()
    if not path.exists():
        return defaults
    values = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(values, dict):
        raise ValueError("settings.json is not an object")
    valid = {}
    for option in fields(defaults):
        name, value = option.name, values.get(option.name)
        if usable(name, value, getattr(defaults, name)):
            valid[name] = value
    config = Options(**(asdict(defaults) | valid))
    config = replace(
        config,
        note_keys=valid_keys(config.note_keys, remote=config.remote),
        note_formats=valid_formats(config.note_formats, defaults, remote=config.remote),
    )
    if not Path(config.folder).is_absolute():
        config = replace(config, folder=defaults.folder)
    try:
        note_name(config.default_note, remote=config.remote)
    except ValueError:
        config = replace(config, default_note=defaults.default_note)
    return config


def save_options(path: Path, config: Options) -> None:
    atomic_write(path, json.dumps(asdict(config), ensure_ascii=False, indent=2))
