"""v5.9.3 tests: custom zero-blue dropdowns, macOS WKWebView file picker, and universal import compatibility."""

import json
import os
import shutil
import subprocess
import tempfile
import threading
import unittest
import urllib.request
from pathlib import Path
from unittest.mock import patch

from hub import importer, server

ROOT = Path(__file__).resolve().parent.parent


class TestV593MacOSFilePickerAndCustomUI(unittest.TestCase):
    def test_swift_implements_wk_open_panel_delegate_and_typechecks(self):
        swift_path = ROOT / "deploy" / "macos" / "AntigravityHub.swift"
        src = swift_path.read_text(encoding="utf-8")
        self.assertIn("runOpenPanelWith parameters: WKOpenPanelParameters", src)
        self.assertIn("NSOpenPanel()", src)
        self.assertIn("panel.allowsMultipleSelection = parameters.allowsMultipleSelection", src)
        self.assertIn("panel.canChooseDirectories = parameters.allowsDirectories", src)
        self.assertIn("panel.showsHiddenFiles = true", src)
        self.assertIn("completionHandler(panel.urls)", src)
        self.assertIn("completionHandler(nil)", src)

        if shutil.which("swiftc"):
            res = subprocess.run(
                ["swiftc", "-typecheck", str(swift_path)],
                capture_output=True,
                text=True,
                timeout=30,
            )
            self.assertEqual(res.returncode, 0, f"swiftc -typecheck failed:\n{res.stderr}")

    def test_custom_select_and_import_ui_contracts(self):
        css = (ROOT / "hub" / "dashboard.css").read_text(encoding="utf-8")
        js = (ROOT / "hub" / "dashboard.js").read_text(encoding="utf-8")
        srv = (ROOT / "hub" / "server.py").read_text(encoding="utf-8")

        for token in (
            ".ag-select-wrap",
            ".ag-select-native",
            ".ag-select-trigger",
            ".ag-select-menu",
            ".ag-select-opt",
            ".import-dropzone",
            ".import-file-chips",
            ".import-preview-box",
            ".import-probe-card",
        ):
            self.assertIn(token, css, f"Missing CSS rule: {token}")

        for fn in (
            "initAllCustomSelects",
            "syncCustomSelect",
            "syncAllCustomSelects",
            "openCustomSelectMenu",
            "closeCustomSelectMenu",
            "ag-select-portal",
            "triggerImportFilePicker",
            "ingestImportFiles",
            "runImportPreview",
            "clearImportInputs",
            "cancelGoogleOAuth",
            "probeIdeImportSources",
        ):
            self.assertIn(fn, js, f"Missing JS symbol: {fn}")

        for elem in (
            'id="import-dropzone"',
            'id="import-file-chips"',
            'id="import-preview-box"',
            'id="import-probe-email"',
            'id="btn-cancel-oauth"',
            'multiple accept=',
        ):
            self.assertIn(elem, srv, f"Missing SSR element: {elem}")

        if shutil.which("node"):
            res = subprocess.run(
                ["node", "--check", str(ROOT / "hub" / "dashboard.js")],
                capture_output=True,
                text=True,
                timeout=15,
            )
            self.assertEqual(res.returncode, 0, f"dashboard.js syntax check failed:\n{res.stderr}")


