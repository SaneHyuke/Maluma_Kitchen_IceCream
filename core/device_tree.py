from __future__ import annotations

import importlib.util
import os
import re
import shutil
import stat
import subprocess
import sys
from dataclasses import dataclass, field
from pathlib import Path
from typing import Callable, Dict, Iterable, List, Optional, Sequence

from .logger import get_logger
from .utils import ensure_dir

log = get_logger()

LogCallback = Optional[Callable[[str], None]]

DEFAULT_PARTITIONS: tuple[str, ...] = ("system", "vendor", "product", "odm")
DEFAULT_IMAGES: tuple[str, ...] = ("boot.img", "dtbo.img", "recovery.img", "vendor_boot.img")
EXTRACT_UTILS_REPO = "https://github.com/LineageOS/android_tools_extract-utils.git"


@dataclass
class DeviceTreeResult:
    dump_dir: str
    output_dir: str
    device_tree_dir: str = ""
    vendor_tree_dir: str = ""
    vendor: str = ""
    codename: str = ""
    command: List[str] = field(default_factory=list)
    logs: List[str] = field(default_factory=list)
    installed_aospdtgen: bool = False
    installed_twrpdtgen: bool = False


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
        except Exception:
            pass


def _run_stream(
    cmd: Sequence[str],
    *,
    cwd: Optional[Path] = None,
    env: Optional[Dict[str, str]] = None,
    log_cb: LogCallback = None,
) -> subprocess.CompletedProcess[str]:
    """Run a command streaming stdout/stderr to the logger/UI callback."""
    _emit("$ " + " ".join(str(c) for c in cmd), log_cb)
    proc = subprocess.Popen(
        list(cmd),
        cwd=str(cwd) if cwd else None,
        env=env,
        stdin=subprocess.DEVNULL,
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
        text=True,
        bufsize=1,
        universal_newlines=True,
    )
    output: List[str] = []
    assert proc.stdout is not None
    for raw in proc.stdout:
        line = raw.rstrip("\n")
        output.append(line)
        _emit(line, log_cb)
    proc.wait()
    return subprocess.CompletedProcess(list(cmd), proc.returncode, "\n".join(output), "")


def _python_exe() -> str:
    # In PyInstaller frozen builds, sys.executable is the app binary, not Python.
    if getattr(sys, "frozen", False):
        for name in ("python3", "python"):
            p = shutil.which(name)
            if p:
                return p
        return "python3"
    return sys.executable


def _is_aospdtgen_installed(python_exe: Optional[str] = None) -> bool:
    exe = python_exe or _python_exe()
    # If we are inside a frozen app and no system python was found, check current env only.
    if getattr(sys, "frozen", False) and exe in ("python3", "python") and not shutil.which(exe):
        return False
    try:
        res = subprocess.run(
            [exe, "-c", "import importlib.util,sys;sys.exit(0 if importlib.util.find_spec('aospdtgen') else 1)"],
            stdin=subprocess.DEVNULL,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
            check=False,
            timeout=30,
        )
        return res.returncode == 0
    except Exception:
        return False


def _is_twrpdtgen_installed(python_exe: Optional[str] = None) -> bool:
    exe = python_exe or _python_exe()
    if getattr(sys, "frozen", False) and exe in ("python3", "python") and not shutil.which(exe):
        return False
    try:
        res = subprocess.run(
            [exe, "-c", "import importlib.util,sys;sys.exit(0 if importlib.util.find_spec('twrpdtgen') else 1)"],
            stdin=subprocess.DEVNULL,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
            check=False,
            timeout=30,
        )
        return res.returncode == 0
    except Exception:
        return False


def install_twrpdtgen(python_exe: Optional[str] = None, log_cb: LogCallback = None) -> bool:
    exe = python_exe or _python_exe()
    if _is_twrpdtgen_installed(exe):
        _emit("twrpdtgen já está instalado.", log_cb)
        return True
    _emit("twrpdtgen não encontrado. Instalando via pip...", log_cb, "warning")
    ok_install = _pip_install("twrpdtgen", exe, log_cb=log_cb)
    if not ok_install:
        _emit("Falha ao instalar twrpdtgen via pip.", log_cb, "error")
        return False
    ok = _is_twrpdtgen_installed(exe)
    if ok:
        _emit("twrpdtgen instalado com sucesso.", log_cb)
        return True
    cli = shutil.which("twrpdtgen")
    if cli:
        _emit(f"twrpdtgen instalado (CLI): {cli}", log_cb)
        return True
    _emit("Instalação concluída, mas o módulo twrpdtgen não foi detectado no Python atual.", log_cb, "error")
    return False


