#!/usr/bin/env bash
# Build self-contained macOS .app bundle and .dmg for Antigravity Hub.
# Embeds pinned Astral python-build-standalone runtime into Contents/Frameworks/python/,
# builds appIcon.icns via sips + iconutil (zero Homebrew librsvg required),
# performs inside-out codesign verification, and creates a compressed UDZO DMG.
set -euo pipefail

REPO_ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"
LOCK_FILE="${REPO_ROOT}/deploy/macos/python-standalone.lock"

ARCH="$(uname -m)"
VERSION=""
OUTPUT_DIR="${REPO_ROOT}/dist"
SIGN_IDENTITY="-"
NOTARIZE="0"
CACHE_DIR="${ANTIGRAVITY_HUB_PYCACHE:-/tmp/antigravity-hub-pycache}"

usage() {
  cat <<EOF
Usage: $0 [OPTIONS]

Options:
  --arch <arm64|x86_64>      Target macOS architecture (default: host arch)
  --version <semver>         Bundle version string (default: read from VERSION)
  --output-dir <dir>         Output directory for .app and .dmg (default: dist)
  --sign-identity <id>       Codesign identity or '-' for ad-hoc (default: '-')
  --notarize                 Submit DMG via xcrun notarytool if credentials exist
  -h, --help                 Show this help message
EOF
  exit 0
}

while [ "$#" -gt 0 ]; do
  case "$1" in
    --arch) ARCH="$2"; shift 2 ;;
    --version) VERSION="$2"; shift 2 ;;
    --output-dir) OUTPUT_DIR="$2"; shift 2 ;;
    --sign-identity) SIGN_IDENTITY="$2"; shift 2 ;;
    --notarize) NOTARIZE="1"; shift ;;
    -h|--help) usage ;;
    *) echo "Unknown argument: $1" >&2; exit 2 ;;
  esac
done

if [ "$ARCH" != "arm64" ] && [ "$ARCH" != "x86_64" ]; then
  echo "Unsupported --arch: ${ARCH} (expected arm64 or x86_64)" >&2
  exit 2
fi

if [ -z "$VERSION" ]; then
  if [ -f "${REPO_ROOT}/VERSION" ]; then
    VERSION="$(tr -d '[:space:]' < "${REPO_ROOT}/VERSION")"
  else
    echo "Missing VERSION file and --version not specified" >&2
    exit 1
  fi
fi

if [ ! -f "$LOCK_FILE" ]; then
  echo "Missing Python runtime lockfile: ${LOCK_FILE}" >&2
  exit 1
fi

# shellcheck disable=SC1090
source "$LOCK_FILE"

if [ "$ARCH" = "arm64" ]; then
  PY_URL="${ARM64_URL}"
  PY_SHA256="${ARM64_SHA256}"
else
  PY_URL="${X86_64_URL}"
  PY_SHA256="${X86_64_SHA256}"
fi

WORK_DIR="$(mktemp -d "${TMPDIR:-/tmp}/antigravity-hub-dmg.XXXXXX")"
cleanup() {
  rm -rf "$WORK_DIR"
}
trap cleanup EXIT

APP_NAME="Antigravity Hub.app"
APP_BUNDLE="${WORK_DIR}/${APP_NAME}"
MACOS_DIR="${APP_BUNDLE}/Contents/MacOS"
RES_DIR="${APP_BUNDLE}/Contents/Resources"
BACKEND_DIR="${RES_DIR}/backend"
PY_DEST="${RES_DIR}/python"

mkdir -p "$MACOS_DIR" "$RES_DIR" "$BACKEND_DIR" "$PY_DEST" "$OUTPUT_DIR" "$CACHE_DIR"

MACOS_MIN_VERSION="12.0"
echo "==> [1/7] Compiling AntigravityHub.swift (${ARCH}-apple-macos${MACOS_MIN_VERSION})..."
if ! swiftc -O -warnings-as-errors \
  -target "${ARCH}-apple-macos${MACOS_MIN_VERSION}" \
  -framework Cocoa \
  -framework WebKit \
  "${REPO_ROOT}/deploy/macos/AntigravityHub.swift" \
  -o "${MACOS_DIR}/AntigravityHub"; then
  if [ "$ARCH" = "x86_64" ]; then
    echo "    Retrying x86_64 cross-compile with macOS 13.0 target (Apple Silicon CLT compatibility)..."
    MACOS_MIN_VERSION="13.0"
    swiftc -O -warnings-as-errors \
      -target "${ARCH}-apple-macos${MACOS_MIN_VERSION}" \
      -framework Cocoa \
      -framework WebKit \
      "${REPO_ROOT}/deploy/macos/AntigravityHub.swift" \
      -o "${MACOS_DIR}/AntigravityHub"
  else
    exit 1
  fi
