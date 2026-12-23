"""Roteamento do tipo ``lz4`` no extrator (core.extractor).

Antes o ``detect_type`` reconhecia ``.lz4`` mas ``extract()`` não tinha ramo
para esse tipo; ``_extract_lz4`` ficava inalcançável.
"""
from __future__ import annotations

import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from core.extractor import Extractor


class Lz4DispatchTests(unittest.TestCase):
    def test_detect_type_recognizes_lz4(self) -> None:
        ex = Extractor(binaries=None)
        self.assertEqual(ex.detect_type(Path("super.img.lz4")), "lz4")
        self.assertEqual(ex.detect_type(Path("boot.img.lz4")), "lz4")

    def test_extract_dispatches_to_extract_lz4(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            src = Path(td) / "super.img.lz4"
            src.write_bytes(b"")
            out = Path(td) / "extracted"
            ex = Extractor.__new__(Extractor)
            with mock.patch.object(
                Extractor, "_extract_lz4", return_value={"type": "lz4", "output": str(out)}
            ) as mocked:
                result = ex.extract(str(src), str(out))
            mocked.assert_called_once()
            self.assertEqual(result["type"], "lz4")


if __name__ == "__main__":
    unittest.main()
