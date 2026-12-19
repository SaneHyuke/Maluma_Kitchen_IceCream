"""Material 3 Expressive theme for the PySide6 desktop UI.

The palette is a compact, high-contrast dark scheme with a mint accent
(#52DFB0). Qt paints most controls through the global stylesheet loaded from
``theme.qss``; this module exposes ``app_qss()`` plus small helpers for
buttons, cards and badges that widgets can reuse.
"""
from __future__ import annotations

from pathlib import Path
from string import Template
from typing import Optional

from PySide6.QtGui import QColor, QFont, QPalette
from PySide6.QtCore import Qt
from PySide6.QtWidgets import QApplication, QPushButton, QWidget

# ---------------------------------------------------------------------------
# Material 3 colour roles (Expressive Dark, mint accent)
# ---------------------------------------------------------------------------
PRIMARY = "#52DFB0"
ON_PRIMARY = "#003826"
PRIMARY_CONTAINER = "#163B30"
ON_PRIMARY_CONTAINER = "#B6F2DD"
SECONDARY = "#9AA3B8"
ON_SECONDARY = "#1D352C"
SECONDARY_CONTAINER = "#24313A"
ON_SECONDARY_CONTAINER = "#D3E8E0"
TERTIARY = "#52DFB0"
ON_TERTIARY = "#00344C"
TERTIARY_CONTAINER = "#163B30"
ON_TERTIARY_CONTAINER = "#B6F2DD"
ERROR = "#FFB4AB"
ON_ERROR = "#690005"
ERROR_CONTAINER = "#93000A"
ON_ERROR_CONTAINER = "#FFDAD6"
BACKGROUND = "#121517"
ON_BACKGROUND = "#E3E6E5"
SURFACE = "#121517"
ON_SURFACE = "#E3E6E5"
SURFACE_VARIANT = "#202529"
ON_SURFACE_VARIANT = "#9AA5B1"
SURFACE_CONTAINER_LOWEST = "#0D1012"
SURFACE_CONTAINER_LOW = "#181C1F"
SURFACE_CONTAINER = "#181C1F"
SURFACE_CONTAINER_HIGH = "#202529"
SURFACE_CONTAINER_HIGHEST = "#262C31"
OUTLINE = "#4A555C"
OUTLINE_VARIANT = "#2A3035"
INVERSE_SURFACE = "#E3E6E5"
INVERSE_ON_SURFACE = "#2C322E"
INVERSE_PRIMARY = "#7FEBC7"
SCRIM = "#000000"

# Semantic aliases used across the UI.
SUCCESS = "#52DFB0"
WARNING = "#FFC46B"
MUTED = ON_SURFACE_VARIANT
TEXT = ON_SURFACE
ACCENT = PRIMARY
CONSOLE_BG = "#0D1012"

# ---------------------------------------------------------------------------
# CRB Slate Dark (default): Maluma-inspired slate/cyan kitchen UI
# ---------------------------------------------------------------------------
CRB_BACKGROUND = "#0F131A"
CRB_SURFACE = "#161B24"
CRB_PANEL = "#111622"
CRB_BORDER = "#1F2635"
CRB_PRIMARY = "#22D3EE"
CRB_TEXT = "#E2E8F0"
CRB_TEXT_MUTED = "#94A3B8"
CRB_OK = "#10B981"
CRB_INF = "#64748B"
CRB_WRN = "#F59E0B"
CRB_ERR = "#EF4444"

CRB_TOKENS: dict[str, str] = {
    "background": CRB_BACKGROUND,
    "surface": "#0E121A",
    "on_background": CRB_TEXT,
    "on_surface": CRB_TEXT,
    "surface_variant": "#1B2332",
    "on_surface_variant": CRB_TEXT_MUTED,
    "surface_container_lowest": "#0B0E14",
    "surface_container_low": CRB_PANEL,
    "surface_container": CRB_SURFACE,
    "surface_container_high": "#1B2332",
    "surface_container_highest": "#252D3D",
    "outline": "#334155",
    "outline_variant": CRB_BORDER,
    "primary": CRB_PRIMARY,
    "on_primary": "#042F38",
    "primary_container": "#153B47",
    "on_primary_container": "#CFFAFE",
    "secondary": CRB_TEXT_MUTED,
    "on_secondary": "#0F172A",
    "secondary_container": "#1B2332",
    "on_secondary_container": CRB_TEXT,
    "tertiary": "#67E8F9",
    "on_tertiary": "#083344",
    "tertiary_container": "#164E63",
    "on_tertiary_container": "#CFFAFE",
    "error": CRB_ERR,
    "on_error": "#FEF2F2",
    "error_container": "#3B1717",
    "on_error_container": "#FECACA",
    "inverse_surface": "#E2E8F0",
    "inverse_on_surface": "#0F172A",
    "inverse_primary": "#0891B2",
    "scrim": "#000000",
    "console_bg": "#0B0E14",
}

