"""Tests for the Android packaging helpers (embedded data + branding)."""
from __future__ import annotations

import json
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from core import config, i18n


def _embedded():
    try:
        from core import embedded_assets
    except Exception:  # pragma: no cover - generated at build time
        return None
    return embedded_assets


class EmbeddedDataTests(unittest.TestCase):
    def setUp(self) -> None:
        self.embedded = _embedded()

    def test_module_shape(self) -> None:
        if self.embedded is None:
            self.skipTest("core/embedded_assets.py not generated")
        self.assertIn("theme.qss", self.embedded.QSS)
        self.assertIn("theme_cyber_hud.qss", self.embedded.QSS)
        self.assertIn("pt_BR", self.embedded.LOCALES)
        self.assertIn("assets/keys/testkey_rsa2048.pem", self.embedded.FILES)

    def test_i18n_falls_back_to_embedded(self) -> None:
        if self.embedded is None:
            self.skipTest("core/embedded_assets.py not generated")
        original = i18n.LOCALES_DIR
        try:
            i18n.LOCALES_DIR = Path(tempfile.mkdtemp()) / "missing"
            bundle = i18n.I18n("pt_BR")
            self.assertEqual(bundle.t("nav.dashboard"), "Painel")
        finally:
            i18n.LOCALES_DIR = original

    def test_materialize_restores_data_files(self) -> None:
        if self.embedded is None:
            self.skipTest("core/embedded_assets.py not generated")
        tmp = Path(tempfile.mkdtemp())
        assets, locales = tmp / "assets", tmp / "locales"
        saved = (config.ASSETS_DIR, config.LOCALES_DIR, config.DATA_DIR)
        try:
            config.ASSETS_DIR, config.LOCALES_DIR, config.DATA_DIR = assets, locales, tmp
            config.materialize_embedded_assets()

            locale_file = locales / "pt_BR.json"
            self.assertTrue(locale_file.is_file())
            self.assertEqual(
                json.loads(locale_file.read_text(encoding="utf-8"))["nav.dashboard"], "Painel"
            )
            self.assertTrue((assets / "keys" / "testkey_rsa2048.pem").is_file())
            self.assertTrue((assets / "profiles" / "generic-ab.json").is_file())

            # Idempotent: existing files must not be overwritten.
            locale_file.write_text("{}\n", encoding="utf-8")
            config.materialize_embedded_assets()
            self.assertEqual(locale_file.read_text(encoding="utf-8"), "{}\n")
        finally:
            config.ASSETS_DIR, config.LOCALES_DIR, config.DATA_DIR = saved


if __name__ == "__main__":
    unittest.main()
