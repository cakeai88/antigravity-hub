import Cocoa
import WebKit
import Darwin

final class WeakScriptMessageHandler: NSObject, WKScriptMessageHandler {
    weak var target: WKScriptMessageHandler?

    init(target: WKScriptMessageHandler) {
        self.target = target
        super.init()
    }

    func userContentController(_ userContentController: WKUserContentController, didReceive message: WKScriptMessage) {
        target?.userContentController(userContentController, didReceive: message)
    }
}

final class AppDelegate: NSObject, NSApplicationDelegate, NSWindowDelegate, WKNavigationDelegate, WKUIDelegate, WKScriptMessageHandler {
    private var window: NSWindow!
    private var webView: WKWebView!
    private let lifecycleQueue = DispatchQueue(label: "com.antigravity-hub.lifecycle")
    private let backendProcessLock = NSLock()
    private var backendProcess: Process?
    private var keepDaemonMenuItem: NSMenuItem?
    private let hubURL = URL(string: "http://127.0.0.1:18088")!
    private let daemonLabel = "com.dunova.antigravity-hub.daemon"

    // Main-thread only bounded auto-reload state for WKWebView recovery
    private var webRecoveryTimestamps: [Date] = []
    private var webRecoveryWorkItem: DispatchWorkItem?
    private let maxWebRecoveryAttempts = 3
    private let webRecoveryWindowSeconds: TimeInterval = 30.0
    private let webRecoveryBackoffs: [TimeInterval] = [0.5, 1.5, 3.0]

    private let defaultContentWidth: CGFloat = 584.0
    private let minBaseContentWidth: CGFloat = 568.0
    private let maxBaseContentWidth: CGFloat = 820.0
    private let defaultContentSize = NSSize(width: 584, height: 766)
    private let minContentSize = NSSize(width: 568, height: 496)
    private var baseContentWidth: CGFloat = 584.0
    private var isAdjustingWindowProgrammatically = false
    private let darkTitlebarColor = NSColor(srgbRed: 0x12 / 255.0, green: 0x22 / 255.0, blue: 0x1D / 255.0, alpha: 1.0)
    private let lightTitlebarColor = NSColor(srgbRed: 0xFF / 255.0, green: 0xFF / 255.0, blue: 0xFF / 255.0, alpha: 1.0)
    private var screenshotPath: String?
    private var forcedTheme: String?
    private var forcedModal: String?

