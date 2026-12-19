# SPDX-License-Identifier: GPL-3.0-or-later
"""Qt application entry: logging, core bootstrap, i18n, main window."""

from __future__ import annotations

import logging
import logging.handlers
import sys
import traceback

from bcsfe_studio import paths
from bcsfe_studio.service.redact import RedactFilter


def setup_logging() -> None:
    handler = logging.handlers.RotatingFileHandler(
        paths.logs_dir() / "studio.log", maxBytes=1_000_000, backupCount=3, encoding="utf-8")
    handler.setFormatter(logging.Formatter("%(asctime)s %(levelname)s %(name)s: %(message)s"))
    handler.addFilter(RedactFilter())
    root = logging.getLogger()
    root.setLevel(logging.INFO)
    root.addHandler(handler)


def main(argv: list[str] | None = None) -> int:
    argv = list(sys.argv[1:] if argv is None else argv)
    if "--selftest" in argv:
        from bcsfe_studio import selftest
        return selftest.run()

    setup_logging()
    from PySide6.QtCore import Qt
    from PySide6.QtWidgets import QApplication, QMessageBox

    from bcsfe_studio import i18n
    from bcsfe_studio.gui.main_window import MainWindow
    from bcsfe_studio.service import bootstrap
    from bcsfe_studio.settings import Settings

    # fractional Windows scaling (125%/150%) must not be rounded to 100%/200%: blurry or oversized UI
    QApplication.setHighDpiScaleFactorRoundingPolicy(
        Qt.HighDpiScaleFactorRoundingPolicy.PassThrough)
    app = QApplication([sys.argv[0], *argv])
    settings = Settings()
    i18n.set_language(settings.get("language"))

    def excepthook(et, ev, tb):  # last-resort handler: log + tell the user
        logging.getLogger("studio").error("unhandled: %s", "".join(traceback.format_exception(et, ev, tb)))
        QMessageBox.critical(None, "BCSFE Studio", f"{ev}\n\n(log: {paths.logs_dir()})")

    sys.excepthook = excepthook
    bootstrap.init_core()
    win = MainWindow(settings)
    win.show()
    win.check_recovery()
    return app.exec()
