#!/usr/bin/env python3
"""v6.3.1 UI polish regression tests for SSR, dashboard JS/CSS, and QML views."""

import atexit
import importlib
import json
import os
import re
import shutil
import sys
import tempfile
import time
import unittest
from pathlib import Path
from unittest import mock

_BOOT_HOME = tempfile.mkdtemp(prefix="ag_v631_boot_")
atexit.register(lambda: shutil.rmtree(_BOOT_HOME, ignore_errors=True))
os.environ["HOME"] = _BOOT_HOME
os.environ["ANTIGRAVITY_HUB_DIR"] = str(Path(_BOOT_HOME) / ".antigravity_hub")

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))


def _rebind_module_paths(mod, old_root: str, new_home: Path, patches: list) -> None:
    """Rebind cached module-level paths pointing under old_root to per-test new_home."""
    old_res = str(Path(old_root).resolve())
    for name, val in list(vars(mod).items()):
        if name.startswith("__") or not isinstance(val, (Path, str)):
            continue
        raw = str(val)
        prefix = old_res if raw.startswith(old_res) else (old_root if raw.startswith(old_root) else "")
        if not prefix:
            continue
        rel = os.path.relpath(raw, prefix)
        target = (new_home / rel) if isinstance(val, Path) else str(new_home / rel)
        p = mock.patch.object(mod, name, target)
        p.start()
        patches.append(p)


def _make_account(email: str, *, aicode_scope_missing: bool = False) -> dict:
    now_ts = int(time.time())
    exp = now_ts + 3600
    acc = {
        "email": email,
        "pro": True,
        "tier": "PRO",
        "oauth_channel": "legacy_10710",
        "refresh_token": "1//legacy_refresh_token_demo",
        "access_token": "ya29.access_token_demo",
        "expires_at": exp,
        "expiry_timestamp": exp,
        "last_refreshed_ts": now_ts,
        "last_used_time": now_ts - 600,
        "gemini": {
            "quota_5h": 0.85,
            "quota_weekly": 0.90,
            "reset_time_5h": "",
            "reset_time_weekly": "",
            "reset_time": "",
        },
        "claude": {
            "quota_5h": 0.85,
            "quota_weekly": 0.90,
            "reset_time_5h": "",
            "reset_time_weekly": "",
            "reset_time": "",
        },
    }
    if aicode_scope_missing:
        acc["aicode_scope_missing"] = True
    return acc


def _extract_js_function_body(js_text: str, func_name: str) -> str:
    """Extract a JS function block starting from `function <func_name>(` by brace matching."""
    m = re.search(rf"\b(?:async\s+)?function\s+{re.escape(func_name)}\s*\([^)]*\)\s*\{{", js_text)
    if not m:
        return ""
    start = m.end() - 1
    depth = 0
    for idx in range(start, len(js_text)):
        ch = js_text[idx]
        if ch == "{":
            depth += 1
        elif ch == "}":
            depth -= 1
            if depth == 0:
                return js_text[start : idx + 1]
    return ""


