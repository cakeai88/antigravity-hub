# Architecture

Antigravity Hub uses a zero-proxy, local-first architecture. All account state, OAuth credential management, quota telemetry, and rotation decisions run in a single Python daemon bound to `127.0.0.1:18088`, while native frontends (Linux Qt6/QML and macOS Swift `WKWebView`) communicate exclusively over loopback HTTP and local JSON state.

## 1. System Topology

```mermaid
flowchart TB
    subgraph Clients["Native & Web Clients (127.0.0.1 Only)"]
        QT["Linux Qt6 / QML App<br/>(BackendController + AccountModel)"]
        MAC["macOS Swift App<br/>(WKWebView + AntigravityHub.swift)"]
        CLI["CLI & Scripts<br/>(start_hub.py / cli/)"]
    end

    subgraph Daemon["Local Hub Daemon (hub/server.py · 127.0.0.1:18088)"]
        HTTP["HubHTTPRequestHandler<br/>(Cache-Control: no-store)"]
        COORD["RefreshCoordinator<br/>(Singleflight + ThreadPool max 2)"]
        ENGINE["HubEngine<br/>(RLock + Per-Account _token_locks)"]
        ROT["AntigravityQuotaRotator<br/>(core/rotator.py · 6-Mode Watchdog)"]
    end

    subgraph System["Local IDE & OS Credential Stores"]
        LS["Antigravity language_server<br/>(127.0.0.1 IPC · GetUserStatus)"]
        KEY["OS Keyring<br/>(macOS Keychain / Linux Secret Service)"]
        FILES["IDE Credential & Scope Files<br/>(~/.gemini/* + ~/.config/Antigravity/*)"]
    end

    subgraph Upstream["Google Cloud Code & OAuth Endpoints"]
        OAUTH["oauth2.googleapis.com/token"]
        QUOTA["daily-cloudcode-pa.googleapis.com<br/>(retrieveUserQuotaSummary / fetchAvailableModels / loadCodeAssist)"]
    end

    QT <-->|"REST + JSON (/api/status, /api/refresh/start)"| HTTP
    MAC <-->|"SSR HTML + JSON (/api/table, /api/refresh/status)"| HTTP
    CLI --> HTTP
    HTTP --> ENGINE
    HTTP --> COORD
    COORD --> ENGINE
    ROT --> ENGINE
    ENGINE <-->|"15s forceRefresh:false / 300s forceRefresh:true"| LS
    ENGINE <-->|"Atomic Token & Scope Sync"| KEY
    ENGINE <-->|"credential-user-scope & OAuth JSON"| FILES
    ENGINE <-->|"Per-Account Singleflight Refresh"| OAUTH
    ENGINE <-->|"Staggered Jitter Probe (2 Workers)"| QUOTA
```

- **Zero-Proxy Design**: Inference traffic from the IDE goes directly to Google endpoints without passing through a local MITM proxy. Antigravity Hub manages credentials, monitors quotas, and triggers native hot-switches only when needed.
- **Loopback HTTP Server**: `hub/server.py` runs `ThreadingHTTPServer` on `127.0.0.1:18088`. All dynamic HTML and JSON endpoints (`/`, `/index.html`, `/api/table`, `/api/status`, `/api/settings`, `/api/refresh`, `/api/refresh/start`, `/api/refresh/status`) emit `Cache-Control: no-store, no-cache, must-revalidate, max-age=0` and `Pragma: no-cache` so `WKWebView` and `QNetworkAccessManager` never render stale snapshots.
- **Single Source of Truth (SSOT)**: Account records live in `~/.antigravity_hub/data/accounts_hub.json` (overridable via `ANTIGRAVITY_HUB_DIR`), written atomically via temp-file rename under `HubEngine.lock`.

---

## 2. Dual-Window Quota Telemetry & Coupled Derivation

Google Cloud Code exposes two independent quota horizons per model family (`Gemini` and `Claude`): a rolling **5-hour (`5H`)** window and a **7-day (`W`)** weekly cap.

### 2.1 Coupled `586800s` (`6d 19h`) Weekly Anchor Derivation

When a fresh account or newly reset weekly window begins its first 5-hour cycle, Google often omits `resetTime` on the weekly bucket while returning a locked `resetTime` on the `5H` bucket. Empirically, both windows start on the exact same second:

$$\text{Weekly Reset} = \text{5H Reset} + (7\text{ days} - 5\text{ hours}) = \text{5H Reset} + 586800\text{s}$$

