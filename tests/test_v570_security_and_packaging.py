import http.client
import json
import os
import pathlib
import socket
import tempfile
import threading
import time
import unittest
import urllib.parse
from http.server import ThreadingHTTPServer
from unittest.mock import MagicMock, patch

from core import ls_discovery, switch_hardening
from hub import server


ROOT = pathlib.Path(__file__).resolve().parent.parent


class _LiveTestServer:
    """Context manager running HubHTTPRequestHandler on an ephemeral loopback port."""

    def __init__(self):
        self.httpd = ThreadingHTTPServer(("127.0.0.1", 0), server.HubHTTPRequestHandler)
        self.port = self.httpd.server_address[1]
        self.thread = threading.Thread(target=self.httpd.serve_forever, daemon=True)

    def __enter__(self):
        self.thread.start()
        return self

    def __exit__(self, exc_type, exc, tb):
        self.httpd.shutdown()
        self.httpd.server_close()
        self.thread.join(timeout=3)

    def request(self, method: str, path: str, headers=None, body: bytes = b""):
        conn = http.client.HTTPConnection("127.0.0.1", self.port, timeout=5)
        req_headers = dict(headers or {})
        if "Host" not in req_headers and "host" not in {k.lower() for k in req_headers}:
            req_headers["Host"] = f"127.0.0.1:{self.port}"
        if body and "Content-Length" not in req_headers:
            req_headers["Content-Length"] = str(len(body))
        conn.putrequest(method, path, skip_host=True)
        for k, v in req_headers.items():
            conn.putheader(k, v)
        conn.endheaders()
        if body:
            conn.send(body)
        resp = conn.getresponse()
        raw = resp.read()
        hdrs = dict(resp.getheaders())
        status = resp.status
        conn.close()
        return status, hdrs, raw


