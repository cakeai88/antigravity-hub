#!/usr/bin/env python3
"""Verify SHA-256 sync between repo backend files and macOS .app bundle."""
from __future__ import annotations

import argparse
import hashlib
import json
import sys
from pathlib import Path

DEFAULT_APP_BACKEND = Path("/Applications/Antigravity Hub.app/Contents/Resources/backend")
EXCLUDED_SUFFIXES = {".pyc", ".pyo"}
EXCLUDED_NAMES = {".DS_Store"}

def is_excluded(rel_path: Path) -> bool:
    return "__pycache__" in rel_path.parts or rel_path.name in EXCLUDED_NAMES or rel_path.suffix in EXCLUDED_SUFFIXES

def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as fh:
        for chunk in iter(lambda: fh.read(65536), b""):
            digest.update(chunk)
    return digest.hexdigest()

def collect_hashes(root: Path) -> dict[str, str]:
    hashes: dict[str, str] = {}
    for name in ("VERSION", "start_hub.py"):
        target = root / name
        if target.is_file():
            hashes[name] = sha256_file(target)
    for subdir, pattern in (("core", "*.py"), ("hub", "*"), ("cli", "*.py")):
        base = root / subdir
        if not base.is_dir():
            continue
        for path in sorted(base.rglob(pattern)):
            if not path.is_file():
                continue
            rel = path.relative_to(root)
            if not is_excluded(rel):
                hashes[rel.as_posix()] = sha256_file(path)
    return hashes

def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Verify backend sync with macOS .app bundle.")
    parser.add_argument("--repo", type=Path, default=Path(__file__).resolve().parent.parent)
    parser.add_argument("--app-backend", type=Path, default=DEFAULT_APP_BACKEND)
    parser.add_argument("--json", action="store_true", dest="as_json")
    parser.add_argument("--allow-extra", action="store_true")
    return parser.parse_args(argv)

def main(argv: list[str] | None = None) -> int:
    args = parse_args(argv)
    repo = args.repo.resolve()
    app_backend = args.app_backend.resolve()
    missing_dirs = [str(p) for p in (repo, app_backend) if not p.is_dir()]
    if missing_dirs:
        if args.as_json:
            print(json.dumps({"ok": False, "error": "DIRECTORY_NOT_FOUND", "missing_dirs": missing_dirs}, indent=2))
        else:
            for d in missing_dirs:
                print(f"ERROR: directory not found: {d}", file=sys.stderr)
        return 2

    repo_map = collect_hashes(repo)
    app_map = collect_hashes(app_backend)
    repo_keys, app_keys = set(repo_map), set(app_map)
    missing = sorted(repo_keys - app_keys)
    extra = sorted(app_keys - repo_keys)
    mismatch = sorted(k for k in (repo_keys & app_keys) if repo_map[k] != app_map[k])
    has_diff = bool(missing or mismatch or (extra and not args.allow_extra))

    if args.as_json:
        report = {
            "ok": not has_diff,
            "repo": str(repo),
            "app_backend": str(app_backend),
            "allow_extra": args.allow_extra,
            "checked_count": len(repo_keys),
            "MISSING_IN_APP": missing,
            "EXTRA_IN_APP": extra,
            "SHA256_MISMATCH": [{"path": k, "repo_sha256": repo_map[k], "app_sha256": app_map[k]} for k in mismatch],
        }
        print(json.dumps(report, indent=2, ensure_ascii=False))
    else:
        for k in missing:
            print(f"MISSING_IN_APP: {k}")
        for k in extra:
            print(f"EXTRA_IN_APP: {k}")
        for k in mismatch:
            print(f"SHA256_MISMATCH: {k} (repo={repo_map[k][:12]} app={app_map[k][:12]})")
        if not has_diff:
            print(f"OK: {len(repo_keys)} files synced")
    return 1 if has_diff else 0

if __name__ == "__main__":
    raise SystemExit(main())