Both the Python backend (`WEEKLY_OFFSET_FROM_5H_SEC = 586800` in `hub/server.py`) and the Linux Qt6 model (`kWeeklyOffsetFrom5hSec = 586800` in `src/models.cpp`) derive the weekly reset timestamp from `reset_time_5h + 586800` whenever `reset_time_weekly` is absent on an active `5H` window. Unwarmed idle weekly buckets default to `6d 23h` (`5H` defaults to `4h 59m`) so the UI never displays misleading placeholders.

### 2.2 `0% Capped` Short-Circuit & Protobuf v3 Zero-Omission

- **Weekly Cap Short-Circuit**: When `quota_weekly < 0.01` (below `1%`), the `5H` row in both `hub/server.py` (`render_quota_cell`) and `src/AccountListView.qml` short-circuits to `0%` (`用尽` / `Capped`), regardless of any remaining `5H` fraction, because the weekly ceiling blocks further requests until the weekly reset.
- **Protobuf v3 Zero-Value Omission**: Google Protobuf JSON serialization omits `remainingFraction` when a bucket reaches `0.0`. `_extract_quota_fraction(rem, rst)` in `hub/server.py` and `core/switcher.py` treats a missing `remainingFraction` with a valid `resetTime` as `0.0`, while skipping buckets where both fields are absent.
- **False-Zero Guard (`_accept_ls_val` & `_cliff_zero_streak`)**: Transient single-frame `remainingFraction` omissions from local `language_server` snapshots when the previous quota was `>= 5%` are debounced across two consecutive observations before overwriting a healthy bucket.
- **Imminent Reset & Staleness**: Countdowns under `600s` (`10 minutes`) highlight in emerald (`q-reset-imminent`), expired windows awaiting live verification show `待核验` / `Pending` (`quotaOptimistic`), and stale snapshots trigger subtle visual dimming (`quotaStale`).

---

## 3. Singleflight Refresh & Per-Account OAuth Locks

```mermaid
sequenceDiagram
    autonumber
    participant UI as Qt6 / WKWebView Client
    participant HTTP as HubHTTPRequestHandler
    participant COORD as RefreshCoordinator
    participant LOCK as Per-Account _token_locks
    participant API as Google OAuth & Cloud Code API

    UI->>HTTP: POST /api/refresh/start (full or subset)
    HTTP->>COORD: start_refresh_job()
    alt Refresh job already running
        COORD-->>HTTP: {started: false, joined: true, job_id, done, total}
    else Idle
        COORD-->>HTTP: {started: true, joined: false, job_id, done: 0, total: N}
        loop 2 Workers with staggered jitter (0ms to 850ms)
            COORD->>LOCK: acquire _token_lock[email]
            LOCK->>API: ensure_fresh_token() (skew 900s)
            LOCK-->>COORD: access_token
            COORD->>API: retrieveUserQuotaSummary + fetchAvailableModels
            API-->>COORD: buckets + 403 triage / aicode_scope_missing
            COORD->>COORD: Merge single account into accounts_hub.json & bump version
        end
    end
    loop Every 400ms while running
        UI->>HTTP: GET /api/refresh/status
        HTTP-->>UI: {running, done, total, success, failed, version}
        opt version incremented
            UI->>HTTP: GET /api/table (or /api/status)
            HTTP-->>UI: Updated rows / JSON
        end
    end
```

### 3.1 Concurrency & Anti-Risk Controls

- **Singleflight Job Coalescing**: `POST /api/refresh/start` returns immediately with a `job_id` and progress counters (`done`, `total`, `version`). Concurrent clicks or shortcut triggers join the active job (`joined: true`) instead of launching duplicate upstream sweeps. `POST /api/refresh` shares the same coordinator and blocks on `_refresh_done_event` for backward compatibility.
- **Per-Account OAuth Token Locks**: `HubEngine._get_token_lock(email)` prevents concurrent threads from exchanging the same `refresh_token` simultaneously (avoiding `refresh_token_reused` errors) while allowing different accounts to refresh without global lock contention.
- **Global Reset Propagation & Depleted Unblock**: When `retrieveUserQuotaSummary` omits the Gemini group (for example on tokens missing `aicode` scope, flagged as `aicode_scope_missing`), `_apply_gemini_model_fallback` preserves mid-range quotas (`0.05 <= w < 0.95`) while recovering depleted accounts (`old_w < 0.05` and `gemini_rem >= 0.90`) and propagating confirmed unscheduled global resets (`>= 2` authoritative jumps to `>= 0.99` before `reset_time_weekly`), marking those estimates with `weekly_estimated = true`.
- **Low-Risk Background Freshness**: With `background_usage_polling` off by default, `quota_worker` reads the local `language_server` every `15s` (`forceRefresh: false`, escalating to `forceRefresh: true` every `300s`), verifies expired-reset windows (`auto_verify_expired: true`, 15-minute per-account backoff, max 1 account per tick), and refreshes only stale accounts older than `quota_stale_refresh_sec` (default `7200s`, hard floor `1800s`).