def _pip_install(pkg: str, python_exe: str, log_cb: LogCallback = None) -> bool:
    """Try to install a package with pip using several fallbacks."""
    candidates: List[List[str]] = [
        [python_exe, "-m", "pip", "install", "--upgrade", "--disable-pip-version-check", pkg],
    ]
    # ensurepip may provide pip inside minimal venvs
    candidates.append([python_exe, "-m", "ensurepip", "--upgrade"])
    pip3 = shutil.which("pip3")
    pip = shutil.which("pip")
    if pip3:
        candidates.append([pip3, "install", "--upgrade", "--disable-pip-version-check", pkg])
    if pip and pip != pip3:
        candidates.append([pip, "install", "--upgrade", "--disable-pip-version-check", pkg])

    # First attempt: direct pip module
    cmd = candidates[0]
    res = _run_stream(cmd, log_cb=log_cb)
    if res.returncode == 0:
        return True

    # If pip module missing, try ensurepip then retry
    if "No module named pip" in (res.stdout or "") or res.returncode != 0:
        _emit("pip não disponível no venv; tentando ensurepip...", log_cb, "warning")
        res_ep = _run_stream([python_exe, "-m", "ensurepip", "--upgrade"], log_cb=log_cb)
        if res_ep.returncode == 0:
            res2 = _run_stream(candidates[0], log_cb=log_cb)
            if res2.returncode == 0:
                return True

    # Fallback to system pip executables
    for cmd in candidates[2:]:
        res = _run_stream(cmd, log_cb=log_cb)
        if res.returncode == 0:
            return True
    return False


def install_aospdtgen(python_exe: Optional[str] = None, log_cb: LogCallback = None) -> bool:
    """Install aospdtgen via pip. Returns True when available afterwards."""
    exe = python_exe or _python_exe()
    if _is_aospdtgen_installed(exe):
        _emit("aospdtgen já está instalado.", log_cb)
        return True
    _emit("aospdtgen não encontrado. Instalando via pip...", log_cb, "warning")
    ok_install = _pip_install("aospdtgen", exe, log_cb=log_cb)
    if not ok_install:
        _emit("Falha ao instalar aospdtgen via pip.", log_cb, "error")
        return False
    ok = _is_aospdtgen_installed(exe)
    if ok:
        _emit("aospdtgen instalado com sucesso.", log_cb)
        return True
    cli = shutil.which("aospdtgen")
    if cli:
        _emit(f"aospdtgen instalado (CLI): {cli}", log_cb)
        return True
    _emit("Instalação concluída, mas o módulo aospdtgen não foi detectado no Python atual.", log_cb, "error")
    return False


def _safe_link_or_copy(src: Path, dst: Path, log_cb: LogCallback = None) -> None:
    if dst.exists() or dst.is_symlink():
        return
    ensure_dir(dst.parent)
    try:
        os.symlink(src, dst)
        _emit(f"Link criado: {dst.name} -> {src}", log_cb, "debug")
    except Exception:
        if src.is_dir():
            shutil.copytree(src, dst, symlinks=True)
        else:
            shutil.copy2(src, dst)
        _emit(f"Copiado: {src} -> {dst}", log_cb, "debug")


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


def _find_tool(*names: str) -> Optional[str]:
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


def _decompress_lz4_file(src: Path, dst: Path, log_cb: LogCallback = None) -> bool:
    if dst.exists():
        return True
    _emit(f"Descomprimindo LZ4: {src.name}", log_cb)
    try:
        import lz4.frame  # type: ignore
        with lz4.frame.open(src, "rb") as fsrc, open(dst, "wb") as fdst:
            shutil.copyfileobj(fsrc, fdst)
        return True
    except Exception:
        pass
    lz4bin = _find_tool("lz4")
    if lz4bin:
        res = subprocess.run([lz4bin, "-d", "-f", str(src), str(dst)], stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)
        if res.returncode == 0 and dst.exists():
            return True
        _emit((res.stdout or "")[-500:] or f"lz4 falhou ({res.returncode})", log_cb, "warning")
    return False


def _unsparse_image(img: Path, log_cb: LogCallback = None) -> Path:
    try:
        with open(img, "rb") as f:
            magic = f.read(4)
    except Exception:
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
    res = subprocess.run([simg2img, str(img), str(raw)], stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)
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
    res = subprocess.run([lpunpack, "-o", str(out_dir), str(super_img)], stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)
    if res.returncode != 0:
        res2 = subprocess.run([lpunpack, str(super_img), str(out_dir)], stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)
        if res2.returncode != 0:
            _emit(((res.stdout or "") + "\n" + (res2.stdout or "")).strip()[-800:] or "lpunpack falhou", log_cb, "warning")
            return []
    imgs = sorted(out_dir.glob("*.img"))
    _emit(f"Super desempacotada: {len(imgs)} imagens.", log_cb)
    return imgs


def _extract_fs_image(img: Path, out_dir: Path, log_cb: LogCallback = None) -> bool:
    if out_dir.exists() and any(out_dir.iterdir()):
        return True
    ensure_dir(out_dir)
    try:
        with open(img, "rb") as f:
            b = f.read(4096)
    except Exception:
        b = b""
    is_erofs = len(b) > 1026 and b[1024:1026] == b"\xe2\xe1"
    is_ext = len(b) > 1082 and b[1080:1082] == b"\x53\xef"

    if is_erofs:
        fsck = _find_tool("fsck.erofs")
        if fsck:
            _emit(f"Extraindo EROFS: {img.name}", log_cb)
            res = subprocess.run([fsck, f"--extract={out_dir}", str(img)], stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)
            if res.returncode == 0:
                return True
            _emit((res.stdout or "")[-500:] or "fsck.erofs falhou", log_cb, "warning")

    seven = _find_tool("7z", "7zz", "7za")
    if seven:
        _emit(f"Extraindo imagem com 7z: {img.name}", log_cb)
        res = subprocess.run([seven, "x", "-y", str(img), f"-o{out_dir}"], stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)
        if res.returncode == 0:
            return True
        _emit((res.stdout or "")[-500:] or "7z falhou", log_cb, "warning")

    if is_ext:
        debugfs = _find_tool("debugfs")
        if debugfs:
            _emit(f"Extraindo EXT4 com debugfs: {img.name}", log_cb)
            cmd = f"rdump / {out_dir}"
            res = subprocess.run([debugfs, "-R", cmd, str(img)], stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)
            if res.returncode == 0:
                return True
            _emit((res.stdout or "")[-500:] or "debugfs falhou", log_cb, "warning")

    _emit(f"Não foi possível extrair {img.name} automaticamente.", log_cb, "warning")
    return False


