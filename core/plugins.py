from __future__ import annotations

import importlib.util
import inspect
import json
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Callable, Dict, List, Optional

from .config import PLUGINS_DIR, ensure_app_dirs
from .logger import get_logger

log = get_logger()

# Permissões declaráveis em ``plugin.json`` (chave ``permissions``).
# Hoje o registro é informativo; o carregador avisa quando uma permissão
# elevada está presente. A UI de confirmação (P3) usará esta lista para
# pedir autorização antes de chamar ``register``.
KNOWN_PERMISSIONS: Dict[str, str] = {
    "api.read": "Lê o dicionário de API exposto pelo aplicativo.",
    "api.register_helpers": "Registra funções auxiliares no dicionário de API.",
    "filesystem.read_project": "Lê arquivos dentro do diretório do projeto aberto.",
    "filesystem.write_project": "Escreve/altera arquivos dentro do diretório do projeto.",
    "shell.run": "Executa comandos externos; requer confirmação do usuário.",
    "network.requests": "Faz requisições de rede; requer confirmação do usuário.",
}

ELEVATED_PERMISSIONS = {"shell.run", "network.requests", "filesystem.write_project"}


@dataclass
class PluginMeta:
    name: str
    version: str = "0.0.0"
    description: str = ""
    author: str = ""
    entry: str = "plugin.py"
    enabled: bool = True
    path: str = ""
    hooks: List[str] = field(default_factory=list)
    permissions: List[str] = field(default_factory=list)


class PluginManager:
    """Loads plugins from plugins/<name>/plugin.json + plugin.py.

    A plugin module may define:
      - PLUGIN_META = {"name": ..., "version": ..., "description": ...}
      - def register(api):  # receives PluginAPI
      - optional hooks: on_project_open(project), on_before_build(context), on_after_extract(context)
    """

    def __init__(self, plugins_dir: Path = PLUGINS_DIR):
        ensure_app_dirs()
        self.plugins_dir = plugins_dir
        self.plugins_dir.mkdir(parents=True, exist_ok=True)
        self.loaded: Dict[str, Dict[str, Any]] = {}

    def discover(self) -> List[PluginMeta]:
        metas: List[PluginMeta] = []
        for child in sorted(self.plugins_dir.iterdir()):
            if not child.is_dir():
                continue
            meta_path = child / "plugin.json"
            meta = {"name": child.name, "entry": "plugin.py", "enabled": True}
            if meta_path.exists():
                try:
                    meta.update(json.loads(meta_path.read_text(encoding="utf-8")))
                except (json.JSONDecodeError, OSError) as e:
                    log.warning("Invalid plugin.json in %s: %s", child, e)
            hooks: List[str] = []
            entry_path = child / str(meta.get("entry", "plugin.py"))
            if entry_path.exists():
                hooks = self._peek_hooks(entry_path)
            raw_perms = meta.get("permissions", [])
            permissions: List[str] = []
            if isinstance(raw_perms, list):
                for perm in raw_perms:
                    perm = str(perm)
                    if perm in KNOWN_PERMISSIONS:
                        permissions.append(perm)
                    else:
                        log.warning("Plugin %s declara permissão desconhecida: %s", child.name, perm)
            for perm in permissions:
                if perm in ELEVATED_PERMISSIONS:
                    log.warning(
                        "Plugin %s pede permissão elevada '%s'; revise antes de habilitar",
                        child.name,
                        perm,
                    )
            metas.append(PluginMeta(
                name=str(meta.get("name", child.name)),
                version=str(meta.get("version", "0.0.0")),
                description=str(meta.get("description", "")),
                author=str(meta.get("author", "")),
                entry=str(meta.get("entry", "plugin.py")),
                enabled=bool(meta.get("enabled", True)),
                path=str(child),
                hooks=hooks,
                permissions=permissions,
            ))
        return metas

    def _peek_hooks(self, entry_path: Path) -> List[str]:
        try:
            text = entry_path.read_text(encoding="utf-8", errors="ignore")
        except OSError as exc:
            log.debug("Hooks de %s não lidos: %s", entry_path, exc)
            return []
        hooks = []
        for name in ("register", "on_project_open", "on_before_build", "on_after_extract", "on_after_build"):
            if f"def {name}(" in text:
                hooks.append(name)
        return hooks

    def load_all(self, api: Optional[dict] = None) -> Dict[str, Any]:
        api = api or {}
        for meta in self.discover():
            if not meta.enabled:
                continue
            try:
                self.load_plugin(meta.name, api=api)
            except Exception as e:
                log.error("Failed to load plugin %s: %s", meta.name, e)
        return self.loaded

    def load_plugin(self, name: str, api: Optional[dict] = None) -> Dict[str, Any]:
        api = api or {}
        plugin_dir = self.plugins_dir / name
        meta_path = plugin_dir / "plugin.json"
        meta = {"name": name, "entry": "plugin.py"}
        if meta_path.exists():
            meta.update(json.loads(meta_path.read_text(encoding="utf-8")))
        entry = plugin_dir / str(meta.get("entry", "plugin.py"))
        if not entry.exists():
            raise FileNotFoundError(f"Plugin entry not found: {entry}")

        mod_name = f"maluma_plugin_{name.replace('-', '_')}"
        spec = importlib.util.spec_from_file_location(mod_name, entry)
        if spec is None or spec.loader is None:
            raise RuntimeError(f"Could not load plugin spec: {entry}")
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)  # type: ignore

        if hasattr(module, "register") and callable(module.register):
            module.register(api)

        raw_perms = meta.get("permissions", [])
        permissions = [str(p) for p in raw_perms] if isinstance(raw_perms, list) else []
        for perm in permissions:
            if perm in ELEVATED_PERMISSIONS:
                log.warning("Plugin %s carregado com permissão elevada '%s'", name, perm)

        self.loaded[name] = {
            "meta": meta,
            "module": module,
            "path": str(plugin_dir),
            "permissions": permissions,
        }
        log.info("Plugin loaded: %s", name)
        return self.loaded[name]

    def call_hook(self, hook: str, *args, **kwargs) -> List[Any]:
        results = []
        for name, info in self.loaded.items():
            mod = info.get("module")
            fn = getattr(mod, hook, None)
            if callable(fn):
                try:
                    results.append(fn(*args, **kwargs))
                except Exception as e:
                    log.error("Plugin %s hook %s failed: %s", name, hook, e)
        return results
