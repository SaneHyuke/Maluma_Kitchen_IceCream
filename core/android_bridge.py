from __future__ import annotations

import os
import platform
import shlex
import shutil
import subprocess
from pathlib import Path
from typing import Dict, List, Optional

from .logger import get_logger

log = get_logger()

# Caminhos conhecidos de `su` em ambientes root e não-root.
_SU_CANDIDATES: List[str] = [
    "/system/xbin/su",
    "/system/bin/su",
    "/sbin/su",
    "/su/bin/su",
    "/sbin/.magisk/su",
    "/data/adb/magisk/magisk",
]


def is_android() -> bool:
    """Detecta se estamos rodando no Android (Termux, app empacotado, etc.)."""
    if os.environ.get("ANDROID_ROOT") or os.environ.get("ANDROID_DATA"):
        return True
    if "ANDROID_STORAGE" in os.environ:
        return True
    # Flet/PySide6 empacotados para Android reportam linux, mas deixam pistas.
    if Path("/system/build.prop").exists() and platform.system().lower() == "linux":
        return True
    return platform.system().lower() == "android"


def root_candidates() -> List[str]:
    """Retorna os caminhos de su/magisk disponíveis (sem validar o binário)."""
    found: List[str] = []
    which = shutil.which("su")
    if which:
        found.append(which)
    for p in _SU_CANDIDATES:
        if p not in found and Path(p).exists():
            found.append(p)
    return found


def root_status() -> Dict[str, object]:
    """Diagnóstico detalhado de root (Magisk/AOSP/None).

    Chaves:
      - method: "magisk" | "aosp_su" | "none"
      - su_path: str | None
      - verified: bool (o binário respondeu a `id` como uid=0)
      - su_version: str | None (ex.: "29.0" no Magisk, "1.9.41" no AOSP)
    """
    status: Dict[str, object] = {
        "method": "none",
        "su_path": None,
        "verified": False,
        "su_version": None,
    }
    for candidate in root_candidates():
        version = _probe_version(candidate)
        ok = _probe_uid0(candidate)
        if ok:
            status["verified"] = True
            if "magisk" in candidate.lower() or (version and version.isdigit()):
                status["method"] = "magisk"
            else:
                status["method"] = "aosp_su"
            status["su_path"] = candidate
            status["su_version"] = version
            return status
    return status


def _probe_version(su: str) -> Optional[str]:
    try:
        proc = subprocess.run([su, "--version"], stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, timeout=6)
        out = (proc.stdout or "").strip().lower()
        for token in out.split():
            if token[:1].isdigit():
                return token.rstrip(",.")
        return out or None
    except Exception:
        return None


def _probe_uid0(su: str) -> bool:
    try:
        proc = subprocess.run([su, "-c", "id"], stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, timeout=6)
        return proc.returncode == 0 and "uid=0" in (proc.stdout or "")
    except Exception:
        return False


def has_root() -> bool:
    """Compat: retorna True quando há su válido (uid=0) disponível."""
    return bool(root_status()["verified"])


def shizuku_status() -> Dict[str, object]:
    """Detecta o Shizuku (daemon privilegiado, funciona sem root em muitos ADBs).

    Chaves:
      - available: bool
      - source: "cli" | "app" | None
      - port: int | None
    """
    status: Dict[str, object] = {"available": False, "source": None, "port": None}
    cli = shutil.which("shizuku")
    if cli:
        status.update(available=True, source="cli")
        return status
    # Daemon do app Shizuku escuta em 127.0.0.1:9559 (padrão).
    try:
        import socket
        s = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        s.settimeout(1)
        try:
            s.connect(("127.0.0.1", 9559))
            status.update(available=True, source="app", port=9559)
        finally:
            s.close()
    except OSError as exc:
        log.debug("Shizuku (127.0.0.1:9559) indisponível: %s", exc)
    return status


def has_shizuku() -> bool:
    """Compat: Shizuku disponível (CLI ou daemon do app)."""
    return bool(shizuku_status()["available"])


def adb_status() -> Dict[str, object]:
    """Detecta `adb` no host (útil em Termux/SSH e no desktop p/ fluxo sem root).

    Chaves:
      - available: bool
      - path: str | None
      - devices: int (nº de devices `device` via `adb devices`)
    """
    status: Dict[str, object] = {"available": False, "path": None, "devices": 0}
    adb = shutil.which("adb")
    if not adb:
        for p in ("/usr/bin/adb", "/usr/local/bin/adb", "/opt/android-sdk/platform-tools/adb"):
            if Path(p).exists():
                adb = p
                break
    if not adb:
        return status
    status["available"] = True
    status["path"] = adb
    try:
        proc = subprocess.run([adb, "devices"], stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, timeout=8)
        for line in (proc.stdout or "").splitlines():
            if line.strip() and line.endswith("device"):
                status["devices"] = int(status["devices"]) + 1
    except (OSError, subprocess.SubprocessError, ValueError) as exc:
        log.debug("adb devices falhou: %s", exc)
    return status