---

## 4. Six-Mode Auto-Rotation Watchdog (`core/rotator.py`)

`AntigravityQuotaRotator` monitors the active account using local `language_server` telemetry plus `PassiveLog429Watcher` (tailing `language_server.log` for real `HTTP 429` / `RESOURCE_EXHAUSTED` events without extra HTTP calls).

| Mode Key | Primary Bucket | Eligible Pool | Behavior |
| :--- | :--- | :--- | :--- |
| `gemini` | `gemini` | All accounts | Rotates across all usable accounts on Gemini depletion |
| `ultra_only` | `gemini` | `is_ultra_account(acc)` | Restricts rotation strictly to `20x ULTRA` accounts |
| `pro_only` | `gemini` | `is_pro_account(acc)` | Restricts rotation to Claude-capable `PRO` + `20x ULTRA` accounts |
| `opus_55` | `claude` | `is_pro_account(acc)` | Monitors the `Claude` bucket independently and prioritizes earliest weekly reset |
| `free_only` | `gemini` | `is_free_account(acc)` | Restricts rotation to `FREE` accounts to protect paid quotas |
| `off` | `gemini` | Disabled | Watchdog monitoring paused |

### 4.1 Rotation Safeguards

1. **Strict Primary-Bucket 429 Isolation**: When `rotate_on_429` receives a `429` for a secondary bucket (for example a `Claude` 429 while running in `gemini` or `pro_only` mode) and the primary bucket remains healthy, the engine records the secondary bucket cooldown without switching accounts (`cross_bucket_primary_healthy`). `free_only` ignores `Claude` 429 events (`free_only_ignore_claude_429`).
2. **Cascade Waterfall Selection (`pick_best_standby_account`)**:
   - **Tier 0 (Scrap Sweep)**: Accounts with `1% <= quota_weekly < 2.5%` and healthy `5H >= 15%` are drained to `0%` first so small weekly remainders are not stranded.
   - **Tier 1 (Healthy Pool)**: Accounts grouped into 6-hour weekly reset buckets, then ranked by the configured strategy (`highest-quota`, `round-robin`, `least-used`, or `sticky`).
   - **Tier 2 (Low-5H Fallback)**: Accounts with `< 15%` remaining `5H` quota used only when Tier 0 and Tier 1 are empty.
3. **Manual Override Lock**: Clicking `Switch` in the UI writes `manual_override_lock.json` for `15 minutes` (`900s`). The watchdog honors this lock until it expires or the locked account hits true physical exhaustion (`<= 0.0001`).

---

## 5. Zero-Proxy Atomic Switch & Active Session Recovery

```mermaid
flowchart TD
    START(["Switch Triggered (UI or Watchdog)"]) --> SNAP["pre_switch_snapshot()<br/>(Capture active root sessions: nestingDepth == 0)"]
    SNAP --> TOKEN["ensure_fresh_token() + fetch_google_sub()"]
    TOKEN --> KEYRING["Write OS Credential Store<br/>(macOS Keychain / Linux secret-tool)"]
    KEYRING --> FILES["Atomic Sync Local Files<br/>(~/.gemini/oauth_creds.json, google_accounts.json,<br/>app_storage.json, credential-user-scope)"]
    FILES --> HOT["Native IDE Hot-Switch & LS Reload<br/>(20s anti-bounce transition guard)"]
    HOT --> RECOVER["batch_recover_all_working_sessions()<br/>(agentapi send-message relay prompt to root sessions)"]
    RECOVER --> DONE(["Done (Conversation History Preserved)"])
```

- **`credential-user-scope` & Fingerprint Isolation (`core/switcher.py`)**: Each account maintains a persistent `installation_id` and `device_profile`. During `switch_account` and `sync_active_credentials_to_system`, Antigravity Hub updates the OS keyring, `~/.gemini/oauth_creds.json`, `~/.gemini/jetski-standalone-oauth-token`, `~/.gemini/google_accounts.json`, `~/.config/Antigravity/app_storage.json`, and `credential-user-scope` (bound to `google_sub`) without clearing conversation caches.
- **Root-Only Session Recovery (`core/recovery.py`)**: Before switching, `AntigravitySessionRecoveryManager.pre_switch_snapshot()` inspects running `language_server` sessions via `agentapi get-conversation-metadata` and snapshots only active root conversations (`nestingDepth == 0`, filtering out nested subagent turns). After the new account credentials settle, `batch_recover_all_working_sessions()` injects a structured continuation prompt through `agentapi send-message` so interrupted tasks resume seamlessly.
