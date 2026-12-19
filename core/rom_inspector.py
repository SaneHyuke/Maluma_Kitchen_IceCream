"""Real ROM metadata inspection for the CRB-style Workspace cards.

The inspector only reads data already present in a project folder:

* ``build.prop`` (device/build/security patch/props),
* ``boot.img``/``init_boot.img`` (kernel version, page size),
* ``fstab*`` files extracted from ramdisks (filesystems, verity/encryption),
* partition ``.img`` files (ext4/f2fs/erofs magic + EROFS compression mask).

Everything is best-effort: a missing or unreadable source leaves the field
empty, never raised to the caller. Scans are bounded so huge projects cannot
freeze the caller (the UI still runs it in a thread pool).
"""
from __future__ import annotations

import gzip
import hashlib
import re
import struct
import zlib
from dataclasses import dataclass, field
from pathlib import Path
from typing import Dict, Iterable, List, Optional, Tuple

from .config import PARTITIONS_COMMON
from .logger import get_logger

log = get_logger()

_MAX_SCAN = 6000
_MAX_TEXT = 2 * 1024 * 1024
_MAX_KERNEL_READ = 8 * 1024 * 1024

_FS_TYPES = ("ext4", "f2fs", "erofs", "squashfs", "vfat")
_EROFS_COMPS = {1: "lz4", 2: "lzma", 4: "deflate", 8: "zstd"}
_IMAGE_EXTS = (".img",)
_MD5_LINE = re.compile(r"^([0-9a-fA-F]{32})\s+[* ]?(.+)$")


@dataclass
class DeviceInfo:
    """Fields rendered by the Workspace "Device" card."""

    name: str = ""
    model: str = ""
    manufacturer: str = ""
    codename: str = ""
    soc: str = ""
    android: str = ""
    security_patch: str = ""
    build: str = ""

    def as_pairs(self) -> List[Tuple[str, str]]:
        return [
            ("Name", self.name),
            ("Model / SKU", self.model),
            ("Manufacturer", self.manufacturer),
            ("Codename", self.codename),
            ("SoC / Board", self.soc),
            ("Android", self.android),
            ("Security patch", self.security_patch),
            ("Build", self.build),
        ]


@dataclass
class KernelInfo:
    """Fields rendered by the Workspace "Kernel" card."""

    version: str = ""
    source: str = ""
    filesystems: List[str] = field(default_factory=list)
    compression: str = ""
    page_size: str = ""
    protection: List[str] = field(default_factory=list)

    def as_pairs(self) -> List[Tuple[str, str]]:
        return [
            ("Version", self.version),
            ("Source", self.source),
            ("Filesystems", " · ".join(self.filesystems)),
            ("f2fs / EROFS compression", self.compression),
            ("Page size", self.page_size),
            ("Protection", " · ".join(self.protection)),
        ]


@dataclass
class RomInspection:
    """Result of :func:`inspect_project` (thread-safe/render-friendly)."""

    device: DeviceInfo = field(default_factory=DeviceInfo)
    kernel: KernelInfo = field(default_factory=KernelInfo)
    partitions: List[str] = field(default_factory=list)
    boot_image: str = ""
    build_prop: str = ""
    project_dir: str = ""

    @property
    def partition_count(self) -> int:
        return len(self.partitions)


def _read_text(path: Path, limit: int = _MAX_TEXT) -> str:
    try:
        with path.open("r", encoding="utf-8", errors="ignore") as handle:
            return handle.read(limit)
    except OSError:
        return ""


def _iter_files(root: Path, predicate, limit: int = _MAX_SCAN):
    """Bounded recursive scan, skipping VCS and cache folders."""
    seen = 0
    skip = {".git", ".github", "__pycache__", ".buildozer", "android-wheels"}
    for path in root.rglob("*"):
        if path.is_dir():
            continue
        if any(part in skip for part in path.parts):
            continue
        seen += 1
        if seen > limit:
            break
        if predicate(path):
            yield path


def parse_build_prop(text: str) -> Dict[str, str]:
    """Parse ``key=value`` lines from build.prop text."""
    props: Dict[str, str] = {}
    for line in (text or "").splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, value = line.split("=", 1)
        key = key.strip()
        value = value.strip()
        if key:
            props[key] = value
    return props


