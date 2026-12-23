"""Utilitários compartilhados da cadeia de geração de device tree.

Módulo ``core.device_tree`` e os extratores em ``core.device_extract`` usam
aqui as primitivas puras de log e descoberta de binários. Funções mantidas
em ``device_tree`` por serem cobertas pelos testes (``_run_stream``,
``generate_twrp_device_tree``, ...) continuam na fachada original.
"""
from __future__ import annotations

import os
import shutil
from pathlib import Path
from typing import Callable, Optional

from .logger import get_logger

log = get_logger()

LogCallback = Optional[Callable[[str], None]]


def _emit(message: str, log_cb: LogCallback = None, level: str = "info") -> None:
    line = str(message).rstrip()
    if not line:
        return
    if level == "error":
        log.error(line)
    elif level == "warning":
        log.warning(line)
    elif level == "debug":
        log.debug(line)
    else:
        log.info(line)
    if log_cb:
        try:
            log_cb(line)
        except (OSError, RuntimeError, ValueError) as exc:
            log.debug("callback de log falhou (%s); ignorando", exc)


def _find_tool(*names: str) -> Optional[str]:
    """Localiza um binário no PATH, nos pacotes embarcados ou em ~/.local/bin."""
    for name in names:
        p = shutil.which(name)
        if p:
            return p
    here = Path(__file__).resolve().parents[1]
    for name in names:
        for cand in [
            here / "binaries" / "linux_x64" / name,
            here / "binaries" / "android_arm64" / name,
            Path.home() / ".local" / "bin" / name,
        ]:
            if cand.exists() and os.access(cand, os.X_OK):
                return str(cand)
    return None
