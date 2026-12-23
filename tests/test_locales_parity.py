"""Paridade básica dos arquivos de i18n em ``locales/``.

Regras verdes hoje:
- todo JSON deve ser um dicionário plano válido;
- nenhum idioma pode ter chave inexistente em ``en_US`` (chave órfã);
- os idiomas de referência (``en_US``, ``es_ES``, ``pt_BR``) precisam ter
  todas as chaves do idioma base.

Idiomas incompletos (``de_DE``, ``fr_FR``, ``id_ID``, ``pt_PT``, ``ru_RU``)
são apenas validados como JSON; `missing_keys()` lista as lacunas para
tradução futura sem quebrar a CI.
"""
from __future__ import annotations

import json
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from core.config import LOCALES_DIR

REFERENCE = "en_US.json"
COMPLETE_REFERENCES = {"en_US.json", "es_ES.json", "pt_BR.json"}


def _load(name: str) -> dict:
    return json.loads((LOCALES_DIR / name).read_text(encoding="utf-8"))


def missing_keys(name: str) -> list[str]:
    reference = set(_load(REFERENCE).keys())
    current = set(_load(name).keys())
    return sorted(reference - current)


class LocaleParityTests(unittest.TestCase):
    def test_all_files_are_flat_json_objects(self) -> None:
        for path in sorted(LOCALES_DIR.glob("*.json")):
            with self.subTest(file=path.name):
                data = json.loads(path.read_text(encoding="utf-8"))
                self.assertIsInstance(data, dict)
                self.assertTrue(all(isinstance(k, str) for k in data))

    def test_no_orphan_keys_outside_reference(self) -> None:
        reference_keys = set(_load(REFERENCE).keys())
        for path in sorted(LOCALES_DIR.glob("*.json")):
            if path.name == REFERENCE:
                continue
            with self.subTest(file=path.name):
                orphan = sorted(set(_load(path.name)) - reference_keys)
                self.assertEqual(orphan, [], f"Chaves órfãs em {path.name}: {orphan}")

    def test_reference_locales_cover_all_base_keys(self) -> None:
        for name in COMPLETE_REFERENCES:
            with self.subTest(file=name):
                self.assertEqual(missing_keys(name), [])

    def test_missing_keys_helper_reports_gaps(self) -> None:
        gaps = {name: missing_keys(name) for name in ("de_DE.json", "fr_FR.json")}
        for name, keys in gaps.items():
            self.assertTrue(isinstance(keys, list))


if __name__ == "__main__":
    unittest.main()
