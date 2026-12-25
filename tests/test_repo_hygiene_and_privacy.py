import pathlib
import re
import struct
import subprocess
import sys
import unittest
from urllib.parse import unquote


ROOT = pathlib.Path(__file__).resolve().parent.parent

TEXT_EXTS = {
    ".py", ".cpp", ".h", ".qml", ".css", ".js", ".json", ".md", ".yml", ".yaml",
    ".sh", ".swift", ".pro", ".qrc", ".service", ".desktop", ".svg", ".txt", "",
}

REQUIRED_OSS_FILES = [
    "README.md",
    "README.zh-CN.md",
    "CHANGELOG.md",
    "CONTRIBUTING.md",
    "SECURITY.md",
    "CODE_OF_CONDUCT.md",
    "LICENSE",
    "VERSION",
    ".github/workflows/ci.yml",
    ".github/workflows/release.yml",
    "assets/brand/antigravity-hub-icon.svg",
    ".github/ISSUE_TEMPLATE/bug_report.yml",
    ".github/ISSUE_TEMPLATE/feature_request.yml",
    ".github/PULL_REQUEST_TEMPLATE.md",
    "docs/architecture.md",
    "docs/macos-guide.md",
    "docs/linux-guide.md",
    "docs/configuration.md",
]

# Build sensitive patterns dynamically so this test file never triggers its own scan.
FORBIDDEN_PATTERNS = [
    ("personal_home_linux", re.compile(r"/home/" + r"dunova\b")),
    ("personal_home_mac", re.compile(r"/Users/" + r"a1234\b")),
    ("lan_ip", re.compile(r"\b10\.0\.0\.(?!0/8\b)\d{1,3}\b")),
    ("internal_mining", re.compile(r"\b(?:iotaminer|iota-kick|iota_ui_zero)\b", re.IGNORECASE)),
    ("live_refresh_token", re.compile(r"1//0[A-Za-z0-9_-]{20,}")),
    (
        "personal_account_handle",
        re.compile(
            r"\b(?:"
            + "|".join([
                "cake" + "ai",
                "nova" + "du",
                "duxi" + "lian",
                "ai" + "cake",
                "xilian" + "du",
                "super" + "dunova",
                "dunova" + "888",
                "cake" + "id",
                "quant" + "go",
            ])
            + r")[a-z0-9_]*",
            re.IGNORECASE,
        ),
    ),
]


def _git_tracked_files() -> list[pathlib.Path]:
    res = subprocess.run(
        ["git", "-C", str(ROOT), "ls-files", "-z"],
        capture_output=True,
        check=True,
    )
    out = []
    for rel in res.stdout.decode("utf-8", errors="replace").split("\0"):
        if not rel:
            continue
        p = ROOT / rel
        if p.is_file():
            out.append(p)
    return out