def find_build_prop(root: str | Path) -> Optional[Path]:
    """Return the most representative build.prop in a project."""
    base = Path(root)
    hits = list(_iter_files(base, lambda p: p.name == "build.prop" and p.is_file()))
    if not hits:
        hits = list(_iter_files(base, lambda p: p.suffix == ".prop" and "build" in p.name.lower()))
    if not hits:
        return None

    def rank(path: Path) -> Tuple[int, int]:
        parts = {p.lower() for p in path.parts}
        priority = 0
        if "system" in parts:
            priority -= 2
        if "input" in parts or "work" in parts:
            priority -= 1
        return priority, len(path.parts)

    return sorted(hits, key=rank)[0]


def _first(props: Dict[str, str], *keys: str) -> str:
    for key in keys:
        value = (props.get(key) or "").strip()
        if value:
            return value
    return ""


def _image_files(root: Path) -> List[Path]:
    return list(
        _iter_files(root, lambda p: p.suffix.lower() in _IMAGE_EXTS and p.is_file(), limit=2500)
    )


def find_boot_image(root: str | Path, images: Optional[Iterable[Path]] = None) -> Optional[Path]:
    """Find the first boot/init_boot/vendor_boot image in the project."""
    files = list(images) if images is not None else _image_files(Path(root))
    for target in ("boot.img", "init_boot.img", "vendor_boot.img"):
        for path in files:
            if path.name.lower() == target:
                return path
    for path in files:
        try:
            with path.open("rb") as handle:
                if handle.read(8) == b"ANDROID!":
                    return path
        except OSError:
            continue
    return None


def _u32(data: bytes, offset: int) -> int:
    if len(data) < offset + 4:
        return 0
    return struct.unpack_from("<I", data, offset)[0]


def _boot_header(data: bytes) -> Dict[str, int]:
    if len(data) < 48 or data[:8] != b"ANDROID!":
        return {}
    header_version = _u32(data, 40)
    page_size = 4096 if header_version >= 3 else _u32(data, 36)
    if page_size < 512 or page_size > 65536 or page_size & (page_size - 1):
        page_size = 4096
    return {
        "header_version": header_version,
        "page_size": page_size,
        "kernel_size": _u32(data, 8),
        "header_size": _u32(data, 20),
        "os_version": _u32(data, 16 if header_version >= 3 else 44),
    }


def _kernel_version_text(blob: bytes) -> str:
    match = re.search(rb"Linux version ([^\x00\r\n]{1,220})", blob)
    if not match:
        return ""
    return match.group(1).decode("utf-8", "ignore").strip()


def _try_gzip(blob: bytes) -> bytes:
    if not blob:
        return b""
    for wbits in (16 + zlib.MAX_WBITS, zlib.MAX_WBITS):
        try:
            return zlib.decompressobj(wbits).decompress(blob)
        except zlib.error:
            continue
    try:
        return gzip.decompress(blob)
    except OSError:
        return b""


