"""Compact stdlib unittest suite for v5.9.4 switch 2PC and file locks."""

from __future__ import annotations

import errno, fcntl, json, os, sys, tempfile, threading, time, unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from core import switch_hardening, switcher
from core.switch_hardening import HubAccountsFileLock, KeychainFileLock, SwitchStateStore

FORBIDDEN_KEYS = frozenset({"token", "access_token", "refresh_token", "secret"})

def _state(rec: dict | None) -> str:
    if not isinstance(rec, dict):
        return ""
    return str(rec.get("state") if rec.get("state") is not None else rec.get("status", ""))

def _keys(obj: object) -> set[str]:
    out: set[str] = set()
    if isinstance(obj, dict):
        for k, v in obj.items():
            out.add(str(k).lower())
            out.update(_keys(v))
    elif isinstance(obj, list):
        for item in obj:
            out.update(_keys(item))
    return out

class TestV594Switch2PCAndLocks(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory(prefix="ag_v594_")
        self.addCleanup(self._tmp.cleanup)
        root = Path(self._tmp.name)
        self.fake_home, self.hub_dir = root / "home", root / "hub"
        self.fake_home.mkdir()
        self.hub_dir.mkdir()
        patch = mock.patch.dict(
            os.environ,
            {"HOME": str(self.fake_home), "ANTIGRAVITY_HUB_DIR": str(self.hub_dir)},
        )
        patch.start()
        self.addCleanup(patch.stop)

    def _assert_no_secrets(self, path: Path) -> None:
        keys = _keys(json.loads(path.read_text(encoding="utf-8")))
        self.assertTrue(keys.isdisjoint(FORBIDDEN_KEYS), f"Forbidden key found: {keys}")
        for k in keys:
            self.assertNotIn("token", k)
            self.assertNotIn("secret", k)

    def test_1_unified_keychain_file_lock(self) -> None:
        self.assertIs(switcher.KeychainFileLock, switch_hardening.KeychainFileLock)

    def test_2_keychain_lock_timeout_closes_fd_and_preserves_holder(self) -> None:
        lock_path = self.hub_dir / "keychain.lock"
        real_flock = fcntl.flock
        with KeychainFileLock(lock_file=str(lock_path), timeout=2.0) as holder:
            self.assertTrue(getattr(holder, "_acquired", True))
            calls: list[tuple[int, int]] = []

            def spy(fd: int, op: int) -> None:
                calls.append((fd, op))
                return real_flock(fd, op)

            contender = KeychainFileLock(lock_file=str(lock_path), timeout=0.12)
            with mock.patch("fcntl.flock", side_effect=spy):
                with self.assertRaises(TimeoutError):
                    with contender:
                        self.fail("Contender must not acquire held lock")
                contender.__exit__(None, None, None)

            self.assertFalse(getattr(contender, "_acquired", False))
            fd = getattr(contender, "_fd", None)
            if isinstance(fd, int):
                with self.assertRaises(OSError) as cm:
                    os.fstat(fd)
                self.assertEqual(cm.exception.errno, errno.EBADF)
            elif fd is not None and hasattr(fd, "closed"):
                self.assertTrue(fd.closed)
            else:
                self.assertIsNone(fd)
            self.assertEqual([c for c in calls if c[1] & fcntl.LOCK_UN], [])
            # Verify holder still owns the lock after contender timeout and exit.
            with self.assertRaises(TimeoutError):
                with KeychainFileLock(lock_file=str(lock_path), timeout=0.08):
                    self.fail("Holder lock was unexpectedly released")

        with KeychainFileLock(lock_file=str(lock_path), timeout=1.0):
            pass

    def test_3_hub_accounts_lock_multithreaded_counter(self) -> None:
        lock_path = self.hub_dir / "accounts.lock"
        data_path = self.hub_dir / "counter.json"
        data_path.write_text(json.dumps({"count": 0}), encoding="utf-8")
        n_threads, per_thread = 5, 10
        barrier, errors = threading.Barrier(n_threads), []

        def worker(wid: int) -> None:
            try:
                barrier.wait(timeout=5.0)
                for step in range(per_thread):
                    with HubAccountsFileLock(lock_file=str(lock_path), timeout=10.0):
                        obj = json.loads(data_path.read_text(encoding="utf-8"))
                        time.sleep(0.001)
                        obj["count"] += 1
                        tmp = self.hub_dir / f"counter.{wid}.{step}.tmp"
                        tmp.write_text(json.dumps(obj), encoding="utf-8")
                        os.replace(tmp, data_path)
            except BaseException as exc:
                errors.append(exc)

        threads = [threading.Thread(target=worker, args=(i,)) for i in range(n_threads)]
        for t in threads:
            t.start()
        for t in threads:
            t.join(timeout=20.0)
        self.assertEqual(errors, [])
        self.assertEqual(json.loads(data_path.read_text(encoding="utf-8"))["count"], n_threads * per_thread)

    def test_4_switch_state_store_2pc_and_no_secrets(self) -> None:
        store = SwitchStateStore(base_dir=str(self.hub_dir))
        sf = self.hub_dir / "switch_state.json"
        s1 = store.begin_switch("a@ex.com", "b@ex.com", old_ls_pids=(101,), ttl_sec=30.0)
        self.assertTrue(store.is_switching())
        self._assert_no_secrets(sf)
        store.commit_switch(s1["switch_epoch"], switch_id=str(s1.get("switch_id", "")))
        self.assertFalse(store.is_switching())

        s2 = store.begin_switch("b@ex.com", "c@ex.com", old_ls_pids=(102,), ttl_sec=30.0)
        s3 = store.begin_switch("c@ex.com", "d@ex.com", old_ls_pids=(103,), ttl_sec=30.0, allow_override=True)
        self.assertGreater(s3["switch_epoch"], s2["switch_epoch"])
        try:
            res = store.commit_switch(s2["switch_epoch"], switch_id=str(s2.get("switch_id", "")))
            rejected = res in (False, None) or (
                isinstance(res, dict) and res.get("switch_epoch") == s3["switch_epoch"] and _state(res) == "SWITCHING"
            )
        except ValueError:
            rejected = True
        self.assertTrue(rejected)
        self.assertEqual(store.read_state().get("switch_epoch"), s3["switch_epoch"])
        self.assertTrue(store.is_switching())

        store.rollback_switch(s3["switch_epoch"], error="timeout", switch_id=str(s3.get("switch_id", "")))
        self.assertEqual(_state(store.read_state()), "ROLLED_BACK")
        self.assertFalse(store.is_switching())
        self._assert_no_secrets(sf)

    def test_5_recover_stale_switching_dead_pid(self) -> None:
        store = SwitchStateStore(base_dir=str(self.hub_dir))
        sf = self.hub_dir / "switch_state.json"
        dead_pid = 999999
        store.begin_switch("x@ex.com", "y@ex.com", old_ls_pids=(dead_pid,), ttl_sec=60.0)
        raw = json.loads(sf.read_text(encoding="utf-8"))
        for key in ("pid", "owner_pid", "writer_pid", "hub_pid"):
            if key in raw:
                raw[key] = dead_pid
        raw.setdefault("pid", dead_pid)
        sf.write_text(json.dumps(raw), encoding="utf-8")

        real_kill = os.kill
        with mock.patch("os.kill", side_effect=lambda p, s: (_ for _ in ()).throw(ProcessLookupError(errno.ESRCH, "ESRCH")) if p == dead_pid else real_kill(p, s)):
            recovered = store.recover_stale_switching_on_startup()
        self.assertTrue(recovered)
        self.assertEqual(_state(store.read_state()), "ROLLED_BACK")
        self.assertFalse(store.is_switching())
        self._assert_no_secrets(sf)

if __name__ == "__main__":
    unittest.main()
