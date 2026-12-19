"""CRB-style contextual action panel (right side, 320px).

On the Workspace tab the panel mirrors CRB Android Kitchen's "Project" block:
an expandable Extract ROM action with the real extraction switches, the
extraction patterns field, file selection and the extract button wired to
``core.extractor``. Other tabs get a compact contextual page with a shortcut to
the matching workbench.
"""
from __future__ import annotations

import logging
from pathlib import Path
from typing import Dict, Optional

from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import (
    QComboBox,
    QFileDialog,
    QFrame,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QMessageBox,
    QPushButton,
    QScrollArea,
    QVBoxLayout,
    QWidget,
)

from core.rom_inspector import verify_tar_md5

from . import theme
from .crb_widgets import CollapsibleSection, ToggleSwitch
from .views.base_view import BaseView
from .widgets import hint, muted

PANEL_WIDTH = 320

_CONTEXT_TITLES = {
    "home": ("Project", "Extração e manutenção do projeto ativo"),
    "extract": ("Extraction", "Firmware, payload e imagens"),
    "partitions": ("Partitions", "Extração e repack de partições"),
    "files": ("Partitions", "Arquivos e imagens do projeto"),
    "build": ("Build / Super", "Empacotamento e super.img"),
    "boot": ("Boot / AVB", "Kernel, ramdisk e verificação AVB"),
    "debloater": ("Debloater / Plugins", "Limpeza de apps e plugins"),
    "settings": ("Settings", "Idioma, tema e escala da interface"),
    "scripts": ("Scripts", "Automação e scripts do projeto"),
}