# Filesystem badge colours used by the partition table.
FS_COLORS = {
    "EROFS": "#52DFB0",
    "EXT4": "#7FB4FF",
    "F2FS": "#C7A0FF",
    "IMG": "#FFC46B",
    "SQUASHFS": "#FF9E80",
    "UNKNOWN": "#9AA5B1",
    "?": "#9AA5B1",
}

# Shapes and typography.
RADIUS_CARD = 6
RADIUS_BUTTON = 5
RADIUS_INPUT = 5
RADIUS_CHIP = 10

FONT_FAMILIES = [
    "Google Sans",
    "Google Sans Flex",
    "Roboto",
    "Segoe UI",
    "Noto Sans",
    "DejaVu Sans",
]
MONO_FAMILIES = [
    "Cascadia Code",
    "JetBrains Mono",
    "Consolas",
    "Roboto Mono",
    "DejaVu Sans Mono",
]

_TOKEN_NAMES = (
    "primary on_primary primary_container on_primary_container "
    "secondary on_secondary secondary_container on_secondary_container "
    "tertiary on_tertiary tertiary_container on_tertiary_container "
    "error on_error error_container on_error_container "
    "background on_background surface on_surface surface_variant "
    "on_surface_variant surface_container_lowest surface_container_low "
    "surface_container surface_container_high surface_container_highest "
    "outline outline_variant inverse_surface inverse_on_surface "
    "inverse_primary scrim console_bg"
).split()


def palette_tokens() -> dict[str, str]:
    """Return the colour roles keyed by their M3 token name."""
    import sys

    module = sys.modules[__name__]
    return {name: getattr(module, name.upper()) for name in _TOKEN_NAMES}


# ---------------------------------------------------------------------------
# Global stylesheet
# ---------------------------------------------------------------------------
_QSS_PATH = Path(__file__).with_name("theme.qss")
_CRB_QSS_PATH = Path(__file__).with_name("theme_crb_slate.qss")
_FALLBACK_QSS = "QWidget { color: $on_surface; background: $surface; }"


def _embedded_qss(name: str) -> str:
    """QSS bundled as ``core/embedded_assets.py`` (Android builds)."""
    try:
        from core import embedded_assets
    except Exception:
        return ""
    return (getattr(embedded_assets, "QSS", {}) or {}).get(name, "")


def _read_qss(name: str, path: Path, fallback: str = "") -> str:
    try:
        text = path.read_text(encoding="utf-8")
    except OSError:
        text = _embedded_qss(name)
    return text or fallback


def _load_qss_template() -> Template:
    """Load the global stylesheet shipped next to this module."""
    return Template(_read_qss("theme.qss", _QSS_PATH, _FALLBACK_QSS))


_QSS = _load_qss_template()


def app_qss() -> str:
    """Render the Material 3 stylesheet with the Material colour tokens."""
    return _QSS.safe_substitute(palette_tokens())


def crb_qss() -> str:
    """Render the CRB Slate Dark stylesheet (default theme)."""
    template = Template(_read_qss("theme_crb_slate.qss", _CRB_QSS_PATH, _FALLBACK_QSS))
    return template.safe_substitute(CRB_TOKENS)


# ---------------------------------------------------------------------------
# Cyberpunk Neon HUD theme (alternative skin, same selectors as theme.qss)
# ---------------------------------------------------------------------------
_CYBER_QSS_PATH = Path(__file__).with_name("theme_cyber_hud.qss")

CYBER_TOKENS: dict[str, str] = {
    "surface": "#070B11",
    "on_surface": "#DCE8F5",
    "surface_container_lowest": "#05080D",
    "surface_container": "#0B131E",
    "surface_container_high": "#0E1A28",
    "primary": "#00F0FF",
    "on_primary": "#04131A",
    "inverse_surface": "#0B131E",
    "inverse_on_surface": "#DCE8F5",
    "on_surface_variant": "#6B88A6",
    "error": "#F87171",
}


