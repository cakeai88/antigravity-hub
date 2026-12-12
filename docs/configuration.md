# Configuration and Local API Reference

Antigravity Hub stores all runtime state under `~/.antigravity_hub/` (overridable via `ANTIGRAVITY_HUB_DIR` or `--data-dir`). Server logs are written to `~/.antigravity_hub/logs/server.log` (mode `0600`).

> [!WARNING]
> **Safe Manual-Only Defaults & Terms of Service Notice**: Fresh installations disable all automated rotation (`mode: "off"`), external 1-token prewarm (`hourly_warmup: false`), scheduled cloud refresh (`quota_stale_refresh_sec: 0`), expired cloud re-verification (`auto_verify_expired: false`), and background cloud quota polling (`background_usage_polling: false`). Enabling any of these optional features may violate the Google Antigravity Additional Terms of Service and is strictly at the user's own risk and responsibility.

## 1. Settings File (`hub_settings.json`)

Located at `~/.antigravity_hub/data/hub_settings.json` and managed via Preferences or `POST /api/settings`:

| Key | Type | Default | Description |
| :--- | :--- | :--- | :--- |
| `language` | string | `"system"` | UI language preference (`"system"`, `"en"`, `"zh-CN"`). |
| `rotation_strategy` | string | `"highest-quota"` | Selection order among eligible accounts (`highest-quota`, `round-robin`, `least-used`, `sticky`). |
| `gemini_threshold` | float | `0.0` | Minimum remaining Gemini 5H ratio (`0.0` to `0.5`) before proactive rotation triggers. |
| `claude_threshold` | float | `0.0` | Minimum remaining Claude 5H ratio (`0.0` to `0.5`) before proactive rotation triggers. |
| `default_sort` | string | `"gemini_5h_desc"` | Default table sort mode on dashboard load. |
| `hourly_warmup` | boolean | `false` | Optional staggered 1-token warmup for unwarmed accounts (OFF by default; opt-in at own risk). |
| `warmup_model` | string | `"dual"` | Warmup target bucket (`dual` or `gemini_only`). |
| `warmup_stagger_sec` | integer | `60` | Stagger window in seconds across warmup slots (`60`, `120`, `180`). |
| `background_usage_polling` | boolean | `false` | Optional periodic background cloud quota polling (OFF by default; opt-in at own risk). |
| `account_mask` | boolean | `false` | Mask account names in the UI (`******`). |
| `auto_refresh_sec` | integer | `0` | UI table sync interval in seconds (`0` disables periodic UI re-sync). |
| `quota_stale_refresh_sec` | integer | `0` | Optional stale-account background cloud check interval in seconds (`0` = manual only, default; nonzero values clamp to at least `1800`). |
| `auto_verify_expired` | boolean | `false` | Optional background cloud re-verification for accounts whose reset timestamp has elapsed (OFF by default). |
| `tos_risk_acknowledged` | boolean | `false` | Records explicit user acknowledgment of the ToS risk notice when opting into automation or cloud polling features. |
| `hide_exhausted` | boolean | `false` | Hide exhausted accounts from the table view. |
| `table_density` | string | `"standard"` | Table row density (`compact`, `standard`, `relaxed`). |
| `page_size` | integer | `20` | Accounts displayed per page (`10`, `15`, or `20`); desktop and macOS window height auto-adapts cleanly to the active page size. |
| `fleet_sync_enabled` | boolean | `false` | Enable zero-config LAN / VLAN multi-device anti-collision and encrypted mutual account status sync (UDP/HTTP port `18089`, RFC-1918 and RFC-6598 private networks only). |
| `fleet_state_sync_enabled` | boolean | `true` | Automatically synchronize verification/unblock status, renewed OAuth credentials, and fresher quotas across trusted LAN / VLAN peers when `fleet_sync_enabled` is ON. |
| `fleet_node_slot` | string | `"auto"` | Optional manual device badge slot (`"auto"`, or `"1"` to `"4"`). |

## 2. Rotation Modes and Strategies

### Rotation Modes (`auto_rotation_config.json`)

Default on fresh installs: `off` (manual switching only).

| Mode | Primary Bucket | Eligible Pool |
| :--- | :--- | :--- |
| `off` (Default) | None | Automatic rotation disabled (manual switching only) |
| `gemini` | Gemini | All usable accounts (opt-in, ToS risk) |
| `ultra_only` | Gemini | `20x ULTRA` accounts only (opt-in, ToS risk) |
| `pro_only` | Gemini | All `PRO` accounts (`PRO` and `20x ULTRA`; opt-in, ToS risk) |
| `opus_55` | Claude | All `PRO` accounts (`PRO` and `20x ULTRA`; opt-in, ToS risk) |
| `free_only` | Gemini | `FREE` accounts only (opt-in, ToS risk) |

### Selection Strategies (`rotation_strategy`)

1. `highest-quota`: Prioritizes accounts expiring soonest within the active reset tier, breaking ties by highest remaining quota.
2. `round-robin`: Cycles sequentially across eligible accounts.
3. `least-used`: Favors accounts with the lowest recent usage count.
4. `sticky`: Keeps the current active account until it drops below the configured threshold or encounters a 429/403 state.

## 3. CLI Flags

### Backend Daemon (`start_hub.py`)

```bash
python3 start_hub.py [OPTIONS]
```