fi
chmod 755 "${MACOS_DIR}/AntigravityHub"

BUILT_ARCHS="$(lipo -archs "${MACOS_DIR}/AntigravityHub")"
echo "    lipo -archs: ${BUILT_ARCHS}"
case " ${BUILT_ARCHS} " in
  *" ${ARCH} "*) ;;
  *) echo "Architecture verification failed: expected ${ARCH}, got ${BUILT_ARCHS}" >&2; exit 1 ;;
esac

echo "==> [2/7] Building appIcon.icns via sips + iconutil..."
ICON_PNG_1024="${REPO_ROOT}/assets/brand/icons/1024.png"
ICONSET_DIR="${WORK_DIR}/appIcon.iconset"
mkdir -p "$ICONSET_DIR"

if [ ! -f "$ICON_PNG_1024" ]; then
  if command -v rsvg-convert >/dev/null 2>&1 && [ -f "${REPO_ROOT}/assets/brand/antigravity-hub-icon.svg" ]; then
    ICON_PNG_1024="${WORK_DIR}/master_1024.png"
    rsvg-convert -w 1024 -h 1024 "${REPO_ROOT}/assets/brand/antigravity-hub-icon.svg" -o "$ICON_PNG_1024"
  else
    echo "Missing master 1024px icon: ${ICON_PNG_1024}" >&2
    exit 1
  fi
fi

sips -z 16 16     "$ICON_PNG_1024" --out "${ICONSET_DIR}/icon_16x16.png" >/dev/null
sips -z 32 32     "$ICON_PNG_1024" --out "${ICONSET_DIR}/icon_16x16@2x.png" >/dev/null
sips -z 32 32     "$ICON_PNG_1024" --out "${ICONSET_DIR}/icon_32x32.png" >/dev/null
sips -z 64 64     "$ICON_PNG_1024" --out "${ICONSET_DIR}/icon_32x32@2x.png" >/dev/null
sips -z 128 128   "$ICON_PNG_1024" --out "${ICONSET_DIR}/icon_128x128.png" >/dev/null
sips -z 256 256   "$ICON_PNG_1024" --out "${ICONSET_DIR}/icon_128x128@2x.png" >/dev/null
sips -z 256 256   "$ICON_PNG_1024" --out "${ICONSET_DIR}/icon_256x256.png" >/dev/null
sips -z 512 512   "$ICON_PNG_1024" --out "${ICONSET_DIR}/icon_256x256@2x.png" >/dev/null
sips -z 512 512   "$ICON_PNG_1024" --out "${ICONSET_DIR}/icon_512x512.png" >/dev/null
cp "$ICON_PNG_1024" "${ICONSET_DIR}/icon_512x512@2x.png"
iconutil -c icns "$ICONSET_DIR" -o "${RES_DIR}/appIcon.icns"

echo "==> [3/7] Bundling clean backend into Contents/Resources/backend/..."
cp "${REPO_ROOT}/start_hub.py" "${BACKEND_DIR}/start_hub.py"
printf '%s\n' "$VERSION" > "${BACKEND_DIR}/VERSION"
for sub in core hub cli; do
  rsync -a \
    --exclude='__pycache__' \
    --exclude='*.pyc' \
    --exclude='*.pyo' \
    --exclude='.DS_Store' \
    "${REPO_ROOT}/${sub}/" "${BACKEND_DIR}/${sub}/"
done

echo "==> [4/7] Downloading & verifying Astral Python ${PYTHON_VERSION} (${ARCH})..."
TARBALL_NAME="cpython-${PYTHON_VERSION}-${RELEASE_TAG}-${ARCH}.tar.gz"
TARBALL_PATH="${CACHE_DIR}/${TARBALL_NAME}"

verify_sha256() {
  local file="$1"
  local expected="$2"
  local actual
  actual="$(shasum -a 256 "$file" | awk '{print $1}')"
  [ "$actual" = "$expected" ]
}