def cyber_qss() -> str:
    """Load the literal Cyberpunk Neon HUD stylesheet."""
    return _read_qss("theme_cyber_hud.qss", _CYBER_QSS_PATH) or app_qss()


# ---------------------------------------------------------------------------
# Theme selection (CRB Slate Dark is the default; Material/Cyber optional)
# ---------------------------------------------------------------------------
THEME_MODES = ("crb", "material", "cyber")
THEME_LABEL_KEYS = {"crb": "theme.crb", "material": "theme.material", "cyber": "theme.cyber"}


def _ui_settings():
    from PySide6.QtCore import QSettings

    return QSettings("Maluma", "Maluma Kitchen IceCream")


def theme_mode() -> str:
    """Return the persisted skin id (``crb`` by default)."""
    try:
        settings = _ui_settings()
        mode = str(settings.value("ui/theme", "crb", type=str) or "crb")
        if mode not in THEME_MODES:
            mode = "cyber" if bool(settings.value("ui/cyber_hud", False, type=bool)) else "crb"
        return mode
    except Exception:
        return "crb"


def is_cyber_enabled() -> bool:
    """Backwards-compatible helper (True only for the Cyber HUD skin)."""
    return theme_mode() == "cyber"


def set_theme(app: QApplication, mode: str) -> None:
    """Persist the skin choice and re-apply it live."""
    mode = mode if mode in THEME_MODES else "crb"
    try:
        settings = _ui_settings()
        settings.setValue("ui/theme", mode)
        settings.setValue("ui/cyber_hud", mode == "cyber")
    except Exception:
        pass
    apply_theme(app, mode=mode)


def set_cyber_enabled(app: QApplication, enabled: bool) -> None:
    """Backwards-compatible toggle used by older settings code."""
    set_theme(app, "cyber" if enabled else "material")


def theme_label_key(mode: Optional[str] = None) -> str:
    return THEME_LABEL_KEYS.get(mode or theme_mode(), "theme.crb")


def current_tokens(mode: Optional[str] = None) -> dict[str, str]:
    """Colour tokens of the active skin (for inline/HTML styling)."""
    mode = mode or theme_mode()
    if mode == "crb":
        return CRB_TOKENS
    if mode == "cyber":
        return CYBER_TOKENS
    return palette_tokens()


def accent_color() -> str:
    return current_tokens().get("primary", CRB_PRIMARY)


# ---------------------------------------------------------------------------
# Typography
# ---------------------------------------------------------------------------
def font(size: float = 13, weight: Optional[QFont.Weight] = None, mono: bool = False) -> QFont:
    """Create an application font with graceful family fallbacks."""
    value = QFont()
    value.setFamilies(MONO_FAMILIES if mono else FONT_FAMILIES)
    value.setPointSizeF(float(size))
    if weight is not None:
        value.setWeight(weight)
    return value


# ---------------------------------------------------------------------------
# Widget helpers
# ---------------------------------------------------------------------------
def repolish(widget: QWidget) -> None:
    """Re-apply the stylesheet after changing a dynamic property."""
    style = widget.style()
    style.unpolish(widget)
    style.polish(widget)
    widget.update()


def button_variant(button: QPushButton, variant: str = "filled") -> QPushButton:
    """Set the M3 variant (filled/tonal/outlined/text/error) of a button."""
    button.setProperty("variant", variant)
    repolish(button)
    return button


def make_button(text: str, variant: str = "filled", glyph: str = "", parent: Optional[QWidget] = None) -> QPushButton:
    """Create a themed push button."""
    button = QPushButton(f"{glyph}  {text}".strip() if glyph else text, parent)
    button.setCursor(Qt.CursorShape.PointingHandCursor)
    return button_variant(button, variant)


def card_role(widget: QWidget, role: str = "Card") -> QWidget:
    """Assign one of the surface roles (Card/MetricCard/TonalSurface)."""
    widget.setObjectName(role)
    repolish(widget)
    return widget


def tonal_colors(color: str) -> tuple[str, str]:
    """Return (container, content) colours for a tonal accent."""
    mapping = {
        PRIMARY: (PRIMARY_CONTAINER, ON_PRIMARY_CONTAINER),
        SUCCESS: (PRIMARY_CONTAINER, ON_PRIMARY_CONTAINER),
        TERTIARY: (TERTIARY_CONTAINER, ON_TERTIARY_CONTAINER),
        WARNING: ("#3A2C12", WARNING),
        ERROR: (ERROR_CONTAINER, ON_ERROR_CONTAINER),
        SECONDARY: (SECONDARY_CONTAINER, ON_SECONDARY_CONTAINER),
        MUTED: (SURFACE_CONTAINER, ON_SURFACE_VARIANT),
    }
    return mapping.get(color, (SURFACE_CONTAINER_HIGH, ON_SURFACE))


