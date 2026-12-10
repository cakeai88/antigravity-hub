#!/usr/bin/env python3
"""v5.7.7/v5.7.8 regression tests: launch_browser_for_auth must prioritize the OS
default browser (open on macOS, xdg-open on Linux) with zero dependency on any
specific browser such as ego lite or Chrome, and fall back gracefully if needed."""

import sys
import unittest
from pathlib import Path
from unittest.mock import MagicMock, patch

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

import hub.server as server


class TestUnblockBrowserLaunchDefaultFirst(unittest.TestCase):
    def test_macos_uses_system_default_browser_first(self):
        fake_proc = MagicMock()
        fake_proc.returncode = 0
        fake_proc.wait.return_value = 0

        url = "https://accounts.google.com/AccountChooser?Email=test%40gmail.com"
        with patch.object(server.sys, "platform", "darwin"), \
             patch.object(server.subprocess, "Popen", return_value=fake_proc) as mock_popen:
            ok = server.launch_browser_for_auth(url, isolated=True, profile_name="acc_deadbeef1234")
            self.assertTrue(ok)
            mock_popen.assert_called_once()
            cmd = mock_popen.call_args[0][0]
            self.assertEqual(cmd, ["open", url])

    def test_macos_falls_back_to_installed_browser_if_default_open_fails(self):
        fail_proc = MagicMock()
        fail_proc.returncode = 1
        fail_proc.wait.return_value = 1

        ok_proc = MagicMock()
        ok_proc.returncode = 0
        ok_proc.wait.return_value = 0

        url = "https://accounts.google.com/AccountChooser?Email=test%40gmail.com"
        with patch.object(server.sys, "platform", "darwin"), \
             patch.object(
                 server,
                 "get_installed_browser_candidates",
                 return_value=[{"name": "Safari", "path": "/Applications/Safari.app"}],
             ), \
             patch.object(server.subprocess, "Popen", side_effect=[fail_proc, ok_proc]) as mock_popen:
            ok = server.launch_browser_for_auth(url, isolated=True, profile_name="acc_deadbeef1234")
            self.assertTrue(ok)
            self.assertEqual(mock_popen.call_count, 2)
            self.assertEqual(mock_popen.call_args_list[0][0][0], ["open", url])
            self.assertEqual(mock_popen.call_args_list[1][0][0], ["open", "-a", "Safari", url])

    def test_linux_uses_xdg_open_first(self):
        url = "https://accounts.google.com/AccountChooser?Email=test%40gmail.com"
        with patch.object(server.sys, "platform", "linux"), \
             patch("shutil.which", return_value="/usr/bin/xdg-open"), \
             patch.object(server.subprocess, "Popen") as mock_popen:
            ok = server.launch_browser_for_auth(url, isolated=True, profile_name="acc_deadbeef1234")
            self.assertTrue(ok)
            mock_popen.assert_called_once()
            cmd = mock_popen.call_args[0][0]
            self.assertEqual(cmd, ["xdg-open", url])


if __name__ == "__main__":
    unittest.main()
