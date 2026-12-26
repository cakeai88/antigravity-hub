#!/usr/bin/env bash
# Build cross-distro Linux x86_64 AppImage (Ubuntu 22.04 + Qt 6.8 LTS baseline)
# and verified backend tarball for Antigravity Hub.
set -euo pipefail

REPO_ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"
VERSION=""
OUTPUT_DIR="${REPO_ROOT}/dist"
SKIP_BUILD="0"
TOOLS_DIR="${ANTIGRAVITY_HUB_TOOLS_DIR:-/tmp/antigravity-hub-linuxdeploy}"

usage() {
  cat <<EOF
Usage: $0 [OPTIONS]

Options:
  --version <semver>     Release version string (default: read from VERSION)
  --output-dir <dir>     Output directory (default: dist)
  --skip-build           Reuse existing build/antigravity-hub binary
  -h, --help             Show this help message
EOF
  exit 0
}

while [ "$#" -gt 0 ]; do
  case "$1" in
    --version) VERSION="$2"; shift 2 ;;
    --output-dir) OUTPUT_DIR="$2"; shift 2 ;;
    --skip-build) SKIP_BUILD="1"; shift ;;
    -h|--help) usage ;;
    *) echo "Unknown argument: $1" >&2; exit 2 ;;
  esac
done

if [ -z "$VERSION" ]; then
  if [ -f "${REPO_ROOT}/VERSION" ]; then
    VERSION="$(tr -d '[:space:]' < "${REPO_ROOT}/VERSION")"
  else
    echo "Missing VERSION file and --version not specified" >&2
    exit 1
  fi
fi

mkdir -p "$OUTPUT_DIR" "$TOOLS_DIR"

if [ "$SKIP_BUILD" != "1" ]; then
  echo "==> [1/4] Building Qt6 antigravity-hub binary..."
  "${REPO_ROOT}/bin/build"
fi

if [ ! -x "${REPO_ROOT}/build/antigravity-hub" ]; then
  echo "Missing compiled binary: ${REPO_ROOT}/build/antigravity-hub" >&2
  exit 1
fi

WORK_DIR="$(mktemp -d "${TMPDIR:-/tmp}/antigravity-hub-appimage.XXXXXX")"
cleanup() {
  rm -rf "$WORK_DIR"
}
trap cleanup EXIT

APPDIR="${WORK_DIR}/AppDir"
mkdir -p \
  "${APPDIR}/usr/bin" \
  "${APPDIR}/usr/share/antigravity-hub" \
  "${APPDIR}/usr/share/applications" \
  "${APPDIR}/usr/share/icons/hicolor/scalable/apps" \
  "${APPDIR}/usr/share/icons/hicolor/256x256/apps"

echo "==> [2/4] Assembling AppDir and embedded backend..."
install -Dm755 "${REPO_ROOT}/build/antigravity-hub" "${APPDIR}/usr/bin/antigravity-hub"

cp "${REPO_ROOT}/start_hub.py" "${APPDIR}/usr/share/antigravity-hub/start_hub.py"
printf '%s\n' "$VERSION" > "${APPDIR}/usr/share/antigravity-hub/VERSION"
for sub in core hub cli; do
  cp -a "${REPO_ROOT}/${sub}" "${APPDIR}/usr/share/antigravity-hub/${sub}"
  find "${APPDIR}/usr/share/antigravity-hub/${sub}" -type d -name '__pycache__' -exec rm -rf {} + 2>/dev/null || true
  find "${APPDIR}/usr/share/antigravity-hub/${sub}" -type f \( -name '*.pyc' -o -name '*.pyo' \) -delete 2>/dev/null || true
done
if [ -d "${REPO_ROOT}/hub/templates" ] && [ ! -d "${APPDIR}/usr/share/antigravity-hub/hub/templates" ]; then
  echo "AppDir backend missing hub/templates directory" >&2
  exit 1
