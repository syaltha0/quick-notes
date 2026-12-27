"""Save pictures of every window for a visual check: uv run python tools/screens.py OUT [WxH ...]"""

import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from PySide6.QtCore import QRect, Qt
from PySide6.QtWidgets import QApplication

from quicknotes.core import i18n
from quicknotes.core.options import Options
from quicknotes.ui.note_dialog import NoteDialog
from quicknotes.ui.picker import NotePicker
from quicknotes.ui.settings import Settings
from quicknotes.ui.setup import dress
from quicknotes.ui.window import NoteWindow


def main(out: Path, sizes: list[str]) -> None:
    app = QApplication(sys.argv[:1])
    dress(app)
    with tempfile.TemporaryDirectory() as folder:
        notes = Path(folder) / "Notes"
        for name in ("Alışveriş", "Fikirler", "Kitap/Okunacaklar", "Seyahat", "Yapılacaklar"):
            (notes / name).parent.mkdir(parents=True, exist_ok=True)
            (notes / f"{name}.md").touch()
        for language, theme in (("tr", "laurel"), ("en", "night")):
            i18n.set_language(language)
            config = Options(
                str(notes),
                animate=False,
                theme=theme,
                default_note=i18n._("Quick Notes") + ".md",
                note_formats={"Fikirler.md": {"stamp": "datetime", "entry": "bullet"}},
            )
            for size in sizes:
                area = QRect(0, 0, *map(int, size.split("x")))
                place = out / f"{language}-{size}"
                place.mkdir(parents=True, exist_ok=True)

                def shot(window, name, area=area, place=place):
                    window.setAttribute(Qt.WidgetAttribute.WA_DontShowOnScreen)
                    window.show()
                    window.fit(area)
                    for _round in range(4):
                        app.processEvents()
                    window.grab().save(str(place / f"{name}.png"))

                window = NoteWindow(config, Path(folder))
                shot(window, "note")
                picker = NotePicker(window, config, window.target, ["Fikirler.md"])
                shot(picker, "picker")
                new = NoteDialog(picker, config, "", taken=[])
                shot(new, "note-new")
                own = NoteDialog(picker, config, "Fikirler.md")
                shot(own, "note-settings")
                dialog = Settings(window, config, window.apply_options)
                for section in range(dialog.pages.count()):
                    dialog.show_section(section)
                    shot(dialog, f"settings-{section}")
                for used in (dialog, own, new, picker, window):
                    used.hide()
                    used.deleteLater()
                app.processEvents()


if __name__ == "__main__":
    main(Path(sys.argv[1]), sys.argv[2:] or ["1920x1080"])
