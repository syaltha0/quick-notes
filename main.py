"""Quick Notes entry point. A second launch talks to the resident process."""

import sys
from pathlib import Path

from PySide6.QtCore import QCoreApplication, QStandardPaths

from quicknotes.core import i18n, packaged
from quicknotes.system.instance import claim, message, parse, send


def main(argv: list[str]) -> int:
    packaged.settle_environment()
    args = parse(argv[1:])
    if args.finish_update:
        from quicknotes.core.updates import finish

        finish(Path(args.finish_update))
        return 0
    command = message(args)
    i18n.set_language("system")
    QCoreApplication.setApplicationName("Quick Notes")
    data = packaged.portable_data() or Path(
        QStandardPaths.writableLocation(QStandardPaths.StandardLocation.AppLocalDataLocation)
    )
    try:
        data.mkdir(parents=True, exist_ok=True, mode=0o700)
        lock = claim(data)
        if lock is None:
            if command:
                send(data, command)
            return 0
        if args.quit:
            return 0
    except OSError as error:
        # Loaded late on purpose: only a failure needs a window here.
        from PySide6.QtWidgets import QApplication, QMessageBox

        app = QApplication(argv[:1])
        QMessageBox.critical(None, "Quick Notes", f"{error}\n\n{data}")
        del app
        return 1

    from quicknotes.app import run
    from quicknotes.core import log

    log.start(data)
    code, follow_up = run(argv, data, command)
    log.stop()
    lock.unlock()
    if follow_up:
        follow_up()
    return code


if __name__ == "__main__":
    sys.exit(main(sys.argv))
