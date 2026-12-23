"""Política mínima de permissões dos plugins (``core.plugins``)."""
from __future__ import annotations

import json
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from core.plugins import ELEVATED_PERMISSIONS, KNOWN_PERMISSIONS, PluginManager


class PluginPermissionTests(unittest.TestCase):
    def _build_plugin(self, tmp: Path, permissions: list[str]) -> None:
        plugin_dir = tmp / "demo-plugin"
        plugin_dir.mkdir(parents=True, exist_ok=True)
        (plugin_dir / "plugin.json").write_text(
            json.dumps(
                {
                    "name": "demo-plugin",
                    "version": "0.1.0",
                    "description": "Plugin de teste",
                    "permissions": permissions,
                }
            ),
            encoding="utf-8",
        )
        (plugin_dir / "plugin.py").write_text(
            "def register(api):\n    api['demo'] = True\n",
            encoding="utf-8",
        )

    def test_unknown_permissions_are_dropped(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            self._build_plugin(Path(tmp), ["api.read", "bogus.permission"])
            manager = PluginManager(plugins_dir=Path(tmp))
            metas = manager.discover()
            self.assertEqual(len(metas), 1)
            self.assertEqual(metas[0].permissions, ["api.read"])

    def test_elevated_permissions_are_recorded_on_load(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            self._build_plugin(Path(tmp), ["api.read", "shell.run"])
            manager = PluginManager(plugins_dir=Path(tmp))
            info = manager.load_plugin("demo-plugin", api={})
            self.assertIn("shell.run", info["permissions"])
            self.assertTrue({"shell.run"} <= ELEVATED_PERMISSIONS)

    def test_known_permissions_catalog_is_nonempty(self) -> None:
        self.assertIn("api.read", KNOWN_PERMISSIONS)
        self.assertIn("filesystem.write_project", KNOWN_PERMISSIONS)


if __name__ == "__main__":
    unittest.main()
