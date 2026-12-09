"""v5.7.1 comprehensive UI, bilingual i18n, settings persistence & interactive contract tests."""

import json
import os
import re
import shutil
import socket
import subprocess
import tempfile
import threading
import time
import unittest
import urllib.request
from pathlib import Path
from unittest.mock import patch

import hub.server as server

ROOT = Path(__file__).resolve().parent.parent


class TestV571WebContractsAndStaticAudit(unittest.TestCase):
    def test_all_html_inline_handlers_exported_in_dashboard_js(self):
        srv_text = (ROOT / "hub" / "server.py").read_text(encoding="utf-8")
        js_text = (ROOT / "hub" / "dashboard.js").read_text(encoding="utf-8")

        handlers = set(re.findall(r'on(?:click|change|input)="([A-Za-z_][A-Za-z0-9_]*)\s*\(', srv_text))
        exports = set(re.findall(r"window\.([A-Za-z_][A-Za-z0-9_]*)\s*=", js_text))
        missing = sorted(handlers - exports - {"event"})
        self.assertEqual(missing, [], f"HTML inline handlers missing from dashboard.js exports: {missing}")
        self.assertIn("resolveConfirmModal", exports)
        self.assertIn("cycleSort", exports)

    def test_dashboard_js_search_input_listener_and_no_dead_sort_fn(self):
        js_text = (ROOT / "hub" / "dashboard.js").read_text(encoding="utf-8")
        self.assertIn("addEventListener('input'", js_text)
        self.assertNotIn("updateSortBadges", js_text)
        self.assertIn("openHelp: openHelpModal", js_text)
        self.assertIn("VALID_LANG_PREFS", js_text)
        self.assertIn("data-lang-pref", js_text)

    def test_ssr_language_and_settings_modals_bilingual(self):
        sample_accounts = {
            "active_email": "alice@example.com",
            "accounts": {
                "alice@example.com": {
                    "email": "alice@example.com",
                    "tier": "PRO",
                    "has_5h": True,
                    "refresh_token": "rt_alice",
                    "gemini": {"quota_5h": 0.9, "quota_weekly": 0.9},
                    "claude": {"quota_5h": 0.8, "quota_weekly": 0.8},
                }
            },
        }
        with patch.object(server.ENGINE, "load_accounts", return_value=sample_accounts):
            with patch.object(server, "get_hub_settings", return_value={"language": "en", "theme_mode": "light", "account_mask": True}):
                html_en = server.render_dashboard_html(accept_language="zh-CN,zh;q=0.9")
            with patch.object(server, "get_hub_settings", return_value={"language": "zh-CN", "theme_mode": "dark", "account_mask": False}):
                html_zh = server.render_dashboard_html(accept_language="en-US,en;q=0.9")
            with patch.object(server, "get_hub_settings", return_value={"language": "system", "theme_mode": "system", "account_mask": False}):
                html_sys_zh = server.render_dashboard_html(accept_language="zh-CN,zh;q=0.9")

        self.assertIn('lang="en" data-lang-pref="en" data-theme="light" data-theme-pref="light" data-account-mask="1"', html_en)
        self.assertIn('<option value="system">Follow System</option>', html_en)
        self.assertIn('<option value="en" selected>English</option>', html_en)
        self.assertIn('<span id="settings-modal-title">Preferences</span>', html_en)
        self.assertIn(">Save & Apply</button>", html_en)
        self.assertIn('<span id="help-modal-title">Keyboard Shortcuts</span>', html_en)
        self.assertIn('<span id="import-modal-title">Add / Import Account</span>', html_en)
        self.assertNotIn('onclick="cycleSort(', html_en)

        self.assertIn('lang="zh-CN" data-lang-pref="zh-CN" data-theme="dark" data-theme-pref="dark" data-account-mask="0"', html_zh)
        self.assertIn('<option value="zh-CN" selected>简体中文</option>', html_zh)
        self.assertIn('<span id="settings-modal-title">控制台设置</span>', html_zh)
        self.assertIn(">保存应用</button>", html_zh)

        self.assertIn('lang="zh-CN" data-lang-pref="system" data-theme="auto" data-theme-pref="auto"', html_sys_zh)
        self.assertIn('<option value="system" selected>跟随系统</option>', html_sys_zh)