def _auto_unpack_dump(work_dir: Path, include_product_odm: bool, log_cb: LogCallback = None) -> None:
    """Best-effort auto extraction for common Samsung/AOSP layouts in work/."""
    work_dir = Path(work_dir)

    ap_tars = sorted(work_dir.glob("AP_*.tar.md5")) + sorted(work_dir.glob("AP_*.tar"))
    super_img = work_dir / "super.img"
    super_lz4 = work_dir / "super.img.lz4"
    if ap_tars and not super_img.exists() and not super_lz4.exists():
        ap = ap_tars[0]
        _emit(f"Extraindo AP tar: {ap.name}", log_cb)
        try:
            import tarfile
            with tarfile.open(ap, "r:*") as tf:
                for m in tf.getmembers():
                    name = m.name.lower()
                    if name.endswith((".img.lz4", ".img", ".bin")):
                        dest = work_dir / Path(m.name).name
                        if not dest.exists():
                            m.name = Path(m.name).name
                            tf.extract(m, work_dir)
            _emit("AP extraído.", log_cb)
        except Exception as e:
            _emit(f"Falha ao extrair AP: {e}", log_cb, "warning")

    for lz4_path in sorted(work_dir.glob("*.lz4")):
        dst = work_dir / lz4_path.name[:-4]
        if not dst.exists():
            _decompress_lz4_file(lz4_path, dst, log_cb=log_cb)

    super_img = work_dir / "super.img"
    if super_img.exists():
        super_out = work_dir / "super_out"
        need_parts = [p for p in (DEFAULT_PARTITIONS if include_product_odm else ("system", "vendor")) if not (work_dir / p).is_dir()]
        if need_parts:
            usable_super = _unsparse_image(super_img, log_cb=log_cb)
            imgs = list(super_out.glob("*.img")) if super_out.exists() else []
            if not imgs:
                imgs = _unpack_super_image(usable_super, super_out, log_cb=log_cb)
            for img in imgs:
                part = img.stem.lower()
                if part not in {"system", "vendor", "product", "odm", "system_ext", "mi_ext"}:
                    continue
                if part in {"product", "odm"} and not include_product_odm:
                    continue
                target = work_dir / part
                _extract_fs_image(img, target, log_cb=log_cb)


def prepare_dump_dir(
    project,
    *,
    include_partitions: Sequence[str] = DEFAULT_PARTITIONS,
    include_images: Sequence[str] = DEFAULT_IMAGES,
    include_product_odm: bool = True,
    log_cb: LogCallback = None,
) -> Path:
    """Prepare/normalize the project work dir as an aospdtgen-compatible dump root.

    Reuses ``project.work_dir`` and ensures expected partition directories and
    boot images are available at the dump root.
    """
    work_dir = Path(project.work_dir)
    project_dir = Path(project.dir)
    ensure_dir(work_dir)

    partitions = list(include_partitions)
    if not include_product_odm:
        partitions = [p for p in partitions if p not in {"product", "odm"}]

    _emit(f"Preparando dump para aospdtgen em: {work_dir}", log_cb)

    # Best-effort: auto-unpack Samsung/AOSP firmware artifacts found in work/
    try:
        _auto_unpack_dump(work_dir, include_product_odm=include_product_odm, log_cb=log_cb)
    except Exception as e:
        _emit(f"Auto-unpack falhou (continuando): {e}", log_cb, "warning")

    for part in partitions:
        target = work_dir / part
        if target.is_dir():
            _emit(f"Partição encontrada: {part}/", log_cb)
            continue
        found = _find_partition_dir(work_dir, part)
        if found and found.resolve() != target.resolve():
            _safe_link_or_copy(found, target, log_cb)
            _emit(f"Partição mapeada: {part}/ -> {found}", log_cb)
        else:
            _emit(f"Partição ausente (ok se não existir no device): {part}/", log_cb, "warning")

    for image_name in include_images:
        target = work_dir / image_name
        if target.exists():
            _emit(f"Imagem encontrada: {image_name}", log_cb)
            continue
        found = _find_image(work_dir, project_dir, image_name)
        if found and found.resolve() != target.resolve():
            _safe_link_or_copy(found, target, log_cb)
            _emit(f"Imagem mapeada: {image_name} -> {found}", log_cb)
        else:
            _emit(f"Imagem ausente (opcional): {image_name}", log_cb, "warning")

    # aospdtgen also likes a plain "system/system" or "vendor/vendor" layout in some dumps;
    # we don't rewrite contents, we only ensure the root-level dirs exist.
    return work_dir