class TestV631UiPolish(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory(prefix="ag_v631_case_")
        self.home = Path(self._tmp.name)
        self.hub_dir = self.home / ".antigravity_hub"
        self.hub_dir.mkdir(parents=True, exist_ok=True)
        self.accounts_file = self.hub_dir / "data" / "accounts_hub.json"
        self.accounts_file.parent.mkdir(parents=True, exist_ok=True)

        self._patches = [
            mock.patch.dict(
                os.environ,
                {
                    "HOME": str(self.home),
                    "ANTIGRAVITY_HUB_DIR": str(self.hub_dir),
                },
            )
        ]
        self._patches[0].start()

        self.srv = importlib.import_module("hub.server")

        root_res = str(ROOT.resolve())
        for mod in list(sys.modules.values()):
            mod_file = getattr(mod, "__file__", "") or ""
            if mod_file and str(Path(mod_file).resolve()).startswith(root_res):
                _rebind_module_paths(mod, _BOOT_HOME, self.home, self._patches)

        for attr, fname in (
            ("BASE_DATA_DIR", ""),
            ("HUB_DIR", "data"),
            ("ACCOUNTS_HUB_FILE", "data/accounts_hub.json"),
            ("MANUAL_OVERRIDE_LOCK_PATH", "manual_override_lock.json"),
            ("MANUAL_OVERRIDE_LOCK_FILE", "manual_override_lock.json"),
            ("AUTO_ROTATION_CONFIG_PATH", "auto_rotation_config.json"),
            ("HUB_ACCOUNTS_PATH", "data/accounts_hub.json"),
        ):
            if hasattr(self.srv, attr):
                cur_val = getattr(self.srv, attr)
                dest = (self.hub_dir / fname) if fname else self.hub_dir
                target = dest if isinstance(cur_val, Path) else str(dest)
                p = mock.patch.object(self.srv, attr, target)
                p.start()
                self._patches.append(p)

        self.engine = self.srv.HubEngine()
        if hasattr(self.engine, "data_dir"):
            self.engine.data_dir = str(self.hub_dir)
        if hasattr(self.engine, "accounts_file"):
            self.engine.accounts_file = str(self.accounts_file)

    def tearDown(self) -> None:
        for p in reversed(self._patches):
            p.stop()
        self._tmp.cleanup()

    def _write_hub_accounts(self, active_email: str, accounts: dict) -> None:
        payload = {
            "active_email": active_email,
            "accounts": accounts,
            "last_updated": int(time.time()),
        }
        self.accounts_file.write_text(
            json.dumps(payload, ensure_ascii=False, indent=2),
            encoding="utf-8",
        )

    def test_ssr_omits_scope_warn_badge_and_keeps_reauth_button(self) -> None:
        self._write_hub_accounts(
            "carol@example.com",
            {
                "carol@example.com": _make_account("carol@example.com"),
                "alice@example.com": _make_account("alice@example.com", aicode_scope_missing=False),
                "bob@example.com": _make_account("bob@example.com", aicode_scope_missing=True),
            },
        )

        with mock.patch.object(self.srv, "ENGINE", self.engine):
            html = self.srv.render_table_rows(include_oob=False, lang="zh")

        bob_match = re.search(r'<tr\b[^>]*data-email="bob@example\.com"[^>]*>.*?</tr>', html, re.S)
        alice_match = re.search(r'<tr\b[^>]*data-email="alice@example\.com"[^>]*>.*?</tr>', html, re.S)
        self.assertIsNotNone(bob_match, "Expected bob@example.com row in SSR output")
        self.assertIsNotNone(alice_match, "Expected alice@example.com row in SSR output")

        bob_row = bob_match.group(0)
        alice_row = alice_match.group(0)

        self.assertNotIn("scope-warn-badge", bob_row)
        self.assertIn("btn-reauth", bob_row)
        self.assertIn('data-act="reauth"', bob_row)
        self.assertNotIn("scope-warn-badge", alice_row)
        self.assertNotIn("btn-reauth", alice_row)

    def test_dashboard_js_rotation_off_banner_polish(self) -> None:
        js_text = (ROOT / "hub" / "dashboard.js").read_text(encoding="utf-8")

        self.assertNotIn("rotOffSourceLabel", js_text)
        self.assertNotIn("t('rotOffSourceLabel')", js_text)
        self.assertIn("btn-rotation-off-dismiss", js_text)
        self.assertIn("dismissRotationOffBanner", js_text)
        self.assertIn("resetRotationOffDismiss", js_text)

        apply_body = _extract_js_function_body(js_text, "applyRotationMode")
        save_body = _extract_js_function_body(js_text, "saveSettings")
        self.assertTrue(apply_body, "Expected applyRotationMode function in hub/dashboard.js")
        self.assertTrue(save_body, "Expected saveSettings function in hub/dashboard.js")
        self.assertIn("resetRotationOffDismiss(", apply_body)
        self.assertIn("resetRotationOffDismiss(", save_body)

    def test_dashboard_css_rotation_off_ink_green_and_no_scope_warn_badge(self) -> None:
        css_text = (ROOT / "hub" / "dashboard.css").read_text(encoding="utf-8")

        banner_match = re.search(r"\.rotation-off-banner\s*\{([^}]*)\}", css_text, re.S)
        self.assertIsNotNone(banner_match, "Expected .rotation-off-banner rule in hub/dashboard.css")
        banner_body = banner_match.group(1)
        self.assertIn("--ag-cta-bg", banner_body)
        self.assertIn("--ag-accent-active", banner_body)
        self.assertNotIn("--ag-offline-", banner_body)
        self.assertNotIn("--ag-accent-blocked", banner_body)

        badge_match = re.search(r"\.rotation-off-badge\s*\{([^}]*)\}", css_text, re.S)
        self.assertIsNotNone(badge_match, "Expected .rotation-off-badge rule in hub/dashboard.css")
        badge_body = badge_match.group(1)
        self.assertIn("--ag-btn-inuse-bg", badge_body)
        self.assertIn("--ag-btn-inuse-fg", badge_body)

        self.assertIn(".btn-rot-dismiss", css_text)
        self.assertNotIn(".scope-warn-badge", css_text)
        self.assertRegex(css_text, r"\.btn-reauth\s*\{")
        self.assertRegex(css_text, r'\[data-theme="light"\][^{]*\.btn-reauth\s*\{')

    def test_main_qml_rotation_off_banner_ink_green_and_dismissible(self) -> None:
        qml_text = (ROOT / "src" / "Main.qml").read_text(encoding="utf-8")

        self.assertNotIn("updatedByText", qml_text)
        self.assertIn("bannerDismissRotationButton", qml_text)
        self.assertIn("dismissed", qml_text)
        self.assertIn("#173027", qml_text)
        self.assertIn("#E9F1ED", qml_text)

    def test_account_list_view_qml_moves_reauth_to_action_column(self) -> None:
        qml_text = (ROOT / "src" / "AccountListView.qml").read_text(encoding="utf-8")

        self.assertNotIn("aicodeScopeBadge", qml_text)
        self.assertNotIn("aicodeScopeMouse", qml_text)
        self.assertIn("btnReauth", qml_text)
        self.assertIn('qsTr("Re-auth")', qml_text)
        in_use_idx = qml_text.find("id: btnInUse")
        reauth_idx = qml_text.find("id: btnReauth")
        self.assertGreater(in_use_idx, -1)
        self.assertGreater(reauth_idx, in_use_idx)


if __name__ == "__main__":
    unittest.main()
