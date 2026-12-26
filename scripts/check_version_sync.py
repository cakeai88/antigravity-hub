#!/usr/bin/env python3
"""Single-source-of-truth version validator for Antigravity Hub (stdlib-only).

Reads the root VERSION file and verifies that all tracked source, packaging,
documentation, template, and preview files match it.
"""

from __future__ import annotations

import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SEMVER_RE = re.compile(r"^\d+\.\d+\.\d+$")


def load_version() -> str:
    version_path = ROOT / "VERSION"
    if not version_path.is_file():
        raise FileNotFoundError("Root VERSION file is missing")
    version = version_path.read_text(encoding="utf-8").strip()
    if not SEMVER_RE.match(version):
        raise ValueError(f"Invalid VERSION format: {version!r} (expected X.Y.Z)")
    return version


def check_hub_server(version: str) -> list[str]:
    path = ROOT / "hub/server.py"
    if not path.is_file():
        return ["hub/server.py: file missing"]
    text = path.read_text(encoding="utf-8")
    errors: list[str] = []

    static_match = re.search(r'^__version__\s*=\s*["\'](\d+\.\d+\.\d+)["\']', text, re.M)
    if static_match:
        found = static_match.group(1)
        if found != version:
            errors.append(f"hub/server.py: __version__ is {found!r}, expected {version!r}")
    else:
        head = "\n".join(text.splitlines()[:90])
        reads_version = ("VERSION" in head) and ("__version__" in head)
        if not reads_version:
            errors.append("hub/server.py: neither static __version__ nor VERSION file loader found")
        else:
            fallback_versions = re.findall(
                r'(?:return|fallback|default|_DEFAULT_VERSION)\b[^\n]*?["\'](\d+\.\d+\.\d+)["\']',
                head,
                re.I,
            )
            for found in fallback_versions:
                if found != version:
                    errors.append(
                        f"hub/server.py: fallback version is {found!r}, expected {version!r}"
                    )

    tag_match = re.search(
        r'^__canonical_version_tag__\s*=\s*["\'][^"\']*v(\d+\.\d+\.\d+)[^"\']*["\']',
        text,
        re.M,
    )
    if tag_match and tag_match.group(1) != version:
        errors.append(
            f"hub/server.py: __canonical_version_tag__ has v{tag_match.group(1)}, expected v{version}"
        )

    return errors


def check_pro_file(version: str) -> list[str]:
    path = ROOT / "antigravity-hub.pro"
    if not path.is_file():
        return ["antigravity-hub.pro: file missing"]
    text = path.read_text(encoding="utf-8")
    m = re.search(r"^\s*VERSION\s*=\s*(\d+\.\d+\.\d+)\s*$", text, re.M)
    if not m:
        return ["antigravity-hub.pro: VERSION = X.Y.Z line not found"]
    if m.group(1) != version:
        return [f"antigravity-hub.pro: VERSION is {m.group(1)!r}, expected {version!r}"]
    return []


def check_settings_qml(version: str) -> list[str]:
    path = ROOT / "src/SettingsDialog.qml"
    if not path.is_file():
        return ["src/SettingsDialog.qml: file missing"]
    text = path.read_text(encoding="utf-8")
    m = re.search(r'Qt\.application\.version\s*\|\|\s*["\'](\d+\.\d+\.\d+)["\']', text)
    if not m:
        return ["src/SettingsDialog.qml: Qt.application.version fallback not found"]
    if m.group(1) != version:
        return [f"src/SettingsDialog.qml: fallback version is {m.group(1)!r}, expected {version!r}"]
    return []


def check_pkgbuild(version: str) -> list[str]:
    path = ROOT / "pkgbuild/PKGBUILD"
    if not path.is_file():
        return ["pkgbuild/PKGBUILD: file missing"]
    text = path.read_text(encoding="utf-8")
    m = re.search(r"^pkgver=(\d+\.\d+\.\d+)\s*$", text, re.M)
    if not m:
        return ["pkgbuild/PKGBUILD: pkgver=X.Y.Z line not found"]
    if m.group(1) != version:
        return [f"pkgbuild/PKGBUILD: pkgver is {m.group(1)!r}, expected {version!r}"]
    return []


def check_homebrew_cask(version: str) -> list[str]:
    path = ROOT / "packaging/homebrew/antigravity-hub.rb"
    if not path.is_file():
        return ["packaging/homebrew/antigravity-hub.rb: file missing"]
    text = path.read_text(encoding="utf-8")
    m = re.search(r'^\s*version\s+["\'](\d+\.\d+\.\d+)["\']', text, re.M)
    if not m:
        return ["packaging/homebrew/antigravity-hub.rb: version \"X.Y.Z\" line not found"]
    if m.group(1) != version:
        return [
            f"packaging/homebrew/antigravity-hub.rb: version is {m.group(1)!r}, expected {version!r}"
        ]
    return []