def _find_device_tree_dir(output_dir: Path) -> Optional[Path]:
    """Locate a generated device tree dir (contains BoardConfig.mk or extract-files.*)."""
    if not output_dir.exists():
        return None
    markers = ("BoardConfig.mk", "lineage_*.mk", "extract-files.py", "extract-files.sh", "proprietary-files.txt")
    # direct
    for marker in ("BoardConfig.mk", "extract-files.py", "extract-files.sh"):
        if (output_dir / marker).exists():
            return output_dir
    # common layout: output_dir/device/<vendor>/<codename>
    candidates: List[Path] = []
    for board in output_dir.rglob("BoardConfig.mk"):
        candidates.append(board.parent)
    if not candidates:
        for ef in output_dir.rglob("extract-files.py"):
            candidates.append(ef.parent)
    if not candidates:
        for ef in output_dir.rglob("extract-files.sh"):
            candidates.append(ef.parent)
    if not candidates:
        return None
    # prefer deepest path containing device/vendor/codename structure
    def score(p: Path) -> tuple[int, int]:
        parts = [x.lower() for x in p.parts]
        has_device = 1 if "device" in parts else 0
        return (has_device, -len(p.parts))

    candidates.sort(key=score, reverse=True)
    return candidates[0]


def _parse_vendor_codename(device_tree_dir: Path) -> tuple[str, str]:
    """Infer vendor/codename from generated scripts or path."""
    # Prefer values from generated scripts (most reliable).
    for name in ("extract-files.py", "setup-makefiles.py", "device.mk", "lineage_*.mk"):
        candidates = list(device_tree_dir.glob(name)) if "*" in name else [device_tree_dir / name]
        for script in candidates:
            if not script.exists():
                continue
            try:
                txt = script.read_text(encoding="utf-8", errors="ignore")
            except Exception:
                continue
            m = re.search(r"device/([^/\s\"']+)/([^/\s\"']+)", txt)
            if m:
                return m.group(1), m.group(2)
    # Fallback: path containing device/<vendor>/<codename>
    parts = list(device_tree_dir.parts)
    lower = [p.lower() for p in parts]
    if "device" in lower:
        i = lower.index("device")
        if i + 2 < len(parts):
            return parts[i + 1], parts[i + 2]
    return "", device_tree_dir.name


def _fix_permissions(root: Path, log_cb: LogCallback = None) -> None:
    """Make generated scripts executable."""
    if not root.exists():
        return
    exts = {".py", ".sh"}
    names = {"extract-files.py", "extract-files.sh", "setup-makefiles.py", "setup-makefiles.sh"}
    for p in root.rglob("*"):
        if not p.is_file():
            continue
        if p.name in names or p.suffix in exts and p.name.startswith("extract"):
            try:
                mode = p.stat().st_mode
                p.chmod(mode | stat.S_IXUSR | stat.S_IXGRP | stat.S_IXOTH)
            except Exception:
                pass
    _emit(f"Permissões ajustadas em: {root}", log_cb, "debug")


def _normalize_device_tree_output(output_dir: Path, log_cb: LogCallback = None) -> Optional[Path]:
    """Ensure output contains device/<vendor>/<codename>/; return detected device tree dir."""
    dt = _find_device_tree_dir(output_dir)
    if dt is None:
        return None
    vendor, codename = _parse_vendor_codename(dt)
    if not vendor or not codename:
        return dt

    # Avoid double "device/device/..." when output_dir is already the device dir.
    if output_dir.name.lower() == "device":
        expected = output_dir / vendor / codename
    else:
        expected = output_dir / "device" / vendor / codename
    try:
        if dt.resolve() == expected.resolve():
            return dt
    except Exception:
        pass

    parts_lower = [p.lower() for p in dt.parts]
    # Already in a device/<vendor>/<codename> path
    if "device" in parts_lower and len(parts_lower) >= parts_lower.index("device") + 3:
        return dt

    # If dt is the output_dir itself (flat generation), move contents into expected.
    try:
        same_root = dt.resolve() == output_dir.resolve()
    except Exception:
        same_root = str(dt) == str(output_dir)

    ensure_dir(expected.parent)
    if expected.exists() and any(expected.iterdir()):
        return expected

    try:
        if same_root:
            tmp = output_dir.parent / (output_dir.name + "_tmp_dt")
            if tmp.exists():
                shutil.rmtree(tmp)
            shutil.move(str(dt), str(tmp))
            ensure_dir(expected.parent)
            shutil.move(str(tmp), str(expected))
        else:
            if expected.exists():
                shutil.rmtree(expected)
            shutil.move(str(dt), str(expected))
        _emit(f"Device tree normalizada para: {expected}", log_cb)
        return expected
    except Exception as e:
        _emit(f"Não foi possível mover device tree para layout padrão: {e}", log_cb, "warning")
        return dt


