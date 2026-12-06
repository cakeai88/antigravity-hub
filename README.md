<p align="center">
  <img src="docs/assets/antigravity-hub-logo.svg" alt="Antigravity Hub" width="96" height="96" />
</p>

<h1 align="center">Antigravity Hub</h1>

<p align="center">
  <strong>Local-first multi-account manager, quota monitor, and auto-rotator for Google Antigravity on Linux &amp; macOS.</strong>
</p>

<p align="center">
  <a href="https://github.com/dunova/antigravity-hub/releases/latest"><img src="https://img.shields.io/github/v/release/dunova/antigravity-hub?style=flat-square&color=1B4D3E" alt="Latest Release" /></a>
  <img src="https://img.shields.io/badge/platform-Linux%20%7C%20macOS-1C2320?style=flat-square" alt="Linux and macOS" />
  <img src="https://img.shields.io/badge/UI-Qt6%20QML%20%7C%20Web%20%2F%20WKWebView-2E5A4C?style=flat-square" alt="Qt6 and macOS" />
  <img src="https://img.shields.io/badge/tests-144%20passing-1B4D3E?style=flat-square" alt="Tests Passing" />
  <a href="LICENSE"><img src="https://img.shields.io/badge/license-MIT-4A5550?style=flat-square" alt="MIT License" /></a>
</p>

<p align="center">
  <strong>English</strong> · <a href="README.zh-CN.md">简体中文</a>
</p>

<p align="center">
  <img src="docs/assets/preview-hero.png" alt="Antigravity Hub Dark and Light Mode Preview" width="100%" />
</p>

<p align="center">
  <em>Native desktop UI in Dark (English) and Light (Chinese) themes. All screenshots use synthetic demo accounts.</em>
</p>

## Overview

Antigravity Hub runs locally alongside Google Antigravity with zero proxy servers and zero cloud relay. It reads live quota buckets (`5H` sliding window and `Weekly` cap), rotates seamlessly across accounts when limits are reached, synchronizes system credentials atomically, and ships a compact `544px` keyboard-driven desktop interface for both Linux (C++17 / Qt6 QML) and macOS (native Swift WKWebView + local HTTP daemon).

## Features

- **Real-Time Dual-Window Quota Telemetry**: Displays official `5H` and `Weekly` progress bars, integer percentages, and tabular countdowns for both **Gemini** and **Claude**. Automatically derives coupled weekly reset timers whenever a 5H window activates, short-circuits exhausted weekly buckets to `0% Capped`, and centers single-track `Weekly` rows for `FREE` accounts.
- **Zero-Proxy Atomic Account Switching**: Switches active credentials directly in native OS keychains (Linux Secret Service / macOS Keychain) and local IDE credential files with automatic session recovery and OAuth token refresh.
- **Six Auto-Rotation Modes**: Filter automatic failover to `All`, `Ultra`, `PRO`, `Claude`, `FREE`, or `Off` from the header bar, with configurable `0%` to `50%` switch thresholds and strategies (`Highest Quota First`, `Round-Robin`, `Least-Used`, `Sticky Current`).
- **Smart Quota Refresh & Freshness Control**: Singleflight pool refresh with live progress (`done/total`), per-row instant refresh on hover, automatic stale-cache recovery after global resets, and configurable background refresh policy (`Manual only` or every `30 min` to `4 hours`).
- **Account Isolation & Privacy**: Per-account isolated browser profiles for OAuth onboarding and verification, optional per-account proxy routing, and one-key privacy masking (`M`) that hides every identifier as `******` for safe screen sharing.
- **Compact, Language-Agnostic Desktop UI**: Icon-first top bar (`Refresh`, `Mask`, `Theme`, `Settings`) with live English / Chinese switching, Dark / Light / System themes (auto-tracks Omarchy `colors.toml` on Linux), drag-to-reorder rows, and full Vim-style keyboard navigation.

## Screenshots

<table>
  <tr>
    <td align="center" width="50%">
      <img src="docs/assets/preview-masked.png" alt="Privacy Mask Mode" width="100%" />
      <br />
      <sub><b>One-Click Privacy Mask (<code>M</code>)</b>: full <code>******</code> masking for demos and screen sharing</sub>
    </td>
    <td align="center" width="50%">
      <img src="docs/assets/preview-settings.png" alt="Preferences Dialog" width="100%" />
      <br />
      <sub><b>Preferences</b>: rotation policy, thresholds, warmup, theme, language, and refresh interval</sub>
    </td>
  </tr>
</table>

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

### Linux (Arch / Omarchy)

#### 1. Install build dependencies

```bash
sudo pacman -S --needed base-devel qt6-base qt6-declarative qt6-svg hicolor-icon-theme python
```

#### 2. Build and run automated tests

```bash
git clone https://github.com/dunova/antigravity-hub.git
cd antigravity-hub

# Build native C++17 / Qt6 binary (outputs to build/antigravity-hub)
./bin/build

# Run Qt6 offscreen tests and Python test suite
./bin/test
PYTHONPATH=. pytest -q tests/
```

#### 3. Install and run

```bash
# Install to ~/.local/bin/antigravity-hub and desktop menu (no sudo required)
./bin/install --local

# Start local daemon (127.0.0.1:18088)
python3 start_hub.py --port 18088
# Or via systemd user service:
# cp deploy/antigravity-hub.service ~/.config/systemd/user/
# systemctl --user enable --now antigravity-hub.service

# Launch native Qt6 desktop app
antigravity-hub
```

## Keyboard Shortcuts

| Key | Action |
| :--- | :--- |
| `J` / `K` or `↓` / `↑` | Move row selection |
| `Enter` | Switch to selected account |
| `PgUp` / `PgDn` | Change page (20 accounts per page) |
| `/` | Focus search box |
| `R` | Refresh all account quotas |
| `M` | Toggle privacy masking (`******`) |
| `T` | Cycle theme (Auto / Dark / Light) |
| `S` | Open Preferences |
| `?` / `F1` | Toggle keyboard shortcuts overlay |
| `Esc` | Close modal, clear search, or blur focus |
| `Q` | Quit desktop UI (background daemon keeps running) |

## Project Structure

```text
antigravity-hub/
├── src/               # Native C++17 + Qt6 QML desktop client (Linux)
│   ├── main.cpp       # App bootstrap, CLI flags, and QML bindings
│   ├── models.*       # AccountModel, quota parsing, countdowns, and filter proxy
│   ├── backend.*      # Async HTTP client and daemon controller
│   ├── theme.*        # Dark/Light/System palette and Omarchy theme watcher
│   ├── *.qml          # HeaderBar, FilterBar, AccountListView, SettingsDialog
│   └── i18n/          # Live English (en.json) and Chinese (zh-CN.json) catalogs
├── hub/               # Local HTTP daemon (127.0.0.1:18088) & Web / WKWebView UI
├── core/              # Auto-rotation watchdog, credential switcher, session recovery
├── deploy/            # systemd user service and macOS Swift WKWebView wrapper
├── tests/             # Qt6 offscreen tests (36) + Python unit & regression tests (108)
└── bin/               # Build, test, and install helpers
```

## Security & Privacy

- **100% Local Storage**: All credentials, tokens, settings, and quota caches stay inside `~/.antigravity_hub/` on your own machine. Nothing is uploaded to third-party servers.
- **Zero Proxy Architecture**: Talks only to local IDE services and official Google API endpoints directly from your host.
- **Synthetic Documentation Assets**: All screenshots and test fixtures in this repository use synthetic `example.com` demo data.

## License

Licensed under the [MIT License](LICENSE).
