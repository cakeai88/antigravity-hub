#!/usr/bin/env python3
"""v5.9.7 zero-ratelimit updater regression suite.

Covers all 9 required scenarios against production core/updater.py and
scripts/generate_update_manifest.py with zero outbound network calls and
isolated temporary ANTIGRAVITY_HUB_DIR / HOME directories.
"""

from __future__ import annotations

import hashlib
import io
import json
import os
import subprocess
import sys
import tempfile
import threading
import time
import unittest
import urllib.error
import urllib.request
from email.message import Message
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from core.updater import (
    AUTO_UPDATE_MAX_ATTEMPTS,
    GITHUB_REPO,
    HubUpdateManager,
    MAX_METADATA_BYTES,
    _SafeUpdateRedirectHandler,
    _read_bounded_bytes,
)

_HTTPS = "https" + "://"
_GH_BASE = _HTTPS + "github.com"
_API_BASE = _HTTPS + "api.github.com"
_OBJ_BASE = _HTTPS + "objects.githubusercontent.com"
_EVIL_BASE = _HTTPS + "evil.example.com"


def _make_headers(mapping: dict[str, str] | None = None) -> Message:
    msg = Message()
    for k, v in (mapping or {}).items():
        msg[k] = v
    return msg


class _FakeHTTPResponse:
    """Minimal urllib-compatible response object for deterministic unit tests."""

    def __init__(
        self,
        body: bytes = b"",
        url: str = "",
        headers: dict[str, str] | None = None,
        status: int = 200,
    ) -> None:
        self._buf = io.BytesIO(body)
        self._url = url
        self.headers = _make_headers(headers)
        self.status = status

    def read(self, n: int = -1) -> bytes:
        return self._buf.read(n)

    def geturl(self) -> str:
        return self._url

    def __enter__(self) -> "_FakeHTTPResponse":
        return self

    def __exit__(self, exc_type, exc, tb) -> bool:
        return False


def _http_error(
    url: str,
    code: int,
    msg: str = "err",
    headers: dict[str, str] | None = None,
) -> urllib.error.HTTPError:
    return urllib.error.HTTPError(
        url=url,
        code=code,
        msg=msg,
        hdrs=_make_headers(headers),
        fp=io.BytesIO(b""),
    )


def _sample_manifest(
    version: str = "5.9.8",
    sha256_hex: str = "",
    rollout_pct: int = 100,
    min_supported_version: str = "0.0.0",
) -> dict:
    digest = sha256_hex or ("a" * 64)
    tag = f"v{version}"
    dmg_name = f"Antigravity-Hub-{tag}-macos-arm64.dmg"
    return {
        "schema": 1,
        "version": version,
        "tag": tag,
        "published_at": "2026-12-26T00:00:00Z",
        "release_url": f"{_GH_BASE}/{GITHUB_REPO}/releases/tag/{tag}",
        "notes": f"Release {tag} highlights",
        "rollout_pct": rollout_pct,
        "min_supported_version": min_supported_version,
        "checksums_url": f"{_GH_BASE}/{GITHUB_REPO}/releases/download/{tag}/SHA256SUMS.txt",
        "platforms": {
            "darwin-arm64": {
                "name": dmg_name,
                "url": f"{_GH_BASE}/{GITHUB_REPO}/releases/download/{tag}/{dmg_name}",
                "sha256": digest,
                "size": 1024,
            }
        },
    }


