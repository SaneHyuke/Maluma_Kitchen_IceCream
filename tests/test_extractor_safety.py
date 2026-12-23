"""Guarda anti-zip-slip para extração de ROMs (core.extractor).

Executável sem Qt: foca apenas no filtro de membros do ZIP.
"""
from __future__ import annotations

import sys
import tempfile
import unittest
import zipfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from core.extractor import Extractor, zip_members_safe


def _build_malicious_zip(path: Path) -> None:
    with zipfile.ZipFile(path, "w") as z:
        z.writestr("data/ok.txt", "conteudo seguro")
        z.writestr("../evil.txt", "escapa do diretorio")
        z.writestr("sub/../../escape.bin", "x")
        z.writestr("/abs.txt", "caminho absoluto")
        link = zipfile.ZipInfo("link.txt")
        link.create_system = 3
        link.external_attr = (0o120777) << 16  # symlink Unix
        z.writestr(link, "../evil.txt")


class ZipSafetyTests(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = tempfile.TemporaryDirectory()
        self.base = Path(self.tmp.name)
        self.zip_path = self.base / "rom.zip"
        self.out = self.base / "extracted"
        _build_malicious_zip(self.zip_path)

    def tearDown(self) -> None:
        self.tmp.cleanup()

    def test_traversal_and_link_entries_are_rejected(self) -> None:
        ex = Extractor.__new__(Extractor)  # sem iniciar BinaryManager (sem rede)
        result = ex.extract(str(self.zip_path), str(self.out))

        self.assertTrue((self.out / "data" / "ok.txt").exists())
        rejected = set(result["rejected"])
        self.assertIn("../evil.txt", rejected)
        self.assertIn("sub/../../escape.bin", rejected)
        self.assertIn("/abs.txt", rejected)
        self.assertIn("link.txt", rejected)

        # Nenhum arquivo foi escrito fora da pasta de extração.
        self.assertEqual(list(self.base.glob("evil.txt")), [])
        self.assertFalse((self.base / "escape.bin").exists())
        self.assertFalse((self.base / "abs.txt").exists())

    def test_clean_zip_extracts_without_rejections(self) -> None:
        clean = self.base / "clean.zip"
        with zipfile.ZipFile(clean, "w") as z:
            z.writestr("system/build.prop", "ro.product.model=Test\n")
            z.writestr("vendor/lib/libfoo.so", b"\x00lib")
        ex = Extractor.__new__(Extractor)
        result = ex.extract(str(clean), str(self.out))
        self.assertEqual(result["rejected"], [])
        self.assertTrue((self.out / "system" / "build.prop").exists())
        self.assertTrue((self.out / "vendor" / "lib" / "libfoo.so").exists())

    def test_member_filter_detects_symlink_mode(self) -> None:
        with zipfile.ZipFile(self.zip_path, "r") as z:
            safe, rejected = zip_members_safe(z, self.out.resolve())
        names_safe = {i.filename for i in safe}
        names_rejected = set(rejected)
        self.assertIn("data/ok.txt", names_safe)
        self.assertIn("link.txt", names_rejected)
        self.assertNotIn("data/ok.txt", names_rejected)


if __name__ == "__main__":
    unittest.main()
