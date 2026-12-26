#!/usr/bin/env bash
# Manage Antigravity Hub macOS background daemon inside the user's Aqua GUI launchd domain.
# Running under gui/<uid> (LimitLoadToSessionType=Aqua) avoids SSH session Keychain -25308 errors.
set -euo pipefail

SCRIPT_REPO_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"
LABEL="com.dunova.antigravity-hub.daemon"
REPO_DIR=""
PORT="18088"
NICE_LEVEL=""
PY_BIN=""
UNINSTALL="0"

while [ "$#" -gt 0 ]; do
  case "$1" in
    --repo) REPO_DIR="$2"; shift 2 ;;
    --port) PORT="$2"; shift 2 ;;
    --nice) NICE_LEVEL="$2"; shift 2 ;;
    --python) PY_BIN="$2"; shift 2 ;;
    --uninstall) UNINSTALL="1"; shift ;;
    *) echo "Unknown argument: $1" >&2; exit 2 ;;
  esac
done

UID_NUM="$(id -u)"
DOMAIN="gui/${UID_NUM}"
PLIST_DIR="$HOME/Library/LaunchAgents"
PLIST_PATH="${PLIST_DIR}/${LABEL}.plist"
LOG_DIR="$HOME/Library/Logs"
LOG_PATH="${LOG_DIR}/antigravity-hub.log"

if [ "$UNINSTALL" = "1" ]; then
  launchctl bootout "${DOMAIN}/${LABEL}" 2>/dev/null || true
  rm -f "$PLIST_PATH"
  echo "UNINSTALLED=${PLIST_PATH}"
  exit 0
fi

# Auto-detect backend directory (repo script location -> /Applications .app -> ~/Applications .app -> legacy fallback)
if [ -z "$REPO_DIR" ]; then
  for cand_dir in \
    "$SCRIPT_REPO_DIR" \
    "/Applications/Antigravity Hub.app/Contents/Resources/backend" \
    "$HOME/Applications/Antigravity Hub.app/Contents/Resources/backend" \
    "$HOME/Projects/antigravity-hub"; do
    if [ -f "${cand_dir}/start_hub.py" ]; then
      REPO_DIR="$cand_dir"
      break
    fi
  done
fi

START_SCRIPT="${REPO_DIR}/start_hub.py"
if [ -z "$REPO_DIR" ] || [ ! -f "$START_SCRIPT" ]; then
  echo "start_hub.py not found (checked script dir and /Applications/Antigravity Hub.app)" >&2
  exit 1
fi

if [ -z "$PY_BIN" ]; then
  RUNNING_PY="$(ps -eo command= | awk '/[s]tart_hub\.py/{print $1; exit}' || true)"
  APP_SYS_PY="/Applications/Antigravity Hub.app/Contents/Resources/python/bin/python3"
  APP_USR_PY="$HOME/Applications/Antigravity Hub.app/Contents/Resources/python/bin/python3"
  for cand in \
    "$APP_SYS_PY" \
    "$APP_USR_PY" \
    "$RUNNING_PY" \
    "/opt/homebrew/bin/python3" \
    "/usr/local/bin/python3" \
    "$HOME/.local/bin/python3.14" \
    "$HOME/.local/bin/python3" \
    "$(command -v python3 2>/dev/null || true)"; do
    if [ -n "$cand" ] && [ -x "$cand" ]; then
      if [ "$cand" = "/usr/bin/python3" ] && [ ! -x "/Library/Developer/CommandLineTools/usr/bin/python3" ] && ! xcode-select -p >/dev/null 2>&1; then
        continue
      fi
      PY_BIN="$cand"
      break
    fi
  done
fi

if [ -z "$PY_BIN" ] || [ ! -x "$PY_BIN" ]; then
  echo "No executable python3 binary found" >&2
  exit 1
fi

mkdir -p "$PLIST_DIR" "$LOG_DIR"
touch "$LOG_PATH"

NICE_XML=""
if [ -n "$NICE_LEVEL" ]; then
  NICE_XML="    <key>Nice</key>
    <integer>${NICE_LEVEL}</integer>
"
fi

TMP_PLIST="${PLIST_PATH}.tmp.$$"
cat >"$TMP_PLIST" <<EOF
<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN" "http://www.apple.com/DTDs/PropertyList-1.0.dtd">
<plist version="1.0">
<dict>
    <key>Label</key>
    <string>${LABEL}</string>
    <key>ProgramArguments</key>
    <array>
        <string>${PY_BIN}</string>
        <string>${START_SCRIPT}</string>
        <string>--port</string>
        <string>${PORT}</string>
    </array>
    <key>WorkingDirectory</key>
    <string>${REPO_DIR}</string>
    <key>EnvironmentVariables</key>
    <dict>
        <key>PYTHONUNBUFFERED</key>
        <string>1</string>
        <key>PYTHONNOUSERSITE</key>
        <string>1</string>
        <key>PYTHONDONTWRITEBYTECODE</key>
        <string>1</string>
        <key>SSL_CERT_FILE</key>
        <string>/etc/ssl/cert.pem</string>
        <key>ANTIGRAVITY_HUB_DIR</key>
        <string>${HOME}/.antigravity_hub</string>
        <key>PATH</key>
        <string>${HOME}/.local/bin:/opt/homebrew/bin:/usr/local/bin:/usr/bin:/bin</string>
    </dict>
    <key>LimitLoadToSessionType</key>
    <array>
        <string>Aqua</string>
    </array>
    <key>RunAtLoad</key>
    <true/>
    <key>KeepAlive</key>
    <true/>
    <key>ThrottleInterval</key>
    <integer>3</integer>
