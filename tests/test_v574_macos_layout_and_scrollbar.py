"""v5.7.4 macOS layout symmetry, non-overlapping scrollbars, and Settings polish tests."""

import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import threading
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path
from unittest.mock import patch

import hub.server as server

ROOT = Path(__file__).resolve().parent.parent


def _strip_supports_moz_blocks(css_text: str) -> str:
    """Remove @supports (-moz-appearance: none) { ... } blocks with brace matching."""
    out = []
    i = 0
    n = len(css_text)
    pat = re.compile(r"@supports\s*\(\s*-moz-appearance\s*:\s*none\s*\)\s*\{")
    while i < n:
        m = pat.search(css_text, i)
        if not m:
            out.append(css_text[i:])
            break
        out.append(css_text[i:m.start()])
        depth = 1
        j = m.end()
        while j < n and depth > 0:
            if css_text[j] == "{":
                depth += 1
            elif css_text[j] == "}":
                depth -= 1
            j += 1
        i = j
    return "".join(out)


def _extract_supports_moz_blocks(css_text: str) -> str:
    """Return concatenated contents of all @supports (-moz-appearance: none) blocks."""
    chunks = []
    i = 0
    n = len(css_text)
    pat = re.compile(r"@supports\s*\(\s*-moz-appearance\s*:\s*none\s*\)\s*\{")
    while i < n:
        m = pat.search(css_text, i)
        if not m:
            break
        depth = 1
        j = m.end()
        while j < n and depth > 0:
            if css_text[j] == "{":
                depth += 1
            elif css_text[j] == "}":
                depth -= 1
            j += 1
        chunks.append(css_text[m.start():j])
        i = j
    return "\n".join(chunks)


