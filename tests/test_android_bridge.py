"""Tests for core/android_bridge.py: root / shizuku / no-root detection."""
from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from core import android_bridge


def test_get_storage_status_has_required_keys() -> None:
    status = android_bridge.get_storage_status()
    for key in (
        "is_android", "has_root", "has_shizuku", "has_adb",
        "root_method", "root_verified", "su_path", "su_version",
        "shizuku_source", "storage_readable", "storage_writable", "suggested_base",
    ):
        assert key in status, f"chave ausente: {key}"
    assert status["root_method"] in ("none", "magisk", "aosp_su")


def test_root_status_shape() -> None:
    status = android_bridge.root_status()
    assert status["verified"] in (True, False)
    assert status["method"] in ("none", "magisk", "aosp_su")


def test_shizuku_status_shape() -> None:
    status = android_bridge.shizuku_status()
    assert status["available"] in (True, False)
    assert status["source"] in (None, "cli", "app")


def test_adb_status_shape() -> None:
    status = android_bridge.adb_status()
    assert status["available"] in (True, False)
    assert isinstance(status["devices"], int)


def test_run_privileged_fallback() -> None:
    # Em desktop, run_privileged deve cair em execução normal (mesmo com prefer="su").
    proc = android_bridge.run_privileged(["echo", "ok"], prefer="su")
    assert proc.returncode == 0
    assert "ok" in (proc.stdout or "")


def test_request_note_is_text() -> None:
    note = android_bridge.request_android_storage_permission_note()
    assert isinstance(note, str) and len(note) > 0
