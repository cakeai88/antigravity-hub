#!/usr/bin/env python3
"""v5.9.4 UI/API contract, QML, and i18n tests (stdlib only, isolated HOME)."""

import ast, atexit, importlib, inspect, json, os, re, shutil, sys, tempfile, time, unittest
from pathlib import Path
from unittest import mock

_BOOT_HOME = tempfile.mkdtemp(prefix="ag_v594_home_")
atexit.register(lambda: shutil.rmtree(_BOOT_HOME, ignore_errors=True))
os.environ["HOME"] = _BOOT_HOME
os.environ["ANTIGRAVITY_HUB_DIR"] = str(Path(_BOOT_HOME) / ".antigravity_hub")
ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

def _rebind_paths(mod, old_root: str, new_home: Path, patches: list) -> None:
    old_res = str(Path(old_root).resolve())
    for k, v in list(vars(mod).items()):
        if k.startswith("__") or not isinstance(v, (Path, str)):
            continue
        s = str(v)
        pre = old_res if s.startswith(old_res) else (old_root if s.startswith(old_root) else "")
        if pre:
            rel = os.path.relpath(s, pre)
            p = mock.patch.object(mod, k, (new_home / rel) if isinstance(v, Path) else str(new_home / rel))
            p.start()
            patches.append(p)