class TestV574StaticContracts(unittest.TestCase):
    def test_css_isolates_standard_scrollbar_properties_to_firefox_only(self):
        css = (ROOT / "hub" / "dashboard.css").read_text(encoding="utf-8")
        moz_blocks = _extract_supports_moz_blocks(css)
        non_moz_css = _strip_supports_moz_blocks(css)

        self.assertIn("@supports (-moz-appearance: none)", css)
        self.assertIn("scrollbar-width: thin", moz_blocks)
        self.assertIn("scrollbar-color:", moz_blocks)

        # Bare scrollbar-width / scrollbar-color outside @supports (-moz-appearance: none)
        # disables ::-webkit-scrollbar on modern macOS WKWebView and Chromium.
        self.assertNotIn("scrollbar-width:", non_moz_css)
        self.assertNotIn("scrollbar-color:", non_moz_css)
        self.assertNotIn("scrollbar-gutter:", non_moz_css)

    def test_css_fluid_email_dedicated_scrollbars_and_defined_vars(self):
        css = (ROOT / "hub" / "dashboard.css").read_text(encoding="utf-8")

        # Fluid email column and macOS host shell
        self.assertRegex(css, r"\.col-email\s*\{\s*width:\s*auto;")
        self.assertIn('html[data-native-app="macos"] .app-container', css)
        self.assertIn("@media (max-width: 552px)", css)
        self.assertIn("@media (max-width: 543px)", css)

        # Dedicated WebKit scrollbar and overlay gutter variables on table and modals
        self.assertIn(".table-wrap::-webkit-scrollbar", css)
        self.assertIn("--ag-table-overlay-gutter", css)
        self.assertIn(".table-wrap.has-overlay-vscroll", css)
        self.assertIn(".settings-body::-webkit-scrollbar", css)
        self.assertIn("--ag-modal-overlay-gutter", css)

        # Settings EN dropdown width and undefined CSS var bug fixed
        self.assertIn("clamp(168px, 48%, 212px)", css)
        self.assertNotRegex(css, r"var\(\s*--ag-accent\s*[,)]")
        self.assertNotRegex(css, r"var\(\s*--ag-accent-text\s*[,)]")
        self.assertIn("var(--ag-accent-active)", css)

        # Active row refresh pulse guard and balanced actions
        self.assertIn("tbody tr.acc-row.is-refreshing:not(.is-active) > td:first-child", css)
        self.assertIn("grid-template-columns: repeat(2, minmax(0, 1fr))", css)

    def test_js_and_server_scrollbar_gutter_and_viewport_contracts(self):
        js = (ROOT / "hub" / "dashboard.js").read_text(encoding="utf-8")
        srv = (ROOT / "hub" / "server.py").read_text(encoding="utf-8")

        self.assertIn("syncScrollbarGutter: syncScrollbarGutter", js)
        self.assertIn("--ag-table-overlay-gutter", js)
        self.assertIn("--ag-modal-overlay-gutter", js)
        self.assertIn("has-overlay-vscroll", js)
        self.assertIn("dataset.nativeApp = 'macos'", js)
        self.assertIn("ResizeObserver", js)
        self.assertIn("158", js)

        self.assertIn("viewport-fit=cover", srv)
        self.assertIn('id="btn-prev-page" class="btn-page"', srv)
        self.assertIn('id="btn-next-page" class="btn-page"', srv)
        self.assertIn("width:min(460px,calc(100vw - 32px))", srv)
        self.assertIn("width:min(460px, calc(100vw - 32px))", srv)

    def test_qml_scrollbar_parity_contracts(self):
        acc_qml = (ROOT / "src" / "AccountListView.qml").read_text(encoding="utf-8")
        add_qml = (ROOT / "src" / "AddAccountDialog.qml").read_text(encoding="utf-8")
        help_qml = (ROOT / "src" / "HelpOverlay.qml").read_text(encoding="utf-8")

        self.assertRegex(
            acc_qml,
            r'objectName:\s*"activeRowFrame"[\s\S]{0,160}anchors\.rightMargin:\s*6',
        )
        self.assertRegex(
            acc_qml,
            r'objectName:\s*"keyboardFocusFrame"[\s\S]{0,160}anchors\.rightMargin:\s*6',
        )
        self.assertIn("bodyScroll.availableWidth - (addAccountScrollBar.visible ? 8 : 0)", add_qml)
        self.assertIn("id: helpScrollBar", help_qml)
        self.assertIn("cheatScroll.availableWidth - (helpScrollBar.visible ? 10 : 0)", help_qml)

    def test_swift_window_width_resize_host_script_and_clean_compile(self):
        swift_path = ROOT / "deploy" / "macos" / "AntigravityHub.swift"
        swift_src = swift_path.read_text(encoding="utf-8")

        m_default = re.search(r"defaultContentWidth:\s*CGFloat\s*=\s*([0-9]+(?:\.[0-9]+)?)", swift_src)
        m_min = re.search(r"minBaseContentWidth:\s*CGFloat\s*=\s*([0-9]+(?:\.[0-9]+)?)", swift_src)
        m_max = re.search(r"maxBaseContentWidth:\s*CGFloat\s*=\s*([0-9]+(?:\.[0-9]+)?)", swift_src)
        self.assertIsNotNone(m_default, "defaultContentWidth missing from AntigravityHub.swift")
        self.assertIsNotNone(m_min, "minBaseContentWidth missing from AntigravityHub.swift")
        self.assertIsNotNone(m_max, "maxBaseContentWidth missing from AntigravityHub.swift")
        self.assertGreaterEqual(float(m_default.group(1)), 568.0)
        self.assertGreaterEqual(float(m_min.group(1)), 568.0)
        self.assertGreater(float(m_max.group(1)), float(m_default.group(1)))

        self.assertNotIn("fixedContentWidth", swift_src)
        self.assertIn("currentMinFrameWidth()", swift_src)
        self.assertIn("currentMaxFrameWidth()", swift_src)
        self.assertIn("158 + rows * 38", swift_src)
        self.assertIn("atDocumentStart", swift_src)
        self.assertIn("root.dataset.nativeApp = 'macos'", swift_src)
        self.assertIn("--ag-macos-scroller-style", swift_src)
        self.assertIn("--ag-macos-scroller-width", swift_src)
        self.assertIn("preferredScrollerStyleDidChangeNotification", swift_src)
        self.assertIn("syncScrollbarGutter", swift_src)

        if sys.platform == "darwin" and shutil.which("swiftc"):
            with tempfile.TemporaryDirectory(prefix="ag_hub_swift_chk_") as td:
                out_bin = os.path.join(td, "AntigravityHub-check")
                proc = subprocess.run(
                    [
                        "swiftc",
                        "-O",
                        "-warnings-as-errors",
                        "-target",
                        "arm64-apple-macos12.0",
                        "-framework",
                        "Cocoa",
                        "-framework",
                        "WebKit",
                        str(swift_path),
                        "-o",
                        out_bin,
                    ],
                    capture_output=True,
                    text=True,
                    timeout=60,
                )
                self.assertEqual(
                    proc.returncode,
                    0,
                    f"swiftc failed:\nSTDOUT:\n{proc.stdout}\nSTDERR:\n{proc.stderr}",
                )


