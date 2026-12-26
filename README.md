<p align="center">
  <img src="assets/banner.png" alt="Quick Notes. Press a shortcut, type, press Enter.">
</p>

<p align="center">
  <a href="https://github.com/syaltha0/quick-notes/actions/workflows/checks.yml"><img src="https://github.com/syaltha0/quick-notes/actions/workflows/checks.yml/badge.svg" alt="Checks"></a>
  <img src="https://img.shields.io/badge/version-0.9%20preview-23694f" alt="Version 0.9 preview">
  <img src="https://img.shields.io/badge/platform-Windows%20%7C%20Linux-23694f" alt="Windows and Linux">
  <img src="https://img.shields.io/badge/python-3.11%2B-23694f" alt="Python 3.11 or newer">
  <img src="https://img.shields.io/badge/Nextcloud%20Notes-API%201.2%2B-23694f" alt="Nextcloud Notes API 1.2 or newer">
  <img src="https://img.shields.io/badge/languages-English%20%7C%20Türkçe-23694f" alt="English and Turkish">
  <a href="LICENSE"><img src="https://img.shields.io/badge/license-MIT-23694f" alt="MIT License"></a>
</p>

Press **Ctrl+Alt+N**, type, press **Enter**. Your text is added to a Markdown note in the folder you choose, or straight to Nextcloud Notes.

- Pick or create a note with **Ctrl+K**, undo the last save with **Ctrl+Shift+Z**
- Paste screenshots with **Ctrl+V**, look at the note with **Ctrl+P**
- Give a note its own key, such as **Alt+W** for work
- Entries wait on your device while Nextcloud is offline
- Optional time, bullets, checkboxes and daily notes
- Themes, fonts, high contrast and interface scaling
- Verified updates from this page, which you can turn off

![Themes](assets/themes.png)

## Install

**Windows** (needs [uv](https://docs.astral.sh/uv/))

```sh
git clone https://github.com/syaltha0/quick-notes
cd quick-notes
uv run main.py
```

**Arch Linux, CachyOS**

```sh
sudo pacman -S --needed git pyside6 libsecret
git clone https://github.com/syaltha0/quick-notes
cd quick-notes
python install_linux.py
```

On Linux, assign the shortcut in your desktop's settings if **Ctrl+Alt+N** does not work.

## Nextcloud

If the desktop client syncs your notes, choose that folder in **Settings → Notes**. Otherwise choose **Nextcloud API** there and sign in with an app password, which stays in your system's password vault.

## License

[MIT](LICENSE). The bundled [Figtree](https://github.com/erikdkennedy/figtree) typeface is under the [SIL Open Font License](quicknotes/fonts/OFL.txt).
