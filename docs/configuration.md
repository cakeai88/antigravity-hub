# Configuration and Local API Reference

Antigravity Hub stores all runtime state under `~/.antigravity_hub/` (overridable via `ANTIGRAVITY_HUB_DIR` or `--data-dir`).

## 1. Settings File (`hub_settings.json`)

Located at `~/.antigravity_hub/data/hub_settings.json` and managed via the Settings dialog or `/api/settings`:

| Key | Type | Default | Description |
| :--- | :--- | :--- | :--- |
| `rotation_strategy` | string | `"highest-quota"` | Selection order among eligible accounts (`highest-quota`, `round-robin`, `least-used`, `sticky`). |
| `gemini_threshold` | float | `0.0` | Minimum remaining Gemini 5H ratio (`0.0` to `0.5`) before proactive rotation triggers. |
| `claude_threshold` | float | `0.0` | Minimum remaining Claude 5H ratio (`0.0` to `0.5`) before proactive rotation triggers. |
| `default_sort` | string | `"gemini_5h_desc"` | Default table sort mode on dashboard load. |
| `hourly_warmup` | boolean | `true` | Enable staggered 1-token warmup for unwarmed accounts. |
| `warmup_model` | string | `"dual"` | Warmup target bucket (`dual` or `gemini_only`). |
| `warmup_stagger_sec` | integer | `60` | Stagger window in seconds across warmup slots (`60`, `120`, `180`). |
| `background_usage_polling` | boolean | `false` | Enable periodic background quota polling (off by default to minimize upstream traffic). |
| `account_mask` | boolean | `false` | Mask account names in the UI (`******`). |
| `auto_refresh_sec` | integer | `0` | UI table sync interval in seconds (`0` disables periodic UI re-sync). |
| `quota_stale_refresh_sec` | integer | `7200` | Stale-account background check interval in seconds (`0` disables, nonzero values clamp to at least `1800`). |
| `auto_verify_expired` | boolean | `true` | Re-verify accounts whose reset timestamp has elapsed. |
| `hide_exhausted` | boolean | `false` | Hide exhausted accounts from the table view. |
| `table_density` | string | `"standard"` | Table row density (`compact`, `standard`, `relaxed`). |

## 2. Rotation Modes and Strategies

### Rotation Modes (`auto_rotation.json`)

| Mode | Primary Bucket | Eligible Pool |
| :--- | :--- | :--- |
| `gemini` | Gemini | All usable accounts |
| `ultra_only` | Gemini | `20x ULTRA` accounts only |
| `pro_only` | Gemini | All `PRO` accounts (`PRO` and `20x ULTRA`) |
| `opus_55` | Claude | All `PRO` accounts (`PRO` and `20x ULTRA`) |
| `free_only` | Gemini | `FREE` accounts only |
| `off` | None | Automatic rotation disabled |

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
| `-v`, `--version` | Show application version (`5.5.10`) and exit. |
| `--theme <auto\|dark\|light>` | Override initial color theme. |
| `--lang <zh-CN\|en>` | Override initial UI language. |
| `--masked` | Start with privacy masking (`******`) enabled. |
| `--width <px>` | Override initial window width. |
| `--height <px>` | Override initial window height. |
| `--dialog <settings\|add\|help>` | Open a secondary modal dialog on startup. |
| `--screenshot <path>` | Render the window, save a PNG capture to `<path>`, and exit. |

## 4. Per-Account Proxy Configuration

Each account entry in `accounts_hub.json` supports an optional `proxy_url` field (HTTP or SOCKS5). Configure it via `/api/set_proxy`:

```bash
curl -s -X POST http://127.0.0.1:18088/api/set_proxy \
  -H "Content-Type: application/json" \
  -d '{"email": "alex.dev@example.com", "proxy_url": "http://127.0.0.1:7890"}'
```

Pass an empty `proxy_url` (`""`) to clear the per-account proxy and fall back to direct/system routing.

## 5. Local HTTP API (`127.0.0.1:18088`)

All dynamic endpoints return `Cache-Control: no-store, no-cache, must-revalidate, max-age=0`.

### Read Endpoints (`GET`)

| Endpoint | Response | Description |
| :--- | :--- | :--- |
| `/` or `/index.html` | `text/html` | Full dashboard HTML shell. |
| `/api/table` | `text/html` | Rendered `<tr>` rows plus `hx-swap-oob` fragments. |
| `/api/status` | `application/json` | Daemon health, version, active account, and pool counts. |
| `/api/settings` | `application/json` | Current `hub_settings.json` configuration. |
| `/api/rotation-status` | `application/json` | Current rotation mode, policy, and manual lock state. |
| `/api/refresh/status` | `application/json` | Active or last background refresh job progress (`done`, `total`, `version`, `blocked`, `recovered`). |
| `/api/unblock/status` | `application/json` | Status of active 403 verification watch. |
| `/api/export` | `application/json` | Download full accounts backup JSON. |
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
| `/api/oauth/start` | `{"isolated": true, "open_browser": true}` | Start Google OAuth authorization flow. |
| `/api/oauth/manual_code` | `{"code_or_url": "..."}` | Exchange a pasted OAuth callback URL or authorization code. |
| `/api/ingest_active` | empty | Ingest the currently active IDE/Keychain account. |
| `/api/import` | `{"json_data": "..."}` | Import accounts from JSON backup payload. |
| `/api/export_selected` | `{"emails": [...]}` | Export a subset of accounts as JSON. |
| `/api/delete_accounts` | `{"emails": [...]}` | Archive and remove selected inactive accounts. |