def generate_device_tree(
    dump_path: str | Path,
    output_dir: str | Path,
    *,
    python_exe: Optional[str] = None,
    auto_install: bool = True,
    log_cb: LogCallback = None,
    timeout: Optional[int] = None,
) -> DeviceTreeResult:
    """Generate a LineageOS/AOSP device tree from a dump using aospdtgen."""
    dump = Path(dump_path)
    out = Path(output_dir)
    if not dump.exists():
        raise FileNotFoundError(f"Dump não encontrado: {dump}")
    ensure_dir(out)

    exe = python_exe or _python_exe()
    _emit(f"Python para ferramentas: {exe}", log_cb)
    installed = False
    if not _is_aospdtgen_installed(exe):
        if auto_install:
            installed = install_aospdtgen(exe, log_cb=log_cb)
            if not installed:
                raise RuntimeError(
                    "aospdtgen não está instalado e a instalação automática falhou. "
                    "Instale manualmente com: pip install aospdtgen"
                )
        else:
            raise RuntimeError(
                "aospdtgen não está instalado. Instale com: pip install aospdtgen"
            )

    # Prefer module in current python; fallback to aospdtgen CLI on PATH.
    if _is_aospdtgen_installed(exe):
        cmd = [exe, "-m", "aospdtgen", str(dump), "-o", str(out)]
    else:
        cli = shutil.which("aospdtgen")
        if cli:
            cmd = [cli, str(dump), "-o", str(out)]
        else:
            cmd = [exe, "-m", "aospdtgen", str(dump), "-o", str(out)]
    _emit(f"Gerando device tree (aospdtgen)...", log_cb)
    _emit(f"Dump: {dump}", log_cb)
    _emit(f"Saída: {out}", log_cb)
    res = _run_stream(cmd, cwd=out, log_cb=log_cb)
    if res.returncode != 0:
        raise RuntimeError(f"aospdtgen falhou com código {res.returncode}. Veja os logs acima.")

    dt_dir = _normalize_device_tree_output(out, log_cb=log_cb)
    if dt_dir is None:
        # Sometimes aospdtgen writes to CWD or a nested folder; search more aggressively.
        dt_dir = _find_device_tree_dir(out) or _find_device_tree_dir(dump.parent)
    if dt_dir is None:
        raise RuntimeError(
            "aospdtgen terminou, mas a device tree gerada não foi localizada no diretório de saída."
        )

    _fix_permissions(dt_dir, log_cb=log_cb)
    vendor, codename = _parse_vendor_codename(dt_dir)
    _emit(f"Device tree pronta: {dt_dir}", log_cb)
    if vendor or codename:
        _emit(f"Vendor/Codename detectados: {vendor}/{codename}", log_cb)

    return DeviceTreeResult(
        dump_dir=str(dump),
        output_dir=str(out),
        device_tree_dir=str(dt_dir),
        vendor=vendor,
        codename=codename,
        command=cmd,
        installed_aospdtgen=installed,
    )


def _find_twrp_image(source: Path) -> Optional[Path]:
    """Locate the stock recovery/boot image twrpdtgen expects.

    twrpdtgen takes a recovery image (or boot image on A/B devices). Accept
    either an explicit image file or a dump directory containing the image.
    """
    if source.is_file():
        return source
    if not source.is_dir():
        return None

    # Prefer a dedicated recovery image when present, then boot.img for A/B.
    for name in ("recovery.img", "boot.img"):
        direct = source / name
        if direct.is_file():
            return direct
    ignored_dirs = {".git", "output", "outputs", "dist", "build", "backup", "_aosp_staging"}
    for name in ("recovery.img", "boot.img"):
        for cand in sorted(source.rglob(name)):
            if cand.is_file() and not any(part in ignored_dirs for part in cand.parts):
                return cand
    for pattern in ("recovery*.img", "boot*.img"):
        matches = sorted(p for p in source.glob(pattern) if p.is_file())
        if matches:
            return matches[0]
    return None


