"""Device / Vendor Tree generation (aospdtgen + extract-files)."""
from __future__ import annotations

import logging
import os
import subprocess
import sys
from pathlib import Path
from typing import Optional

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QCheckBox,
    QComboBox,
    QGridLayout,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QProgressBar,
    QVBoxLayout,
    QWidget,
)

from .. import theme
from ..widgets import Card, SectionHeader, hint, muted, path_row, wrap_scroll
from .base_view import BaseView

from core.device_tree import (
    extract_kernel_device_tree,
    extract_vendor_blobs,
    generate_device_tree,
    generate_twrp_device_tree,
    prepare_dump_dir,
)


def _open_folder(path: str) -> None:
    p = Path(path)
    p.mkdir(parents=True, exist_ok=True)
    target = str(p)
    if sys.platform.startswith("linux"):
        subprocess.Popen(["xdg-open", target])
    elif sys.platform == "darwin":
        subprocess.Popen(["open", target])
    elif os.name == "nt":
        os.startfile(target)  # type: ignore[attr-defined]
    else:
        subprocess.Popen(["xdg-open", target])


class DeviceTreeView(BaseView):
    view_key = "device_tree"

    def __init__(self, state, parent: Optional[QWidget] = None):
        super().__init__(state, parent)
        self._busy = False
        self._last_device_tree_dir = ""
        self._last_vendor_tree_dir = ""
        self._last_twrp_tree_dir = ""
        self._build()
        self.on_project_changed()

    def _build(self) -> None:
        t = self.t
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(6)

        content = QWidget()
        column = QVBoxLayout(content)
        column.setContentsMargins(8, 8, 8, 8)
        column.setSpacing(6)

        column.addWidget(SectionHeader(t("dt.title"), glyph="⌬", big=True))
        column.addWidget(muted(t("dt.subtitle")))

        # --- Source ---
        source_card = Card()
        source_card.add(SectionHeader(t("dt.source"), glyph="▤"))

        grid = QGridLayout()
        grid.setHorizontalSpacing(8)
        grid.setVerticalSpacing(6)

        grid.addWidget(QLabel(t("dt.source_mode")), 0, 0)
        self.source_combo = QComboBox()
        self.source_combo.addItem(t("dt.source_project_work"), "project")
        self.source_combo.addItem(t("dt.source_external"), "external")
        self.source_combo.currentIndexChanged.connect(self._on_source_changed)
        grid.addWidget(self.source_combo, 0, 1)

        grid.addWidget(QLabel(t("dt.dump_path")), 1, 0)
        self.dump_path = QLineEdit()
        self.dump_path.setPlaceholderText(t("dt.dump_path_placeholder"))
        self.dump_browse = path_row(
            self.dump_path,
            lambda: self.browse_dir(self.dump_path, t("dt.select_dump")),
        )
        grid.addWidget(self.dump_browse, 1, 1)
        source_card.add_layout(grid)

        self.source_hint = hint(t("dt.source_hint"))
        source_card.add(self.source_hint)
        column.addWidget(source_card)

        # --- Options ---
        opts_card = Card()
        opts_card.add(SectionHeader(t("dt.options"), glyph="⚙"))

        self.chk_device_tree = QCheckBox(t("dt.opt_device_tree"))
        self.chk_device_tree.setChecked(True)
        opts_card.add(self.chk_device_tree)

        self.chk_twrp_tree = QCheckBox(t("dt.opt_twrp_tree"))
        self.chk_twrp_tree.setChecked(False)
        self.chk_twrp_tree.setToolTip(t("dt.opt_twrp_hint"))
        opts_card.add(self.chk_twrp_tree)

        self.chk_vendor_blobs = QCheckBox(t("dt.opt_vendor_blobs"))
        self.chk_vendor_blobs.setChecked(True)
        opts_card.add(self.chk_vendor_blobs)

        self.chk_product_odm = QCheckBox(t("dt.opt_product_odm"))
        self.chk_product_odm.setChecked(False)
        opts_card.add(self.chk_product_odm)

        self.chk_kernel_dt = QCheckBox(t("dt.opt_kernel_dt"))
        self.chk_kernel_dt.setChecked(False)
        opts_card.add(self.chk_kernel_dt)

        opts_card.add(hint(t("dt.options_hint")))
        column.addWidget(opts_card)

        # --- Actions ---
        action_card = Card()
        action_card.add(SectionHeader(t("dt.actions"), glyph="▶"))

        row = QHBoxLayout()
        row.setSpacing(8)
        self.generate_btn = theme.make_button(t("dt.generate"), "filled", "⚙")
        self.generate_btn.clicked.connect(self._start_generation)
        row.addWidget(self.generate_btn)

        self.open_device_btn = theme.make_button(t("dt.open_device_out"), "tonal", "📁")
        self.open_device_btn.clicked.connect(self._open_device_output)
        row.addWidget(self.open_device_btn)

        self.open_vendor_btn = theme.make_button(t("dt.open_vendor_out"), "tonal", "📁")
        self.open_vendor_btn.clicked.connect(self._open_vendor_output)
        row.addWidget(self.open_vendor_btn)

        self.open_twrp_btn = theme.make_button(t("dt.open_twrp_out"), "tonal", "📁")
        self.open_twrp_btn.clicked.connect(self._open_twrp_output)
        row.addWidget(self.open_twrp_btn)
        row.addStretch(1)
        action_card.add_layout(row)

        self.progress = QProgressBar()
        self.progress.setRange(0, 100)
        self.progress.setValue(0)
        self.progress.setTextVisible(False)
        self.progress.setFixedHeight(6)
        action_card.add(self.progress)

        self.status_label = muted(t("dt.ready"))
        action_card.add(self.status_label)

        self.result_label = QLabel("")
        self.result_label.setObjectName("Muted")
        self.result_label.setWordWrap(True)
        self.result_label.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        action_card.add(self.result_label)
        column.addWidget(action_card)

        column.addStretch(1)
        layout.addWidget(wrap_scroll(content))

    # ---------------- state ----------------
    def _on_source_changed(self) -> None:
        mode = self.source_combo.currentData()
        external = mode == "external"
        self.dump_path.setEnabled(external)
        if hasattr(self, "dump_browse"):
            self.dump_browse.setEnabled(external)
        self._sync_default_paths()

    def _sync_default_paths(self) -> None:
        mode = self.source_combo.currentData() if hasattr(self, "source_combo") else "project"
        if mode != "external":
            project = self.state.current_project
            self.dump_path.setPlaceholderText(str(project.work_dir) if project else self.t("dt.no_project"))
            if not self.dump_path.text().strip() or not Path(self.dump_path.text().strip()).exists():
                # don't force overwrite user text; only show hint via placeholder
                pass
        else:
            self.dump_path.setPlaceholderText(self.t("dt.dump_path_placeholder"))

    def on_project_changed(self) -> None:
        self._sync_default_paths()
        if not self._busy:
            project = self.state.current_project
            if project:
                self.status_label.setText(self.t("dt.ready_project", name=project.name))
            else:
                self.status_label.setText(self.t("dt.ready"))

    # ---------------- actions ----------------
    def _set_busy(self, busy: bool, status: str = "") -> None:
        self._busy = busy
        self.generate_btn.setEnabled(not busy)
        self.progress.setRange(0, 0 if busy else 100)
        if not busy:
            self.progress.setValue(100 if status else 0)
        if status:
            self.status_label.setText(status)
        self.state.set_progress(0.15 if busy else 1.0)

    def _resolve_dump_dir(self) -> Path:
        mode = self.source_combo.currentData()
        project = self.state.current_project
        if mode == "external":
            raw = self.dump_path.text().strip()
            if not raw:
                raise ValueError(self.t("dt.error_no_dump"))
            p = Path(raw).expanduser()
            if not p.exists():
                raise FileNotFoundError(self.t("dt.error_dump_missing", path=str(p)))
            return p

        if project is None:
            raise ValueError(self.t("dt.error_no_project"))
        return Path(project.work_dir)

    def _start_generation(self) -> None:
        if self._busy:
            return
        do_dt = self.chk_device_tree.isChecked()
        do_twrp = self.chk_twrp_tree.isChecked()
        do_vendor = self.chk_vendor_blobs.isChecked()
        do_kernel = self.chk_kernel_dt.isChecked()
        if not do_dt and not do_twrp and not do_vendor and not do_kernel:
            self.state.toast(self.t("dt.error_choose_action"))
            return

        try:
            dump_dir = self._resolve_dump_dir()
        except Exception as exc:
            self.state.toast(str(exc))
            self.status_label.setText(str(exc))
            return

        project = self.state.current_project
        include_product_odm = self.chk_product_odm.isChecked()
        source_mode = str(self.source_combo.currentData() or "project")

        # Output base: prefer project output when using project; else next to dump.
        if project is not None:
            base_out = Path(project.output_dir)
            work_project = project
        else:
            # External dump mode without project: use dump parent/output
            base_out = dump_dir.parent / "maluma_device_tree_output"
            work_project = None

        device_out = base_out / "device"
        vendor_out = base_out / "vendor"
        twrp_out = base_out / "twrp"

        self._last_device_tree_dir = str(device_out)
        self._last_vendor_tree_dir = str(vendor_out)
        self._last_twrp_tree_dir = str(twrp_out)
        self.result_label.setText("")

        self._set_busy(True, self.t("dt.running"))
        self.state.log(f"=== {self.t('dt.title')} ===", logging.INFO)
        self.state.log(f"Dump: {dump_dir}", logging.INFO)

        def job():
            result_device_dir = ""
            result_vendor_dir = ""
            result_twrp_dir = ""
            vendor = ""
            codename = ""
            effective_dump = dump_dir

            # Prepare dump (normalize layout) when using project work dir.
            if work_project is not None and source_mode != "external":
                effective_dump = prepare_dump_dir(
                    work_project,
                    include_product_odm=include_product_odm,
                )
            else:
                # For external dumps, still do a light sanity log.
                self.state.log(f"Usando dump externo: {effective_dump}", logging.INFO)

            dt_dir = None
            if do_dt:
                res = generate_device_tree(
                    effective_dump,
                    device_out,
                    auto_install=True,
                )
                dt_dir = Path(res.device_tree_dir)
                result_device_dir = str(dt_dir)
                vendor = res.vendor
                codename = res.codename
            else:
                # Try to locate an existing device tree to use for blob extraction.
                from core.device_tree import _find_device_tree_dir

                found = _find_device_tree_dir(device_out)
                if found:
                    dt_dir = found
                    result_device_dir = str(found)

            if do_twrp:
                twrp_res = generate_twrp_device_tree(
                    effective_dump,
                    twrp_out,
                    auto_install=True,
                )
                result_twrp_dir = str(Path(twrp_res.device_tree_dir))
                vendor = twrp_res.vendor or vendor
                codename = twrp_res.codename or codename

            if do_vendor:
                if dt_dir is None:
                    raise RuntimeError(self.t("dt.error_no_device_tree_for_vendor"))
                res2 = extract_vendor_blobs(
                    dt_dir,
                    effective_dump,
                    base_out,
                )
                result_vendor_dir = str(res2.vendor_tree_dir)
                vendor = res2.vendor or vendor
                codename = res2.codename or codename

            result_kernel_dir = ""
            if do_kernel:
                kres = extract_kernel_device_tree(
                    effective_dump,
                    base_out / "kernel_dt",
                )
                result_kernel_dir = str(kres.get("dtb_dir", base_out / "kernel_dt"))

            return {
                "device_tree_dir": result_device_dir,
                "vendor_tree_dir": result_vendor_dir,
                "twrp_tree_dir": result_twrp_dir,
                "kernel_dt_dir": result_kernel_dir,
                "vendor": vendor,
                "codename": codename,
                "device_out": str(device_out),
                "vendor_out": str(base_out / "vendor"),
                "twrp_out": str(twrp_out),
            }

        def done(result, error) -> None:
            self._set_busy(False, "")
            if error:
                self.state.log(f"[ERRO] {error}", logging.ERROR)
                self.status_label.setText(str(error))
                self.state.toast(str(error))
                return
            assert isinstance(result, dict)
            self._last_device_tree_dir = result.get("device_out") or self._last_device_tree_dir
            self._last_vendor_tree_dir = result.get("vendor_out") or self._last_vendor_tree_dir
            self._last_twrp_tree_dir = result.get("twrp_out") or self._last_twrp_tree_dir
            lines = [self.t("dt.done")]
            if result.get("vendor") or result.get("codename"):
                lines.append(f"{result.get('vendor', '')}/{result.get('codename', '')}")
            if result.get("device_tree_dir"):
                lines.append(f"Device: {result['device_tree_dir']}")
            if result.get("vendor_tree_dir"):
                lines.append(f"Vendor: {result['vendor_tree_dir']}")
            if result.get("twrp_tree_dir"):
                lines.append(f"TWRP: {result['twrp_tree_dir']}")
            if result.get("kernel_dt_dir"):
                lines.append(f"Kernel DT: {result['kernel_dt_dir']}")
            text = "\n".join(lines)
            self.result_label.setText(text)
            self.status_label.setText(self.t("dt.done"))
            self.state.toast(self.t("dt.done"))
            self.state.log(self.t("dt.done"), logging.INFO)

        self.run_bg(job, done=done)

    def _open_device_output(self) -> None:
        path = self._last_device_tree_dir
        if not path:
            project = self.state.current_project
            path = str(Path(project.output_dir) / "device") if project else ""
        if not path:
            self.state.toast(self.t("dt.error_no_output"))
            return
        try:
            _open_folder(path)
        except Exception as exc:
            self.state.toast(str(exc))

    def _open_vendor_output(self) -> None:
        path = self._last_vendor_tree_dir
        if not path:
            project = self.state.current_project
            path = str(Path(project.output_dir) / "vendor") if project else ""
        if not path:
            self.state.toast(self.t("dt.error_no_output"))
            return
        try:
            _open_folder(path)
        except Exception as exc:
            self.state.toast(str(exc))

    def _open_twrp_output(self) -> None:
        path = self._last_twrp_tree_dir
        if not path:
            project = self.state.current_project
            path = str(Path(project.output_dir) / "twrp") if project else ""
        if not path:
            self.state.toast(self.t("dt.error_no_output"))
            return
        try:
            _open_folder(path)
        except Exception as exc:
            self.state.toast(str(exc))
