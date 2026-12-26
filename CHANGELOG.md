# Changelog

## 0.9.0 (preview)

The app is now called Quick Notes.

### Added

- English interface. The language follows the system or your choice.
- Entries can be bullets or checkboxes, go to the beginning or end of a note, and be separated by a blank line, a divider or nothing.
- Undo the last save with Ctrl+Shift+Z.
- Entries wait on the device while Nextcloud cannot be reached.
- Daily, monthly and yearly notes with `{date}`, `{month}` and `{year}`.
- Create a note from the picker, and switch to recent notes with Ctrl+1 to Ctrl+9.
- List continuation, bold, italic and checkbox keys, and text zoom.
- Six more themes, custom accent colors, and settings for corners, opacity, height and position.
- Interface scaling from 75 % to 250 %, a light high-contrast theme and screen reader announcements.
- Commands to add text, open the settings and quit.
- Its own themed notification after a save, with an Undo button. It stays away during games and presentations.
- Animations for windows, choices, switches and theme changes. One setting turns them off.
- Keys for single notes: Alt and a letter select a note, and Ctrl+Alt with that letter opens the window on it. Assign them in the picker or in Settings.
- `--note` opens the window on a certain note.
- Paste or drop pictures. They are stored next to the note, or with it on Nextcloud, and shown as small views until you save.
- Ctrl+P shows the end of the note that gets the entry.
- Quiet Markdown colors, and a window that grows with the text.
- Update checks once a day, with a notification and one-click installation. Downloads are verified first.
- An About page with links to the source code, the license and the issue forms.
- A local log without note text, and a problem report you can copy from Settings.

### Changed

- The interface uses the Figtree typeface, and settings are arranged in groups in a larger window.
- Settings are saved as you change them, the window stays open, and one button undoes the changes. No page needs scrolling on a usual display.
- The tray menu follows the theme.
- Numbers have − and + buttons that show when they are pressed, and the Window page draws where the window will open.
- Choice lists open below their box, and the date format shows its parts instead of a sample date.
- Settings are grouped into sections that adapt to narrow displays.
- A damaged settings or draft file no longer stops the app. It is set aside and kept.
- The Windows package is about a quarter smaller.

### Fixed

- Saving to an existing note through the Nextcloud API was always refused.
- Quitting did not work when the app was started into its settings.
- Text no longer gets cut off with wider system fonts.
- Typing is no longer blocked while waiting entries are sent.