def badge_style(label: QWidget, color: str = PRIMARY) -> QWidget:
    """Paint a small tonal pill on a label."""
    container, content = tonal_colors(color)
    label.setStyleSheet(
        "QLabel {"
        f"background-color: {container}; color: {content};"
        "border: 1px solid rgba(255,255,255,0.06);"
        "border-radius: 10px; padding: 2px 8px; font-size: 10px; font-weight: 700;"
        "}"
    )
    return label


def pill_style(label: QWidget, color: str = PRIMARY) -> QWidget:
    """Paint a compact status pill (10px radius) with a translucent tint."""
    container, content = tonal_colors(color)
    label.setStyleSheet(
        "QLabel {"
        f"background-color: {container}; color: {content};"
        "border: 1px solid rgba(255,255,255,0.05);"
        "border-radius: 10px; padding: 2px 9px; font-size: 10px; font-weight: 700;"
        "}"
    )
    return label


# ---------------------------------------------------------------------------
# Application theme
# ---------------------------------------------------------------------------
_SCALE_MANAGER = None  # UiScaleManager registrado pelo app (ui_qt/ui_scale.py)


def register_scale_manager(manager) -> None:
    """Registra o gerenciador de zoom/fonte; o QSS final passa por ele."""
    global _SCALE_MANAGER
    _SCALE_MANAGER = manager


def scale_manager():
    """Retorna o UiScaleManager registrado (ou None fora do app completo)."""
    return _SCALE_MANAGER
def _apply_palette(app: QApplication, tokens: dict[str, str]) -> None:
    palette = QPalette()
    palette.setColor(QPalette.ColorRole.Window, QColor(tokens["surface"]))
    palette.setColor(QPalette.ColorRole.WindowText, QColor(tokens["on_surface"]))
    palette.setColor(QPalette.ColorRole.Base, QColor(tokens["surface_container_lowest"]))
    palette.setColor(QPalette.ColorRole.AlternateBase, QColor(tokens["surface_container"]))
    palette.setColor(QPalette.ColorRole.Text, QColor(tokens["on_surface"]))
    palette.setColor(QPalette.ColorRole.Button, QColor(tokens["surface_container_high"]))
    palette.setColor(QPalette.ColorRole.ButtonText, QColor(tokens["on_surface"]))
    palette.setColor(QPalette.ColorRole.Highlight, QColor(tokens["primary"]))
    palette.setColor(QPalette.ColorRole.HighlightedText, QColor(tokens["on_primary"]))
    palette.setColor(QPalette.ColorRole.ToolTipBase, QColor(tokens["inverse_surface"]))
    palette.setColor(QPalette.ColorRole.ToolTipText, QColor(tokens["inverse_on_surface"]))
    palette.setColor(QPalette.ColorRole.PlaceholderText, QColor(tokens["on_surface_variant"]))
    palette.setColor(QPalette.ColorRole.Link, QColor(tokens["primary"]))
    palette.setColor(QPalette.ColorRole.BrightText, QColor(tokens["error"]))
    app.setPalette(palette)


def apply_theme(app: QApplication, cyber: Optional[bool] = None, mode: Optional[str] = None) -> None:
    """Apply fonts, palette and stylesheet. Idempotent.

    ``mode`` selects ``crb`` (default), ``material`` or ``cyber``. The legacy
    ``cyber`` boolean is still accepted so older callers keep working.
    """
    if mode is None:
        if cyber is True:
            mode = "cyber"
        elif cyber is False:
            mode = "material" if theme_mode() == "cyber" else theme_mode()
        else:
            mode = theme_mode()
    mode = mode if mode in THEME_MODES else "crb"

    try:
        app.setStyle("Fusion")
    except Exception:
        pass
    app.setFont(font(10))
    _apply_palette(app, current_tokens(mode))
    if mode == "cyber":
        raw_qss = cyber_qss()
    elif mode == "material":
        raw_qss = app_qss()
    else:
        raw_qss = crb_qss()
    if _SCALE_MANAGER is not None:
        _SCALE_MANAGER.set_base_stylesheet(raw_qss)
    else:
        app.setStyleSheet(raw_qss)
