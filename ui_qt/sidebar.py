"""Maluma/CRB-style navigation sidebar for the Qt shell.

Desktop: labeled sidebar (icon + text + optional badge). Mobile/compact:
icon-only 56px rail. Keeps the same public API used by MainWindow.
"""
from __future__ import annotations

from typing import Dict, List, Tuple

from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import (
    QApplication,
    QButtonGroup,
    QFrame,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QSizePolicy,
    QVBoxLayout,
    QWidget,
)

from core.config import VERSION

from . import theme

BASE_RAIL_W = 56
BASE_EXPANDED_W = 224
BASE_BUTTON = 40


class RailButton(QPushButton):
    """Navigation button supporting icon-only and icon+label modes."""

    def __init__(self, glyph: str, label: str, parent: QWidget | None = None):
        super().__init__(parent)
        self.setObjectName("RailItem")
        self.setCheckable(True)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self._glyph = glyph
        self._label = label
        self._compact = True
        self._base = BASE_BUTTON
        self._build()
        self._apply_mode()

    def _build(self) -> None:
        layout = QHBoxLayout(self)
        layout.setContentsMargins(10, 0, 10, 0)
        layout.setSpacing(10)
        self.icon_label = QLabel(self._glyph)
        self.icon_label.setObjectName("RailIcon")
        self.icon_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.icon_label.setFixedWidth(20)
        self.text_label = QLabel(self._label)
        self.text_label.setObjectName("RailLabel")
        self.text_label.setAlignment(Qt.AlignmentFlag.AlignVCenter | Qt.AlignmentFlag.AlignLeft)
        self.text_label.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Preferred)
        layout.addWidget(self.icon_label, 0)
        layout.addWidget(self.text_label, 1)

    def set_label(self, label: str) -> None:
        self._label = label
        self.text_label.setText(label)
        self.setToolTip(label)

    def set_compact(self, compact: bool) -> None:
        self._compact = compact
        self._apply_mode()

    def _apply_mode(self) -> None:
        self.text_label.setVisible(not self._compact)
        self.setToolTip(self._label if self._compact else "")
        if self._compact:
            self.setFixedSize(self._base, self._base)
        else:
            self.setMinimumHeight(36)
            self.setMaximumHeight(36)
            self.setMinimumWidth(0)
            self.setMaximumWidth(16777215)
            self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)

    def apply_scale(self, factor: float) -> None:
        self._base = max(30, round(BASE_BUTTON * factor))
        if self._compact:
            self.setFixedSize(self._base, self._base)


