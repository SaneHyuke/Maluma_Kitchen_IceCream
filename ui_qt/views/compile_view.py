"""Build workspace: flashable packages, partition images, super and boot tools."""
from __future__ import annotations

import logging
from pathlib import Path
from typing import List, Optional

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QCheckBox,
    QComboBox,
    QFileDialog,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QListWidget,
    QMessageBox,
    QPlainTextEdit,
    QSpinBox,
    QTabWidget,
    QVBoxLayout,
    QWidget,
)

from core.avb import avb_flags

from .. import theme
from ..cyber_widgets import CircularHudGauge
from ..widgets import Card, SectionHeader, hint, human_size, muted, path_row, read_only_text
from .base_view import BaseView


def _lines(edit: QPlainTextEdit) -> List[str]:
    return [line.strip() for line in edit.toPlainText().splitlines() if line.strip()]


def _mapping(edit: QPlainTextEdit) -> dict[str, str]:
    out: dict[str, str] = {}
    for line in edit.toPlainText().splitlines():
        if "=" not in line:
            continue
        name, path = line.split("=", 1)
        if name.strip() and path.strip():
            out[name.strip()] = path.strip()
    return out


class CompileView(BaseView):
    view_key = "compile"

    def __init__(self, state, parent: Optional[QWidget] = None):
        super().__init__(state, parent)
        self._build()
        self._populate_avb_keys()
        self._apply_project_defaults()

    def _build(self) -> None:
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        self.tabs = QTabWidget()
        self.tabs.addTab(self._build_build_tab(), self.t("nav.build"))
        self.tabs.addTab(self._build_boot_tab(), self.t("nav.boot"))
        self.tabs.addTab(self._build_avb_tab(), self.t("avb.title"))
        layout.addWidget(self.tabs)

    # =================================================================
    # Build
    # =================================================================
    def _build_build_tab(self) -> QWidget:
        page = QWidget()
        layout = QVBoxLayout(page)
        layout.setContentsMargins(0, 0, 0, 0)
        self.build_tabs = QTabWidget()
        self.build_tabs.addTab(self._build_zip_page(), self.t("build.mode_package"))
        self.build_tabs.addTab(self._build_tar_page(), "TAR Odin")
        self.build_tabs.addTab(self._build_image_page(), self.t("build.mode_image"))
        layout.addWidget(self.build_tabs)
        return page

    def _build_zip_page(self) -> QWidget:
        t = self.t
        page = QWidget()
        layout = QVBoxLayout(page)
        layout.setContentsMargins(8, 8, 8, 8)
        card = Card()
        card.add(SectionHeader(t("build.flashable"), glyph="▣"))
        self.zip_images = QPlainTextEdit()
        self.zip_images.setPlaceholderText(t("build.images"))
        self.zip_images.setMaximumHeight(130)
        card.add(self.zip_images)
        fill = theme.make_button(t("common.refresh"), "text", "↻")
        fill.clicked.connect(self._fill_images)
        card.add(fill)
        self.zip_output = QLineEdit()
        self.zip_output.setPlaceholderText(t("build.output_zip"))
        card.add(path_row(self.zip_output, lambda: self.save_file(self.zip_output, file_filter="ZIP (*.zip);;All files (*)")))
        build = theme.make_button(t("build.build_zip"), "filled", "▶")
        build.clicked.connect(self._build_zip)
        card.add(build)
        card.add(hint(t("build.zip_hint")))
        layout.addWidget(card)
        layout.addStretch(1)
        return page

    def _build_tar_page(self) -> QWidget:
        t = self.t
        page = QWidget()
        layout = QVBoxLayout(page)
        layout.setContentsMargins(8, 8, 8, 8)
        card = Card()
        card.add(SectionHeader("TAR Odin", glyph="▤"))
        self.tar_files = QPlainTextEdit()
        self.tar_files.setPlaceholderText(t("build.images"))
        self.tar_files.setMaximumHeight(150)
        card.add(self.tar_files)
        self.tar_output = QLineEdit()
        self.tar_output.setPlaceholderText(t("build.output_tar"))
        card.add(path_row(self.tar_output, lambda: self.save_file(self.tar_output, file_filter="TAR (*.tar);;All files (*)")))
        build = theme.make_button(t("build.build_tar"), "filled", "▶")
        build.clicked.connect(self._build_tar)
        card.add(build)
        self.tar_status = muted("")
        card.add(self.tar_status)
        layout.addWidget(card)
        layout.addStretch(1)
        return page

    def _build_image_page(self) -> QWidget:
        t = self.t
        page = QWidget()
        layout = QVBoxLayout(page)
        layout.setContentsMargins(8, 8, 8, 8)
        card = Card()
        card.add(SectionHeader(t("build.partition_section"), glyph="◫"))
        self.image_source = QLineEdit()
        self.image_source.setPlaceholderText(t("build.partition_source"))
        card.add(path_row(self.image_source, lambda: self.browse_dir(self.image_source)))
        row = QHBoxLayout()
        self.image_fs = QComboBox()
        self.image_fs.addItems(["erofs", "ext4", "f2fs"])
        self.image_label = QLineEdit("system")
        self.image_label.setPlaceholderText(t("build.label"))
        row.addWidget(QLabel(t("build.fs")))
        row.addWidget(self.image_fs)
        row.addWidget(self.image_label, 1)
        card.add_layout(row)
        self.image_output = QLineEdit()
        self.image_output.setPlaceholderText(t("build.partition_image"))
        card.add(path_row(self.image_output, lambda: self.save_file(self.image_output, file_filter="Images (*.img);;All files (*)")))
        build = theme.make_button(t("build.build_partition"), "filled", "⚙")
        build.clicked.connect(self._build_image)
        card.add(build)
        self.image_status = muted("")
        card.add(self.image_status)
        layout.addWidget(card)
        layout.addStretch(1)
        return page

    # ---------------- build actions ----------------
    def _fill_images(self) -> None:
        project = self.state.current_project
        if project is None:
            self.state.toast(self.t("dashboard.no_projects"))
            return
        images: List[str] = []
        for folder in (project.work_dir, project.output_dir):
            if folder.exists():
                images.extend(str(p) for p in sorted(folder.rglob("*.img"))[:64])
        self.zip_images.setPlainText("\n".join(dict.fromkeys(images)))
        if not images:
            self.state.toast(self.t("modern.no_images"))

    def _build_zip(self) -> None:
        images = _lines(self.zip_images)
        output = self.zip_output.text().strip()
        if not images:
            self.state.toast(self.t("build.images_required"))
            return
        if not output:
            self.state.toast(self.t("build.partition_required"))
            return
        self.state.set_status(self.t("build.building_zip"))
        self.state.set_progress(0.1)

        def done(result, error):
            self.state.set_progress(0.0 if error else 1.0)
            if self.report_done(error, self.t("build.zip_done")):
                self.state.toast(f"{self.t('build.zip_done')}: {result.get('output', output)}")

        self.run_bg(self.state.builder.build_flashable_zip, output, images, done=done)

    def _build_tar(self) -> None:
        files = _lines(self.tar_files)
        output = self.tar_output.text().strip()
        if not files:
            self.state.toast(self.t("build.images_required"))
            return
        if not output:
            self.state.toast(self.t("build.partition_required"))
            return
        self.state.set_status(self.t("build.building_tar"))

        def done(result, error):
            if self.report_done(error, self.t("build.tar_done")):
                self.tar_status.setText(f"{self.t('build.tar_done')}: {result.get('output', output)}")

        self.run_bg(self.state.builder.build_tar, output, files, done=done)

    def _build_image(self) -> None:
        source = self.image_source.text().strip()
        output = self.image_output.text().strip()
        if not source or not output:
            self.state.toast(self.t("build.partition_required"))
            return
        self.state.set_status(self.t("build.building_partition"))

        def done(result, error):
            if self.report_done(error, self.t("build.partition_done")):
                self.image_status.setText(f"{self.t('build.partition_done')}: {result.get('output', output)}")

        self.run_bg(
            self.state.builder.build_partition_image,
            source,
            output,
            fs=self.image_fs.currentText(),
            label=self.image_label.text().strip(),
            done=done,
        )

    # =================================================================
    # Boot
    # =================================================================
    def _build_boot_tab(self) -> QWidget:
        t = self.t
        page = QWidget()
        layout = QVBoxLayout(page)
        layout.setContentsMargins(8, 8, 8, 8)
        layout.setSpacing(6)

        card = Card(padding=8)
        card.add(SectionHeader(t("boot.operations"), glyph="◈"))
        boot_paths_row = QHBoxLayout()
        boot_paths_row.setContentsMargins(0, 0, 0, 0)
        boot_paths_row.setSpacing(8)
        self.boot_image = QLineEdit()
        self.boot_image.setPlaceholderText(t("boot.image"))
        boot_paths_row.addWidget(self.boot_image, 2)
        browse_boot_image = theme.make_button("…", "tonal")
        browse_boot_image.setFixedWidth(44)
        browse_boot_image.clicked.connect(lambda _=False: self.browse_file(self.boot_image))
        boot_paths_row.addWidget(browse_boot_image)
        self.boot_unpack = QLineEdit()
        self.boot_unpack.setPlaceholderText(t("boot.unpack_dir"))
        boot_paths_row.addWidget(self.boot_unpack, 2)
        browse_boot_unpack = theme.make_button("…", "tonal")
        browse_boot_unpack.setFixedWidth(44)
        browse_boot_unpack.clicked.connect(lambda _=False: self.browse_dir(self.boot_unpack))
        boot_paths_row.addWidget(browse_boot_unpack)
        self.boot_output = QLineEdit()
        self.boot_output.setPlaceholderText(t("boot.output_image"))
        boot_paths_row.addWidget(self.boot_output, 2)
        browse_boot_output = theme.make_button("…", "tonal")
        browse_boot_output.setFixedWidth(44)
        browse_boot_output.clicked.connect(lambda _=False: self.save_file(self.boot_output, file_filter="Images (*.img);;All files (*)"))
        boot_paths_row.addWidget(browse_boot_output)
        card.add_layout(boot_paths_row)

        buttons = QHBoxLayout()
        unpack = theme.make_button(t("boot.unpack"), "filled", "⇩")
        unpack.clicked.connect(self._boot_unpack)
        repack = theme.make_button(t("boot.repack"), "tonal", "⇧")
        repack.clicked.connect(self._boot_repack)
        patch = theme.make_button(t("boot.patch_verity"), "outlined", "⚙")
        patch.clicked.connect(self._boot_patch)
        for button in (unpack, repack, patch):
            button.setFixedHeight(32)
            buttons.addWidget(button)
        buttons.addStretch(1)
        card.add_layout(buttons)
        self.boot_status = muted("")
        card.add(self.boot_status)
        layout.addWidget(card)

        fstab_card = Card(padding=8)
        fstab_card.add(SectionHeader("fstab", t("boot.hint"), glyph="≡"))
        self.fstab_list = QListWidget()
        self.fstab_list.setMinimumHeight(96)
        fstab_card.add(self.fstab_list)
        find = theme.make_button(t("common.refresh"), "outlined", "⌕")
        find.setFixedHeight(32)
        find.clicked.connect(self._find_fstabs)
        fstab_card.add(find)
        self.boot_result = read_only_text(96)
        fstab_card.add(self.boot_result)
        layout.addWidget(fstab_card)
        layout.addStretch(1)
        return page

    def _build_avb_tab(self) -> QWidget:
        t = self.t
        page = QWidget()
        layout = QVBoxLayout(page)
        layout.setContentsMargins(8, 8, 8, 8)
        layout.setSpacing(6)

        avb_card = Card(padding=8)
        avb_card.add(SectionHeader(t("avb.title"), glyph="◆"))

        avb_main_row = QHBoxLayout()
        avb_main_row.setContentsMargins(0, 0, 0, 0)
        avb_main_row.setSpacing(8)

        self.avb_image = QLineEdit()
        self.avb_image.setPlaceholderText(t("avb.image"))
        avb_main_row.addWidget(self.avb_image, 2)
        browse_avb_image = theme.make_button("…", "tonal")
        browse_avb_image.setFixedWidth(44)
        browse_avb_image.clicked.connect(lambda _=False: self.browse_file(self.avb_image))
        avb_main_row.addWidget(browse_avb_image)

        self.avb_partition = QLineEdit("boot")
        self.avb_partition.setFixedWidth(110)
        self.avb_partition.setToolTip(t("avb.partition"))
        avb_main_row.addWidget(self.avb_partition)

        self.avb_key = QComboBox()
        self.avb_key.currentIndexChanged.connect(lambda *_a: self._update_avb_gauge())
        self.avb_key.setToolTip(t("avb.key"))
        avb_main_row.addWidget(self.avb_key, 1)

        self.avb_rollback = QSpinBox()
        self.avb_rollback.setRange(0, 2147483647)
        self.avb_rollback.setFixedWidth(96)
        self.avb_rollback.setToolTip(t("avb.rollback"))
        avb_main_row.addWidget(self.avb_rollback)

        avb_card.add_layout(avb_main_row)

        avb_flags_row = QHBoxLayout()
        avb_flags_row.setContentsMargins(0, 0, 0, 0)
        avb_flags_row.setSpacing(12)
        self.avb_disable_verification = QCheckBox("flag1 · verificação")
        self.avb_disable_verification.setChecked(True)
        self.avb_disable_verification.toggled.connect(lambda *_a: self._update_avb_gauge())
        self.avb_disable_verification.setToolTip(t("avb.disable_verification"))
        self.avb_disable_verification.setStyleSheet("font-size: 11px;")
        avb_flags_row.addWidget(self.avb_disable_verification)
        self.avb_disable_hashtree = QCheckBox("flag2 · hashtree")
        self.avb_disable_hashtree.toggled.connect(lambda *_a: self._update_avb_gauge())
        self.avb_disable_hashtree.setToolTip(t("avb.disable_hashtree"))
        self.avb_disable_hashtree.setStyleSheet("font-size: 11px;")
        avb_flags_row.addWidget(self.avb_disable_hashtree)
        avb_flags_row.addStretch(1)
        avb_card.add_layout(avb_flags_row)

        self.avb_output = QLineEdit()
        self.avb_output.setPlaceholderText(t("avb.output"))
        avb_card.add(path_row(self.avb_output, lambda: self.save_file(self.avb_output, file_filter="Images (*.img);;All files (*)")))

        avb_buttons = QHBoxLayout()
        avb_buttons.setContentsMargins(0, 0, 0, 0)
        avb_buttons.setSpacing(8)
        avb_info = theme.make_button(t("avb.info"), "outlined", "⌕")
        avb_info.clicked.connect(self._avb_info)
        avb_make = theme.make_button(t("avb.make_vbmeta"), "filled", "⚿")
        avb_make.clicked.connect(self._avb_make_vbmeta)
        avb_hash = theme.make_button(t("avb.hash_footer"), "tonal", "#")
        avb_hash.clicked.connect(self._avb_hash_footer)
        avb_tree = theme.make_button(t("avb.hashtree_footer"), "tonal", "🌳")
        avb_tree.clicked.connect(self._avb_hashtree_footer)
        for btn in (avb_info, avb_make, avb_hash, avb_tree):
            btn.setFixedHeight(30)
            avb_buttons.addWidget(btn)
        avb_buttons.addStretch(1)
        avb_card.add_layout(avb_buttons)
        self.avb_gauge = CircularHudGauge("AVB2 STATUS", "—", "--", 0, "#A855F7")
        avb_card.add(self.avb_gauge)
        self.avb_result = read_only_text(72)
        avb_card.add(self.avb_result)
        avb_card.add(hint(t("avb.hint")))
        layout.addWidget(avb_card)
        layout.addStretch(1)
        return page

    def _boot_unpack(self) -> None:
        image = self.boot_image.text().strip()
        out = self.boot_unpack.text().strip()
        if not image or not out:
            self.state.toast(self.t("boot.required"))
            return
        self.state.set_status(self.t("boot.unpacking"))

        def done(result, error):
            if self.report_done(error, self.t("boot.unpack_done")):
                self.boot_status.setText(f"{self.t('boot.unpack_done')}: {result.get('output', out)}")
                self._find_fstabs()

        self.run_bg(self.state.boot.unpack, image, out, done=done)

    def _boot_repack(self) -> None:
        unpack = self.boot_unpack.text().strip()
        output = self.boot_output.text().strip()
        if not unpack or not output:
            self.state.toast(self.t("boot.required_repack"))
            return
        self.state.set_status(self.t("boot.repacking"))

        def done(result, error):
            if self.report_done(error, self.t("boot.repack_done")):
                self.boot_status.setText(f"{self.t('boot.repack_done')}: {result.get('output', output)}")

        self.run_bg(self.state.boot.repack, unpack, output, done=done)

    def _find_fstabs(self) -> None:
        unpack = self.boot_unpack.text().strip()
        self.fstab_list.clear()
        if not unpack or not Path(unpack).exists():
            return
        try:
            for path in self.state.boot.find_fstab_files(unpack):
                self.fstab_list.addItem(path)
        except Exception as exc:
            self.boot_status.setText(str(exc))

    def _boot_patch(self) -> None:
        unpack = self.boot_unpack.text().strip()
        if not unpack:
            self.state.toast(self.t("boot.required_patch"))
            return
        self.state.set_status(self.t("boot.patching"))

        def work():
            fstabs = self.state.boot.find_fstab_files(unpack)
            if not fstabs:
                raise RuntimeError(self.t("boot.fstab_none"))
            return [self.state.boot.patch_fstab_remove_verity(path) for path in fstabs]

        def done(result, error):
            if error:
                self.boot_status.setText(str(error))
                self.state.toast(str(error))
                return
            self.boot_status.setText(f"{self.t('boot.patch_done')}: {len(result)}")
            self.state.toast(self.t("boot.patch_done"))
            self.boot_result.setPlainText(
                "\n".join(f"{item.get('file')}: {item.get('changed_lines')} lines" for item in result)
            )
            self._find_fstabs()

        self.run_bg(work, done=done)

    # =================================================================
    # AVB2 / vbmeta
    # =================================================================
    def _populate_avb_keys(self) -> None:
        self.avb_key.clear()
        self.avb_key.addItem(self.t("avb.default_key"), "")
        for key in self.state.avb.available_keys():
            self.avb_key.addItem(key.name, str(key))
        self._update_avb_gauge()

    def _update_avb_gauge(self) -> None:
        if not hasattr(self, "avb_gauge"):
            return
        tool_ok = self.state.binaries.resolve("avbtool").exists
        flags = avb_flags(
            self.avb_disable_verification.isChecked(),
            self.avb_disable_hashtree.isChecked(),
        )
        algo = self.state.avb.algorithm_for_key(self._avb_key_path())
        self.avb_gauge.set_value(
            100 if tool_ok else 0,
            "OK" if tool_ok else "--",
            f"{algo} // FLAGS={flags}",
        )

    def _avb_key_path(self) -> Optional[Path]:
        data = self.avb_key.currentData()
        return Path(str(data)) if data else None

    def _avb_kwargs(self) -> dict:
        key = self._avb_key_path()
        return {
            "key": key,
            "algorithm": self.state.avb.algorithm_for_key(key),
            "rollback_index": int(self.avb_rollback.value()),
            "disable_verification": self.avb_disable_verification.isChecked(),
            "disable_hashtree": self.avb_disable_hashtree.isChecked(),
        }

    def _avb_target_image(self) -> str:
        return self.avb_image.text().strip() or self.boot_image.text().strip()

    def _avb_info(self) -> None:
        image = self._avb_target_image()
        if not image:
            self.state.toast(self.t("avb.image_required"))
            return
        self.state.set_status(self.t("avb.inspecting"))

        def done(result, error):
            if error:
                self.avb_result.setPlainText(str(error))
                self.state.toast(str(error))
                return
            self.state.set_status(self.t("avb.info_done"))
            lines = [f"{k}: {v}" for k, v in (result.get("fields") or {}).items()]
            if result.get("descriptors"):
                lines.append("")
                lines.append("Descriptors:")
                lines.extend(f"  {d}" for d in result["descriptors"])
            self.avb_result.setPlainText("\n".join(lines) or str(result.get("raw", "")))

        self.run_bg(self.state.avb.info_image, image, done=done)

    def _avb_make_vbmeta(self) -> None:
        output = self.avb_output.text().strip()
        if not output:
            self.state.toast(self.t("avb.output_required"))
            return
        image = self._avb_target_image()
        descriptors = [image] if image else []
        self.state.set_status(self.t("avb.building_vbmeta"))

        def done(result, error):
            if self.report_done(error, self.t("avb.vbmeta_done")):
                self.avb_result.setPlainText(
                    f"{result.get('output', output)}\nflags={result.get('flags')}"
                )

        self.run_bg(
            self.state.avb.make_vbmeta,
            output,
            descriptor_images=descriptors,
            done=done,
            **self._avb_kwargs(),
        )

    def _avb_footer(self, hashtree: bool) -> None:
        image = self._avb_target_image()
        partition = self.avb_partition.text().strip()
        if not image or not partition:
            self.state.toast(self.t("avb.footer_required"))
            return
        self.state.set_status(self.t("avb.signing"))
        fn = self.state.avb.add_hashtree_footer if hashtree else self.state.avb.add_hash_footer

        def done(result, error):
            if self.report_done(error, self.t("avb.footer_done")):
                self.avb_result.setPlainText(str(result.get("image", image)))

        self.run_bg(fn, image, partition, done=done, **self._avb_kwargs())

    def _avb_hash_footer(self) -> None:
        self._avb_footer(hashtree=False)

    def _avb_hashtree_footer(self) -> None:
        self._avb_footer(hashtree=True)

    # =================================================================
    # Defaults
    # =================================================================
    def _apply_project_defaults(self) -> None:
        project = self.state.current_project
        if project is None:
            return
        self.zip_output.setText(str(project.output_dir / "MalumaKitchenIceCream-flashable.zip"))
        self.tar_output.setText(str(project.output_dir / "MalumaKitchenIceCream.tar"))
        self.image_source.setText(str(project.work_dir / "system"))
        self.image_output.setText(str(project.output_dir / "system.new.img"))
        self.boot_unpack.setText(str(project.work_dir / "boot_unpacked"))
        self.boot_output.setText(str(project.output_dir / "new-boot.img"))
        self.avb_output.setText(str(project.output_dir / "vbmeta.img"))

    def on_show(self) -> None:
        self._apply_project_defaults()

    def on_project_changed(self) -> None:
        self._apply_project_defaults()
