#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Antigravity Hub v5.6.0 Multi-Device LAN / Virtual-LAN Account Exclusion & Corner Badge Tests.
"""

import json
import os
import sys
import tempfile
import time
import unittest
from unittest.mock import patch

PROJECT_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if PROJECT_ROOT not in sys.path:
    sys.path.insert(0, PROJECT_ROOT)

from core.fleet_sync import (
    FleetSyncGuard,
    email_fingerprint,
    encrypt_account_sync_record,
    encrypt_account_sync_record_v2,
    is_allowed_lan_or_vlan_ip,
    normalize_slot,
)
from core.rotator import AntigravityQuotaRotator
import hub.server as srv


class TestFleetSyncGuard(unittest.TestCase):
    def test_strict_lan_and_vlan_only_gate_blocks_all_public_ips(self):
        """Strict LAN/VLAN-only gate: allows loopback, RFC-1918, Tailscale 100.64/10, ULA; blocks ALL public IPs."""
        for ok_ip in (
            "127.0.0.1",
            "::1",
            "10.10.0.2",
            "172.16.5.9",
            "192.168.1.50",
            "100.64.0.1",
            "100.127.255.254",
            "169.254.10.20",
            "fd12:3456:789a::1",
        ):
            self.assertTrue(is_allowed_lan_or_vlan_ip(ok_ip), f"Expected LAN/VLAN IP allowed: {ok_ip}")

        for pub_ip in ("8.8.8.8", "1.1.1.1", "142.250.190.46", "203.0.113.5", "2001:4860:4860::8888", "not-an-ip"):
            self.assertFalse(is_allowed_lan_or_vlan_ip(pub_ip), f"Public IP MUST be blocked: {pub_ip}")

        g = FleetSyncGuard(
            node_uid="node_a",
            preferred_slot="1",
            static_peers={"bad_pub": "8.8.8.8:18089", "ok_lan": "10.10.0.2:18089", "ok_ts": "100.88.1.2:18089"},
            port=0,
            enable_udp_broadcast=False,
        )
        # Outbound filter physically excludes public IPs
        targets = g._collect_http_targets()
        target_ips = {ip for ip, _ in targets}
        self.assertNotIn("8.8.8.8", target_ips)
        self.assertIn("10.10.0.2", target_ips)
        self.assertIn("100.88.1.2", target_ips)

        # Inbound filter physically rejects records claiming public sender IP
        now = time.time()
        accepted = g.ingest_peer_record(
            {"node_uid": "pub_node", "active_fp": email_fingerprint("u1@example.com"), "ts": now},
            sender_ip="8.8.8.8",
            now_ts=now,
        )
        self.assertFalse(accepted)

    def test_zero_plaintext_email_on_wire_and_stranger_pool_isolation(self):
        """Wire payloads carry ONLY SHA-256 fingerprints; strangers on shared Wi-Fi are silently dropped."""
        g = FleetSyncGuard(node_uid="alice_pc", preferred_slot="auto", static_peers={}, port=0, enable_udp_broadcast=False)
        g._enabled = True
        g.set_pool_emails(["alice1@example.com", "alice2@example.com"])
        g.set_local_active("alice1@example.com")

        payload_str = json.dumps(g.get_self_payload())
        self.assertNotIn("alice1@example.com", payload_str)
        self.assertNotIn("@example.com", payload_str)
        self.assertIn(email_fingerprint("alice1@example.com"), payload_str)

        now = time.time()
        # Stranger Bob on same Wi-Fi using bob@other.com -> ZERO overlap with Alice's pool -> ignored!
        g.ingest_peer_record(
            {"node_uid": "bob_laptop", "slot": "1", "active_fp": email_fingerprint("bob@other.com"), "ts": now},
            sender_ip="192.168.1.99",
            now_ts=now,
        )
        # Quiet single-machine rule: Bob does not count -> online_count stays 1, badges stay empty {}!
        self_b, badges = g.get_email_node_badges(refresh=False, now_ts=now)
        self.assertEqual(badges, {})
        self.assertEqual(g.get_peer_occupied_accounts(refresh=False), {})

        # Alice's own Mac using alice2@example.com -> matches Alice's pool -> BOTH badges 1 & 2 appear!
        g.ingest_peer_record(
            {"node_uid": "alice_mac", "slot": "auto", "active_fp": email_fingerprint("alice2@example.com"), "ts": now},
            sender_ip="192.168.1.50",
            now_ts=now,
        )
        self_b2, badges2 = g.get_email_node_badges(refresh=False, now_ts=now)
        self.assertEqual(len(badges2), 2)
        self.assertEqual(set(badges2.keys()), {"alice1@example.com", "alice2@example.com"})
        # Deterministic ordering by node_uid: alice_mac < alice_pc => alice_mac=1, alice_pc=2
        self.assertEqual(badges2["alice2@example.com"], ["1"])
        self.assertEqual(badges2["alice1@example.com"], ["2"])
        self.assertEqual(self_b2, "2")

    def test_three_node_star_relay_exclusion_and_quiet_single_machine_expiry(self):
        """Star-relay HTTP gossip across asymmetric firewalls, rotator mutual exclusion, and 90s offline cleanup."""
        pool = ["u1@example.com", "u2@example.com", "u3@example.com", "u4@example.com"]
        g1 = FleetSyncGuard(node_uid="n1", preferred_slot="1", static_peers={}, port=0, enable_udp_broadcast=False)
        g2 = FleetSyncGuard(node_uid="n2", preferred_slot="2", static_peers={}, port=0, enable_udp_broadcast=False)
        g3 = FleetSyncGuard(node_uid="n3", preferred_slot="3", static_peers={}, port=0, enable_udp_broadcast=False)
        try:
            for g, em in ((g1, "u1@example.com"), (g2, "u2@example.com"), (g3, "u3@example.com")):
                g.set_pool_emails(pool)
                g.set_local_active(em)
            g1.start_background_beacon(bind_host="127.0.0.1")
            g2.start_background_beacon(bind_host="127.0.0.1")
            g3._enabled = True

            # Simulate g1 <-> g2 isolated from each other; g3 relays between them via HTTP heartbeat
            g1.static_peers = {"n2": "127.0.0.1:1", "n3": "127.0.0.1:1"}
            g2.static_peers = {"n1": "127.0.0.1:1", "n3": "127.0.0.1:1"}
            g3.static_peers = {"n1": f"127.0.0.1:{g1.port}", "n2": f"127.0.0.1:{g2.port}"}

            self.assertEqual(g3.push_heartbeat_to_peers(timeout_sec=1.0), 2)
            self.assertEqual(g3.push_heartbeat_to_peers(timeout_sec=1.0), 2)

            self.assertEqual(g1.get_peer_occupied_accounts(refresh=False), {"u2@example.com": "2", "u3@example.com": "3"})
            self.assertEqual(g2.get_peer_occupied_accounts(refresh=False), {"u1@example.com": "1", "u3@example.com": "3"})
            self.assertEqual(g3.get_peer_occupied_accounts(refresh=False), {"u1@example.com": "1", "u2@example.com": "2"})

            # Rotator on g3 MUST skip u1 (100%, held by #1) and u2 (99%, held by #2) and pick u4 (80%)
            accounts = {
                "u3@example.com": {"email": "u3@example.com", "is_ultra": True, "tier": "PRO", "has_5h": True, "refresh_token": "r3", "gemini": {"quota_5h": 0.0, "quota_weekly": 0.5}},
                "u1@example.com": {"email": "u1@example.com", "is_ultra": True, "tier": "PRO", "has_5h": True, "refresh_token": "r1", "gemini": {"quota_5h": 1.0, "quota_weekly": 1.0}},
                "u2@example.com": {"email": "u2@example.com", "is_ultra": True, "tier": "PRO", "has_5h": True, "refresh_token": "r2", "gemini": {"quota_5h": 0.99, "quota_weekly": 0.99}},
                "u4@example.com": {"email": "u4@example.com", "is_ultra": True, "tier": "PRO", "has_5h": True, "refresh_token": "r4", "gemini": {"quota_5h": 0.80, "quota_weekly": 0.80}},
            }
            with tempfile.TemporaryDirectory() as td:
                rot = AntigravityQuotaRotator(data_dir=td)
                g3._started = True
                with patch("core.fleet_sync.get_fleet_sync_guard", return_value=g3):
                    picked = rot.pick_best_standby_account(accounts, "u3@example.com", rot_mode="ultra_only")
                    self.assertEqual(picked, "u4@example.com")
                    accounts["u4@example.com"]["gemini"]["quota_5h"] = 0.0
                    self.assertIsNone(rot.pick_best_standby_account(accounts, "u3@example.com", rot_mode="ultra_only"))

            # After >90s silence, peers expire and g3 reverts cleanly to quiet single-machine (zero badges!)
            future_ts = time.time() + 100.0
            _, badges_after = g3.get_email_node_badges(refresh=False, now_ts=future_ts)
            self.assertEqual(badges_after, {})
        finally:
            g1.stop()
            g2.stop()
            g3.stop()

    def test_four_node_badges_snapshot_and_web_ssr_and_default_off_settings(self):
        """Verify default-OFF settings, slot normalization, atomic state snapshot, and Web SSR badge rendering."""
        self.assertEqual(normalize_slot("01"), "1")
        self.assertEqual(normalize_slot("04"), "4")
        self.assertEqual(normalize_slot("auto"), "auto")
        self.assertEqual(normalize_slot("invalid"), "auto")

        with tempfile.TemporaryDirectory() as td:
            state_path = os.path.join(td, "data", "fleet_sync_state.json")
            g3 = FleetSyncGuard(
                node_uid="host_3",
                preferred_slot="3",
                static_peers={},
                port=0,
                state_file_path=state_path,
                enable_udp_broadcast=False,
            )
            g3._enabled = True
            g3._started = True
            pool = [f"acc{i}@example.com" for i in range(1, 5)]
            g3.set_pool_emails(pool)
            g3.set_local_active("acc3@example.com")

            # Single machine online -> state snapshot MUST have empty email_nodes & Web SSR renders ZERO badges
            mock_data = {
                "active_email": "acc3@example.com",
                "accounts": {
                    f"acc{i}@example.com": {
                        "email": f"acc{i}@example.com",
                        "tier": "PRO",
                        "has_5h": True,
                        "refresh_token": f"rt{i}",
                        "gemini": {"quota_5h": 1.0, "quota_weekly": 1.0},
                        "claude": {"quota_5h": 1.0, "quota_weekly": 1.0},
                    }
                    for i in range(1, 5)
                },
            }
            with patch.object(srv.ENGINE, "load_accounts", return_value=mock_data), \
                 patch("core.fleet_sync.get_fleet_sync_guard", return_value=g3):
                html_single = srv.render_table_rows(include_oob=False)
                self.assertNotIn("fleet-badge", html_single)

            # Bring peers #1, #2, #4 online -> ALL 4 corner badges appear in snapshot & Web SSR
            now = time.time()
            g3.ingest_peer_record({"node_uid": "h1", "slot": "1", "active_fp": email_fingerprint("acc1@example.com"), "ts": now}, sender_ip="10.10.0.11", now_ts=now)
            g3.ingest_peer_record({"node_uid": "h2", "slot": "2", "active_fp": email_fingerprint("acc2@example.com"), "ts": now}, sender_ip="10.10.0.12", now_ts=now)
            g3.ingest_peer_record({"node_uid": "h4", "slot": "4", "active_fp": email_fingerprint("acc4@example.com"), "ts": now}, sender_ip="10.10.0.14", now_ts=now)

            with open(state_path, "r", encoding="utf-8") as f:
                snap = json.load(f)
            self.assertEqual(snap["self_node"], "3")
            self.assertEqual(snap["email_nodes"], {
                "acc1@example.com": ["1"],
                "acc2@example.com": ["2"],
                "acc3@example.com": ["3"],
                "acc4@example.com": ["4"],
            })

            with patch.object(srv.ENGINE, "load_accounts", return_value=mock_data), \
                 patch("core.fleet_sync.get_fleet_sync_guard", return_value=g3):
                html_multi = srv.render_table_rows(include_oob=False)
                self.assertIn('class="fleet-badge" title="1 号机正在使用">1</span>', html_multi)
                self.assertIn('class="fleet-badge" title="2 号机正在使用">2</span>', html_multi)
                self.assertIn('class="fleet-badge is-self" title="3 号机 (本机)">3</span>', html_multi)
                self.assertIn('class="fleet-badge" title="4 号机正在使用">4</span>', html_multi)

            # Stopping guard clears snapshot cleanly
            g3.stop()
            with open(state_path, "r", encoding="utf-8") as f:
                snap_off = json.load(f)
            self.assertFalse(snap_off["enabled"])
            self.assertEqual(snap_off["email_nodes"], {})

    def test_v2_peer_latch_session_scoped_allows_v1_rollback_after_restart(self):
        """Session-scoped _verified_v2_peers allows lossless rollback to v1 after restart without deleting disk files."""
        secret = b"fleet-v2-rollback-test-secret"
        email = "u1@example.com"
        fp = email_fingerprint(email)
        now = int(time.time())

        with tempfile.TemporaryDirectory() as td, patch.dict(
            os.environ, {"ANTIGRAVITY_FLEET_SECRET": secret.decode("utf-8")}
        ):
            epoch_path = os.path.join(td, "data", "fleet_epoch.json")
            os.makedirs(os.path.dirname(epoch_path), exist_ok=True)
            # Seed a legacy _verified_v2_peers entry to verify cleanup on load/persist
            with open(epoch_path, "w", encoding="utf-8") as f:
                json.dump({"node_a": 2, "_verified_v2_peers": ["peer_b"]}, f)

            applied_1 = []
            g1 = FleetSyncGuard(
                node_uid="node_a",
                port=18089,
                base_dir=td,
                enable_udp_broadcast=False,
                require_v2=False,
            )
            g1._enabled = True
            g1.set_pool_emails([email])
            g1._apply_account_states_fn = lambda d: (applied_1.append(d), len(d))[1]

            # Ingest valid v2 bundle from peer_b
            v2_blob = encrypt_account_sync_record_v2(
                email, {"last_refreshed_ts": now, "tier": "PRO"}, secret, "peer_b", 1
            )
            v2_bundle = {
                "v": 2,
                "node_uid": "peer_b",
                "state_epoch": 1,
                "ts": now,
                "items": [{"fp": fp, "blob": v2_blob}],
            }
            self.assertEqual(g1.ingest_account_sync_bundle(v2_bundle, sender_ip="127.0.0.1"), 1)
            self.assertEqual(len(applied_1), 1)

            # Same-session downgrade to v1 from peer_b is still blocked
            v1_blob = "v1:" + encrypt_account_sync_record(email, {"last_refreshed_ts": now + 1, "tier": "PRO"})
            v1_bundle = {
                "v": 1,
                "node_uid": "peer_b",
                "state_epoch": 0,
                "ts": now + 1,
                "items": [{"fp": fp, "blob": v1_blob}],
            }
            self.assertEqual(g1.ingest_account_sync_bundle(v1_bundle, sender_ip="127.0.0.1"), 0)

            # fleet_epoch.json must NOT persist _verified_v2_peers
            with open(epoch_path, "r", encoding="utf-8") as f:
                epoch_data = json.load(f)
            self.assertNotIn("_verified_v2_peers", epoch_data)

            # Restart Node A with the same base_dir (no disk files deleted): v1 rollback from peer_b succeeds
            applied_2 = []
            g2 = FleetSyncGuard(
                node_uid="node_a",
                port=18089,
                base_dir=td,
                enable_udp_broadcast=False,
                require_v2=False,
            )
            g2._enabled = True
            g2.set_pool_emails([email])
            g2._apply_account_states_fn = lambda d: (applied_2.append(d), len(d))[1]
            self.assertEqual(g2.ingest_account_sync_bundle(v1_bundle, sender_ip="127.0.0.1"), 1)
            self.assertEqual(len(applied_2), 1)

            with open(epoch_path, "r", encoding="utf-8") as f:
                epoch_data_after = json.load(f)
            self.assertNotIn("_verified_v2_peers", epoch_data_after)

    def test_split_show_badges_and_anti_collision_defaults_and_shared_account(self):
        now = time.time()
        shared_email = "shared@example.com"
        standby_email = "standby@example.com"
        pool_emails = [shared_email, standby_email]
        pool_fps = [email_fingerprint(e) for e in pool_emails]

        with tempfile.TemporaryDirectory() as td:
            # (a) Default settings and legacy config migration
            orig_settings_path = srv.HUB_SETTINGS_PATH
            try:
                srv.HUB_SETTINGS_PATH = os.path.join(td, "hub_settings.json")
                cfg_default = srv.get_hub_settings()
                self.assertTrue(cfg_default["fleet_show_badges_enabled"])
                self.assertFalse(cfg_default["fleet_anti_collision_enabled"])
                self.assertFalse(cfg_default["fleet_sync_enabled"])

                # Legacy config with only fleet_sync_enabled: True migrates to badges=True, anti_collision=False
                with open(srv.HUB_SETTINGS_PATH, "w", encoding="utf-8") as f:
                    json.dump({"fleet_sync_enabled": True}, f)
                cfg_legacy = srv.get_hub_settings()
                self.assertTrue(cfg_legacy["fleet_show_badges_enabled"])
                self.assertFalse(cfg_legacy["fleet_anti_collision_enabled"])
                self.assertFalse(cfg_legacy["fleet_sync_enabled"])

                # save_hub_settings keeps fleet_sync_enabled in sync with fleet_anti_collision_enabled
                saved_cfg = srv.save_hub_settings(
                    {"fleet_anti_collision_enabled": True, "fleet_show_badges_enabled": False}
                )
                self.assertFalse(saved_cfg["fleet_show_badges_enabled"])
                self.assertTrue(saved_cfg["fleet_anti_collision_enabled"])
                self.assertTrue(saved_cfg["fleet_sync_enabled"])
            finally:
                srv.HUB_SETTINGS_PATH = orig_settings_path

            # Helper to build a guard with one matched online peer on shared_email
            state_path = os.path.join(td, "fleet_sync_state.json")
            guard = FleetSyncGuard(
                node_uid="node_b",
                preferred_slot="2",
                port=0,
                state_file_path=state_path,
                base_dir=td,
                enable_udp_broadcast=False,
                show_badges_enabled=True,
                anti_collision_enabled=False,
            )
            guard._enabled = True
            guard._started = True
            guard.set_pool_emails(pool_emails)
            guard.set_local_active(shared_email)
            guard._peers_cache["node_a"] = {
                "node_uid": "node_a",
                "slot": "1",
                "active_fp": email_fingerprint(shared_email),
                "claiming_fp": "",
                "claiming_ts": 0.0,
                "pool_fps": pool_fps,
                "ts": now,
                "seen_at": now,
            }

            # (b) Default mode: show_badges=True, anti_collision=False -> side-by-side badges, no collision blocking
            self_badge, email_nodes = guard.get_email_node_badges(refresh=False, now_ts=now)
            self.assertEqual(self_badge, "2")
            self.assertEqual(email_nodes.get(shared_email), ["1", "2"])
            self.assertEqual(guard.get_peer_occupied_accounts(refresh=False), {})
            self.assertIsNone(guard.has_higher_priority_claim_conflict(shared_email))

            guard.persist_fleet_state(now_ts=now)
            with open(state_path, "r", encoding="utf-8") as f:
                snap_b = json.load(f)
            self.assertTrue(snap_b["enabled"])
            self.assertTrue(snap_b["show_badges_enabled"])
            self.assertFalse(snap_b["anti_collision_enabled"])
            self.assertEqual(snap_b["email_nodes"].get(shared_email), ["1", "2"])

            accounts = {
                "current@example.com": {
                    "email": "current@example.com",
                    "is_ultra": True,
                    "tier": "PRO",
                    "has_5h": True,
                    "refresh_token": "r0",
                    "gemini": {"quota_5h": 0.05, "quota_weekly": 0.5},
                    "claude": {"quota_5h": 0.05, "quota_weekly": 0.5},
                },
                shared_email: {
                    "email": shared_email,
                    "is_ultra": True,
                    "tier": "PRO",
                    "has_5h": True,
                    "refresh_token": "r1",
                    "gemini": {"quota_5h": 1.0, "quota_weekly": 1.0},
                    "claude": {"quota_5h": 1.0, "quota_weekly": 1.0},
                },
                standby_email: {
                    "email": standby_email,
                    "is_ultra": True,
                    "tier": "PRO",
                    "has_5h": True,
                    "refresh_token": "r2",
                    "gemini": {"quota_5h": 0.5, "quota_weekly": 0.5},
                    "claude": {"quota_5h": 0.5, "quota_weekly": 0.5},
                },
            }
            rotator = AntigravityQuotaRotator(data_dir=td)
            with patch("core.fleet_sync.get_fleet_sync_guard", return_value=guard):
                picked_default = rotator.pick_best_standby_account(
                    accounts,
                    "current@example.com",
                    rot_mode="ultra_only",
                    depletion_thresh=0.1,
                    strategy="highest-quota",
                )
                self.assertEqual(picked_default, shared_email)

                # (c) Enable anti_collision=True -> peer-occupied shared_email is detected and skipped
                guard.set_anti_collision_enabled(True)
                self.assertEqual(guard.get_peer_occupied_accounts(refresh=False), {shared_email: "1"})
                self.assertEqual(guard.has_higher_priority_claim_conflict(shared_email), "1")
                picked_anti = rotator.pick_best_standby_account(
                    accounts,
                    "current@example.com",
                    rot_mode="ultra_only",
                    depletion_thresh=0.1,
                    strategy="highest-quota",
                )
                self.assertEqual(picked_anti, standby_email)

                # (d) Disable show_badges=False while anti_collision=True -> badges hidden, anti-collision active
                guard.set_show_badges_enabled(False)
                self.assertEqual(guard.get_email_node_badges(refresh=False, now_ts=now), ("", {}))
                self.assertEqual(guard.get_peer_occupied_accounts(refresh=False), {shared_email: "1"})
                with open(state_path, "r", encoding="utf-8") as f:
                    snap_d = json.load(f)
                self.assertFalse(snap_d["enabled"])
                self.assertFalse(snap_d["show_badges_enabled"])
                self.assertTrue(snap_d["anti_collision_enabled"])

                # (e) Both False -> sync_fleet_runtime_from_settings stops beacon and persists enabled=False
                srv.sync_fleet_runtime_from_settings(
                    {
                        "fleet_show_badges_enabled": False,
                        "fleet_anti_collision_enabled": False,
                        "fleet_node_slot": "2",
                        "fleet_state_sync_enabled": True,
                    }
                )
                self.assertFalse(guard.is_running)
                with open(state_path, "r", encoding="utf-8") as f:
                    snap_e = json.load(f)
                self.assertFalse(snap_e["enabled"])
                self.assertFalse(snap_e["show_badges_enabled"])
                self.assertFalse(snap_e["anti_collision_enabled"])


if __name__ == "__main__":
    unittest.main()