class NavigationRail(QFrame):
    """Sidebar navigation (Maluma-inspired)."""

    changed = Signal(str)

    DESTINATIONS: List[Tuple[str, str, str, str]] = [
        ("home", "▤", "nav.workspace", "Workspace"),
        ("partitions", "▦", "nav.partitions", "Partições"),
        ("build", "▣", "nav.build", "Build / Super"),
        ("boot", "◈", "nav.boot", "Boot / AVB"),
        ("device_tree", "⌬", "nav.device_tree", "Device / Vendor Tree"),
        ("debloater", "✂", "nav.debloater", "Debloater / Plugins"),
    ]

    def __init__(self, state, parent: QWidget | None = None):
        super().__init__(parent)
        self.state = state
        self.setObjectName("NavRail")
        self._compact = False
        self._buttons: Dict[str, RailButton] = {}
        self._group = QButtonGroup(self)
        self._group.setExclusive(True)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(8, 10, 8, 10)
        layout.setSpacing(6)
        self._layout = layout

        # Header (visible in expanded mode)
        self.header_row = QWidget()
        header_layout = QHBoxLayout(self.header_row)
        header_layout.setContentsMargins(6, 2, 6, 6)
        header_layout.setSpacing(6)
        self.header_label = QLabel("MODULES")
        self.header_label.setObjectName("Muted")
        self.header_label.setStyleSheet("font-size: 10px; font-weight: 700; letter-spacing: 1px;")
        self.header_badge = QLabel("CRB v4")
        self.header_badge.setObjectName("Hint")
        self.header_badge.setStyleSheet("font-size: 9px; font-weight: 700; color: #22D3EE;")
        header_layout.addWidget(self.header_label)
        header_layout.addStretch(1)
        header_layout.addWidget(self.header_badge)
        layout.addWidget(self.header_row)

        self._nav_container = QWidget()
        self._nav_layout = QVBoxLayout(self._nav_container)
        self._nav_layout.setContentsMargins(0, 0, 0, 0)
        self._nav_layout.setSpacing(4)
        layout.addWidget(self._nav_container)

        for key, glyph, label_key, fallback in self.DESTINATIONS:
            button = self._make_button(key, glyph, label_key, fallback)
            self._nav_layout.addWidget(button)

        layout.addStretch(1)

        # Bottom info card (expanded mode)
        self.info_card = QFrame()
        self.info_card.setObjectName("Card")
        info_layout = QVBoxLayout(self.info_card)
        info_layout.setContentsMargins(8, 8, 8, 8)
        info_layout.setSpacing(4)
        self.info_project = QLabel("")
        self.info_project.setObjectName("Muted")
        self.info_project.setWordWrap(True)
        self.info_project.setStyleSheet("font-size: 10px;")
        self.info_codename = QLabel("")
        self.info_codename.setStyleSheet("font-size: 10px; color: #67E8F9; font-weight: 700;")
        self.info_platform = QLabel("")
        self.info_platform.setObjectName("Hint")
        self.info_platform.setStyleSheet("font-size: 9px;")
        info_layout.addWidget(self.info_project)
        info_layout.addWidget(self.info_codename)
        info_layout.addWidget(self.info_platform)
        layout.addWidget(self.info_card)

        settings = self._make_button("settings", "⚙", "nav.settings", "Configurações")
        self._nav_layout.addWidget(settings)

        self.version_label = QLabel(f"v{VERSION}")
        self.version_label.setObjectName("RailVersion")
        self.version_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        layout.addWidget(self.version_label, 0, Qt.AlignmentFlag.AlignHCenter)

        self.select("home")
        self.set_compact(False)

        try:
            self.state.project_changed.connect(self._refresh_info)
            self.state.locale_changed.connect(lambda _l: self.retranslate())
        except Exception:
            pass
        self._refresh_info()

        scale_mgr = getattr(QApplication.instance(), "ui_scale", None)
        if scale_mgr is not None:
            scale_mgr.scale_changed.connect(lambda zoom, *_a: self.apply_scale(zoom / 100.0))
            self.apply_scale(scale_mgr.zoom_percent / 100.0)

    def apply_scale(self, factor: float) -> None:
        if self._compact:
            self.setFixedWidth(max(44, round(BASE_RAIL_W * factor)))
        else:
            self.setFixedWidth(max(170, round(BASE_EXPANDED_W * factor)))
        for button in self._buttons.values():
            button.apply_scale(factor)

    def _make_button(self, key: str, glyph: str, label_key: str, fallback: str) -> RailButton:
        label = self.state.t(label_key)
        if label == label_key:
            label = fallback
        button = RailButton(glyph, label)
        button.setProperty("labelKey", label_key)
        button.setProperty("fallback", fallback)
        button.clicked.connect(lambda _=False, k=key: self._on_click(k))
        self._group.addButton(button)
        self._buttons[key] = button
        return button

    def _refresh_info(self, *_args) -> None:
        try:
            project = self.state.current_project
            if project:
                self.info_project.setText(f"{self.state.t('header.project')}: {project.name}")
            else:
                self.info_project.setText(self.state.t('dashboard.no_projects_short'))
            codename = ""
            if project:
                # try to read from inspection cache if present on window later; keep simple
                codename = project.name
            self.info_codename.setText(codename)
            from core.config import get_platform_key
            self.info_platform.setText(get_platform_key())
        except Exception:
            pass

    # ---------------- events ----------------
    def _on_click(self, key: str) -> None:
        self.select(key)
        self.changed.emit(key)

    def select(self, key: str) -> None:
        button = self._buttons.get(key)
        if button is not None and not button.isChecked():
            button.setChecked(True)
        for name, btn in self._buttons.items():
            btn.icon_label.setProperty("active", name == key)
            btn.text_label.setProperty("active", name == key)
            btn.style().unpolish(btn.icon_label)
            btn.style().polish(btn.icon_label)
            btn.style().unpolish(btn.text_label)
            btn.style().polish(btn.text_label)

    # ---------------- compatibility ----------------
    def set_compact(self, compact: bool) -> None:
        self._compact = bool(compact)
        for button in self._buttons.values():
            button.set_compact(self._compact)
        self.header_row.setVisible(not self._compact)
        self.info_card.setVisible(not self._compact)
        if self._compact:
            self.setFixedWidth(BASE_RAIL_W)
            self._layout.setContentsMargins(8, 10, 8, 10)
            self._nav_layout.setSpacing(6)
        else:
            self.setFixedWidth(BASE_EXPANDED_W)
            self._layout.setContentsMargins(10, 10, 10, 10)
            self._nav_layout.setSpacing(4)
        self.apply_scale(1.0)

    def is_compact(self) -> bool:
        return self._compact

    def retranslate(self) -> None:
        for name, button in self._buttons.items():
            key = str(button.property("labelKey"))
            fallback = str(button.property("fallback"))
            label = self.state.t(key)
            if label == key:
                label = fallback
            button.set_label(label)
        self.version_label.setText(f"v{VERSION}")
        self._refresh_info()


# Backwards-compatible alias for code importing the old name.
Sidebar = NavigationRail