def get_storage_status() -> Dict[str, object]:
    status: Dict[str, object] = {
        "is_android": is_android(),
        "has_root": False,
        "has_shizuku": False,
        "has_adb": False,
        "root_method": "none",
        "root_verified": False,
        "su_path": None,
        "su_version": None,
        "shizuku_source": None,
        "storage_readable": False,
        "storage_writable": False,
        "suggested_base": str(Path.home()),
    }
    if status["is_android"]:
        root = root_status()
        status.update({
            "has_root": bool(root["verified"]),
            "root_method": root["method"],
            "root_verified": bool(root["verified"]),
            "su_path": root["su_path"],
            "su_version": root["su_version"],
        })
        shiz = shizuku_status()
        status.update({
            "has_shizuku": bool(shiz["available"]),
            "shizuku_source": shiz["source"],
        })
        status["has_adb"] = bool(adb_status()["available"])
        shared = Path("/storage/emulated/0")
        status["storage_readable"] = os.access(shared, os.R_OK) if shared.exists() else False
        status["storage_writable"] = os.access(shared, os.W_OK) if shared.exists() else False
        status["suggested_base"] = str(shared if shared.exists() else Path.home())
    else:
        status["has_adb"] = bool(adb_status()["available"])
        status["storage_readable"] = True
        status["storage_writable"] = True
    return status


def request_android_storage_permission_note() -> str:
    """Instruções em texto para o estado atual do dispositivo."""
    status = get_storage_status()
    if not status["is_android"]:
        return "Ambiente desktop: fluxo padrão de arquivos."
    notes: List[str] = []
    if status["has_root"]:
        notes.append(
            f"Root detectado ({status['root_method'].upper()}, su v{status['su_version'] or '?'}) — "
            "operações privilegiadas (loop mount, escrita em /system) usam `su` automaticamente."
        )
    elif status["has_shizuku"]:
        notes.append(
            "Sem root, mas Shizuku disponível — operações privilegiadas usam o daemon do Shizuku "
            "(inicie-o no app Shizuku via ADB ou Wi-Fi)."
        )
    else:
        notes.append(
            "Sem root nem Shizuku: o app opera em modo não-root. Conceda 'Acesso a todos os arquivos' "
            "(MANAGE_EXTERNAL_STORAGE) nas configurações do app; flashing final de imagens deve ser feito "
            "por recovery (TWRP/OrangeFox) ou ADB (fastboot) no host."
        )
    if status["has_adb"]:
        notes.append("ADB disponível — é possível empurrar o pacote via `adb` do próprio dispositivo.")
    return " ".join(notes)


def build_su_argv(su_path: str, cmd: List[object]) -> List[str]:
    """Monta o argv para ``su -c`` sem injeção de shell.

    Cada argumento é citado por ``shlex.join``; metacaracteres (``;``, ``|``,
    ``$``, `` ` ``, espaços) nunca chegam ao interpretador do `su` como código.
    """
    argv = [str(c) for c in cmd]
    if not argv:
        raise ValueError("run_privileged: comando vazio")
    if any("\x00" in arg for arg in argv):
        raise ValueError("run_privileged: argumento contém NUL")
    return [str(su_path), "-c", shlex.join(argv)]


def run_privileged(cmd: list[str], prefer: str = "auto") -> subprocess.CompletedProcess:
    """Executa `cmd` com privilégio quando disponível (su/Shizuku), senão em modo normal.

    prefer: "auto" | "su" | "shizuku" | "none"
    """
    if is_android() and prefer in ("auto", "su") and has_root():
        su_path = root_status().get("su_path") or "su"
        try:
            argv = build_su_argv(str(su_path), list(cmd))
            log.info("Comando privilegiado via su: %s", argv[2])
            return subprocess.run(
                argv,
                stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True,
            )
        except Exception as exc:
            log.warning("Falha no caminho su (%s); seguindo sem privilégio.", exc)
    if is_android() and prefer in ("auto", "shizuku") and has_shizuku():
        shizuku = shutil.which("shizuku")
        if shizuku:
            try:
                return subprocess.run(
                    [shizuku, "run", *cmd],
                    stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True,
                )
            except (OSError, subprocess.SubprocessError) as exc:
                log.warning("Shizuku run falhou (%s); caindo para execução direta", exc)
    return subprocess.run(cmd, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)
