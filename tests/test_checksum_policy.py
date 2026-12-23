"""Política de SHA-256 nos downloads de binários (core.binary_manager)."""
from __future__ import annotations

import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from core.binary_manager import BinaryManager, checksum_policy


class ChecksumPolicyTests(unittest.TestCase):
    def test_present_sha_is_allowed_without_warning(self) -> None:
        expected, ok, reason = checksum_policy("avbtool", {"sha256": "abcdef"})
        self.assertTrue(ok)
        self.assertEqual(expected, "abcdef")
        self.assertIsNone(reason)

    def test_strict_missing_sha_without_optout_is_rejected(self) -> None:
        expected, ok, reason = checksum_policy("magictool", {"url": "https://x/y"}, strict=True)
        self.assertFalse(ok)
        self.assertIn("sha256", reason)

    def test_strict_optout_is_allowed_and_carries_note(self) -> None:
        expected, ok, reason = checksum_policy(
            "apksigner",
            {"url": "https://x/y", "require_checksum": False, "note": "jar grande do build-tools"},
            strict=True,
        )
        self.assertTrue(ok)
        self.assertIn("build-tools", reason)

    def test_non_strict_missing_sha_warns_but_allows(self) -> None:
        _, ok, reason = checksum_policy("magictool", {"url": "https://x/y"}, strict=False)
        self.assertTrue(ok)
        self.assertIn("SHA-256", reason)

    def test_strict_download_rejects_before_network(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            manager = BinaryManager(base_dir=Path(td))
            with self.assertRaises(ValueError):
                manager.download_tool(
                    "magictool",
                    {"url": "http://127.0.0.1:9/tool"},
                    strict_checksum=True,
                )


if __name__ == "__main__":
    unittest.main()