class TestV574RealBrowserLayoutGeometry(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(prefix="hub_v574_geom_")
        self.data_dir = os.path.join(self.tmp.name, "data")
        os.makedirs(self.data_dir, exist_ok=True)
        self.settings_path = os.path.join(self.data_dir, "hub_settings.json")
        self.rot_path = os.path.join(self.tmp.name, "auto_rotation_config.json")
        self.accounts_path = os.path.join(self.data_dir, "accounts_hub.json")

        now = datetime.now(timezone.utc)
        reset_5h = (now + timedelta(hours=3, minutes=14)).strftime("%Y-%m-%dT%H:%M:%SZ")
        reset_13h = (now + timedelta(hours=13, minutes=9)).strftime("%Y-%m-%dT%H:%M:%SZ")
        reset_w = (now + timedelta(days=3, hours=10)).strftime("%Y-%m-%dT%H:%M:%SZ")

        accounts = {}
        for i in range(1, 17):
            email = f"trader{i:02d}@example.com"
            tier = "ULTRA" if i <= 2 else ("PRO" if i <= 13 else "FREE")
            has_5h = tier != "FREE"
            accounts[email] = {
                "email": email,
                "tier": tier,
                "has_5h": has_5h,
                "refresh_token": f"rt_v574_{i}",
                "gemini": {
                    "quota_5h": 1.0 if i > 2 else 0.86,
                    "quota_weekly": 1.0 if i > 2 else 0.34,
                    "reset_time_5h": reset_5h if has_5h else "",
                    "reset_time_weekly": reset_w,
                },
                "claude": {
                    "quota_5h": 1.0 if i != 1 else 0.0,
                    "quota_weekly": 1.0 if i != 1 else 0.0,
                    "reset_time_5h": reset_5h if has_5h else "",
                    "reset_time_weekly": reset_13h if i == 4 else reset_w,
                },
            }

        with open(self.accounts_path, "w", encoding="utf-8") as f:
            json.dump({"active_email": "trader02@example.com", "accounts": accounts}, f)
        with open(self.settings_path, "w", encoding="utf-8") as f:
            json.dump(
                {
                    "language": "en",
                    "theme_mode": "light",
                    "account_mask": False,
                    "auto_refresh_sec": 0,
                    "hourly_warmup": False,
                    "background_usage_polling": False,
                },
                f,
            )
        with open(self.rot_path, "w", encoding="utf-8") as f:
            json.dump({"mode": "gemini"}, f)

        self.patches = [
            patch.object(server, "HUB_SETTINGS_PATH", self.settings_path),
            patch.object(server, "AUTO_ROTATION_CONFIG_PATH", self.rot_path),
            patch.object(server, "ACCOUNTS_HUB_FILE", self.accounts_path),
            patch.object(server, "_trigger_async_auto_ingest_throttled", lambda *a, **kw: None),
            patch.object(server, "sync_fleet_runtime_from_settings", lambda *a, **kw: None),
        ]
        for p in self.patches:
            p.start()

        self.httpd = server.ThreadingHTTPServer(("127.0.0.1", 0), server.HubHTTPRequestHandler)
        self.port = self.httpd.server_port
        self.thread = threading.Thread(target=self.httpd.serve_forever, daemon=True)
        self.thread.start()

    def tearDown(self):
        self.httpd.shutdown()
        self.httpd.server_close()
        for p in reversed(self.patches):
            p.stop()
        self.tmp.cleanup()

    def _run_macos_wkwebview_geometry(self):
        swift_file = os.path.join(self.tmp.name, "wk_geom_probe.swift")
        bin_file = os.path.join(self.tmp.name, "wk_geom_probe")
        base_url = f"http://127.0.0.1:{self.port}"
        rot_path_literal = json.dumps(self.rot_path)
        rot_off_json_literal = json.dumps('{"mode": "off"}')
        swift_code = f"""
import Cocoa
import WebKit

struct GeomCase {{
    let name: String
    let width: CGFloat
    let height: CGFloat
    let url: String
    let nativeMacOS: Bool
    let injectCSS: String
}}

final class GeomDelegate: NSObject, NSApplicationDelegate, WKNavigationDelegate {{
    var window: NSWindow!
    var webView: WKWebView!
    let cases: [GeomCase]
    var idx = 0
    var results: [[String: Any]] = []

    init(cases: [GeomCase]) {{ self.cases = cases }}

    func applicationDidFinishLaunching(_ notification: Notification) {{
        window = NSWindow(
            contentRect: NSRect(x: 80, y: 80, width: 584, height: 766),
            styleMask: [.titled, .closable, .resizable],
            backing: .buffered,
            defer: false
        )
        window.orderBack(nil)
        runNext()
    }}

    func toJSString(_ s: String) -> String {{
        if let d = try? JSONSerialization.data(withJSONObject: [s]),
           let str = String(data: d, encoding: .utf8), str.count >= 2 {{
            return String(str.dropFirst().dropLast())
        }}
        return "\\"\\""
    }}

    func runNext() {{
        if idx >= cases.count {{
            if let data = try? JSONSerialization.data(withJSONObject: results, options: [.sortedKeys]),
               let text = String(data: data, encoding: .utf8) {{
                print(text)
            }}
            NSApp.terminate(nil)
            return
        }}
        let tc = cases[idx]
        if tc.name == "584x766_settings_en" {{
            let rotURL = URL(fileURLWithPath: {rot_path_literal})
            try? {rot_off_json_literal}.write(to: rotURL, atomically: true, encoding: .utf8)
        }}
        window.setContentSize(NSSize(width: tc.width, height: tc.height))
        let cfg = WKWebViewConfiguration()
        if tc.nativeMacOS {{
            let hostJS = "document.documentElement.dataset.nativeApp = 'macos';"
            cfg.userContentController.addUserScript(
                WKUserScript(source: hostJS, injectionTime: .atDocumentEnd, forMainFrameOnly: true)
            )
        }}
        if !tc.injectCSS.isEmpty {{
            let cssJS = "(function(){{var s=document.createElement('style');s.textContent=" + toJSString(tc.injectCSS) + ";(document.head||document.documentElement).appendChild(s);}})();"
            cfg.userContentController.addUserScript(
                WKUserScript(source: cssJS, injectionTime: .atDocumentEnd, forMainFrameOnly: true)
            )
        }}
        let wv = WKWebView(frame: NSRect(origin: .zero, size: NSSize(width: tc.width, height: tc.height)), configuration: cfg)
        wv.navigationDelegate = self
        wv.autoresizingMask = [.width, .height]
        window.contentView = wv
        self.webView = wv
        wv.load(URLRequest(url: URL(string: tc.url)!, cachePolicy: .reloadIgnoringLocalCacheData, timeoutInterval: 10.0))
    }}

    func webView(_ webView: WKWebView, didFinish navigation: WKNavigation!) {{
        let tc = cases[idx]
        let prepJS = \"\"\"
        (function() {{
            const tw = document.querySelector('.table-wrap');
            if (tw) {{
                const prev = tw.style.overflowY;
                tw.style.overflowY = 'hidden';
                void tw.offsetHeight;
                tw.style.overflowY = prev || 'auto';
                void tw.offsetHeight;
            }}
            if (window.hubApp && window.hubApp.syncScrollbarGutter) {{
                window.hubApp.syncScrollbarGutter();
            }}
            return 'OK';
        }})();
        \"\"\"
        DispatchQueue.main.asyncAfter(deadline: .now() + 0.25) {{
            webView.evaluateJavaScript(prepJS) {{ _, _ in
                DispatchQueue.main.asyncAfter(deadline: .now() + 0.20) {{
                    self.collect(tc: tc)
                }}
            }}
        }}
    }}

    func collect(tc: GeomCase) {{
        let auditJS = \"\"\"
        (function() {{
            if (window.hubApp && window.hubApp.syncScrollbarGutter) window.hubApp.syncScrollbarGutter();
            const docEl = document.documentElement;
            const tw = document.querySelector('.table-wrap');
            const tbl = tw ? tw.querySelector('table') : null;
            const twRect = tw ? tw.getBoundingClientRect() : null;
            const twCs = tw ? getComputedStyle(tw) : null;
            const bL = twCs ? (parseFloat(twCs.borderLeftWidth) || 0) : 0;
            const bR = twCs ? (parseFloat(twCs.borderRightWidth) || 0) : 0;
            const padR = twCs ? (parseFloat(twCs.paddingRight) || 0) : 0;
            const nativeSbw = tw ? Math.max(0, Math.round(tw.offsetWidth - tw.clientWidth - bL - bR)) : 0;
            const contentRight = twRect ? (twRect.left + bL + tw.clientWidth - padR) : 0;

            let maxBtnOverflow = -999, maxTdOverflow = -999, activeRowRightOverflow = -999;
            let minQuotaGap = 999, maxValOverflow = -999, maxResetOverflow = -999;
            document.querySelectorAll('tr.acc-row:not([hidden])').forEach(tr => {{
                const td = tr.querySelector('td.col-actions');
                const btn = tr.querySelector('.btn-act');
                if (td) {{
                    const r = td.getBoundingClientRect();
                    const ov = +(r.right - contentRight).toFixed(2);
                    maxTdOverflow = Math.max(maxTdOverflow, ov);
                    if (tr.classList.contains('is-active')) activeRowRightOverflow = ov;
                }}
                if (btn) {{
                    const br = btn.getBoundingClientRect();
                    maxBtnOverflow = Math.max(maxBtnOverflow, +(br.right - contentRight).toFixed(2));
                }}
            }});
            document.querySelectorAll('.q-line').forEach(line => {{
                const v = line.querySelector('.q-val');
                const r = line.querySelector('.q-reset');
                if (v && r) {{
                    minQuotaGap = Math.min(minQuotaGap, +(r.getBoundingClientRect().left - v.getBoundingClientRect().right).toFixed(2));
                    maxValOverflow = Math.max(maxValOverflow, v.scrollWidth - v.clientWidth);
                    maxResetOverflow = Math.max(maxResetOverflow, r.scrollWidth - r.clientWidth);
                }}
            }});

            let settings = null;
            const sm = document.getElementById('settings-modal');
            if (sm && !sm.hidden && sm.classList.contains('show')) {{
                const sb = sm.querySelector('.settings-body');
                const ref = document.getElementById('cfg-auto-refresh-sec');
                const refCs = ref ? getComputedStyle(ref) : null;
                const canvas = document.createElement('canvas').getContext('2d');
                if (refCs) canvas.font = `${{refCs.fontWeight}} ${{refCs.fontSize}} ${{refCs.fontFamily}}`;
                const txt = (ref && ref.options[ref.selectedIndex]) ? ref.options[ref.selectedIndex].textContent.trim() : '';
                const textW = refCs ? canvas.measureText(txt).width : 0;
                const availW = (ref && refCs) ? (ref.clientWidth - (parseFloat(refCs.paddingLeft) || 0) - (parseFloat(refCs.paddingRight) || 0)) : 0;
                const safeRow = document.getElementById('cfg-tos-safe-row');
                const safeDot = safeRow ? safeRow.querySelector('.cfg-safe-dot') : null;
                const dotRect = safeDot ? safeDot.getBoundingClientRect() : null;
                settings = {{
                    bodyScrollW: sb ? sb.scrollWidth : 0,
                    bodyClientW: sb ? sb.clientWidth : 0,
                    manualText: txt,
                    manualTextW: +textW.toFixed(1),
                    manualAvailW: +availW.toFixed(1),
                    manualFits: textW <= availW + 1.5,
                    safeRowHidden: safeRow ? safeRow.hidden : true,
                    safeDotBg: safeDot ? getComputedStyle(safeDot).backgroundColor : '',
                    safeDotW: dotRect ? dotRect.width : 0,
                    safeDotH: dotRect ? dotRect.height : 0
                }};
            }}

            return JSON.stringify({{
                name: \\(toJSString(tc.name)),
                docScrollW: docEl.scrollWidth,
                docClientW: docEl.clientWidth,
                hasVScroll: tw ? (tw.scrollHeight > tw.clientHeight + 1) : false,
                nativeSbw: nativeSbw,
                padR: padR,
                hasOverlayClass: tw ? tw.classList.contains('has-overlay-vscroll') : false,
                tableScrollW: tbl ? tbl.scrollWidth : 0,
                tableWrapClientW: tw ? tw.clientWidth : 0,
                maxTdOverflow: maxTdOverflow,
                maxBtnOverflow: maxBtnOverflow,
                activeRowRightOverflow: activeRowRightOverflow,
                minQuotaGap: minQuotaGap,
                maxValOverflow: maxValOverflow,
                maxResetOverflow: maxResetOverflow,
                settings: settings
            }});
        }})();
        \"\"\"
        webView.evaluateJavaScript(auditJS) {{ res, err in
            if let s = res as? String, let d = s.data(using: .utf8),
               let obj = try? JSONSerialization.jsonObject(with: d) as? [String: Any] {{
                self.results.append(obj)
            }} else {{
                self.results.append(["name": tc.name, "error": String(describing: err)])
            }}
            self.idx += 1
            self.runNext()
        }}
    }}
}}

let classic15 = ".table-wrap::-webkit-scrollbar {{ width: 15px !important; height: 15px !important; }}"
let overlay0 = ".table-wrap::-webkit-scrollbar {{ display: none !important; width: 0px !important; }}"

let cases: [GeomCase] = [
    GeomCase(name: "584x766_default", width: 584, height: 766, url: "{base_url}/?theme=light&lang=en", nativeMacOS: true, injectCSS: ""),
    GeomCase(name: "584x600_scroll", width: 584, height: 600, url: "{base_url}/?theme=light&lang=en", nativeMacOS: true, injectCSS: ""),
    GeomCase(name: "584x580_overlay0", width: 584, height: 580, url: "{base_url}/?theme=light&lang=en", nativeMacOS: true, injectCSS: overlay0),
    GeomCase(name: "544x700_classic15", width: 544, height: 700, url: "{base_url}/?theme=light&lang=en", nativeMacOS: false, injectCSS: classic15),
    GeomCase(name: "520x792_narrow", width: 520, height: 792, url: "{base_url}/?theme=light&lang=en", nativeMacOS: false, injectCSS: ""),
    GeomCase(name: "520x600_narrow_classic15", width: 520, height: 600, url: "{base_url}/?theme=light&lang=en", nativeMacOS: false, injectCSS: classic15),
    GeomCase(name: "584x766_settings_en", width: 584, height: 766, url: "{base_url}/?theme=light&lang=en&modal=settings", nativeMacOS: true, injectCSS: ""),
]

let app = NSApplication.shared
app.setActivationPolicy(.accessory)
let del = GeomDelegate(cases: cases)
app.delegate = del
app.run()
"""
        Path(swift_file).write_text(swift_code, encoding="utf-8")
        subprocess.run(
            [
                "swiftc",
                "-O",
                "-target",
                "arm64-apple-macos12.0",
                "-framework",
                "Cocoa",
                "-framework",
                "WebKit",
                swift_file,
                "-o",
                bin_file,
            ],
            check=True,
            capture_output=True,
            text=True,
            timeout=60,
        )
        run = subprocess.run([bin_file], check=True, capture_output=True, text=True, timeout=45)
        return json.loads(run.stdout.strip())

    def test_real_browser_layout_geometry_all_viewports_and_settings(self):
        if sys.platform == "darwin" and shutil.which("swiftc"):
            rows = self._run_macos_wkwebview_geometry()
        else:
            self.skipTest("macOS WKWebView/swiftc geometry runner unavailable on this OS")

        by_name = {r["name"]: r for r in rows}
        self.assertEqual(len(by_name), 7)

        for name, r in by_name.items():
            self.assertNotIn("error", r, f"WKWebView probe error in {name}: {r}")
            self.assertLessEqual(
                r["docScrollW"],
                r["docClientW"],
                f"Document horizontal overflow in {name}: {r}",
            )
            self.assertLessEqual(
                r["tableScrollW"],
                r["tableWrapClientW"] - r["padR"],
                f"Table horizontal overflow in {name}: {r}",
            )
            self.assertLessEqual(
                r["maxBtnOverflow"],
                0.0,
                f"Action button clipped on right in {name}: {r}",
            )
            self.assertLessEqual(
                r["maxTdOverflow"],
                0.5,
                f"td.col-actions clipped on right in {name}: {r}",
            )
            self.assertLessEqual(
                r["activeRowRightOverflow"],
                0.5,
                f"Active row right border clipped in {name}: {r}",
            )
            self.assertGreaterEqual(r["minQuotaGap"], 2.0, f"Quota gap too tight in {name}: {r}")
            self.assertLessEqual(r["maxValOverflow"], 0, f"Quota pct clipped in {name}: {r}")
            self.assertLessEqual(r["maxResetOverflow"], 0, f"Quota reset clipped in {name}: {r}")

        # 584x766 with 16 rows MUST fit cleanly without spurious vertical scrollbar
        self.assertFalse(by_name["584x766_default"]["hasVScroll"])

        # 584x600 forced scroll MUST use dedicated 10px WebKit scrollbar without double overlay pad
        s600 = by_name["584x600_scroll"]
        self.assertTrue(s600["hasVScroll"])
        self.assertEqual(s600["nativeSbw"], 10)
        self.assertEqual(s600["padR"], 0)
        self.assertFalse(s600["hasOverlayClass"])

        # 584x580 simulated 0px overlay scrollbar MUST activate 14px overlay gutter lane
        ov0 = by_name["584x580_overlay0"]
        self.assertTrue(ov0["hasVScroll"])
        self.assertEqual(ov0["nativeSbw"], 0)
        self.assertTrue(ov0["hasOverlayClass"])
        self.assertEqual(ov0["padR"], 14)

        # 544x700 and 520x600 with classic 15px scrollbar MUST stay zero-overflow with 0px overlay pad
        c544 = by_name["544x700_classic15"]
        self.assertTrue(c544["hasVScroll"])
        self.assertEqual(c544["nativeSbw"], 15)
        self.assertEqual(c544["padR"], 0)

        c520 = by_name["520x600_narrow_classic15"]
        self.assertTrue(c520["hasVScroll"])
        self.assertEqual(c520["nativeSbw"], 15)
        self.assertEqual(c520["padR"], 0)

        # Settings modal EN: Manual only (Recommended) fits cleanly and green safe dot is visible
        cfg = by_name["584x766_settings_en"]["settings"]
        self.assertIsNotNone(cfg)
        self.assertLessEqual(cfg["bodyScrollW"], cfg["bodyClientW"])
        self.assertEqual(cfg["manualText"], "Manual only (Recommended)")
        self.assertTrue(cfg["manualFits"], f"EN Manual only option clipped: {cfg}")
        self.assertFalse(cfg["safeRowHidden"])
        self.assertEqual(cfg["safeDotW"], 6)
        self.assertEqual(cfg["safeDotH"], 6)
        self.assertNotEqual(cfg["safeDotBg"], "rgba(0, 0, 0, 0)")
        self.assertNotEqual(cfg["safeDotBg"], "transparent")


if __name__ == "__main__":
    unittest.main()
