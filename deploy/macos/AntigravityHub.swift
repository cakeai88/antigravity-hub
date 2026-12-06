import Cocoa
import WebKit
import Darwin

final class AppDelegate: NSObject, NSApplicationDelegate, NSWindowDelegate, WKNavigationDelegate, WKUIDelegate, WKScriptMessageHandler {
    private var window: NSWindow!
    private var webView: WKWebView!
    private var backendProcess: Process?
    private let hubURL = URL(string: "http://127.0.0.1:18088")!

    private let fixedContentWidth: CGFloat = 544.0
    private let defaultContentSize = NSSize(width: 544, height: 762)
    private let minContentSize = NSSize(width: 544, height: 496)
    private var fixedFrameWidth: CGFloat = 544.0
    private let darkTitlebarColor = NSColor(srgbRed: 0x12 / 255.0, green: 0x22 / 255.0, blue: 0x1D / 255.0, alpha: 1.0)
    private let lightTitlebarColor = NSColor(srgbRed: 0xFF / 255.0, green: 0xFF / 255.0, blue: 0xFF / 255.0, alpha: 1.0)
    private var screenshotPath: String?
    private var forcedTheme: String?
    private var forcedModal: String?

    private func parseCLIArgs() {
        let args = CommandLine.arguments
        var i = 1
        while i < args.count {
            let arg = args[i]
            if arg == "--screenshot", i + 1 < args.count {
                screenshotPath = args[i + 1]
                i += 2
                continue
            } else if arg == "--theme", i + 1 < args.count {
                let t = args[i + 1].lowercased()
                if t == "dark" || t == "light" {
                    forcedTheme = t
                }
                i += 2
                continue
            } else if arg == "--modal", i + 1 < args.count {
                let m = args[i + 1].lowercased()
                if m == "settings" || m == "import" || m == "help" {
                    forcedModal = m
                }
                i += 2
                continue
            }
            i += 1
        }
    }

    func applicationDidFinishLaunching(_ notification: Notification) {
        parseCLIArgs()
        setupMenu()
        setupWindow()
        startBackendAndLoad()
    }

    func applicationShouldTerminateAfterLastWindowClosed(_ sender: NSApplication) -> Bool {
        return true
    }

    func applicationShouldHandleReopen(_ sender: NSApplication, hasVisibleWindows flag: Bool) -> Bool {
        if !flag {
            if window.isMiniaturized {
                window.deminiaturize(nil)
            }
            window.makeKeyAndOrderFront(nil)
            NSApp.activate(ignoringOtherApps: true)
        }
        return true
    }

    func applicationWillTerminate(_ notification: Notification) {
        teardownOwnedBackendProcess()
    }

