#!/usr/bin/env bash
# Antigravity Hub Linux daemon, icon, and desktop entry installer
set -euo pipefail

HUB_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
PYTHON_BIN="$(command -v python3 || echo /usr/bin/python3)"
EXEC_BIN="${HOME}/.local/bin/antigravity-hub"

while [ "$#" -gt 0 ]; do
  case "$1" in
    --hub-dir) HUB_DIR="$2"; shift 2 ;;
    --python) PYTHON_BIN="$2"; shift 2 ;;
    --exec-bin) EXEC_BIN="$2"; shift 2 ;;
    *) echo "Unknown argument: $1" >&2; exit 2 ;;
  esac
done

SERVICE_DIR="${HOME}/.config/systemd/user"
APP_DIR="${HOME}/.local/share/applications"
ICON_BASE="${HOME}/.local/share/icons/hicolor"
SCALABLE_DIR="${ICON_BASE}/scalable/apps"

echo "==> Deploying Antigravity Hub on Linux (hub dir: ${HUB_DIR})..."

# 1. Ensure runtime directories exist
mkdir -p "${HOME}/.antigravity_hub/data"
mkdir -p "${HOME}/.antigravity_hub/logs"
mkdir -p "${HOME}/.antigravity_hub/browser_profiles"
mkdir -p "${SERVICE_DIR}" "${APP_DIR}" "${SCALABLE_DIR}"

# 2. Purge stale PNG icons and install unified SVG + multi-size PNG icons
rm -f "${ICON_BASE}"/*/apps/antigravity-hub.png 2>/dev/null || true

SVG_SRC="${HUB_DIR}/assets/brand/antigravity-hub-icon.svg"
[ -f "${SVG_SRC}" ] || SVG_SRC="${HUB_DIR}/pkgbuild/antigravity-hub.svg"
if [ -f "${SVG_SRC}" ]; then
  install -Dm644 "${SVG_SRC}" "${SCALABLE_DIR}/antigravity-hub.svg"
fi

for sz in 16 32 48 64 128 256 512; do
  PNG_SRC="${HUB_DIR}/assets/brand/icons/${sz}.png"
  if [ -f "${PNG_SRC}" ]; then
    install -Dm644 "${PNG_SRC}" "${ICON_BASE}/${sz}x${sz}/apps/antigravity-hub.png"
  fi
done

if command -v gtk-update-icon-cache >/dev/null 2>&1; then
  gtk-update-icon-cache -f -t "${ICON_BASE}" 2>/dev/null || true
fi

# 3. Install desktop entry with absolute Exec path
DESKTOP_SRC="${HUB_DIR}/pkgbuild/antigravity-hub.desktop"
if [ -f "${DESKTOP_SRC}" ]; then
  sed "s|^Exec=.*|Exec=${EXEC_BIN}|" "${DESKTOP_SRC}" > "${APP_DIR}/antigravity-hub.desktop"
  chmod 644 "${APP_DIR}/antigravity-hub.desktop"
  if command -v update-desktop-database >/dev/null 2>&1; then
    update-desktop-database "${APP_DIR}" 2>/dev/null || true
  fi
  echo "==> Desktop launcher registered: ${APP_DIR}/antigravity-hub.desktop (Exec=${EXEC_BIN})"
fi

# 4. Render systemd user service dynamically from template
SERVICE_TEMPLATE="${HUB_DIR}/deploy/antigravity-hub.service"
USER_UNIT="${SERVICE_DIR}/antigravity-hub.service"
if [ -f "${SERVICE_TEMPLATE}" ]; then
  sed -e "s|@PYTHON_BIN@|${PYTHON_BIN}|g" \
      -e "s|@HUB_DIR@|${HUB_DIR}|g" \
      "${SERVICE_TEMPLATE}" > "${USER_UNIT}"
  chmod 644 "${USER_UNIT}"

  if [ -f "/usr/lib/systemd/user/antigravity-hub.service" ]; then
    echo "Warning: ${USER_UNIT} shadows /usr/lib/systemd/user/antigravity-hub.service."
    echo "         Remove ${USER_UNIT} if you installed the system Arch package."
  fi

  if command -v systemctl >/dev/null 2>&1 && systemctl --user list-units >/dev/null 2>&1; then
    systemctl --user daemon-reload
    systemctl --user enable antigravity-hub.service
    systemctl --user restart antigravity-hub.service
    sleep 1
    if systemctl --user is-active --quiet antigravity-hub.service; then
      echo "==> Antigravity Hub daemon is running (http://127.0.0.1:18088)"
    else
      echo "Warning: antigravity-hub.service did not reach active state."
      echo "         Check logs: journalctl --user -u antigravity-hub.service -n 50"
    fi
  else
    echo "Note: systemd --user session is unavailable in this environment; skipped systemctl."
    echo "      Start manually: ${PYTHON_BIN} ${HUB_DIR}/start_hub.py --port 18088"
  fi
fi