class TestV594Runtime(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory(prefix="ag_v594_case_")
        self.home = Path(self._tmp.name)
        self.hub_dir = self.home / ".antigravity_hub"
        self.hub_dir.mkdir(parents=True, exist_ok=True)
        self._patches = [mock.patch.dict(os.environ, {"HOME": str(self.home), "ANTIGRAVITY_HUB_DIR": str(self.hub_dir)})]
        self._patches[0].start()
        self.srv = importlib.import_module("hub.server")
        root_res = str(ROOT.resolve())
        for m in list(sys.modules.values()):
            mf = getattr(m, "__file__", "") or ""
            if mf and str(Path(mf).resolve()).startswith(root_res):
                _rebind_paths(m, _BOOT_HOME, self.home, self._patches)
        for attr, fname in (
            ("AUTO_ROTATION_CONFIG_PATH", "auto_rotation_config.json"),
            ("AUTO_ROTATION_CONFIG_FILE", "auto_rotation_config.json"),
            ("MANUAL_OVERRIDE_LOCK_PATH", "manual_override_lock.json"),
            ("MANUAL_OVERRIDE_LOCK_FILE", "manual_override_lock.json"),
        ):
            if hasattr(self.srv, attr):
                cur_val = getattr(self.srv, attr)
                target = (self.hub_dir / fname) if isinstance(cur_val, Path) else str(self.hub_dir / fname)
                p = mock.patch.object(self.srv, attr, target)
                p.start()
                self._patches.append(p)

    def tearDown(self) -> None:
        for p in reversed(self._patches):
            p.stop()
        self._tmp.cleanup()

    def test_set_auto_rotation_config_default_off_and_source(self) -> None:
        fn = self.srv.set_auto_rotation_config
        sig = inspect.signature(fn)
        mode_p = sig.parameters.get("mode", list(sig.parameters.values())[0])
        self.assertEqual(mode_p.default, "off")
        fn(source="web_header") if "source" in sig.parameters else fn("off", "web_header")
        cfg = self.hub_dir / "auto_rotation_config.json"
        if not cfg.exists():
            found = list(self.home.rglob("auto_rotation_config.json"))
            self.assertTrue(found, "auto_rotation_config.json not written in temp HOME")
            cfg = found[0]
        data = json.loads(cfg.read_text(encoding="utf-8"))
        self.assertEqual(data.get("mode"), "off")
        self.assertEqual(data.get("updated_by"), "web_header")

    def test_get_manual_override_lock_expired_autodelete(self) -> None:
        lock_file = self.hub_dir / "manual_override_lock.json"
        payload = {"email": "a@example.com", "locked_at": time.time() - 300, "locked_until": time.time() - 5}
        lock_file.write_text(json.dumps(payload), encoding="utf-8")
        self.assertIsNone(self.srv.get_manual_override_lock())
        self.assertFalse(lock_file.exists())

    def test_render_manual_lock_pill_html(self) -> None:
        fn = self.srv.render_manual_lock_pill_html
        lock_file = self.hub_dir / "manual_override_lock.json"
        lock_file.unlink(missing_ok=True)
        hidden_html = fn(None)
        self.assertIn("display:none", hidden_html)
        self.assertNotIn("clearManualLock", hidden_html)
        active = {
            "manual_account": "a@example.com",
            "email": "a@example.com",
            "locked_at": time.time(),
            "locked_until": time.time() + 1800,
        }
        lock_file.write_text(json.dumps(active), encoding="utf-8")
        html = fn("a@example.com")
        self.assertTrue(html.strip())
        self.assertIn("clearManualLock", html)

class TestV594StaticContracts(unittest.TestCase):
    def test_server_py_validation_nocache_and_no_undefined_jf(self) -> None:
        src = (ROOT / "hub" / "server.py").read_text(encoding="utf-8")
        self.assertIn("invalid_rotation_mode", src)
        self.assertRegex(src, r"\b400\b")
        self.assertIn("def _send_no_cache_headers", src)
        tree = ast.parse(src)
        fns = [n for n in ast.walk(tree) if isinstance(n, ast.FunctionDef) and n.name == "sync_from_local_language_server"]
        self.assertTrue(fns, "sync_from_local_language_server not found")
        for fn in fns:
            stores = {n.id for n in ast.walk(fn) if isinstance(n, ast.Name) and isinstance(n.ctx, ast.Store)}
            loads = [n.lineno for n in ast.walk(fn) if isinstance(n, ast.Name) and isinstance(n.ctx, ast.Load) and n.id == "jf"]
            if "jf" not in stores:
                self.assertEqual(loads, [], f"Undefined jf load at lines {loads}")

    def test_i18n_symmetry_and_non_empty(self) -> None:
        en = json.loads((ROOT / "src" / "i18n" / "en.json").read_text(encoding="utf-8"))
        zh = json.loads((ROOT / "src" / "i18n" / "zh-CN.json").read_text(encoding="utf-8"))
        self.assertEqual(set(en), set(zh), "Top-level i18n keys mismatch")

        def walk(a, b, path="") -> None:
            if isinstance(a, dict) and isinstance(b, dict):
                if path:
                    keys_a = {k for k in a if k != "one"}
                    keys_b = {k for k in b if k != "one"}
                    self.assertEqual(keys_a, keys_b, f"Nested key mismatch at {path}")
                    if "one" in a and isinstance(a["one"], str):
                        self.assertTrue(a["one"].strip(), f"Empty en value at {path}.one")
                    for k in keys_a:
                        walk(a[k], b[k], f"{path}.{k}")
                else:
                    for k in a:
                        walk(a[k], b[k], k)
            elif isinstance(a, dict) or isinstance(b, dict):
                self.fail(f"Type mismatch at {path}")
            else:
                for side, val in (("en", a), ("zh-CN", b)):
                    if isinstance(val, str):
                        self.assertTrue(val.strip(), f"Empty {side} value at {path}")

        walk(en, zh)

    def test_cpp_qml_and_dashboard_js_contracts(self) -> None:
        cpp = (ROOT / "src" / "backend.cpp").read_text(encoding="utf-8")
        hdr = (ROOT / "src" / "HeaderBar.qml").read_text(encoding="utf-8")
        main = (ROOT / "src" / "Main.qml").read_text(encoding="utf-8")
        js = (ROOT / "hub" / "dashboard.js").read_text(encoding="utf-8")
        self.assertRegex(cpp, r'(?:isEmpty\(\)|==\s*""|==\s*QString\(\))[\s\S]{0,180}"off"')
        self.assertRegex(hdr, r'''(?:\|\|\s*['"]off['"]|!\s*[a-zA-Z_]\w*\s*\|\|[\s\S]{0,40}['"]off['"]|(?:===?\s*['"]{2}|\.length\s*===?\s*0)[\s\S]{0,140}['"]off['"])''')
        self.assertRegex(main, r"\bunlockManualOverride\s*\(")
        self.assertRegex(main, r'setRotationMode\s*\(\s*\w+\s*,\s*true\s*,\s*"qt_header"\s*\)')
        self.assertIn("tos_risk_acknowledged", cpp)
        self.assertIn("web_header", js)
        self.assertIn("web_settings", js)
        self.assertGreaterEqual(len(re.findall(r"\bprevMode\b", js)), 2)

if __name__ == "__main__":
    unittest.main()
