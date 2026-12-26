# Contributing

Open an issue before a large change, so we can agree on the direction first.

## Set up

Install [uv](https://docs.astral.sh/uv/), then run:

```sh
uv sync
uv run main.py
```

Run the checks before you open a pull request:

```sh
uv run ruff check .
uv run ruff format --check .
uv run ty check
uv run pytest
```

The tests use temporary folders and fake servers. They never touch your notes. `tests/test_screens.py` lays out every window on many display sizes, so run it after any change to the interface.

If the interface looks different, refresh the pictures on Windows with `uv run python tools/artwork.py`.

## Where things are

- `quicknotes/core` holds everything without a window: notes, options, Nextcloud, updates and translations.
- `quicknotes/system` talks to the operating system: shortcuts, startup and the single running copy.
- `quicknotes/ui` draws the windows. Each settings page has its own class in `ui/settings`.
- `tests/live` runs only in CI, against a real desktop session and a real Nextcloud server.

`core` never imports from `ui`.

## Add a language

1. Copy `quicknotes/core/turkish.py` and translate its values. Keep `{placeholders}` as they are.
2. Add the language code to `LANGUAGES` and the lookup in `_`, both in `quicknotes/core/i18n.py`.
3. Add the language to `CHOICES["language"]` in `quicknotes/core/options.py`.
4. Extend `tests/test_i18n.py` and add the code to the languages in `tests/test_screens.py`.

Translate the meaning, not the words. Labels should be short enough for a 320-pixel display.
