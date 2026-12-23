from __future__ import annotations

import base64
import json
import os
import platform
from pathlib import Path

from .logger import get_logger

log = get_logger()

APP_NAME = "Maluma Kitchen IceCream"
APP_ID = "com.maluma.kitchen.icecream"

# Versão única: core/__version__.py (paridade verificada por testes/test_version_parity.py).
from .__version__ import DISPLAY_VERSION, __version__ as VERSION

# Root is the repository/app directory (where main.py lives)
ROOT_DIR = Path(__file__).resolve().parent.parent

def _is_writable(path: Path) -> bool:
    try:
        test = path / ".maluma_write_test"
        path.mkdir(parents=True, exist_ok=True)
        test.write_text("ok", encoding="utf-8")
        test.unlink(missing_ok=True)
        return True
    except Exception:
        return False

# When installed system-wide (/opt), use a per-user data dir for writable content.
if _is_writable(ROOT_DIR):
    DATA_DIR = ROOT_DIR
else:
    _xdg = Path(os.environ.get("XDG_DATA_HOME", str(Path.home() / ".local" / "share")))
    DATA_DIR = _xdg / "MalumaKitchenIceCream"
    # Migração: instalações feitas com nomes antigos continuam usando a pasta
    # anterior (projetos/binários já baixados) até o usuário migrar manualmente.
    for _legacy_name in ("UKAKitchen", "UKAKitchenVanilla", "IkarioKitchen"):
        _legacy = _xdg / _legacy_name
        if _legacy.is_dir() and not DATA_DIR.exists():
            DATA_DIR = _legacy
            break

PROJECTS_DIR = DATA_DIR / "projects"
BINARIES_DIR = DATA_DIR / "binaries"
PLUGINS_DIR = DATA_DIR / "plugins"
USER_PROFILES_DIR = DATA_DIR / "profiles"
def _pick_resource_dir(bundled: Path, fallback: Path) -> Path:
    """Prefer the bundled resource dir when it exists and is writable.

    On Android the project is unpacked into the app's private ``files`` dir, so
    ``ROOT_DIR/assets`` exists and is writable. On a system-wide install
    (``/opt``) it is read-only and we fall back to the per-user data dir.
    """
    if bundled.exists():
        if _is_writable(bundled):
            return bundled
    return fallback


# Read-only resources stay with the app bundle when present
LOCALES_DIR = _pick_resource_dir(ROOT_DIR / "locales", DATA_DIR / "locales")
ASSETS_DIR = _pick_resource_dir(ROOT_DIR / "assets", DATA_DIR / "assets")
BUILTIN_PROFILES_DIR = ASSETS_DIR / "profiles"

SUPPORTED_IMAGE_FS = ("ext4", "erofs", "f2fs")
PARTITIONS_COMMON = (
    "system",
    "system_ext",
    "product",
    "vendor",
    "odm",
    "boot",
    "init_boot",
    "vendor_boot",
    "recovery",
    "super",
)
INPUT_EXTENSIONS = (".zip", ".tar", ".tar.md5", ".ozip", ".bin", ".img")


def get_platform_key() -> str:
    """Return the binary folder key for the current host."""
    sys = platform.system().lower()
    machine = platform.machine().lower()
    if sys == "windows":
        return "windows"
    if sys == "linux":
        if "aarch64" in machine or "arm64" in machine:
            # Running on Linux ARM64 (e.g., Termux/proot) uses android_arm64 binaries.
            return "android_arm64"
        return "linux_x64"
    if sys == "android":
        return "android_arm64"
    # Fallback: try to detect Android-like environments
    if "android" in machine:
        return "android_arm64"
    return "linux_x64"


def platform_bin_dir() -> Path:
    return BINARIES_DIR / get_platform_key()


def _write_if_missing(path: Path, payload: bytes) -> None:
    try:
        if not path.exists():
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(payload)
    except OSError as exc:
        log.warning("Não foi possível materializar %s: %s", path, exc)


def materialize_embedded_assets() -> None:
    """Write bundled data files that buildozer drops from the Android APK.

    ``scripts/embed_android_assets.py`` produces ``core/embedded_assets.py``
    with the QSS, locales, AVB keys and device profiles. On Android those
    files are not shipped as-is (only ``py``/``png`` extensions survive), so we
    restore them into ``ASSETS_DIR``/``LOCALES_DIR`` on first run.
    """
    try:
        from . import embedded_assets as embedded
    except Exception:
        return

    for code, messages in getattr(embedded, "LOCALES", {}).items():
        target = LOCALES_DIR / f"{code}.json"
        payload = json.dumps(messages, ensure_ascii=False, indent=2).encode("utf-8")
        _write_if_missing(target, payload)

    for rel, encoded in getattr(embedded, "FILES", {}).items():
        try:
            raw = base64.b64decode(encoded)
        except (ValueError, TypeError) as exc:
            log.debug("Asset embarcado inválido (%s): %s", rel, exc)
            continue
        if rel.startswith("assets/"):
            target = ASSETS_DIR / rel[len("assets/"):]
        else:
            target = DATA_DIR / rel
        _write_if_missing(target, raw)


def ensure_app_dirs() -> None:
    for p in (PROJECTS_DIR, BINARIES_DIR, PLUGINS_DIR, USER_PROFILES_DIR):
        p.mkdir(parents=True, exist_ok=True)
    # LOCALES_DIR/ASSETS_DIR may be read-only (system install)
    for p in (LOCALES_DIR, ASSETS_DIR):
        try:
            p.mkdir(parents=True, exist_ok=True)
        except OSError as exc:
            log.debug("Diretório de dados %s é read-only: %s", p, exc)
    for key in ("windows", "linux_x64", "android_arm64"):
        (BINARIES_DIR / key).mkdir(parents=True, exist_ok=True)
        # also ensure bundled bin dir structure is not required; ignore errors
        try:
            (ROOT_DIR / "binaries" / key).mkdir(parents=True, exist_ok=True)
        except OSError as exc:
            log.debug("Estrutura bundled %s indisponível: %s", key, exc)
    # Restore data files that the Android packaging drops (.qss/json/pem).
    materialize_embedded_assets()
