"""Testes dos auxiliares puros extraídos para ``core.device_extract``."""
from __future__ import annotations

import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from core.device_common import _find_tool
from core.device_extract import _find_image, _find_partition_dir


class PartitionLookupTests(unittest.TestCase):
    def test_finds_named_partition_dir(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            work = Path(tmp) / "work"
            (work / "extracted" / "vendor").mkdir(parents=True)
            self.assertEqual(_find_partition_dir(work, "vendor"), work / "extracted" / "vendor")

    def test_falls_back_to_flat_name(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            work = Path(tmp) / "work"
            (work / "system").mkdir(parents=True)
            self.assertEqual(_find_partition_dir(work, "system"), work / "system")


class ImageLookupTests(unittest.TestCase):
    def test_falls_back_to_project_input_image(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            work = root / "work"
            project = root / "project"
            work.mkdir()
            (project / "input").mkdir(parents=True)
            (project / "input" / "boot.img").write_bytes(b"project")
            found = _find_image(work, project, "boot.img")
            self.assertEqual(found, project / "input" / "boot.img")

    def test_prefers_work_image_over_project(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            work = root / "work"
            project = root / "project"
            (work / "images").mkdir(parents=True)
            (project / "input").mkdir(parents=True)
            (work / "images" / "boot.img").write_bytes(b"work")
            (project / "input" / "boot.img").write_bytes(b"project")
            found = _find_image(work, project, "boot.img")
            self.assertEqual(found, work / "images" / "boot.img")


class ToolLookupTests(unittest.TestCase):
    def test_unknown_tool_returns_none(self) -> None:
        self.assertIsNone(_find_tool("zz_no_such_maluma_binary_9f3c2"))


if __name__ == "__main__":
    unittest.main()
