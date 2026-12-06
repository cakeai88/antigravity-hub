<p align="center">
  <img src="docs/assets/antigravity-hub-logo.svg" alt="Antigravity Hub" width="88" height="88" />
</p>

<h1 align="center">Antigravity Hub</h1>

<p align="center">
  <strong>Zero-proxy multi-account manager, dual-window quota monitor, and auto-rotator for Google Antigravity on Linux and macOS.</strong>
</p>

<p align="center">
  <a href="https://github.com/dunova/antigravity-hub/releases/latest"><img src="https://img.shields.io/github/v/release/dunova/antigravity-hub?style=flat-square&color=1B4D3E" alt="Latest Release" /></a>
  <img src="https://img.shields.io/badge/platform-Linux%20%7C%20macOS-1C2320?style=flat-square" alt="Linux and macOS" />
  <img src="https://img.shields.io/badge/UI-Qt6%20QML%20%7C%20macOS%20WKWebView-2E5A4C?style=flat-square" alt="Qt6 QML and macOS WKWebView" />
  <img src="https://img.shields.io/badge/tests-150%20passing-1B4D3E?style=flat-square" alt="Tests Passing" />
  <a href="LICENSE"><img src="https://img.shields.io/badge/license-MIT-4A5550?style=flat-square" alt="MIT License" /></a>
</p>

<p align="center">
  <strong>English</strong> · <a href="README.zh-CN.md">简体中文</a>
</p>

<p align="center">
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="docs/assets/hero-dark.png" />
    <source media="(prefers-color-scheme: light)" srcset="docs/assets/hero-light.png" />
    <img src="docs/assets/hero-dark.png" alt="Antigravity Hub Dark and Light Mode Preview" width="100%" />
  </picture>
</p>

<p align="center">
  <em>Compact 544px keyboard-driven desktop UI in Dark (English) and Light (Chinese) themes. All previews use synthetic <code>example.com</code> accounts.</em>
</p>

## Why Antigravity Hub?

| Capability | Antigravity Hub (Zero-Proxy Local) | Cloud Proxy Relays | Manual IDE Switching |
| :--- | :--- | :--- | :--- |
| **Traffic Path** | Direct host to official Google APIs | Third-party relay server | Manual browser re-login |
| **Credential Storage** | OS Keychain + local `~/.antigravity_hub/` | Remote token database | Single active session only |
| **Quota Visibility** | Live `5H` + `Weekly` bars for Gemini & Claude | Often single-bucket or delayed | Hidden until `429` error |
| **Failover Speed** | Instant atomic keychain & IDE swap | Network round-trip overhead | Manual logout/login cycle |
| **Desktop Footprint** | Native Qt6 (Linux) & Swift `WKWebView` (macOS) | Browser tab or CLI only | IDE restart required |

## Highlights

- **Real-Time Dual-Window Quota Telemetry**: Tracks both `5H` sliding windows and `Weekly` caps for **Gemini** and **Claude** with tabular countdowns (`Xh XXm` / `Xd XXh`), automatic `0% Capped` short-circuiting when weekly quota depletes, and single-track centered `Weekly` bars for `FREE` accounts.
- **Singleflight Refresh & Stale Recovery**: Coalesces concurrent refresh requests with live `done/total` progress, per-row hover refresh, global-reset recovery, and configurable background polling (`Manual only` or every `30 min` to `4 hours`).
- **Atomic Credential Switching**: Swaps active credentials directly in Linux Secret Service / macOS Keychain and IDE state files with automatic session recovery and per-account OAuth token refresh.
- **One-Key Privacy Masking (`M`)**: Replaces all account identifiers with `******` across rows and tooltips for safe screen sharing and live demos.
- **Cross-Platform Pixel Parity**: Built with C++17 / Qt6 QML on Linux (auto-tracking Omarchy `colors.toml` themes) and native Swift `WKWebView` backed by a local Python daemon on macOS.

## Gallery

<table>
  <tr>
    <td align="center" width="50%">
      <img src="docs/assets/preview-masked.png" alt="Privacy Mask Mode" width="100%" />
      <br />
      <sub><b>Privacy Mask (<code>M</code>)</b>: full <code>******</code> identifier masking</sub>
    </td>
    <td align="center" width="50%">
      <img src="docs/assets/preview-settings.png" alt="Settings Dialog" width="100%" />
      <br />
      <sub><b>Preferences</b>: rotation policy, thresholds, warmup, theme, refresh interval</sub>
    </td>
  </tr>
  <tr>
    <td align="center" width="50%">
      <img src="docs/assets/preview-add-account.png" alt="Add Account Dialog" width="100%" />
      <br />
      <sub><b>Account Onboarding</b>: keychain ingest, OAuth login, JSON backup import</sub>
    </td>
    <td align="center" width="50%">
      <img src="docs/assets/preview-help.png" alt="Keyboard Shortcuts Overlay" width="100%" />
      <br />
      <sub><b>Shortcut Overlay (<code>?</code>)</b>: full Vim-style keyboard control</sub>
    </td>
  </tr>
</table>

<p align="center">
  <img src="docs/assets/showcase-platforms.png" alt="Linux Qt6 and macOS WKWebView Side-by-Side" width="100%" />
  <br />
  <sub><b>Cross-Platform Parity</b>: Linux Qt6 Native (left) and macOS <code>WKWebView</code> (right)</sub>
</p>

## Account Tiers & Auto-Rotation Modes

| Tier Badge | Classification | Quota Display |
| :--- | :--- | :--- |
| `20x ULTRA` | Google AI Ultra with Claude access | `5H` + `Weekly` bars for Gemini & Claude |
| `PRO` | Claude-capable Pro account | `5H` + `Weekly` bars for Gemini & Claude |
| `FREE` | Standard free tier (no Claude access) | Gemini `Weekly` bar (plus `5H` if enabled) + `No Claude` |

