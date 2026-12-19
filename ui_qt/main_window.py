"""Main window shell: 40px top bar, 64px navigation rail, dense workspace and
a 110px anchored log drawer."""
from __future__ import annotations

import logging
import sys
from typing import Dict, Optional, Tuple

from PySide6.QtCore import Qt, QTimer
from PySide6.QtGui import QAction
from PySide6.QtWidgets import (
    QApplication,
    QComboBox,
    QDialog,
    QFrame,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QMainWindow,
    QMenu,
    QMessageBox,
    QProgressBar,
    QPushButton,
    QSizePolicy,
    QSplitter,
    QStackedWidget,
    QStatusBar,
    QTabBar,
    QToolButton,
    QVBoxLayout,
    QWidget,
)

from core.config import APP_NAME, VERSION, get_platform_key

from . import theme
from .branding import app_pixmap
from .crb_console import CrbConsole
from .crb_panel import CrbActionPanel
from .crb_widgets import Badge
from .sidebar import NavigationRail
from .state import QtAppState
from .views import (
    CompileView,
    DeviceTreeView,
    ModifyView,
    ProjectView,
    ScriptsView,
    SettingsView,
    WorkspaceView,
)
from .widgets import SectionHeader, muted, wrap_scroll

PLATFORM_LABELS = {
    "linux_x64": "Linux x64",
    "windows": "Windows x64",
    "android_arm64": "Android ARM64",
}

# Janela estreita (celular/tablet em retrato) → navegação inferior em vez do rail.
MOBILE_BREAKPOINT = 720
MOBILE_NAV_HEIGHT = 54


def _is_mobile(available) -> bool:
    """Detect Android or a phone-sized screen (works in desktop dev too)."""
    try:
        if QApplication.platformName().lower().startswith("android"):
            return True
    except Exception:
        pass
    if sys.platform == "android":
        return True
    return bool(available is not None and available.width() < MOBILE_BREAKPOINT)


def platform_display() -> str:
    key = get_platform_key()
    return PLATFORM_LABELS.get(key, key)


class NewProjectDialog(QDialog):
    """Compact dialog asking for a project name."""

    def __init__(self, state: QtAppState, parent: Optional[QWidget] = None):
        super().__init__(parent)
        self.state = state
        self.setWindowTitle(state.t("header.new_project_title"))
        self.setModal(True)
        self.setMinimumWidth(360)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(12, 12, 12, 12)
        layout.setSpacing(8)
        layout.addWidget(SectionHeader(state.t("header.new_project_title"), glyph="+"))
        layout.addWidget(muted(state.t("header.new_project_hint")))
        self.name_edit = QLineEdit()
        self.name_edit.setPlaceholderText(state.t("header.project_name"))
        self.name_edit.returnPressed.connect(self.accept)
        layout.addWidget(self.name_edit)
        self.error_label = QLabel("")
        self.error_label.setStyleSheet(f"color: {theme.ERROR}; font-size: 11px;")
        self.error_label.hide()
        layout.addWidget(self.error_label)
        buttons = QHBoxLayout()
        buttons.addStretch(1)
        cancel = theme.make_button(state.t("common.cancel"), "text")
        cancel.clicked.connect(self.reject)
        create = theme.make_button(state.t("common.create"), "filled", "+")
        create.clicked.connect(self.accept)
        buttons.addWidget(cancel)
        buttons.addWidget(create)
        layout.addLayout(buttons)

    def project_name(self) -> str:
        return self.name_edit.text().strip()

    def accept(self) -> None:  # noqa: D401 - Qt override
        if not self.project_name():
            self.error_label.setText(self.state.t("dashboard.name_required"))
            self.error_label.show()
            return
        super().accept()


