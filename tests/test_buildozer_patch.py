"""Tests for the buildozer Android CI patch script."""
from __future__ import annotations

import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from scripts import patch_buildozer_android as patch


ANDROID_SOURCE = """    def _android_list_build_tools_versions(self):
        lines = []

        build_tools_versions = []

        for line in lines:
            version = package_name.split(';')[1]

            build_tools_versions.append(parse(version))

        return build_tools_versions
"""

DEFAULT_SPEC = """# (bool) If True, then skip trying to update the Android SDK
# This can be useful to avoid excess Internet downloads or save time
# android.skip_update = False

# (bool) If True, then automatically accept SDK license
"""


class PatchBuildozerTests(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = Path(tempfile.mkdtemp())
        self.target = self.tmp / "targets" / "android.py"
        self.target.parent.mkdir()
        self.target.write_text(ANDROID_SOURCE, encoding="utf-8")
        self.spec = self.tmp / "default.spec"
        self.spec.write_text(DEFAULT_SPEC, encoding="utf-8")

    def test_filters_prerelease_build_tools(self) -> None:
        self.assertTrue(patch.patch_android_target(self.target))
        patched = self.target.read_text(encoding="utf-8")
        self.assertIn("parsed_version = parse(version)", patched)
        self.assertIn("if parsed_version.is_prerelease:", patched)
        self.assertIn("continue", patched)
        self.assertIn("build_tools_versions.append(parsed_version)", patched)

    def test_android_patch_is_idempotent(self) -> None:
        self.assertTrue(patch.patch_android_target(self.target))
        once = self.target.read_text(encoding="utf-8")
        self.assertFalse(patch.patch_android_target(self.target))
        self.assertEqual(self.target.read_text(encoding="utf-8"), once)

    def test_enables_skip_update_in_default_spec(self) -> None:
        self.assertTrue(patch.patch_default_spec(self.spec))
        patched = self.spec.read_text(encoding="utf-8")
        self.assertIn("\nandroid.skip_update = True\n", patched)
        self.assertNotIn("# android.skip_update = False", patched)

    def test_spec_patch_is_idempotent(self) -> None:
        self.assertTrue(patch.patch_default_spec(self.spec))
        once = self.spec.read_text(encoding="utf-8")
        self.assertFalse(patch.patch_default_spec(self.spec))
        self.assertEqual(self.spec.read_text(encoding="utf-8"), once)

    def test_rejects_unexpected_buildozer_sources(self) -> None:
        self.target.write_text("# different buildozer version\n", encoding="utf-8")
        with self.assertRaises(RuntimeError):
            patch.patch_android_target(self.target)
        self.spec.write_text("[app]\n", encoding="utf-8")
        with self.assertRaises(RuntimeError):
            patch.patch_default_spec(self.spec)

    def test_cli_patches_buildozer_dir(self) -> None:
        self.assertEqual(
            patch.main(["--buildozer-dir", str(self.tmp)]),
            0,
        )
        self.assertIn(
            "parsed_version.is_prerelease",
            self.target.read_text(encoding="utf-8"),
        )
        self.assertIn(
            "android.skip_update = True",
            self.spec.read_text(encoding="utf-8"),
        )


if __name__ == "__main__":
    unittest.main()