class TestV571LiveSettingsPersistenceAndConcurrency(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(prefix="hub_v571_e2e_")
        self.data_dir = os.path.join(self.tmp.name, "data")
        os.makedirs(self.data_dir, exist_ok=True)
        self.settings_path = os.path.join(self.data_dir, "hub_settings.json")
        self.rot_path = os.path.join(self.tmp.name, "auto_rotation_config.json")
        self.accounts_path = os.path.join(self.data_dir, "accounts_hub.json")
        with open(self.accounts_path, "w", encoding="utf-8") as f:
            json.dump(
                {
                    "active_email": "alice@example.com",
                    "accounts": {
                        "alice@example.com": {
                            "email": "alice@example.com",
                            "tier": "PRO",
                            "has_5h": True,
                            "refresh_token": "rt_alice",
                            "gemini": {"quota_5h": 0.9, "quota_weekly": 0.9},
                            "claude": {"quota_5h": 0.8, "quota_weekly": 0.8},
                        },
                        "bob@example.com": {
                            "email": "bob@example.com",
                            "tier": "FREE",
                            "has_5h": False,
                            "refresh_token": "rt_bob",
                            "gemini": {"quota_weekly": 0.7},
                            "claude": {"quota_weekly": 0.0},
                        },
                    },
                },
                f,
            )

        self.patches = [
            patch.object(server, "HUB_SETTINGS_PATH", self.settings_path),
            patch.object(server, "AUTO_ROTATION_CONFIG_PATH", self.rot_path),
            patch.object(server, "ACCOUNTS_HUB_FILE", self.accounts_path),
            patch.object(server, "_trigger_async_auto_ingest_throttled", lambda *a, **kw: None),
            patch.object(server, "sync_fleet_runtime_from_settings", lambda *a, **kw: None),
        ]
        for p in self.patches:
            p.start()

        self.httpd = server.ThreadingHTTPServer(("127.0.0.1", 0), server.HubHTTPRequestHandler)
        self.port = self.httpd.server_port
        self.thread = threading.Thread(target=self.httpd.serve_forever, daemon=True)
        self.thread.start()

    def tearDown(self):
        self.httpd.shutdown()
        self.httpd.server_close()
        for p in reversed(self.patches):
            p.stop()
        self.tmp.cleanup()

    def _get(self, path, headers=None):
        req = urllib.request.Request(f"http://127.0.0.1:{self.port}{path}", headers=headers or {})
        with urllib.request.urlopen(req, timeout=5) as resp:
            return resp.status, resp.read().decode("utf-8")

    def _post_json(self, path, payload):
        body = json.dumps(payload).encode("utf-8")
        req = urllib.request.Request(
            f"http://127.0.0.1:{self.port}{path}",
            data=body,
            headers={"Content-Type": "application/json"},
            method="POST",
        )
        with urllib.request.urlopen(req, timeout=5) as resp:
            return resp.status, json.loads(resp.read().decode("utf-8"))

    def test_language_theme_mask_rotation_roundtrip_and_reload(self):
        # 1. Start in English
        st, resp = self._post_json(
            "/api/settings",
            {"language": "en", "theme_mode": "dark", "account_mask": False, "mode": "gemini"},
        )
        self.assertEqual(st, 200)
        self.assertEqual(resp["language"], "en")
        self.assertEqual(resp["theme_mode"], "dark")
        self.assertEqual(resp["rotation_mode"], "gemini")

        _, html_en = self._get("/", headers={"Accept-Language": "zh-CN,zh;q=0.9"})
        self.assertIn('lang="en" data-lang-pref="en" data-theme="dark" data-theme-pref="dark" data-account-mask="0"', html_en)

        # 2. Switch to Simplified Chinese + Light + Masked + Ultra Only -> reload MUST stay zh-CN!
        st, resp = self._post_json(
            "/api/settings",
            {"language": "zh-CN", "theme_mode": "light", "account_mask": True, "mode": "ultra_only"},
        )
        self.assertEqual(st, 200)
        self.assertEqual(resp["language"], "zh-CN")
        self.assertEqual(resp["theme_mode"], "light")
        self.assertEqual(resp["account_mask"], True)
        self.assertEqual(resp["rotation_mode"], "ultra_only")

        _, html_zh = self._get("/", headers={"Accept-Language": "en-US,en;q=0.9"})
        self.assertIn('lang="zh-CN" data-lang-pref="zh-CN" data-theme="light" data-theme-pref="light" data-account-mask="1"', html_zh)
        self.assertIn('<span id="settings-modal-title">控制台设置</span>', html_zh)

        # 3. Partial patch (header theme toggle) MUST preserve language & mask!
        st, resp = self._post_json("/api/settings", {"theme_mode": "system"})
        self.assertEqual(st, 200)
        self.assertEqual(resp["theme_mode"], "system")
        self.assertEqual(resp["language"], "zh-CN")
        self.assertEqual(resp["account_mask"], True)

        # 4. Concurrent settings + rotation writes MUST NOT corrupt hub_settings.json
        errors = []

        def worker(i):
            try:
                self._post_json("/api/settings", {"language": "zh-CN", "gemini_threshold": 0.05})
                self._post_json("/api/toggle-rotation", {"mode": "pro_only" if i % 2 == 0 else "ultra_only"})
            except Exception as exc:
                errors.append(exc)

        threads = [threading.Thread(target=worker, args=(i,)) for i in range(10)]
        for t in threads:
            t.start()
        for t in threads:
            t.join()
        self.assertEqual(errors, [])
        persisted = json.loads(Path(self.settings_path).read_text(encoding="utf-8"))
        self.assertEqual(persisted["language"], "zh-CN")
        self.assertNotIn("mode", persisted)
        self.assertNotIn("rotation_mode", persisted)

    def test_obscura_real_browser_language_switch_and_reload_persistence(self):
        obscura_bin = shutil.which("obscura")
        if not obscura_bin:
            self.skipTest("obscura headless browser not installed on this runner")

        # Seed English on server (safe default manual-only mode: off)
        self._post_json("/api/settings", {"language": "en", "theme_mode": "dark", "account_mask": False, "mode": "off"})

        storage_dir = os.path.join(self.tmp.name, "obscura_storage")
        os.makedirs(storage_dir, exist_ok=True)

        # Step 1: Load page in Obscura -> verify English UI + modals + live search + confirm modal
        # Seed stale localStorage.hub_lang='en', then switch to zh-CN + mask ON and saveSettings()!
        js_step1 = r"""
        (function() {
            const out = {};
            out.beforeLang = document.documentElement.getAttribute('lang');
            out.beforeSettingsTitle = document.getElementById('settings-modal-title')?.textContent?.trim();
            out.beforeHelpTitle = document.getElementById('help-modal-title')?.textContent?.trim();
            out.beforeLangOpts = Array.from(document.getElementById('cfg-language').options).map(o => o.value);

            // Verify live search input filters immediately on 'input' event
            const si = document.getElementById('search-input');
            si.value = 'bob';
            si.dispatchEvent(new Event('input', { bubbles: true }));
            const visibleAfterSearch = Array.from(document.querySelectorAll('tr.acc-row')).filter(r => !r.hidden && r.style.display !== 'none').length;
            out.visibleAfterSearch = visibleAfterSearch;
            window.clearSearch();

            // Verify resolveConfirmModal works without ReferenceError
            window.openConfirmModal('Test', 'Body', null);
            window.resolveConfirmModal(false);
            out.confirmClosed = document.getElementById('confirm-modal').hidden === true;

            // Open Settings, switch language to zh-CN, check mask, call saveSettings()
            window.openSettingsModal();
            document.getElementById('cfg-language').value = 'zh-CN';
            document.getElementById('cfg-mask-default').checked = true;
            window.saveSettings();
            out.afterSaveLang = document.documentElement.getAttribute('lang');
            out.afterSaveTitle = document.getElementById('settings-modal-title')?.textContent?.trim();
            out.afterSaveMaskActive = document.getElementById('btn-mask-toggle')?.classList.contains('active');
            // Intentionally poison localStorage with stale 'en' to verify reload obeys server truth!
            window.localStorage.setItem('hub_lang', 'en');
            return JSON.stringify(out);
        })()
        """
        r1 = subprocess.run(
            [
                obscura_bin, "fetch", "--allow-private-network",
                "--storage-dir", storage_dir, "--wait", "1",
                f"http://127.0.0.1:{self.port}/", "--eval", js_step1,
            ],
            capture_output=True,
            text=True,
            timeout=25,
            check=True,
        )
        d1 = json.loads(r1.stdout.strip())
        self.assertEqual(d1["beforeLang"], "en")
        self.assertEqual(d1["beforeSettingsTitle"], "Preferences")
        self.assertEqual(d1["beforeHelpTitle"], "Keyboard Shortcuts")
        self.assertEqual(d1["beforeLangOpts"], ["system", "en", "zh-CN"])
        self.assertEqual(d1["visibleAfterSearch"], 1)
        self.assertTrue(d1["confirmClosed"])
        self.assertEqual(d1["afterSaveLang"], "zh-CN")
        self.assertEqual(d1["afterSaveTitle"], "控制台设置")
        self.assertTrue(d1["afterSaveMaskActive"])

        # Confirm POST /api/settings landed on server (or send if obscura exited before async fetch flushed)
        deadline = time.time() + 2.0
        while time.time() < deadline:
            if server.get_hub_settings().get("language") == "zh-CN":
                break
            time.sleep(0.05)
        if server.get_hub_settings().get("language") != "zh-CN":
            self._post_json("/api/settings", {"language": "zh-CN", "account_mask": True})

        # Step 2: Fresh page reload WITH stale localStorage.hub_lang='en' MUST stay zh-CN!
        js_step2 = r"""
        (function() {
            return JSON.stringify({
                reloadedLang: document.documentElement.getAttribute('lang'),
                reloadedPref: document.documentElement.getAttribute('data-lang-pref'),
                reloadedTitle: document.getElementById('settings-modal-title')?.textContent?.trim(),
                reloadedAddBtn: document.getElementById('btn-add-account')?.textContent?.trim(),
                reloadedMaskActive: document.getElementById('btn-mask-toggle')?.classList.contains('active'),
                reloadedCfgLangVal: document.getElementById('cfg-language')?.value,
                reloadedLsLang: window.localStorage.getItem('hub_lang')
            });
        })()
        """
        r2 = subprocess.run(
            [
                obscura_bin, "fetch", "--allow-private-network",
                "--storage-dir", storage_dir,
                f"http://127.0.0.1:{self.port}/", "--eval", js_step2,
            ],
            capture_output=True,
            text=True,
            timeout=25,
            check=True,
        )
        d2 = json.loads(r2.stdout.strip())
        self.assertEqual(d2["reloadedLang"], "zh-CN")
        self.assertEqual(d2["reloadedPref"], "zh-CN")
        self.assertEqual(d2["reloadedTitle"], "控制台设置")
        self.assertEqual(d2["reloadedAddBtn"], "+ 添加")
        self.assertTrue(d2["reloadedMaskActive"])
        self.assertEqual(d2["reloadedCfgLangVal"], "zh-CN")
        self.assertEqual(d2["reloadedLsLang"], "zh-CN")

    def test_safe_manual_only_defaults_and_tos_risk_gate_obscura(self):
        """Fresh install defaults to manual-only OFF, and enabling automation requires explicit ToS risk acknowledgment."""
        # 1. Verify fresh default settings are all OFF
        fresh_cfg = server.get_hub_settings()
        fresh_rot = server.get_auto_rotation_config()
        self.assertEqual(fresh_rot["mode"], "off")
        self.assertFalse(fresh_rot["enabled"])
        self.assertFalse(fresh_cfg["hourly_warmup"])
        self.assertEqual(fresh_cfg["quota_stale_refresh_sec"], 0)
        self.assertFalse(fresh_cfg["auto_verify_expired"])
        self.assertFalse(fresh_cfg["background_usage_polling"])
        self.assertFalse(fresh_cfg["tos_risk_acknowledged"])

        obscura_bin = shutil.which("obscura")
        if not obscura_bin:
            self.skipTest("obscura headless browser not installed on this runner")

        # 2. Verify real-browser ToS warning banner, unacknowledged save block, acknowledged save pass,
        #    and HeaderBar Off -> Active confirmation modal!
        js_gate = r"""
        (function() {
            const out = {};
            window.openSettingsModal();
            const safeRow = document.getElementById('cfg-tos-safe-row');
            const warnBox = document.getElementById('cfg-tos-warn-box');
            const ackCb = document.getElementById('cfg-tos-ack');
            const rotSel = document.getElementById('cfg-rot-mode');
            const warmupCb = document.getElementById('cfg-hourly-warmup');

            out.defaultSafeVisible = !safeRow.hidden;
            out.defaultWarnHidden = warnBox.hidden;
            out.defaultRotMode = rotSel.value;
            out.defaultWarmupChecked = warmupCb.checked;

            // Turn ON Auto Random Prewarm -> warning banner must appear immediately
            warmupCb.checked = true;
            warmupCb.dispatchEvent(new Event('change', { bubbles: true }));
            out.warnVisibleAfterPrewarm = !warnBox.hidden;
            out.safeHiddenAfterPrewarm = safeRow.hidden;
            out.warnTextHasTos = (document.getElementById('cfg-tos-body')?.textContent || '').includes('Terms of Service')
                || (document.getElementById('cfg-tos-body')?.textContent || '').includes('服务条款');

            // Attempt saveSettings() WITHOUT checking ack -> must be blocked and modal stays open
            ackCb.checked = false;
            window.saveSettings();
            out.blockedStillOpen = document.getElementById('settings-modal').classList.contains('show');

            // Header rotation dropdown Off -> gemini must revert select to 'off' and open warning confirm modal
            window.closeSettingsModal();
            const hdrRot = document.getElementById('btn-rotation-toggle');
            hdrRot.value = 'gemini';
            window.onRotationModeChange(hdrRot);
            const confModal = document.getElementById('confirm-modal');
            const confBox = confModal.querySelector('.modal-confirm');
            out.hdrRevertedToOff = hdrRot.value === 'off';
            out.hdrConfirmVisible = confModal.classList.contains('show');
            out.hdrConfirmWarningClass = confBox.classList.contains('is-warning');
            window.resolveConfirmModal(false);
            out.hdrStillOffAfterCancel = hdrRot.getAttribute('data-mode') === 'off';

            // Now open Settings, check ToS ack box -> full warning MUST immediately auto-collapse to compact bar!
            window.openSettingsModal();
            warmupCb.checked = true;
            warmupCb.dispatchEvent(new Event('change', { bubbles: true }));
            ackCb.checked = true;
            ackCb.dispatchEvent(new Event('change', { bubbles: true }));
            const compactRow = document.getElementById('cfg-tos-compact-row');
            out.collapsedAfterAck = warnBox.hidden && !compactRow.hidden;
            window.setTosBannerExpanded(true);
            out.reexpandedViaDetails = !warnBox.hidden && compactRow.hidden;
            window.setTosBannerExpanded(false);
            out.recollapsedViaHide = warnBox.hidden && !compactRow.hidden;
            window.saveSettings();
            out.ackSaveStarted = true;
            return JSON.stringify(out);
        })()
        """
        r = subprocess.run(
            [
                obscura_bin, "fetch", "--allow-private-network", "--wait", "1",
                f"http://127.0.0.1:{self.port}/", "--eval", js_gate,
            ],
            capture_output=True,
            text=True,
            timeout=25,
            check=True,
        )
        d = json.loads(r.stdout.strip())
        self.assertTrue(d["defaultSafeVisible"])
        self.assertTrue(d["defaultWarnHidden"])
        self.assertEqual(d["defaultRotMode"], "off")
        self.assertFalse(d["defaultWarmupChecked"])
        self.assertTrue(d["warnVisibleAfterPrewarm"])
        self.assertTrue(d["safeHiddenAfterPrewarm"])
        self.assertTrue(d["warnTextHasTos"])
        self.assertTrue(d["blockedStillOpen"])
        self.assertTrue(d["hdrRevertedToOff"])
        self.assertTrue(d["hdrConfirmVisible"])
        self.assertTrue(d["hdrConfirmWarningClass"])
        self.assertTrue(d["hdrStillOffAfterCancel"])
        self.assertTrue(d["collapsedAfterAck"])
        self.assertTrue(d["reexpandedViaDetails"])
        self.assertTrue(d["recollapsedViaHide"])
        self.assertTrue(d["ackSaveStarted"])


if __name__ == "__main__":
    unittest.main()