def generate_twrp_device_tree(
    dump_or_image: str | Path,
    output_dir: str | Path,
    *,
    python_exe: Optional[str] = None,
    auto_install: bool = True,
    log_cb: LogCallback = None,
) -> DeviceTreeResult:
    """Generate a TWRP-compatible device tree using twrpdtgen.

    ``dump_or_image`` may be a path to ``recovery.img``/``boot.img`` or a dump
    directory containing one of those images. Generated tree is normalized to
    ``<output_dir>/device/<vendor>/<codename>``.
    """
    source = Path(dump_or_image)
    out = Path(output_dir)
    if not source.exists():
        raise FileNotFoundError(f"Dump ou imagem não encontrado: {source}")
    image = _find_twrp_image(source)
    if image is None:
        raise FileNotFoundError(
            f"Nenhuma imagem recovery.img ou boot.img encontrada em: {source}"
        )
    ensure_dir(out)

    exe = python_exe or _python_exe()
    _emit(f"Python para ferramentas: {exe}", log_cb)
    installed = False
    if not _is_twrpdtgen_installed(exe):
        if auto_install:
            installed = install_twrpdtgen(exe, log_cb=log_cb)
            if not installed:
                raise RuntimeError(
                    "twrpdtgen não está instalado e a instalação automática falhou. "
                    "Instale manualmente com: pip install twrpdtgen"
                )
        else:
            raise RuntimeError(
                "twrpdtgen não está instalado. Instale com: pip install twrpdtgen"
            )

    cli = shutil.which("twrpdtgen")
    if _is_twrpdtgen_installed(exe):
        cmd = [exe, "-m", "twrpdtgen", str(image), "-o", str(out)]
    elif cli:
        cmd = [cli, str(image), "-o", str(out)]
    else:
        cmd = [exe, "-m", "twrpdtgen", str(image), "-o", str(out)]
    _emit("Gerando TWRP device tree (twrpdtgen)...", log_cb)
    _emit(f"Imagem: {image}", log_cb)
    _emit(f"Saída: {out}", log_cb)
    res = _run_stream(cmd, cwd=out, log_cb=log_cb)
    if res.returncode != 0:
        raise RuntimeError(
            f"twrpdtgen falhou com código {res.returncode}. Veja os logs acima."
        )

    dt_dir = _find_device_tree_dir(out)
    if dt_dir is None:
        raise RuntimeError(
            "twrpdtgen terminou, mas a TWRP device tree não foi localizada no diretório de saída."
        )

    normalized = _normalize_device_tree_output(out, log_cb=log_cb)
    if normalized is not None:
        dt_dir = normalized
    _fix_permissions(dt_dir, log_cb=log_cb)
    vendor, codename = _parse_vendor_codename(dt_dir)
    if not vendor or not codename:
        try:
            rel_parts = dt_dir.resolve().relative_to(out.resolve()).parts
            if len(rel_parts) >= 2:
                vendor, codename = rel_parts[-2], rel_parts[-1]
        except Exception:
            pass
    _emit(f"TWRP device tree pronta: {dt_dir}", log_cb)
    if vendor or codename:
        _emit(f"Vendor/Codename detectados: {vendor}/{codename}", log_cb)

    return DeviceTreeResult(
        dump_dir=str(source),
        output_dir=str(out),
        device_tree_dir=str(dt_dir),
        vendor=vendor,
        codename=codename,
        command=cmd,
        installed_twrpdtgen=installed,
    )


def ensure_extract_utils(tools_dir: str | Path, log_cb: LogCallback = None) -> Path:
    """Ensure LineageOS extract-utils is available locally."""
    tools = Path(tools_dir)
    # Accept either tools_dir being the extract-utils repo itself or its parent.
    if (tools / "extract_utils").is_dir() and (tools / "extract.py").exists():
        _emit(f"extract-utils já disponível: {tools}", log_cb)
        return tools
    candidate = tools / "extract-utils"
    if (candidate / "extract_utils").is_dir():
        _emit(f"extract-utils já disponível: {candidate}", log_cb)
        return candidate

    ensure_dir(tools)
    target = candidate
    git = shutil.which("git")
    if not git:
        raise RuntimeError(
            "git não encontrado no sistema. Instale o git para clonar android_tools_extract-utils."
        )
    _emit(f"Clonando extract-utils em: {target}", log_cb)
    res = _run_stream([git, "clone", "--depth", "1", EXTRACT_UTILS_REPO, str(target)], log_cb=log_cb)
    if res.returncode != 0 or not (target / "extract_utils").is_dir():
        raise RuntimeError("Falha ao clonar LineageOS/android_tools_extract-utils.")
    _emit("extract-utils pronto.", log_cb)
    return target


def _copy_tree(src: Path, dst: Path) -> None:
    if dst.exists():
        shutil.rmtree(dst)
    shutil.copytree(src, dst, symlinks=True)


def _stage_android_root(
    *,
    device_tree_dir: Path,
    staging_root: Path,
    extract_utils_dir: Path,
    log_cb: LogCallback = None,
) -> Path:
    vendor, codename = _parse_vendor_codename(device_tree_dir)
    if not vendor or not codename:
        raise RuntimeError(
            "Não foi possível detectar vendor/codename da device tree. "
            "Esperado layout device/<vendor>/<codename>/."
        )
    staged_dt = staging_root / "device" / vendor / codename
    ensure_dir(staged_dt.parent)
    _emit(f"Preparando staging Android root: {staging_root}", log_cb)
    _copy_tree(device_tree_dir, staged_dt)

    tools_target = staging_root / "tools" / "extract-utils"
    ensure_dir(tools_target.parent)
    if tools_target.exists() or tools_target.is_symlink():
        if tools_target.is_symlink() or tools_target.is_file():
            tools_target.unlink()
        else:
            shutil.rmtree(tools_target)
    try:
        os.symlink(extract_utils_dir, tools_target)
    except Exception:
        shutil.copytree(extract_utils_dir, tools_target, symlinks=True)

    ensure_dir(staging_root / "vendor")
    return staged_dt


def _find_extract_script(device_tree_dir: Path) -> Optional[Path]:
    for name in ("extract-files.py", "extract_files.py", "extract-files.sh"):
        p = device_tree_dir / name
        if p.exists():
            return p
    return None