class RepoHygieneAndPrivacyTests(unittest.TestCase):
    def test_zero_privacy_leaks_in_tracked_text_files(self):
        # Negative-assertion lines in existing unit tests are excluded by path+line check
        allow_negative_files = {
            "tests/test_repo_hygiene_and_privacy.py",
        }
        violations = []
        for path in _git_tracked_files():
            rel = str(path.relative_to(ROOT))
            if rel in allow_negative_files:
                continue
            if path.suffix.lower() not in TEXT_EXTS and path.name not in ("PKGBUILD", "LICENSE"):
                continue
            try:
                content = path.read_text(encoding="utf-8")
            except UnicodeDecodeError:
                continue
            for idx, line in enumerate(content.splitlines(), 1):
                if "assertNotIn(" in line:
                    continue
                for label, pat in FORBIDDEN_PATTERNS:
                    if pat.search(line):
                        violations.append(f"{rel}:{idx} [{label}]")
        self.assertEqual(violations, [], f"Privacy/hygiene violations found: {violations[:20]}")

    def test_required_oss_files_exist(self):
        missing = [rel for rel in REQUIRED_OSS_FILES if not (ROOT / rel).is_file()]
        self.assertEqual(missing, [], f"Missing required OSS files: {missing}")

    def test_markdown_relative_links_and_media_paths_exist(self):
        md_files = [ROOT / "README.md", ROOT / "README.zh-CN.md", *sorted((ROOT / "docs").glob("*.md"))]
        broken = []
        link_re = re.compile(r"!?\[[^\]]*\]\(([^)]+)\)")
        html_src_re = re.compile(r"""(?:src|srcset)=["']([^"']+)["']""")

        for md_path in md_files:
            if not md_path.is_file():
                continue
            text = md_path.read_text(encoding="utf-8")
            # Strip fenced code blocks before checking links
            text_no_code = re.sub(r"```[\s\S]*?```", "", text)
            candidates = link_re.findall(text_no_code) + html_src_re.findall(text_no_code)
            for raw in candidates:
                target = raw.strip().split()[0].split("#")[0].split("?")[0]
                if not target or target.startswith(("http://", "https://", "mailto:", "data:")):
                    continue
                resolved = (md_path.parent / unquote(target)).resolve()
                if not resolved.exists():
                    broken.append(f"{md_path.relative_to(ROOT)} -> {target}")
        self.assertEqual(broken, [], f"Broken relative links/images: {broken}")

    def test_version_parity_across_server_cpp_and_pkgbuild(self):
        version_ssot = (ROOT / "VERSION").read_text(encoding="utf-8").strip()
        import hub.server as srv
        main_txt = (ROOT / "src" / "main.cpp").read_text(encoding="utf-8")
        pro_txt = (ROOT / "antigravity-hub.pro").read_text(encoding="utf-8")
        pkg_txt = (ROOT / "pkgbuild" / "PKGBUILD").read_text(encoding="utf-8")

        m_cpp_fallback = re.search(r'#define\s+ANTIGRAVITY_HUB_VERSION\s+"([^"]+)"', main_txt)
        m_pro = re.search(r'^VERSION\s*=\s*([^\s#]+)', pro_txt, re.MULTILINE)
        m_pkg = re.search(r'^pkgver=([^\s#]+)', pkg_txt, re.MULTILINE)

        self.assertIsNotNone(m_cpp_fallback, "ANTIGRAVITY_HUB_VERSION fallback not found in src/main.cpp")
        self.assertIsNotNone(m_pro, "VERSION not found in antigravity-hub.pro")
        self.assertIsNotNone(m_pkg, "pkgver not found in pkgbuild/PKGBUILD")

        self.assertEqual(srv.__version__, version_ssot)
        self.assertEqual(m_cpp_fallback.group(1), version_ssot)
        self.assertEqual(m_pro.group(1), version_ssot)
        self.assertEqual(m_pkg.group(1), version_ssot)

    def test_zero_prose_dashes_in_readmes(self):
        for name in ("README.md", "README.zh-CN.md"):
            p = ROOT / name
            if not p.is_file():
                continue
            text = p.read_text(encoding="utf-8")
            self.assertNotIn("——", text, f"Forbidden double em-dash in {name}")
            self.assertNotIn("—", text, f"Forbidden em-dash in {name}")

    def test_docs_assets_pngs_are_valid_with_expected_dimensions(self):
        assets_dir = ROOT / "docs" / "assets"
        pngs = sorted(assets_dir.glob("*.png"))
        self.assertTrue(len(pngs) >= 1, "Expected PNG assets in docs/assets/")
        for png in pngs:
            data = png.read_bytes()
            self.assertEqual(data[:8], b"\x89PNG\r\n\x1a\n", f"Invalid PNG header: {png.name}")
            self.assertEqual(data[12:16], b"IHDR", f"Missing IHDR chunk: {png.name}")
            width, height = struct.unpack(">II", data[16:24])
            self.assertGreaterEqual(width, 200, f"PNG width too small ({width}): {png.name}")
            self.assertGreaterEqual(height, 200, f"PNG height too small ({height}): {png.name}")


    def test_zero_backup_or_obsolete_tracked_files(self):
        bad = []
        seen_lower = {}
        collisions = []
        for path in _git_tracked_files():
            rel = str(path.relative_to(ROOT))
            if ".bak" in path.name or rel.startswith("backups/"):
                bad.append(rel)
            top = rel.split("/", 1)[0].lower()
            is_dir = "/" in rel
            prev = seen_lower.get(top)
            if prev is not None and prev[1] != is_dir:
                collisions.append(f"{prev[0]} <-> {rel}")
            else:
                seen_lower[top] = (rel, is_dir)
        self.assertEqual(bad, [], f"Obsolete backup files tracked in git: {bad}")
        self.assertEqual(collisions, [], f"macOS APFS case-insensitive path collisions: {collisions}")

    def test_static_gates_script_exits_zero(self):
        gate_script = ROOT / "scripts" / "check_static_gates.py"
        self.assertTrue(gate_script.is_file(), f"Missing static gates script: {gate_script}")
        res = subprocess.run(
            [sys.executable, "-B", str(gate_script), "--root", str(ROOT)],
            capture_output=True,
            text=True,
            timeout=60,
        )
        self.assertEqual(
            res.returncode,
            0,
            f"Static gates failed (exit={res.returncode}):\nSTDOUT:\n{res.stdout}\nSTDERR:\n{res.stderr}",
        )


if __name__ == "__main__":
    unittest.main()
