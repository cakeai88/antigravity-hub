# macOS Setup & Native App Guide

Antigravity Hub runs on macOS as a local Python daemon (`127.0.0.1:18088`) paired with a lightweight native Swift `WKWebView` wrapper (`AntigravityHub.swift`).

## Prerequisites

- macOS 12 or later (Apple Silicon or Intel)
- Python 3.10 or later (`python3`)
- Xcode Command Line Tools (`xcode-select --install`, required only if compiling the `.app` bundle)

## 1. Quick Launch (Web UI in Browser)

Clone the repository and start the local hub server:

```bash
git clone https://github.com/dunova/antigravity-hub.git
cd antigravity-hub
python3 start_hub.py --port 18088
```

Open `http://127.0.0.1:18088` in Safari or any browser. By default, state and configuration are stored in `~/.antigravity_hub`.

## 2. Build the Native Swift `.app` Bundle

`deploy/macos/AntigravityHub.swift` embeds the dashboard inside a `544px`-wide native macOS window with adaptive height (`496px` minimum, `762px` default), transparent titlebar theme sync (`hubTheme`), native menu shortcuts, and automatic daemon startup.

Compile and package into `/Applications/Antigravity Hub.app`:

```bash
APP_DIR="/Applications/Antigravity Hub.app"
mkdir -p "${APP_DIR}/Contents/MacOS" "${APP_DIR}/Contents/Resources"

swiftc -O \
  -framework Cocoa \
  -framework WebKit \
  deploy/macos/AntigravityHub.swift \
  -o "${APP_DIR}/Contents/MacOS/AntigravityHub"
```

Create `${APP_DIR}/Contents/Info.plist`:

```xml
<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN" "http://www.apple.com/DTDs/PropertyList-1.0.dtd">
<plist version="1.0">
<dict>
    <key>CFBundleExecutable</key>
    <string>AntigravityHub</string>
    <key>CFBundleIdentifier</key>
    <string>com.dunova.antigravity-hub</string>
    <key>CFBundleName</key>
    <string>Antigravity Hub</string>
    <key>CFBundleShortVersionString</key>
    <string>5.5.10</string>
    <key>CFBundlePackageType</key>
    <string>APPL</string>
    <key>LSMinimumSystemVersion</key>
    <string>12.0</string>
    <key>NSHighResolutionCapable</key>
    <true/>
</dict>
</plist>
```

Ad-hoc sign the bundle so macOS Gatekeeper and Keychain prompts behave consistently:

```bash
codesign --force --deep --sign - "${APP_DIR}"
```

### Native Keyboard Shortcuts

| Shortcut | Action |
| :--- | :--- |
| `Cmd+R` | Refresh account quotas |
| `Cmd+Shift+R` | Reload WebView from origin |
| `Cmd+F` | Focus account search box |
| `Cmd+D` | Toggle privacy masking |
| `Cmd+,` | Open settings modal |
| `Cmd+/` | Open keyboard shortcut help |

## 3. Background Daemon (Aqua LaunchAgent)

For always-on auto-rotation and background quota management, install the user LaunchAgent inside the macOS Aqua GUI domain (`gui/<uid>`):

```bash
./deploy/macos/restart_hub_daemon.sh --port 18088
```

Available flags for `restart_hub_daemon.sh`:

| Flag | Description |
| :--- | :--- |
| `--repo <path>` | Override repository path (defaults to `~/Projects/antigravity-hub`) |
| `--port <port>` | HTTP port (defaults to `18088`) |
| `--python <path>` | Explicit `python3` executable path |
| `--nice <level>` | Optional process nice priority |
| `--uninstall` | Boot out and remove the LaunchAgent plist |

Logs are written to `~/Library/Logs/antigravity-hub.log`.

## 4. macOS Keychain Permissions

Antigravity Hub stores and syncs local IDE credentials via the macOS Keychain (`security` CLI).

- **Error `-25308` (`errSecInteractionNotAllowed`)**: This occurs if the Python daemon runs outside an Aqua GUI session (for example, launched from a raw SSH session without `LimitLoadToSessionType=Aqua`). Using `deploy/macos/restart_hub_daemon.sh` registers the plist in `gui/$(id -u)` with `LimitLoadToSessionType` set to `Aqua`, resolving Keychain access issues.
- **First-time Keychain prompt**: Click **Always Allow** when macOS asks whether `python3` or `security` may access the Antigravity credential item.

## 5. Troubleshooting

- **Check daemon status**:
  ```bash
  curl -s http://127.0.0.1:18088/api/status
  tail -n 50 ~/Library/Logs/antigravity-hub.log
  ```
- **Port `18088` already in use**:
  ```bash
  lsof -nP -iTCP:18088 -sTCP:LISTEN
  ```
- **Capture a native WebView screenshot**:
  ```bash
  "/Applications/Antigravity Hub.app/Contents/MacOS/AntigravityHub" --screenshot /tmp/hub-preview.png
  ```
