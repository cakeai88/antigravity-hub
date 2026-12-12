#!/usr/bin/env python3
"""v5.7.6 tests: core/updater.py SemVer, URL allowlist, SHA-256 verification,
asset selection, background auto-update trigger, settings schema, and UI markers."""

import json
import os
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import MagicMock, patch

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from core.updater import (
    HubUpdateManager,
    compute_file_sha256,
    is_allowed_update_url,
    is_newer_version,
    normalize_version,
    parse_semver,
    parse_sha256sums,
    select_release_asset,
)


class TestUpdaterCore(unittest.TestCase):
    def test_semver_comparison(self):
        self.assertEqual(parse_semver("v5.7.6"), (5, 7, 6))
        self.assertEqual(normalize_version("v5.8.0"), "5.8.0")
        self.assertTrue(is_newer_version("v5.8.0", "5.7.6"))
        self.assertTrue(is_newer_version("5.7.7", "5.7.6"))
        self.assertFalse(is_newer_version("5.7.6", "5.7.6"))
        self.assertFalse(is_newer_version("5.7.5", "5.7.6"))

    def test_https_allowlist(self):
        self.assertTrue(is_allowed_update_url("https://api.github.com/repos/dunova/antigravity-hub/releases/latest"))
        self.assertTrue(is_allowed_update_url("https://github.com/dunova/antigravity-hub/releases/download/v5.8.0/Antigravity-Hub-v5.8.0-macos-arm64.dmg"))
        self.assertFalse(is_allowed_update_url("http://github.com/dunova/antigravity-hub/releases/latest"))
        self.assertFalse(is_allowed_update_url("https://evil.example.com/payload.dmg"))

    def test_asset_selection_macos_and_linux(self):
        assets = [
            {"name": "Antigravity-Hub-v5.8.0-macos-arm64.dmg", "browser_download_url": "https://github.com/dunova/antigravity-hub/releases/download/v5.8.0/Antigravity-Hub-v5.8.0-macos-arm64.dmg"},
            {"name": "Antigravity-Hub-v5.8.0-macos-x86_64.dmg", "browser_download_url": "https://github.com/dunova/antigravity-hub/releases/download/v5.8.0/Antigravity-Hub-v5.8.0-macos-x86_64.dmg"},
            {"name": "install.sh", "browser_download_url": "https://github.com/dunova/antigravity-hub/releases/download/v5.8.0/install.sh"},
            {"name": "SHA256SUMS.txt", "browser_download_url": "https://github.com/dunova/antigravity-hub/releases/download/v5.8.0/SHA256SUMS.txt"},
        ]
        name_m, url_m, sums_m = select_release_asset(assets, "5.8.0", sys_name="darwin", arch="arm64")
        self.assertEqual(name_m, "Antigravity-Hub-v5.8.0-macos-arm64.dmg")
        self.assertIn("macos-arm64.dmg", url_m)
        self.assertIn("SHA256SUMS.txt", sums_m)

        name_l, url_l, sums_l = select_release_asset(assets, "5.8.0", sys_name="linux", arch="x86_64")
        self.assertEqual(name_l, "install.sh")
        self.assertIn("install.sh", url_l)
        self.assertIn("SHA256SUMS.txt", sums_l)

    def test_sha256sums_parsing_and_verification(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            fp = os.path.join(tmpdir, "sample.dmg")
            with open(fp, "wb") as f:
                f.write(b"antigravity-hub-binary")
            digest = compute_file_sha256(fp)
            sums = parse_sha256sums(f"{digest}  dist/sample.dmg\n")
            self.assertEqual(sums.get("sample.dmg"), digest)

    def test_check_for_updates_and_auto_update_trigger(self):
        fake_release = {
            "tag_name": "v5.9.0",
            "html_url": "https://github.com/dunova/antigravity-hub/releases/tag/v5.9.0",
            "published_at": "2026-12-11T00:00:00Z",
            "body": "Release notes",
            "assets": [
                {
                    "name": "Antigravity-Hub-v5.9.0-macos-arm64.dmg",
                    "browser_download_url": "https://github.com/dunova/antigravity-hub/releases/download/v5.9.0/Antigravity-Hub-v5.9.0-macos-arm64.dmg",
                }
            ],
        }
        fake_resp = MagicMock()
        fake_resp.__enter__.return_value = fake_resp
        fake_resp.read.return_value = json.dumps(fake_release).encode("utf-8")

        mgr = HubUpdateManager("5.7.6")
        with patch("urllib.request.urlopen", return_value=fake_resp), \
             patch("core.updater._detect_host_platform", return_value=("darwin", "arm64")), \
             patch("core.updater.detect_macos_app_bundle", return_value="/Applications/Antigravity Hub.app"):
            info = mgr.check_for_updates(force=True)
            self.assertTrue(info["ok"])
            self.assertTrue(info["update_available"])
            self.assertEqual(info["latest_version"], "5.9.0")
            self.assertTrue(info["can_self_update"])

            with patch.object(mgr, "apply_update_async", return_value=(True, "started", info)) as mock_apply:
                # Notify only -> does NOT auto-apply
                mgr.maybe_auto_check_and_update(lambda: {"update_notify_enabled": True, "auto_update_enabled": False})
                mock_apply.assert_not_called()

                # Auto-update enabled -> triggers apply_update_async once
                mgr.maybe_auto_check_and_update(lambda: {"update_notify_enabled": True, "auto_update_enabled": True})
                mock_apply.assert_called_once()


class TestUpdateSettingsAndUIContract(unittest.TestCase):
    def test_settings_defaults_and_ui_elements(self):
        import hub.server as srv
        with tempfile.TemporaryDirectory() as tmpdir:
            with patch.object(srv, "HUB_SETTINGS_PATH", os.path.join(tmpdir, "hub_settings.json")):
                cfg = srv.get_hub_settings()
                self.assertTrue(cfg["update_notify_enabled"])
                self.assertFalse(cfg["auto_update_enabled"])
                self.assertEqual(cfg["dismissed_update_version"], "")

                saved = srv.save_hub_settings({"update_notify_enabled": True, "auto_update_enabled": True})
                self.assertTrue(saved["update_notify_enabled"])
                self.assertTrue(saved["auto_update_enabled"])

        server_src = (ROOT / "hub" / "server.py").read_text(encoding="utf-8")
        js_src = (ROOT / "hub" / "dashboard.js").read_text(encoding="utf-8")
        css_src = (ROOT / "hub" / "dashboard.css").read_text(encoding="utf-8")
        install_sh_src = (ROOT / "scripts" / "install.sh").read_text(encoding="utf-8")
        bin_install_src = (ROOT / "bin" / "install").read_text(encoding="utf-8")
        main_qml_src = (ROOT / "src" / "Main.qml").read_text(encoding="utf-8")
        settings_qml_src = (ROOT / "src" / "SettingsDialog.qml").read_text(encoding="utf-8")
        backend_h_src = (ROOT / "src" / "backend.h").read_text(encoding="utf-8")
        for marker in ("/api/update/status", "/api/update/check", "/api/update/apply", "/api/update/dismiss", "id=\"update-banner\"", "id=\"cfg-update-notify\"", "id=\"cfg-auto-update\""):
            self.assertIn(marker, server_src)
        for marker in ("checkHubUpdate", "applyHubUpdate", "dismissUpdateBanner", "update_notify_enabled", "auto_update_enabled"):
            self.assertIn(marker, js_src)
        self.assertIn(".update-banner", css_src)
        self.assertIn("systemctl --user restart antigravity-hub.service", install_sh_src)
        self.assertNotIn("systemctl --user enable --now antigravity-hub.service", install_sh_src)
        self.assertIn("systemctl --user restart antigravity-hub.service", bin_install_src)
        self.assertNotIn("time.sleep(25)", server_src)
        self.assertIn("objectName: \"updateBanner\"", main_qml_src)
        self.assertIn("objectName: \"updateNotifySwitch\"", settings_qml_src)
        self.assertIn("objectName: \"autoUpdateSwitch\"", settings_qml_src)
        self.assertIn("checkForUpdates", backend_h_src)

    def test_error_retry_ttl_not_locked_for_6h(self):
        mgr = HubUpdateManager("5.9.0")
        with patch("urllib.request.urlopen", side_effect=OSError("DNS temporarily unavailable")):
            r1 = mgr.check_for_updates(force=False)
        self.assertFalse(r1["ok"])
        # Simulate 130 seconds elapsed -> must retry even though age < CHECK_TTL_SEC (6h)
        mgr._last_check_result["checked_at"] -= 130
        fake_resp = MagicMock()
        fake_resp.__enter__.return_value = fake_resp
        fake_resp.read.return_value = json.dumps({"tag_name": "v5.9.1", "assets": []}).encode("utf-8")
        with patch("urllib.request.urlopen", return_value=fake_resp):
            r2 = mgr.check_for_updates(force=False)
        self.assertTrue(r2["ok"])
        self.assertTrue(r2["update_available"])
        self.assertEqual(r2["latest_version"], "5.9.1")


if __name__ == "__main__":
    unittest.main()
