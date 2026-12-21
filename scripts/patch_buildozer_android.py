#!/usr/bin/env python3
"""Patch buildozer 1.6.0 so Android SDK setup is predictable in CI.

``pyside6-android-deploy`` installs ``buildozer==1.6.0`` and runs
``buildozer android debug``. Two buildozer behaviours break the GitHub Actions
build (or make it depend on the SDK repository state at run time):

1. ``_android_list_build_tools_versions()`` parses every ``build-tools;X``
   entry from ``sdkmanager --list`` with ``packaging.version.parse``. Preview
   packages come back normalized (``build-tools;38.0.0-rc2`` -> ``38.0.0rc2``),
   and buildozer then passes ``build-tools;38.0.0rc2`` back to ``sdkmanager``,
   which rejects it: ``Failed to find package 'build-tools;38.0.0rc2'``.
   Filter prerelease versions so only stable build-tools can be selected.
2. Buildozer tries to auto-update the Android SDK even though the workflow
   already installs the exact components it needs (platform-tools, API 35,
   build-tools 35.0.0 and NDK r28c). Enable ``android.skip_update`` in
   buildozer's ``default.spec`` so the generated ``buildozer.spec`` keeps the
   pinned SDK setup and does not probe/download newer packages.

Run this script after ``pip install buildozer==1.6.0`` and before
``pyside6-android-deploy``. The deploy tool checks the buildozer distribution
version (still 1.6.0) and skips reinstalling it, so the patch stays in place.
The script is idempotent.
"""
from __future__ import annotations

import argparse
import importlib.util
import re
import sys
from pathlib import Path

_OLD_ANDROID_SNIPPET = """            version = package_name.split(';')[1]

            build_tools_versions.append(parse(version))
"""

_NEW_ANDROID_SNIPPET = """            version = package_name.split(';')[1]
            parsed_version = parse(version)
            # sdkmanager lists previews as e.g. build-tools;38.0.0-rc2, but
            # packaging normalizes them to 38.0.0rc2, which sdkmanager rejects.
            if parsed_version.is_prerelease:
                continue

            build_tools_versions.append(parsed_version)
"""

_SKIP_UPDATE_RE = re.compile(
    r"^#[ \t]*android\.skip_update[ \t]*=[ \t]*False[ \t]*$", re.MULTILINE
)


def find_buildozer_dir() -> Path:
    spec = importlib.util.find_spec("buildozer")
    if spec is None or not spec.origin:
        raise RuntimeError("buildozer is not installed")
    return Path(spec.origin).resolve().parent


def patch_android_target(path: Path) -> bool:
    """Filter prerelease build-tools in buildozer's Android target."""
    text = path.read_text(encoding="utf-8")
    if "parsed_version.is_prerelease" in text:
        return False
    if text.count(_OLD_ANDROID_SNIPPET) != 1:
        raise RuntimeError(
            f"unexpected buildozer Android target contents in {path}; "
            "cannot apply build-tools prerelease patch"
        )
    path.write_text(
        text.replace(_OLD_ANDROID_SNIPPET, _NEW_ANDROID_SNIPPET, 1),
        encoding="utf-8",
    )
    return True


def patch_default_spec(path: Path) -> bool:
    """Default new buildozer.spec files to android.skip_update = True."""
    text = path.read_text(encoding="utf-8")
    if re.search(r"^[ \t]*android\.skip_update[ \t]*=[ \t]*True[ \t]*$", text, re.MULTILINE):
        return False
    patched, count = _SKIP_UPDATE_RE.subn("android.skip_update = True", text, count=1)
    if count != 1:
        raise RuntimeError(
            f"could not find '# android.skip_update = False' in {path}"
        )
    path.write_text(patched, encoding="utf-8")
    return True


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--buildozer-dir",
        type=Path,
        help="buildozer package directory (defaults to the installed package)",
    )
    args = parser.parse_args(argv)

    buildozer_dir = (args.buildozer_dir or find_buildozer_dir()).resolve()
    android_target = buildozer_dir / "targets" / "android.py"
    default_spec = buildozer_dir / "default.spec"
    for path in (android_target, default_spec):
        if not path.is_file():
            raise SystemExit(f"buildozer file not found: {path}")

    android_changed = patch_android_target(android_target)
    spec_changed = patch_default_spec(default_spec)
    print(
        f"buildozer patched at {buildozer_dir} "
        f"(android.py: {'patched' if android_changed else 'already patched'}, "
        f"default.spec: {'patched' if spec_changed else 'already patched'})"
    )
    return 0


if __name__ == "__main__":
    sys.exit(main())