    private func setupMenu() {
        let mainMenu = NSMenu()

        let appItem = NSMenuItem()
        mainMenu.addItem(appItem)
        let appMenu = NSMenu()
        appMenu.addItem(withTitle: "Settings...", action: #selector(openSettings), keyEquivalent: ",")
        appMenu.addItem(NSMenuItem.separator())
        appMenu.addItem(withTitle: "Hide Antigravity Hub", action: #selector(NSApplication.hide(_:)), keyEquivalent: "h")
        appMenu.addItem(withTitle: "Quit Antigravity Hub", action: #selector(NSApplication.terminate(_:)), keyEquivalent: "q")
        appItem.submenu = appMenu

        let editItem = NSMenuItem()
        mainMenu.addItem(editItem)
        let editMenu = NSMenu(title: "Edit")
        editMenu.addItem(withTitle: "Undo", action: Selector(("undo:")), keyEquivalent: "z")
        editMenu.addItem(withTitle: "Redo", action: Selector(("redo:")), keyEquivalent: "Z")
        editMenu.addItem(NSMenuItem.separator())
        editMenu.addItem(withTitle: "Cut", action: #selector(NSText.cut(_:)), keyEquivalent: "x")
        editMenu.addItem(withTitle: "Copy", action: #selector(NSText.copy(_:)), keyEquivalent: "c")
        editMenu.addItem(withTitle: "Paste", action: #selector(NSText.paste(_:)), keyEquivalent: "v")
        editMenu.addItem(withTitle: "Select All", action: #selector(NSText.selectAll(_:)), keyEquivalent: "a")
        editMenu.addItem(NSMenuItem.separator())
        editMenu.addItem(withTitle: "Find...", action: #selector(focusSearch), keyEquivalent: "f")
        editItem.submenu = editMenu

        let viewItem = NSMenuItem()
        mainMenu.addItem(viewItem)
        let viewMenu = NSMenu(title: "View")
        viewMenu.addItem(withTitle: "Refresh Quotas", action: #selector(forceRefreshQuotas), keyEquivalent: "r")
        let reloadPageItem = NSMenuItem(title: "Reload Page", action: #selector(reloadWeb), keyEquivalent: "R")
        reloadPageItem.keyEquivalentModifierMask = [.command, .shift]
        viewMenu.addItem(reloadPageItem)
        viewMenu.addItem(withTitle: "Toggle Privacy Mask", action: #selector(toggleMask), keyEquivalent: "d")
        viewMenu.addItem(NSMenuItem.separator())
        viewMenu.addItem(withTitle: "Actual Size", action: #selector(zoomReset), keyEquivalent: "0")
        viewMenu.addItem(withTitle: "Zoom In", action: #selector(zoomIn), keyEquivalent: "=")
        viewMenu.addItem(withTitle: "Zoom Out", action: #selector(zoomOut), keyEquivalent: "-")
        viewMenu.addItem(NSMenuItem.separator())
        viewMenu.addItem(withTitle: "Keyboard Shortcuts", action: #selector(openHelp), keyEquivalent: "/")
        viewItem.submenu = viewMenu

        NSApp.mainMenu = mainMenu
    }

    private func isEffectiveDark(_ appearance: NSAppearance) -> Bool {
        return appearance.bestMatch(from: [.darkAqua, .aqua]) == .darkAqua
    }

    private func applyWindowBackground(isDark: Bool) {
        window.backgroundColor = isDark ? darkTitlebarColor : lightTitlebarColor
    }

    private func setupWindow() {
        let initialSize = clampedInitialContentSize()
        let rect = NSRect(origin: .zero, size: initialSize)
        window = NSWindow(
            contentRect: rect,
            styleMask: [.titled, .closable, .miniaturizable, .resizable],
            backing: .buffered,
            defer: false
        )
        window.title = "Antigravity Hub"
        window.delegate = self
        window.isReleasedWhenClosed = false
        window.titlebarAppearsTransparent = true
        window.collectionBehavior = [.fullScreenNone]
        window.standardWindowButton(.zoomButton)?.isEnabled = false
        window.contentMinSize = minContentSize
        window.contentMaxSize = NSSize(width: fixedContentWidth, height: maxVisibleContentHeight())
        window.setContentSize(initialSize)
        fixedFrameWidth = window.frameRect(forContentRect: NSRect(origin: .zero, size: defaultContentSize)).width

        if forcedTheme == "dark" {
            window.appearance = NSAppearance(named: .darkAqua)
            applyWindowBackground(isDark: true)
        } else if forcedTheme == "light" {
            window.appearance = NSAppearance(named: .aqua)
            applyWindowBackground(isDark: false)
        } else {
            let darkNow = isEffectiveDark(NSApp.effectiveAppearance)
            applyWindowBackground(isDark: darkNow)
        }
        centerWindowWithinVisibleFrame()

        let config = WKWebViewConfiguration()
        config.preferences.javaScriptCanOpenWindowsAutomatically = true
        config.userContentController.add(self, name: "hubTheme")
        config.userContentController.add(self, name: "hubResize")

        webView = WKWebView(frame: rect, configuration: config)
        webView.navigationDelegate = self
        webView.uiDelegate = self
        webView.setValue(false, forKey: "drawsBackground")
        webView.autoresizingMask = [.width, .height]

        window.contentView = webView
        window.makeKeyAndOrderFront(nil)
        NSApp.activate(ignoringOtherApps: true)
    }

    private func readLocalAccountCount() -> Int? {
        let home = NSHomeDirectory()
        let paths = [
            "\(home)/.antigravity_hub/accounts_hub.json",
            "\(home)/.antigravity_hub/data/accounts_hub.json"
        ]
        for p in paths {
            if let data = FileManager.default.contents(atPath: p),
               let obj = try? JSONSerialization.jsonObject(with: data) as? [String: Any],
               let accs = obj["accounts"] as? [String: Any],
               !accs.isEmpty {
                return accs.count
            }
        }
        return nil
    }

    private func actualTitleBarHeight() -> CGFloat {
        if let win = window {
            let h = win.frameRect(forContentRect: .zero).height
            if h >= 20 && h <= 64 {
                return h
            }
        }
        return 32.0
    }

    private func maxVisibleContentHeight() -> CGFloat {
        guard let visible = (window?.screen ?? NSScreen.main)?.visibleFrame else {
            return 920.0
        }
        let titleBarHeight = actualTitleBarHeight()
        return max(minContentSize.height, visible.height - titleBarHeight - 12.0)
    }

    private func clampedInitialContentSize() -> NSSize {
        let preferredH: CGFloat
        if let cnt = readLocalAccountCount() {
            let rows = max(9, min(20, cnt))
            preferredH = CGFloat(154 + rows * 38)
        } else {
            preferredH = defaultContentSize.height
        }
        guard let visible = NSScreen.main?.visibleFrame else {
            return NSSize(width: fixedContentWidth, height: preferredH)
        }
        let maxH = max(minContentSize.height, visible.height - 32.0 - 16.0)
        return NSSize(
            width: fixedContentWidth,
            height: min(preferredH, maxH)
        )
    }

    func windowWillResize(_ sender: NSWindow, to frameSize: NSSize) -> NSSize {
        return NSSize(width: fixedFrameWidth, height: frameSize.height)
    }

    private func centerWindowWithinVisibleFrame() {
        guard let visible = NSScreen.main?.visibleFrame else {
            window.center()
            return
        }
        var frame = window.frame
        if frame.width > visible.width {
            frame.size.width = visible.width
        }
        if frame.height > visible.height {
            frame.size.height = visible.height
        }
        frame.origin.x = visible.origin.x + floor((visible.width - frame.width) / 2.0)
        frame.origin.y = visible.origin.y + floor((visible.height - frame.height) / 2.0)
        window.setFrame(frame, display: false)
    }

    // MARK: - Menu Actions & JS Bridge

    private func evalHubJS(_ script: String) {
        DispatchQueue.main.async {
            self.webView?.evaluateJavaScript(script, completionHandler: nil)
        }
    }

    private func clearWebCacheAndRun(_ completion: @escaping () -> Void) {
        let cacheTypes: Set<String> = [
            WKWebsiteDataTypeDiskCache,
            WKWebsiteDataTypeMemoryCache
        ]
        WKWebsiteDataStore.default().removeData(ofTypes: cacheTypes, modifiedSince: .distantPast) {
            DispatchQueue.main.async {
                completion()
            }
        }
    }

    @objc private func reloadWeb() {
        clearWebCacheAndRun {
            self.webView.reloadFromOrigin()
        }
    }

    @objc private func forceRefreshQuotas() {
        evalHubJS("if (window.hubApp && window.hubApp.refresh) { window.hubApp.refresh(); } else { document.getElementById('btn-refresh-all')?.click(); }")
    }

    @objc private func focusSearch() {
        evalHubJS("if (window.hubApp && window.hubApp.focusSearch) { window.hubApp.focusSearch(); } else { const el = document.getElementById('search-input'); if (el) { el.focus(); el.select(); } }")
    }

    @objc private func openSettings() {
        evalHubJS("if (window.hubApp && window.hubApp.openSettings) { window.hubApp.openSettings(); } else { document.getElementById('btn-settings')?.click(); }")
    }

    @objc private func toggleMask() {
        evalHubJS("if (window.hubApp && window.hubApp.toggleMask) { window.hubApp.toggleMask(); } else { document.getElementById('btn-mask-toggle')?.click(); }")
    }

    @objc private func openHelp() {
        evalHubJS("if (window.hubApp && window.hubApp.openHelp) { window.hubApp.openHelp(); } else { window.dispatchEvent(new KeyboardEvent('keydown', { key: '?' })); }")
    }

    @objc private func zoomReset() {
        webView.pageZoom = 1.0
    }

    @objc private func zoomIn() {
        webView.pageZoom = min(1.5, webView.pageZoom + 0.1)
    }

    @objc private func zoomOut() {
        webView.pageZoom = max(0.8, webView.pageZoom - 0.1)
    }

    // Adaptive vertical window height while strictly preserving locked 640px width
    private func applyAdaptiveContentHeight(_ requestedHeight: CGFloat, centerIfInitial: Bool = false) {
        let maxH = maxVisibleContentHeight()
        let clampedH = max(minContentSize.height, min(maxH, ceil(requestedHeight)))
        window.contentMaxSize = NSSize(width: fixedContentWidth, height: maxH)
        let currentContentH = window.contentRect(forFrameRect: window.frame).height
        if abs(currentContentH - clampedH) < 1.0 && !centerIfInitial {
            return
        }
        let oldFrame = window.frame
        let targetFrameSize = window.frameRect(forContentRect: NSRect(x: 0, y: 0, width: fixedContentWidth, height: clampedH)).size
        var newFrame = NSRect(
            x: oldFrame.origin.x,
            y: oldFrame.origin.y + (oldFrame.height - targetFrameSize.height),
            width: fixedFrameWidth,
            height: targetFrameSize.height
        )
        if let visible = (window.screen ?? NSScreen.main)?.visibleFrame {
            if centerIfInitial {
                newFrame.origin.x = visible.origin.x + floor((visible.width - newFrame.width) / 2.0)
                newFrame.origin.y = visible.origin.y + floor((visible.height - newFrame.height) / 2.0)
            } else {
                if newFrame.origin.y < visible.origin.y {
                    newFrame.origin.y = visible.origin.y
                }
                if newFrame.maxY > visible.maxY {
                    newFrame.origin.y = visible.maxY - newFrame.height
                }
            }
        }
        window.setFrame(newFrame, display: true, animate: false)
    }

    // MARK: - WKScriptMessageHandler (Theme & Adaptive Height Sync)

    func userContentController(_ userContentController: WKUserContentController, didReceive message: WKScriptMessage) {
        if message.name == "hubResize" {
            let rawH: CGFloat? = (message.body as? NSNumber).map { CGFloat($0.doubleValue) }
            guard let targetH = rawH, targetH.isFinite, targetH > 200 else { return }
            DispatchQueue.main.async {
                self.applyAdaptiveContentHeight(targetH, centerIfInitial: false)
            }
            return
        }
        guard message.name == "hubTheme" else { return }
        let mode = (message.body as? String)?.lowercased() ?? "auto"
        DispatchQueue.main.async {
            switch mode {
            case "dark":
                self.window.appearance = NSAppearance(named: .darkAqua)
                self.applyWindowBackground(isDark: true)
            case "light":
                self.window.appearance = NSAppearance(named: .aqua)
                self.applyWindowBackground(isDark: false)
            default:
                self.window.appearance = nil
                self.applyWindowBackground(isDark: self.isEffectiveDark(NSApp.effectiveAppearance))
            }
        }
    }

    // MARK: - WKUIDelegate & WKNavigationDelegate

    private func isLocalHubURL(_ url: URL) -> Bool {
        guard let scheme = url.scheme?.lowercased() else { return false }
        if scheme == "about" || scheme == "blob" || scheme == "data" {
            return true
        }
        guard scheme == "http" || scheme == "https" else { return false }
        let host = url.host?.lowercased() ?? ""
        return host == "127.0.0.1" || host == "localhost"
    }

    func webView(
        _ webView: WKWebView,
        createWebViewWith configuration: WKWebViewConfiguration,
        for navigationAction: WKNavigationAction,
        windowFeatures: WKWindowFeatures
    ) -> WKWebView? {
        if let url = navigationAction.request.url,
           let scheme = url.scheme?.lowercased(),
           scheme == "http" || scheme == "https" {
            NSWorkspace.shared.open(url)
        }
        return nil
    }

    func webView(
        _ webView: WKWebView,
        decidePolicyFor navigationAction: WKNavigationAction,
        decisionHandler: @escaping (WKNavigationActionPolicy) -> Void
    ) {
        if let url = navigationAction.request.url, !isLocalHubURL(url) {
            if let scheme = url.scheme?.lowercased(), scheme == "http" || scheme == "https" {
                NSWorkspace.shared.open(url)
            }
            decisionHandler(.cancel)
            return
        }
        if #available(macOS 11.3, *), navigationAction.shouldPerformDownload {
            decisionHandler(.download)
            return
        }
        decisionHandler(.allow)
    }

    func webView(
        _ webView: WKWebView,
        decidePolicyFor navigationResponse: WKNavigationResponse,
        decisionHandler: @escaping (WKNavigationResponsePolicy) -> Void
    ) {
        if #available(macOS 11.3, *), !navigationResponse.canShowMIMEType {
            decisionHandler(.download)
            return
        }
        decisionHandler(.allow)
    }

    @available(macOS 11.3, *)
    func webView(_ webView: WKWebView, navigationAction: WKNavigationAction, didBecome download: WKDownload) {
        download.delegate = self
    }

    @available(macOS 11.3, *)
    func webView(_ webView: WKWebView, navigationResponse: WKNavigationResponse, didBecome download: WKDownload) {
        download.delegate = self
    }

    func webView(_ webView: WKWebView, didFinish navigation: WKNavigation!) {
        guard let outPath = screenshotPath else { return }
        screenshotPath = nil
        DispatchQueue.main.asyncAfter(deadline: .now() + 0.45) {
            let snapConfig = WKSnapshotConfiguration()
            snapConfig.rect = self.webView.bounds
            self.webView.takeSnapshot(with: snapConfig) { image, error in
                if let image = image,
                   let tiff = image.tiffRepresentation,
                   let rep = NSBitmapImageRep(data: tiff),
                   let png = rep.representation(using: .png, properties: [:]) {
                    try? png.write(to: URL(fileURLWithPath: outPath))
                } else if let error = error {
                    NSLog("WKWebView snapshot failed: \(error)")
                }
                NSApp.terminate(nil)
            }
        }
    }

    // MARK: - Backend Lifecycle

    private func resolvePythonBinary(home: String) -> String {
        let candidates = [
            "\(home)/.local/bin/python3.14",
            "/usr/local/bin/python3",
            "/opt/homebrew/bin/python3",
            "/opt/homebrew/opt/python@3.13/libexec/bin/python3",
            "/usr/bin/python3",
        ]
        for path in candidates {
            if FileManager.default.isExecutableFile(atPath: path) {
                return path
            }
        }
        return "/usr/bin/python3"
    }

    private func isPortListening() -> Bool {
        let proc = Process()
        proc.executableURL = URL(fileURLWithPath: "/usr/sbin/lsof")
        proc.arguments = ["-nP", "-iTCP:18088", "-sTCP:LISTEN"]
        proc.standardOutput = FileHandle.nullDevice
        proc.standardError = FileHandle.nullDevice
        do {
            try proc.run()
            proc.waitUntilExit()
            return proc.terminationStatus == 0
        } catch {
            return false
        }
    }

    private func startBackendAndLoad() {
        DispatchQueue.global(qos: .userInitiated).async {
            let home = NSHomeDirectory()
            if !self.isPortListening() {
                let daemonLabel = "com.dunova.antigravity-hub.daemon"
                let plistPath = "\(home)/Library/LaunchAgents/\(daemonLabel).plist"
                var startedByLaunchd = false
                if FileManager.default.fileExists(atPath: plistPath) {
                    let uid = getuid()
                    let target = "gui/\(uid)/\(daemonLabel)"
                    let kick = Process()
                    kick.executableURL = URL(fileURLWithPath: "/bin/launchctl")
                    kick.arguments = ["kickstart", target]
                    kick.standardOutput = FileHandle.nullDevice
                    kick.standardError = FileHandle.nullDevice
                    try? kick.run()
                    kick.waitUntilExit()
                    if kick.terminationStatus != 0 {
                        let boot = Process()
                        boot.executableURL = URL(fileURLWithPath: "/bin/launchctl")
                        boot.arguments = ["bootstrap", "gui/\(uid)", plistPath]
                        boot.standardOutput = FileHandle.nullDevice
                        boot.standardError = FileHandle.nullDevice
                        try? boot.run()
                        boot.waitUntilExit()
                        startedByLaunchd = (boot.terminationStatus == 0)
                    } else {
                        startedByLaunchd = true
                    }
                }
                if !startedByLaunchd {
                    let pythonBin = self.resolvePythonBinary(home: home)
                    let startScript = "\(home)/Projects/antigravity-hub/start_hub.py"
                    let logDir = "\(home)/Library/Logs"
                    let logPath = "\(logDir)/antigravity-hub.log"
                    try? FileManager.default.createDirectory(atPath: logDir, withIntermediateDirectories: true)
                    if !FileManager.default.fileExists(atPath: logPath) {
                        FileManager.default.createFile(atPath: logPath, contents: nil)
                    }

                    let proc = Process()
                    proc.executableURL = URL(fileURLWithPath: pythonBin)
                    proc.arguments = [startScript, "--port", "18088"]
                    proc.currentDirectoryURL = URL(fileURLWithPath: "\(home)/Projects/antigravity-hub")

                    var env = ProcessInfo.processInfo.environment
                    env["PYTHONUNBUFFERED"] = "1"
                    env["ANTIGRAVITY_HUB_DIR"] = "\(home)/.antigravity_hub"
                    env["PATH"] = "\(home)/.local/bin:/opt/homebrew/bin:/usr/local/bin:/usr/bin:/bin"
                    proc.environment = env

                    if let logHandle = FileHandle(forWritingAtPath: logPath) {
                        logHandle.seekToEndOfFile()
                        proc.standardOutput = logHandle
                        proc.standardError = logHandle
                    }
                    do {
                        try proc.run()
                        self.backendProcess = proc
                    } catch {
                        NSLog("Failed to spawn Antigravity Hub backend: \(error)")
                    }
                }
            }

            let statusURL = URL(string: "http://127.0.0.1:18088/api/status")!
            var initialAccountCount: Int? = nil
            for _ in 0..<24 {
                if let data = try? Data(contentsOf: statusURL) {
                    if let obj = try? JSONSerialization.jsonObject(with: data) as? [String: Any],
                       let accs = obj["accounts"] as? [String: Any] {
                        initialAccountCount = accs.count
                    }
                    break
                }
                Thread.sleep(forTimeInterval: 0.25)
            }
            DispatchQueue.main.async {
                if let cnt = initialAccountCount, cnt > 0 {
                    let rows = max(9, min(20, cnt))
                    let targetH = CGFloat(154 + rows * 38)
                    self.applyAdaptiveContentHeight(targetH, centerIfInitial: true)
                }
                var loadURL = self.hubURL
                if (self.forcedTheme != nil || self.forcedModal != nil),
                   var comps = URLComponents(url: self.hubURL, resolvingAgainstBaseURL: false) {
                    var qItems: [URLQueryItem] = []
                    if let theme = self.forcedTheme {
                        qItems.append(URLQueryItem(name: "theme", value: theme))
                    }
                    if let modal = self.forcedModal {
                        qItems.append(URLQueryItem(name: "modal", value: modal))
                    }
                    comps.queryItems = qItems
                    if let u = comps.url {
                        loadURL = u
                    }
                }
                let req = URLRequest(
                    url: loadURL,
                    cachePolicy: .reloadIgnoringLocalCacheData,
                    timeoutInterval: 15.0
                )
                self.clearWebCacheAndRun {
                    self.webView.load(req)
                }
            }
        }
    }

    // Only terminate the backend process spawned by this app instance.
    // Never pkill external headless start_hub.py daemons (e.g. on Mac 02).
    private func teardownOwnedBackendProcess() {
        guard let proc = backendProcess else { return }
        if proc.isRunning {
            let pid = proc.processIdentifier
            proc.terminate()
            let deadline = Date().addingTimeInterval(1.0)
            while proc.isRunning && Date() < deadline {
                Thread.sleep(forTimeInterval: 0.05)
            }
            if proc.isRunning {
                kill(pid, SIGKILL)
            }
        }
        backendProcess = nil
    }
}

@available(macOS 11.3, *)
extension AppDelegate: WKDownloadDelegate {
    func download(
        _ download: WKDownload,
        decideDestinationUsing response: URLResponse,
        suggestedFilename: String,
        completionHandler: @escaping (URL?) -> Void
    ) {
        DispatchQueue.main.async {
            let panel = NSSavePanel()
            panel.nameFieldStringValue = suggestedFilename.isEmpty ? "antigravity_export.json" : suggestedFilename
            panel.canCreateDirectories = true
            panel.beginSheetModal(for: self.window) { result in
                completionHandler(result == .OK ? panel.url : nil)
            }
        }
    }
}

let app = NSApplication.shared
let delegate = AppDelegate()
app.delegate = delegate
app.setActivationPolicy(.regular)
app.run()
