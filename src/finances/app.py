from __future__ import annotations

import sys

from PySide6.QtWidgets import QApplication

from finances.ui.main_window import MainWindow
from finances.ui.styles import APP_STYLESHEET


def main() -> int:
    app = QApplication(sys.argv)
    app.setApplicationName("Analizador Financiero Familiar")
    app.setStyleSheet(APP_STYLESHEET)

    window = MainWindow()
    window.show()
    return app.exec()


if __name__ == "__main__":
    raise SystemExit(main())
