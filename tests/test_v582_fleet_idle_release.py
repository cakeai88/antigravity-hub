#!/usr/bin/env python3
"""v5.8.2 regression tests: idle hosts without a running Antigravity IDE / language_server
must release their LAN fleet active account lease instead of holding stale badges."""

import sys
import unittest
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from core.fleet_sync import FleetSyncGuard
import hub.server as server


class TestFleetIdleLeaseRelease(unittest.TestCase):
    def test_empty_active_email_fn_clears_stale_active_fp(self):
        state = {"active": "active_user@example.com"}
        guard = FleetSyncGuard(
            node_uid="node-idle-test",
            preferred_slot="3",
            port=0,
            enable_udp_broadcast=False,
            state_file_path="",
        )
        guard._active_email_fn = lambda: state["active"]
        p1 = guard.get_self_payload()
        self.assertTrue(bool(p1["active_fp"]))

        # When IDE stops and active_email_fn returns "", active_fp must clear immediately
        state["active"] = ""
        p2 = guard.get_self_payload()
        self.assertEqual(p2["active_fp"], "")

    def test_fleet_live_active_email_returns_empty_when_ide_not_running(self):
        with patch.object(server, "_is_local_ide_running", return_value=False), \
             patch.object(server.ENGINE, "load_accounts", return_value={"active_email": "demo@example.com"}):
            self.assertEqual(server._fleet_live_active_email(), "")

        with patch.object(server, "_is_local_ide_running", return_value=True), \
             patch.object(server.ENGINE, "load_accounts", return_value={"active_email": "demo@example.com"}):
            self.assertEqual(server._fleet_live_active_email(), "demo@example.com")


if __name__ == "__main__":
    unittest.main()
