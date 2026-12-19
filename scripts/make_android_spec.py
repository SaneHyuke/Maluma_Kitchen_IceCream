#!/usr/bin/env python3
"""Create a ``pysidedeploy.spec`` with the Maluma Kitchen IceCream launcher icon for Android.

``pyside6-android-deploy`` copies PySide's default ``default.spec`` and leaves
``[app] icon`` empty, so the APK ships the generic PySide launcher icon. Passing
``-c pysidedeploy.spec`` lets us point ``icon`` at the real Maluma Kitchen IceCream logo.

Run it right before ``pyside6-android-deploy -c pysidedeploy.spec``.
"""
from __future__ import annotations

import argparse
import configparser
import shutil
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / "pysidedeploy.spec"
ICON = ROOT / "assets" / "icons" / "maluma-kitchen-icecream.png"


def default_spec_path() -> Path:
    try:
        import PySide6
    except Exception as exc:  # pragma: no cover - build-time only
        raise SystemExit(f"PySide6 is required to locate default.spec: {exc}") from exc
    return Path(PySide6.__file__).parent / "scripts" / "deploy_lib" / "default.spec"


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--name", default="MalumaKitchenIceCream")
    parser.add_argument("--icon", default=str(ICON))
    parser.add_argument("--out", default=str(OUT))
    args = parser.parse_args(argv)

    source = default_spec_path()
    if not source.is_file():
        raise SystemExit(f"default.spec not found at {source}")

    icon = Path(args.icon).resolve()
    if not icon.is_file():
        raise SystemExit(f"icon not found at {icon}")

    out = Path(args.out)
    if out.resolve() != source.resolve():
        shutil.copy(source, out)

    parser_ = configparser.ConfigParser(allow_no_value=True)
    parser_.optionxform = str  # keep lowercase keys as-is
    parser_.read(out, encoding="utf-8")

    parser_["app"]["title"] = args.name
    parser_["app"]["icon"] = str(icon)
    parser_["app"]["project_dir"] = str(ROOT)
    parser_["app"]["input_file"] = str(ROOT / "main.py")

    with out.open("w", encoding="utf-8") as handle:
        parser_.write(handle)

    print(f"wrote {out} with icon {icon}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
