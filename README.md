<p align="center">
  <img src="docs/assets/antigravity-hub-logo.svg" alt="Antigravity Hub" width="88" height="88" />
</p>

<h1 align="center">Antigravity Hub</h1>

<p align="center">
  <strong>Zero-proxy multi-account manager, dual-window quota monitor, and local keychain switcher for Google Antigravity on macOS and Linux.</strong>
</p>

<p align="center">
  <a href="https://github.com/dunova/antigravity-hub/actions/workflows/ci.yml"><img src="https://github.com/dunova/antigravity-hub/actions/workflows/ci.yml/badge.svg" alt="CI" /></a>
  <a href="https://github.com/dunova/antigravity-hub/releases/latest"><img src="https://img.shields.io/github/v/release/dunova/antigravity-hub?style=flat-square&color=1B4D3E" alt="Latest Release" /></a>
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

## Download & Install

### macOS (Apple Silicon & Intel)

Download the self-contained `.dmg` from [GitHub Releases](https://github.com/dunova/antigravity-hub/releases/latest):

- **Apple Silicon (`arm64`)**: [`Antigravity-Hub-v5.7.0-macos-arm64.dmg`](https://github.com/dunova/antigravity-hub/releases/download/v5.7.0/Antigravity-Hub-v5.7.0-macos-arm64.dmg)
- **Intel (`x86_64`)**: [`Antigravity-Hub-v5.7.0-macos-x86_64.dmg`](https://github.com/dunova/antigravity-hub/releases/download/v5.7.0/Antigravity-Hub-v5.7.0-macos-x86_64.dmg)

Drag **Antigravity Hub.app** to **Applications** and launch. Everything is bundled inside the app (zero Xcode, Homebrew, or Python setup required).

> **macOS Sequoia first launch**: If Gatekeeper blocks an unsigned build, open **System Settings > Privacy & Security > Open Anyway**, or run:
> ```bash
> xattr -dr com.apple.quarantine "/Applications/Antigravity Hub.app"
> ```

### Linux (`x86_64` AppImage & Arch `PKGBUILD`)

**Universal installer** (tag-pinned, verifies `SHA256SUMS.txt`, sets up desktop entry, icons, and optional `systemd --user` daemon):

```bash
curl -fsSL https://github.com/dunova/antigravity-hub/releases/download/v5.7.0/install.sh | bash
```

**Portable AppImage**: Download [`Antigravity-Hub-v5.7.0-linux-x86_64.AppImage`](https://github.com/dunova/antigravity-hub/releases/download/v5.7.0/Antigravity-Hub-v5.7.0-linux-x86_64.AppImage) directly from Releases.

**Arch Linux / Omarchy (`PKGBUILD`)**:

```bash
git clone https://github.com/dunova/antigravity-hub.git
cd antigravity-hub
./bin/install --pkg
systemctl --user enable --now antigravity-hub.service
```

## Highlights

- **Dual-Window `5H` + `Weekly` Telemetry**: Tracks Gemini and Claude `5H` sliding windows and `Weekly` caps side by side with tabular countdowns, automatic `0% Capped` short-circuiting, and non-blocking singleflight refresh.
- **Zero-Proxy Local Keychain Switching**: Swaps active credentials directly in Linux Secret Service or macOS Keychain with no proxy server, no relay, and no IDE traffic interception.
- **Zero-Config LAN / VLAN Multi-Device Sync**: Opt-in local-network coordination keeps multiple machines from rotating onto the same account using one-way SHA-256 fingerprints with zero public internet traffic.
- **Privacy Mask & Vim Keyboard Control**: Press `M` to mask every account identifier as `******` for screen sharing, navigate the `544px` native UI (Qt6 QML on Linux, Swift `WKWebView` on macOS) with `J`/`K`/`Enter`/`/`/`?`, and keep auto-rotation running headless in the background.

## Gallery

<table>
  <tr>
    <td align="center" width="50%">
      <img src="docs/assets/preview-masked.png" alt="Privacy Mask Mode" width="100%" />
      <br />
      <sub><b>Privacy Mask (<code>M</code>)</b>: full <code>******</code> identifier masking</sub>
    </td>
    <td align="center" width="50%">
      <img src="docs/assets/preview-settings.png" alt="Preferences Dialog" width="100%" />
      <br />
      <sub><b>Preferences</b>: rotation policy, thresholds, warmup, multi-device sync, theme</sub>
    </td>
  </tr>
  <tr>
    <td align="center" width="50%">
      <img src="docs/assets/preview-add-account.png" alt="Account Onboarding Dialog" width="100%" />
      <br />
      <sub><b>Account Onboarding</b>: active keychain ingest, isolated OAuth, JSON import</sub>
    </td>
    <td align="center" width="50%">
      <img src="docs/assets/preview-help.png" alt="Keyboard Shortcuts Overlay" width="100%" />
      <br />
      <sub><b>Shortcuts Overlay (<code>?</code>)</b>: full keyboard-driven control</sub>
    </td>
  </tr>
</table>

<p align="center">
  <img src="docs/assets/showcase-platforms.png" alt="Linux Qt6 and macOS WKWebView Side-by-Side" width="100%" />
  <br />
  <sub><b>Cross-Platform Parity</b>: Linux Qt6 QML (left) and macOS Swift <code>WKWebView</code> (right)</sub>
</p>

## Keyboard Shortcuts

| Key | Action | Key | Action |
| :--- | :--- | :--- | :--- |
| `J` / `K` or `↓` / `↑` | Move row selection | `R` / `Ctrl+R` / `F5` | Refresh all quotas |
| `Enter` | Switch to selected account | `M` (`Cmd+D` on macOS) | Toggle privacy mask (`******`) |
| `PgUp` / `PgDn` | Change page (20 per page) | `T` | Cycle theme (Auto / Dark / Light) |
| `/` / `Ctrl+F` | Focus search input | `S` (`Cmd+,` on macOS) | Open Preferences |
| `Esc` | Dismiss modal or clear search | `?` / `F1` | Toggle shortcuts overlay |

## Security & Privacy

- **100% Local Storage**: Credentials, tokens, and quota caches remain strictly in `~/.antigravity_hub/` and your OS keychain.
- **Zero Proxy & Zero Telemetry**: Traffic flows directly from your host to official Google endpoints with no analytics, crash reporters, or relay servers.
- **Hardened Localhost API**: Bound exclusively to `127.0.0.1:18088` with strict IPv6-safe `Host` and same-origin CSRF checks, CSP-hardened OAuth callbacks with single-use 32-byte `state`, and token-redacted `/api/status` and `/api/health`.
- **Responsible Disclosure**: See [SECURITY.md](SECURITY.md) to report security vulnerabilities.

## Documentation

- [macOS Guide](docs/macos-guide.md) · [Linux Guide](docs/linux-guide.md) · [Configuration & Local API](docs/configuration.md) · [Architecture](docs/architecture.md)
- [Changelog](CHANGELOG.md) · [Contributing](CONTRIBUTING.md) · [Code of Conduct](CODE_OF_CONDUCT.md) · [MIT License](LICENSE)
