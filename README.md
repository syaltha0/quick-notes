<p align="center">
  <img src="assets/banner.png" alt="Quick Notes. Press a shortcut, type, press Enter.">
</p>

<p align="center">
  <a href="https://github.com/syaltha0/quick-notes/actions/workflows/checks.yml"><img src="https://github.com/syaltha0/quick-notes/actions/workflows/checks.yml/badge.svg" alt="Checks"></a>
  <a href="https://github.com/syaltha0/quick-notes/releases/latest"><img src="https://img.shields.io/github/v/release/syaltha0/quick-notes?color=23694f" alt="Latest version"></a>
  <img src="https://img.shields.io/badge/platform-Windows%20%7C%20Linux-23694f" alt="Windows and Linux">
  <img src="https://img.shields.io/badge/python-3.11%2B-23694f" alt="Python 3.11 or newer">
  <img src="https://img.shields.io/badge/Nextcloud%20Notes-API%201.2%2B-23694f" alt="Nextcloud Notes API 1.2 or newer">
  <img src="https://img.shields.io/badge/languages-English%20%7C%20Türkçe-23694f" alt="English and Turkish">
  <a href="LICENSE"><img src="https://img.shields.io/badge/license-MIT-23694f" alt="MIT License"></a>
</p>

Press your shortcut, type, press **Enter**. Your text is added to a Markdown note in the folder you choose, or straight to Nextcloud Notes.

- Pick a note with **Ctrl+K**, create one with **Ctrl+N**, undo the last save with **Ctrl+Shift+Z**
- Paste screenshots with **Ctrl+V**, look at the note with **Ctrl+P**
- Give a note its own key and its own format, such as a time in one note and none in another
- Entries wait on your device while Nextcloud is offline
- Optional time, bullets, checkboxes and daily notes
- Themes, fonts, high contrast and interface scaling
- Verified updates from this page, which you can turn off

![Themes](assets/themes.png)

## Download

| System | File |
|---|---|
| **Windows 10, 11** | [Installer](https://github.com/syaltha0/quick-notes/releases/latest/download/QuickNotes-Setup.exe) or [portable](https://github.com/syaltha0/quick-notes/releases/latest/download/QuickNotes-Portable.zip) |
| **Arch, CachyOS, Manjaro** | [.pkg.tar.zst](https://github.com/syaltha0/quick-notes/releases/latest/download/quick-notes-any.pkg.tar.zst), then `sudo pacman -U <file>` |
| **Ubuntu 22.04+, Debian 12+, Mint** | [.deb](https://github.com/syaltha0/quick-notes/releases/latest/download/quick-notes_amd64.deb), then `sudo apt install ./<file>` |
| **Fedora, openSUSE** | [.rpm](https://github.com/syaltha0/quick-notes/releases/latest/download/quick-notes.x86_64.rpm), then `sudo dnf install ./<file>` |
| **Other Linux** | [AppImage](https://github.com/syaltha0/quick-notes/releases/latest/download/QuickNotes-x86_64.AppImage), then make it executable and open it |

The files are not signed, so Windows may show a warning on the first start. Choose **More info → Run anyway**, or compare the file with [SHA256SUMS.txt](https://github.com/syaltha0/quick-notes/releases/latest/download/SHA256SUMS.txt) first.

On Linux, KDE Plasma picks up the shortcut from the installed package. On other desktops and with the AppImage, add one in the system settings. **Settings → Shortcuts** shows the command for it.

<details>
<summary>Run from source</summary>

```sh
git clone https://github.com/syaltha0/quick-notes
cd quick-notes
uv run main.py
```

Needs [uv](https://docs.astral.sh/uv/). [QuickNotes-Linux.tar.gz](https://github.com/syaltha0/quick-notes/releases/latest/download/QuickNotes-Linux.tar.gz) installs for one user with the distribution's PySide6: `python install_linux.py`.

</details>

## Nextcloud

If the desktop client syncs your notes, choose that folder in **Settings → Notes**. Otherwise choose **Nextcloud API** there and sign in with an app password, which stays in your system's password vault.

## License

[MIT](LICENSE). The bundled [Figtree](https://github.com/erikdkennedy/figtree) typeface is under the [SIL Open Font License](quicknotes/fonts/OFL.txt).