class TestV593UniversalImportCompatibility(unittest.TestCase):
    def test_hub_backup_and_ultra_free_lossless_roundtrip(self):
        backup = {
            "version": "v5.9.3",
            "active_email": "ultra_one@example.com",
            "accounts": {
                "ultra_one@example.com": {
                    "email": "ultra_one@example.com",
                    "tier": "PAID_PRO",
                    "is_ultra": True,
                    "paid_tier_id": "g1-ultra-tier",
                    "paid_tier_name": "Google AI Ultra",
                    "tier_display": "20x ULTRA",
                    "refresh_token": "1//0gUltraRefreshToken123456",
                    "proxy_url": "http://127.0.0.1:7890",
                    "gemini": {"quota_5h": 0.9, "quota_weekly": 0.85, "reset_time_5h": "2026-12-14T00:00:00Z"},
                    "claude": {"quota_5h": 0.8, "quota_weekly": 0.75, "reset_time_5h": "2026-12-14T00:00:00Z"},
                },
                "free_one@example.com": {
                    "email": "free_one@example.com",
                    "tier": "FREE",
                    "has_5h": False,
                    "refresh_token": "1//0gFreeRefreshToken123456",
                    "gemini": {"quota_5h": None, "quota_weekly": 0.7},
                    "claude": {"quota_5h": None, "quota_weekly": 0.0},
                },
            },
        }
        res = importer.parse_accounts_data_detailed(json.dumps(backup))
        self.assertEqual(res["detected_format"], "hub_backup")
        self.assertEqual(res["valid_count"], 2)
        u = res["accounts"]["ultra_one@example.com"]
        self.assertTrue(u.get("is_ultra"))
        self.assertEqual(u.get("paid_tier_id"), "g1-ultra-tier")
        self.assertEqual(u.get("tier_display"), "20x ULTRA")
        self.assertEqual(u.get("proxy_url"), "http://127.0.0.1:7890")
        f = res["accounts"]["free_one@example.com"]
        self.assertEqual(f["tier"], "FREE")
        self.assertFalse(f["has_5h"])
        self.assertIsNone(f["gemini"]["quota_5h"])

    def test_accounts_as_list_wrapper_and_antigravity_tools_format(self):
        tools_list = {
            "version": 2,
            "accounts": [
                {
                    "id": "uuid-1",
                    "email": "tools_a@example.com",
                    "token": {
                        "access_token": "ya29.tools_access_token_123",
                        "refresh_token": "1//0gToolsRefreshTokenA123",
                        "expiry_timestamp": 1800000000,
                    },
                    "quota": {
                        "models": [
                            {"name": "gemini-4-pro", "percentage": 82, "reset_time": "2026-12-14T02:00:00Z"},
                            {"name": "claude-opus-5-5", "percentage": 64, "reset_time": "2026-12-14T03:00:00Z"},
                        ]
                    },
                },
                {
                    "accountEmail": "camel_b@example.com",
                    "oauth": {
                        "refreshToken": "1//0gCamelRefreshTokenB456",
                        "expiresAt": 1800000000000,
                    },
                    "isUltra": True,
                },
            ],
        }
        res = importer.parse_accounts_data_detailed(json.dumps(tools_list))
        self.assertEqual(res["detected_format"], "antigravity_tools_list")
        self.assertEqual(res["valid_count"], 2)
        a = res["accounts"]["tools_a@example.com"]
        self.assertAlmostEqual(a["gemini"]["quota_5h"], 0.82, places=2)
        self.assertAlmostEqual(a["claude"]["quota_5h"], 0.64, places=2)
        b = res["accounts"]["camel_b@example.com"]
        self.assertTrue(b.get("is_ultra"))
        self.assertEqual(b["expiry_timestamp"], 1800000000)

    def test_utf8_bom_utf16_jsonc_comments_and_trailing_commas(self):
        jsonc_with_bom = (
            "\ufeff"
            "{\n"
            "  // exported by user\n"
            "  \"user_bom@example.com\": {\n"
            "    /* nested credential */\n"
            "    \"refresh_token\": \"1//0gBomRefreshToken123456\",\n"
            "    \"tier\": \"PRO\",\n"
            "  },\n"
            "}\n"
        )
        res = importer.parse_accounts_data_detailed(jsonc_with_bom)
        self.assertEqual(res["valid_count"], 1)
        self.assertIn("user_bom@example.com", res["accounts"])

        utf16_bytes = json.dumps({"email": "utf16@example.com", "refresh_token": "1//0gUtf16RefreshToken99"}).encode("utf-16")
        res16 = importer.parse_accounts_data_detailed(utf16_bytes)
        self.assertEqual(res16["valid_count"], 1)
        self.assertIn("utf16@example.com", res16["accounts"])

    def test_email_to_token_string_map(self):
        payload = json.dumps({
            "map_a@example.com": "1//0gDirectTokenMapA123456",
            "map_b@example.com": "ya29.DirectAccessTokenMapB123456",
        })
        res = importer.parse_accounts_data_detailed(payload)
        self.assertEqual(res["detected_format"], "email_map")
        self.assertEqual(res["valid_count"], 2)
        self.assertEqual(res["accounts"]["map_a@example.com"]["refresh_token"], "1//0gDirectTokenMapA123456")
        self.assertEqual(res["accounts"]["map_b@example.com"]["access_token"], "ya29.DirectAccessTokenMapB123456")

    def test_jsonl_and_concatenated_json_stream(self):
        stream = (
            '{"email": "j1@example.com", "refresh_token": "1//0gJsonlTokenOne12345"}\n'
            '{"email": "j2@example.com", "token": {"refresh_token": "1//0gJsonlTokenTwo67890"}}\n'
        )
        res = importer.parse_accounts_data_detailed(stream)
        self.assertEqual(res["detected_format"], "jsonl")
        self.assertEqual(res["valid_count"], 2)
        self.assertIn("j1@example.com", res["accounts"])
        self.assertIn("j2@example.com", res["accounts"])

    def test_csv_tsv_and_txt_lines(self):
        csv_text = (
            "email,refresh_token,tier,proxy_url\n"
            "csv_a@example.com,1//0gCsvTokenA123456789,20x_ultra,http://127.0.0.1:7890\n"
            "csv_b@example.com,1//0gCsvTokenB987654321,FREE,\n"
        )
        res_csv = importer.parse_accounts_data_detailed(csv_text)
        self.assertEqual(res_csv["detected_format"], "csv_table")
        self.assertEqual(res_csv["valid_count"], 2)
        self.assertTrue(res_csv["accounts"]["csv_a@example.com"].get("is_ultra"))
        self.assertEqual(res_csv["accounts"]["csv_b@example.com"]["tier"], "FREE")

        txt_lines = (
            "# comment line\n"
            "line_colon@example.com:1//0gColonToken123456\n"
            "line_pipe@example.com|1//0gPipeToken123456|PRO\n"
            "line_dash@example.com----1//0gDashToken123456\n"
            "email=line_kv@example.com refresh_token=1//0gKvToken123456 tier=FREE\n"
            "invalid_broken_line_without_token\n"
        )
        res_txt = importer.parse_accounts_data_detailed(txt_lines)
        self.assertEqual(res_txt["detected_format"], "txt_lines")
        self.assertEqual(res_txt["valid_count"], 4)
        self.assertEqual(res_txt["skipped_count"], 1)
        self.assertTrue(res_txt["warnings"])

    def test_multi_file_mixed_formats_dedup_and_binary_rejection(self):
        files = [
            {
                "name": "single_tools.json",
                "content": json.dumps({
                    "email": "dup@example.com",
                    "token": {"access_token": "ya29.only_access_token_12345"},
                }),
            },
            {
                "name": "batch.csv",
                "content": "email,refresh_token\ndup@example.com,1//0gBetterRefreshToken999\nextra@example.com,1//0gExtraToken888\n",
            },
            {
                "name": "notes.txt",
                "content": "txt_user@example.com:1//0gTxtToken777\n",
            },
        ]
        res = importer.parse_accounts_data_detailed("", files=files)
        self.assertEqual(res["detected_format"], "multi_file")
        self.assertEqual(res["valid_count"], 3)
        self.assertEqual(res["duplicate_count"], 1)
        self.assertEqual(res["accounts"]["dup@example.com"]["refresh_token"], "1//0gBetterRefreshToken999")

        bin_res = importer.parse_accounts_data_detailed(b"\x89PNG\r\n\x1a\n\x00\x00\x00\rIHDR")
        self.assertEqual(bin_res["valid_count"], 0)
        self.assertTrue(bin_res["errors"])