def _run_setup_makefiles(device_tree_dir: Path, env: Dict[str, str], log_cb: LogCallback = None) -> None:
    for name in ("setup-makefiles.py", "setup-makefiles.sh"):
        p = device_tree_dir / name
        if not p.exists():
            continue
        _emit(f"Executando {name}...", log_cb)
        if p.suffix == ".py":
            cmd = [_python_exe(), str(p)]
        else:
            bash = shutil.which("bash") or "/bin/bash"
            cmd = [bash, str(p)]
        res = _run_stream(cmd, cwd=device_tree_dir, env=env, log_cb=log_cb)
        if res.returncode != 0:
            _emit(f"{name} terminou com código {res.returncode} (continuando).", log_cb, "warning")
        return


def extract_vendor_blobs(
    device_tree_dir: str | Path,
    dump_path: str | Path,
    output_dir: str | Path,
    *,
    tools_dir: Optional[str | Path] = None,
    log_cb: LogCallback = None,
) -> DeviceTreeResult:
    """Run extract-files from the device tree against a local dump and collect vendor tree."""
    dt_dir = Path(device_tree_dir)
    dump = Path(dump_path)
    out = Path(output_dir)
    if not dt_dir.exists():
        raise FileNotFoundError(f"Device tree não encontrada: {dt_dir}")
    if not dump.exists():
        raise FileNotFoundError(f"Dump não encontrado: {dump}")

    script = _find_extract_script(dt_dir)
    if not script:
        raise RuntimeError(
            "extract-files.py/.sh não encontrado na device tree. Gere a device tree primeiro."
        )

    # Tools dir default: <repo_root>/tools
    if tools_dir is None:
        # core/device_tree.py -> <root>/core/device_tree.py
        repo_root = Path(__file__).resolve().parents[1]
        tools_dir = repo_root / "tools"
    extract_utils = ensure_extract_utils(tools_dir, log_cb=log_cb)

    vendor, codename = _parse_vendor_codename(dt_dir)
    if not vendor or not codename:
        raise RuntimeError("Não foi possível determinar vendor/codename da device tree.")

    staging_root = out / "_aosp_staging"
    if staging_root.exists():
        shutil.rmtree(staging_root, ignore_errors=True)
    ensure_dir(out)

    staged_dt = _stage_android_root(
        device_tree_dir=dt_dir,
        staging_root=staging_root,
        extract_utils_dir=extract_utils,
        log_cb=log_cb,
    )
    _fix_permissions(staged_dt, log_cb=log_cb)

    # Some generated scripts resolve paths relative to an unexpected root.
    # Mirror the device tree at the path they may expect.
    fallback_dt = Path(__file__).resolve().parents[1] / "device" / vendor / codename
    try:
        ensure_dir(fallback_dt.parent)
        if not fallback_dt.exists():
            os.symlink(staged_dt, fallback_dt)
            _emit(f"Symlink compat criado: {fallback_dt} -> {staged_dt}", log_cb, "debug")
    except Exception:
        pass

    env = os.environ.copy()
    # Make extract-utils importable regardless of shebang handling.
    pythonpath_parts = [str(extract_utils), str(staging_root / "tools" / "extract-utils")]
    old_pp = env.get("PYTHONPATH", "")
    if old_pp:
        pythonpath_parts.append(old_pp)
    env["PYTHONPATH"] = os.pathsep.join(pythonpath_parts)
    env.setdefault("ANDROID_BUILD_TOP", str(staging_root))

    _emit(f"Extraindo blobs proprietários...", log_cb)
    _emit(f"Device tree: {staged_dt}", log_cb)
    _emit(f"Dump: {dump}", log_cb)

    # Try common invocation styles.
    cmd_variants: List[List[str]] = []
    if script.suffix == ".py":
        cmd_variants.append([_python_exe(), str(staged_dt / script.name), str(dump)])
        cmd_variants.append([_python_exe(), str(staged_dt / script.name), "--kang", str(dump)])
    else:
        bash = shutil.which("bash") or "/bin/bash"
        cmd_variants.append([bash, str(staged_dt / script.name), str(dump)])

    success = False
    last_code = 1
    last_cmd: List[str] = []
    for cmd in cmd_variants:
        last_cmd = cmd
        res = _run_stream(cmd, cwd=staged_dt, env=env, log_cb=log_cb)
        last_code = res.returncode
        if res.returncode == 0:
            success = True
            break
        _emit(
            f"Tentativa falhou (exit {res.returncode})."
            + (" Tentando modo alternativo..." if cmd != cmd_variants[-1] else ""),
            log_cb,
            "warning",
        )

    # Some setups require setup-makefiles to generate vendor makefiles after extraction.
    _run_setup_makefiles(staged_dt, env, log_cb=log_cb)

    staged_vendor = staging_root / "vendor" / vendor / codename
    if not staged_vendor.exists():
        # Some scripts may output to vendor/<vendor>/<device> using different naming.
        alt = staging_root / "vendor" / vendor
        if alt.exists():
            # pick first child if codename mismatch
            children = [p for p in alt.iterdir() if p.is_dir()]
            if len(children) == 1:
                staged_vendor = children[0]

    if not staged_vendor.exists():
        if not success:
            raise RuntimeError(
                f"extract-files falhou (exit {last_code}) e a vendor tree não foi gerada."
            )
        raise RuntimeError(
            "extract-files terminou, mas a pasta vendor tree não foi encontrada em "
            f"{staging_root / 'vendor' / vendor / codename}."
        )

    final_vendor = out / "vendor" / vendor / codename
    ensure_dir(final_vendor.parent)
    if final_vendor.exists():
        shutil.rmtree(final_vendor)
    shutil.copytree(staged_vendor, final_vendor, symlinks=True)

    # Also copy proprietary-files.txt for convenience if present.
    prop = staged_dt / "proprietary-files.txt"
    if prop.exists():
        shutil.copy2(prop, final_vendor / "proprietary-files.txt")

    _emit(f"Vendor tree pronta: {final_vendor}", log_cb)
    _emit(
        "Arquivos gerados: "
        + ", ".join(
            name
            for name in ("proprietary-files.txt", "Android.bp", f"{codename}-vendor.mk", "BoardConfigVendor.mk")
            if (final_vendor / name).exists()
        ),
        log_cb,
    )

    return DeviceTreeResult(
        dump_dir=str(dump),
        output_dir=str(out),
        device_tree_dir=str(staged_dt),
        vendor_tree_dir=str(final_vendor),
        vendor=vendor,
        codename=codename,
        command=last_cmd,
    )


