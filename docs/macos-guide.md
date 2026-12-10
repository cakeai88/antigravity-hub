# macOS Setup & Native App Guide

Antigravity Hub distributes a self-contained macOS `.dmg` bundling the native Swift `WKWebView` app (`Antigravity Hub.app`), the local Python daemon (`127.0.0.1:18088`), and a pinned Python 3.12 runtime inside `Contents/Resources/python/`.

## 1. Download & Install (Recommended)

Download the release matching your Mac architecture from [GitHub Releases](https://github.com/dunova/antigravity-hub/releases/latest):

- **Apple Silicon (`arm64`)**: `Antigravity-Hub-v5.7.10-macos-arm64.dmg`
- **Intel (`x86_64`)**: `Antigravity-Hub-v5.7.10-macos-x86_64.dmg`

1. Open the `.dmg` and drag **Antigravity Hub.app** into **Applications**.
2. Launch **Antigravity Hub** from `/Applications`. No Xcode Command Line Tools, Homebrew, or external Python installation is required.

### First Launch on macOS Sequoia

For ad-hoc signed community releases, macOS Sequoia no longer offers "Right-click > Open" on quarantined apps. Either:

- Open **System Settings > Privacy & Security > Open Anyway**, or
- Run in Terminal:
  ```bash
  xattr -dr com.apple.quarantine "/Applications/Antigravity Hub.app"
  ```

### Optional: Homebrew Cask

A standard Cask formula is provided at `packaging/homebrew/antigravity-hub.rb`:

```bash
brew install --cask --no-quarantine ./packaging/homebrew/antigravity-hub.rb
```

## 2. Background Daemon at Login (Aqua LaunchAgent)

Once `Antigravity Hub.app` is installed inside `/Applications/` (or `~/Applications/`), you can toggle background persistence directly from the native menu bar:

- **Antigravity Hub > Keep Daemon Running at Login**

Enabling this option stops any app-owned child backend, writes `~/Library/LaunchAgents/com.dunova.antigravity-hub.daemon.plist` with `LimitLoadToSessionType = Aqua` and `SSL_CERT_FILE = /etc/ssl/cert.pem`, and bootstraps the service inside `gui/<uid>`.

You can also manage the LaunchAgent from the command line:

```bash
./deploy/macos/restart_hub_daemon.sh --port 18088
```

Available flags for `deploy/macos/restart_hub_daemon.sh`:

| Flag | Description |
| :--- | :--- |
| `--repo <path>` | Override backend directory (auto-detects script repo or `/Applications/Antigravity Hub.app`) |
| `--port <port>` | Local HTTP port (default `18088`) |
| `--python <path>` | Explicit `python3` executable path |
| `--nice <level>` | Optional process nice priority |
| `--uninstall` | Boot out and remove the LaunchAgent plist |

## 3. Native Keyboard Shortcuts

| Shortcut | Action |
| :--- | :--- |
| `Cmd+R` | Refresh account quotas |
| `Cmd+Shift+R` | Reload WebView from origin |
| `Cmd+F` | Focus account search box |
| `Cmd+D` | Toggle privacy masking (`******`) |
| `Cmd+,` | Open Preferences modal |
| `Cmd+/` | Open keyboard shortcuts help |

## 4. Build the Self-Contained `.dmg` from Source

Requires macOS 12+ and Xcode Command Line Tools (`swiftc`, `sips`, `iconutil`, `codesign`, `hdiutil`).

```bash
git clone https://github.com/dunova/antigravity-hub.git
cd antigravity-hub

# Build arm64 or x86_64 self-contained .app and .dmg into dist/
./deploy/macos/build_macos_dmg.sh --arch arm64 --version 5.7.10 --output-dir dist
```

The build script compiles `AntigravityHub.swift` with `-O -warnings-as-errors`, builds `appIcon.icns` from `assets/brand/icons/1024.png`, downloads and SHA-256 verifies the pinned Astral Python runtime from `deploy/macos/python-standalone.lock`, performs inside-out codesigning, and packages the compressed `UDZO` `.dmg`.

## 5. macOS Keychain Permissions

Antigravity Hub reads and updates local IDE credentials through macOS Keychain (`security`).

- **Error `-25308` (`errSecInteractionNotAllowed`)**: Occurs when the daemon runs outside an Aqua GUI session (for example, launched from a raw SSH session). Using the menu bar login daemon toggle or `deploy/macos/restart_hub_daemon.sh` registers the service under `gui/<uid>` with `LimitLoadToSessionType = Aqua`.
- **First-time Keychain prompt**: Click **Always Allow** when macOS asks whether `python3` or `security` may access the Antigravity credential item.

## 6. Troubleshooting

- **Check daemon health & version**:
  ```bash
  curl -s http://127.0.0.1:18088/api/health
  tail -n 50 ~/.antigravity_hub/logs/server.log
  tail -n 50 ~/Library/Logs/antigravity-hub.log
  ```
- **Inspect port `18088` listener**:
  ```bash
  lsof -nP -iTCP:18088 -sTCP:LISTEN
  ```
- **Capture a native WebView screenshot**:
  ```bash
  "/Applications/Antigravity Hub.app/Contents/MacOS/AntigravityHub" --screenshot /tmp/hub-preview.png
  ```