| Mode Key | Header Label | Primary Bucket | Eligible Pool |
| :--- | :--- | :--- | :--- |
| `gemini` | `All` | Gemini | All non-blocked accounts |
| `ultra_only` | `Ultra` | Gemini | `20x ULTRA` accounts only |
| `pro_only` | `PRO` | Gemini | `PRO` and `20x ULTRA` accounts |
| `opus_55` | `Claude` | Claude | `PRO` and `20x ULTRA` accounts |
| `free_only` | `FREE` | Gemini | `FREE` accounts only |
| `off` | `Off` | None | Automatic rotation disabled |

## Architecture

```mermaid
flowchart LR
  UI["Desktop UI (Qt6 QML / macOS WKWebView)"] -->|"REST + OOB (127.0.0.1:18088)"| Daemon["Local Hub Daemon (hub/server.py)"]
  Daemon -->|"Quota Watchdog & 429 Isolation"| Rotator["Rotation Engine (core/rotator.py)"]
  Daemon -->|"Atomic Keychain & IDE Swap"| Switcher["Credential Switcher (core/switcher.py)"]
  Switcher -->|"Direct Host HTTPS (Zero Proxy)"| Google["Official Google Cloud Code APIs"]
  Switcher -->|"Local Secret Service / Keychain"| Store["OS Keychain & ~/.antigravity_hub/"]
```

For full sequence diagrams, singleflight refresh internals, and coupled `5H` / `Weekly` derivation rules, see [docs/architecture.md](docs/architecture.md).

## Quick Start

### macOS

No third-party Python dependencies required. Uses Python 3 standard library and native macOS Keychain (`security`).

```bash
git clone https://github.com/dunova/antigravity-hub.git
cd antigravity-hub

# Start local daemon + dashboard and open in browser (http://127.0.0.1:18088)
python3 start_hub.py --port 18088 --open-browser

# Optional: ingest the currently signed-in Antigravity account from macOS Keychain
python3 start_hub.py --sync-active
```

See [docs/macos-guide.md](docs/macos-guide.md) to build the native Swift `WKWebView` `.app` bundle and configure the `LaunchAgent` daemon.

### Linux (Arch / Omarchy)

```bash
sudo pacman -S --needed base-devel qt6-base qt6-declarative qt6-svg hicolor-icon-theme python

git clone https://github.com/dunova/antigravity-hub.git
cd antigravity-hub

./bin/build
./bin/install --local
python3 start_hub.py --port 18088
antigravity-hub
```

See [docs/linux-guide.md](docs/linux-guide.md) for `systemd --user` setup, `PKGBUILD` packaging, Hyprland window rules, and Omarchy theme sync.

## Keyboard Shortcuts

| Key | Action | Key | Action |
| :--- | :--- | :--- | :--- |
| `J` / `K` or `↓` / `↑` | Move row selection | `R` / `Ctrl+R` / `F5` | Refresh all account quotas |
| `Enter` | Switch to selected account | `M` | Toggle privacy masking (`******`) |
| `PgUp` / `PgDn` | Change page (20 per page) | `S` / `Ctrl+,` | Open Preferences |
| `/` / `Ctrl+F` | Focus search box | `?` / `F1` | Toggle shortcuts overlay |
| `Esc` | Dismiss modal, clear search, or blur | `Q` | Quit desktop UI (daemon stays running) |

## FAQ

<details>
<summary>Does Antigravity Hub route my prompts or tokens through a third-party proxy?</summary>

No. Antigravity Hub never intercepts IDE model traffic and never connects to any external relay. It queries official Google quota endpoints directly from your local host and updates local OS keychain credentials atomically.

</details>

<details>
<summary>Why does a 5H window show 0% Capped when Weekly quota reaches 0%?</summary>

When the `Weekly` quota cap is exhausted (`< 1%`), the `5H` sub-window cannot be used until the weekly reset occurs. Antigravity Hub short-circuits the `5H` display to `0% Capped` to prevent false-ready rotation triggers.

</details>

<details>
<summary>What happens when an account hits Google 403 VALIDATION_REQUIRED?</summary>

The account is marked `Blocked` (`Unblock` button) and excluded from automatic rotation. You can open the isolated verification browser directly from the UI or via `python3 cli/unblock_wizard.py --watch`.

</details>

<details>
<summary>Can I run the background daemon headless without keeping the GUI open?</summary>

Yes. Closing the Qt6 or macOS window (`Q`) leaves `start_hub.py` running in the background so auto-rotation and quota monitoring continue uninterrupted.

</details>

<details>
<summary>Where are settings, logs, and account files stored?</summary>

All local state lives inside `~/.antigravity_hub/` (`accounts_hub.json` and `hub_settings.json`). See [docs/configuration.md](docs/configuration.md) for the complete schema and HTTP API reference.

</details>

## Security & Privacy

- **100% Local Storage**: Credentials, tokens, and quota caches remain in `~/.antigravity_hub/` and your OS keychain.
- **Zero Telemetry**: No analytics, crash reporters, or remote config servers.
- **Vulnerability Reporting**: See [SECURITY.md](SECURITY.md) for responsible disclosure instructions.

## Documentation & Community

- [Architecture Deep Dive](docs/architecture.md) · [macOS Guide](docs/macos-guide.md) · [Linux Guide](docs/linux-guide.md) · [Configuration & HTTP API](docs/configuration.md)
- [Changelog](CHANGELOG.md) · [Contributing](CONTRIBUTING.md) · [Code of Conduct](CODE_OF_CONDUCT.md) · [MIT License](LICENSE)
