#!/usr/bin/env python3
"""v5.7.7 regression tests: ego lite macOS browser launch must NOT pass --user-data-dir
(which triggers onboarding wizard and drops the verification URL on --restart),
while Chrome keeps isolated --user-data-dir with --no-first-run."""

import sys
import unittest
from pathlib import Path
from unittest.mock import MagicMock, patch

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

import hub.server as server


class TestUnblockBrowserLaunchMacOS(unittest.TestCase):
    def test_ego_lite_opens_directly_without_isolated_user_data_dir(self):
        fake_proc = MagicMock()
        fake_proc.returncode = 0
        fake_proc.wait.return_value = 0

        with patch.object(server.sys, "platform", "darwin"), \
             patch.object(
                 server,
                 "get_installed_browser_candidates",
                 return_value=[{"name": "ego lite", "path": "/Applications/ego lite.app"}],
             ), \
             patch.object(server.subprocess, "Popen", return_value=fake_proc) as mock_popen:
            ok = server.launch_browser_for_auth(
                "https://accounts.google.com/AccountChooser?Email=test%40gmail.com",
                isolated=True,
                profile_name="acc_deadbeef1234",
            )
            self.assertTrue(ok)
            mock_popen.assert_called_once()
            cmd = mock_popen.call_args[0][0]
            self.assertEqual(cmd[:3], ["open", "-a", "ego lite"])
            self.assertIn("https://accounts.google.com/AccountChooser?Email=test%40gmail.com", cmd)
            self.assertFalse(any("--user-data-dir" in a for a in cmd), f"ego lite must not use --user-data-dir: {cmd}")

    def test_google_chrome_uses_isolated_profile_with_no_first_run(self):
        fake_proc = MagicMock()
        fake_proc.returncode = 0
        fake_proc.wait.return_value = 0

        with patch.object(server.sys, "platform", "darwin"), \
             patch.object(
                 server,
                 "get_installed_browser_candidates",
                 return_value=[{"name": "Google Chrome", "path": "/Applications/Google Chrome.app"}],
             ), \
             patch.object(server.subprocess, "Popen", return_value=fake_proc) as mock_popen:
            ok = server.launch_browser_for_auth(
                "https://accounts.google.com/AccountChooser?Email=test%40gmail.com",
                isolated=True,
                profile_name="acc_deadbeef1234",
            )
            self.assertTrue(ok)
            mock_popen.assert_called_once()
            cmd = mock_popen.call_args[0][0]
            self.assertEqual(cmd[:4], ["open", "-na", "Google Chrome", "--args"])
            self.assertTrue(any(a.startswith("--user-data-dir=") for a in cmd))
            self.assertIn("--no-first-run", cmd)
            self.assertIn("--no-default-browser-check", cmd)


if __name__ == "__main__":
    unittest.main()