class TestV593ImportHttpEndpointsE2E(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(prefix="hub_v593_import_")
        self.data_dir = os.path.join(self.tmp.name, "data")
        os.makedirs(self.data_dir, exist_ok=True)
        self.accounts_path = os.path.join(self.data_dir, "accounts_hub.json")
        with open(self.accounts_path, "w", encoding="utf-8") as f:
            json.dump(
                {
                    "active_email": "existing@example.com",
                    "accounts": {
                        "existing@example.com": {
                            "email": "existing@example.com",
                            "tier": "PRO",
                            "has_5h": True,
                            "refresh_token": "1//0gOldExistingToken",
                            "gemini": {"quota_5h": 0.9, "quota_weekly": 0.9},
                            "claude": {"quota_5h": 0.9, "quota_weekly": 0.9},
                        }
                    },
                },
                f,
            )

        self.patches = [
            patch.object(server, "ACCOUNTS_HUB_FILE", self.accounts_path),
            patch.object(server.ENGINE, "refresh_all_quotas", lambda *a, **kw: None),
            patch.object(server, "_notify_fleet_account_state_changed", lambda *a, **kw: None),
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

    def _request_json(self, path: str, payload=None):
        data = json.dumps(payload).encode("utf-8") if payload is not None else None
        headers = {"Content-Type": "application/json"} if payload is not None else {}
        req = urllib.request.Request(
            f"http://127.0.0.1:{self.port}{path}",
            data=data,
            headers=headers,
            method="POST" if payload is not None else "GET",
        )
        with urllib.request.urlopen(req, timeout=5) as resp:
            return resp.status, json.loads(resp.read().decode("utf-8"))

    def test_probe_preview_and_multifile_import_end_to_end(self):
        st, probe = self._request_json("/api/import/probe")
        self.assertEqual(st, 200)
        self.assertTrue(probe["ok"])
        self.assertIn("ide_active_email", probe)

        payload = {
            "json_data": "pasted_new@example.com:1//0gPastedToken123456\n",
            "files": [
                {
                    "name": "mixed.csv",
                    "content": "email,refresh_token,tier\nexisting@example.com,1//0gUpdatedExistingToken,PRO\nnew_ultra@example.com,1//0gUltraToken123456,20x_ultra\n",
                }
            ],
        }
        # 1. Dry-run preview must NOT write to disk
        st_pv, pv = self._request_json("/api/import/preview", payload)
        self.assertEqual(st_pv, 200)
        self.assertTrue(pv["ok"])
        self.assertEqual(pv["valid_count"], 3)
        self.assertEqual(pv["add_count"], 2)
        self.assertEqual(pv["update_count"], 1)

        with open(self.accounts_path, "r", encoding="utf-8") as f:
            before_disk = json.load(f)
        self.assertEqual(len(before_disk["accounts"]), 1)

        # 2. Real import merges files + pasted text and preserves ULTRA metadata
        st_imp, imp = self._request_json("/api/import", payload)
        self.assertEqual(st_imp, 200)
        self.assertEqual(imp["status"], "ok")
        self.assertEqual(imp["added"], 2)
        self.assertEqual(imp["updated"], 1)

        with open(self.accounts_path, "r", encoding="utf-8") as f:
            after_disk = json.load(f)
        self.assertEqual(len(after_disk["accounts"]), 3)
        self.assertEqual(after_disk["accounts"]["existing@example.com"]["refresh_token"], "1//0gUpdatedExistingToken")
        self.assertTrue(after_disk["accounts"]["new_ultra@example.com"].get("is_ultra"))
        self.assertIn("pasted_new@example.com", after_disk["accounts"])


if __name__ == "__main__":
    unittest.main()
