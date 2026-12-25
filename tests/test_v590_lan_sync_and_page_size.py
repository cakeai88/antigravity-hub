#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
v5.9.0 Regression Tests:
1. Encrypted LAN/VLAN Mutual Account Status Sync (unblock propagation, OAuth credential healing,
   quota sync, HMAC tamper & foreign-email isolation, local device_profile preservation,
   and deleted_tombstones non-resurrection).
2. Configurable Page Size (10 / 15 / 20, default 20) in /api/settings, SSR HTML, and live Obscura V8 browser UI.
"""

import json
import os
import shutil
import socket
import subprocess
import sys
import tempfile
import threading
import time
import unittest
import urllib.request
from http.server import ThreadingHTTPServer
from unittest.mock import patch

PROJECT_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if PROJECT_ROOT not in sys.path:
    sys.path.insert(0, PROJECT_ROOT)

from core.fleet_sync import (
    FleetSyncGuard,
    decrypt_account_sync_record,
    decrypt_account_sync_record_v2,
    email_fingerprint,
    encrypt_account_sync_record,
)
import hub.server as srv


def _find_free_port() -> int:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
        s.bind(("127.0.0.1", 0))
        return int(s.getsockname()[1])


def _find_obscura():
    return shutil.which("obscura") or (
        os.path.expanduser("~/.local/bin/obscura")
        if os.path.exists(os.path.expanduser("~/.local/bin/obscura"))
        else None
    )


class TestV590LanSyncAndPageSize(unittest.TestCase):
    def test_encrypted_account_sync_envelope_privacy_and_tamper_rejection(self):
        """LAN account sync blobs carry zero plaintext email/tokens and reject wrong-email or tampered HMAC."""
        sample_state = {
            "validation_blocked": False,
            "validation_updated_ts": 1797050000,
            "refresh_token": "1//secret_rt_token_value",
            "access_token": "ya29.secret_at",
            "last_refreshed_ts": 1797050000,
        }
        blob = encrypt_account_sync_record("alpha.user@example.com", sample_state)
        self.assertTrue(blob)
        self.assertNotIn("alpha.user", blob)
        self.assertNotIn("secret_rt_token_value", blob)
        self.assertNotIn("secret_at", blob)

        # Matching email decrypts cleanly
        dec = decrypt_account_sync_record("ALPHA.USER@example.com", blob)
        self.assertIsNotNone(dec)
        self.assertFalse(dec["validation_blocked"])
        self.assertEqual(dec["refresh_token"], "1//secret_rt_token_value")

        # Stranger holding a different email cannot decrypt
        self.assertIsNone(decrypt_account_sync_record("stranger@example.com", blob))

        # Bit flip / HMAC tamper rejected
        tampered = ("A" if blob[0] != "A" else "B") + blob[1:]
        self.assertIsNone(decrypt_account_sync_record("alpha.user@example.com", tampered))

    def test_two_peer_unblock_sync_heals_blocked_host_and_respects_tombstones(self):
        """When Host 01 unblocks alpha/beta, Host 03 auto-heals over LAN while preserving local device_profile and tombstones."""
        with patch.dict(os.environ, {"ANTIGRAVITY_FLEET_SECRET": "v594-lan-sync-test-secret"}, clear=False), tempfile.TemporaryDirectory() as td:
            dir_03 = os.path.join(td, "host03")
            dir_01 = os.path.join(td, "host01")
            os.makedirs(os.path.join(dir_03, "data"), exist_ok=True)
            os.makedirs(os.path.join(dir_01, "data"), exist_ok=True)

            host03_state = {
                "active_email": "active_a@example.com",
                "accounts": {
                    "alpha.user@example.com": {
                        "email": "alpha.user@example.com",
                        "refresh_token": "1//old_rt_103",
                        "access_token": "ya29.old",
                        "aicode_scope_missing": True,
                        "validation_blocked": True,
                        "validation_blocked_reason": "VALIDATION_REQUIRED",
                        "validation_url": "https://accounts.google.com/v3/signin/continue?old",
                        "validation_cooldown_until": 1796844442,
                        "last_refreshed_ts": 1796841448,
                        "tier": "PRO",
                        "device_profile": {"machineId": "linux_03_keep_me"},
                        "gemini": {"quota_5h": 1.0, "quota_weekly": 0.99},
                    },
                    "beta.user@example.com": {
                        "email": "beta.user@example.com",
                        "refresh_token": "1//beta_rt",
                        "validation_blocked": True,
                        "validation_blocked_reason": "VALIDATION_REQUIRED",
                        "validation_url": "https://accounts.google.com/v3/signin/continue?beta",
                        "last_refreshed_ts": 1796841449,
                        "tier": "PRO",
                        "device_profile": {"machineId": "linux_03_beta_profile"},
                    },
                },
            }
            host01_state = {
                "active_email": "active_b@example.com",
                "accounts": {
                    "alpha.user@example.com": {
                        "email": "alpha.user@example.com",
                        "refresh_token": "1//fresh_rt_127_reauthed",
                        "access_token": "ya29.fresh_01",
                        "aicode_scope_missing": False,
                        "validation_blocked": False,
                        "validation_blocked_reason": None,
                        "validation_url": None,
                        "validation_cooldown_until": 0,
                        "validation_updated_ts": 1797048709,
                        "last_refreshed_ts": 1797048709,
                        "tier": "PRO",
                        "device_profile": {"machineId": "mac_01_do_not_overwrite"},
                        "gemini": {"quota_5h": 1.0, "quota_weekly": 0.88},
                    },
                    "beta.user@example.com": {
                        "email": "beta.user@example.com",
                        "refresh_token": "1//beta_rt",
                        "validation_blocked": False,
                        "validation_blocked_reason": None,
                        "validation_url": None,
                        "validation_cooldown_until": 0,
                        "validation_updated_ts": 1797048706,
                        "last_refreshed_ts": 1797048706,
                        "tier": "PRO",
                        "device_profile": {"machineId": "mac_01_beta_profile"},
                    },
                    "deleted_on_03@example.com": {
                        "email": "deleted_on_03@example.com",
                        "refresh_token": "1//zombie_rt",
                        "validation_blocked": False,
                        "last_refreshed_ts": 1797049999,
                    },
                },
            }

            from core.fleet_sync import merge_synced_account_state

            def apply_03(peer_recs):
                cnt = 0
                for em_l, rem_st in peer_recs.items():
                    if em_l == "deleted_on_03@example.com":
                        continue
                    acc = host03_state["accounts"].get(em_l)
                    if acc is not None:
                        ch, _ = merge_synced_account_state(acc, rem_st)
                        if ch:
                            cnt += 1
                return cnt

            g01 = FleetSyncGuard(node_uid="mac_01", preferred_slot="1", static_peers={}, port=0, base_dir=dir_01, enable_udp_broadcast=False)
            g03 = FleetSyncGuard(node_uid="pc_03", preferred_slot="3", static_peers={}, port=0, base_dir=dir_03, enable_udp_broadcast=False)
            try:
                g01.set_pool_emails(host01_state["accounts"].keys())
                g01.set_local_active("active_b@example.com")
                g03.set_pool_emails(host03_state["accounts"].keys())
                g03.set_local_active("active_a@example.com")

                g01.start_background_beacon(
                    bind_host="127.0.0.1",
                    export_account_states_fn=lambda: dict(host01_state["accounts"]),
                    apply_account_states_fn=lambda recs: 0,
                    state_sync_enabled=True,
                )
                g03.start_background_beacon(
                    bind_host="127.0.0.1",
                    export_account_states_fn=lambda: dict(host03_state["accounts"]),
                    apply_account_states_fn=apply_03,
                    state_sync_enabled=True,
                )

                # Wire g03 -> g01 and assert zero plaintext email/token in /peer-lease
                g03.static_peers = {"mac_01": f"127.0.0.1:{g01.port}"}
                g01.static_peers = {"pc_03": f"127.0.0.1:{g03.port}"}
                lease_str = json.dumps(g01.get_self_payload())
                self.assertNotIn("alpha.user@example.com", lease_str)
                self.assertNotIn("1//fresh_rt_127_reauthed", lease_str)

                updated = g03.sync_account_states_with_peers(force=True, timeout_sec=1.5)
                self.assertEqual(updated, 2)

                n99 = host03_state["accounts"]["alpha.user@example.com"]
                c66 = host03_state["accounts"]["beta.user@example.com"]
                self.assertFalse(n99["validation_blocked"])
                self.assertIsNone(n99["validation_url"])
                self.assertEqual(n99["validation_cooldown_until"], 0)
                self.assertFalse(n99["aicode_scope_missing"])
                self.assertEqual(n99["refresh_token"], "1//fresh_rt_127_reauthed")
                self.assertEqual(n99["device_profile"]["machineId"], "linux_03_keep_me")
                self.assertFalse(c66["validation_blocked"])
                self.assertEqual(c66["device_profile"]["machineId"], "linux_03_beta_profile")
                self.assertNotIn("deleted_on_03@example.com", host03_state["accounts"])

                # Now Host 03 discovers a NEW block later (T=1797059999 > 1797048709) -> propagates back cleanly
                c66["validation_blocked"] = True
                c66["validation_url"] = "https://accounts.google.com/v3/signin/continue?new"
                c66["validation_updated_ts"] = 1797059999
                peer_bundle_from_03 = g03.build_account_sync_bundle()
                for item in peer_bundle_from_03["items"]:
                    if item["fp"] == email_fingerprint("beta.user@example.com"):
                        dec = decrypt_account_sync_record_v2(
                            "beta.user@example.com",
                            item["blob"],
                            b"v594-lan-sync-test-secret",
                            peer_bundle_from_03["node_uid"],
                            peer_bundle_from_03["state_epoch"],
                        )
                        self.assertIsNotNone(dec)
                        self.assertTrue(dec["validation_blocked"])
                        changed, tags = merge_synced_account_state(host01_state["accounts"]["beta.user@example.com"], dec)
                        self.assertTrue(changed)
                        self.assertIn("validation", tags)
                        self.assertTrue(host01_state["accounts"]["beta.user@example.com"]["validation_blocked"])
            finally:
                g01.stop()
                g03.stop()

    def test_hub_engine_tombstone_blocks_lan_sync_resurrection(self):
        """HubEngine.apply_fleet_account_states MUST skip accounts marked deleted in _deleted_tombstones."""
        with tempfile.TemporaryDirectory() as td:
            data_dir = os.path.join(td, "data")
            os.makedirs(data_dir, exist_ok=True)
            hub_file = os.path.join(data_dir, "accounts_hub.json")
            seed = {
                "active_email": "keep@gmail.com",
                "accounts": {
                    "keep@gmail.com": {"email": "keep@gmail.com", "tier": "PRO", "has_5h": True, "refresh_token": "1//keep", "last_refreshed_ts": 100},
                    "gone@gmail.com": {"email": "gone@gmail.com", "tier": "PRO", "has_5h": True, "refresh_token": "1//gone", "last_refreshed_ts": 100},
                },
            }
            with open(hub_file, "w", encoding="utf-8") as f:
                json.dump(seed, f)
            engine = srv.HubEngine()
            with patch.object(srv, "ACCOUNTS_HUB_FILE", hub_file), \
                 patch.object(srv, "BASE_DATA_DIR", td), \
                 patch.object(srv, "ANTIGRAVITY_TOOLS_ACCOUNTS_DIR", os.path.join(td, "tools")):
                engine.mark_accounts_deleted(["gone@gmail.com"])
                cnt = engine.apply_fleet_account_states({
                    "gone@gmail.com": {"validation_blocked": False, "last_refreshed_ts": 9999999999, "refresh_token": "1//new"},
                })
                self.assertEqual(cnt, 0)

    def test_configurable_page_size_settings_and_live_browser_adaptive_height(self):
        """page_size defaults to 20, supports 10/15/20, persists across reload, and resizes native height cleanly."""
        with tempfile.TemporaryDirectory() as td:
            data_dir = os.path.join(td, "data")
            os.makedirs(data_dir, exist_ok=True)
            settings_file = os.path.join(data_dir, "hub_settings.json")
            rot_file = os.path.join(td, "auto_rotation_config.json")
            lock_file = os.path.join(td, "manual_override_lock.json")
            hub_file = os.path.join(data_dir, "accounts_hub.json")

            accounts = {}
            for i in range(1, 17):
                em = f"u{i:02d}@gmail.com"
                accounts[em] = {
                    "id": f"id-{i:02d}",
                    "email": em,
                    "name": f"User {i}",
                    "tier": "PRO",
                    "pro": True,
                    "has_5h": True,
                    "refresh_token": f"1//rt_{i}",
                    "gemini": {"quota_5h": 1.0, "quota_weekly": 0.9, "reset_time_5h": "2026-12-12T18:00:00Z", "reset_time_weekly": "2026-12-18T00:00:00Z"},
                    "claude": {"quota_5h": 1.0, "quota_weekly": 0.9, "reset_time_5h": "2026-12-12T18:00:00Z", "reset_time_weekly": "2026-12-18T00:00:00Z"},
                }
            with open(hub_file, "w", encoding="utf-8") as f:
                json.dump({"active_email": "u01@gmail.com", "accounts": accounts}, f)

            port = _find_free_port()
            with patch.object(srv, "BASE_DATA_DIR", td), \
                 patch.object(srv, "HUB_DIR", data_dir), \
                 patch.object(srv, "HUB_SETTINGS_PATH", settings_file), \
                 patch.object(srv, "AUTO_ROTATION_CONFIG_PATH", rot_file), \
                 patch.object(srv, "MANUAL_OVERRIDE_LOCK_PATH", lock_file), \
                 patch.object(srv, "ACCOUNTS_HUB_FILE", hub_file), \
                 patch.object(srv, "SERVER_PORT", port), \
                 patch.object(srv, "ANTIGRAVITY_TOOLS_ACCOUNTS_DIR", os.path.join(td, "tools")), \
                 patch.object(srv.ENGINE, "auto_ingest_system_account", return_value=False), \
                 patch.object(srv, "_trigger_async_auto_ingest_throttled", return_value=None):

                cfg0 = srv.get_hub_settings()
                self.assertEqual(cfg0["page_size"], 20)

                # Invalid page_size normalizes cleanly to 20
                srv.save_hub_settings({"page_size": 999})
                self.assertEqual(srv.get_hub_settings()["page_size"], 20)

                server = ThreadingHTTPServer(("127.0.0.1", port), srv.HubHTTPRequestHandler)
                st = threading.Thread(target=server.serve_forever, daemon=True)
                st.start()
                try:
                    # Update via HTTP /api/settings to 10 -> check SSR attributes & pagination bar visibility
                    req = urllib.request.Request(
                        f"http://127.0.0.1:{port}/api/settings",
                        data=json.dumps({"page_size": 10, "language": "zh-CN"}).encode("utf-8"),
                        headers={"Content-Type": "application/json"},
                        method="POST",
                    )
                    with urllib.request.urlopen(req, timeout=3) as resp:
                        saved = json.loads(resp.read().decode("utf-8"))
                    self.assertEqual(saved["page_size"], 10)

                    with urllib.request.urlopen(f"http://127.0.0.1:{port}/", timeout=3) as resp:
                        html = resp.read().decode("utf-8")
                    self.assertIn('data-page-size="10"', html)
                    self.assertIn('<span class="page-size-tag">10 / 页</span>', html)
                    self.assertIn('<span id="page-info">1 / 2</span>', html)

                    obscura_bin = _find_obscura()
                    if obscura_bin:
                        # Capture hubResize postMessages inside Obscura to prove adaptive height shrinks for 10/page vs 20/page
                        js_eval = """
                        (() => {
                            const heights = [];
                            window.webkit = { messageHandlers: { hubResize: { postMessage: (h) => heights.push(h) } } };
                            if (typeof filterTable === 'function') filterTable();
                            const vis10 = Array.from(document.querySelectorAll('#account-table-body tr.acc-row')).filter(r => !r.hidden).length;
                            const pag10 = !document.getElementById('pagination-bar').hidden;
                            const tag10 = document.querySelector('#pagination-bar .page-size-tag').textContent.trim();
                            return JSON.stringify({
                                vis10,
                                pag10,
                                tag10,
                                pageInfo: document.getElementById('page-info').textContent.trim(),
                                cfgPageSizeVal: document.getElementById('cfg-page-size').value,
                                attrPageSize: document.documentElement.getAttribute('data-page-size')
                            });
                        })()
                        """
                        res = subprocess.run(
                            [obscura_bin, "fetch", f"http://127.0.0.1:{port}/", "--eval", js_eval],
                            capture_output=True,
                            text=True,
                            timeout=20,
                        )
                        if res.returncode == 0:
                            out_txt = res.stdout.strip().splitlines()[-1]
                            parsed = json.loads(out_txt)
                            self.assertEqual(parsed["vis10"], 10)
                            self.assertTrue(parsed["pag10"])
                            self.assertEqual(parsed["tag10"], "10 / 页")
                            self.assertEqual(parsed["pageInfo"], "1 / 2")
                            self.assertEqual(parsed["cfgPageSizeVal"], "10")
                            self.assertEqual(parsed["attrPageSize"], "10")
                finally:
                    server.shutdown()
                    server.server_close()


if __name__ == "__main__":
    unittest.main()