class V570SecurityTests(unittest.TestCase):
    def setUp(self):
        server.OAUTH_STATES.clear()

    def tearDown(self):
        server.OAUTH_STATES.clear()

    def test_log_path_is_inside_hub_data_dir_not_tmp(self):
        self.assertNotEqual(server.SERVER_LOG_PATH, "/tmp/antigravity_hub_server.log")
        self.assertTrue(server.SERVER_LOG_PATH.endswith(os.path.join("logs", "server.log")))
        self.assertTrue(server.SERVER_LOG_PATH.startswith(server.BASE_DATA_DIR))

    def test_version_and_canonical_tags_use_version(self):
        self.assertIn(f"v{server.__version__}", server.__canonical_version_tag__)
        self.assertIn(f"v{server.__version__}", server.__canonical_doctrine__)

    def test_oauth_start_uses_high_entropy_state_and_callback_prevents_xss_csrf_replay_ttl(self):
        with _LiveTestServer() as srv:
            # 1. Invalid / missing state rejected with 400 + CSP + nosniff
            st, hdrs, body = srv.request("GET", "/oauth-callback?error=%3Cscript%3Ealert(1)%3C/script%3E&state=forged")
            self.assertEqual(st, 400)
            self.assertIn("default-src 'none'", hdrs.get("Content-Security-Policy", ""))
            self.assertIn("style-src 'unsafe-inline'", hdrs.get("Content-Security-Policy", ""))
            self.assertEqual(hdrs.get("X-Content-Type-Options"), "nosniff")
            self.assertNotIn(b"<script>", body.lower())

            # 2. Start OAuth produces >= 32-byte urlsafe token
            with patch.object(server, "launch_browser_for_auth", return_value=True):
                st2, _, body2 = srv.request(
                    "POST",
                    "/api/oauth/start",
                    headers={
                        "Content-Type": "application/json",
                        "Origin": f"http://127.0.0.1:{srv.port}",
                        "Sec-Fetch-Site": "same-origin",
                    },
                    body=json.dumps({"open_browser": False}).encode("utf-8"),
                )
            self.assertEqual(st2, 200)
            start_data = json.loads(body2.decode("utf-8"))
            state_tok = start_data["state"]
            self.assertGreaterEqual(len(state_tok), 40)
            self.assertIn(state_tok, server.OAUTH_STATES)
            self.assertEqual(server.OAUTH_STATES[state_tok]["status"], "pending")

            # 3. Callback with XSS payload in ?error= escapes HTML and sets CSP
            xss_payload = "<script>alert('xss')</script><img src=x onerror=alert(1)>"
            cb_path = f"/oauth-callback?state={state_tok}&error={urllib.parse.quote(xss_payload)}"
            st3, hdrs3, body3 = srv.request(
                "GET",
                cb_path,
                headers={"Sec-Fetch-Site": "cross-site"},
            )
            self.assertEqual(st3, 200)
            html_out = body3.decode("utf-8")
            self.assertIn("default-src 'none'", hdrs3.get("Content-Security-Policy", ""))
            self.assertEqual(hdrs3.get("X-Content-Type-Options"), "nosniff")
            self.assertNotIn("<script>", html_out.lower())
            self.assertIn("&lt;script&gt;", html_out)

            # 4. Replay of same state is rejected (single-use)
            st4, _, _ = srv.request("GET", f"/oauth-callback?state={state_tok}&code=abc")
            self.assertEqual(st4, 400)

            # 5. Expired pending state (>10 min TTL) is rejected
            expired_state = "expired_state_token_example_1234567890abcdef"
            server.OAUTH_STATES[expired_state] = {
                "status": "pending",
                "created_at": time.time() - (server.OAUTH_STATE_TTL_SECONDS + 15),
                "redirect_uri": f"http://127.0.0.1:{srv.port}/oauth-callback",
                "email": "",
                "message": "",
            }
            st5, _, _ = srv.request("GET", f"/oauth-callback?state={expired_state}&code=abc")
            self.assertEqual(st5, 400)

    def test_api_status_redacts_all_sensitive_tokens_and_api_health_works(self):
        fake_accounts = {
            "active_email": "alice@example.com",
            "session_token": "top_level_session_secret",
            "accounts": {
                "alice@example.com": {
                    "email": "alice@example.com",
                    "name": "Alice",
                    "tier": "PRO",
                    "refresh_token": "synth_refresh_secret_alpha",
                    "access_token": "synth_access_secret_alpha",
                    "id_token": "synth_id_secret_alpha",
                    "oauth_token": "synth_oauth_secret_alpha",
                    "cookies": "SID=synth_cookie_secret",
                    "auth_data": {"nested": "synth_auth_blob"},
                    "token": {
                        "access_token": "nested_access_secret",
                        "refresh_token": "nested_refresh_secret",
                    },
                    "gemini": {"quota_5h": 0.9, "quota_weekly": 0.85},
                }
            },
        }
        with _LiveTestServer() as srv, patch.object(server.ENGINE, "load_accounts", return_value=fake_accounts):
            st, _, raw = srv.request("GET", "/api/status")
            self.assertEqual(st, 200)
            payload = json.loads(raw.decode("utf-8"))
            serialized = json.dumps(payload)
            for forbidden_key in (
                "refresh_token",
                "access_token",
                "id_token",
                "oauth_token",
                "session_token",
                "cookies",
                "auth_data",
            ):
                self.assertNotIn(f'"{forbidden_key}"', serialized)
            self.assertNotIn("synth_refresh_secret", serialized)
            self.assertNotIn("synth_access_secret", serialized)
            self.assertNotIn("nested_access_secret", serialized)
            self.assertNotIn('"token"', serialized)
            self.assertEqual(payload["active_email"], "alice@example.com")
            self.assertEqual(payload["account_count"], 1)
            self.assertEqual(payload["version"], server.__version__)
            self.assertIn("alice@example.com", payload["accounts"])
            self.assertEqual(payload["accounts"]["alice@example.com"]["tier"], "PRO")

            st_h, _, raw_h = srv.request("GET", "/api/health")
            self.assertEqual(st_h, 200)
            health = json.loads(raw_h.decode("utf-8"))
            self.assertEqual(
                health,
                {"ok": True, "version": server.__version__, "account_count": 1},
            )

    def test_icon_svg_route_and_export_post_only(self):
        with _LiveTestServer() as srv:
            st_svg, hdrs_svg, body_svg = srv.request("GET", "/icon.svg")
            self.assertEqual(st_svg, 200)
            self.assertIn("image/svg+xml", hdrs_svg.get("Content-Type", ""))
            self.assertIn(b"<svg", body_svg)

            st_get_exp, hdrs_get_exp, body_get_exp = srv.request("GET", "/api/export")
            self.assertEqual(st_get_exp, 405)
            self.assertEqual(hdrs_get_exp.get("Allow"), "POST")
            self.assertFalse(json.loads(body_get_exp.decode("utf-8"))["ok"])

            with patch("hub.importer.export_accounts_backup", return_value={"accounts": {}, "count": 0}):
                st_post_exp, hdrs_post_exp, body_post_exp = srv.request(
                    "POST",
                    "/api/export",
                    headers={
                        "Origin": f"http://127.0.0.1:{srv.port}",
                        "Sec-Fetch-Site": "same-origin",
                    },
                    body=b"",
                )
            self.assertEqual(st_post_exp, 200)
            self.assertIn("attachment;", hdrs_post_exp.get("Content-Disposition", ""))
            self.assertEqual(json.loads(body_post_exp.decode("utf-8"))["count"], 0)

    def test_host_origin_sec_fetch_site_and_payload_size_guards(self):
        with _LiveTestServer() as srv:
            # IPv6-safe Host allowlist: 127.0.0.1, localhost, [::1] with matching port pass
            for good_host in (f"127.0.0.1:{srv.port}", f"localhost:{srv.port}", f"[::1]:{srv.port}"):
                st, _, _ = srv.request("GET", "/api/health", headers={"Host": good_host})
                self.assertEqual(st, 200, f"Expected 200 for allowed host {good_host}")

            # Malicious / wrong-port / authority-confused Host rejected with 403
            for bad_host in (
                f"evil.example:{srv.port}",
                "127.0.0.1:9999",
                "127.0.0.1",
                f"127.0.0.1:{srv.port}@evil.example",
                "[::2]:18088",
            ):
                st, _, _ = srv.request("GET", "/api/health", headers={"Host": bad_host})
                self.assertEqual(st, 403, f"Expected 403 for bad host {bad_host}")

            # Sec-Fetch-Site cross-site and same-site blocked on POST
            for bad_sfs in ("cross-site", "same-site"):
                st, _, _ = srv.request(
                    "POST",
                    "/api/toggle-rotation",
                    headers={"Sec-Fetch-Site": bad_sfs, "Origin": f"http://127.0.0.1:{srv.port}"},
                    body=b"{}",
                )
                self.assertEqual(st, 403, f"Expected 403 for Sec-Fetch-Site: {bad_sfs}")

            # Malicious Origin blocked on POST
            for bad_origin in (
                "null",
                "https://evil.example",
                f"https://127.0.0.1:{srv.port}",
                "http://localhost:3000",
                "http://127.0.0.1:9999",
            ):
                st, _, _ = srv.request(
                    "POST",
                    "/api/toggle-rotation",
                    headers={"Origin": bad_origin},
                    body=b"{}",
                )
                self.assertEqual(st, 403, f"Expected 403 for Origin: {bad_origin}")

            # Allowed IPv6 Origin + same-origin passes
            with patch.object(server, "set_auto_rotation_config", return_value={"mode": "gemini", "enabled": True}):
                st_ok, _, _ = srv.request(
                    "POST",
                    "/api/toggle-rotation",
                    headers={
                        "Host": f"[::1]:{srv.port}",
                        "Origin": f"http://[::1]:{srv.port}",
                        "Sec-Fetch-Site": "same-origin",
                        "Content-Type": "application/json",
                    },
                    body=json.dumps({"mode": "gemini"}).encode("utf-8"),
                )
            self.assertEqual(st_ok, 200)

            # Native client without Origin / Sec-Fetch-Site passes
            with patch.object(server, "set_auto_rotation_config", return_value={"mode": "gemini", "enabled": True}):
                st_native, _, _ = srv.request(
                    "POST",
                    "/api/toggle-rotation",
                    headers={"Content-Type": "application/json"},
                    body=json.dumps({"mode": "gemini"}).encode("utf-8"),
                )
            self.assertEqual(st_native, 200)

            # Hard 2 MB Content-Length cap returns 413 without reading oversized body
            raw_req = (
                f"POST /api/import HTTP/1.1\r\n"
                f"Host: 127.0.0.1:{srv.port}\r\n"
                f"Origin: http://127.0.0.1:{srv.port}\r\n"
                f"Sec-Fetch-Site: same-origin\r\n"
                f"Content-Length: {server.MAX_POST_BODY_BYTES + 1}\r\n"
                f"Connection: close\r\n\r\n"
            ).encode("ascii")
            with socket.create_connection(("127.0.0.1", srv.port), timeout=5) as sock:
                sock.sendall(raw_req)
                raw_resp = sock.recv(4096).decode("utf-8", errors="ignore")
            self.assertIn("413", raw_resp.splitlines()[0])

    def test_region_unlock_google_allowlist(self):
        with _LiveTestServer() as srv:
            # Allowed Google URLs
            for ok_url in (
                "https://policies.google.com/country-association-form",
                "https://accounts.google.com/AccountChooser?Email=test%40example.com",
                "https://myaccount.google.com/personal-info",
                "https://support.google.com/accounts/answer/12345",
                "https://cloud.google.com/docs",
            ):
                with patch.object(server, "launch_browser_for_auth", return_value=True) as mock_launch:
                    st, _, raw = srv.request(
                        "POST",
                        "/api/region_unlock",
                        headers={
                            "Content-Type": "application/json",
                            "Origin": f"http://127.0.0.1:{srv.port}",
                            "Sec-Fetch-Site": "same-origin",
                        },
                        body=json.dumps({"email": "u@example.com", "url": ok_url}).encode("utf-8"),
                    )
                self.assertEqual(st, 200, f"Expected 200 for allowed URL {ok_url}")
                mock_launch.assert_called_once()
                self.assertEqual(json.loads(raw.decode("utf-8"))["url"], ok_url)

            # Forbidden URLs (substring bypasses, non-https, non-Google)
            for bad_url in (
                "http://policies.google.com/country-association-form",
                "https://evil.example/policies.google.com",
                "https://policies.google.com.evil.example/",
                "https://notgoogle.com/",
                "https://accounts.google.com@evil.example/",
                "file:///etc/passwd",
                "javascript:alert(1)",
            ):
                with patch.object(server, "launch_browser_for_auth", return_value=True) as mock_launch:
                    st, _, _ = srv.request(
                        "POST",
                        "/api/region_unlock",
                        headers={
                            "Content-Type": "application/json",
                            "Origin": f"http://127.0.0.1:{srv.port}",
                            "Sec-Fetch-Site": "same-origin",
                        },
                        body=json.dumps({"email": "u@example.com", "url": bad_url}).encode("utf-8"),
                    )
                self.assertEqual(st, 400, f"Expected 400 for blocked URL {bad_url}")
                mock_launch.assert_not_called()


