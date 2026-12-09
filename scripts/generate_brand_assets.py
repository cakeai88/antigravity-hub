#!/usr/bin/env python3
"""Deterministic brand icon generator and validator for Antigravity Hub.

Master vector source: assets/brand/antigravity-hub-icon.svg
Rasterizer: rsvg-convert (librsvg)
Validation (--check): stdlib-only exact SVG byte match + PNG IHDR dimension check.
"""

from __future__ import annotations

import argparse
import shutil
import struct
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
MASTER_SVG = ROOT / "assets/brand/antigravity-hub-icon.svg"

SVG_COPIES: tuple[Path, ...] = (
    ROOT / "pkgbuild/antigravity-hub.svg",
    ROOT / "docs/assets/antigravity-hub-logo.svg",
    ROOT / "src/assets/app-icon.svg",
    ROOT / "hub/icon.svg",
)

PNG_TARGETS: tuple[tuple[Path, int], ...] = (
    (ROOT / "hub/favicon.png", 64),
    (ROOT / "hub/logo.png", 256),
    (ROOT / "hub/app_icon_512.png", 512),
    (ROOT / "assets/brand/icons/16.png", 16),
    (ROOT / "assets/brand/icons/32.png", 32),
    (ROOT / "assets/brand/icons/48.png", 48),
    (ROOT / "assets/brand/icons/64.png", 64),
    (ROOT / "assets/brand/icons/128.png", 128),
    (ROOT / "assets/brand/icons/256.png", 256),
    (ROOT / "assets/brand/icons/512.png", 512),
    (ROOT / "assets/brand/icons/1024.png", 1024),
)

PNG_SIGNATURE = b"\x89PNG\r\n\x1a\n"


def read_png_dimensions(path: Path) -> tuple[int, int]:
    """Parse width and height from a PNG IHDR chunk using stdlib only."""
    data = path.read_bytes()
    if len(data) < 24:
        raise ValueError(f"File too short to be a valid PNG ({len(data)} bytes)")
    if data[:8] != PNG_SIGNATURE:
        raise ValueError("Invalid PNG signature")
    if data[12:16] != b"IHDR":
        raise ValueError(f"Expected IHDR chunk, found {data[12:16]!r}")
    width, height = struct.unpack(">II", data[16:24])
    return width, height


def generate_assets() -> int:
    if not MASTER_SVG.is_file():
        print(f"ERROR: Master SVG not found: {MASTER_SVG}", file=sys.stderr)
        return 1

    rsvg = shutil.which("rsvg-convert")
    if not rsvg:
        print(
            "ERROR: rsvg-convert not found in PATH. Install librsvg (Arch: librsvg, Debian/Ubuntu: librsvg2-bin, macOS: brew install librsvg).",
            file=sys.stderr,
        )
        return 1

    master_bytes = MASTER_SVG.read_bytes()
    for dst in SVG_COPIES:
        dst.parent.mkdir(parents=True, exist_ok=True)
        dst.write_bytes(master_bytes)
        print(f"SVG  copied    {dst.relative_to(ROOT)}")

    for dst, size in PNG_TARGETS:
        dst.parent.mkdir(parents=True, exist_ok=True)
        cmd = [
            rsvg,
            "-w",
            str(size),
            "-h",
            str(size),
            "-o",
            str(dst),
            str(MASTER_SVG),
        ]
        subprocess.run(cmd, check=True)
        w, h = read_png_dimensions(dst)
        if (w, h) != (size, size):
            print(
                f"ERROR: Generated {dst.relative_to(ROOT)} has dimensions {w}x{h}, expected {size}x{size}",
                file=sys.stderr,
            )
            return 1
        print(f"PNG  generated {dst.relative_to(ROOT)} ({w}x{h})")

    print("OK: All brand assets generated successfully.")
    return 0


def check_assets() -> int:
    errors: list[str] = []

    if not MASTER_SVG.is_file():
        print(f"FAIL: Master SVG missing: {MASTER_SVG.relative_to(ROOT)}", file=sys.stderr)
        return 1

    master_bytes = MASTER_SVG.read_bytes()
    if not master_bytes.strip():
        errors.append(f"Master SVG is empty: {MASTER_SVG.relative_to(ROOT)}")

    for dst in SVG_COPIES:
        rel = dst.relative_to(ROOT)
        if not dst.is_file():
            errors.append(f"Missing SVG copy: {rel}")
            continue
        if dst.read_bytes() != master_bytes:
            errors.append(f"SVG byte mismatch against master: {rel}")

    for dst, expected_size in PNG_TARGETS:
        rel = dst.relative_to(ROOT)
        if not dst.is_file():
            errors.append(f"Missing PNG asset: {rel}")
            continue
        try:
            w, h = read_png_dimensions(dst)
        except ValueError as exc:
            errors.append(f"Invalid PNG {rel}: {exc}")
            continue
        if (w, h) != (expected_size, expected_size):
            errors.append(
                f"Dimension mismatch in {rel}: got {w}x{h}, expected {expected_size}x{expected_size}"
            )

    if errors:
        print("FAIL: Brand asset drift detected:", file=sys.stderr)
        for err in errors:
            print(f"  - {err}", file=sys.stderr)
        return 1

    print(
        f"OK: Brand assets verified (5 matching SVGs, {len(PNG_TARGETS)} PNGs with exact IHDR dimensions)."
    )
    return 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Generate or verify Antigravity Hub cross-platform brand assets."
    )
    parser.add_argument(
        "--check",
        action="store_true",
        help="Verify SVG byte parity and PNG IHDR dimensions without modifying files.",
    )
    args = parser.parse_args(argv)
    if args.check:
        return check_assets()
    return generate_assets()


if __name__ == "__main__":
    raise SystemExit(main())