def check_docs_configuration(version: str) -> list[str]:
    path = ROOT / "docs/configuration.md"
    if not path.is_file():
        return ["docs/configuration.md: file missing"]
    text = path.read_text(encoding="utf-8")
    m = re.search(r"Show application version\s*\(`(\d+\.\d+\.\d+)`\)", text)
    if not m:
        return ["docs/configuration.md: CLI --version example not found"]
    if m.group(1) != version:
        return [
            f"docs/configuration.md: CLI --version example is {m.group(1)!r}, expected {version!r}"
        ]
    return []


def check_docs_macos_guide(version: str) -> list[str]:
    path = ROOT / "docs/macos-guide.md"
    if not path.is_file():
        return ["docs/macos-guide.md: file missing"]
    text = path.read_text(encoding="utf-8")
    errors: list[str] = []
    matched_any = False

    plist_match = re.search(
        r"<key>CFBundleShortVersionString</key>\s*<string>(\d+\.\d+\.\d+)</string>",
        text,
    )
    if plist_match:
        matched_any = True
        if plist_match.group(1) != version:
            errors.append(
                f"docs/macos-guide.md: CFBundleShortVersionString is {plist_match.group(1)!r}, expected {version!r}"
            )

    artifact_matches = re.findall(
        r"(?:Antigravity-Hub-v|releases/download/v)(\d+\.\d+\.\d+)",
        text,
    )
    for found in artifact_matches:
        matched_any = True
        if found != version:
            errors.append(
                f"docs/macos-guide.md: release artifact reference has v{found}, expected v{version}"
            )

    if not matched_any:
        if f"v{version}" in text or version in text:
            matched_any = True
        else:
            errors.append(
                f"docs/macos-guide.md: no version reference matching {version!r} found"
            )

    return errors


def check_bug_report_template(version: str) -> list[str]:
    path = ROOT / ".github/ISSUE_TEMPLATE/bug_report.yml"
    if not path.is_file():
        return [".github/ISSUE_TEMPLATE/bug_report.yml: file missing"]
    text = path.read_text(encoding="utf-8")
    errors: list[str] = []

    desc_match = re.search(r"\(e\.g\.\s*v(\d+\.\d+\.\d+)\)", text)
    if not desc_match:
        errors.append(".github/ISSUE_TEMPLATE/bug_report.yml: version description example not found")
    elif desc_match.group(1) != version:
        errors.append(
            f".github/ISSUE_TEMPLATE/bug_report.yml: description example is v{desc_match.group(1)}, expected v{version}"
        )

    placeholder_match = re.search(r'^\s*placeholder:\s*["\']v(\d+\.\d+\.\d+)["\']', text, re.M)
    if not placeholder_match:
        errors.append(".github/ISSUE_TEMPLATE/bug_report.yml: version placeholder not found")
    elif placeholder_match.group(1) != version:
        errors.append(
            f".github/ISSUE_TEMPLATE/bug_report.yml: placeholder is v{placeholder_match.group(1)}, expected v{version}"
        )

    return errors


def check_render_mock_preview(version: str) -> list[str]:
    path = ROOT / "scripts/render_mock_preview.py"
    if not path.is_file():
        return ["scripts/render_mock_preview.py: file missing"]
    text = path.read_text(encoding="utf-8")

    reads_version_file = bool(
        re.search(r'["\']VERSION["\']', text)
        and re.search(r"(?:read_text|open)\s*\(", text)
    )
    pill_matches = re.findall(r'draw\.text\([^\n]*?["\']v(\d+\.\d+\.\d+)["\']', text)

    errors: list[str] = []
    for found in pill_matches:
        if found != version:
            errors.append(
                f"scripts/render_mock_preview.py: hardcoded pill version is v{found}, expected v{version}"
            )

    if not reads_version_file and not pill_matches:
        errors.append(
            "scripts/render_mock_preview.py: neither reads VERSION dynamically nor matches VERSION"
        )
    return errors


def check_version_file(version: str) -> list[str]:
    path = ROOT / "VERSION"
    if not path.is_file():
        return ["VERSION: file missing"]
    found = path.read_text(encoding="utf-8").strip()
    if found != version:
        return [f"VERSION: value is {found!r}, expected {version!r}"]
    return []


def check_main_cpp(version: str) -> list[str]:
    path = ROOT / "src/main.cpp"
    if not path.is_file():
        return ["src/main.cpp: file missing"]
    text = path.read_text(encoding="utf-8")
    m = re.search(r'^\s*#define\s+ANTIGRAVITY_HUB_VERSION\s+"(\d+\.\d+\.\d+)"', text, re.M)
    if not m:
        return ['src/main.cpp: #define ANTIGRAVITY_HUB_VERSION "X.Y.Z" not found']
    if m.group(1) != version:
        return [f"src/main.cpp: ANTIGRAVITY_HUB_VERSION is {m.group(1)!r}, expected {version!r}"]
    return []


