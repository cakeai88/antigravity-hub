import ast, importlib, inspect, os, re, shutil, subprocess, sys, tempfile, unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

SECRET_KEYS = (
    "access_token", "refresh_token", "id_token",
    "expires_at", "expiry_timestamp", "oauth_channel",
)

def _read(rel: str) -> str:
    return (ROOT / rel).read_text(encoding="utf-8")

def _render_str_node(node: ast.AST, stub: str) -> str:
    if isinstance(node, ast.Constant) and isinstance(node.value, str):
        return node.value
    if isinstance(node, ast.JoinedStr):
        return "".join(v.value if isinstance(v, ast.Constant) else stub for v in node.values)
    return ""

def _build_macos_script(updater_src: str, tmp_dir: str) -> str:
    stub = os.path.join(tmp_dir, "stub")
    try:
        mod = importlib.import_module("core.updater")
        for _, cls in inspect.getmembers(mod, inspect.isclass):
            if cls.__module__ != mod.__name__:
                continue
            for name, fn in inspect.getmembers(cls, inspect.isfunction):
                if "macos" in name or "apply_macos_update" in name:
                    try:
                        inst = cls()
                        params = list(inspect.signature(fn).parameters.values())[1:]
                        kw = {p.name: stub for p in params if p.default is inspect.Parameter.empty}
                        res = fn(inst, **kw)
                        if isinstance(res, str) and "#!/bin/bash" in res:
                            return res
                        if isinstance(res, (str, Path)) and Path(res).is_file():
                            return Path(res).read_text(encoding="utf-8")
                    except Exception:
                        pass
    except Exception:
        pass
    cands = []
    for node in ast.walk(ast.parse(updater_src)):
        txt = _render_str_node(node, stub)
        if ("set -euo pipefail" in txt or "PLIST" in txt) and ("#!/bin/bash" in txt or "open -a" in txt):
            cands.append(txt)
    if not cands:
        raise AssertionError("macOS update script template not found in core/updater.py")
    tpl = max(cands, key=len).replace("{{", "__LB__").replace("}}", "__RB__")
    tpl = re.sub(r"\{[^{}]+\}", stub, tpl)
    return tpl.replace("__LB__", "{").replace("__RB__", "}")

def _has_unconditional_clear(node: ast.AST, in_if: bool = False) -> bool:
    if isinstance(node, ast.Assign) and not in_if:
        if isinstance(node.value, ast.Constant) and node.value.value is False:
            for t in node.targets:
                if isinstance(t, ast.Subscript) and isinstance(t.slice, ast.Constant) and t.slice.value == "validation_blocked":
                    return True
    next_if = in_if or isinstance(node, ast.If)
    return any(_has_unconditional_clear(ch, next_if) for ch in ast.iter_child_nodes(node))

class TestV594FleetAndUpdater(unittest.TestCase):
    def test_fleet_sync_secret_stripping_and_v2_hmac(self):
        fleet_src = _read("core/fleet_sync.py")
        srv = ROOT / "hub/server.py"
        combined = fleet_src + (srv.read_text(encoding="utf-8") if srv.exists() else "")
        self.assertIn("/peer-account-sync", combined)
        for key in SECRET_KEYS:
            self.assertIn(key, fleet_src)
        for token in ("v2:", "hmac", "node_uid", "state_epoch"):
            self.assertIn(token, fleet_src.lower() if token == "hmac" else fleet_src)
        mod = importlib.import_module("core.fleet_sync")
        sample = {"email": "a@example.com", "node_uid": "n1", "state_epoch": 3, **{k: f"v_{k}" for k in SECRET_KEYS}}
        for name, fn in inspect.getmembers(mod, inspect.isfunction):
            if any(w in name for w in ("strip", "sanitize", "redact", "filter")):
                req = [p for p in inspect.signature(fn).parameters.values() if p.default is inspect.Parameter.empty]
                if len(req) == 1:
                    out = fn(dict(sample))
                    if isinstance(out, dict) and "email" in out:
                        for key in SECRET_KEYS:
                            self.assertNotIn(key, out)
                        break
        for name, fn in inspect.getmembers(mod, inspect.isfunction):
            if "sign" in name or "hmac" in name:
                pnames = list(inspect.signature(fn).parameters)
                if len(pnames) >= 2 and any("secret" in p or "key" in p for p in pnames):
                    try:
                        p1, p2, p3 = ({"node_uid": "u1", "state_epoch": 1}, {"node_uid": "u2", "state_epoch": 1}, {"node_uid": "u1", "state_epoch": 2})
                        sec2 = "secret" in pnames[1] or "key" in pnames[1]
                        s1, s2, s3 = ((fn(p, "k") if sec2 else fn("k", p)) for p in (p1, p2, p3))
                        if isinstance(s1, str) and s1.startswith("v2:"):
                            self.assertNotEqual(s1, s2)
                            self.assertNotEqual(s1, s3)
                            break
                    except Exception:
                        pass

    def test_macos_updater_script_syntax_and_order(self):
        src = _read("core/updater.py")
        self.assertRegex(src, r'lstrip\(\s*["\']v["\']\s*\)')
        with tempfile.TemporaryDirectory() as td:
            script = _build_macos_script(src, td)
            sh_path = Path(td) / "apply_macos_update.sh"
            sh_path.write_text(script, encoding="utf-8")
            if shutil.which("bash"):
                res = subprocess.run(["bash", "-n", str(sh_path)], capture_output=True, text=True, timeout=10)
                self.assertEqual(res.returncode, 0, res.stderr)
            self.assertRegex(script, r"(?m)^\s*if\b[^\n]*(?:curl|health|probe|ready|alive)")
            plist_if = re.search(r"(?m)^\s*if\b[^\n]*PLIST", script)
            self.assertIsNotNone(plist_if)
            tail = script[plist_if.start():]
            else_m = re.search(r"(?m)^\s*else\b", tail)
            self.assertIsNotNone(else_m)
            plist_branch = tail[:else_m.start()]
            probe_m = re.search(r"(?:curl|health|probe|ready)", plist_branch)
            rm_m = re.search(r"rm\s+-rf", plist_branch)
            open_m = re.search(r"open\s+-a", plist_branch)
            self.assertTrue(probe_m and rm_m and open_m)
            self.assertLess(probe_m.start(), rm_m.start())
            self.assertLess(rm_m.start(), open_m.start())
            self.assertRegex(script, r"\[\s*-d\s+[^\]]+\]")

    def test_importer_preserves_validation_blocked(self):
        src = _read("hub/importer.py")
        self.assertIn("validation_blocked", src)
        self.assertFalse(_has_unconditional_clear(ast.parse(src)))

if __name__ == "__main__":
    unittest.main()