def _extract_dtb_blobs(image_path: Path, out_dir: Path, log_cb: LogCallback = None) -> List[Path]:
    """Extract DTB blobs from an image by scanning for the FDT magic."""
    data = image_path.read_bytes()
    magic = b"\xd0\x0d\xfe\xed"
    offsets: List[int] = []
    start = 0
    while True:
        idx = data.find(magic, start)
        if idx == -1:
            break
        offsets.append(idx)
        start = idx + 4
    if not offsets:
        _emit(f"Nenhum DTB encontrado em {image_path.name}", log_cb, "warning")
        return []
    ensure_dir(out_dir)
    written: List[Path] = []
    for i, off in enumerate(offsets):
        # FDT header: magic(4) totalsize(4) ...
        if off + 8 > len(data):
            continue
        total_size = int.from_bytes(data[off + 4:off + 8], "big")
        if total_size <= 0 or off + total_size > len(data):
            # fallback: slice to next offset or end
            end = offsets[i + 1] if i + 1 < len(offsets) else len(data)
            blob = data[off:end]
        else:
            blob = data[off:off + total_size]
        name = f"{image_path.stem}_{i:02d}.dtb" if len(offsets) > 1 else f"{image_path.stem}.dtb"
        out = out_dir / name
        out.write_bytes(blob)
        written.append(out)
    _emit(f"Extraídos {len(written)} DTB(s) de {image_path.name} -> {out_dir}", log_cb)
    return written


def _decompile_dtb(dtb: Path, dts: Path, log_cb: LogCallback = None) -> bool:
    dtc = shutil.which("dtc")
    if not dtc:
        return False
    ensure_dir(dts.parent)
    res = subprocess.run(
        [dtc, "-I", "dtb", "-O", "dts", "-o", str(dts), str(dtb)],
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
        text=True,
        check=False,
    )
    if res.returncode == 0 and dts.exists():
        _emit(f"DTS gerado: {dts.name}", log_cb)
        return True
    _emit(f"Falha ao decompilar {dtb.name} com dtc (exit {res.returncode})", log_cb, "warning")
    return False


def extract_kernel_device_tree(
    dump_path: str | Path,
    output_dir: str | Path,
    *,
    log_cb: LogCallback = None,
) -> Dict[str, object]:
    """Extract DTB/DTS (kernel device tree artifacts) from boot/dtbo/vendor_boot images."""
    dump = Path(dump_path)
    out = Path(output_dir)
    if not dump.exists():
        raise FileNotFoundError(f"Dump não encontrado: {dump}")
    ensure_dir(out)

    image_names = ["boot.img", "dtbo.img", "vendor_boot.img", "recovery.img"]
    found_images: List[Path] = []
    for name in image_names:
        p = dump / name
        if p.is_file():
            found_images.append(p)
        else:
            # also look one level deeper
            matches = list(dump.rglob(name))
            if matches:
                found_images.append(matches[0])

    if not found_images:
        raise RuntimeError("Nenhuma imagem boot/dtbo/vendor_boot/recovery encontrada no dump.")

    dtb_dir = out / "dtb"
    dts_dir = out / "dts"
    ensure_dir(dtb_dir)
    ensure_dir(dts_dir)

    all_dtbs: List[Path] = []
    for img in found_images:
        _emit(f"Analisando {img.name}...", log_cb)
        target_dtb_dir = dtb_dir / img.stem
        dtbs = _extract_dtb_blobs(img, target_dtb_dir, log_cb=log_cb)
        all_dtbs.extend(dtbs)
        for dtb in dtbs:
            dts = dts_dir / img.stem / (dtb.stem + ".dts")
            _decompile_dtb(dtb, dts, log_cb=log_cb)

    dtc = shutil.which("dtc")
    if not dtc:
        _emit("dtc não encontrado no PATH; DTBs extraídos, mas DTS não foi gerado.", log_cb, "warning")

    result = {
        "images": [str(p) for p in found_images],
        "dtb_dir": str(dtb_dir),
        "dts_dir": str(dts_dir),
        "dtb_count": len(all_dtbs),
    }
    _emit(f"Kernel device tree extraído: {len(all_dtbs)} DTB(s). Saída: {out}", log_cb)
    return result
