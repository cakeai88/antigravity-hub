# Linux Setup & Omarchy Integration Guide

Antigravity Hub ships a native Qt6/QML desktop client (`antigravity-hub`) alongside the local Python daemon (`start_hub.py` on `127.0.0.1:18088`).

## 1. Dependencies (Arch Linux / Omarchy)

Install Qt6 runtime and build dependencies:

```bash
sudo pacman -S --needed qt6-base qt6-declarative qt6-svg hicolor-icon-theme python
```

## 2. Build from Source

Use the repository build script (`qmake6` + `make`):

```bash
git clone https://github.com/dunova/antigravity-hub.git
cd antigravity-hub
./bin/build
```

The compiled binary is output to `build/antigravity-hub`.

## 3. Installation Options

### Option A: Local User Install (No `sudo`)

Installs the binary to `~/.local/bin/antigravity-hub`, desktop entry to `~/.local/share/applications/`, and SVG icon to `~/.local/share/icons/hicolor/scalable/apps/`:

```bash
./bin/install --local
```

### Option B: Arch Package (`PKGBUILD`)

Builds and installs system-wide (`/usr/bin/antigravity-hub`) using `pkgbuild/PKGBUILD` and `makepkg -fsi --noconfirm`:

```bash
./bin/install --pkg
```

Or run `makepkg` directly inside `pkgbuild/`:

```bash
cd pkgbuild
makepkg -fsi --noconfirm
```

## 4. Background Daemon (`systemd --user`)

To run the local Python daemon automatically on login, use `deploy/install_linux.sh` or install `deploy/antigravity-hub.service` manually:

```bash
./deploy/install_linux.sh
```

Or configure the unit manually:

```bash
mkdir -p ~/.config/systemd/user ~/.antigravity_hub/data
cp deploy/antigravity-hub.service ~/.config/systemd/user/antigravity-hub.service
systemctl --user daemon-reload
systemctl --user enable --now antigravity-hub.service
```

The service runs `start_hub.py --port 18088` with `ANTIGRAVITY_HUB_DIR=%h/.antigravity_hub` and a `256M` memory cap.

Check service status and logs:

```bash
systemctl --user status antigravity-hub.service
journalctl --user -u antigravity-hub.service -n 50 -f
```

## 5. Hyprland Window Rules

The native Qt6 window is designed as a compact `544px`-wide floating utility (`544x762` default, `544x496` minimum height). Add the following rules to `~/.config/hypr/hyprland.conf` (or your Omarchy window rules file):

```ini
windowrulev2 = float, class:^(antigravity-hub)$
windowrulev2 = size 544 762, class:^(antigravity-hub)$
windowrulev2 = center, class:^(antigravity-hub)$
```

## 6. Omarchy `colors.toml` Live Theme Sync

When theme mode is set to `Auto`, `src/theme.cpp` watches `~/.local/state/omarchy/current/theme/colors.toml` for live palette updates (such as Jade Horse, Everforest, Tokyo Night, or Flexoki Light) while preserving WCAG AA+ contrast and zero-radius geometry.

- Switch themes with Omarchy (`omarchy-theme-set <name>`) and Antigravity Hub updates immediately without restart.
- Override theme mode in Settings (`Auto`, `Dark`, or `Light`) or via CLI flag (`antigravity-hub --theme dark`).

## 7. Troubleshooting

- **Daemon offline banner in Qt6 UI**: Ensure `antigravity-hub.service` is active or start the backend manually with `python3 start_hub.py --port 18088`.
- **Verify offscreen rendering & tests**:
  ```bash
  QT_QPA_PLATFORM=offscreen ./bin/test
  ```
- **Icon or desktop entry missing after local install**:
  ```bash
  update-desktop-database ~/.local/share/applications
  gtk-update-icon-cache -f -t ~/.local/share/icons/hicolor
  ```
