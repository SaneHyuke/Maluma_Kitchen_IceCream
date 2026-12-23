from __future__ import annotations

import json
from pathlib import Path
from typing import Dict

from .config import LOCALES_DIR
from .logger import get_logger

log = get_logger()


def _embedded_locales() -> Dict[str, Dict[str, str]]:
    """Locales bundled as ``core/embedded_assets.py`` (Android builds)."""
    try:
        from . import embedded_assets
    except Exception:
        return {}
    return getattr(embedded_assets, "LOCALES", {}) or {}


class I18n:
    def __init__(self, locale: str = "pt_BR"):
        self.locale = locale
        self.messages: Dict[str, str] = {}
        self.load(locale)

    def available_locales(self):
        items = []
        if LOCALES_DIR.exists():
            items = sorted(p.stem for p in LOCALES_DIR.glob("*.json"))
        if not items:
            items = sorted(_embedded_locales().keys())
        return items or ["pt_BR", "en_US"]

    def load(self, locale: str) -> None:
        self.locale = locale
        path = LOCALES_DIR / f"{locale}.json"
        if not path.exists():
            # Fallback to en_US then embedded copies (Android packaging).
            path = LOCALES_DIR / "en_US.json"
        if path.exists():
            try:
                self.messages = json.loads(path.read_text(encoding="utf-8"))
                return
            except (json.JSONDecodeError, OSError) as exc:
                log.warning("Locale %s inválido (%s); caindo para o próximo fallback", locale, exc)
        embedded = _embedded_locales()
        self.messages = dict(embedded.get(locale) or embedded.get("en_US") or {})

    def t(self, key: str, **kwargs) -> str:
        text = self.messages.get(key, key)
        try:
            return text.format(**kwargs)
        except Exception:
            return text