class V570LsDiscoveryTests(unittest.TestCase):
    def test_is_ssh_orphan_linux_proc_filtering(self):
        proc_map = {
            "/proc/1001/cmdline": b"/opt/antigravity/language_server\x00--workspace_id\x00desktop-main\x00",
            "/proc/1002/cmdline": b"/home/user/.antigravity-hub-server/bin/language_server\x00--port\x001234\x00",
            "/proc/1003/cmdline": b"/usr/bin/language_server\x00--workspace_id\x00agy-hub-ssh\x00",
            "/proc/1004/cmdline": b"/usr/bin/language_server\x00--workspace_id=agy-hub-ssh\x00",
        }

        def fake_open(path, mode="r", *args, **kwargs):
            if path in proc_map:
                m = MagicMock()
                m.__enter__.return_value.read.return_value = proc_map[path]
                return m
            raise FileNotFoundError(path)

        with patch("sys.platform", "linux"), patch("builtins.open", side_effect=fake_open):
            self.assertFalse(ls_discovery.is_ssh_orphan_ls_pid(1001))
            self.assertTrue(ls_discovery.is_ssh_orphan_ls_pid(1002))
            self.assertTrue(ls_discovery.is_ssh_orphan_ls_pid(1003))
            self.assertTrue(ls_discovery.is_ssh_orphan_ls_pid(1004))

    def test_is_ssh_orphan_macos_ps_filtering(self):
        ps_outputs = {
            "2001": "/Applications/Antigravity.app/Contents/MacOS/language_server --workspace_id desktop",
            "2002": "/Users/demo/.antigravity-hub-server/language_server --http_port 4444",
            "2003": "/usr/local/bin/language_server --workspace_id agy-hub-ssh",
        }

        def fake_run(cmd, **kwargs):
            pid = cmd[2]
            res = MagicMock()
            res.returncode = 0
            res.stdout = ps_outputs.get(pid, "")
            return res

        with patch("sys.platform", "darwin"), patch("subprocess.run", side_effect=fake_run):
            self.assertFalse(ls_discovery.is_ssh_orphan_ls_pid(2001))
            self.assertTrue(ls_discovery.is_ssh_orphan_ls_pid(2002))
            self.assertTrue(ls_discovery.is_ssh_orphan_ls_pid(2003))

    def test_find_live_daemon_entries_prefers_hub_over_ls_and_skips_orphans(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            now = time.time()
            files = {
                "hub_older.json": ({"pid": 3001, "httpPort": 41001, "csrfToken": "c1"}, now - 100),
                "hub_newer.json": ({"pid": 3002, "httpPort": 41002, "csrfToken": "c2"}, now - 50),
                "ls_newest.json": ({"pid": 3003, "httpPort": 41003, "csrfToken": "c3"}, now),
                "hub_ssh_orphan.json": ({"pid": 3004, "httpPort": 41004, "csrfToken": "c4"}, now + 10),
                "hub_dead.json": ({"pid": 3005, "httpPort": 41005, "csrfToken": "c5"}, now + 20),
            }
            for fname, (payload, mtime) in files.items():
                p = os.path.join(tmpdir, fname)
                with open(p, "w", encoding="utf-8") as fh:
                    json.dump(payload, fh)
                os.utime(p, (mtime, mtime))

            def fake_kill(pid, sig):
                if pid == 3005:
                    raise ProcessLookupError("dead")

            def fake_orphan(pid):
                return int(pid) == 3004

            with patch("os.kill", side_effect=fake_kill), \
                 patch.object(ls_discovery, "is_ssh_orphan_ls_pid", side_effect=fake_orphan):
                entries = ls_discovery.find_live_daemon_entries(tmpdir)

            pids = [e["pid"] for e in entries]
            self.assertEqual(pids, [3002, 3001, 3003])

    def test_probe_language_server_pids_excludes_ssh_orphans(self):
        fake_res = MagicMock()
        fake_res.stdout = "4001\n4002\n4003\n"
        with patch("subprocess.run", return_value=fake_res), \
             patch.object(ls_discovery, "is_ssh_orphan_ls_pid", side_effect=lambda p: int(p) == 4002):
            pids = switch_hardening.probe_language_server_pids()
        self.assertEqual(pids, {"4001", "4003"})


class V570FrontendSsrAndUxTests(unittest.TestCase):
    def test_get_hub_settings_has_language_system_default(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            missing_settings = os.path.join(tmpdir, "hub_settings.json")
            with patch.object(server, "HUB_SETTINGS_PATH", missing_settings):
                cfg = server.get_hub_settings()
        self.assertEqual(cfg.get("language"), "system")

    def test_ssr_language_zero_flash_en_and_zh_and_theme_icons(self):
        empty_accounts = {"active_email": "", "accounts": {}}
        with patch.object(server.ENGINE, "load_accounts", return_value=empty_accounts), \
             patch.object(server, "get_hub_settings", return_value={"language": "system"}):
            with patch.dict(os.environ, {"LANG": "en_US.UTF-8"}, clear=False):
                html_en = server.render_dashboard_html(accept_language="en-US,en;q=0.9")
                html_zh_hdr = server.render_dashboard_html(accept_language="zh-CN,zh;q=0.9,en;q=0.5")

        self.assertIn('<html lang="en"', html_en)
        self.assertIn('>+ Add</button>', html_en)
        self.assertIn('id="onboarding-empty-row"', html_en)
        self.assertIn("Sync Active Account", html_en)
        self.assertIn("doSyncActiveAccount(this)", html_en)
        self.assertIn("openImportModal()", html_en)
        self.assertNotIn('id="filter-empty-row"', html_en)

        # SVG icon link comes before PNG fallbacks
        svg_pos = html_en.find('rel="icon" type="image/svg+xml" href="/icon.svg?v=')
        png_pos = html_en.find('rel="icon" type="image/png"')
        self.assertGreater(svg_pos, 0)
        self.assertGreater(png_pos, svg_pos)

        # Three theme SVGs and zero parenthetical (Auto / Dark / Light)
        self.assertIn("icon-theme-light", html_en)
        self.assertIn("icon-theme-dark", html_en)
        self.assertIn("icon-theme-auto", html_en)
        self.assertNotIn("(Auto / Dark / Light)", html_en)

        # Accept-Language: zh-CN overrides LANG=en_US.UTF-8
        self.assertIn('<html lang="zh-CN"', html_zh_hdr)
        self.assertIn('>+ 添加</button>', html_zh_hdr)
        self.assertIn("吸纳当前活跃账号", html_zh_hdr)

        # Saved non-system language overrides Accept-Language
        with patch.object(server.ENGINE, "load_accounts", return_value=empty_accounts), \
             patch.object(server, "get_hub_settings", return_value={"language": "en"}):
            html_saved_en = server.render_dashboard_html(accept_language="zh-CN,zh;q=0.9")
        self.assertIn('<html lang="en"', html_saved_en)
        self.assertIn('>+ Add</button>', html_saved_en)

    def test_onboarding_empty_row_vs_filter_empty_row_separation(self):
        non_empty = {
            "active_email": "pro@example.com",
            "accounts": {
                "pro@example.com": {
                    "email": "pro@example.com",
                    "tier": "PRO",
                    "has_5h": True,
                    "gemini": {"quota_5h": 0.9, "quota_weekly": 0.9},
                    "claude": {"quota_5h": 0.9, "quota_weekly": 0.9},
                }
            },
        }
        with patch.object(server.ENGINE, "load_accounts", return_value=non_empty):
            rows_html = server.render_table_rows(include_oob=False, lang="en")
        self.assertNotIn('id="onboarding-empty-row"', rows_html)
        self.assertIn('id="filter-empty-row"', rows_html)
        self.assertIn('id="filter-empty-row" class="empty-state-row filter-empty-row" hidden', rows_html)

    def test_dashboard_js_and_css_v570_contracts(self):
        js_txt = (ROOT / "hub" / "dashboard.js").read_text(encoding="utf-8")
        css_txt = (ROOT / "hub" / "dashboard.css").read_text(encoding="utf-8")

        self.assertNotIn("window.location.href = '/api/export'", js_txt)
        self.assertIn("fetch('/api/export', { method: 'POST' })", js_txt)
        self.assertIn("document.documentElement.getAttribute('lang')", js_txt)
        self.assertIn("onboarding-empty-row", js_txt)
        self.assertIn("filter-empty-row", js_txt)
        self.assertIn("trs.length > 0 || incomingOnboarding", js_txt)

        self.assertTrue(css_txt.startswith("/* Antigravity Hub 544px Precision Stylesheet */"))
        self.assertIn('html[data-theme-pref="light"] #btn-theme-toggle .icon-theme-light', css_txt)
        self.assertIn('html[data-theme-pref="dark"] #btn-theme-toggle .icon-theme-dark', css_txt)
        self.assertIn('html[data-theme-pref="auto"] #btn-theme-toggle .icon-theme-auto', css_txt)
        self.assertIn("#onboarding-empty-row", css_txt)
        self.assertIn(".onboarding-empty-card", css_txt)


if __name__ == "__main__":
    unittest.main()