${NICE_XML}    <key>StandardOutPath</key>
    <string>${LOG_PATH}</string>
    <key>StandardErrorPath</key>
    <string>${LOG_PATH}</string>
</dict>
</plist>
EOF
plutil -lint "$TMP_PLIST" >/dev/null
mv -f "$TMP_PLIST" "$PLIST_PATH"
chmod 644 "$PLIST_PATH"

# Helper: return PIDs of start_hub.py instances strictly bound to target PORT.
# Only match processes omitting --port when PORT is the default 18088.
find_port_hub_pids() {
  ps -eo pid=,command= | awk -v port="$PORT" '
    /[s]tart_hub\.py/ {
      pid = $1
      cmd = $0
      sub(/^[[:space:]]*[0-9]+[[:space:]]+/, "", cmd)
      if (cmd ~ ("(^|[[:space:]])--port([[:space:]]+|=)" port "([[:space:]]|$)")) {
        print pid
      } else if (port == "18088" && cmd !~ /(^|[[:space:]])--port([[:space:]]+|=)/) {
        print pid
      }
    }
  ' || true
}

# Unload prior service definition cleanly so updated plist arguments always take effect.
launchctl bootout "${DOMAIN}/${LABEL}" 2>/dev/null || true

# Terminate ONLY stray legacy start_hub.py instances matching exact port (never broad pkill).
LEGACY_PIDS="$(find_port_hub_pids)"
for pid in $LEGACY_PIDS; do
  kill "$pid" 2>/dev/null || true
done

# Poll until target port and matched legacy PIDs are released (up to 5s) before bootstrap.
for _ in $(seq 1 20); do
  STILL_ALIVE="$(find_port_hub_pids)"
  PORT_BUSY="0"
  if lsof -nP -iTCP:"${PORT}" -sTCP:LISTEN >/dev/null 2>&1; then
    PORT_BUSY="1"
  fi
  if [ -z "$STILL_ALIVE" ] && [ "$PORT_BUSY" = "0" ]; then
    break
  fi
  sleep 0.25
done

if launchctl print "$DOMAIN" >/dev/null 2>&1; then
  launchctl bootstrap "$DOMAIN" "$PLIST_PATH"
  launchctl kickstart -k "${DOMAIN}/${LABEL}"
  LAUNCH_MODE="launchd_aqua"
else
  if [ -n "$NICE_LEVEL" ]; then
    SSL_CERT_FILE=/etc/ssl/cert.pem PYTHONNOUSERSITE=1 PYTHONDONTWRITEBYTECODE=1 \
      nohup nice -n "$NICE_LEVEL" "$PY_BIN" "$START_SCRIPT" --port "$PORT" >>"$LOG_PATH" 2>&1 </dev/null &
  else
    SSL_CERT_FILE=/etc/ssl/cert.pem PYTHONNOUSERSITE=1 PYTHONDONTWRITEBYTECODE=1 \
      nohup "$PY_BIN" "$START_SCRIPT" --port "$PORT" >>"$LOG_PATH" 2>&1 </dev/null &
  fi
  disown || true
  LAUNCH_MODE="nohup_fallback"
fi

# Wait up to 8s for HTTP readiness on localhost.
HTTP_CODE="000"
for _ in 1 2 3 4 5 6 7 8 9 10 11 12 13 14 15 16; do
  HTTP_CODE="$(curl -s -o /dev/null -w '%{http_code}' "http://127.0.0.1:${PORT}/api/health" || echo "000")"
  [ "$HTTP_CODE" = "200" ] && break
  HTTP_CODE="$(curl -s -o /dev/null -w '%{http_code}' "http://127.0.0.1:${PORT}/api/status" || echo "000")"
  [ "$HTTP_CODE" = "200" ] && break
  sleep 0.5
done

NEW_PID="$(ps -eo pid=,command= | awk '/[s]tart_hub\.py/{print $1; exit}' || true)"
echo "LAUNCH_MODE=${LAUNCH_MODE} PY_BIN=${PY_BIN} REPO_DIR=${REPO_DIR} PID=${NEW_PID} HTTP=${HTTP_CODE} LOG=${LOG_PATH}"
test "$HTTP_CODE" = "200"
