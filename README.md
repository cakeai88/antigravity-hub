<div align="center">
  <img src="docs/assets/antigravity-hub-logo.svg" alt="Antigravity Hub" width="84" height="84" />
  <h1 align="center">Antigravity Hub</h1>
  <p>
    <strong>Never hit a quota wall in Google Antigravity again.</strong><br />
    Live 5H and Weekly quotas, instant zero-proxy keychain switching, and collision-free LAN sync.
  </p>
  <p>
    <a href="https://github.com/dunova/antigravity-hub/actions/workflows/ci.yml"><img src="https://github.com/dunova/antigravity-hub/actions/workflows/ci.yml/badge.svg" alt="CI" /></a>
    <a href="https://github.com/dunova/antigravity-hub/releases/latest"><img src="https://img.shields.io/github/v/release/dunova/antigravity-hub?style=flat-square&color=1B4D3E" alt="Latest Release v5.9.7" /></a>
    <a href="LICENSE"><img src="https://img.shields.io/badge/License-MITNC--1.0-red?style=flat-square" alt="MITNC-1.0 Source-Available License" /></a>
  </p>
  <p>
    <strong>English</strong> · <a href="README.zh-CN.md">简体中文</a> &nbsp;|&nbsp; <a href="#install">Install</a> · <a href="#why-antigravity-hub">Features</a> · <a href="#how-it-works">How It Works</a> · <a href="#security">Security</a>
  </p>
</div>

<p align="center">
  <img src="docs/assets/demo.gif" alt="Antigravity Hub interactive demo: live quotas, instant keychain switch, privacy mask, theme switch, and LAN sync" width="100%" /><br />
  <sub>Live 5H and Weekly quotas, manual keychain switch, privacy mask (<code>M</code>), light/dark theme (<code>T</code>), and LAN sync.</sub>
</p>

> [!WARNING]
> **Terms of Service & Account Risk Notice (Manual-Only Default)**
> Public releases of Antigravity Hub ship with **all automation and background cloud features disabled by default** (manual switching only: `Auto-Rotation = Off`, `Auto Random Prewarm = Off`, `Auto Refresh = Manual only`, `Background Quota Polling = Off`, `Auto Verify Expired = Off`).
>
> Manually enabling optional automation or external OAuth features (auto-rotation, 1-token prewarm, scheduled cloud refresh, or background cloud polling) **may violate the Google Antigravity Additional Terms of Service** (including rules against quota circumvention and OAuth token use outside the official runtime) and can result in Antigravity access restriction or suspension. Use this tool strictly with accounts you personally own and legitimately subscribe to, keep primary personal Google accounts (bound to Gmail, Drive, or billing) on the official sign-in flow, and understand that **enabling any optional automation feature is strictly at your own risk and sole responsibility**.

## Why Antigravity Hub

<table>
  <tr>
    <td width="50%" valign="top"><strong>Dual-Window Quota Radar</strong><br />Track Gemini and Claude <code>5H</code> and <code>Weekly</code> quotas side by side from local loopback state with live countdowns and <code>0% Capped</code> detection.</td>
    <td width="50%" valign="top"><strong>Manual Keychain Switching (Default)</strong><br />Switch between your own accounts on demand with zero local proxy and zero traffic interception. All background automation is OFF by default.</td>
  </tr>
  <tr>
    <td width="50%" valign="top"><strong>Opt-In Automation (Use at Own Risk)</strong><br />Optional auto-rotation, 1-token prewarm, and scheduled cloud refresh remain disabled until you explicitly acknowledge the Google Antigravity ToS risk warning in Preferences.</td>
    <td width="50%" valign="top"><strong>Collision-Free LAN Sync</strong><br />Opt-in local network sync keeps multiple machines off the same account using one-way SHA-256 hashes and zero cloud traffic.</td>
  </tr>
</table>

## Install

### macOS

