"""Auxiliares puros de imagem e partições para a geração de device tree.

Extraídos de ``core/device_tree.py`` para reduzir o monolito; a fachada
``device_tree`` reexporta estes nomes e mantém compatibilidade com imports
existentes. Nenhuma função aqui é patcheada pelos testes legados.
"""
from __future__ import annotations

import os
import shutil
import stat
import subprocess
from pathlib import Path
from typing import List, Optional

from .device_common import LogCallback, _emit, _find_tool
from .logger import get_logger
from .utils import ensure_dir

log = get_logger()


def _safe_link_or_copy(src: Path, dst: Path, log_cb: LogCallback = None) -> None:
    if dst.exists() or dst.is_symlink():
        return
    ensure_dir(dst.parent)
    try:
        os.symlink(src, dst)
        _emit(f"Link criado: {dst.name} -> {src}", log_cb, "debug")
    except OSError as exc:
        if src.is_dir():
            shutil.copytree(src, dst, symlinks=True)
        else:
            shutil.copy2(src, dst)
        _emit(f"Copiado: {src} -> {dst} ({exc})", log_cb, "debug")


def _find_partition_dir(work_dir: Path, name: str) -> Optional[Path]:
    candidates = [
        work_dir / name,
        work_dir / f"{name}_a",
        work_dir / "extracted" / name,
        work_dir / "partitions" / name,
    ]
    for cand in candidates:
        if cand.is_dir():
            return cand
    # sometimes extracted under work/<something>/<name>
    for cand in work_dir.glob(f"*/{name}"):
        if cand.is_dir() and cand.parent.name not in {"output", "input", "backup"}:
            return cand
    return None


def _find_image(work_dir: Path, project_dir: Path, name: str) -> Optional[Path]:
    stem = Path(name).stem
    candidates = [
        work_dir / name,
        work_dir / "images" / name,
        work_dir / f"{stem}_a.img",
        work_dir / "images" / f"{stem}_a.img",
        project_dir / "input" / name,
        project_dir / "input" / f"{stem}_a.img",
        project_dir / "output" / name,
        project_dir / name,
    ]
    for cand in candidates:
        if cand.is_file():
            return cand
    # fallback: recursive search inside work dir (shallow-first by path length)
    matches = sorted(work_dir.rglob(name), key=lambda p: (len(p.parts), str(p)))
    for cand in matches:
        if cand.is_file():
            return cand
    return None


def _decompress_lz4_file(src: Path, dst: Path, log_cb: LogCallback = None) -> bool:
    if dst.exists():
        return True
    _emit(f"Descomprimindo LZ4: {src.name}", log_cb)
    try:
        import lz4.frame  # type: ignore

        with lz4.frame.open(src, "rb") as fsrc, open(dst, "wb") as fdst:
            shutil.copyfileobj(fsrc, fdst)
        return True
    except (ImportError, OSError, EOFError) as exc:
        _emit(f"lz4.frame indisponível/erro de leitura ({exc}); tentando binário", log_cb, "debug")
    lz4bin = _find_tool("lz4")
    if lz4bin:
        res = subprocess.run(
            [lz4bin, "-d", "-f", str(src), str(dst)],
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            text=True,
        )
        if res.returncode == 0 and dst.exists():
            return True
        _emit((res.stdout or "")[-500:] or f"lz4 falhou ({res.returncode})", log_cb, "warning")
    return False


def _unsparse_image(img: Path, log_cb: LogCallback = None) -> Path:
    try:
        with open(img, "rb") as f:
            magic = f.read(4)
    except OSError as exc:
        log.debug("Não foi possível ler %s (%s)", img, exc)
        return img
    if magic != b"\x3a\xff\x26\xed":
        return img
    raw = img.with_suffix(".raw.img")
    if raw.exists() and raw.stat().st_size > img.stat().st_size:
        return raw
    simg2img = _find_tool("simg2img")
    if not simg2img:
        _emit(f"Imagem sparse detectada ({img.name}), mas simg2img não encontrado.", log_cb, "warning")
        return img
    _emit(f"Convertendo sparse: {img.name} -> {raw.name}", log_cb)
    res = subprocess.run(
        [simg2img, str(img), str(raw)],
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
        text=True,
    )
    if res.returncode == 0 and raw.exists():
        return raw
    _emit((res.stdout or "")[-500:] or f"simg2img falhou ({res.returncode})", log_cb, "warning")
    return img


def _unpack_super_image(super_img: Path, out_dir: Path, log_cb: LogCallback = None) -> List[Path]:
    lpunpack = _find_tool("lpunpack")
    if not lpunpack:
        _emit("lpunpack não encontrado; não foi possível desempacotar super.img.", log_cb, "warning")
        return []
    ensure_dir(out_dir)
    _emit("Desempacotando super.img com lpunpack...", log_cb)
    res = subprocess.run(
        [lpunpack, "-o", str(out_dir), str(super_img)],
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
        text=True,
    )
    if res.returncode != 0:
        res2 = subprocess.run(
            [lpunpack, str(super_img), str(out_dir)],
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            text=True,
        )
        if res2.returncode != 0:
            _emit(
                ((res.stdout or "") + "\n" + (res2.stdout or "")).strip()[-800:] or "lpunpack falhou",
                log_cb,
                "warning",
            )
            return []
    imgs = sorted(out_dir.glob("*.img"))
    _emit(f"Super desempacotada: {len(imgs)} imagens.", log_cb)
    return imgs
