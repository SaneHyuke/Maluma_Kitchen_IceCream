from __future__ import annotations

import shutil
import stat
import zipfile
import tarfile
from pathlib import Path
from typing import Dict, List, Optional, Tuple

from .binary_manager import BinaryManager
from .config import PARTITIONS_COMMON
from .logger import get_logger
from .utils import ensure_dir, run_cmd

log = get_logger()


def zip_members_safe(zf: zipfile.ZipFile, out: Path) -> Tuple[List[zipfile.ZipInfo], List[str]]:
    """Separa membros seguros de entradas rejeitadas em um ZIP.

    Rejeita traversal (``../``), caminhos absolutos, links simbólicos e
    dispositivos (char/block/FIFO) que poderiam escrever fora de ``out``.
    """
    root = out.resolve()
    safe: List[zipfile.ZipInfo] = []
    rejected: List[str] = []
    for info in zf.infolist():
        name = info.filename
        if not name or name.startswith(("/", "\\")):
            rejected.append(name)
            continue
        if ".." in Path(name).parts:
            rejected.append(name)
            continue
        target = (out / name).resolve()
        try:
            target.relative_to(root)
        except ValueError:
            rejected.append(name)
            continue
        mode = (info.external_attr >> 16) & 0xFFFF
        if (
            stat.S_ISLNK(mode)
            or stat.S_ISCHR(mode)
            or stat.S_ISBLK(mode)
            or stat.S_ISFIFO(mode)
        ):
            rejected.append(name)
            continue
        safe.append(info)
    return safe, rejected