fi
python3 -B -m py_compile "${APPDIR}/usr/share/antigravity-hub/start_hub.py" \
  "${APPDIR}/usr/share/antigravity-hub"/core/*.py \
  "${APPDIR}/usr/share/antigravity-hub"/hub/*.py \
  "${APPDIR}/usr/share/antigravity-hub"/cli/*.py

install -Dm644 "${REPO_ROOT}/pkgbuild/antigravity-hub.desktop" \
  "${APPDIR}/usr/share/applications/antigravity-hub.desktop"
install -Dm644 "${REPO_ROOT}/pkgbuild/antigravity-hub.svg" \
  "${APPDIR}/usr/share/icons/hicolor/scalable/apps/antigravity-hub.svg"

ICON_256="${REPO_ROOT}/assets/brand/icons/256.png"
if [ -f "$ICON_256" ]; then
  install -Dm644 "$ICON_256" "${APPDIR}/usr/share/icons/hicolor/256x256/apps/antigravity-hub.png"
else
  echo "Missing 256px brand icon: ${ICON_256}" >&2
  exit 1
fi

echo "==> [3/4] Packaging standalone backend tarball..."
BACKEND_STAGE="${WORK_DIR}/backend-stage"
mkdir -p \
  "${BACKEND_STAGE}/deploy" \
  "${BACKEND_STAGE}/pkgbuild" \
  "${BACKEND_STAGE}/assets/brand/icons"

cp "${REPO_ROOT}/start_hub.py" "${BACKEND_STAGE}/start_hub.py"
printf '%s\n' "$VERSION" > "${BACKEND_STAGE}/VERSION"
for sub in core hub cli; do
  cp -a "${REPO_ROOT}/${sub}" "${BACKEND_STAGE}/${sub}"
  find "${BACKEND_STAGE}/${sub}" -type d -name '__pycache__' -exec rm -rf {} + 2>/dev/null || true
  find "${BACKEND_STAGE}/${sub}" -type f \( -name '*.pyc' -o -name '*.pyo' \) -delete 2>/dev/null || true
done
cp "${REPO_ROOT}/deploy/antigravity-hub.service" "${BACKEND_STAGE}/deploy/"
cp "${REPO_ROOT}/pkgbuild/antigravity-hub.desktop" "${BACKEND_STAGE}/pkgbuild/"
cp "${REPO_ROOT}/pkgbuild/antigravity-hub.svg" "${BACKEND_STAGE}/pkgbuild/"
if [ -f "${REPO_ROOT}/assets/brand/antigravity-hub-icon.svg" ]; then
  cp "${REPO_ROOT}/assets/brand/antigravity-hub-icon.svg" "${BACKEND_STAGE}/assets/brand/"
fi
for sz in 16 32 48 64 128 256 512; do
  if [ -f "${REPO_ROOT}/assets/brand/icons/${sz}.png" ]; then
    cp "${REPO_ROOT}/assets/brand/icons/${sz}.png" "${BACKEND_STAGE}/assets/brand/icons/"
  fi
done

BACKEND_TARBALL="${OUTPUT_DIR}/antigravity-hub-v${VERSION}-backend.tar.gz"
tar -C "$BACKEND_STAGE" -czf "$BACKEND_TARBALL" .

echo "==> [4/4] Bundling Qt6 AppImage via linuxdeploy + linuxdeploy-plugin-qt..."
LINUXDEPLOY="${TOOLS_DIR}/linuxdeploy-x86_64.AppImage"
LINUXDEPLOY_QT="${TOOLS_DIR}/linuxdeploy-plugin-qt-x86_64.AppImage"

if [ ! -x "$LINUXDEPLOY" ]; then
  curl -fL --retry 3 -o "$LINUXDEPLOY" \
    "https://github.com/linuxdeploy/linuxdeploy/releases/download/continuous/linuxdeploy-x86_64.AppImage"
  chmod +x "$LINUXDEPLOY"
fi

if [ ! -x "$LINUXDEPLOY_QT" ]; then
  curl -fL --retry 3 -o "$LINUXDEPLOY_QT" \
    "https://github.com/linuxdeploy/linuxdeploy-plugin-qt/releases/download/continuous/linuxdeploy-plugin-qt-x86_64.AppImage"
  chmod +x "$LINUXDEPLOY_QT"
fi

QMAKE_BIN="$(command -v qmake6 || command -v qmake || true)"
if [ -z "$QMAKE_BIN" ]; then
  echo "qmake6 / qmake not found in PATH" >&2
  exit 1
fi

export APPIMAGE_EXTRACT_AND_RUN=1
export PATH="${TOOLS_DIR}:${PATH}"
export QMAKE="$QMAKE_BIN"
export QML_SOURCES_PATHS="${REPO_ROOT}/src"
export EXTRA_QT_PLUGINS="svg;iconengines;wayland-graphics-integration-client;wayland-shell-integration;platforms"
export OUTPUT="${OUTPUT_DIR}/Antigravity-Hub-v${VERSION}-linux-x86_64.AppImage"
export VERSION="$VERSION"

"$LINUXDEPLOY" \
  --appdir "$APPDIR" \
  --desktop-file "${APPDIR}/usr/share/applications/antigravity-hub.desktop" \
  --icon-file "${APPDIR}/usr/share/icons/hicolor/256x256/apps/antigravity-hub.png" \
  --plugin qt \
  --output appimage

chmod +x "$OUTPUT"
sha256sum "$OUTPUT" "$BACKEND_TARBALL"
echo "AppImage ready: ${OUTPUT}"