class TestV597UpdaterZeroRateLimit(unittest.TestCase):
    def setUp(self) -> None:
        self._tmpdir = tempfile.TemporaryDirectory()
        self.tmp_home = Path(self._tmpdir.name)
        self.hub_dir = self.tmp_home / ".antigravity_hub"
        self.hub_dir.mkdir(parents=True, exist_ok=True)
        self._env_patch = patch.dict(
            os.environ,
            {
                "HOME": str(self.tmp_home),
                "ANTIGRAVITY_HUB_DIR": str(self.hub_dir),
                "ANTIGRAVITY_HUB_UPDATE_URL": "",
                "ANTIGRAVITY_HUB_MANIFEST_URL": "",
                "GITHUB_TOKEN": "",
                "GH_TOKEN": "",
            },
            clear=False,
        )
        self._env_patch.start()

    def tearDown(self) -> None:
        self._env_patch.stop()
        self._tmpdir.cleanup()

    # 1. Tier 1 latest.json CDN primary source with 0 api.github.com calls
    def test_01_tier1_manifest_zero_api_calls(self) -> None:
        digest = "b" * 64
        payload = json.dumps(_sample_manifest(version="5.9.8", sha256_hex=digest)).encode("utf-8")
        called_urls: list[str] = []
        caller_tid = threading.get_ident()

        def fake_urlopen(req, timeout=8.0, context=None):
            if threading.get_ident() != caller_tid:
                raise urllib.error.URLError("ignored stray background thread request")
            url = req.full_url if hasattr(req, "full_url") else str(req)
            called_urls.append(url)
            if url.endswith("/latest.json"):
                return _FakeHTTPResponse(payload, url=url, headers={"ETag": '"m-598"'})
            raise AssertionError(f"Unexpected URL requested: {url}")

        mgr = HubUpdateManager("5.9.7")
        with patch("urllib.request.urlopen", side_effect=fake_urlopen), \
             patch("core.updater._detect_host_platform", return_value=("darwin", "arm64")), \
             patch("core.updater.detect_macos_app_bundle", return_value="/Applications/Antigravity Hub.app"):
            info = mgr.check_for_updates(force=True)

        self.assertTrue(info["ok"])
        self.assertTrue(info["update_available"])
        self.assertEqual(info["latest_version"], "5.9.8")
        self.assertEqual(info["source"], "manifest")
        self.assertEqual(info["asset_sha256"], digest)
        self.assertIn("/releases/download/v5.9.8/", info["asset_url"])
        self.assertNotIn("/latest/download/", info["asset_url"])
        api_calls = [u for u in called_urls if "api.github.com" in u]
        self.assertEqual(len(api_calls), 0)
        self.assertEqual(len(called_urls), 1)

    # 2. Read-time rollout_pct isolation without cache pollution
    def test_02_rollout_pct_read_time_isolation_no_cache_pollution(self) -> None:
        payload = json.dumps(_sample_manifest(version="5.9.8", rollout_pct=0)).encode("utf-8")
        caller_tid = threading.get_ident()

        def fake_urlopen(req, timeout=8.0, context=None):
            if threading.get_ident() != caller_tid:
                raise urllib.error.URLError("ignored stray background thread request")
            url = req.full_url if hasattr(req, "full_url") else str(req)
            return _FakeHTTPResponse(payload, url=url)

        mgr = HubUpdateManager("5.9.7")
        with patch("urllib.request.urlopen", side_effect=fake_urlopen), \
             patch("core.updater._detect_host_platform", return_value=("darwin", "arm64")), \
             patch("core.updater.detect_macos_app_bundle", return_value="/Applications/Antigravity Hub.app"):
            r_bg = mgr.check_for_updates(force=False)
            self.assertTrue(r_bg["ok"])
            self.assertFalse(r_bg["update_available"])
            self.assertTrue(r_bg["rollout_deferred"])

            r_force = mgr.check_for_updates(force=True)
            self.assertTrue(r_force["ok"])
            self.assertTrue(r_force["update_available"])
            self.assertFalse(r_force["rollout_deferred"])

            r_bg_again = mgr.check_for_updates(force=False)
            self.assertTrue(r_bg_again["ok"])
            self.assertFalse(r_bg_again["update_available"])
            self.assertTrue(r_bg_again["rollout_deferred"])

    # 3. Tier 1 429 / 5xx / DNS failure must NOT cascade to Tier 2 or Tier 3
    def test_03_tier1_errors_never_cascade(self) -> None:
        caller_tid = threading.get_ident()
        called_429: list[str] = []

        def fake_429(req, timeout=8.0, context=None):
            if threading.get_ident() != caller_tid:
                raise urllib.error.URLError("ignored stray background thread request")
            url = req.full_url if hasattr(req, "full_url") else str(req)
            called_429.append(url)
            raise _http_error(url, 429, "Too Many Requests", headers={"Retry-After": "600"})

        mgr_rl = HubUpdateManager("5.9.7")
        with patch("urllib.request.urlopen", side_effect=fake_429):
            res_rl = mgr_rl.check_for_updates(force=True)
        self.assertFalse(res_rl["ok"])
        self.assertEqual(len(called_429), 1)
        self.assertGreaterEqual(mgr_rl.get_next_poll_delay_sec(), 300)

        called_503: list[str] = []

        def fake_503(req, timeout=8.0, context=None):
            if threading.get_ident() != caller_tid:
                raise urllib.error.URLError("ignored stray background thread request")
            url = req.full_url if hasattr(req, "full_url") else str(req)
            called_503.append(url)
            raise _http_error(url, 503, "Service Unavailable")

        mgr_503 = HubUpdateManager("5.9.7")
        with patch("urllib.request.urlopen", side_effect=fake_503):
            res_503 = mgr_503.check_for_updates(force=True)
        self.assertFalse(res_503["ok"])
        self.assertEqual(len(called_503), 1)
        self.assertGreaterEqual(mgr_503.get_next_poll_delay_sec(), 120)

        called_dns: list[str] = []

        def fake_dns(req, timeout=8.0, context=None):
            if threading.get_ident() != caller_tid:
                raise urllib.error.URLError("ignored stray background thread request")
            url = req.full_url if hasattr(req, "full_url") else str(req)
            called_dns.append(url)
            raise OSError("DNS failed")

        mgr_dns = HubUpdateManager("5.9.7")
        with patch("urllib.request.urlopen", side_effect=fake_dns):
            res_dns = mgr_dns.check_for_updates(force=True)
        self.assertFalse(res_dns["ok"])
        self.assertEqual(len(called_dns), 1)
        self.assertGreaterEqual(mgr_dns.get_next_poll_delay_sec(), 120)

    # 4. Tier 1 404 falls back to Tier 2 web redirect + SHA256SUMS.txt with 0 api.github.com calls
    def test_04_tier1_404_fallback_tier2_zero_api_calls(self) -> None:
        digest = "c" * 64
        dmg_name = "Antigravity-Hub-v5.9.8-macos-arm64.dmg"
        sums_body = f"{digest}  {dmg_name}\n".encode("utf-8")
        called_urls: list[str] = []
        caller_tid = threading.get_ident()

        def fake_urlopen(req, timeout=8.0, context=None):
            if threading.get_ident() != caller_tid:
                raise urllib.error.URLError("ignored stray background thread request")
            url = req.full_url if hasattr(req, "full_url") else str(req)
            called_urls.append(url)
            if url.endswith("/latest.json"):
                raise _http_error(url, 404, "Not Found")
            if url.endswith("/releases/latest"):
                return _FakeHTTPResponse(
                    b"",
                    url=f"{_GH_BASE}/{GITHUB_REPO}/releases/tag/v5.9.8",
                )
            if url.endswith("/releases/download/v5.9.8/SHA256SUMS.txt"):
                return _FakeHTTPResponse(sums_body, url=url)
            raise AssertionError(f"Unexpected URL requested: {url}")

        mgr = HubUpdateManager("5.9.7")
        with patch("urllib.request.urlopen", side_effect=fake_urlopen), \
             patch("core.updater._detect_host_platform", return_value=("darwin", "arm64")), \
             patch("core.updater.detect_macos_app_bundle", return_value="/Applications/Antigravity Hub.app"):
            info = mgr.check_for_updates(force=True)

        self.assertTrue(info["ok"])
        self.assertTrue(info["update_available"])
        self.assertEqual(info["latest_version"], "5.9.8")
        self.assertEqual(info["asset_sha256"], digest)
        self.assertEqual(info["asset_name"], dmg_name)
        api_calls = [u for u in called_urls if "api.github.com" in u]
        self.assertEqual(len(api_calls), 0)

    # 5. Tier 3 ETag / 304 + 403 rate-limit backoff + persistent disk cache across restart/upgrade
    def test_05_tier3_etag_304_and_rate_limit_disk_persistence(self) -> None:
        override_api = f"{_API_BASE}/repos/{GITHUB_REPO}/releases/latest"
        api_body = json.dumps(
            {
                "tag_name": "v5.9.8",
                "html_url": f"{_GH_BASE}/{GITHUB_REPO}/releases/tag/v5.9.8",
                "published_at": "2026-12-26T00:00:00Z",
                "body": "API release notes",
                "assets": [
                    {
                        "name": "Antigravity-Hub-v5.9.8-macos-arm64.dmg",
                        "browser_download_url": f"{_GH_BASE}/{GITHUB_REPO}/releases/download/v5.9.8/Antigravity-Hub-v5.9.8-macos-arm64.dmg",
                    },
                    {
                        "name": "SHA256SUMS.txt",
                        "browser_download_url": f"{_GH_BASE}/{GITHUB_REPO}/releases/download/v5.9.8/SHA256SUMS.txt",
                    },
                ],
            }
        ).encode("utf-8")

        seen_if_none_match: list[str] = []
        call_step = {"n": 0}
        reset_epoch = int(time.time()) + 1800
        caller_tid = threading.get_ident()

        def fake_urlopen(req, timeout=8.0, context=None):
            if threading.get_ident() != caller_tid:
                raise urllib.error.URLError("ignored stray background thread request")
            url = req.full_url if hasattr(req, "full_url") else str(req)
            inm = req.get_header("If-none-match") or ""
            seen_if_none_match.append(inm)
            call_step["n"] += 1
            if call_step["n"] == 1:
                return _FakeHTTPResponse(api_body, url=url, headers={"ETag": '"abc"'})
            if call_step["n"] == 2:
                raise _http_error(url, 304, "Not Modified")
            raise _http_error(
                url,
                403,
                "API rate limit exceeded",
                headers={
                    "X-RateLimit-Remaining": "0",
                    "X-RateLimit-Reset": str(reset_epoch),
                },
            )

        with patch.dict(os.environ, {"ANTIGRAVITY_HUB_UPDATE_URL": override_api}, clear=False), \
             patch("urllib.request.urlopen", side_effect=fake_urlopen), \
             patch("core.updater._detect_host_platform", return_value=("darwin", "arm64")), \
             patch("core.updater.detect_macos_app_bundle", return_value="/Applications/Antigravity Hub.app"):
            mgr = HubUpdateManager("5.9.7")
            r1 = mgr.check_for_updates(force=True)
            self.assertTrue(r1["ok"])
            self.assertEqual(r1["latest_version"], "5.9.8")
            self.assertEqual(mgr._consecutive_failures, 0)

            mgr._last_force_check_ts = 0.0
            r2 = mgr.check_for_updates(force=True)
            self.assertTrue(r2["ok"])
            self.assertEqual(r2["latest_version"], "5.9.8")
            self.assertEqual(seen_if_none_match[1], '"abc"')
            self.assertEqual(mgr._consecutive_failures, 0)

            mgr._last_force_check_ts = 0.0
            r3 = mgr.check_for_updates(force=True)
            self.assertFalse(r3["ok"])
            saved_cohort = mgr._cohort_id
            saved_rl_until = mgr._api_rate_limit_until
            self.assertGreaterEqual(saved_rl_until, float(reset_epoch))

            cache_file = self.hub_dir / "data" / "update_cache.json"
            self.assertTrue(cache_file.is_file())

            mgr_upgraded = HubUpdateManager("5.9.8")
            self.assertEqual(mgr_upgraded._cohort_id, saved_cohort)
            self.assertAlmostEqual(mgr_upgraded._api_rate_limit_until, saved_rl_until, delta=1.0)

    # 6. _SafeUpdateRedirectHandler hop-by-hop allowlist and cross-host Authorization stripping
    def test_06_safe_redirect_handler_allowlist_and_auth_stripping(self) -> None:
        handler = _SafeUpdateRedirectHandler()
        src_url = f"{_API_BASE}/repos/{GITHUB_REPO}/releases/latest"

        req_bad = urllib.request.Request(src_url, headers={"Authorization": "Bearer secret-token"})
        with self.assertRaises(urllib.error.HTTPError) as ctx:
            handler.redirect_request(
                req_bad,
                io.BytesIO(b""),
                302,
                "Found",
                _make_headers(),
                f"{_EVIL_BASE}/pkg.dmg",
            )
        self.assertIn("Blocked redirect", str(ctx.exception))

        req_ok = urllib.request.Request(src_url, headers={"Authorization": "Bearer secret-token"})
        next_url = f"{_OBJ_BASE}/github-production-release-asset/pkg.dmg"
        redirected = handler.redirect_request(
            req_ok,
            io.BytesIO(b""),
            302,
            "Found",
            _make_headers(),
            next_url,
        )
        self.assertIsNotNone(redirected)
        assert redirected is not None
        self.assertEqual(redirected.full_url, next_url)
        all_header_keys = [k.lower() for k in redirected.headers.keys()] + [
            k.lower() for k in redirected.unredirected_hdrs.keys()
        ]
        self.assertNotIn("authorization", all_header_keys)

    # 7. Fail-closed SHA-256 verification, 2 MB bounded read, and safe cache reuse in apply_update_async
    def test_07_fail_closed_sha256_bounded_read_and_apply_cache_reuse(self) -> None:
        mgr = HubUpdateManager("5.9.7")

        sample_file = self.tmp_home / "pkg.dmg"
        sample_file.write_bytes(b"binary-content")
        with self.assertRaises(ValueError):
            mgr._verify_checksum_if_available("pkg.dmg", str(sample_file), "", expected_sha256="")
        self.assertFalse(sample_file.exists())

        sample_file.write_bytes(b"binary-content")
        with self.assertRaises(ValueError):
            mgr._verify_checksum_if_available("pkg.dmg", str(sample_file), "", expected_sha256="0" * 64)
        self.assertFalse(sample_file.exists())

        oversized = _FakeHTTPResponse(b"x" * (MAX_METADATA_BYTES + 10))
        with self.assertRaises(ValueError):
            _read_bounded_bytes(oversized, MAX_METADATA_BYTES, "Release metadata exceeds 2 MB limit")

        payload_bytes = b"valid-dmg-payload"
        good_sha = hashlib.sha256(payload_bytes).hexdigest()
        manifest = _sample_manifest(version="5.9.8", sha256_hex=good_sha)
        mgr_reuse = HubUpdateManager("5.9.7")
        mgr_reuse._raw_release = {
            "version": "5.9.8",
            "tag": "v5.9.8",
            "published_at": "2026-12-26T00:00:00Z",
            "release_url": manifest["release_url"],
            "notes": "",
            "rollout_pct": 100,
            "min_supported_version": "0.0.0",
            "asset_name": manifest["platforms"]["darwin-arm64"]["name"],
            "asset_url": manifest["platforms"]["darwin-arm64"]["url"],
            "asset_sha256": good_sha,
            "checksums_url": manifest["checksums_url"],
            "can_self_update": True,
            "source": "manifest",
            "checked_at": int(time.time()),
        }
        applied_versions: list[str] = []
        done_ev = threading.Event()

        def fake_download(url: str, dest: str, timeout_sec: float = 120.0) -> None:
            Path(dest).write_bytes(payload_bytes)

        def fake_apply_dmg(dmg_path: str, target_ver: str) -> None:
            applied_versions.append(target_ver)
            mgr_reuse._set_apply_state("restarting", progress_pct=100, target_version=target_ver)
            done_ev.set()

        with patch.object(mgr_reuse, "check_for_updates", return_value={"ok": False, "error": "transient error"}), \
             patch.object(mgr_reuse, "_download_file", side_effect=fake_download), \
             patch.object(mgr_reuse, "_apply_macos_dmg", side_effect=fake_apply_dmg), \
             patch("core.updater._detect_host_platform", return_value=("darwin", "arm64")), \
             patch("core.updater.detect_macos_app_bundle", return_value="/Applications/Antigravity Hub.app"):
            ok, _msg, _st = mgr_reuse.apply_update_async(force_check=False)
            self.assertTrue(ok)
            self.assertTrue(done_ev.wait(timeout=5.0))
        self.assertEqual(applied_versions, ["5.9.8"])

        mgr_def = HubUpdateManager("5.9.7")
        deferred_info = {
            "ok": True,
            "update_available": False,
            "rollout_deferred": True,
            "latest_version": "5.9.8",
            "can_self_update": True,
            "asset_url": manifest["platforms"]["darwin-arm64"]["url"],
        }
        with patch.object(mgr_def, "check_for_updates", return_value=deferred_info), \
             patch.object(mgr_def, "_download_file") as mock_dl:
            mgr_def.apply_update_async(force_check=False)
            deadline = time.time() + 3.0
            while time.time() < deadline and mgr_def.get_cached_status()["apply"]["state"] != "idle":
                time.sleep(0.02)
            self.assertEqual(mgr_def.get_cached_status()["apply"]["state"], "idle")
            mock_dl.assert_not_called()

        mgr_old = HubUpdateManager("5.9.8")
        mgr_old._raw_release = dict(mgr_reuse._raw_release)
        with patch.object(mgr_old, "check_for_updates", return_value={"ok": False, "error": "offline"}), \
             patch.object(mgr_old, "_download_file") as mock_dl_old:
            mgr_old.apply_update_async(force_check=False)
            deadline = time.time() + 3.0
            while time.time() < deadline and mgr_old.get_cached_status()["apply"]["state"] != "error":
                time.sleep(0.02)
            self.assertEqual(mgr_old.get_cached_status()["apply"]["state"], "error")
            mock_dl_old.assert_not_called()

    # 8. Bounded auto-update retries (max 3 per version, respects backoff, resets on new version)
    def test_08_bounded_auto_update_retries_and_version_reset(self) -> None:
        mgr = HubUpdateManager("5.9.7")
        settings_fn = lambda: {"update_notify_enabled": True, "auto_update_enabled": True}
        info_598 = {
            "ok": True,
            "update_available": True,
            "latest_version": "5.9.8",
            "can_self_update": True,
            "asset_url": f"{_GH_BASE}/{GITHUB_REPO}/releases/download/v5.9.8/Antigravity-Hub-v5.9.8-macos-arm64.dmg",
        }

        with patch.object(mgr, "check_for_updates", return_value=info_598), \
             patch.object(mgr, "apply_update_async", return_value=(True, "started", info_598)) as mock_apply:
            mgr.maybe_auto_check_and_update(settings_fn)
            self.assertEqual(mock_apply.call_count, 1)

            mgr.maybe_auto_check_and_update(settings_fn)
            self.assertEqual(mock_apply.call_count, 1)

            mgr._auto_attempt_next_ts = 0.0
            mgr.maybe_auto_check_and_update(settings_fn)
            self.assertEqual(mock_apply.call_count, 2)

            mgr._auto_attempt_next_ts = 0.0
            mgr.maybe_auto_check_and_update(settings_fn)
            self.assertEqual(mock_apply.call_count, AUTO_UPDATE_MAX_ATTEMPTS)

            mgr._auto_attempt_next_ts = 0.0
            mgr.maybe_auto_check_and_update(settings_fn)
            self.assertEqual(mock_apply.call_count, AUTO_UPDATE_MAX_ATTEMPTS)

        info_599 = dict(info_598, latest_version="5.9.9")
        with patch.object(mgr, "check_for_updates", return_value=info_599), \
             patch.object(mgr, "apply_update_async", return_value=(True, "started", info_599)) as mock_apply_new:
            mgr.maybe_auto_check_and_update(settings_fn)
            self.assertEqual(mock_apply_new.call_count, 1)
            self.assertEqual(mgr._auto_attempt_ver, "5.9.9")
            self.assertEqual(mgr._auto_attempt_count, 1)

    # 9. scripts/generate_update_manifest.py end-to-end + single-flight trigger_background_warmup_once
    def test_09_manifest_generator_e2e_and_single_flight_warmup(self) -> None:
        art_dir = self.tmp_home / "release_artifacts"
        art_dir.mkdir()
        dmg_bytes = b"fake-macos-arm64-dmg-bytes-v597"
        sh_bytes = b"#!/usr/bin/env bash\necho install\n"
        dmg_path = art_dir / "Antigravity-Hub-v5.9.7-macos-arm64.dmg"
        sh_path = art_dir / "install.sh"
        sums_path = art_dir / "SHA256SUMS.txt"
        changelog_path = self.tmp_home / "CHANGELOG.md"
        out_path = art_dir / "latest.json"

        dmg_path.write_bytes(dmg_bytes)
        sh_path.write_bytes(sh_bytes)
        dmg_sha = hashlib.sha256(dmg_bytes).hexdigest()
        sh_sha = hashlib.sha256(sh_bytes).hexdigest()
        sums_path.write_text(f"{dmg_sha}  {dmg_path.name}\n{sh_sha}  {sh_path.name}\n", encoding="utf-8")
        changelog_path.write_text(
            "# Changelog\n\n## [5.9.7] - 2026-12-26\n\n### Added\n- Zero rate limit CDN updater.\n",
            encoding="utf-8",
        )

        script_path = ROOT / "scripts" / "generate_update_manifest.py"
        subprocess.run(
            [
                sys.executable,
                str(script_path),
                "--version",
                "5.9.7",
                "--artifacts-dir",
                str(art_dir),
                "--changelog",
                str(changelog_path),
                "--output",
                str(out_path),
            ],
            check=True,
        )

        raw_json = out_path.read_text(encoding="utf-8")
        self.assertNotIn("/latest/download/", raw_json)
        manifest = json.loads(raw_json)
        self.assertEqual(manifest["schema"], 1)
        self.assertEqual(manifest["version"], "5.9.7")
        self.assertEqual(manifest["tag"], "v5.9.7")
        self.assertEqual(manifest["published_at"], "2026-12-26T00:00:00Z")
        self.assertIn("Zero rate limit CDN updater.", manifest["notes"])
        self.assertEqual(
            manifest["checksums_url"],
            f"{_GH_BASE}/{GITHUB_REPO}/releases/download/v5.9.7/SHA256SUMS.txt",
        )
        self.assertEqual(set(manifest["platforms"].keys()), {"darwin-arm64", "linux-x86_64"})
        self.assertEqual(manifest["platforms"]["darwin-arm64"]["sha256"], dmg_sha)
        self.assertEqual(
            manifest["platforms"]["darwin-arm64"]["url"],
            f"{_GH_BASE}/{GITHUB_REPO}/releases/download/v5.9.7/{dmg_path.name}",
        )
        self.assertEqual(manifest["platforms"]["linux-x86_64"]["sha256"], sh_sha)
        self.assertEqual(
            manifest["platforms"]["linux-x86_64"]["url"],
            f"{_GH_BASE}/{GITHUB_REPO}/releases/download/v5.9.7/install.sh",
        )

        mgr = HubUpdateManager("5.9.7")
        started_ev = threading.Event()
        release_ev = threading.Event()
        run_count = {"n": 0}
        count_lock = threading.Lock()

        def slow_warmup(get_settings_fn):
            with count_lock:
                run_count["n"] += 1
            started_ev.set()
            release_ev.wait(timeout=3.0)

        results: list[bool] = []
        res_lock = threading.Lock()

        def caller():
            ok = mgr.trigger_background_warmup_once(lambda: {"update_notify_enabled": True})
            with res_lock:
                results.append(ok)

        with patch.object(mgr, "maybe_auto_check_and_update", side_effect=slow_warmup):
            threads = [threading.Thread(target=caller) for _ in range(8)]
            for t in threads:
                t.start()
            self.assertTrue(started_ev.wait(timeout=3.0))
            for t in threads:
                t.join(timeout=3.0)
            release_ev.set()
            deadline = time.time() + 3.0
            while time.time() < deadline and mgr._warmup_in_flight:
                time.sleep(0.02)

        self.assertEqual(results.count(True), 1)
        self.assertEqual(results.count(False), 7)
        self.assertEqual(run_count["n"], 1)


if __name__ == "__main__":
    unittest.main()
