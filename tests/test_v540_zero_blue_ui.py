import os
import pathlib
import re
import unittest
from unittest.mock import patch

from hub import server


ROOT = pathlib.Path(__file__).resolve().parent.parent

FORBIDDEN_BLUE_HEXES = {
    "#0284C7",
    "#0369A1",
    "#0EA5E9",
    "#38BDF8",
    "#7DD3FC",
    "#BAE6FD",
    "#E0F2FE",
    "#1D4ED8",
    "#2563EB",
    "#3B82F6",
    "#60A5FA",
    "#93C5FD",
    "#1E40AF",
    "#1E3A8A",
    "#4285F4",
    "#00F0FF",
    "#6366F1",
    "#4F46E5",
    "#818CF8",
    "#007AFF",
    "#0A84FF",
}

FORBIDDEN_LIGHT_NEON_GREEN_HEXES = {
    "#10B981",
    "#059669",
    "#16A34A",
    "#22C55E",
    "#34D399",
    "#6EE7B7",
}


class V540ZeroBlueUiTests(unittest.TestCase):
    def _scan_forbidden_hexes(self, text: str, forbidden: set[str], label: str) -> None:
        found = set()
        for m in re.finditer(r"#[0-9a-fA-F]{6}\b", text):
            hx = m.group(0).upper()
            if hx in forbidden:
                found.add(hx)
        self.assertEqual(found, set(), f"Forbidden hex(es) {sorted(found)} found in {label}")

    def test_zero_blue_hex_in_css_qml_theme_and_logo(self):
        targets = [
            ROOT / "hub" / "dashboard.css",
            ROOT / "src" / "theme.cpp",
            ROOT / "src" / "assets" / "logo.svg",
            *sorted((ROOT / "src").glob("*.qml")),
        ]
        for path in targets:
            self.assertTrue(path.is_file(), f"Missing target file: {path}")
            content = path.read_text(encoding="utf-8")
            self._scan_forbidden_hexes(content, FORBIDDEN_BLUE_HEXES, str(path.relative_to(ROOT)))

    def test_no_neon_green_in_light_css(self):
        css = (ROOT / "hub" / "dashboard.css").read_text(encoding="utf-8")
        # Check light-mode CSS blocks specifically (both data-theme="light" and prefers-color-scheme: light)
        light_blocks = re.findall(
            r'(?:data-theme="light"|prefers-color-scheme:\s*light)[^{]*\{([\s\S]*?)\n\}',
            css,
        )
        self.assertTrue(light_blocks, "Expected light theme CSS blocks in hub/dashboard.css")
        for idx, block in enumerate(light_blocks):
            self._scan_forbidden_hexes(
                block,
                FORBIDDEN_LIGHT_NEON_GREEN_HEXES,
                f"hub/dashboard.css light block #{idx + 1}",
            )

    def test_badge_uniform_width_and_zero_blue_checkbox_layout(self):
        css = (ROOT / "hub" / "dashboard.css").read_text(encoding="utf-8")
        self.assertRegex(css, r"\.badge-tier\b[\s\S]*?width:\s*56px\s*;")
        self.assertRegex(css, r"\.badge-tier\b[\s\S]*?justify-content:\s*center\s*;")
        self.assertNotIn('html[lang="en"] #btn-settings', css)
        self.assertNotIn('html[lang="en"] #btn-refresh-all', css)
        self.assertIn(".badge-ultra", css)
        self.assertIn(".badge-pro", css)
        self.assertIn(".badge-free", css)
        self.assertIn("appearance: none", css)
        self.assertIn("inset 3px 0 0", css)

    def test_ssr_invariants_preserved_in_v540(self):
        sample_accounts = {
            "active_email": "ultra@gmail.com",
            "accounts": {
                "ultra@gmail.com": {
                    "email": "ultra@gmail.com",
                    "has_5h": True,
                    "has_neon": True,
                    "is_ultra": True,
                    "paid_tier_id": "g1-ultra-tier",
                    "tier": "PRO",
                    "claude_version": "5.5",
                    "claude_models": ["claude-opus-5-5-high"],
                    "gemini": {"quota_5h": 0.9, "quota_weekly": 0.9},
                    "claude": {"quota_5h": 0.9, "quota_weekly": 0.9},
                },
                "pro@gmail.com": {
                    "email": "pro@gmail.com",
                    "has_5h": True,
                    "has_neon": True,
                    "tier": "PRO",
                    "claude_version": "5.5",
                    "claude_models": ["claude-opus-5-5-high"],
                    "gemini": {"quota_5h": 0.8, "quota_weekly": 0.8},
                    "claude": {"quota_5h": 0.8, "quota_weekly": 0.8},
                },
            },
        }
        with patch.object(server.ENGINE, "load_accounts", return_value=sample_accounts):
            html = server.render_dashboard_html()

        self.assertIn("background-color: #FEF3C7;", html)
        self.assertIn("const PAGE_SIZE = 20;", html)
        self.assertIn("20 / 页", html)
        self.assertIn("min-width: 544px", html)
        self.assertIn('id="btn-add-account"', html)
        self.assertIn("+ 添加", html)
        self.assertIn('value="20x_ultra"', html)
        for col_w in ("24px", "20px", "70px", "86px", "135px", "50px"):
            self.assertIn(col_w, html)
        for icon_cls in ("icon-refresh", "icon-eye", "icon-eye-off", "icon-gear"):
            self.assertIn(icon_cls, html)
        self.assertNotIn('data-act="pin"', html)
        self.assertNotIn('data-act="copy"', html)
        self.assertIn('data-act="refresh"', html)


if __name__ == "__main__":
    unittest.main()