    private enum HubProbeResult {
        case notRunning
        case healthy(version: String?, accountCount: Int?)
        case legacyVersion(accountCount: Int?)
        case unresponsiveHub(pid: Int32)
        case foreignPortOccupant
    }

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
        NotificationCenter.default.removeObserver(self)
        webRecoveryWorkItem?.cancel()
        webRecoveryWorkItem = nil
        if let ucc = webView?.configuration.userContentController {
            ucc.removeScriptMessageHandler(forName: "hubTheme")
            ucc.removeScriptMessageHandler(forName: "hubResize")
            ucc.removeScriptMessageHandler(forName: "hubDiagAction")
        }
        teardownOwnedBackendProcess()
    }

    private func launchAgentPlistPath(home: String = NSHomeDirectory()) -> String {
        return "\(home)/Library/LaunchAgents/\(daemonLabel).plist"
    }

    private func isLaunchAgentInstalled() -> Bool {
        return FileManager.default.fileExists(atPath: launchAgentPlistPath())
    }

    private func refreshKeepDaemonMenuState() {
        DispatchQueue.main.async {
            self.keepDaemonMenuItem?.state = self.isLaunchAgentInstalled() ? .on : .off
        }
    }

    private func setupMenu() {
        let mainMenu = NSMenu()

        let appItem = NSMenuItem()
        mainMenu.addItem(appItem)
        let appMenu = NSMenu()
        appMenu.addItem(withTitle: "Settings...", action: #selector(openSettings), keyEquivalent: ",")
        let daemonItem = NSMenuItem(
            title: "Keep Daemon Running at Login",
            action: #selector(toggleKeepDaemonAtLogin(_:)),
            keyEquivalent: ""
        )
        daemonItem.target = self
        daemonItem.state = isLaunchAgentInstalled() ? .on : .off
        keepDaemonMenuItem = daemonItem
        appMenu.addItem(daemonItem)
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
        updateWindowSizeConstraints()
        window.setContentSize(initialSize)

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
        baseContentWidth = max(
            minBaseContentWidth,
            min(maxBaseContentWidth, window.contentRect(forFrameRect: window.frame).width)
        )

        let config = WKWebViewConfiguration()
        config.preferences.javaScriptCanOpenWindowsAutomatically = true
        config.userContentController.addUserScript(makeNativeHostUserScript())
        let weakHandler = WeakScriptMessageHandler(target: self)
        config.userContentController.add(weakHandler, name: "hubTheme")
        config.userContentController.add(weakHandler, name: "hubResize")
        config.userContentController.add(weakHandler, name: "hubDiagAction")

        webView = WKWebView(frame: rect, configuration: config)
        webView.navigationDelegate = self
        webView.uiDelegate = self
        webView.setValue(false, forKey: "drawsBackground")
        webView.autoresizingMask = [.width, .height]

        NotificationCenter.default.addObserver(
            self,
            selector: #selector(handlePreferredScrollerStyleChanged(_:)),
            name: NSScroller.preferredScrollerStyleDidChangeNotification,
            object: nil
        )

        window.contentView = webView
        window.makeKeyAndOrderFront(nil)
        NSApp.activate(ignoringOtherApps: true)
    }

    private func macOSScrollerMetadata() -> (style: String, widthPx: Int) {
        let style = NSScroller.preferredScrollerStyle == .legacy ? "legacy" : "overlay"
        let rawWidth = NSScroller.scrollerWidth(for: .regular, scrollerStyle: .legacy)
        let widthPx = max(1, Int(ceil(rawWidth)))
        return (style, widthPx)
    }

    private func buildNativeHostJS(triggerSync: Bool) -> String {
        let meta = macOSScrollerMetadata()
        let syncSnippet = triggerSync
            ? "if (window.hubApp && window.hubApp.syncScrollbarGutter) { window.hubApp.syncScrollbarGutter(); }"
            : ""
        return """
        (function() {
            var applyHostMeta = function() {
                var root = document.documentElement;
                if (!root) return false;
                root.dataset.nativeApp = 'macos';
                root.style.setProperty('--ag-macos-scroller-style', '\(meta.style)');
                root.style.setProperty('--ag-macos-scroller-width', '\(meta.widthPx)px');
                return true;
            };
            if (!applyHostMeta()) {
                document.addEventListener('DOMContentLoaded', applyHostMeta, { once: true });
            }
            \(syncSnippet)
        })();
        """
    }

    private func makeNativeHostUserScript() -> WKUserScript {
        return WKUserScript(
            source: buildNativeHostJS(triggerSync: false),
            injectionTime: .atDocumentStart,
            forMainFrameOnly: true
        )
    }

    @objc private func handlePreferredScrollerStyleChanged(_ notification: Notification) {
        DispatchQueue.main.async {
            guard let wv = self.webView else { return }
            let ucc = wv.configuration.userContentController
            ucc.removeAllUserScripts()
            ucc.addUserScript(self.makeNativeHostUserScript())
            wv.evaluateJavaScript(self.buildNativeHostJS(triggerSync: true), completionHandler: nil)
        }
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

    private func currentZoomScale() -> CGFloat {
        guard let wv = webView else { return 1.0 }
        return max(1.0, wv.pageZoom)
    }

    private func horizontalFrameChromeWidth() -> CGFloat {
        guard let win = window else { return 0.0 }
        let delta = win.frameRect(forContentRect: NSRect(x: 0, y: 0, width: 100, height: 100)).width - 100.0
        return max(0.0, delta)
    }

    private func maxVisibleContentWidth() -> CGFloat {
        guard let visible = (window?.screen ?? NSScreen.main)?.visibleFrame else {
            return maxBaseContentWidth
        }
        return max(320.0, floor(visible.width - horizontalFrameChromeWidth()))
    }

    private func currentMinContentWidth() -> CGFloat {
        let scaled = ceil(minBaseContentWidth * currentZoomScale())
        return min(scaled, maxVisibleContentWidth())
    }

    private func currentMaxContentWidth() -> CGFloat {
        let minW = currentMinContentWidth()
        let scaled = ceil(maxBaseContentWidth * currentZoomScale())
        return max(minW, min(scaled, maxVisibleContentWidth()))
    }

    private func frameWidth(forContentWidth contentWidth: CGFloat) -> CGFloat {
        guard let win = window else { return contentWidth }
        return win.frameRect(forContentRect: NSRect(x: 0, y: 0, width: contentWidth, height: minContentSize.height)).width
    }

    private func currentMinFrameWidth() -> CGFloat {
        return frameWidth(forContentWidth: currentMinContentWidth())
    }

    private func currentMaxFrameWidth() -> CGFloat {
        return frameWidth(forContentWidth: currentMaxContentWidth())
    }

    private func updateWindowSizeConstraints() {
        guard let win = window else { return }
        win.contentMinSize = NSSize(width: currentMinContentWidth(), height: minContentSize.height)
        win.contentMaxSize = NSSize(width: currentMaxContentWidth(), height: maxVisibleContentHeight())
    }

    private func maxVisibleContentHeight() -> CGFloat {
        guard let visible = (window?.screen ?? NSScreen.main)?.visibleFrame else {
            return 920.0
        }
        let titleBarHeight = actualTitleBarHeight()
        return max(minContentSize.height, visible.height - titleBarHeight - 12.0)
    }

    private func readLocalPageSizeSetting() -> Int {
        let home = NSHomeDirectory()
        let path = "\(home)/.antigravity_hub/data/hub_settings.json"
        if let data = FileManager.default.contents(atPath: path),
           let obj = try? JSONSerialization.jsonObject(with: data) as? [String: Any] {
            if let num = obj["page_size"] as? NSNumber {
                let v = num.intValue
                if v == 10 || v == 15 || v == 20 {
                    return v
                }
            }
        }
        return 20
    }

    private func preferredContentHeight(forAccountCount count: Int, pageSize: Int = 20) -> CGFloat {
        let clampedPage = (pageSize == 10 || pageSize == 15 || pageSize == 20) ? pageSize : 20
        let rows = max(9, min(clampedPage, count))
        return CGFloat(158 + rows * 38)
    }

    private func clampedInitialContentSize() -> NSSize {
        let preferredH: CGFloat
        let pageSize = readLocalPageSizeSetting()
        if let cnt = readLocalAccountCount() {
            preferredH = preferredContentHeight(forAccountCount: cnt, pageSize: pageSize)
        } else {
            preferredH = preferredContentHeight(forAccountCount: 15, pageSize: pageSize)
        }
        guard let visible = NSScreen.main?.visibleFrame else {
            return NSSize(width: defaultContentWidth, height: preferredH)
        }
        let maxW = max(320.0, floor(visible.width))
        let maxH = max(minContentSize.height, visible.height - 32.0 - 16.0)
        return NSSize(
            width: min(defaultContentWidth, maxW),
            height: min(preferredH, maxH)
        )
    }

    func windowWillResize(_ sender: NSWindow, to frameSize: NSSize) -> NSSize {
        let clampedW = max(currentMinFrameWidth(), min(currentMaxFrameWidth(), frameSize.width))
        return NSSize(width: clampedW, height: frameSize.height)
    }

    func windowDidResize(_ notification: Notification) {
        guard !isAdjustingWindowProgrammatically, let win = window else { return }
        let contentW = win.contentRect(forFrameRect: win.frame).width
        let unzoomed = contentW / currentZoomScale()
        baseContentWidth = max(minBaseContentWidth, min(maxBaseContentWidth, unzoomed))
    }

    func windowDidChangeScreen(_ notification: Notification) {
        updateWindowSizeConstraints()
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
        isAdjustingWindowProgrammatically = true
        window.setFrame(frame, display: false)
        isAdjustingWindowProgrammatically = false
    }

    // MARK: - Menu Actions & LaunchAgent Management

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

    private func isBundleInAllowedApplicationsPath(home: String) -> Bool {
        let bundlePath = Bundle.main.bundlePath
        if bundlePath.contains("/AppTranslocation/") || bundlePath.hasPrefix("/Volumes/") {
            return false
        }
        return bundlePath.hasPrefix("/Applications/") || bundlePath.hasPrefix("\(home)/Applications/")
    }

    private func showAlert(title: String, message: String, style: NSAlert.Style = .informational) {
        DispatchQueue.main.async {
            let alert = NSAlert()
            alert.alertStyle = style
            alert.messageText = title
            alert.informativeText = message
            alert.addButton(withTitle: "OK")
            if let win = self.window {
                alert.beginSheetModal(for: win, completionHandler: nil)
            } else {
                alert.runModal()
            }
        }
    }

    @discardableResult
    private func runLaunchctl(_ arguments: [String]) -> Int32 {
        let proc = Process()
        proc.executableURL = URL(fileURLWithPath: "/bin/launchctl")
        proc.arguments = arguments
        proc.standardOutput = FileHandle.nullDevice
        proc.standardError = FileHandle.nullDevice
        do {
            try proc.run()
            proc.waitUntilExit()
            return proc.terminationStatus
        } catch {
            return -1
        }
    }

    private func buildBackendEnvironment(home: String) -> [String: String] {
        return [
            "PYTHONUNBUFFERED": "1",
            "PYTHONNOUSERSITE": "1",
            "PYTHONDONTWRITEBYTECODE": "1",
            "SSL_CERT_FILE": "/etc/ssl/cert.pem",
            "ANTIGRAVITY_HUB_DIR": "\(home)/.antigravity_hub",
            "PATH": "\(home)/.local/bin:/opt/homebrew/bin:/usr/local/bin:/usr/bin:/bin",
        ]
    }

    private func writeLaunchAgentPlist(home: String, pythonBin: String, backendDir: String) throws -> String {
        let plistDir = "\(home)/Library/LaunchAgents"
        let logDir = "\(home)/Library/Logs"
        let logPath = "\(logDir)/antigravity-hub.log"
        let plistPath = launchAgentPlistPath(home: home)
        let startScript = "\(backendDir)/start_hub.py"

        try FileManager.default.createDirectory(atPath: plistDir, withIntermediateDirectories: true)
        try FileManager.default.createDirectory(atPath: logDir, withIntermediateDirectories: true)
        if !FileManager.default.fileExists(atPath: logPath) {
            FileManager.default.createFile(atPath: logPath, contents: nil)
        }

        let plistDict: [String: Any] = [
            "Label": daemonLabel,
            "ProgramArguments": [pythonBin, startScript, "--port", "18088"],
            "WorkingDirectory": backendDir,
            "EnvironmentVariables": buildBackendEnvironment(home: home),
            "LimitLoadToSessionType": ["Aqua"],
            "SoftResourceLimits": ["NumberOfFiles": 8192],
            "RunAtLoad": true,
            "KeepAlive": true,
            "ThrottleInterval": 3,
            "StandardOutPath": logPath,
            "StandardErrorPath": logPath,
        ]
        let xmlData = try PropertyListSerialization.data(
            fromPropertyList: plistDict,
            format: .xml,
            options: 0
        )
        try xmlData.write(to: URL(fileURLWithPath: plistPath), options: .atomic)
        return plistPath
    }

    @discardableResult
    private func waitForPortRelease(timeout: TimeInterval = 5.0) -> Bool {
        let deadline = Date().addingTimeInterval(timeout)
        while Date() < deadline {
            if !isPortListening() {
                return true
            }
            Thread.sleep(forTimeInterval: 0.15)
        }
        return !isPortListening()
    }

    @discardableResult
    private func waitForLaunchAgentUnload(target: String, timeout: TimeInterval = 5.0) -> Bool {
        let deadline = Date().addingTimeInterval(timeout)
        while Date() < deadline {
            if !isPortListening() && runLaunchctl(["print", target]) != 0 {
                return true
            }
            Thread.sleep(forTimeInterval: 0.15)
        }
        return !isPortListening() && runLaunchctl(["print", target]) != 0
    }

    private func installAndStartLaunchAgent(home: String, pythonBin: String, backendDir: String) -> Bool {
        let uid = getuid()
        let domain = "gui/\(uid)"
        let target = "\(domain)/\(daemonLabel)"

        teardownOwnedBackendProcess()

        do {
            let plistPath = try writeLaunchAgentPlist(home: home, pythonBin: pythonBin, backendDir: backendDir)
            _ = runLaunchctl(["bootout", target])
            _ = waitForLaunchAgentUnload(target: target, timeout: 5.0)
            var bootStatus = runLaunchctl(["bootstrap", domain, plistPath])
            if bootStatus != 0 && runLaunchctl(["print", target]) != 0 {
                Thread.sleep(forTimeInterval: 0.35)
                bootStatus = runLaunchctl(["bootstrap", domain, plistPath])
            }
            guard bootStatus == 0 || runLaunchctl(["print", target]) == 0 else {
                return false
            }
            let kickStatus = runLaunchctl(["kickstart", "-k", target])
            return bootStatus == 0 || kickStatus == 0 || runLaunchctl(["print", target]) == 0
        } catch {
            NSLog("Failed to write LaunchAgent plist: \(error)")
            return false
        }
    }

    private func uninstallLaunchAgent(home: String) {
        let uid = getuid()
        let target = "gui/\(uid)/\(daemonLabel)"
        _ = runLaunchctl(["bootout", target])
        _ = waitForPortRelease(timeout: 5.0)
        try? FileManager.default.removeItem(atPath: launchAgentPlistPath(home: home))
    }

    @objc private func toggleKeepDaemonAtLogin(_ sender: NSMenuItem) {
        let home = NSHomeDirectory()
        if isLaunchAgentInstalled() {
            lifecycleQueue.async {
                self.uninstallLaunchAgent(home: home)
                self.refreshKeepDaemonMenuState()
            }
            return
        }

        if !isBundleInAllowedApplicationsPath(home: home) {
            showAlert(
                title: "Move Antigravity Hub to Applications",
                message: "Drag Antigravity Hub.app into /Applications (or ~/Applications) and reopen it before enabling login background daemon startup.",
                style: .warning
            )
            refreshKeepDaemonMenuState()
            return
        }

        guard let backendDir = resolveBackendDir(home: home),
              let pythonBin = resolvePythonBinary(home: home) else {
            showAlert(
                title: "Runtime Not Found",
                message: "Unable to locate the bundled Python runtime or backend scripts inside Antigravity Hub.app.",
                style: .critical
            )
            refreshKeepDaemonMenuState()
            return
        }

        lifecycleQueue.async {
            let ok = self.installAndStartLaunchAgent(home: home, pythonBin: pythonBin, backendDir: backendDir)
            self.refreshKeepDaemonMenuState()
            if !ok {
                self.showAlert(
                    title: "LaunchAgent Setup Failed",
                    message: "Could not bootstrap the login daemon via launchctl. Check ~/Library/Logs/antigravity-hub.log for details.",
                    style: .warning
                )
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

    private func applyPageZoom(_ targetZoom: CGFloat) {
        guard let wv = webView else { return }
        let clampedZoom = max(0.8, min(1.5, round(targetZoom * 10.0) / 10.0))
        wv.pageZoom = clampedZoom
        updateWindowSizeConstraints()

        let minW = currentMinContentWidth()
        let maxW = currentMaxContentWidth()
        let targetContentW = max(minW, min(maxW, ceil(baseContentWidth * currentZoomScale())))
        let targetFrameW = frameWidth(forContentWidth: targetContentW)

        let oldFrame = window.frame
        if abs(oldFrame.width - targetFrameW) >= 1.0 {
            var newFrame = oldFrame
            let deltaW = targetFrameW - oldFrame.width
            newFrame.size.width = targetFrameW
            newFrame.origin.x = oldFrame.origin.x - floor(deltaW / 2.0)
            if let visible = (window.screen ?? NSScreen.main)?.visibleFrame {
                if newFrame.width > visible.width {
                    newFrame.size.width = visible.width
                }
                if newFrame.maxX > visible.maxX {
                    newFrame.origin.x = visible.maxX - newFrame.width
                }
                if newFrame.origin.x < visible.origin.x {
                    newFrame.origin.x = visible.origin.x
                }
            }
            isAdjustingWindowProgrammatically = true
            window.setFrame(newFrame, display: true, animate: false)
            isAdjustingWindowProgrammatically = false
        }

        evalHubJS("if (window.hubApp && window.hubApp.syncScrollbarGutter) { window.hubApp.syncScrollbarGutter(); }")
    }

    @objc private func zoomReset() {
        applyPageZoom(1.0)
    }

    @objc private func zoomIn() {
        guard let wv = webView else { return }
        applyPageZoom(wv.pageZoom + 0.1)
    }

    @objc private func zoomOut() {
        guard let wv = webView else { return }
        applyPageZoom(wv.pageZoom - 0.1)
    }

    // Adaptive vertical window height while preserving user window width within min and max bounds
    private func applyAdaptiveContentHeight(_ requestedHeight: CGFloat, centerIfInitial: Bool = false) {
        updateWindowSizeConstraints()
        let maxH = maxVisibleContentHeight()
        let clampedH = max(minContentSize.height, min(maxH, ceil(requestedHeight)))
        let oldFrame = window.frame
        let currentContentRect = window.contentRect(forFrameRect: oldFrame)
        let targetFrameW = max(currentMinFrameWidth(), min(currentMaxFrameWidth(), oldFrame.width))
        let widthChanged = abs(oldFrame.width - targetFrameW) >= 1.0
        let heightChanged = abs(currentContentRect.height - clampedH) >= 1.0
        if !heightChanged && !widthChanged && !centerIfInitial {
            return
        }
        let targetContentW = max(currentMinContentWidth(), min(currentMaxContentWidth(), currentContentRect.width))
        let targetFrameSize = window.frameRect(
            forContentRect: NSRect(x: 0, y: 0, width: targetContentW, height: clampedH)
        ).size
        var newFrame = NSRect(
            x: oldFrame.origin.x,
            y: oldFrame.origin.y + (oldFrame.height - targetFrameSize.height),
            width: targetFrameW,
            height: targetFrameSize.height
        )
        if let visible = (window.screen ?? NSScreen.main)?.visibleFrame {
            if centerIfInitial {
                newFrame.origin.x = visible.origin.x + floor((visible.width - newFrame.width) / 2.0)
                newFrame.origin.y = visible.origin.y + floor((visible.height - newFrame.height) / 2.0)
            } else {
                if widthChanged {
                    if newFrame.maxX > visible.maxX {
                        newFrame.origin.x = visible.maxX - newFrame.width
                    }
                    if newFrame.origin.x < visible.origin.x {
                        newFrame.origin.x = visible.origin.x
                    }
                }
                if newFrame.origin.y < visible.origin.y {
                    newFrame.origin.y = visible.origin.y
                }
                if newFrame.maxY > visible.maxY {
                    newFrame.origin.y = visible.maxY - newFrame.height
                }
            }
        }
        isAdjustingWindowProgrammatically = true
        window.setFrame(newFrame, display: true, animate: false)
        isAdjustingWindowProgrammatically = false
    }

    // MARK: - WKScriptMessageHandler (Theme, Adaptive Height, Diagnostics)

    private func openDaemonLogs() {
        let home = NSHomeDirectory()
        let launchdLog = "\(home)/Library/Logs/antigravity-hub.log"
        let serverLog = "\(home)/.antigravity_hub/logs/server.log"
        let targetPath: String
        if FileManager.default.fileExists(atPath: serverLog) {
            targetPath = serverLog
        } else {
            let logDir = "\(home)/Library/Logs"
            try? FileManager.default.createDirectory(atPath: logDir, withIntermediateDirectories: true)
            if !FileManager.default.fileExists(atPath: launchdLog) {
                FileManager.default.createFile(atPath: launchdLog, contents: nil)
            }
            targetPath = launchdLog
        }
        NSWorkspace.shared.open(URL(fileURLWithPath: targetPath))
    }

    func userContentController(_ userContentController: WKUserContentController, didReceive message: WKScriptMessage) {
        if message.name == "hubDiagAction" {
            let action = (message.body as? String) ?? ""
            DispatchQueue.main.async {
                if action == "openLogs" {
                    self.openDaemonLogs()
                } else if action == "restartHub" {
                    self.webRecoveryWorkItem?.cancel()
                    self.webRecoveryWorkItem = nil
                    self.webRecoveryTimestamps.removeAll()
                    self.lifecycleQueue.async {
                        if let pid = self.detectPort18088HubPid() {
                            self.terminateVerifiedHubPid(pid)
                            _ = self.waitForPortRelease(timeout: 5.0)
                        }
                        self.startBackendAndLoadOnLifecycleQueue()
                    }
                } else if action == "retry" {
                    self.webRecoveryWorkItem?.cancel()
                    self.webRecoveryWorkItem = nil
                    self.webRecoveryTimestamps.removeAll()
                    self.startBackendAndLoad()
                }
            }
            return
        }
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
        return host == "127.0.0.1" || host == "localhost" || host == "::1" || host == "[::1]"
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
        runOpenPanelWith parameters: WKOpenPanelParameters,
        initiatedByFrame frame: WKFrameInfo,
        completionHandler: @escaping ([URL]?) -> Void
    ) {
        let panel = NSOpenPanel()
        panel.canChooseFiles = true
        panel.canChooseDirectories = parameters.allowsDirectories
        panel.allowsMultipleSelection = parameters.allowsMultipleSelection
        panel.resolvesAliases = true
        panel.showsHiddenFiles = true
        panel.treatsFilePackagesAsDirectories = false

        let finish: (NSApplication.ModalResponse) -> Void = { response in
            if response == .OK {
                completionHandler(panel.urls)
            } else {
                completionHandler(nil)
            }
        }

        if let targetWindow = webView.window ?? self.window {
            panel.beginSheetModal(for: targetWindow, completionHandler: finish)
        } else {
            finish(panel.runModal())
        }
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

    private func buildHubLoadURL() -> URL {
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
        return loadURL
    }

    private func scheduleWebViewRecovery(reason: String, detail: String) {
        DispatchQueue.main.async { [weak self] in
            guard let self = self else { return }
            self.webRecoveryWorkItem?.cancel()
            self.webRecoveryWorkItem = nil

            let now = Date()
            self.webRecoveryTimestamps = self.webRecoveryTimestamps.filter {
                now.timeIntervalSince($0) <= self.webRecoveryWindowSeconds
            }

            if self.webRecoveryTimestamps.count >= self.maxWebRecoveryAttempts {
                self.renderDiagnosticPage(
                    title: "Dashboard View Interrupted",
                    summary: "Antigravity Hub paused automatic reloads after \(self.maxWebRecoveryAttempts) failures within \(Int(self.webRecoveryWindowSeconds))s to prevent a blank-screen loop.",
                    detail: "Last event: \(reason)\n\(detail)\n\nClick Restart Hub Daemon or Retry to reconnect.",
                    showRestartHub: true
                )
                return
            }

            let attemptIdx = self.webRecoveryTimestamps.count
            self.webRecoveryTimestamps.append(now)
            let delay = self.webRecoveryBackoffs[min(attemptIdx, self.webRecoveryBackoffs.count - 1)]
            NSLog("WKWebView recovery scheduled (attempt \(attemptIdx + 1)/\(self.maxWebRecoveryAttempts), delay=\(delay)s): \(reason)")

            let work = DispatchWorkItem { [weak self] in
                guard let self = self, let wv = self.webView else { return }
                let req = URLRequest(
                    url: self.buildHubLoadURL(),
                    cachePolicy: .reloadIgnoringLocalCacheData,
                    timeoutInterval: 15.0
                )
                wv.load(req)
            }
            self.webRecoveryWorkItem = work
            DispatchQueue.main.asyncAfter(deadline: .now() + delay, execute: work)
        }
    }

    func webViewWebContentProcessDidTerminate(_ webView: WKWebView) {
        scheduleWebViewRecovery(
            reason: "WebKit content process terminated",
            detail: "Endpoint: \(hubURL.absoluteString)"
        )
    }

    func webView(_ webView: WKWebView, didFail navigation: WKNavigation!, withError error: Error) {
        let nsErr = error as NSError
        if nsErr.domain == NSURLErrorDomain && nsErr.code == NSURLErrorCancelled {
            return
        }
        scheduleWebViewRecovery(
            reason: "Navigation failed (code \(nsErr.code))",
            detail: nsErr.localizedDescription
        )
    }

    func webView(_ webView: WKWebView, didFailProvisionalNavigation navigation: WKNavigation!, withError error: Error) {
        let nsErr = error as NSError
        if nsErr.domain == NSURLErrorDomain && nsErr.code == NSURLErrorCancelled {
            return
        }
        scheduleWebViewRecovery(
            reason: "Provisional navigation failed (code \(nsErr.code))",
            detail: nsErr.localizedDescription
        )
    }

    func webView(_ webView: WKWebView, didFinish navigation: WKNavigation!) {
        if let currentURL = webView.url, currentURL.scheme == "http" || currentURL.scheme == "https" {
            webRecoveryWorkItem?.cancel()
            webRecoveryWorkItem = nil
            webRecoveryTimestamps.removeAll()
        }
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

    // MARK: - Runtime & Backend Resolution

    private func hasXcodeCommandLineTools() -> Bool {
        if FileManager.default.isExecutableFile(atPath: "/Library/Developer/CommandLineTools/usr/bin/python3") {
            return true
        }
        let proc = Process()
        proc.executableURL = URL(fileURLWithPath: "/usr/bin/xcode-select")
        proc.arguments = ["-p"]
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

    private func resolveBackendDir(home: String) -> String? {
        var candidates: [String] = []
        if let resURL = Bundle.main.resourceURL {
            candidates.append(resURL.appendingPathComponent("backend").path)
        }
        if let envRepo = ProcessInfo.processInfo.environment["ANTIGRAVITY_HUB_REPO"], !envRepo.isEmpty {
            candidates.append(envRepo)
        }
        candidates.append("\(home)/Projects/antigravity-hub")

        for dir in candidates {
            let script = "\(dir)/start_hub.py"
            if FileManager.default.fileExists(atPath: script) {
                return dir
            }
        }
        return nil
    }

    private func resolvePythonBinary(home: String) -> String? {
        let bundledResPython = Bundle.main.bundleURL
            .appendingPathComponent("Contents/Resources/python/bin/python3").path
        let bundledFwPython = Bundle.main.bundleURL
            .appendingPathComponent("Contents/Frameworks/python/bin/python3").path
        var candidates = [
            bundledResPython,
            bundledFwPython,
            "/opt/homebrew/bin/python3",
            "/usr/local/bin/python3",
            "\(home)/.local/bin/python3.14",
            "\(home)/.local/bin/python3",
            "/opt/homebrew/opt/python@3.13/libexec/bin/python3",
        ]
        if hasXcodeCommandLineTools() {
            candidates.append("/usr/bin/python3")
        }
        for path in candidates {
            if FileManager.default.isExecutableFile(atPath: path) {
                return path
            }
        }
        return nil
    }

    private func expectedAppVersion() -> String? {
        if let ver = Bundle.main.infoDictionary?["CFBundleShortVersionString"] as? String {
            let trimmed = ver.trimmingCharacters(in: .whitespacesAndNewlines)
            if !trimmed.isEmpty {
                return trimmed
            }
        }
        return nil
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

    private func fetchLocalEndpoint(_ path: String, timeout: TimeInterval = 1.5) -> (Int, Data?) {
        guard let url = URL(string: "http://127.0.0.1:18088\(path)") else {
            return (0, nil)
        }
        var req = URLRequest(url: url, cachePolicy: .reloadIgnoringLocalCacheData, timeoutInterval: timeout)
        req.httpMethod = "GET"

        let sem = DispatchSemaphore(value: 0)
        var statusCode = 0
        var bodyData: Data? = nil
        let task = URLSession.shared.dataTask(with: req) { data, response, _ in
            if let http = response as? HTTPURLResponse {
                statusCode = http.statusCode
            }
            bodyData = data
            sem.signal()
        }
        task.resume()
        _ = sem.wait(timeout: .now() + timeout + 0.5)
        return (statusCode, bodyData)
    }

    private func runCommandCapture(_ executablePath: String, _ arguments: [String]) -> String {
        let proc = Process()
        proc.executableURL = URL(fileURLWithPath: executablePath)
        proc.arguments = arguments
        let outPipe = Pipe()
        proc.standardOutput = outPipe
        proc.standardError = FileHandle.nullDevice
        do {
            try proc.run()
            try? outPipe.fileHandleForWriting.close()
            let data = (try? outPipe.fileHandleForReading.readToEnd()) ?? Data()
            try? outPipe.fileHandleForReading.close()
            proc.waitUntilExit()
            return String(data: data, encoding: .utf8) ?? ""
        } catch {
            try? outPipe.fileHandleForWriting.close()
            try? outPipe.fileHandleForReading.close()
            return ""
        }
    }

    private func isVerifiedHubDaemonPid(_ pid: Int32) -> Bool {
        guard pid > 1 else { return false }
        let cmdline = runCommandCapture("/bin/ps", ["-o", "args=", "-p", "\(pid)"])
            .trimmingCharacters(in: .whitespacesAndNewlines)
        return cmdline.contains("start_hub.py") && cmdline.contains("18088")
    }

    private func detectPort18088HubPid() -> Int32? {
        let out = runCommandCapture("/usr/sbin/lsof", ["-nP", "-t", "-iTCP:18088", "-sTCP:LISTEN"])
        for line in out.split(whereSeparator: \.isNewline) {
            let trimmed = line.trimmingCharacters(in: .whitespacesAndNewlines)
            if let pid = Int32(trimmed), isVerifiedHubDaemonPid(pid) {
                return pid
            }
        }
        return nil
    }

    private func terminateVerifiedHubPid(_ pid: Int32) {
        guard isVerifiedHubDaemonPid(pid) else { return }
        _ = kill(pid, SIGTERM)
        for _ in 0..<20 {
            if kill(pid, 0) != 0 {
                return
            }
            Thread.sleep(forTimeInterval: 0.1)
        }
        if isVerifiedHubDaemonPid(pid) {
            _ = kill(pid, SIGKILL)
            for _ in 0..<10 {
                if kill(pid, 0) != 0 {
                    return
                }
                Thread.sleep(forTimeInterval: 0.1)
            }
        }
    }

    private func probeRunningHub() -> HubProbeResult {
        if !isPortListening() {
            return .notRunning
        }
        let (healthCode, healthData) = fetchLocalEndpoint("/api/health")
        if healthCode == 200,
           let data = healthData,
           let obj = try? JSONSerialization.jsonObject(with: data) as? [String: Any] {
            let ver = obj["version"] as? String
            let cnt = obj["account_count"] as? Int
            return .healthy(version: ver, accountCount: cnt)
        }
        if healthCode == 404 {
            let (statusCode, statusData) = fetchLocalEndpoint("/api/status")
            if statusCode == 200,
               let data = statusData,
               let obj = try? JSONSerialization.jsonObject(with: data) as? [String: Any],
               let accs = obj["accounts"] as? [String: Any] {
                return .legacyVersion(accountCount: accs.count)
            }
        }
        if let hubPid = detectPort18088HubPid() {
            return .unresponsiveHub(pid: hubPid)
        }
        return .foreignPortOccupant
    }

    // MARK: - Diagnostic View

    private func escapeHTML(_ text: String) -> String {
        return text
            .replacingOccurrences(of: "&", with: "&amp;")
            .replacingOccurrences(of: "<", with: "&lt;")
            .replacingOccurrences(of: ">", with: "&gt;")
            .replacingOccurrences(of: "\"", with: "&quot;")
            .replacingOccurrences(of: "'", with: "&#39;")
    }

    private func renderDiagnosticPage(title: String, summary: String, detail: String, showRestartHub: Bool = false) {
        DispatchQueue.main.async {
            self.renderDiagnosticPageOnMain(title: title, summary: summary, detail: detail, showRestartHub: showRestartHub)
        }
    }

    private func renderDiagnosticPageOnMain(title: String, summary: String, detail: String, showRestartHub: Bool) {
        let isDark: Bool
        if forcedTheme == "dark" {
            isDark = true
        } else if forcedTheme == "light" {
            isDark = false
        } else {
            isDark = isEffectiveDark(NSApp.effectiveAppearance)
        }
        let bg = isDark ? "#0F1E19" : "#F7F5EE"
        let cardBg = isDark ? "#152922" : "#FFFFFF"
        let border = isDark ? "#2A4A3E" : "#D6DDD8"
        let text = isDark ? "#ECF2EE" : "#182420"
        let muted = isDark ? "#9DB5A9" : "#4D625A"
        let accent = isDark ? "#8BCBB1" : "#1B4D3E"
        let accentText = isDark ? "#0F1E19" : "#FFFFFF"

        let html = """
        <!DOCTYPE html>
        <html lang="en">
        <head>
        <meta charset="utf-8" />
        <style>
          * { box-sizing: border-box; margin: 0; padding: 0; }
          body {
            background: \(bg);
            color: \(text);
            font-family: -apple-system, BlinkMacSystemFont, "SF Pro Text", sans-serif;
            display: flex;
            align-items: center;
            justify-content: center;
            min-height: 100vh;
            padding: 24px;
          }
          .card {
            width: 100%;
            max-width: 448px;
            background: \(cardBg);
            border: 1px solid \(border);
            padding: 24px;
          }
          .eyebrow {
            font-family: ui-monospace, SFMono-Regular, Menlo, monospace;
            font-size: 11px;
            letter-spacing: 0.08em;
            text-transform: uppercase;
            color: \(accent);
            margin-bottom: 8px;
          }
          h1 {
            font-size: 18px;
            font-weight: 600;
            margin-bottom: 10px;
          }
          p {
            font-size: 13px;
            line-height: 1.55;
            color: \(muted);
            margin-bottom: 14px;
          }
          pre {
            font-family: ui-monospace, SFMono-Regular, Menlo, monospace;
            font-size: 11px;
            line-height: 1.5;
            color: \(text);
            background: \(bg);
            border: 1px solid \(border);
            padding: 10px 12px;
            white-space: pre-wrap;
            word-break: break-word;
            margin-bottom: 18px;
          }
          .actions {
            display: flex;
            gap: 10px;
          }
          button {
            appearance: none;
            border: 1px solid \(border);
            background: transparent;
            color: \(text);
            padding: 8px 14px;
            font-size: 13px;
            font-weight: 500;
            cursor: pointer;
          }
          button.primary {
            background: \(accent);
            border-color: \(accent);
            color: \(accentText);
          }
        </style>
        </head>
        <body>
          <div class="card">
            <div class="eyebrow">Antigravity Hub Diagnostics</div>
            <h1>\(escapeHTML(title))</h1>
            <p>\(escapeHTML(summary))</p>
            <pre>\(escapeHTML(detail))</pre>
            <div class="actions">
              \(showRestartHub ? "<button class=\"primary\" onclick=\"window.webkit.messageHandlers.hubDiagAction.postMessage('restartHub')\">Restart Hub Daemon</button>" : "")
              <button class="\(showRestartHub ? "" : "primary")" onclick="window.webkit.messageHandlers.hubDiagAction.postMessage('retry')">Retry</button>
              <button onclick="window.webkit.messageHandlers.hubDiagAction.postMessage('openLogs')">Open Logs</button>
            </div>
          </div>
        </body>
        </html>
        """
        self.webView.loadHTMLString(html, baseURL: nil)
    }

    // MARK: - Backend Lifecycle

    private func spawnLocalBackend(home: String, pythonBin: String, backendDir: String) -> Bool {
        let startScript = "\(backendDir)/start_hub.py"
        let logDir = "\(home)/Library/Logs"
        let logPath = "\(logDir)/antigravity-hub.log"
        try? FileManager.default.createDirectory(atPath: logDir, withIntermediateDirectories: true)
        if !FileManager.default.fileExists(atPath: logPath) {
            FileManager.default.createFile(atPath: logPath, contents: nil)
        }

        let proc = Process()
        proc.executableURL = URL(fileURLWithPath: pythonBin)
        proc.arguments = [startScript, "--port", "18088"]
        proc.currentDirectoryURL = URL(fileURLWithPath: backendDir)

        var env = ProcessInfo.processInfo.environment
        for (k, v) in buildBackendEnvironment(home: home) {
            env[k] = v
        }
        proc.environment = env

        let logHandle = FileHandle(forWritingAtPath: logPath)
        if let handle = logHandle {
            _ = try? handle.seekToEnd()
            proc.standardOutput = handle
            proc.standardError = handle
        }
        do {
            try proc.run()
            try? logHandle?.close()
            backendProcessLock.lock()
            self.backendProcess = proc
            backendProcessLock.unlock()
            return true
        } catch {
            try? logHandle?.close()
            NSLog("Failed to spawn Antigravity Hub backend: \(error)")
            return false
        }
    }

    private func startBackendAndLoad() {
        lifecycleQueue.async {
            self.startBackendAndLoadOnLifecycleQueue()
        }
    }

    private func startBackendAndLoadOnLifecycleQueue() {
            let home = NSHomeDirectory()
            let appVersion = self.expectedAppVersion()
            let plistPath = self.launchAgentPlistPath(home: home)
            let hasManagedAgent = FileManager.default.fileExists(atPath: plistPath)
            let backendDir = self.resolveBackendDir(home: home)
            let pythonBin = self.resolvePythonBinary(home: home)

            let initialProbe = self.probeRunningHub()
            switch initialProbe {
            case .unresponsiveHub(let hungPid):
                if hasManagedAgent,
                   self.isBundleInAllowedApplicationsPath(home: home),
                   let bDir = backendDir,
                   let py = pythonBin {
                    self.terminateVerifiedHubPid(hungPid)
                    _ = self.installAndStartLaunchAgent(home: home, pythonBin: py, backendDir: bDir)
                } else {
                    self.renderDiagnosticPage(
                        title: "Antigravity Hub Daemon Unresponsive",
                        summary: "An existing Antigravity Hub daemon (PID \(hungPid)) is listening on 127.0.0.1:18088 but did not respond to health checks.",
                        detail: "Process ID: \(hungPid)\nEndpoint: http://127.0.0.1:18088/api/health\n\nClick 'Restart Hub Daemon' to cleanly restart it, or inspect logs for details.",
                        showRestartHub: true
                    )
                    return
                }

            case .foreignPortOccupant:
                self.renderDiagnosticPage(
                    title: "Port 18088 Is Already In Use",
                    summary: "Another process is listening on 127.0.0.1:18088 and did not respond as Antigravity Hub.",
                    detail: "Inspect the listener with:\nlsof -nP -iTCP:18088 -sTCP:LISTEN\n\nStop the conflicting process, then click Retry."
                )
                return

            case .legacyVersion:
                if hasManagedAgent,
                   self.isBundleInAllowedApplicationsPath(home: home),
                   let bDir = backendDir,
                   let py = pythonBin {
                    _ = self.installAndStartLaunchAgent(home: home, pythonBin: py, backendDir: bDir)
                } else {
                    self.renderDiagnosticPage(
                        title: "Older Daemon Version Detected",
                        summary: "An external Antigravity Hub daemon (v5.6.0 or earlier) is running on port 18088. Antigravity Hub will not terminate unmanaged processes automatically.",
                        detail: "App version: \(appVersion ?? "unknown")\nRunning daemon: legacy (<= 5.6.0)\n\nRestart your external daemon from the new installation, or enable 'Keep Daemon Running at Login' after moving the app to /Applications, then click Retry."
                    )
                    return
                }

            case .healthy(let runningVersion, _):
                if let expected = appVersion,
                   let current = runningVersion,
                   current != expected {
                    if hasManagedAgent,
                       self.isBundleInAllowedApplicationsPath(home: home),
                       let bDir = backendDir,
                       let py = pythonBin {
                        _ = self.installAndStartLaunchAgent(home: home, pythonBin: py, backendDir: bDir)
                    } else {
                        self.renderDiagnosticPage(
                            title: "Daemon Version Mismatch",
                            summary: "An unmanaged background daemon on port 18088 is running a different version. Antigravity Hub will not terminate unmanaged processes automatically.",
                            detail: "App version: \(expected)\nRunning daemon: \(current)\n\nStop the older daemon process manually, then click Retry."
                        )
                        return
                    }
                }

            case .notRunning:
                var startedByLaunchd = false
                if hasManagedAgent {
                    let uid = getuid()
                    let target = "gui/\(uid)/\(self.daemonLabel)"
                    if self.isBundleInAllowedApplicationsPath(home: home),
                       let bDir = backendDir,
                       let py = pythonBin {
                        startedByLaunchd = self.installAndStartLaunchAgent(home: home, pythonBin: py, backendDir: bDir)
                    } else {
                        if self.runLaunchctl(["kickstart", target]) == 0 {
                            startedByLaunchd = true
                        } else if self.runLaunchctl(["bootstrap", "gui/\(uid)", plistPath]) == 0 {
                            startedByLaunchd = true
                        }
                    }
                }

                if !startedByLaunchd {
                    guard let bDir = backendDir, let py = pythonBin else {
                        self.renderDiagnosticPage(
                            title: "Unable to Locate Runtime",
                            summary: "Antigravity Hub could not find its bundled Python runtime or backend files.",
                            detail: "Bundle: \(Bundle.main.bundlePath)\nBackend dir: \(backendDir ?? "missing")\nPython binary: \(pythonBin ?? "missing")\n\nReinstall Antigravity Hub.app from the official DMG release."
                        )
                        return
                    }
                    if !self.spawnLocalBackend(home: home, pythonBin: py, backendDir: bDir) {
                        self.renderDiagnosticPage(
                            title: "Backend Failed to Start",
                            summary: "Could not launch the local Antigravity Hub Python daemon.",
                            detail: "Python: \(py)\nBackend: \(bDir)/start_hub.py\nLog: \(home)/Library/Logs/antigravity-hub.log"
                        )
                        return
                    }
                }
            }

            // Wait up to 8 seconds for /api/health readiness
            var ready = false
            var initialAccountCount: Int? = nil
            for _ in 0..<32 {
                let (code, data) = self.fetchLocalEndpoint("/api/health", timeout: 1.0)
                if code == 200 {
                    ready = true
                    if let d = data,
                       let obj = try? JSONSerialization.jsonObject(with: d) as? [String: Any],
                       let cnt = obj["account_count"] as? Int {
                        initialAccountCount = cnt
                    }
                    break
                }
                Thread.sleep(forTimeInterval: 0.25)
            }

            if !ready {
                self.renderDiagnosticPage(
                    title: "Local Daemon Did Not Respond",
                    summary: "Antigravity Hub waited 8 seconds for http://127.0.0.1:18088/api/health without a ready response.",
                    detail: "Log files:\n\(home)/.antigravity_hub/logs/server.log\n\(home)/Library/Logs/antigravity-hub.log\n\nInspect the logs for startup errors, then click Retry."
                )
                return
            }

        DispatchQueue.main.async {
            if let cnt = initialAccountCount, cnt > 0 {
                let targetH = self.preferredContentHeight(forAccountCount: cnt)
                self.applyAdaptiveContentHeight(targetH, centerIfInitial: true)
            }
            let loadURL = self.buildHubLoadURL()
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

    // Only terminate the backend process spawned by this app instance.
    // Never pkill external headless start_hub.py daemons.
    private func teardownOwnedBackendProcess() {
        backendProcessLock.lock()
        let proc = backendProcess
        backendProcess = nil
        backendProcessLock.unlock()
        guard let proc = proc else { return }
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
