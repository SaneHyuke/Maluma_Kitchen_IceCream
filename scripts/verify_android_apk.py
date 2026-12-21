#!/usr/bin/env python3
"""Check the native ABI consistency of a built Android APK.

PySide6 Android wheels are compiled against a specific CPython shared library
(``libpython3.x.so``). ``pyside6-android-deploy`` builds the interpreter with
python-for-android (p4a); when the wheel and the p4a recipe disagree (for
example wheels needing ``libpython3.11.so`` while the APK bundles
``libpython3.14.so``), every ``import PySide6`` fails on the device and Android
closes the app immediately after launch.

This script inspects ``lib/arm64-v8a/*.so`` inside the APK and fails when:

* a bundled library needs a ``libpython3.x.so`` that is not the interpreter
  shipped in the APK;
* a required non-system shared library is missing from the APK.

It also reports libraries whose LOAD segments are not 16 KB page aligned.
"""
from __future__ import annotations

import argparse
import os
import re
import subprocess
import sys
import tempfile
import zipfile
from pathlib import Path

DEFAULT_ABI = "arm64-v8a"
SIXTEEN_KB = 0x4000

# Public Android NDK system libraries (provided by the device, not the APK).
ANDROID_SYSTEM_LIBS = frozenset(
    {
        "libEGL.so",
        "libGLESv1_CM.so",
        "libGLESv2.so",
        "libGLESv3.so",
        "libOpenMAXAL.so",
        "libOpenSLES.so",
        "libaaudio.so",
        "libamidi.so",
        "libandroid.so",
        "libc.so",
        "libcamera2ndk.so",
        "libdl.so",
        "libjnigraphics.so",
        "liblog.so",
        "libm.so",
        "libmediandk.so",
        "libnativewindow.so",
        "libneuralnetworks.so",
        "libstdc++.so",
        "libsync.so",
        "libvulkan.so",
        "libwifi.so",
        "libz.so",
    }
)

_DT_NEEDED_RE = re.compile(r"\(NEEDED\)\s+Shared library: \[([^\]]+)\]")
_LIBPYTHON_RE = re.compile(r"libpython3\.\d+\.so")


def parse_needed(readelf_output: str) -> list[str]:
    """Extract DT_NEEDED library names from ``readelf -dW`` output."""
    return _DT_NEEDED_RE.findall(readelf_output)


def parse_load_alignments(readelf_output: str) -> list[int]:
    """Extract the p_align value of every LOAD segment from ``readelf -lW``."""
    alignments: list[int] = []
    for line in readelf_output.splitlines():
        if not line.lstrip().startswith("LOAD"):
            continue
        fields = line.split()
        if not fields:
            continue
        try:
            alignments.append(int(fields[-1], 16))
        except ValueError:
            continue
    return alignments


def _run_readelf(args: list[str]) -> str:
    env = dict(os.environ)
    env["LC_ALL"] = "C"
    result = subprocess.run(
        ["readelf", *args],
        capture_output=True,
        text=True,
        check=True,
        env=env,
    )
    return result.stdout


def verify_apk(apk: Path, abi: str = DEFAULT_ABI) -> list[str]:
    """Return a list of ABI errors found in *apk* (empty means valid)."""
    prefix = f"lib/{abi}/"
    errors: list[str] = []

    with zipfile.ZipFile(apk) as archive:
        members = [
            name
            for name in archive.namelist()
            if name.startswith(prefix) and name.endswith(".so")
        ]
        if not members:
            return [f"APK has no native libraries under {prefix}"]

        needed_by: dict[str, list[str]] = {}
        not_16k: list[str] = []
        elf_libs: set[str] = set()
        with tempfile.TemporaryDirectory() as tmp:
            tmpdir = Path(tmp)
            for member in members:
                lib_name = Path(member).name
                payload = archive.read(member)
                if not payload.startswith(b"\x7fELF"):
                    # python-for-android stores support archives (e.g.
                    # libpybundle.so is a compressed tar) with a .so suffix.
                    continue
                elf_libs.add(lib_name)
                target = tmpdir / lib_name
                target.write_bytes(payload)
                needed = parse_needed(_run_readelf(["-dW", str(target)]))
                needed_by[lib_name] = needed
                aligns = parse_load_alignments(_run_readelf(["-lW", str(target)]))
                if any(align < SIXTEEN_KB for align in aligns):
                    not_16k.append(lib_name)

        if not elf_libs:
            errors.append(f"APK has no ELF shared libraries under {prefix}")

        bundled_python = sorted(
            name for name in elf_libs if _LIBPYTHON_RE.fullmatch(name)
        )
        if not bundled_python:
            errors.append(f"APK does not bundle any libpython3.x.so under {prefix}")
        elif len(bundled_python) > 1:
            errors.append(
                "APK bundles multiple Python runtimes: " + ", ".join(bundled_python)
            )

    if not_16k:
        sample = ", ".join(sorted(not_16k)[:10])
        more = "" if len(not_16k) <= 10 else f" (+{len(not_16k) - 10} more)"
        print(
            f"WARNING: {len(not_16k)} libraries are not 16 KB page aligned: "
            f"{sample}{more}",
            file=sys.stderr,
        )

    python_soname = bundled_python[0] if len(bundled_python) == 1 else None
    for lib_name in sorted(needed_by):
        for dep in needed_by[lib_name]:
            if _LIBPYTHON_RE.fullmatch(dep):
                if python_soname and dep != python_soname:
                    errors.append(
                        f"{lib_name} requires {dep}, but the APK bundles "
                        f"{python_soname} (PySide6 wheel/python-for-android mismatch)"
                    )
                continue
            if dep not in elf_libs and dep not in ANDROID_SYSTEM_LIBS:
                errors.append(f"{lib_name} requires missing library {dep}")

    print(
        f"{apk}: {len(needed_by)} native libraries ({abi}), "
        f"Python runtime: {', '.join(bundled_python) or 'none'}"
    )
    return errors


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("apk", nargs="+", type=Path, help="APK file(s) to verify")
    parser.add_argument("--abi", default=DEFAULT_ABI, help="native ABI directory")
    args = parser.parse_args(argv)

    failed = False
    for apk in args.apk:
        errors = verify_apk(apk, abi=args.abi)
        if errors:
            failed = True
            for error in errors:
                print(f"ERROR: {apk.name}: {error}", file=sys.stderr)
    if failed:
        return 1
    print("APK native ABI check passed.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
