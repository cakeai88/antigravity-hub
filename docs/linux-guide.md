# Linux Setup & Omarchy Integration Guide

Antigravity Hub provides a portable `x86_64` AppImage (built on Ubuntu 22.04 with Qt 6.8.3 LTS), a complete Arch Linux `PKGBUILD`, and a zero-hardcode local installer for the Qt6/QML desktop UI and Python daemon (`127.0.0.1:18088`).

## 1. Quick Install (Any `x86_64` Linux Distribution)

Run the tag-pinned installer (verifies `SHA256SUMS.txt` before installing):

```bash
curl -fsSL https://github.com/dunova/antigravity-hub/releases/download/v5.7.10/install.sh | bash
```

What this installs:
- Portable AppImage at `~/.local/share/antigravity-hub/Antigravity-Hub.AppImage` with an automatic FUSE fallback wrapper at `~/.local/bin/antigravity-hub`
- Python backend at `~/.local/share/antigravity-hub/backend/`
- Unified SVG and `16x16` to `512x512` PNG icons under `~/.local/share/icons/hicolor/`
- Desktop launcher at `~/.local/share/applications/antigravity-hub.desktop` with absolute `Exec=` path
- User daemon unit at `~/.config/systemd/user/antigravity-hub.service` (automatically skipped on non-systemd environments)

You can also download `Antigravity-Hub-v5.7.10-linux-x86_64.AppImage` directly from [GitHub Releases](https://github.com/dunova/antigravity-hub/releases/latest).

## 2. Arch Linux / Omarchy Package (`PKGBUILD`)

Install build dependencies and package system-wide with `makepkg`:

```bash
sudo pacman -S --needed base-devel qt6-base qt6-declarative qt6-svg hicolor-icon-theme python

git clone https://github.com/dunova/antigravity-hub.git
cd antigravity-hub
./bin/install --pkg
```

The Arch package installs:
- `/usr/bin/antigravity-hub`
- `/usr/share/antigravity-hub/` (Python backend)
- `/usr/lib/systemd/user/antigravity-hub.service`
- `/usr/share/applications/antigravity-hub.desktop`
- `/usr/share/icons/hicolor/` (SVG + `16x16` to `512x512` PNG icons)

Enable the system-installed user daemon:

```bash
systemctl --user enable --now antigravity-hub.service
```

> **Note on user unit shadowing**: If you previously installed a local user unit at `~/.config/systemd/user/antigravity-hub.service`, remove it after switching to the Arch package so it does not shadow `/usr/lib/systemd/user/antigravity-hub.service`.

## 3. Build & Local User Install from Source (No `sudo`)

```bash
git clone https://github.com/dunova/antigravity-hub.git
cd antigravity-hub
./bin/build
./bin/install --local
```

`./bin/install --local` compiles the binary, installs it to `~/.local/bin/antigravity-hub`, purges stale PNG icon caches, writes an absolute `Exec=` desktop entry, and renders `~/.config/systemd/user/antigravity-hub.service` dynamically from `deploy/antigravity-hub.service`.

To install only the daemon, icons, and desktop entry for an existing checkout:

```bash
./deploy/install_linux.sh
```

## 4. Service Status & Logs

```bash
systemctl --user status antigravity-hub.service
journalctl --user -u antigravity-hub.service -n 50 -f
tail -n 50 ~/.antigravity_hub/logs/server.log
```

## 5. Hyprland Window Rules

The Qt6 desktop window is designed as a compact `544px`-wide floating utility (`544x762` default, `544x496` minimum height). Add the following rules to `~/.config/hypr/hyprland.conf`:

```ini
windowrulev2 = float, class:^(antigravity-hub)$
windowrulev2 = size 544 762, class:^(antigravity-hub)$
windowrulev2 = center, class:^(antigravity-hub)$
```

## 6. Omarchy `colors.toml` Live Theme Sync

When theme mode is set to `Auto`, `src/theme.cpp` watches `~/.local/state/omarchy/current/theme/colors.toml` for live palette updates (such as Jade Horse, Everforest, Tokyo Night, or Flexoki Light) while preserving contrast and zero-radius geometry.

- Switch themes with `omarchy-theme-set <name>` and Antigravity Hub updates immediately without restart.
- Override theme mode in Preferences (`Auto`, `Dark`, or `Light`) or via CLI flag (`antigravity-hub --theme dark`).

## 7. Troubleshooting

- **Check daemon health**:
  ```bash
  curl -s http://127.0.0.1:18088/api/health
  ```
- **Verify offscreen rendering & tests**:
  ```bash
  QT_QPA_PLATFORM=offscreen ./bin/test
  ```
- **Refresh desktop and icon caches**:
  ```bash
  update-desktop-database ~/.local/share/applications
  gtk-update-icon-cache -f -t ~/.local/share/icons/hicolor
  ```