class Extractor:
    def __init__(self, binaries: Optional[BinaryManager] = None):
        self.binaries = binaries or BinaryManager()

    def detect_type(self, source: Path) -> str:
        name = source.name.lower()
        if name.endswith(".lz4"):
            return "lz4"
        if name.endswith(".tar.md5"):
            return "tar_md5"
        if name.endswith(".tar"):
            return "tar"
        if name.endswith(".zip"):
            return "zip"
        if name.endswith(".ozip"):
            return "ozip"
        if name == "payload.bin" or name.endswith("payload.bin"):
            return "payload"
        if name.endswith(".img"):
            # Heuristic: super.img is dynamic; others treated as partition images.
            if "super" in name:
                return "super_img"
            return "partition_img"
        return "unknown"

    def extract(self, source: str, out_dir: str) -> Dict[str, object]:
        src = Path(source)
        out = ensure_dir(Path(out_dir))
        if not src.exists():
            raise FileNotFoundError(f"Source not found: {src}")
        kind = self.detect_type(src)
        log.info("Detected input type: %s (%s)", kind, src.name)

        if kind == "zip":
            return self._extract_zip(src, out)
        if kind in ("tar", "tar_md5"):
            return self._extract_tar(src, out)
        if kind == "payload":
            return self._extract_payload(src, out)
        if kind == "super_img":
            return self._extract_super(src, out)
        if kind == "partition_img":
            return self._extract_partition_image(src, out)
        if kind == "lz4":
            return self._extract_lz4(src, out)
        if kind == "ozip":
            return self._extract_ozip(src, out)
        raise ValueError(f"Unsupported input type for: {src.name}")

    def _extract_zip(self, src: Path, out: Path) -> Dict[str, object]:
        rejected: List[str] = []
        with zipfile.ZipFile(src, "r") as z:
            safe_members, rejected = zip_members_safe(z, out)
            for info in safe_members:
                z.extract(info, out)
        for name in rejected:
            log.warning("Entrada rejeitada no ZIP (traversal/link/dispositivo): %s", name)
        log.info("ZIP extraído em %s (%d entrada(s) rejeitada(s))", out, len(rejected))
        # Auto-handle payload.bin inside ROM zips.
        payload = next(out.rglob("payload.bin"), None)
        extracted_payload = None
        if payload:
            log.info("payload.bin found inside ZIP, extracting partitions...")
            extracted_payload = self._extract_payload(payload, out / "payload_extracted")
        return {"type": "zip", "output": str(out), "payload": extracted_payload, "rejected": rejected}

    def _extract_tar(self, src: Path, out: Path) -> Dict[str, object]:
        # tar.md5 is a tar with md5 suffix; tarfile can usually open it in stream mode.
        mode = "r:*"
        with tarfile.open(src, mode) as t:
            def is_safe(member: tarfile.TarInfo) -> bool:
                member_path = (out / member.name).resolve()
                return str(member_path).startswith(str(out.resolve()))
            members = [m for m in t.getmembers() if is_safe(m)]
            t.extractall(out, members=members)
        log.info("TAR extracted to %s", out)
        return {"type": "tar", "output": str(out)}

    def _extract_payload(self, src: Path, out: Path) -> Dict[str, object]:
        ensure_dir(out)
        tool = self.binaries.resolve("payload-dumper-go")
        if not tool.exists:
            raise RuntimeError(
                "payload-dumper-go not found. Add it via Settings > Binaries or place it in the platform bin folder."
            )
        run_cmd([tool.path, "-o", out, src])
        log.info("payload.bin extracted to %s", out)
        return {"type": "payload", "output": str(out)}

    def _extract_super(self, src: Path, out: Path) -> Dict[str, object]:
        ensure_dir(out)
        lpunpack = self.binaries.ensure_tool("lpunpack")
        if not lpunpack:
            raise RuntimeError("lpunpack not found. Add it via Settings > Binaries.")
        run_cmd([lpunpack, src, out])
        log.info("super.img unpacked to %s", out)
        return {"type": "super_img", "output": str(out), "images": self.list_images(out)}

    def _extract_partition_image(self, src: Path, out: Path) -> Dict[str, object]:
        # Copy the image into the work dir for further processing.
        dest = out / src.name
        if src.resolve() != dest.resolve():
            shutil.copy2(src, dest)
        log.info("Partition image staged: %s", dest)
        return {"type": "partition_img", "output": str(out), "image": str(dest)}

    def _extract_ozip(self, src: Path, out: Path) -> Dict[str, object]:
        # OZIP decryption requires ozipdecrypt (external). We provide a clear hook point.
        tool = shutil.which("ozipdecrypt") or shutil.which("ozipdecrypt.py")
        if not tool:
            raise RuntimeError(
                "OZIP detected but no ozipdecrypt tool was found. Install ozipdecrypt and retry, or convert OZIP externally."
            )
        ensure_dir(out)
        # Common ozipdecrypt usage: ozipdecrypt <file>
        run_cmd([tool, str(src)], cwd=out)
        # After decrypt, look for resulting zip
        zips = list(out.glob("*.zip"))
        if zips:
            return self._extract_zip(zips[0], out / "extracted")
        return {"type": "ozip", "output": str(out)}

    def _extract_lz4(self, src: Path, out: Path) -> Dict[str, object]:
        """Decompress an .lz4 file, then extract the resulting payload if supported."""
        ensure_dir(out)
        dest_name = src.name[:-4] if src.name.lower().endswith(".lz4") else src.name + ".dec"
        dest = out / dest_name
        log.info("Decompressing LZ4: %s -> %s", src.name, dest.name)

        decompressed = False
        try:
            import lz4.frame  # type: ignore

            with lz4.frame.open(src, "rb") as fsrc, open(dest, "wb") as fdst:
                shutil.copyfileobj(fsrc, fdst)
            decompressed = True
        except Exception:
            decompressed = False

        if not decompressed:
            lz4bin = shutil.which("lz4") or shutil.which("lz4cat")
            if lz4bin:
                import subprocess

                if Path(lz4bin).name == "lz4cat":
                    with open(dest, "wb") as fdst:
                        res = subprocess.run([lz4bin, str(src)], stdout=fdst, stderr=subprocess.PIPE)
                    if res.returncode != 0:
                        raise RuntimeError(f"lz4cat failed: {res.stderr.decode(errors='ignore')}")
                else:
                    run_cmd([lz4bin, "-d", "-f", str(src), str(dest)])
                decompressed = True

        if not decompressed:
            raise RuntimeError(
                "Arquivo .lz4 detectado, mas não foi possível descomprimir. "
                "Instale o pacote 'lz4' (pip install lz4) ou o binário 'lz4' no sistema."
            )

        log.info("LZ4 descomprimido: %s", dest)
        inner_kind = self.detect_type(dest)
        if inner_kind in ("super_img", "partition_img", "tar", "tar_md5", "zip", "payload"):
            try:
                inner = self.extract(str(dest), str(out / "extracted"))
                return {"type": "lz4", "output": str(out), "decompressed": str(dest), "inner": inner}
            except Exception as e:
                log.warning("Decompressed LZ4 but could not auto-extract inner payload: %s", e)
        return {"type": "lz4", "output": str(out), "decompressed": str(dest)}

    def list_images(self, folder: str | Path) -> list[str]:
        p = Path(folder)
        if not p.exists():
            return []
        imgs = []
        for f in sorted(p.rglob("*.img")):
            imgs.append(str(f))
        return imgs

    def find_known_partitions(self, folder: str | Path) -> Dict[str, str]:
        found: Dict[str, str] = {}
        p = Path(folder)
        for name in PARTITIONS_COMMON:
            for ext in (".img", ".img.lz4", ".mbn", ".bin"):
                cand = next(p.rglob(f"{name}{ext}"), None)
                if cand:
                    found[name] = str(cand)
                    break
        return found
