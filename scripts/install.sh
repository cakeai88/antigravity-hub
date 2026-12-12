#!/usr/bin/env bash
# Antigravity Hub tag-pinned Linux installer with strict SHA-256 verification.
# Usage:
#   curl -fsSL https://github.com/dunova/antigravity-hub/releases/download/v5.9.2/install.sh | bash
set -euo pipefail

REPO="dunova/antigravity-hub"
TAG="${ANTIGRAVITY_HUB_VERSION:-v5.9.2}"
INSTALL_ROOT="${HOME}/.local/share/antigravity-hub"
BIN_DIR="${HOME}/.local/bin"
APP_DIR="${HOME}/.local/share/applications"
ICON_BASE="${HOME}/.local/share/icons/hicolor"
SERVICE_DIR="${HOME}/.config/systemd/user"

usage() {
  cat <<EOF
Usage: install.sh [OPTIONS]

Options:
  --version <vX.Y.Z>    Release tag to install (default: ${TAG})
  -h, --help            Show this help message
EOF
  exit 0
}

while [ "$#" -gt 0 ]; do
  case "$1" in
    --version) TAG="$2"; shift 2 ;;
    -h|--help) usage ;;
    *) echo "Unknown argument: $1" >&2; exit 2 ;;
  esac
done

case "$TAG" in
  v*) ;;
  *) TAG="v${TAG}" ;;
esac

if [ "$(uname -s)" != "Linux" ]; then
  echo "This installer is for Linux. On macOS, download the .dmg from GitHub Releases." >&2
  exit 1
fi

for cmd in curl tar python3; do
  if ! command -v "$cmd" >/dev/null 2>&1; then
    echo "Required tool not found: ${cmd}" >&2
    exit 1
  fi
done

RELEASE_URL="https://github.com/${REPO}/releases/download/${TAG}"
ARCH="$(uname -m)"
WORK_DIR="$(mktemp -d "${TMPDIR:-/tmp}/antigravity-hub-install.XXXXXX")"
cleanup() {
  rm -rf "$WORK_DIR"
}
trap cleanup EXIT

verify_checksum() {
  local filename="$1"
  local sums_file="$2"
  local expected actual
  expected="$(awk -v f="$filename" '$2 == f || $2 == ("*" f) {print $1; exit}' "$sums_file")"
  if [ -z "$expected" ]; then
    echo "Checksum entry missing for ${filename} in SHA256SUMS.txt" >&2
    return 1
  fi
  if command -v sha256sum >/dev/null 2>&1; then
    actual="$(sha256sum "${WORK_DIR}/${filename}" | awk '{print $1}')"
  else
    actual="$(python3 -c "import hashlib,sys; print(hashlib.sha256(open(sys.argv[1],'rb').read()).hexdigest())" "${WORK_DIR}/${filename}")"
  fi
  if [ "$actual" != "$expected" ]; then
    echo "SHA-256 mismatch for ${filename}: expected ${expected}, got ${actual}" >&2
    return 1
  fi
  echo "    Verified SHA-256: ${filename}"
}

echo "==> Installing Antigravity Hub ${TAG} (${ARCH})..."
curl -fL --retry 3 -o "${WORK_DIR}/SHA256SUMS.txt" "${RELEASE_URL}/SHA256SUMS.txt"

BACKEND_FILE="antigravity-hub-${TAG}-backend.tar.gz"
echo "==> Downloading ${BACKEND_FILE}..."
curl -fL --retry 3 -o "${WORK_DIR}/${BACKEND_FILE}" "${RELEASE_URL}/${BACKEND_FILE}"
verify_checksum "$BACKEND_FILE" "${WORK_DIR}/SHA256SUMS.txt"

mkdir -p \
  "${INSTALL_ROOT}/backend" \
  "${BIN_DIR}" \
  "${APP_DIR}" \
  "${ICON_BASE}/scalable/apps" \
  "${SERVICE_DIR}" \
  "${HOME}/.antigravity_hub/data" \
  "${HOME}/.antigravity_hub/logs"

rm -rf "${INSTALL_ROOT}/backend"
mkdir -p "${INSTALL_ROOT}/backend"
tar -xzf "${WORK_DIR}/${BACKEND_FILE}" -C "${INSTALL_ROOT}/backend"

if [ "$ARCH" = "x86_64" ]; then
  APPIMAGE_FILE="Antigravity-Hub-${TAG}-linux-x86_64.AppImage"
  echo "==> Downloading ${APPIMAGE_FILE}..."
  curl -fL --retry 3 -o "${WORK_DIR}/${APPIMAGE_FILE}" "${RELEASE_URL}/${APPIMAGE_FILE}"
  verify_checksum "$APPIMAGE_FILE" "${WORK_DIR}/SHA256SUMS.txt"

  install -Dm755 "${WORK_DIR}/${APPIMAGE_FILE}" "${INSTALL_ROOT}/Antigravity-Hub.AppImage"

  # Install wrapper with automatic FUSE fallback (--appimage-extract-and-run)
  cat > "${BIN_DIR}/antigravity-hub" <<'WRAPPER'
