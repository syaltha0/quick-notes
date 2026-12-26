"""Single keys that stand for a note, such as İ for "İş/Toplantı"."""

from .names import note_name


def key_char(text: str) -> str:
    """One letter or digit in the form it is stored, or nothing when it cannot be a key."""
    text = text.strip()
    if text == "İ":  # Its lowercase form is two characters long in Unicode.
        return "i"
    return text.lower() if len(text) == 1 and text.isalnum() else ""


def shown(char: str, language: str) -> str:
    """The key as it is printed on the keyboard of that language."""
    if language == "tr":
        return {"i": "İ", "ı": "I"}.get(char, char.upper())
    return char.upper() if char != "ı" else "ı"


def valid_keys(values: dict, *, remote: bool) -> dict[str, str]:
    """Drop entries that a damaged or edited settings file may contain."""
    found = {}
    for char, name in values.items():
        if not isinstance(name, str) or not char or key_char(char) != char:
            continue
        try:
            found[char] = note_name(name, remote=remote)
        except ValueError:
            continue
    return found
