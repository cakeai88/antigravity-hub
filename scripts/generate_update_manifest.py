#!/usr/bin/env python3
"""Generate deterministic latest.json update manifest (schema 1) for Antigravity Hub."""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import sys
from pathlib import Path
from typing import Any, Dict, Optional, Tuple


DEFAULT_REPO = "cakeai88/antigravity-hub"
MAX_NOTES_LEN = 1200


def normalize_version(raw: str) -> str:
    ver = str(raw or "").strip()
    if ver.startswith(("v", "V")):
        ver = ver[1:].strip()
    if not ver or not re.fullmatch(r"\d+\.\d+\.\d+(?:[-+][0-9A-Za-z.-]+)?", ver):
        raise ValueError(f"Invalid version string: {raw!r}")
    return ver


def compute_sha256(path: Path) -> Tuple[str, int]:
    digest = hashlib.sha256()
    total = 0
    with path.open("rb") as fh:
        while True:
            chunk = fh.read(65536)
            if not chunk:
                break
            digest.update(chunk)
            total += len(chunk)
    return digest.hexdigest().lower(), total


def extract_changelog_section(changelog_path: Optional[Path], version: str) -> Tuple[str, str]:
    """Extract notes and optional YYYY-MM-DD date for ## [version] from CHANGELOG.md."""
    if changelog_path is None or not changelog_path.is_file():
        return "", ""

    text = changelog_path.read_text(encoding="utf-8", errors="replace")
    header_re = re.compile(
        r"^##\s+\[" + re.escape(version) + r"\](?:\s+-\s+(\d{4}-\d{2}-\d{2}))?\s*$",
        re.MULTILINE,
    )
    match = header_re.search(text)
    if not match:
        return "", ""

    date_str = match.group(1) or ""
    published_at = f"{date_str}T00:00:00Z" if date_str else ""

    start = match.end()
    next_header = re.search(r"^##\s+\[", text[start:], re.MULTILINE)
    end = start + next_header.start() if next_header else len(text)
    section = text[start:end].strip()

    if len(section) > MAX_NOTES_LEN:
        section = section[:MAX_NOTES_LEN].rstrip()
    return section, published_at


def build_pinned_download_url(repo: str, version: str, filename: str) -> str:
    return f"https://github.com/{repo}/releases/download/v{version}/{filename}"


def build_manifest(
    version: str,
    repo: str,
    artifacts_dir: Path,
    changelog_path: Optional[Path] = None,
    rollout_pct: int = 100,
    min_supported_version: str = "0.0.0",
) -> Dict[str, Any]:
    ver = normalize_version(version)
    clean_repo = str(repo or DEFAULT_REPO).strip().strip("/")
    tag = f"v{ver}"
    clamped_rollout = max(0, min(100, int(rollout_pct)))
    min_sup = normalize_version(min_supported_version)

    notes, published_at = extract_changelog_section(changelog_path, ver)

    platform_candidates = (
        ("darwin-arm64", (f"Antigravity-Hub-v{ver}-macos-arm64.dmg",)),
        ("darwin-x86_64", (f"Antigravity-Hub-v{ver}-macos-x86_64.dmg",)),
        (
            "linux-x86_64",
            ("install.sh", f"Antigravity-Hub-v{ver}-linux-x86_64.AppImage"),
        ),
    )

    platforms: Dict[str, Dict[str, Any]] = {}
    for plat_key, candidates in platform_candidates:
        for fname in candidates:
            fpath = artifacts_dir / fname
            if fpath.is_file():
                sha256_hex, size_bytes = compute_sha256(fpath)
                platforms[plat_key] = {
                    "name": fname,
                    "url": build_pinned_download_url(clean_repo, ver, fname),
                    "sha256": sha256_hex,
                    "size": size_bytes,
                }
                break

    checksums_url = build_pinned_download_url(clean_repo, ver, "SHA256SUMS.txt")
    checksums_path = artifacts_dir / "SHA256SUMS.txt"

    manifest: Dict[str, Any] = {
        "schema": 1,
        "version": ver,
        "tag": tag,
        "published_at": published_at,
        "release_url": f"https://github.com/{clean_repo}/releases/tag/{tag}",
        "notes": notes,
        "rollout_pct": clamped_rollout,
        "min_supported_version": min_sup,
        "checksums_url": checksums_url,
    }
    if checksums_path.is_file():
        sums_sha, sums_size = compute_sha256(checksums_path)
        manifest["checksums_sha256"] = sums_sha
        manifest["checksums_size"] = sums_size

    manifest["platforms"] = platforms
    return manifest


def parse_args(argv: list[str]) -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Generate deterministic latest.json update manifest (schema 1)."
    )
    parser.add_argument("--version", required=True, help="Release version (e.g. 5.9.7 or v5.9.7)")
    parser.add_argument(
        "--repo",
        default=DEFAULT_REPO,
        help=f"GitHub owner/repo slug (default: {DEFAULT_REPO})",
    )
    parser.add_argument(
        "--artifacts-dir",
        required=True,
        help="Directory containing built release artifacts",
    )
    parser.add_argument(
        "--changelog",
        default="CHANGELOG.md",
        help="Path to CHANGELOG.md (default: CHANGELOG.md)",
    )
    parser.add_argument(
        "--rollout-pct",
        type=int,
        default=100,
        help="Rollout percentage clamped to 0..100 (default: 100)",
    )
    parser.add_argument(
        "--min-supported-version",
        default="0.0.0",
        help="Minimum supported version (default: 0.0.0)",
    )
    parser.add_argument(
        "--output",
        required=True,
        help="Output path for latest.json",
    )
    return parser.parse_args(argv)


def main(argv: Optional[list[str]] = None) -> int:
    args = parse_args(sys.argv[1:] if argv is None else argv)
    artifacts_dir = Path(args.artifacts_dir)
    if not artifacts_dir.is_dir():
        print(f"Error: artifacts directory not found: {artifacts_dir}", file=sys.stderr)
        return 1

    changelog_path = Path(args.changelog) if args.changelog else None
    manifest = build_manifest(
        version=args.version,
        repo=args.repo,
        artifacts_dir=artifacts_dir,
        changelog_path=changelog_path,
        rollout_pct=args.rollout_pct,
        min_supported_version=args.min_supported_version,
    )

    out_path = Path(args.output)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    rendered = json.dumps(manifest, indent=2, ensure_ascii=False) + "\n"
    tmp_path = out_path.with_suffix(out_path.suffix + ".tmp")
    tmp_path.write_text(rendered, encoding="utf-8")
    os.replace(tmp_path, out_path)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