if [ -f "$TARBALL_PATH" ] && ! verify_sha256 "$TARBALL_PATH" "$PY_SHA256"; then
  echo "    Cached tarball checksum mismatch; redownloading..."
  rm -f "$TARBALL_PATH"
fi

if [ ! -f "$TARBALL_PATH" ]; then
  curl -fL --retry 3 --retry-delay 2 -o "${TARBALL_PATH}.part" "$PY_URL"
  mv "${TARBALL_PATH}.part" "$TARBALL_PATH"
fi

if ! verify_sha256 "$TARBALL_PATH" "$PY_SHA256"; then
  echo "SHA-256 verification FAILED for ${TARBALL_PATH}" >&2
  rm -f "$TARBALL_PATH"
  exit 1
fi

tar -xzf "$TARBALL_PATH" -C "$PY_DEST" --strip-components=1

# Trim unused stdlib, headers, Tcl/Tk, pkgconfig, and build cruft to keep bundle lean and codesign-strict
rm -rf "${PY_DEST}/include" "${PY_DEST}/share" "${PY_DEST}/lib/pkgconfig" \
  "${PY_DEST}/lib"/tcl* "${PY_DEST}/lib"/tk* "${PY_DEST}/lib"/itcl* \
  "${PY_DEST}/lib"/thread* "${PY_DEST}/lib"/tdbc* \
  "${PY_DEST}/lib"/libtcl* "${PY_DEST}/lib"/libtk* \
  "${PY_DEST}/bin"/pip* "${PY_DEST}/bin"/2to3* "${PY_DEST}/bin"/idle* "${PY_DEST}/bin"/pydoc* \
  "${PY_DEST}/bin"/python3*-config "${PY_DEST}/bin"/python-config
for trim_dir in test idlelib tkinter turtledemo ensurepip; do
  rm -rf "${PY_DEST}/lib/python3.12/${trim_dir}"
done
find "$PY_DEST" -type d -name '__pycache__' -exec rm -rf {} + 2>/dev/null || true
find "$PY_DEST" -type f \( -name '*.pyc' -o -name '*.pyo' -o -name '*.a' \) -delete 2>/dev/null || true

echo "==> [5/7] Running backend compile and runtime checks..."
PY_FILES=("${BACKEND_DIR}/start_hub.py")
while IFS= read -r -d '' pyf; do
  PY_FILES+=("$pyf")
done < <(find "${BACKEND_DIR}/core" "${BACKEND_DIR}/hub" "${BACKEND_DIR}/cli" -type f -name '*.py' -print0)
python3 -m py_compile "${PY_FILES[@]}"

if [ -d "${REPO_ROOT}/hub/templates" ] && [ ! -d "${BACKEND_DIR}/hub/templates" ]; then
  echo "Bundled backend missing hub/templates directory" >&2
  exit 1
fi

HOST_ARCH="$(uname -m)"
if [ "$HOST_ARCH" = "$ARCH" ]; then
  echo "    Host arch matches target (${ARCH}); verifying bundled Python TLS & imports..."
  PYTHONPATH="${BACKEND_DIR}" SSL_CERT_FILE=/etc/ssl/cert.pem PYTHONNOUSERSITE=1 \
    "${PY_DEST}/bin/python3" -c \
    "import ssl, urllib.request, start_hub, hub.server, core.fleet_sync, core.fs_atomic, core.time_utils, core.http_utils, core.antiban, core.rotator, core.switcher, cli.unblock_wizard; ctx = ssl.create_default_context(); ctx.load_verify_locations('/etc/ssl/cert.pem'); print('BUNDLED_PYTHON_OK')"
else
  echo "    Cross-arch build (host=${HOST_ARCH}, target=${ARCH}); skipping bundled binary execution."
fi