class CrbActionPanel(BaseView):
    """Contextual right panel with the CRB project/extract workflow."""

    navigate_requested = Signal(str)
    extraction_finished = Signal()

    def __init__(self, state, parent: Optional[QWidget] = None):
        super().__init__(state, parent)
        self.context = "home"
        self._rom_path = ""
        self._last_inspection = None
        self.setObjectName("RightPanel")
        self.setFixedWidth(PANEL_WIDTH)

        root = QVBoxLayout(self)
        root.setContentsMargins(12, 12, 12, 10)
        root.setSpacing(8)

        header = QHBoxLayout()
        header.setSpacing(6)
        self.context_label = QLabel("ACTIONS")
        self.context_label.setObjectName("CrbPanelLabel")
        header.addWidget(self.context_label)
        header.addStretch(1)
        root.addLayout(header)

        self.title_label = QLabel("Project")
        self.title_label.setObjectName("CrbPanelTitle")
        root.addWidget(self.title_label)
        self.subtitle_label = QLabel("Extração e manutenção do projeto ativo")
        self.subtitle_label.setObjectName("CrbPageSubtitle")
        self.subtitle_label.setWordWrap(True)
        root.addWidget(self.subtitle_label)

        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QFrame.Shape.NoFrame)
        scroll.setStyleSheet("QScrollArea { background: transparent; border: none; }")
        root.addWidget(scroll, 1)

        self.content = QWidget()
        self.content.setObjectName("CrbWorkspaceBody")
        self.content_layout = QVBoxLayout(self.content)
        self.content_layout.setContentsMargins(0, 4, 0, 4)
        self.content_layout.setSpacing(8)
        scroll.setWidget(self.content)

        self.set_context("home")

    # ---------------- context ----------------
    def set_context(self, key: str) -> None:
        self.context = key if key in _CONTEXT_TITLES else "home"
        title, subtitle = _CONTEXT_TITLES[self.context]
        self.title_label.setText(title)
        self.subtitle_label.setText(subtitle)
        self._rebuild()

    def _clear(self) -> None:
        while self.content_layout.count():
            item = self.content_layout.takeAt(0)
            widget = item.widget()
            if widget is not None:
                widget.deleteLater()
            elif item.layout() is not None:
                self._clear_layout(item.layout())

    @staticmethod
    def _clear_layout(layout) -> None:
        while layout.count():
            item = layout.takeAt(0)
            widget = item.widget()
            if widget is not None:
                widget.deleteLater()
            elif item.layout() is not None:
                CrbActionPanel._clear_layout(item.layout())

    def _rebuild(self) -> None:
        self._clear()
        if self.context in ("home", "extract"):
            self._build_project_panel()
        else:
            self._build_context_panel()
        self.content_layout.addStretch(1)

    def _on_project_changed(self, *_args) -> None:
        if self.context in ("home", "extract"):
            self._rebuild()

    # ---------------- workspace panel ----------------
    def _build_project_panel(self) -> None:
        project = self.state.current_project

        project_card = QFrame()
        project_card.setObjectName("CrbCard")
        card_layout = QVBoxLayout(project_card)
        card_layout.setContentsMargins(10, 8, 10, 9)
        card_layout.setSpacing(3)
        label = QLabel("PROJECT")
        label.setObjectName("CrbPanelLabel")
        card_layout.addWidget(label)
        self.project_name_label = QLabel(project.name if project else "Nenhum projeto")
        self.project_name_label.setObjectName("CrbPanelTitle")
        card_layout.addWidget(self.project_name_label)
        path_text = str(project.dir) if project else "Crie ou selecione um projeto"
        self.project_path_label = QLabel(path_text)
        self.project_path_label.setObjectName("CrbFileName")
        self.project_path_label.setWordWrap(True)
        card_layout.addWidget(self.project_path_label)
        self.content_layout.addWidget(project_card)

        extract = CollapsibleSection("Extract ROM", expanded=True, hint="core/extractor")
        self.extract_section = extract

        switches = QVBoxLayout()
        switches.setSpacing(2)
        self.switch_keep_super = ToggleSwitch("Keep Super in source")
        self.switch_keep_tar = ToggleSwitch("Keep Samsung TAR")
        self.switch_verify_md5 = ToggleSwitch("Verify MD5 checksum")
        self.switch_unpack_only = ToggleSwitch("Unpack only")
        options = self.state.extract_options
        self.switch_keep_super.setChecked(bool(options.get("keep_super")))
        self.switch_keep_tar.setChecked(bool(options.get("keep_samsung_tar")))
        self.switch_verify_md5.setChecked(bool(options.get("verify_md5", True)))
        self.switch_unpack_only.setChecked(bool(options.get("unpack_only")))
        for switch in (
            self.switch_keep_super,
            self.switch_keep_tar,
            self.switch_verify_md5,
            self.switch_unpack_only,
        ):
            switch.toggled.connect(self._sync_options)
            switches.addWidget(switch)
        extract.add_layout(switches)

        patterns_label = QLabel("EXTRACTION PATTERNS")
        patterns_label.setObjectName("CrbKey")
        extract.add(patterns_label)
        self.patterns_edit = QLineEdit()
        self.patterns_edit.setPlaceholderText("system, vendor, product, boot, dtbo")
        self.patterns_edit.setText(str(getattr(self.state, "extract_patterns", "") or ""))
        extract.add(self.patterns_edit)

        select_button = theme.make_button("Select ROM File", "outlined", "📂")
        select_button.clicked.connect(self._select_rom)
        extract.add(select_button)
        self.rom_file_label = QLabel("Nenhum arquivo selecionado")
        self.rom_file_label.setObjectName("CrbFileName")
        self.rom_file_label.setWordWrap(True)
        extract.add(self.rom_file_label)

        self.extract_button = theme.make_button("Extract ROM", "filled", "▶")
        self.extract_button.clicked.connect(self.extract_rom)
        extract.add(self.extract_button)

        self.extract_status = muted("")
        self.extract_status.setObjectName("CrbEmpty")
        extract.add(self.extract_status)
        self.content_layout.addWidget(extract)

        danger = CollapsibleSection(
            "Delete Project or Partition", expanded=False, hint="irreversível"
        )
        danger.add(hint("Exclui o projeto ativo e todos os arquivos, ou remove uma imagem de partição."))
        delete_button = QPushButton("Delete Project")
        delete_button.setObjectName("CrbDangerButton")
        delete_button.clicked.connect(self._delete_project)
        danger.add(delete_button)

        partition_row = QHBoxLayout()
        self.partition_combo = QComboBox()
        self.partition_combo.setMinimumWidth(120)
        partition_row.addWidget(self.partition_combo, 1)
        remove_partition = QPushButton("Remove")
        remove_partition.setObjectName("CrbDangerButton")
        remove_partition.clicked.connect(self._remove_partition_image)
        partition_row.addWidget(remove_partition)
        danger.add_layout(partition_row)
        self.content_layout.addWidget(danger)
        self._refresh_partition_combo()

    def _sync_options(self, *_args) -> None:
        self.state.extract_options.update(
            {
                "keep_super": self.switch_keep_super.isChecked(),
                "keep_samsung_tar": self.switch_keep_tar.isChecked(),
                "verify_md5": self.switch_verify_md5.isChecked(),
                "unpack_only": self.switch_unpack_only.isChecked(),
            }
        )
        try:
            self.state.extract_patterns = self.patterns_edit.text()
        except Exception:
            pass

    def _select_rom(self) -> None:
        path, _ = QFileDialog.getOpenFileName(
            self,
            "Select ROM File",
            str(Path.home()),
            "ROM / firmware (*.zip *.tar *.tar.md5 *.ozip *.img *.bin *.lz4 *.payload);;All files (*)",
        )
        if not path:
            return
        self._rom_path = path
        self.rom_file_label.setText(Path(path).name)
        try:
            kind = self.state.extractor.detect_type(Path(path))
            self.extract_status.setText(f"Detectado: {kind}")
        except Exception as exc:
            self.extract_status.setText(str(exc))

    def extract_rom(self) -> None:
        if not self._rom_path:
            self.state.toast("Selecione um arquivo de ROM primeiro")
            return
        project = self.state.current_project
        if project is None:
            self.state.toast("Crie ou selecione um projeto antes de extrair")
            return
        self._sync_options()
        out_dir = str(project.work_dir)
        Path(out_dir).mkdir(parents=True, exist_ok=True)
        source = self._rom_path
        verify = bool(self.state.extract_options.get("verify_md5", True))

        self.extract_button.setEnabled(False)
        self.extract_status.setText("Extraindo…")
        self.state.set_status("Extraindo ROM…")
        self.state.set_progress(0.05)

        def work():
            if verify:
                ok, detail = verify_tar_md5(source)
                self.state.log(f"[INFO] MD5: {detail}")
                if not ok:
                    raise ValueError(detail)
            return self.state.extractor.extract(source, out_dir)

        def done(result, error):
            self.extract_button.setEnabled(True)
            self.state.set_progress(0.0 if error else 1.0)
            if error is not None:
                self.extract_status.setText(f"Falha: {error}")
                self.state.set_status("Falha na extração")
                self.state.log(f"[ERRO] Extração: {error}", logging.ERROR)
                self.state.toast(str(error))
                return
            output = str((result or {}).get("output", out_dir))
            self.extract_status.setText(f"Concluído: {output}")
            self.state.set_status("ROM extraída")
            self.state.log(f"[OK] ROM extraída em {output}", logging.INFO)
            self.state.toast("ROM extraída com sucesso")
            try:
                project_manager = self.state.project_manager
                loaded = project_manager.load_project(project.name)
                loaded.source_file = source
                project_manager.save_project(loaded)
            except Exception as exc:
                self.state.log(f"[WARN] Metadados do projeto: {exc}", logging.WARNING)
            self.state.refresh_projects()
            self.extraction_finished.emit()

        self.run_bg(work, done=done)

    def _refresh_partition_combo(self) -> None:
        combo = getattr(self, "partition_combo", None)
        if combo is None:
            return
        try:
            combo.clear()
        except RuntimeError:
            # O combo pode ter sido destruído (rebuild da UI) — nada a atualizar.
            return
        project = self.state.current_project
        if project is None:
            return
        names: list[str] = []
        for base in (project.work_dir, project.input_dir):
            if not base.is_dir():
                continue
            for image in sorted(base.rglob("*.img")):
                name = image.stem
                if name not in names:
                    names.append(name)
        try:
            combo.addItems(names[:48])
            if not names:
                combo.addItem("(sem imagens)")
        except RuntimeError:
            return

    def _remove_partition_image(self) -> None:
        project = self.state.current_project
        if project is None:
            return
        name = self.partition_combo.currentText().strip()
        if not name or name.startswith("("):
            return
        answer = QMessageBox.question(
            self,
            "Remove partition",
            f"Remover a imagem “{name}.img” do projeto “{project.name}”?",
        )
        if answer != QMessageBox.StandardButton.Yes:
            return
        removed = 0
        for base in (project.work_dir, project.input_dir):
            if not base.is_dir():
                continue
            for image in list(base.rglob(f"{name}.img")):
                try:
                    image.unlink()
                    removed += 1
                except OSError as exc:
                    self.state.log(f"[WARN] {exc}", logging.WARNING)
        if removed:
            self.state.log(f"[OK] {removed} imagem(ns) {name}.img removida(s)", logging.INFO)
            self.state.toast(f"{name}.img removido")
            self._rebuild()
            self.extraction_finished.emit()
        else:
            self.state.toast("Imagem não encontrada")

    def _delete_project(self) -> None:
        project = self.state.current_project
        if project is None:
            self.state.toast("Nenhum projeto ativo")
            return
        answer = QMessageBox.question(
            self,
            "Delete Project",
            f"Excluir o projeto “{project.name}” e todos os seus arquivos?",
        )
        if answer != QMessageBox.StandardButton.Yes:
            return
        try:
            self.state.delete_project(project.name)
            self.state.toast(f"{project.name}: projeto excluído")
        except Exception as exc:
            QMessageBox.warning(self, "Delete Project", str(exc))

    # ---------------- contextual panel ----------------
    def _build_context_panel(self) -> None:
        project = self.state.current_project
        card = QFrame()
        card.setObjectName("CrbCard")
        layout = QVBoxLayout(card)
        layout.setContentsMargins(10, 8, 10, 9)
        layout.setSpacing(3)
        label = QLabel("PROJECT")
        label.setObjectName("CrbPanelLabel")
        layout.addWidget(label)
        name = QLabel(project.name if project else "Nenhum projeto")
        name.setObjectName("CrbPanelTitle")
        layout.addWidget(name)
        path = QLabel(str(project.dir) if project else "Crie ou selecione um projeto")
        path.setObjectName("CrbFileName")
        path.setWordWrap(True)
        layout.addWidget(path)
        self.content_layout.addWidget(card)

        action_card = QFrame()
        action_card.setObjectName("CrbCard")
        action_layout = QVBoxLayout(action_card)
        action_layout.setContentsMargins(10, 8, 10, 9)
        action_layout.setSpacing(6)
        action_label = QLabel("QUICK ACTION")
        action_label.setObjectName("CrbPanelLabel")
        action_layout.addWidget(action_label)
        action_layout.addWidget(hint("Abrir o painel completo desta etapa no workspace."))
        target = {
            "extract": "extract",
            "partitions": "partitions",
            "files": "files",
            "build": "build",
            "boot": "boot",
            "debloater": "debloater",
            "settings": "settings",
            "scripts": "scripts",
        }.get(self.context, "home")
        button = theme.make_button("Open workbench", "filled", "→")
        button.clicked.connect(lambda _=False: self.navigate_requested.emit(target))
        action_layout.addWidget(button)
        self.content_layout.addWidget(action_card)

    def on_inspection(self, inspection) -> None:
        self._last_inspection = inspection
        self._refresh_partition_combo()
