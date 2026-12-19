"""App branding helpers: icon and splash lookup with a painted fallback.

The PNG assets live in ``assets/icons`` (and the splash in ``assets/``) on
desktop. On Android the whole project is bundled by buildozer, which only
keeps ``py,png,jpg,kv,atlas,qml,js`` — ``.png`` survives, but the shipped
filename must match exactly. If a file is missing we paint a simple MKI
mark so the UI never shows a blank logo.
"""
from __future__ import annotations

from pathlib import Path
from typing import Iterable, Optional

from PySide6.QtCore import QRectF, Qt
from PySide6.QtGui import QColor, QFont, QIcon, QPainter, QPixmap

from core.config import ASSETS_DIR

# Sized icons (icon only) plus the 1024 master (icon + full name).
_ICON_SIZES = (
    (32, "maluma-kitchen-icecream-32.png"),
    (48, "maluma-kitchen-icecream-48.png"),
    (64, "maluma-kitchen-icecream-64.png"),
    (128, "maluma-kitchen-icecream-128.png"),
    (1024, "maluma-kitchen-icecream.png"),
)
_ICON_NAMES = tuple(name for _size, name in _ICON_SIZES)
_SPLASH_NAMES = ("maluma-kitchen-icecream-splash-preview.png",)

BRAND_COLOR = "#52DFB0"
BRAND_FG = "#06251C"


def _existing(base: Path, names: Iterable[str]) -> Optional[Path]:
    for name in names:
        candidate = base / name
        if candidate.is_file():
            return candidate
    return None


def app_icon_path() -> Optional[Path]:
    return _existing(ASSETS_DIR / "icons", _ICON_NAMES)


def _best_icon_path(size: int) -> Optional[Path]:
    """Pick the smallest icon at least ``size`` px, else the largest available.

    Avoids upscaling the 32px icon for a 56px logo (blurry); the master
    (with the full name) is only used when nothing icon-only is big enough,
    so small UI marks stay crisp and legible.
    """
    icons_dir = ASSETS_DIR / "icons"
    available = [(s, icons_dir / n) for s, n in _ICON_SIZES if (icons_dir / n).is_file()]
    if not available:
        return None
    icon_only = [(s, p_) for s, p_ in available if s < 1024]
    pool = icon_only or available
    for s, p_ in pool:
        if s >= size:
            return p_
    return max(pool, key=lambda item: item[0])[1]


def splash_path() -> Optional[Path]:
    return _existing(ASSETS_DIR, _SPLASH_NAMES)


def _fallback_pixmap(size: int) -> QPixmap:
    size = max(8, int(size))
    pixmap = QPixmap(size, size)
    pixmap.fill(Qt.GlobalColor.transparent)
    painter = QPainter(pixmap)
    painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
    painter.setPen(Qt.PenStyle.NoPen)
    painter.setBrush(QColor(BRAND_COLOR))
    radius = size * 0.22
    painter.drawRoundedRect(QRectF(0, 0, size, size), radius, radius)
    painter.setPen(QColor(BRAND_FG))
    font = QFont()
    font.setBold(True)
    font.setPixelSize(max(6, int(size * 0.46)))
    painter.setFont(font)
    painter.drawText(pixmap.rect(), Qt.AlignmentFlag.AlignCenter, "MKI")
    painter.end()
    return pixmap


def app_pixmap(size: int = 32) -> QPixmap:
    """Return the app mark scaled to ``size`` (painted fallback if missing)."""
    path = _best_icon_path(max(1, int(size)))
    if path is not None:
        pixmap = QPixmap(str(path))
        if not pixmap.isNull():
            return pixmap.scaled(
                size,
                size,
                Qt.AspectRatioMode.KeepAspectRatio,
                Qt.TransformationMode.SmoothTransformation,
            )
    return _fallback_pixmap(size)


def app_icon() -> QIcon:
    """Return a QIcon for the window/launcher (painted fallback if missing)."""
    icon = QIcon()
    icons_dir = ASSETS_DIR / "icons"
    for size, name in _ICON_SIZES:
        candidate = icons_dir / name
        if candidate.is_file():
            icon.addFile(str(candidate))
    if not icon.isNull():
        return icon
    return QIcon(_fallback_pixmap(256))