| Flag | Default | Description |
| :--- | :--- | :--- |
| `--port <int>` | `18088` | Local HTTP server listen port on `127.0.0.1`. |
| `--data-dir <path>` | `~/.antigravity_hub` | Base data directory (sets `ANTIGRAVITY_HUB_DIR`). |
| `--no-rotator` | `false` | Run the HTTP dashboard without starting the background rotation watchdog thread. |
| `--open-browser` | `false` | Open the default browser to `http://127.0.0.1:<port>` after startup. |
| `--export <path>` | unset | Export all accounts to a JSON backup file and exit. |
| `--import <path>` | unset | Import accounts from a JSON file and exit. |
| `--sync-active` | `false` | Ingest the currently active IDE/Keychain account and exit. |

### Linux Qt6 Client (`antigravity-hub`)

```bash
antigravity-hub [OPTIONS]
```

| Flag | Description |
| :--- | :--- |
| `-h`, `--help` | Show CLI help and exit. |
| `-v`, `--version` | Show application version (`5.9.1`) and exit. |
| `--theme <auto\|dark\|light>` | Override initial color theme. |
| `--lang <zh-CN\|en>` | Override initial UI language. |
| `--masked` | Start with privacy masking (`******`) enabled. |
| `--width <px>` | Override initial window width. |
| `--height <px>` | Override initial window height. |
| `--dialog <settings\|add\|help>` | Open a secondary modal dialog on startup. |
| `--screenshot <path>` | Render the window, save a PNG capture to `<path>`, and exit. |

## 4. Per-Account Proxy Configuration

Each account entry in `accounts_hub.json` supports an optional `proxy_url` field (HTTP or SOCKS5). Configure it via `POST /api/set_proxy`:

```bash
curl -s -X POST http://127.0.0.1:18088/api/set_proxy \
  -H "Content-Type: application/json" \
  -d '{"email": "alex.dev@example.com", "proxy_url": "http://127.0.0.1:7890"}'
```

Pass an empty `proxy_url` (`""`) to clear the per-account proxy and fall back to direct/system routing.

## 5. Local HTTP API (`127.0.0.1:18088`)

Security invariants enforced on all routes:
- All dynamic endpoints return `Cache-Control: no-store, no-cache, must-revalidate, max-age=0`.
- `Host` headers are validated strictly against `127.0.0.1`, `localhost`, and `::1` matching the bound server port (DNS rebinding protection).
- All `POST` routes enforce same-origin checks (rejecting `Sec-Fetch-Site: cross-site` and `same-site`, as well as mismatched or `null` `Origin` headers) and a hard `2 MB` request body limit (`413 Payload Too Large`).
- `GET /api/status` recursively strips all OAuth/session tokens before returning JSON.

### Read Endpoints (`GET`)

| Endpoint | Response | Description |
| :--- | :--- | :--- |
| `/` or `/index.html` | `text/html` | Full dashboard HTML shell. |
| `/icon.svg` | `image/svg+xml` | Unified vector application icon. |
| `/api/health` | `application/json` | Lightweight liveness check (`{"ok": true, "version": "...", "account_count": N}`). |
| `/api/status` | `application/json` | Token-redacted daemon state, version, active account, and pool summary. |
| `/api/table` | `text/html` | Rendered `<tr>` rows plus `hx-swap-oob` fragments. |
| `/api/settings` | `application/json` | Current `hub_settings.json` configuration. |
| `/api/rotation-status` | `application/json` | Current rotation mode, policy, and manual lock state. |
| `/api/refresh/status` | `application/json` | Active or last background refresh job progress (`done`, `total`, `version`, `blocked`, `recovered`). |
| `/api/unblock/status` | `application/json` | Status of active 403 verification watch. |
| `/api/oauth/poll?state=...` | `application/json` | Poll OAuth callback completion status. |

### Mutation Endpoints (`POST`)

| Endpoint | Body | Description |
| :--- | :--- | :--- |
| `/api/refresh/start` | `{}` or `{"email": "..."}` or `{"emails": [...]}` | Start or join a single-flight asynchronous quota refresh job. |
| `/api/refresh` | empty or `{"email": "..."}` | Synchronous refresh (full pool or single account), returning updated table HTML. |
| `/api/switch` | `email=...` | Atomically switch the active account and update IDE credentials. |
| `/api/unlock` | empty | Clear manual account override lock and resume auto-rotation. |
| `/api/toggle-rotation` | `{"mode": "..."}` | Set or cycle the active rotation mode. |
| `/api/settings` | JSON settings object | Persist updated `hub_settings.json` values. |
| `/api/reorder` | `order[]=...` | Persist custom account row ordering. |
| `/api/set_tier` | `{"email": "...", "tier_override": "PRO\|FREE\|AUTO"}` | Override or reset account tier classification. |
| `/api/set_proxy` | `{"email": "...", "proxy_url": "..."}` | Set or clear a per-account HTTP/SOCKS5 proxy URL. |
| `/api/unblock` | `email=...` | Launch verification flow for a `validation_blocked` account. |
| `/api/unblock/check` | `{"email": "..."}` | Probe verification recovery immediately. |
| `/api/region_unlock` | `{"url": "https://...google.com/..."}` | Open an allowlisted official Google verification URL. |
| `/api/oauth/start` | `{"isolated": true, "open_browser": true}` | Start Google OAuth authorization flow with 32-byte single-use `state`. |
| `/api/oauth/manual_code` | `{"code_or_url": "..."}` | Exchange a pasted OAuth callback URL or authorization code. |
| `/api/ingest_active` | empty | Ingest the currently active IDE/Keychain account. |
| `/api/import` | `{"json_data": "..."}` | Import accounts from JSON backup payload. |
| `/api/export` | empty | Export full accounts backup JSON (same-origin `POST` only). |
| `/api/export_selected` | `{"emails": [...]}` | Export a subset of accounts as JSON. |
| `/api/delete_accounts` | `{"emails": [...]}` | Archive and remove selected inactive accounts. |