echo "==> [6/7] Writing tightened Info.plist and performing inside-out codesign..."
cat > "${APP_BUNDLE}/Contents/Info.plist" <<EOF
<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN" "http://www.apple.com/DTDs/PropertyList-1.0.dtd">
<plist version="1.0">
<dict>
    <key>CFBundleDevelopmentRegion</key>
    <string>en</string>
    <key>CFBundleDisplayName</key>
    <string>Antigravity Hub</string>
    <key>CFBundleExecutable</key>
    <string>AntigravityHub</string>
    <key>CFBundleIconFile</key>
    <string>appIcon</string>
    <key>CFBundleIdentifier</key>
    <string>com.dunova.antigravity-hub</string>
    <key>CFBundleInfoDictionaryVersion</key>
    <string>6.0</string>
    <key>CFBundleName</key>
    <string>Antigravity Hub</string>
    <key>CFBundlePackageType</key>
    <string>APPL</string>
    <key>CFBundleShortVersionString</key>
    <string>${VERSION}</string>
    <key>CFBundleVersion</key>
    <string>${VERSION}</string>
    <key>LSMinimumSystemVersion</key>
    <string>${MACOS_MIN_VERSION}</string>
    <key>NSHighResolutionCapable</key>
    <true/>
    <key>NSAppTransportSecurity</key>
    <dict>
        <key>NSAllowsLocalNetworking</key>
        <true/>
    </dict>
</dict>
</plist>
EOF
plutil -lint "${APP_BUNDLE}/Contents/Info.plist"

SIGN_ARGS=(--force --sign "$SIGN_IDENTITY")
if [ "$SIGN_IDENTITY" != "-" ]; then
  SIGN_ARGS+=(--options runtime --timestamp)
fi

# Inside-out signing: every Mach-O file inside python -> main binary -> .app bundle
while IFS= read -r -d '' binfile; do
  if file -b "$binfile" | grep -q 'Mach-O'; then
    codesign "${SIGN_ARGS[@]}" "$binfile"
  fi
done < <(find "$PY_DEST" -type f \( -name '*.dylib' -o -name '*.so' -o -path '*/bin/python3*' \) -print0)

codesign "${SIGN_ARGS[@]}" "${MACOS_DIR}/AntigravityHub"
codesign "${SIGN_ARGS[@]}" "$APP_BUNDLE"
codesign --verify --deep --strict --verbose=2 "$APP_BUNDLE"

echo "==> [7/7] Packaging compressed DMG..."
STAGE_DIR="${WORK_DIR}/dmg-stage"
mkdir -p "$STAGE_DIR"
ditto "$APP_BUNDLE" "${STAGE_DIR}/${APP_NAME}"
ln -s /Applications "${STAGE_DIR}/Applications"

cat > "${STAGE_DIR}/INSTALL.txt" <<EOF
Antigravity Hub v${VERSION} (macOS ${ARCH})
================================================

1. Drag "Antigravity Hub.app" into the "Applications" folder.
2. Launch Antigravity Hub from Applications.

First launch on macOS Sequoia (unsigned / ad-hoc builds):
- If macOS blocks the first launch, open:
  System Settings > Privacy & Security > Open Anyway
- Or clear the quarantine attribute in Terminal:
  xattr -dr com.apple.quarantine "/Applications/Antigravity Hub.app"

Optional background daemon at login:
- Once Antigravity Hub.app is running from /Applications, open the menu bar:
  Antigravity Hub > Keep Daemon Running at Login
EOF

DMG_NAME="Antigravity-Hub-v${VERSION}-macos-${ARCH}.dmg"
DMG_PATH="${OUTPUT_DIR}/${DMG_NAME}"
rm -f "$DMG_PATH"

hdiutil create \
  -volname "Antigravity Hub ${VERSION}" \
  -srcfolder "$STAGE_DIR" \
  -ov \
  -format UDZO \
  "$DMG_PATH"

if [ "$NOTARIZE" = "1" ] && [ "$SIGN_IDENTITY" != "-" ]; then
  if [ -n "${APPLE_NOTARY_KEY_PATH:-}" ] && [ -n "${APPLE_NOTARY_KEY_ID:-}" ] && [ -n "${APPLE_NOTARY_ISSUER_ID:-}" ]; then
    echo "==> Submitting DMG for Apple notarization..."
    xcrun notarytool submit "$DMG_PATH" \
      --key "$APPLE_NOTARY_KEY_PATH" \
      --key-id "$APPLE_NOTARY_KEY_ID" \
      --issuer "$APPLE_NOTARY_ISSUER_ID" \
      --wait
    xcrun stapler staple "$DMG_PATH"
    xcrun stapler validate "$DMG_PATH"
  else
    echo "Skipping notarization: APPLE_NOTARY_KEY_PATH/KEY_ID/ISSUER_ID not fully configured."
  fi
fi

shasum -a 256 "$DMG_PATH"
echo "DMG ready: ${DMG_PATH}"