class MainWindow(QMainWindow):
    """Application shell following the compact Material 3 Expressive layout."""

    def __init__(self) -> None:
        super().__init__()
        self.state = QtAppState()
        self.setWindowTitle(f"{APP_NAME} v{VERSION}")
        try:
            screen = QApplication.primaryScreen()
            available = screen.availableGeometry() if screen else None
        except Exception:
            available = None
        self._mobile = _is_mobile(available)
        self._syncing_mobile = False
        if self._mobile:
            self.setMinimumSize(320, 480)
            if available is not None:
                self.resize(available.width(), available.height())
        else:
            self.setMinimumSize(980, 620)
            if available is not None:
                self.resize(
                    min(1360, max(980, available.width() - 40)),
                    min(900, max(620, available.height() - 40)),
                )
            else:
                self.resize(1280, 800)

        self._updating_projects = False
        self._current_rail = "home"
        self._rail_targets: Dict[str, Tuple[QWidget, QWidget, Optional[int]]] = {}
        self._pages: Dict[int, QWidget] = {}

        self._build_ui()
        self._build_status_bar()
        self._connect_state()
        # Zoom/fonte: atalhos globais + indicador da barra superior.
        self.ui_scale = getattr(QApplication.instance(), "ui_scale", None)
        if self.ui_scale is not None:
            self.ui_scale.bind_shortcuts(self)
            self.ui_scale.scale_changed.connect(self._on_zoom_changed)
        self.state.refresh_projects()
        self._log_startup()
        self.show_rail(self._current_rail)

    # =================================================================
    # Startup
    # =================================================================
    def _log_startup(self) -> None:
        log = self.state.logger
        log.info(f"{APP_NAME} v{VERSION} iniciado")
        log.info(f"Plataforma: {sys.platform} | Python {sys.version.split()[0]}")
        log.info(f"Projetos encontrados: {len(self.state.projects)}")
        try:
            ok, total = self.state.binary_counts()
            log.info(f"Binários disponíveis: {ok}/{total}")
        except Exception:
            pass
        if self.state.current_project:
            log.info(f"Projeto ativo: {self.state.current_project.name}")

    # =================================================================
    # Construction
    # =================================================================
    def _build_ui(self) -> None:
        central = QWidget()
        root = QVBoxLayout(central)
        root.setContentsMargins(0, 0, 0, 0)
        root.setSpacing(0)

        self.top_bar = self._build_top_bar()
        root.addWidget(self.top_bar)

        body = QWidget()
        body_layout = QHBoxLayout(body)
        body_layout.setContentsMargins(0, 0, 0, 0)
        body_layout.setSpacing(0)

        self.rail = NavigationRail(self.state)
        self.rail.changed.connect(self.show_rail)
        body_layout.addWidget(self.rail)

        center = QWidget()
        center_layout = QVBoxLayout(center)
        center_layout.setContentsMargins(0, 0, 0, 0)
        center_layout.setSpacing(0)

        self.main_splitter = QSplitter(Qt.Orientation.Vertical)
        self.main_splitter.setObjectName("MainSplitter")
        self.main_splitter.setChildrenCollapsible(False)
        self.main_splitter.setHandleWidth(3)

        self.stack = QStackedWidget()
        self.action_panel = CrbActionPanel(self.state)
        self._build_pages()
        self.main_splitter.addWidget(self.stack)

        self.console = CrbConsole(self.state, expanded=not self._mobile)
        self.log_drawer = self.console
        self.main_splitter.addWidget(self.console)
        self.main_splitter.setStretchFactor(0, 4)
        self.main_splitter.setStretchFactor(1, 1)
        self.main_splitter.setSizes([620, 150] if not self._mobile else [620, 28])
        center_layout.addWidget(self.main_splitter, 1)
        body_layout.addWidget(center, 1)

        self.action_panel.navigate_requested.connect(self.show_rail)
        self.action_panel.extraction_finished.connect(self._after_extraction)
        body_layout.addWidget(self.action_panel)
        root.addWidget(body, 1)

        # Celular: rail lateral vira barra de navegação inferior (só glifos).
        self.mobile_nav = self._build_mobile_nav()
        root.addWidget(self.mobile_nav)

        self.setCentralWidget(central)
        self._apply_mobile_chrome()

    def _build_top_bar(self) -> QFrame:
        t = self.state.t
        bar = QFrame()
        bar.setObjectName("CrbTopBar")
        bar.setFixedHeight(40)
        layout = QHBoxLayout(bar)
        layout.setContentsMargins(8, 0, 8, 0)
        layout.setSpacing(8)

        # ---- Left: project selector + dynamic device badges ----
        self.project_selector = QComboBox()
        self.project_selector.setObjectName("CrbProjectSelect")
        self.project_selector.setFixedHeight(26)
        self.project_selector.setMinimumWidth(130)
        self.project_selector.setMaximumWidth(190)
        self.project_selector.currentIndexChanged.connect(self._project_selected)
        layout.addWidget(self.project_selector)

        self.new_project_button = self._square_button(
            layout, "+", t("header.new_project"), self._new_project
        )

        self.device_badges = {}
        for key, tone in (
            ("model", "blue"),
            ("android", "green"),
            ("codename", "slate"),
            ("patch", "amber"),
        ):
            badge = Badge("", tone)
            badge.setVisible(False)
            self.device_badges[key] = badge
            layout.addWidget(badge)

        layout.addStretch(1)

        # ---- Centre: logo + product title ----
        center_wrap = QHBoxLayout()
        center_wrap.setContentsMargins(0, 0, 0, 0)
        center_wrap.setSpacing(8)

        logo = QLabel()
        logo.setObjectName("TopLogo")
        logo.setFixedSize(28, 28)
        logo.setPixmap(app_pixmap(28))
        logo.setAlignment(Qt.AlignmentFlag.AlignCenter)
        center_wrap.addWidget(logo, 0, Qt.AlignmentFlag.AlignVCenter)
        self.logo_label = logo

        title_col = QVBoxLayout()
        title_col.setContentsMargins(0, 0, 0, 0)
        title_col.setSpacing(0)
        title = QLabel(APP_NAME)
        title.setObjectName("CrbTitle")
        title.setAlignment(Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter)
        title_col.addWidget(title)
        version = QLabel(f"v{VERSION} · CRB Slate")
        version.setObjectName("CrbVersion")
        version.setAlignment(Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter)
        title_col.addWidget(version)
        center_wrap.addLayout(title_col)
        self.version_label = version
        self.title_label = title
        layout.addLayout(center_wrap)

        layout.addStretch(1)

        # ---- Right: quick language/theme selectors + tools ----
        self.language_combo = QComboBox()
        self.language_combo.setObjectName("CrbQuickSelect")
        locales = list(self.state.i18n.available_locales())
        for code in locales:
            self.language_combo.addItem(code, code)
        current = self.state.i18n.locale
        index = self.language_combo.findData(current)
        self.language_combo.setCurrentIndex(max(0, index))
        self.language_combo.setFixedWidth(86)
        self.language_combo.setToolTip(t("settings.language"))
        self.language_combo.activated.connect(self._quick_locale)
        layout.addWidget(self.language_combo)

        self.theme_combo = QComboBox()
        self.theme_combo.setObjectName("CrbQuickSelect")
        for mode in theme.THEME_MODES:
            self.theme_combo.addItem(self._theme_label(mode), mode)
        found = self.theme_combo.findData(theme.theme_mode())
        self.theme_combo.setCurrentIndex(max(0, found))
        self.theme_combo.setFixedWidth(132)
        self.theme_combo.setToolTip(t("settings.theme_section"))
        self.theme_combo.activated.connect(self._quick_theme)
        layout.addWidget(self.theme_combo)

        self.health_badge = QLabel("")
        self.health_badge.setObjectName("PillBadge")
        layout.addWidget(self.health_badge)
        self._refresh_health()

        # Indicador rápido de zoom (menu de presets + atalhos Ctrl +/-/0).
        self.zoom_button = QToolButton()
        self.zoom_button.setObjectName("IconButton")
        self.zoom_button.setToolTip(t("ui.zoom"))
        self.zoom_button.setPopupMode(QToolButton.ToolButtonPopupMode.InstantPopup)
        self.zoom_button.setCursor(Qt.CursorShape.PointingHandCursor)
        zoom_menu = QMenu(self.zoom_button)
        for preset in (80, 90, 100, 110, 125, 150, 175, 200):
            action = QAction(f"{preset}%", self.zoom_button)
            action.triggered.connect(lambda _c=False, v=preset: self._set_zoom(v))
            zoom_menu.addAction(action)
        zoom_menu.addSeparator()
        reset_action = QAction(t("ui.reset"), self.zoom_button)
        reset_action.triggered.connect(lambda _c=False: self._set_zoom(100))
        zoom_menu.addAction(reset_action)
        self.zoom_button.setMenu(zoom_menu)
        _mgr = getattr(QApplication.instance(), "ui_scale", None)
        self.zoom_button.setText(f"🔍 {_mgr.zoom_percent if _mgr else 100}%")
        layout.addWidget(self.zoom_button)

        settings_button = theme.make_button("⚙", "text")
        settings_button.setObjectName("IconButton")
        settings_button.setToolTip(t("nav.settings"))
        settings_button.setFixedSize(26, 26)
        settings_button.clicked.connect(lambda: self.show_rail("settings"))
        layout.addWidget(settings_button)
        self.settings_button = settings_button

        self.platform_badge = QLabel(platform_display())
        self.platform_badge.setObjectName("PlatformBadge")
        self.platform_badge.setVisible(False)
        layout.addWidget(self.platform_badge)
        return bar

    def _theme_label(self, mode: str) -> str:
        key = theme.theme_label_key(mode)
        return self.state.t(key)

    def _quick_locale(self, index: int) -> None:
        code = self.language_combo.itemData(index)
        if code and code != self.state.i18n.locale:
            self.state.set_locale(str(code))

    def _quick_theme(self, index: int) -> None:
        mode = str(self.theme_combo.itemData(index) or "crb")
        app = QApplication.instance()
        if app is not None:
            theme.set_theme(app, mode)
        self.state.toast(self._theme_label(mode))

    def _update_device_badges(self, inspection) -> None:
        badges = getattr(self, "device_badges", {})
        if not badges or inspection is None:
            for badge in badges.values():
                badge.setVisible(False)
            return
        device = inspection.device
        values = {
            "model": ("model", device.model or device.name),
            "android": ("android", device.android),
            "codename": ("codename", device.codename),
            "patch": ("patch", device.security_patch),
        }
        for key, (_label, value) in values.items():
            badge = badges.get(key)
            if badge is None:
                continue
            text = str(value or "").strip()
            if text:
                badge.set_value(text, None)
                badge.setToolTip(f"{_label}: {text}")
            else:
                badge.setVisible(False)

    def _square_button(self, layout: QHBoxLayout, glyph: str, tooltip: str, callback) -> QPushButton:
        button = theme.make_button(glyph, "text")
        button.setObjectName("IconButton")
        button.setToolTip(tooltip)
        button.setFixedSize(26, 26)
        button.clicked.connect(lambda _=False: callback())
        layout.addWidget(button)
        return button

    # =================================================================
    # Adaptive shell (phone/tablet)
    # =================================================================
    def _build_mobile_nav(self) -> QTabBar:
        bar = QTabBar()
        bar.setObjectName("MobileNav")
        bar.setExpanding(True)
        bar.setDrawBase(False)
        bar.setUsesScrollButtons(False)
        bar.setElideMode(Qt.TextElideMode.ElideNone)
        bar.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        bar.setFixedHeight(MOBILE_NAV_HEIGHT)

        self._mobile_keys = []
        for key, glyph, _label_key, fallback in NavigationRail.DESTINATIONS:
            index = bar.addTab(glyph)
            bar.setTabToolTip(index, fallback)
            self._mobile_keys.append(key)
        index = bar.addTab("⚙")
        bar.setTabToolTip(index, self.state.t("nav.settings"))
        self._mobile_keys.append("settings")

        bar.setCurrentIndex(0)
        bar.currentChanged.connect(self._mobile_tab_changed)
        return bar

    def _mobile_tab_changed(self, index: int) -> None:
        if self._syncing_mobile:
            return
        if 0 <= index < len(self._mobile_keys):
            self.show_rail(self._mobile_keys[index])

    def _sync_mobile_nav(self, key: str) -> None:
        bar = getattr(self, "mobile_nav", None)
        if bar is None:
            return
        mapped = key
        if mapped not in self._mobile_keys:
            mapped = {"files": "extract", "scripts": "settings"}.get(mapped, mapped)
        if mapped not in self._mobile_keys:
            return
        self._syncing_mobile = True
        try:
            bar.setCurrentIndex(self._mobile_keys.index(mapped))
        finally:
            self._syncing_mobile = False

    def _apply_mobile_chrome(self) -> None:
        """Hide desktop-only chrome and compact the top bar on phones."""
        self.mobile_nav.setVisible(self._mobile)
        if not self._mobile:
            return

        self.rail.hide()
        if hasattr(self, "action_panel"):
            self.action_panel.hide()
        for widget in (
            getattr(self, "version_label", None),
            getattr(self, "project_label", None),
            getattr(self, "health_badge", None),
            getattr(self, "zoom_button", None),
            getattr(self, "settings_button", None),
            getattr(self, "platform_badge", None),
            getattr(self, "refresh_button", None),
            getattr(self, "delete_button", None),
            getattr(self, "language_combo", None),
            getattr(self, "theme_combo", None),
        ):
            if widget is not None:
                widget.hide()
        for badge in getattr(self, "device_badges", {}).values():
            badge.hide()

        self.top_bar.setFixedHeight(46)
        bar_layout = self.top_bar.layout()
        if bar_layout is not None:
            bar_layout.setContentsMargins(8, 0, 8, 0)
            bar_layout.setSpacing(6)
        self.project_selector.setMinimumWidth(0)
        self.project_selector.setMaximumWidth(16777215)
        self.project_selector.setSizePolicy(
            QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed
        )

    def _build_pages(self) -> None:
        # Always build workspace first (lightweight home).
        self.workspace_view = WorkspaceView(self.state)
        self.project_view = None
        self.modify_view = None
        self.compile_view = None
        self.device_tree_view = None
        self.scripts_view = None
        self.settings_view = None

        self.workspace_view.inspection_ready.connect(self._update_device_badges)
        self.workspace_view.inspection_ready.connect(self.action_panel.on_inspection)

        self._pages[id(self.workspace_view)] = self.workspace_view
        self.stack.addWidget(self.workspace_view)

        # On Android/mobile, lazy-load heavy pages to avoid startup crash/OOM.
        if not self._mobile:
            self._ensure_page("project")
            self._ensure_page("modify")
            self._ensure_page("compile")
            self._ensure_page("device_tree")
            self._ensure_page("scripts")
            self._ensure_page("settings")

        self._rebuild_rail_targets()

    def _rebuild_rail_targets(self) -> None:
        wp = getattr(self, "workspace_view", None)
        pv = getattr(self, "project_view", None)
        mv = getattr(self, "modify_view", None)
        cv = getattr(self, "compile_view", None)
        dt = getattr(self, "device_tree_view", None)
        sv = getattr(self, "scripts_view", None)
        st = getattr(self, "settings_view", None)
        targets = {"home": (wp, wp, None)}
        if pv:
            targets.update({"extract": (pv, pv, 0), "partitions": (pv, pv, 1), "files": (pv, pv, 3)})
        if cv:
            targets.update({"build": (cv, cv, 0), "boot": (cv, cv, 1)})
        if dt:
            targets["device_tree"] = (dt, dt, None)
        if mv:
            targets["debloater"] = (mv, mv, 0)
        if st:
            targets["settings"] = (st, st, None)
        if sv:
            targets["scripts"] = (sv, sv, None)
        self._rail_targets = targets

    def _ensure_page(self, key: str):
        key = {"extract":"project","partitions":"project","files":"project","build":"compile","boot":"compile","debloater":"modify"}.get(key, key)
        existing = getattr(self, f"{key}_view", None)
        if existing is not None:
            return existing
        factory = {
            "project": ProjectView,
            "modify": ModifyView,
            "compile": CompileView,
            "device_tree": DeviceTreeView,
            "scripts": ScriptsView,
            "settings": SettingsView,
        }.get(key)
        if factory is None:
            return None
        try:
            widget = factory(self.state)
        except Exception as exc:
            self.state.log(f"[WARN] Falha ao carregar página {key}: {exc}", logging.WARNING)
            return None
        setattr(self, f"{key}_view", widget)
        self._pages[id(widget)] = widget
        self.stack.addWidget(widget)
        self._rebuild_rail_targets()
        return widget

    def _build_status_bar(self) -> None:
        bar = QStatusBar()
        bar.setSizeGripEnabled(False)
        self.status_label = QLabel(self.state.status_text)
        self.status_label.setObjectName("Muted")
        self.progress_bar = QProgressBar()
        self.progress_bar.setRange(0, 100)
        self.progress_bar.setValue(0)
        self.progress_bar.setTextVisible(False)
        self.progress_bar.setFixedSize(140, 6)
        bar.addWidget(self.status_label, 1)
        bar.addPermanentWidget(self.progress_bar)
        self.setStatusBar(bar)

    # =================================================================
    # State wiring
    # =================================================================
    def _connect_state(self) -> None:
        self.state.binaries_changed.connect(self._refresh_health)
        self.state.projects_changed.connect(self._refresh_project_selector)
        self.state.project_changed.connect(self._project_changed)
        self.state.toast_requested.connect(self._show_toast)
        self.state.status_changed.connect(self._on_status)
        self.state.progress_changed.connect(self._on_progress)
        self.state.locale_changed.connect(self._on_locale_changed)

    def _refresh_project_selector(self) -> None:
        if not hasattr(self, "project_selector"):
            return
        self._updating_projects = True
        try:
            self.project_selector.clear()
            names = [p.name for p in self.state.projects]
            if not names:
                self.project_selector.addItem(self.state.t("dashboard.no_projects_short"))
                self.project_selector.setEnabled(False)
            else:
                self.project_selector.setEnabled(True)
                self.project_selector.addItems(names)
                current = self.state.current_project.name if self.state.current_project else names[0]
                index = self.project_selector.findText(current)
                self.project_selector.setCurrentIndex(max(0, index))
        finally:
            self._updating_projects = False
        # Clear badges when there is no active project.
        if not self.state.current_project:
            self._update_device_badges(None)

    def _refresh_projects(self) -> None:
        self.state.refresh_projects()
        self._refresh_health()

    def _project_selected(self, _index: int) -> None:
        if self._updating_projects or not self.project_selector.isEnabled():
            return
        name = self.project_selector.currentText()
        if name and (self.state.current_project is None or self.state.current_project.name != name):
            self.state.select_project(name)

    def _project_changed(self, project) -> None:
        self._refresh_project_selector()
        self._refresh_health()
        if project is not None:
            self.setWindowTitle(f"{APP_NAME} v{VERSION} · {project.name}")
        else:
            self.setWindowTitle(f"{APP_NAME} v{VERSION}")

    def _refresh_health(self) -> None:
        if not hasattr(self, "health_badge"):
            return
        try:
            ok, total = self.state.binary_counts()
        except Exception:
            ok, total = 0, 0
        if total and ok == total:
            self.health_badge.setText(f"● {ok}/{total} Binários OK")
            theme.pill_style(self.health_badge, theme.SUCCESS)
        else:
            self.health_badge.setText(f"● {ok}/{total} Binários")
            theme.pill_style(self.health_badge, theme.WARNING)

    def _set_zoom(self, percent: int) -> None:
        if self.ui_scale is not None:
            self.ui_scale.set_zoom(percent)

    def _on_zoom_changed(self, zoom: int, _base_pt: int = 0, _family: str = "") -> None:
        if hasattr(self, "zoom_button"):
            self.zoom_button.setText(f"🔍 {zoom}%")

    def _on_status(self, text: str) -> None:
        self.status_label.setText(text)

    def _on_progress(self, value: float) -> None:
        self.progress_bar.setValue(int(max(0.0, min(1.0, value)) * 100))

    def _show_toast(self, message: str) -> None:
        self.statusBar().showMessage(message, 6000)

    def _on_locale_changed(self, locale: str) -> None:
        self.statusBar().showMessage(f"{self.state.t('settings.language')}: {locale}", 4000)
        QTimer.singleShot(0, self._rebuild_ui)

    # =================================================================
    # Navigation
    # =================================================================
    def show_rail(self, key: str) -> None:
        target = self._rail_targets.get(key)
        if target is None:
            # Lazy-create page (Android/mobile startup defers heavy views)
            self._ensure_page(key)
            target = self._rail_targets.get(key)
        if target is None:
            return
        page, widget, tab = target
        if page is None or widget is None:
            self._ensure_page(key)
            target = self._rail_targets.get(key)
            if target is None:
                return
            page, widget, tab = target
        self._current_rail = key
        self.state.current_view = key
        self.stack.setCurrentWidget(page)
        self.rail.select(key)
        self._sync_mobile_nav(key)
        if hasattr(self, "action_panel"):
            self.action_panel.set_context(key)
        if tab is not None:
            tabs = getattr(widget, "tabs", None)
            if tabs is not None and 0 <= tab < tabs.count():
                tabs.setCurrentIndex(tab)
        if hasattr(widget, "on_show"):
            widget.on_show()

    def _after_extraction(self) -> None:
        """Refresh workspace/inspector after a ROM extraction from the panel."""
        if hasattr(self, "workspace_view"):
            self.workspace_view.refresh()

    # =================================================================
    # Top bar actions
    # =================================================================
    def _new_project(self) -> None:
        dialog = NewProjectDialog(self.state, self)
        if dialog.exec() != QDialog.DialogCode.Accepted:
            return
        name = dialog.project_name()
        try:
            self.state.create_project(name)
            self.state.toast(f"{self.state.t('dashboard.created')}: {name}")
        except Exception as exc:
            QMessageBox.warning(self, self.state.t("header.new_project_title"), str(exc))

    def _delete_project(self) -> None:
        project = self.state.current_project
        if project is None:
            self.state.toast(self.state.t("dashboard.no_projects"))
            return
        answer = QMessageBox.question(
            self,
            "Limpar / excluir projeto",
            f"Excluir o projeto “{project.name}” e todos os seus arquivos?",
        )
        if answer != QMessageBox.StandardButton.Yes:
            return
        try:
            self.state.delete_project(project.name)
            self.state.toast(f"{project.name}: projeto excluído")
        except Exception as exc:
            QMessageBox.warning(self, "Limpar / excluir projeto", str(exc))

    # =================================================================
    # Locale rebuild
    # =================================================================
    def _rebuild_ui(self) -> None:
        current = self._current_rail
        for widget in (
            getattr(self, "workspace_view", None),
            getattr(self, "project_view", None),
            getattr(self, "modify_view", None),
            getattr(self, "compile_view", None),
            getattr(self, "device_tree_view", None),
            getattr(self, "scripts_view", None),
            getattr(self, "settings_view", None),
        ):
            if widget is None:
                continue
            dispose = getattr(widget, "dispose", None)
            if callable(dispose):
                try:
                    dispose()
                except Exception:
                    pass
        try:
            self.console.dispose()
        except Exception:
            pass
        try:
            self.action_panel.dispose()
        except Exception:
            pass
        old = self.takeCentralWidget()
        self._rail_targets = {}
        self._pages = {}
        self._build_ui()
        self.state.refresh_projects()
        self.show_rail(current if current in self._rail_targets else "home")
        if old is not None:
            old.deleteLater()

    def closeEvent(self, event) -> None:  # noqa: N802 - Qt override
        for widget in (
            getattr(self, "workspace_view", None),
            getattr(self, "project_view", None),
            getattr(self, "modify_view", None),
            getattr(self, "compile_view", None),
            getattr(self, "device_tree_view", None),
            getattr(self, "scripts_view", None),
            getattr(self, "settings_view", None),
        ):
            if widget is None:
                continue
            dispose = getattr(widget, "dispose", None)
            if callable(dispose):
                try:
                    dispose()
                except Exception:
                    pass
        try:
            self.console.dispose()
        except Exception:
            pass
        try:
            self.action_panel.dispose()
        except Exception:
            pass
        super().closeEvent(event)

