"""Tests for the Android APK native ABI verifier."""
from __future__ import annotations

import sys
import tempfile
import unittest
import zipfile
from pathlib import Path
from unittest import mock

REPO_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO_ROOT))
sys.path.insert(0, str(REPO_ROOT / "scripts"))

import verify_android_apk


def _fake_elf_apk(members: dict[str, bytes]) -> tempfile.TemporaryDirectory:
    tmp = tempfile.TemporaryDirectory()
    apk = Path(tmp.name) / "app.apk"
    with zipfile.ZipFile(apk, "w") as archive:
        for name, payload in members.items():
            archive.writestr(f"lib/arm64-v8a/{name}", payload)
    return tmp


class ParseReadelfTests(unittest.TestCase):
    def test_parse_needed(self) -> None:
        output = (
            " 0x0000000000000001 (NEEDED)             Shared library: "
            "[libpyside6.abi3.so]\n"
            " 0x0000000000000001 (NEEDED)             Shared library: "
            "[libpython3.14.so]\n"
        )
        self.assertEqual(
            verify_android_apk.parse_needed(output),
            ["libpyside6.abi3.so", "libpython3.14.so"],
        )

    def test_parse_load_alignments(self) -> None:
        output = (
            "  LOAD           0x000000 0x0000000000000000 0x0000000000000000 "
            "0x1bb804 0x1bb804 R   0x4000\n"
            "  LOAD           0x1bb810 0x00000000001bf810 0x00000000001bf810 "
            "0x1f6ec0 0x1f6ec0 R E 0x4000\n"
            "  DYNAMIC        0x1c0000 0x00000000001c0000 0x00000000001c0000\n"
        )
        self.assertEqual(
            verify_android_apk.parse_load_alignments(output), [0x4000, 0x4000]
        )


class VerifyApkTests(unittest.TestCase):
    def _run(self, members: dict[str, bytes], readelf_outputs: dict[tuple[str, str], str]):
        tmp = _fake_elf_apk(members)
        self.addCleanup(tmp.cleanup)

        def fake_readelf(args):
            flag, path = args[0], args[1]
            name = Path(path).name
            return readelf_outputs.get((flag, name), "")

        with mock.patch.object(
            verify_android_apk, "_run_readelf", side_effect=fake_readelf
        ):
            return verify_android_apk.verify_apk(
                Path(tmp.name) / "app.apk"
            )

    def test_detects_libpython_mismatch(self) -> None:
        members = {
            "QtCore.abi3.so": b"\x7fELFqt",
            "libpython3.14.so": b"\x7fELFpy",
            # p4a ships libpybundle.so as a compressed tar, not an ELF file.
            "libpybundle.so": b"\x1f\x8bnotelf",
        }
        outputs = {
            ("-dW", "QtCore.abi3.so"): (
                " 0x0000000000000001 (NEEDED) Shared library: [libpython3.11.so]\n"
                " 0x0000000000000001 (NEEDED) Shared library: [libc.so]\n"
            ),
            ("-lW", "QtCore.abi3.so"): "  LOAD 0x0 0x0 0x0 0x10 0x10 R 0x4000\n",
            ("-lW", "libpython3.14.so"): "  LOAD 0x0 0x0 0x0 0x10 0x10 R 0x4000\n",
        }
        errors = self._run(members, outputs)
        self.assertTrue(
            any("libpython3.11.so" in e and "libpython3.14.so" in e for e in errors),
            errors,
        )

    def test_accepts_matching_python(self) -> None:
        members = {
            "QtCore.abi3.so": b"\x7fELFqt",
            "libpython3.14.so": b"\x7fELFpy",
            "libextra.so": b"\x7fELFextra",
        }
        outputs = {
            ("-dW", "QtCore.abi3.so"): (
                " 0x0000000000000001 (NEEDED) Shared library: [libpython3.14.so]\n"
                " 0x0000000000000001 (NEEDED) Shared library: [libextra.so]\n"
                " 0x0000000000000001 (NEEDED) Shared library: [libc.so]\n"
            ),
            ("-lW", "QtCore.abi3.so"): "  LOAD 0x0 0x0 0x0 0x10 0x10 R 0x4000\n",
            ("-lW", "libpython3.14.so"): "  LOAD 0x0 0x0 0x0 0x10 0x10 R 0x4000\n",
            ("-lW", "libextra.so"): "  LOAD 0x0 0x0 0x0 0x10 0x10 R 0x4000\n",
        }
        self.assertEqual(self._run(members, outputs), [])

    def test_detects_missing_non_system_library(self) -> None:
        members = {
            "QtCore.abi3.so": b"\x7fELFqt",
            "libpython3.14.so": b"\x7fELFpy",
        }
        outputs = {
            ("-dW", "QtCore.abi3.so"): (
                " 0x0000000000000001 (NEEDED) Shared library: [libpython3.14.so]\n"
                " 0x0000000000000001 (NEEDED) Shared library: [libmissing.so]\n"
            ),
        }
        errors = self._run(members, outputs)
        self.assertTrue(any("libmissing.so" in e for e in errors), errors)


if __name__ == "__main__":
    unittest.main()
