import Cocoa
import WebKit
import Darwin

final class AppDelegate: NSObject, NSApplicationDelegate, WKNavigationDelegate {
    private var window: NSWindow!
    private var webView: WKWebView!
    private var backendProcess: Process?
    private let hubURL = URL(string: "http://127.0.0.1:18088")!

    func applicationDidFinishLaunching(_ notification: Notification) {
        setupMenu()
        setupWindow()
        startBackendAndLoad()
    }

    func applicationShouldTerminateAfterLastWindowClosed(_ sender: NSApplication) -> Bool {
        return true
    }

    func applicationWillTerminate(_ notification: Notification) {
        teardownAllHubProcesses()
    }

    private func setupMenu() {
        let mainMenu = NSMenu()
        let appItem = NSMenuItem()
        mainMenu.addItem(appItem)

        let appMenu = NSMenu()
        appMenu.addItem(withTitle: "Reload", action: #selector(reloadWeb), keyEquivalent: "r")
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
        editItem.submenu = editMenu

        NSApp.mainMenu = mainMenu
    }

    private func setupWindow() {
        let compactSize = NSSize(width: 820, height: 804)
        let rect = NSRect(origin: .zero, size: compactSize)
        window = NSWindow(
            contentRect: rect,
            styleMask: [.titled, .closable, .miniaturizable],
            backing: .buffered,
            defer: false
        )
        window.title = "Antigravity Hub"
        window.collectionBehavior = [.fullScreenNone]
        window.standardWindowButton(.zoomButton)?.isEnabled = false
        window.contentMinSize = compactSize
        window.contentMaxSize = compactSize
        window.setContentSize(compactSize)
        window.center()

        let config = WKWebViewConfiguration()
        config.preferences.javaScriptCanOpenWindowsAutomatically = true
        webView = WKWebView(frame: rect, configuration: config)
        webView.navigationDelegate = self
        webView.autoresizingMask = [.width, .height]

        window.contentView = webView
        window.makeKeyAndOrderFront(nil)
        NSApp.activate(ignoringOtherApps: true)
    }

    @objc private func reloadWeb() {
        webView.reload()
    }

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

            let statusURL = URL(string: "http://127.0.0.1:18088/api/status")!
            for _ in 0..<24 {
                if (try? Data(contentsOf: statusURL)) != nil {
                    break
                }
                Thread.sleep(forTimeInterval: 0.25)
            }
            DispatchQueue.main.async {
                self.webView.load(URLRequest(url: self.hubURL))
            }
        }
    }

    private func teardownAllHubProcesses() {
        if let proc = backendProcess, proc.isRunning {
            let pid = proc.processIdentifier
            proc.terminate()
            let deadline = Date().addingTimeInterval(1.0)
            while proc.isRunning && Date() < deadline {
                Thread.sleep(forTimeInterval: 0.05)
            }
            if proc.isRunning {
                kill(pid, SIGKILL)
            }
            backendProcess = nil
        }
        let killer = Process()
        killer.executableURL = URL(fileURLWithPath: "/usr/bin/pkill")
        killer.arguments = ["-TERM", "-f", "Projects/antigravity-hub/start_hub.py"]
        killer.standardOutput = FileHandle.nullDevice
        killer.standardError = FileHandle.nullDevice
        try? killer.run()
        killer.waitUntilExit()
    }
}

let app = NSApplication.shared
let delegate = AppDelegate()
app.delegate = delegate
app.setActivationPolicy(.regular)
app.run()
