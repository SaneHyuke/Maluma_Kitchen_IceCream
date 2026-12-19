"""Qt application entry point.

The shell lives in :mod:`ui_qt.main_window`; this module only creates the
``QApplication``, applies the theme and shows the splash/main window.
"""
from __future__ import annotations

import os
import sys
from typing import Optional

from PySide6.QtCore import QTimer
from PySide6.QtGui import QPixmap
from PySide6.QtWidgets import QApplication, QSplashScreen

from core.config import APP_NAME, ensure_app_dirs

from . import theme
from .branding import app_icon, splash_path
from .main_window import MainWindow

__all__ = ["MainWindow", "create_app", "main"]


def create_app(argv: Optional[list[str]] = None) -> QApplication:
    """Create (or reuse) the QApplication, apply the theme and build the window."""
    os.environ.setdefault("QT_ENABLE_HIGHDPI_SCALING", "1")
    ensure_app_dirs()
    app = QApplication.instance()
    if app is None:
        app = QApplication(list(argv or []))
    app.setApplicationName(APP_NAME)
    app.setApplicationDisplayName(APP_NAME)
    app.setOrganizationName("Maluma")
    icon = app_icon()
    if not icon.isNull():
        app.setWindowIcon(icon)
    from .ui_scale import UiScaleManager

    scale_manager = UiScaleManager(app, parent=app)
    theme.register_scale_manager(scale_manager)
    app.ui_scale = scale_manager  # type: ignore[attr-defined]
    theme.apply_theme(app, mode=theme.theme_mode())
    window = MainWindow()
    app.main_window = window  # type: ignore[attr-defined]
    return app


def main() -> None:
    app = create_app(sys.argv)
    window = getattr(app, "main_window", None)
    if window is not None:
        path = splash_path()
        splash = None
        if path is not None:
            pix = QPixmap(str(path))
            if not pix.isNull():
                # A splash já traz a logo com MALUMA KITCHEN ICECREAM.
                splash = QSplashScreen(pix)
                splash.show()
                app.processEvents()
        window.show()
        if splash is not None:
            QTimer.singleShot(900, splash.close)
    raise SystemExit(app.exec())