#!/usr/bin/env bash
set -euo pipefail
APPIMAGE="${HOME}/.local/share/antigravity-hub/Antigravity-Hub.AppImage"
if [ -c /dev/fuse ] && { ldconfig -p 2>/dev/null | grep -q 'libfuse\.so\.2' || [ -e /usr/lib/libfuse.so.2 ] || [ -e /lib/x86_64-linux-gnu/libfuse.so.2 ]; }; then
  exec "$APPIMAGE" "$@"
else
  exec "$APPIMAGE" --appimage-extract-and-run "$@"
fi
WRAPPER
  chmod 755 "${BIN_DIR}/antigravity-hub"
else
  echo "Note: Prebuilt AppImage targets x86_64; detected ${ARCH}."
  if command -v qmake6 >/dev/null 2>&1; then
    echo "      qmake6 is available if you wish to compile the Qt6 UI from source."
  fi
  echo "      Installing headless Web UI launcher at ${BIN_DIR}/antigravity-hub."
  cat > "${BIN_DIR}/antigravity-hub" <<'WEBWRAP'
#!/usr/bin/env bash
set -euo pipefail
PYTHON_BIN="$(command -v python3 || echo /usr/bin/python3)"
exec "$PYTHON_BIN" "${HOME}/.local/share/antigravity-hub/backend/start_hub.py" --port 18088 --open-browser "$@"
WEBWRAP
  chmod 755 "${BIN_DIR}/antigravity-hub"
fi

# Purge stale icons and install unified SVG + multi-size PNG icons
rm -f "${ICON_BASE}"/*/apps/antigravity-hub.png 2>/dev/null || true

SVG_SRC="${INSTALL_ROOT}/backend/assets/brand/antigravity-hub-icon.svg"
[ -f "$SVG_SRC" ] || SVG_SRC="${INSTALL_ROOT}/backend/pkgbuild/antigravity-hub.svg"
if [ -f "$SVG_SRC" ]; then
  install -Dm644 "$SVG_SRC" "${ICON_BASE}/scalable/apps/antigravity-hub.svg"
fi

for sz in 16 32 48 64 128 256 512; do
  PNG_SRC="${INSTALL_ROOT}/backend/assets/brand/icons/${sz}.png"
  if [ -f "$PNG_SRC" ]; then
    install -Dm644 "$PNG_SRC" "${ICON_BASE}/${sz}x${sz}/apps/antigravity-hub.png"
  fi
done

if command -v gtk-update-icon-cache >/dev/null 2>&1; then
  gtk-update-icon-cache -f -t "${ICON_BASE}" 2>/dev/null || true
fi

# Install desktop entry with absolute Exec path
DESKTOP_SRC="${INSTALL_ROOT}/backend/pkgbuild/antigravity-hub.desktop"
if [ -f "$DESKTOP_SRC" ]; then
  sed "s|^Exec=.*|Exec=${BIN_DIR}/antigravity-hub|" "$DESKTOP_SRC" > "${APP_DIR}/antigravity-hub.desktop"
  chmod 644 "${APP_DIR}/antigravity-hub.desktop"
  if command -v update-desktop-database >/dev/null 2>&1; then
    update-desktop-database "${APP_DIR}" 2>/dev/null || true
  fi
fi

# Render systemd user service dynamically
PYTHON_BIN="$(command -v python3 || echo /usr/bin/python3)"
SERVICE_TEMPLATE="${INSTALL_ROOT}/backend/deploy/antigravity-hub.service"
USER_UNIT="${SERVICE_DIR}/antigravity-hub.service"
if [ -f "$SERVICE_TEMPLATE" ]; then
  sed -e "s|@PYTHON_BIN@|${PYTHON_BIN}|g" \
      -e "s|@HUB_DIR@|${INSTALL_ROOT}/backend|g" \
      "$SERVICE_TEMPLATE" > "$USER_UNIT"
  chmod 644 "$USER_UNIT"

  if [ -f "/usr/lib/systemd/user/antigravity-hub.service" ]; then
    echo "Warning: ${USER_UNIT} shadows /usr/lib/systemd/user/antigravity-hub.service."
  fi

  if command -v systemctl >/dev/null 2>&1 && systemctl --user list-units >/dev/null 2>&1; then
    systemctl --user daemon-reload
    systemctl --user enable antigravity-hub.service >/dev/null 2>&1 || true
    systemctl --user restart antigravity-hub.service
    echo "==> Background daemon enabled and running on http://127.0.0.1:18088"
  else
    echo "Note: systemd --user unavailable; start daemon manually:"
    echo "      ${PYTHON_BIN} ${INSTALL_ROOT}/backend/start_hub.py --port 18088"
  fi
fi

echo "==> Antigravity Hub ${TAG} installed successfully."
echo "    Launch UI: ${BIN_DIR}/antigravity-hub"
echo "    Web UI:    http://127.0.0.1:18088"
