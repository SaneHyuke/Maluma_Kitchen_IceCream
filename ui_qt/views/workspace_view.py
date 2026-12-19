"""CRB-style Workspace page: summary metrics, Device and Kernel cards.

The page mirrors the CRB Android Kitchen 4.0.0 workspace: a first row with
three summary cards (Projects, Partitions, Binaries / Environment) followed by
two expandable cards with real metadata read from the active project by
:mod:`core.rom_inspector`.
"""
from __future__ import annotations

import logging
from pathlib import Path
from typing import Optional

from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import (
    QFrame,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QScrollArea,
    QSizePolicy,
    QVBoxLayout,
    QWidget,
)

from core.config import APP_NAME, VERSION
from core.rom_inspector import RomInspection, inspect_project

from .. import theme
from ..branding import app_pixmap
from ..crb_widgets import CollapsibleSection, KeyValueGrid, MetricCard
from .base_view import BaseView


def _tr(state, key: str, fallback: str) -> str:
    value = state.t(key)
    return fallback if value == key else value


class WorkspaceView(BaseView):
    """Workspace dashboard with device/kernel inspection."""

    view_key = "workspace"
    inspection_ready = Signal(object)

    def __init__(self, state, parent: Optional[QWidget] = None):
        super().__init__(state, parent)
        self.inspection: Optional[RomInspection] = None
        self._generation = 0
        self._env_ready = False
        self._build()
        self.state.projects_changed.connect(self.refresh)
        self.state.project_changed.connect(self.refresh)
        self.state.binaries_changed.connect(self._refresh_env_metric)
        self.refresh()

    # ---------------- construction ----------------
    def _build(self) -> None:
        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        outer.setSpacing(0)

        scroll = QScrollArea()
        scroll.setObjectName("CrbWorkspace")
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QFrame.Shape.NoFrame)
        outer.addWidget(scroll)

        body = QWidget()
        body.setObjectName("CrbWorkspaceBody")
        scroll.setWidget(body)

        root = QVBoxLayout(body)
        root.setContentsMargins(16, 14, 16, 14)
        root.setSpacing(10)

        # Brand header (logo + nome) na tela de início.
        brand = QHBoxLayout()
        brand.setSpacing(12)
        self.home_logo = QLabel()
        self.home_logo.setObjectName("HomeLogo")
        self.home_logo.setFixedSize(56, 56)
        self.home_logo.setPixmap(app_pixmap(56))
        self.home_logo.setAlignment(Qt.AlignmentFlag.AlignCenter)
        brand.addWidget(self.home_logo, 0, Qt.AlignmentFlag.AlignVCenter)

        brand_col = QVBoxLayout()
        brand_col.setSpacing(2)
        self.brand_title = QLabel(APP_NAME)
        self.brand_title.setObjectName("CrbPageTitle")
        brand_col.addWidget(self.brand_title)
        self.brand_version = QLabel(f"v{VERSION}")
        self.brand_version.setObjectName("CrbPageSubtitle")
        brand_col.addWidget(self.brand_version)
        brand.addLayout(brand_col, 1)
        root.addLayout(brand)

        heading = QHBoxLayout()
        heading.setSpacing(8)
        column = QVBoxLayout()
        column.setSpacing(1)
        self.title = QLabel("Workspace")
        self.title.setObjectName("CrbSectionTitle")
        column.addWidget(self.title)
        self.subtitle = QLabel(
            "Projeto ativo, partições e ambiente · metadados lidos do firmware"
        )
        self.subtitle.setObjectName("CrbPageSubtitle")
        column.addWidget(self.subtitle)
        heading.addLayout(column, 1)

        self.refresh_button = QPushButton("↻  Atualizar")
        self.refresh_button.setObjectName("CrbSectionToggle")
        self.refresh_button.setToolTip("Reinspecionar o projeto ativo")
        self.refresh_button.clicked.connect(self.refresh_inspection)
        heading.addWidget(self.refresh_button, 0, Qt.AlignmentFlag.AlignVCenter)
        root.addLayout(heading)

        metrics = QHBoxLayout()
        metrics.setSpacing(10)
        self.projects_card = MetricCard(
            "Projects", "—", "Nenhum projeto", tone="blue", glyph="▣"
        )
        self.partitions_card = MetricCard(
            "Partitions", "—", "Extraia uma ROM para detectar", tone="green", glyph="▦"
        )
        self.env_card = MetricCard(
            "Binaries / Environment", "—", "Desktop", tone="amber", glyph="⚙"
        )
        for card in (self.projects_card, self.partitions_card, self.env_card):
            card.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Preferred)
            metrics.addWidget(card, 1)
        root.addLayout(metrics)

        self.device_section = CollapsibleSection(
            "Device", expanded=True, hint="build.prop"
        )
        self.device_grid = KeyValueGrid(columns=2)
        self.device_section.add(self.device_grid)
        root.addWidget(self.device_section)

        self.kernel_section = CollapsibleSection(
            "Kernel", expanded=True, hint="boot.img · fstab · imagens"
        )
        self.kernel_grid = KeyValueGrid(columns=2)
        self.kernel_section.add(self.kernel_grid)
        root.addWidget(self.kernel_section)

        self.footnote = QLabel(
            "Os cards são preenchidos automaticamente a partir de build.prop, "
            "boot.img, fstab e imagens do projeto."
        )
        self.footnote.setObjectName("CrbPageSubtitle")
        self.footnote.setWordWrap(True)
        root.addWidget(self.footnote)
        root.addStretch(1)

    # ---------------- lifecycle ----------------
    def on_show(self) -> None:
        self.refresh()

    def on_project_changed(self) -> None:
        self.refresh()

    def dispose(self) -> None:
        super().dispose()
        for signal, slot in (
            (self.state.projects_changed, self.refresh),
            (self.state.project_changed, self.refresh),
            (self.state.binaries_changed, self._refresh_env_metric),
        ):
            try:
                signal.disconnect(slot)
            except Exception:
                pass

    # ---------------- refresh ----------------
    def refresh(self, *_args) -> None:
        project = self.state.current_project
        count = len(self.state.projects)
        if project is not None:
            self.projects_card.set_value(
                project.name, f"{count} projeto(s) · {project.dir}"
            )
        else:
            self.projects_card.set_value("—", f"{count} projeto(s) · nenhum ativo")
        self._refresh_env_metric()
        self.refresh_inspection()

    def refresh_inspection(self) -> None:
        project = self.state.current_project
        self._generation += 1
        generation = self._generation
        if project is None:
            self.inspection = None
            self._render_inspection(None)
            return
        root = Path(project.dir)
        self.device_section.set_hint("lendo build.prop…")
        self.kernel_section.set_hint("lendo boot.img / fstab…")

        def done(result, error):
            if generation != self._generation:
                return
            if error is not None:
                self.state.log(
                    f"[WARN] Falha ao inspecionar projeto: {error}",
                    logging.WARNING,
                )
                self.inspection = None
                self._render_inspection(None)
                return
            self.inspection = result
            self._render_inspection(result)
            try:
                self.inspection_ready.emit(result)
            except Exception:
                pass

        self.run_bg(inspect_project, root, done=done)

    def _render_inspection(self, inspection: Optional[RomInspection]) -> None:
        if inspection is None:
            self.device_grid.set_fields([])
            self.kernel_grid.set_fields([])
            self.device_section.set_hint("sem projeto")
            self.kernel_section.set_hint("sem projeto")
            self.partitions_card.set_value("—", "Extraia uma ROM para detectar")
            return

        device = inspection.device
        kernel = inspection.kernel
        self.device_grid.set_fields(device.as_pairs())
        self.kernel_grid.set_fields(kernel.as_pairs())

        hint = device.codename or device.name or "build.prop"
        self.device_section.set_hint(hint)
        if kernel.version:
            short = kernel.version.split("-")[0][:26]
            self.kernel_section.set_hint(short)
        elif inspection.boot_image:
            self.kernel_section.set_hint(Path(inspection.boot_image).name)
        else:
            self.kernel_section.set_hint("boot.img · fstab · imagens")

        total = inspection.partition_count
        if total:
            sample = " · ".join(inspection.partitions[:4])
            if total > 4:
                sample += f" +{total - 4}"
            self.partitions_card.set_value(str(total), sample)
        else:
            self.partitions_card.set_value("—", "Nenhuma imagem de partição encontrada")

    def _refresh_env_metric(self, *_args) -> None:
        try:
            ok, total = self.state.binary_counts()
        except Exception:
            ok, total = 0, 0
        value = f"{ok}/{total}" if total else "—"
        self.env_card.set_value(value, "detectando ambiente…")
        if self._env_ready:
            return
        self._env_ready = True

        def probe():
            from core.android_bridge import has_root, is_android
            from core.binary_manager import BinaryManager

            root = False
            shizuku = False
            try:
                root = bool(has_root())
            except Exception:
                root = False
            try:
                from core.android_bridge import has_shizuku

                shizuku = bool(has_shizuku())
            except Exception:
                shizuku = False
            desktop = not is_android()
            try:
                manager = BinaryManager()
                statuses = manager.status_all()
                ok_count = sum(1 for item in statuses if getattr(item, "available", False))
                total_count = len(statuses)
            except Exception:
                ok_count, total_count = 0, 0
            return root, shizuku, desktop, ok_count, total_count

        def done(result, error):
            if error is not None or result is None:
                return
            root, shizuku, desktop, ok_count, total_count = result
            parts = []
            parts.append("Root ✓" if root else "Root ✗")
            parts.append("Shizuku ✓" if shizuku else "Shizuku ✗")
            parts.append("Desktop" if desktop else "Android")
            value_text = f"{ok_count}/{total_count}" if total_count else "—"
            self.env_card.set_value(value_text, " · ".join(parts))

        self.run_bg(probe, done=done)