def check_docs_linux_guide(version: str) -> list[str]:
    path = ROOT / "docs/linux-guide.md"
    if not path.is_file():
        return ["docs/linux-guide.md: file missing"]
    text = path.read_text(encoding="utf-8")
    errors: list[str] = []

    dl_matches = re.findall(r"releases/download/v(\d+\.\d+\.\d+)", text)
    if not dl_matches:
        errors.append("docs/linux-guide.md: releases/download/vX.Y.Z reference not found")
    else:
        for found in dl_matches:
            if found != version:
                errors.append(
                    f"docs/linux-guide.md: releases/download has v{found}, expected v{version}"
                )

    art_matches = re.findall(r"Antigravity-Hub-v(\d+\.\d+\.\d+)", text)
    if not art_matches:
        errors.append("docs/linux-guide.md: Antigravity-Hub-vX.Y.Z reference not found")
    else:
        for found in art_matches:
            if found != version:
                errors.append(
                    f"docs/linux-guide.md: artifact reference has v{found}, expected v{version}"
                )

    return errors


def check_readme_file(rel_path: str, version: str) -> list[str]:
    path = ROOT / rel_path
    if not path.is_file():
        return [f"{rel_path}: file missing"]
    text = path.read_text(encoding="utf-8")
    errors: list[str] = []

    badge_matches = re.findall(r"Latest Release v(\d+\.\d+\.\d+)", text)
    if not badge_matches:
        errors.append(f"{rel_path}: Latest Release vX.Y.Z reference not found")
    else:
        for found in badge_matches:
            if found != version:
                errors.append(
                    f"{rel_path}: Latest Release badge has v{found}, expected v{version}"
                )

    dl_matches = re.findall(r"releases/download/v(\d+\.\d+\.\d+)", text)
    if not dl_matches:
        errors.append(f"{rel_path}: releases/download/vX.Y.Z reference not found")
    else:
        for found in dl_matches:
            if found != version:
                errors.append(
                    f"{rel_path}: releases/download has v{found}, expected v{version}"
                )

    art_matches = re.findall(r"Antigravity-Hub-v(\d+\.\d+\.\d+)", text)
    if not art_matches:
        errors.append(f"{rel_path}: Antigravity-Hub-vX.Y.Z reference not found")
    else:
        for found in art_matches:
            if found != version:
                errors.append(
                    f"{rel_path}: artifact reference has v{found}, expected v{version}"
                )

    return errors


def check_install_sh(version: str) -> list[str]:
    path = ROOT / "scripts/install.sh"
    if not path.is_file():
        return ["scripts/install.sh: file missing"]
    text = path.read_text(encoding="utf-8")
    errors: list[str] = []

    tag_match = re.search(
        r'^TAG="\$\{ANTIGRAVITY_HUB_VERSION:-v(\d+\.\d+\.\d+)\}"',
        text,
        re.M,
    )
    if not tag_match:
        errors.append('scripts/install.sh: TAG="${ANTIGRAVITY_HUB_VERSION:-vX.Y.Z}" not found')
    elif tag_match.group(1) != version:
        errors.append(
            f"scripts/install.sh: TAG default is v{tag_match.group(1)}, expected v{version}"
        )

    dl_matches = re.findall(r"releases/download/v(\d+\.\d+\.\d+)", text)
    if not dl_matches:
        errors.append("scripts/install.sh: releases/download/vX.Y.Z comment reference not found")
    else:
        for found in dl_matches:
            if found != version:
                errors.append(
                    f"scripts/install.sh: releases/download has v{found}, expected v{version}"
                )

    return errors


def main() -> int:
    try:
        version = load_version()
    except (FileNotFoundError, ValueError) as exc:
        print(f"FAIL: {exc}", file=sys.stderr)
        return 1

    checks = (
        ("VERSION", check_version_file),
        ("hub/server.py", check_hub_server),
        ("antigravity-hub.pro", check_pro_file),
        ("src/SettingsDialog.qml", check_settings_qml),
        ("src/main.cpp", check_main_cpp),
        ("pkgbuild/PKGBUILD", check_pkgbuild),
        ("packaging/homebrew/antigravity-hub.rb", check_homebrew_cask),
        ("docs/configuration.md", check_docs_configuration),
        ("docs/linux-guide.md", check_docs_linux_guide),
        ("docs/macos-guide.md", check_docs_macos_guide),
        ("README.md", lambda v: check_readme_file("README.md", v)),
        ("README.zh-CN.md", lambda v: check_readme_file("README.zh-CN.md", v)),
        (".github/ISSUE_TEMPLATE/bug_report.yml", check_bug_report_template),
        ("scripts/render_mock_preview.py", check_render_mock_preview),
        ("scripts/install.sh", check_install_sh),
    )

    all_errors: list[str] = []
    for label, fn in checks:
        errs = fn(version)
        if errs:
            all_errors.extend(errs)
            print(f"FAIL {label}")
        else:
            print(f"PASS {label}")

    if all_errors:
        print(f"\nVersion sync failed (SSOT VERSION={version}):", file=sys.stderr)
        for err in all_errors:
            print(f"  - {err}", file=sys.stderr)
        return 1

    print(f"OK: All {len(checks)} targets match VERSION={version}.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