def _boot_kernel_info(path: Path) -> Tuple[str, str, int]:
    """Return (version, source/full line, page_size)."""
    try:
        size = path.stat().st_size
        with path.open("rb") as handle:
            head = handle.read(min(size, 4096))
            header = _boot_header(head)
            page_size = int(header.get("page_size", 0) or 0)
            if not header:
                return "", "", page_size
            if header["header_version"] >= 3:
                offset = max(4096, (int(header.get("header_size", 0)) + 4095) // 4096 * 4096)
            else:
                offset = page_size
            kernel_size = int(header.get("kernel_size", 0) or 0)
            read_size = _MAX_KERNEL_READ if not kernel_size else min(kernel_size, _MAX_KERNEL_READ)
            handle.seek(offset)
            raw = handle.read(read_size)
    except OSError:
        return "", "", 0

    text = _kernel_version_text(raw)
    if not text:
        decompressed = _try_gzip(raw)
        if decompressed:
            text = _kernel_version_text(decompressed)
    if not text:
        try:
            with path.open("rb") as handle:
                text = _kernel_version_text(handle.read(min(size, _MAX_KERNEL_READ)))
        except OSError:
            text = ""
    if not text:
        return "", "", page_size
    version = text.split()[0]
    source = text if len(text) <= 120 else text[:117] + "..."
    return version, source, page_size


def _image_fs(path: Path) -> Tuple[str, int, List[str]]:
    """Detect filesystem, block size and EROFS compression algorithms."""
    try:
        with path.open("rb") as handle:
            head = handle.read(4096)
    except OSError:
        return "", 0, []
    if len(head) >= 1024 + 4:
        magic = struct.unpack_from("<I", head, 1024)[0]
        if magic == 0xF2F52010:  # f2fs
            log_bs = head[1024 + 10] if len(head) > 1024 + 10 else 0
            block = (1 << log_bs) if 9 <= log_bs <= 16 else 0
            return "f2fs", block, []
        if magic == 0xE0F5E1E2:  # erofs
            blksz = head[1024 + 12] if len(head) > 1024 + 12 else 0
            block = (1 << blksz) if 9 <= blksz <= 16 else 0
            mask = struct.unpack_from("<H", head, 1024 + 84)[0] if len(head) >= 1024 + 86 else 0
            comps = [_EROFS_COMPS[bit] for bit in sorted(_EROFS_COMPS) if mask & bit]
            return "erofs", block, comps
    if len(head) >= 0x43A and head[0x438:0x43A] == b"\x53\xef":
        log_block = struct.unpack_from("<I", head, 1024 + 24)[0] if len(head) >= 1024 + 28 else 0
        block = (1024 << log_block) if log_block <= 6 else 0
        return "ext4", block, []
    return "", 0, []


def _fstab_scan(root: Path) -> Tuple[List[str], List[str], List[str]]:
    """Return (filesystems, compression hints, protection hints) from fstab files."""
    filesystems: List[str] = []
    compression: List[str] = []
    protection: List[str] = []
    for path in _iter_files(
        root, lambda p: p.name.lower().startswith("fstab") and p.is_file(), limit=400
    ):
        text = _read_text(path, limit=512 * 1024)
        for line in text.splitlines():
            stripped = line.strip()
            if not stripped or stripped.startswith("#"):
                continue
            low = stripped.lower()
            if "dm-verity" in low or "avb" in low or "verify" in low:
                protection.append("dm-verity")
            if "fsverity" in low or "fs-verity" in low:
                protection.append("fs-verity")
            if "forceencrypt" in low or "fileencryption" in low or "encryptable" in low:
                protection.append("encryption")
            for token in re.split(r"[\s,]+", stripped):
                token_low = token.lower()
                if token_low in _FS_TYPES:
                    filesystems.append(token_low)
                match = re.search(r"compress(?:_algorithm)?[=:]([a-zA-Z0-9_]+)", token)
                if match:
                    compression.append(match.group(1).lower())
                elif "compress" in token_low:
                    compression.append("f2fs")
    return filesystems, compression, protection


def _props_protection(props: Dict[str, str]) -> List[str]:
    protection: List[str] = []
    verity = (
        props.get("ro.boot.veritymode") or props.get("ro.boot.verifiedbootstate") or ""
    ).lower()
    if verity and verity not in ("disabled", "green"):
        protection.append("dm-verity")
    if (props.get("ro.crypto.state") or "").lower() == "encrypted":
        protection.append("encryption")
    if (props.get("ro.fsverity") or props.get("ro.boot.fsverity") or "").lower() in (
        "1",
        "true",
        "enabled",
    ):
        protection.append("fs-verity")
    return protection


def _dedupe(values: Iterable[str]) -> List[str]:
    seen: List[str] = []
    for value in values:
        value = (value or "").strip()
        if value and value not in seen:
            seen.append(value)
    return seen


def inspect_project(root: str | Path) -> RomInspection:
    """Inspect a project folder and fill the Workspace cards.

    Safe to call from a background thread; never raises for missing sources.
    """
    base = Path(root)
    result = RomInspection(project_dir=str(base))
    if not base.exists():
        return result

    prop_path = find_build_prop(base)
    props: Dict[str, str] = {}
    if prop_path is not None:
        props = parse_build_prop(_read_text(prop_path))
        result.build_prop = str(prop_path)

    device = result.device
    device.name = _first(
        props,
        "ro.product.marketname",
        "ro.product.model",
        "ro.product.name",
        "ro.build.product",
        "ro.product.device",
    )
    device.model = _first(
        props,
        "ro.product.model",
        "ro.product.name",
        "ro.product.system.model",
        "ro.product.vendor.model",
        "ro.build.product",
        "ro.product.device",
    )
    device.manufacturer = _first(
        props, "ro.product.manufacturer", "ro.product.brand", "ro.product.vendor.manufacturer"
    )
    device.codename = _first(
        props,
        "ro.product.device",
        "ro.build.product",
        "ro.product.vendor.device",
        "ro.product.system.device",
    )
    soc_values = _dedupe(
        [
            _first(props, "ro.soc.model", "ro.board.platform", "ro.hardware"),
            _first(props, "ro.soc.manufacturer"),
        ]
    )
    device.soc = " · ".join(soc_values)
    release = _first(props, "ro.build.version.release", "ro.system.build.version.release")
    sdk = _first(props, "ro.build.version.sdk")
    device.android = f"Android {release}" if release else ""
    if sdk:
        device.android = f"{device.android} (API {sdk})".strip()
    device.security_patch = _first(
        props,
        "ro.build.version.security_patch",
        "ro.vendor.build.security_patch",
        "ro.system.build.version.security_patch",
    )
    device.build = _first(
        props,
        "ro.build.display.id",
        "ro.system.build.display.id",
        "ro.build.id",
        "ro.build.description",
    )

    images = _image_files(base)
    boot = find_boot_image(base, images)
    filesystems: List[str] = []
    compression: List[str] = []
    protection: List[str] = []
    page_size = 0

    if boot is not None:
        result.boot_image = str(boot)
        version, source, page_size = _boot_kernel_info(boot)
        result.kernel.version = version
        result.kernel.source = source or str(boot.name)

    if not result.kernel.version:
        result.kernel.version = _first(props, "ro.build.kernel.version", "ro.kernel.version")
    if not result.kernel.source:
        result.kernel.source = _first(props, "ro.build.kernel.version") or result.boot_image

    for image in images:
        fs, block, comps = _image_fs(image)
        if fs:
            filesystems.append(fs)
        if block and not page_size:
            page_size = block
        if comps:
            compression.extend(comps)
        if image.stem.lower() in ("system", "system_ext", "product", "vendor", "odm") and fs:
            filesystems.append(fs)

    fstab_fs, fstab_comp, fstab_protection = _fstab_scan(base)
    filesystems.extend(fstab_fs)
    compression.extend(fstab_comp)
    protection.extend(fstab_protection)
    protection.extend(_props_protection(props))

    result.kernel.filesystems = _dedupe(filesystems)[:6]
    result.kernel.compression = " · ".join(_dedupe(compression)) or ""
    result.kernel.page_size = f"{page_size} bytes" if page_size else ""
    result.kernel.protection = _dedupe(protection)

    partitions: List[str] = []
    for image in images:
        name = image.stem
        if name.lower().endswith(".img"):
            name = name[:-4]
        if name and name not in partitions:
            partitions.append(name)
    known = [p for p in PARTITIONS_COMMON if p in partitions]
    others = [p for p in partitions if p not in known]
    result.partitions = (known + others)[:64]
    return result


def verify_tar_md5(path: str | Path) -> Tuple[bool, str]:
    """Verify the checksum appended to ``*.tar.md5`` files.

    Returns ``(ok, detail)``. Files without a usable checksum line are treated
    as unverified-but-ok so the extractor can still proceed (the UI logs the
    limitation instead of blocking).
    """
    source = Path(path)
    if not source.name.lower().endswith(".tar.md5"):
        return True, "não é .tar.md5"
    try:
        size = source.stat().st_size
        with source.open("rb") as handle:
            tail = handle.read(min(size, 512))
            newline = tail.rfind(b"\n", 0, len(tail) - 1)
            if newline < 0:
                return True, "checksum ausente"
            line_start = size - (len(tail) - newline - 1)
            line = tail[newline + 1 :].decode("ascii", "ignore").strip()
            match = _MD5_LINE.match(line)
            if not match:
                return True, "checksum ausente"
            expected = match.group(1).lower()
            digest = hashlib.md5()
            handle.seek(0)
            remaining = line_start
            while remaining > 0:
                chunk = handle.read(min(1024 * 1024, remaining))
                if not chunk:
                    break
                digest.update(chunk)
                remaining -= len(chunk)
            actual = digest.hexdigest()
            if actual == expected:
                return True, f"MD5 OK ({actual})"
            return False, f"MD5 divergente: esperado {expected}, calculado {actual}"
    except OSError as exc:
        return True, f"não foi possível verificar: {exc}"
