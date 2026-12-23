"""Garante versão única entre ``core/__version__.py`` e ``pyproject.toml``."""
from __future__ import annotations

import sys
import tomllib
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from core import config
from core import __version__ as version_module


class VersionParityTests(unittest.TestCase):
    def test_sources_are_identical(self) -> None:
        root = Path(__file__).resolve().parent.parent
        pyproject = tomllib.loads((root / "pyproject.toml").read_text(encoding="utf-8"))
        self.assertEqual(version_module.__version__, pyproject["project"]["version"])
        self.assertEqual(config.VERSION, version_module.__version__)

    def test_display_version_is_prefixed(self) -> None:
        self.assertTrue(version_module.DISPLAY_VERSION.startswith("V"))


if __name__ == "__main__":
    unittest.main()
