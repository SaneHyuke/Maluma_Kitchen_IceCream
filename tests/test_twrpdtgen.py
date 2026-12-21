"""Tests for the TWRP device tree generation helpers."""
from __future__ import annotations

import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from core import device_tree


class TwrpImageTests(unittest.TestCase):
    def test_prefers_recovery_image(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            dump = Path(tmp)
            (dump / "recovery.img").write_bytes(b"recovery")
            (dump / "boot.img").write_bytes(b"boot")
            self.assertEqual(device_tree._find_twrp_image(dump), dump / "recovery.img")

    def test_falls_back_to_boot_image(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            dump = Path(tmp)
            (dump / "boot.img").write_bytes(b"boot")
            self.assertEqual(device_tree._find_twrp_image(dump), dump / "boot.img")

    def test_accepts_explicit_image_file(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            image = Path(tmp) / "recovery.img"
            image.write_bytes(b"recovery")
            self.assertEqual(device_tree._find_twrp_image(image), image)

    def test_returns_none_without_image(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            self.assertIsNone(device_tree._find_twrp_image(Path(tmp)))


class TwrpGenerateTests(unittest.TestCase):
    def test_generates_and_normalizes_tree(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            dump = root / "dump"
            dump.mkdir()
            (dump / "recovery.img").write_bytes(b"fake-recovery")
            out = root / "twrp"
            calls = {}

            def fake_run(cmd, *, cwd=None, env=None, log_cb=None):
                calls["cmd"] = cmd
                calls["cwd"] = cwd
                # Simulate twrpdtgen output: <out>/<manufacturer>/<codename>
                dt = out / "samsung" / "xcover5"
                dt.mkdir(parents=True)
                (dt / "BoardConfig.mk").write_text(
                    "DEVICE_PATH := device/samsung/xcover5\n", encoding="utf-8"
                )
                (dt / "device.mk").write_text(
                    "LOCAL_PATH := device/samsung/xcover5\n", encoding="utf-8"
                )
                (dt / "extract-files.sh").write_text("#!/bin/sh\n", encoding="utf-8")
                return subprocess.CompletedProcess(cmd, 0, "", "")

            with mock.patch.object(
                device_tree, "_is_twrpdtgen_installed", return_value=True
            ), mock.patch.object(device_tree, "_run_stream", side_effect=fake_run):
                res = device_tree.generate_twrp_device_tree(
                    dump, out, auto_install=False
                )

            expected = out / "device" / "samsung" / "xcover5"
            self.assertEqual(Path(res.device_tree_dir), expected)
            self.assertEqual(res.vendor, "samsung")
            self.assertEqual(res.codename, "xcover5")
            self.assertTrue((expected / "BoardConfig.mk").is_file())
            cmd = calls["cmd"]
            self.assertEqual(cmd[:3], [device_tree._python_exe(), "-m", "twrpdtgen"])
            self.assertIn(str(dump / "recovery.img"), cmd)
            self.assertIn("-o", cmd)


if __name__ == "__main__":
    unittest.main()
