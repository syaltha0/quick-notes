<p align="center">
  <img src="assets/banner-en.png" alt="Quick Notes. Press a shortcut, type, press Enter." width="100%">
</p>

<p align="center">
  <a href="https://github.com/syaltha0/quick-notes/actions/workflows/checks.yml"><img src="https://github.com/syaltha0/quick-notes/actions/workflows/checks.yml/badge.svg" alt="Checks"></a>
  <img src="https://img.shields.io/badge/Windows%20%7C%20Linux-23694f" alt="Windows and Linux">
  <a href="LICENSE"><img src="https://img.shields.io/badge/license-MIT-23694f" alt="MIT License"></a>
</p>

<p align="center"><b>English</b> · <a href="README.tr.md">Türkçe</a></p>

Quick Notes sits in the background until you press **Ctrl+Alt+N**. A small window opens. You type, press **Enter**, and it is gone. Your text is now at the end of a note you already keep.

Your notes stay plain Markdown files. Quick Notes adds to them, so you can go on using Nextcloud, Obsidian or any other editor.

> [!NOTE]
> Version 0.9 is a preview. There is no download yet, so you [run it from source](#install).

## What it does

- **Adds to the right note.** Entries go to your default note. Press **Ctrl+K** to pick another one, or type a new name to create it. **Ctrl+1** to **Ctrl+9** switch between recent notes.
- **Syncs your way.** Save to any folder that Nextcloud, Syncthing or another app syncs, or connect to the Nextcloud Notes API without a desktop client.
- **Works offline.** When Nextcloud cannot be reached, entries wait on your device and are sent in order later.
- **Forgives mistakes.** **Ctrl+Shift+Z** takes the last entry back out of the note and returns it to the window. Unsaved text survives a restart.
- **Formats as you like.** Plain text, bullets or checkboxes, with or without the time. Name your default note `Journal/{date}` to get a new note every day.
- **Speaks English and Turkish.** It follows your system language, or the one you pick.

<table>
  <tr>
    <td width="42%"><img src="assets/picker-en.png" alt="The note picker with a search box and recent notes"></td>
    <td><img src="assets/entries-en.png" alt="Entry settings with a live example of checkboxes and times"></td>
  </tr>
</table>

## Make it yours

Choose from eleven themes, six accent colors or your own color, any installed font, and the window's size, position, corners and opacity. Custom colors are adjusted when text in them would be hard to read.

<img src="assets/themes.png" alt="The note window in the Paper, Sky, Rose, Forest, Plum and High contrast themes">

## Accessible by design

- Everything works from the keyboard, with a visible focus ring.
- Names, states and status messages are exposed to screen readers.
- Text in every theme meets WCAG AA contrast. Two high-contrast themes can follow your system setting.
- The interface scales from 75 % to 250 %, and animations stop when Windows asks for less motion.
- Automated tests lay out every window on 15 display sizes, from 320×480 to 3840×2120, in both languages.

## Install

### Windows

You need [Git](https://git-scm.com/) and [uv](https://docs.astral.sh/uv/getting-started/installation/).

```sh
git clone https://github.com/syaltha0/quick-notes
cd quick-notes
uv run main.py
```

To build a folder that runs without Python, use `uv run build_windows.py` and open `dist\QuickNotes\QuickNotes.exe`.

### CachyOS and Arch Linux

```sh
sudo pacman -S --needed git pyside6 libsecret
git clone https://github.com/syaltha0/quick-notes
cd quick-notes
python install_linux.py
```

This installs for your user only. Open **Quick Notes** from the application menu. On KDE Plasma, check **System Settings → Keyboard → Shortcuts** for **Ctrl+Alt+N** and add it if it is missing. On other desktops, assign a key to `python ~/.local/share/quick-notes/main.py`.

Run `python install_linux.py --uninstall` to remove the app. Your notes and settings stay.

### Other Linux distributions

Install Python 3.11 or newer and PySide6 6.9 or newer, then follow the same steps. The Nextcloud API also needs `secret-tool` and an unlocked password vault.

## Connect to Nextcloud

If the Nextcloud desktop client already syncs your notes, choose that folder under **Settings → Notes**. Nothing else is needed.

To connect without the client:

1. Enable the **Notes** app on your Nextcloud server.
2. Create an app password under **Personal settings → Security**.
3. In Quick Notes, open **Settings → Notes → Nextcloud API** and enter the server address, your username and the app password.

Quick Notes checks the note's version before it writes. If the note changed on another device in the meantime, nothing is overwritten and your text stays in the window.

## Shortcuts

| Key | Action |
| --- | --- |
| **Ctrl+Alt+N** | Open the window from anywhere |
| **Enter** or **Ctrl+S** | Save and hide |
| **Shift+Enter** | New line. Lists continue on their own |
| **Esc** | Hide and keep the text |
| **Ctrl+K** | Choose or create a note |
| **Ctrl+1** … **Ctrl+9** | Switch to a recent note |
| **Ctrl+Shift+Z** | Undo the last save |
| **Ctrl+B**, **Ctrl+I**, **Ctrl+L** | Bold, italic, checkbox |
| **Ctrl+Plus**, **Ctrl+−**, **Ctrl+0** | Text size |
| **Ctrl+O** | Open your notes |
| **Ctrl+,** | Settings |

You can change the opening shortcut, and save with **Ctrl+Enter** if you prefer Enter for new lines.

## Command line

```sh
uv run main.py --add "Buy milk"
uv run main.py --add "Ask about the deadline" --note "Work/Meetings"
uv run main.py --settings
uv run main.py --quit
```

`--add` hands the text to the running app, or starts it in the background first.

## Privacy and security

Quick Notes has no account, telemetry or ads. It connects only to the Nextcloud server you enter, over verified HTTPS.

Your app password goes to Windows Credential Manager or your Linux password vault, never to the settings file. Settings, drafts and entries waiting for a connection are stored unencrypted in `%LOCALAPPDATA%\Quick Notes` or `~/.local/share/Quick Notes`. You can turn drafts off.

Please report security problems [privately](SECURITY.md).

## Contribute

Bug reports, ideas and translations are welcome. [CONTRIBUTING.md](CONTRIBUTING.md) explains how to set up the project and add a language.

## License

[MIT](LICENSE)