Download from [GitHub Releases](https://github.com/dunova/antigravity-hub/releases/latest), drag **Antigravity Hub.app** to **Applications**, and launch (self-contained, no Homebrew or Python setup required):

- **Apple Silicon**: [`Antigravity-Hub-v5.9.7-macos-arm64.dmg`](https://github.com/dunova/antigravity-hub/releases/download/v5.9.7/Antigravity-Hub-v5.9.7-macos-arm64.dmg)
- **Intel**: [`Antigravity-Hub-v5.9.7-macos-x86_64.dmg`](https://github.com/dunova/antigravity-hub/releases/download/v5.9.7/Antigravity-Hub-v5.9.7-macos-x86_64.dmg)

<details>
<summary>First launch on macOS Sequoia / Gatekeeper note</summary>

For ad-hoc signed builds, open **System Settings > Privacy & Security > Open Anyway**, or run:

```bash
xattr -dr com.apple.quarantine "/Applications/Antigravity Hub.app"
```

See the [macOS Guide](docs/macos-guide.md) for login daemon setup and Homebrew Cask.

</details>

### Linux

Run the tag-pinned installer (verifies `SHA256SUMS.txt` and sets up desktop entry, icons, and optional `systemd --user` service):

```bash
curl -fsSL https://github.com/dunova/antigravity-hub/releases/download/v5.9.7/install.sh | bash
```

Or download the portable AppImage directly: [`Antigravity-Hub-v5.9.7-linux-x86_64.AppImage`](https://github.com/dunova/antigravity-hub/releases/download/v5.9.7/Antigravity-Hub-v5.9.7-linux-x86_64.AppImage).

<details>
<summary>Arch Linux package &amp; building from source</summary>

```bash
git clone https://github.com/dunova/antigravity-hub.git && cd antigravity-hub
./bin/install --pkg
systemctl --user enable --now antigravity-hub.service
```

See the [Linux Guide](docs/linux-guide.md) for non-root source builds and desktop integration.

</details>

## Inside the App

<p align="center">
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="docs/assets/feature-strip-dark.png" />
    <source media="(prefers-color-scheme: light)" srcset="docs/assets/feature-strip-light.png" />
    <img src="docs/assets/feature-strip-dark.png" alt="Antigravity Hub preferences, account onboarding, and privacy mask panels" width="100%" />
  </picture><br />
  <sub>Preferences &amp; LAN sync, one-click account onboarding, and instant <code>******</code> privacy mask (<code>M</code>).</sub>
</p>

## How It Works

<p align="center">
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="docs/assets/architecture-dark.svg" />
    <source media="(prefers-color-scheme: light)" srcset="docs/assets/architecture-light.svg" />
    <img src="docs/assets/architecture-dark.svg" alt="Antigravity Hub zero-proxy local architecture" width="100%" />
  </picture>
</p>

### Security

- **Zero Proxy, Zero Interception**: Your IDE connects directly to official Google endpoints. Antigravity Hub never proxies, logs, or inspects your model traffic.
- **100% Local & Zero Telemetry**: Credentials and quota caches remain strictly in your OS keychain and `~/.antigravity_hub/`, with no cloud sync, analytics, or crash reporting.
- **Private LAN Coordination**: Optional multi-device sync exchanges only one-way SHA-256 hashes on your local network or VPN, with local controls bound strictly to `127.0.0.1:18088`. See [SECURITY.md](SECURITY.md).

## Keyboard Shortcuts

<details>
<summary>View full keyboard reference (press <code>?</code> anytime inside the app)</summary>

| Key | Action | Key | Action |
| :--- | :--- | :--- | :--- |
| `J` / `K` or `↓` / `↑` | Move row selection | `R` / `Ctrl+R` / `Cmd+R` | Refresh all quotas |
| `Enter` | Switch to selected account | `M` / `Cmd+D` | Toggle privacy mask (`******`) |
| `PgUp` / `PgDn` | Change page (20 per page) | `T` | Cycle theme (Auto / Dark / Light) |
| `/` / `Ctrl+F` / `Cmd+F` | Focus search input | `S` / `Cmd+,` | Open Preferences |
| `Esc` | Dismiss modal or clear search | `?` / `F1` | Toggle shortcuts overlay |

</details>

## Documentation

[macOS Guide](docs/macos-guide.md) · [Linux Guide](docs/linux-guide.md) · [Configuration & Local API](docs/configuration.md) · [Architecture](docs/architecture.md) · [Changelog](CHANGELOG.md) · [Contributing](CONTRIBUTING.md) · [Security](SECURITY.md) · [MITNC-1.0 Source-Available License](LICENSE)
