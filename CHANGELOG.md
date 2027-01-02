# Changelog

All notable changes to Antigravity Hub are documented in this file.

The format is based on [Keep a Changelog](https://keepachangelog.com/en/1.1.0/), and this project adheres to [Semantic Versioning](https://semver.org/spec/v2.0.0.html).

## [6.3.4] - 2027-01-02

### Added
- Optional `5h-soonest` rotation strategy (weekly rescue within 6h plus 5H > 5% soonest-reset EDF) across backend (`core/rotator.py`), Web UI, Linux Qt6 settings, and i18n.

## [6.3.3] - 2027-01-02

### Fixed
- Heterogeneous LAN fleet quota convergence (`quota_merge_v=2`): preserve clamped `weekly_refill_ts`/`h5_refill_ts` across modern `v1` peers while stripping refill stamps from legacy (`< v2`) peers and blocking legacy `lan_sync` echo wipes.
- Stop advancing `last_refreshed_ts` and overwriting `last_quota_source` when `merge_synced_account_state` blocks a stale peer quota update.
- Carry `gemini.weekly_refill_ts` into `gemini4` fallback metadata so both buckets stay aligned during local and LAN reconciliation.

## [6.3.2] - 2027-01-02

### Changed
- **底层重构统一配额对账真源 `core/quota_merge.py`**：抽离纯函数单一真源（SSOT）集中管理 5 级来源可信度（`live_api`、`ls_force`、`ls_realtime`、`ls_cached`、`peer_sync`）与单调补满印章（`weekly_refill_ts`、`h5_refill_ts`），替换分散在 `hub/server.py` 与 `core/fleet_sync.py` 的 4 处重复防回弹样板代码。

### Fixed
- **修复窗口中途权威周额度补满被防回弹误拦截**：解决 Google 在未变更 `reset_time_weekly` 时中途补满周额度、活跃账号因先消耗少量额度（低于 `0.98`）而被误压回低百分比（如 `1%`）的问题；同时为多机同步增加 `30s` 时钟偏移保护与 v1 入站印章剥离，并修复 `_global_reset_candidates` 按邮箱加锁去重。
- **切号瞬态重建跟踪、切号态串号阻断与中断快照保留**：_wait_for_language_server_ready 支持在 Electron 瞬态重建 language_server 时自动跟踪新 PID 验真（排除已杀 PID 与 SSH 孤儿进程）；auto_ingest_system_account 与 sync_from_local_language_server 增加统一 _is_any_switch_in_progress() 屏障与摘要期邮箱双核验，阻断切号中途写回及跨账号配额串号；pre_switch_snapshot 保留合并 120s 内未投递的中断会话，防止连续切号丢失恢复目标。

## [6.3.1] - 2026-12-27

### Changed
- **自动轮换关闭提示条优化**：移除提示条中的来源文案（`updated_by`），由红色警示调整为与主界面一致的墨绿色提醒（零蓝色，深浅双主题均满足 WCAG AA 对比度），并在 Web 与 Qt6 双端右侧新增关闭按钮 `×`（关闭后当前关闭周期内不再重复提示，重新开启或再次关闭轮换时自动重置）。
- **移除账号列冗余「需重授」徽标**：删除 Web 与 Qt6 双端账号列内挤占用户名宽度的「需重授」徽标以消除账号截断，完整保留操作列琥珀色「重授」按钮与悬停提示（同时在 Qt6 操作列补齐对称重授按钮）。

## [6.3.0] - 2026-12-26

### Added
- **全池耗尽挂起队列（24 小时 TTL）**：当自动轮换或 429 被动切换检测到同池无可用备用账号时，将当前运行中及近期中断的根会话持久化至 `exhausted_wait_sessions.json`（权限 `0600`，`fcntl.flock` 文件锁与原子写盘），突破原有 180 秒切号快照窗口限制。
- **冷却恢复自动唤醒与同号自恢复补发**：任意备用账号恢复并成功切号后，自动合并挂起队列与实时快照（按会话 ID 去重、剔除 `USER_CANCELED`、`cleanly_finished`、超 24 小时过期及尾部已有未响应接力提示词的会话）并注入 `[Quota Ready]` 续跑指令；若同一账号原地重置恢复且对应桶健康无冷却，亦自动补发唤醒（含 30 秒防波动保护窗）。

## [6.2.0] - 2026-12-26

### Added
- **一键 OAuth 重授与暖琥珀徽标**：新增一键 OAuth 重授流程（透传 `login_hint`、精确核验 `aicode` scope 后自动清除缺失标记），并在 Web 与 Qt6 双端新增暖琥珀「需重授」徽标及「重授」按钮（严格遵循零蓝色视觉规范）。

### Fixed
- **切号前 `aicode` 权限硬拦截**：切号前硬拦截缺少 `aicode` scope 的账号并返回 HTTP `409` JSON（`error_code: "aicode_scope_missing"`），阻断触发 M2 冷重启或 IDE 登出死循环。
- **手动覆盖锁延迟落盘与安全回滚**：将 `manual_override_lock.json` 写入延迟至物理切换验真成功之后；物理切换失败或异常时立即清理旧锁，并按代际守卫安全回滚 `active_email`。
- **后台凭据写回四重守卫**：强化 `sync_active_credentials_to_system` 与 `_reassert_account_to_system` 四重保护，在切号进行中阻断全部后台写回、拒绝写入缺 `aicode` 令牌，并在遇到 `unified_884` 会话标记或通道时拒绝覆盖系统钥匙串。
- **日志限流与 CI 超时加固**：为 `unified_884` 警告与 `rotator` 缺 scope 跳过日志增加 300 秒实例级限流，并将 macOS Swift CI 超时提升至 30 分钟。

## [6.1.0] - 2026-12-26

### Changed
- **局域网编号显示与防撞号独立拆分为双开关 (`core/fleet_sync.py`, `core/rotator.py`, `hub/server.py`, `hub/dashboard.js`, `src/SettingsDialog.qml`, `src/i18n/`)**：将原有的单一「局域网多机防撞号」拆分为两个独立设置项，分别为默认开启的「显示局域网编号 (`fleet_show_badges_enabled`, 默认 `true`)」与默认关闭的「局域网防止撞号 (`fleet_anti_collision_enabled`, 默认 `false`)」。默认情况下多机共用同一账号时会并排显示各机角标，而自动轮换与切号不会拦截友机正在使用的账号；仅当开启「局域网防止撞号」时才启用避让与抢号让位逻辑，且保留 `fleet_sync_enabled` 兼容别名。

## [6.0.1] - 2026-12-26

### Fixed
- **Linux 无头环境 Secret Service 2PC 快照兼容 (`core/credential_contract.py`, `core/switcher.py`, `tests/test_v600_stability_and_deglue.py`)**：`read_keychain_slot_raw` 在 Linux 下细分为 `UNAVAILABLE`（缺少 `secret-tool` 或无头 D-Bus/Secret Service 不可用）与 `LOCKED`（集合已锁定）；`_capture_in_memory_2pc_snapshot` 在 Linux 仅遇 `LOCKED` 时中止切号，遇 `UNAVAILABLE` 或无头异常时记录告警并跳过该槽位继续切号，同时完整保留 macOS Keychain fail-closed 保护。
- **Linux Qt6 账户重排单测对齐 Python SSOT 写盘契约 (`tests/antigravity-hub_tests.cpp`)**：将 `v250AccountReorderPersistenceInvariants` 对齐 v6.0.0 架构，验证 C++ `BackendController::reorderAccounts` 不再直接改写 `accounts_hub.json`，并在模拟 Python `POST /api/reorder` 原子落盘后继续验证冷启动重排恢复不变量。

## [6.0.0] - 2026-12-26

### Added
- **Wave 1 基础层 SSOT (`core/fs_atomic.py`, `core/time_utils.py`, `core/http_utils.py`, `core/antiban.py`)**：新增 `core/fs_atomic.py`（可重入 `HubAccountsFileLock`、`0600` `atomic_write_json`、严格区分缺失与损坏的 `read_json_strict` 与缓存隔离 `read_json_quarantine`、一次性 `0600` 备份）、`core/time_utils.py` 与 `core/http_utils.py`，并将 `core/antiban.py` 固化为唯一 403 分类真源（`AICODE_SCOPE_MISSING -> VALIDATION_REQUIRED -> UNSUPPORTED_LOCATION -> TOS_VIOLATION`）。
- **Wave 3 服务端安全与 I/O 边界拆分 (`hub/security.py`, `hub/http_io.py`)**：新增 `hub/security.py`（转义原始不可信字段、严格 `https://` 白名单、`MutableMapping` `OAuthStateStore` 防重放与安全响应头）与 `hub/http_io.py`（统一 JSON/HTML/OOB 响应与 `StorageCorruptError -> HTTP 503` 映射）。
- **Wave 5 全量回归 (`tests/test_v600_stability_and_deglue.py`)**：新增 `tests/test_v600_stability_and_deglue.py` 全量稳定性与解耦回归测试套件。

### Fixed
- **Wave 2 核心引擎加固 (`core/`, `hub/importer.py`, `cli/unblock_wizard.py`)**：`core/switcher.py`/`core/switch_hardening.py`/`core/credential_contract.py` 修复锁外清槽、2PC `switch_journal.json` 与 `sqlite3.backup()` 安全回滚、`secret-tool` 超时清理及失败不烧冷却；`core/rotator.py` 修复切后清锁误删与按桶冷却双写兼容（`bucket_cooldowns.json` + 扁平 `rotator_cooldowns.json`）；`core/recovery.py` 实现 fail-closed 根会话校验与投递后删快照；`core/ls_discovery.py` 优化为单次 `ps` 与端口校验；`core/warmup_guard.py` 委托 403 SSOT；`core/fleet_sync.py` 按 `node_id` 持久化单调 epoch 并实现混合版本 v1/v2 安全兼容；`core/updater.py` 支持可注入 opener、缓存加锁与 `tar filter="data"`；`hub/importer.py` 修复静默清库风险；`cli/unblock_wizard.py` 加锁写 `validation_updated_ts` 并加固 `authuser` 安全解析。
- **Wave 3 服务端并发与生命周期修复 (`hub/server.py`)**：修复 `hub/server.py` 双锁分裂、深拷贝缓存、token 摘要键剪枝与后台线程 `stop_event` 退出。
- **Wave 4 双端与 CI 门禁加固 (`hub/dashboard.js`, `hub/dashboard.css`, `deploy/macos/AntigravityHub.swift`, `src/backend.cpp`, `src/main.cpp`, `.github/workflows/`)**：`hub/dashboard.js` 新增 `apiRequest` 超时、`PollRegistry`（`pagehide`/`pageshow`）、`tableSeq`/`AbortController`，并修复 `focus` 误传与重排锁碰撞；`hub/dashboard.css` 补齐 7 个未定义变量、浅色 `.fleet-badge` 与分层 `z-index`；`AntigravityHub.swift` 引入串行生命周期队列、主线程 `WKWebView` 崩溃有界重载与管道排空；`src/backend.cpp`/`src/main.cpp` 收敛写盘至 HTTP、单飞轮询与 `QPointer`；将 `check_static_gates.py` 与 CSS 变量静态校验接入 CI 与 Release 流程，并拆出独立 `ci-macos-swift.yml`。

## [5.9.7] - 2026-12-26

### Added
- **十万人级并发零限流三级更新架构 (`core/updater.py`)**：重构为三级防限流更新链路。`Tier 1` 采用静态 `latest.json` CDN 清单主源，支持通过 `ANTIGRAVITY_HUB_MANIFEST_URL` 零改码迁移至 R2/Worker/S3，并内置 `ETag`/`If-None-Match` `304` 协商缓存与读时灰度 `rollout_pct` 隔离；`Tier 2` 采用零 API 额度的 Web 重定向与 `SHA256SUMS.txt` 兜底，仅在 `404` 或 `schema > 1` 时降级，严禁在 `429`/`5xx`/DNS 异常时级联冲击下层；`Tier 3` 保留 `api.github.com` 末级兼容并严格遵循 `X-RateLimit-Reset`/`Retry-After` 退避（`[300, 7200]` 秒加随机抖动）。
- **分域持久化磁盘缓存与抗惊群调度 (`core/updater.py`)**：新增分域磁盘缓存 `update_cache.json`，将主机级 `cohort_id`/`api_rate_limit_until` 与键级状态分离并在损坏时自动 fail-open；引入 `15s` 至 `120s` 防雷鸣羊群启动抖动、稳态 `6h` 加 `0` 至 `30m` 抖动轮询、瞬态指数退避及单版本最多 3 次的有界自动升级重试。
- **CI 清单生成与草稿原子发版 (`scripts/generate_update_manifest.py`, `.github/workflows/release.yml`)**：新增纯标准库 `scripts/generate_update_manifest.py` 清单生成器，并升级 `.github/workflows/release.yml` 为草稿原子发版流程（全量上传 6 份资产含 `latest.json` 后取消草稿正式发布）；默认沿用 `dunova/antigravity-hub` 并支持通过 `ANTIGRAVITY_HUB_REPO` 覆盖（注：未来迁出 GitHub HTTPS 至第三方 CDN 前需配套 Ed25519/minisign 清单签名）。
- **零限流更新器全量回归单测 (`tests/test_v597_updater_zero_ratelimit.py`)**：新增覆盖三级降级、读时灰度隔离、限流退避、磁盘缓存持久化、安全重定向与单飞预热的完整回归单测套件。

### Fixed
- **更新链路安全加固与端到端稳定性 (`core/updater.py`, `hub/server.py`, `hub/dashboard.js`)**：新增 `_SafeUpdateRedirectHandler` 逐跳白名单校验并跨域名剥离 `Authorization` 头，强制 `SHA-256` fail-closed 校验、元数据 `2 MB` 读取上限与安全 `Content-Length` 解析；`apply_update_async` 默认 `force_check=False` 并在重检失败时安全复用已验证缓存元数据；修复 `/api/update/status` 预热单飞、`/api/update/check` 尊重 `force` 参数以及前端 `dashboard.js` 重启探测单例定时器。
- **自动轮换硬跳过缺少 `aicode` 权限的账号 (`core/rotator.py`, `core/switcher.py`)**：自动轮换硬跳过缺少 `aicode` 权限的账号（`core/rotator.py`），避免切入后触发 Antigravity IDE v2.43+ 强制登出与二次白屏重载，并在写入 `oauth_creds.json` 时对齐实际 `scope`（`core/switcher.py`）。
- **在途根会话 `notFullyIdle` 识别与热切二次稳定驻留校验 (`core/recovery.py`, `core/switcher.py`)**：切号前快照与活跃检测新增识别 `notFullyIdle` 在途等待后台任务或子代理的根会话（`core/recovery.py`），并在热切就绪探测与投递 `[Quota Ready]` 接力指令前增加二次稳定驻留校验（`core/switcher.py`, `core/recovery.py`），消除登出竞态与漏唤醒问题。

## [5.9.6] - 2026-12-26

### Fixed
- **修复 `access_token` 长度误判 `unified_884` 通道 (`core/credential_contract.py`, `hub/importer.py`)**：移除基于 `access_token` 长度（`>= 270` 字节）判定 `unified_884` 通道的规则，避免部分正常 `legacy_10710` 账号（实测存在 291B 合法令牌且账本无 `expires_in` 字段）误触发 `CHANNEL_CLIENT_UNAVAILABLE` 而无法刷新。
- **重构 `detect_oauth_channel` 判定优先级 (`core/credential_contract.py`)**：调整判定顺序为显式 `from_unified_slot`、`unified=True`、已归一化 `oauth_channel`、`writer_id` 结构特征，均不命中时默认回退 `legacy_10710`。
- **刷新成功后持久化回写 `oauth_channel` 与回归单测 (`hub/server.py`, `core/switcher.py`, `tests/`)**：在 `ensure_fresh_token` 与 `refresh_account_token` 刷新成功后持久化回写 `oauth_channel`，并补齐 291B `legacy_10710` 刷新与导入回归单测。

## [5.9.5] - 2026-12-25

### Added
- **凭据契约命名元组与通道白名单校验 (`core/credential_contract.py`)**：新增 `ActiveSystemCredential` 命名元组与 `normalize_oauth_channel` 严格白名单校验，杜绝脏值落盘，并准确识别无 `expires_in` 字段的长 `access_token` `884` 令牌。
- **v5.9.5 回归单测套件 (`tests/test_v595_channel_unpack_and_401_guard.py`, `tests/test_v595_quota_anti_bounce.py`)**：新增通道解包、`HTTP 401` 止损与配额防回弹专项回归单测。

### Fixed
- **`read_active_system_credential()` 解包错位修复 (`hub/server.py`)**：修复两处三元组解包顺序错位问题（误将 `"OK"` 写入 `oauth_channel`，导致 `unified_884` 防毒化门禁被绕过及受影响的 legacy_10710 账号卡在 `5H 待核验`）。
- **`HTTP 401 unauthorized_client` 止损与备份自愈 (`hub/server.py`, `core/switcher.py`)**：补齐 `HTTP 401 unauthorized_client` 立即止损冷却与 `legacy_refresh_token_backup` 自动回退自愈机制；当刷新失败且无备份时，将静默 `待核验` 升级为 `需重登` 提示。
- **同窗口配额防回弹守卫 (`core/antiban.py`, `hub/server.py`, `core/fleet_sync.py`)**：修复配额在实时值与 80% 至 90% 旧值之间来回跳动问题，新增 `core.antiban.is_stale_same_window_regression` 同窗口防回弹守卫，拦截本地 `language_server` 缓存滞后（`forceRefresh=false`）、云端滞后响应与友机 `fleet_sync` 旧快照覆盖更新的实时消耗。
- **本地 LS 双接口交叉核验与窄范围落盘 (`hub/server.py`)**：`sync_from_local_language_server` 新增 `GetUserStatus` 与 `RetrieveUserQuotaSummary` 交叉核验（实时模型分更低时触发限流按需强刷），并将落盘合并范围收窄至 `touched_emails`，杜绝覆盖其他账号的并发刷新结果。
- **系统账号自动纳管与通道归一化加固 (`hub/server.py`, `hub/importer.py`, `core/switcher.py`)**：加固 `auto_ingest_system_account`（移除无身份凭据兜底读 `google_accounts.json`、禁止 `unknown` 通道覆写 `legacy_10710` `refresh_token`、修正 `kd_exp` 过期占位），同步加固 `hub/importer.py` 与 `core/switcher.py` 通道归一化。

## [5.9.4] - 2026-12-25

### Added
- **Antigravity v2.43.1 Unified Session Slot Contract SSOT (`core/credential_contract.py`)**: Centralized slot handling with Strict Legacy-Slot Canonicalization (`legacy_10710` writes plus native `removeUnified()`), a `unified_884` anti-poisoning gate, and the live file-based fallback toggle `DISABLE_V243_UNIFIED_SYNC`.
- **Static Gates, Bundle Verification & Regression Suites (`scripts/check_static_gates.py`, `scripts/verify_app_bundle_sync.py`, `tests/conftest.py`)**: Added static quality gates, `.app` bundle hash synchronization checks, full test sandbox isolation via `tests/conftest.py`, and 5 `v594` regression test suites.

### Fixed
- **Cross-Process Locking & In-Memory 2PC Switch Ledger**: Unified `KeychainFileLock`, `HubAccountsFileLock`, and redacted `SwitchStateStore` with an in-memory two-phase commit snapshot and deferred commit ledger, eliminating deadlocks and plaintext residue.
- **Language Server Mismatch, Relay Accuracy & Electron Safety**: Fixed LS mismatch false-success and misrouted session relays, and enforced that automatic rotation never terminates Electron.
- **Server Hygiene, Auth/Network Separation & Direct Loopback/LAN (`hub/server.py`)**: Cleared `F821` undefined names (`jf` and `Set`), separated transient network exceptions from `HTTP 401`, blocked false green lights, and bypassed proxies for all loopback and LAN traffic.
- **Daemon Liveness, Stale State Cleanup & Cooldown Self-Healing**: Added quadruple daemon liveness verification with stale `hub_*.json` cleanup, durable cooldown persistence, and `wk_rst_ts` self-healing.
- **macOS Updater Ordering & Fleet Sync Authenticated Encryption**: Updated the macOS updater to run health probes before removing backups and invoking `open -a` (preventing port 18088 preemption false rollbacks); hardened `fleet_sync` with keyless credential stripping and `v2:` authenticated encryption.
- **Unified 6-State UI/API Contract & Bilingual i18n**: Standardized the 6-state rotation contract across UI and API (empty defaults to `off`, invalid values return `400`, with source auditing), restored the manual-lock unlock pill and `off`-state banner, made ToS acknowledgment atomic, and completed bilingual i18n coverage.

## [5.9.3] - 2026-12-13

### Added
- **Unified Custom Zero-Blue Dropdowns (`hub/dashboard.css`, `hub/dashboard.js`)**: Replaced OS-native `<select>` popups (which rendered macOS blue highlights) across the entire Web/macOS UI (header rotation selector, status/tier filters, and all Settings dropdowns) with a unified sharp zero-blue custom dropdown component (`AgSelect`) featuring smart viewport collision flipping, full keyboard navigation, and seamless HTMX OOB / i18n synchronization.
- **Universal Multi-Format Account Importer & Live Preview (`hub/importer.py`, `hub/server.py`, `hub/dashboard.js`)**: Added `POST /api/import/preview` (dry-run live validation with format badge, new/update counts, and email chips), `GET /api/import/probe` (read-only local IDE / legacy Antigravity Tools detection), and `POST /api/import/legacy_tools`. Upgraded `parse_accounts_data_detailed` to support multi-file uploads, Hub backup lossless round-trips (preserving `is_ultra`, `paid_tier_id`, `tier_display`, `proxy_url`), wrapper objects with `accounts` as list or dict, Antigravity Tools exports, camelCase & nested credential dicts, email-to-token maps, UTF-8/UTF-16 BOM, JSONC comments & trailing commas, JSONL/NDJSON, CSV/TSV tables, line-based TXT (`email:refresh_token`, `|`, `----`, `key=value`), resilient partial import, and binary file rejection.

### Fixed
- **macOS Desktop WKWebView File Picker (`deploy/macos/AntigravityHub.swift`)**: Implemented `WKUIDelegate` `webView(_:runOpenPanelWith:initiatedByFrame:completionHandler:)` using `NSOpenPanel` with multi-file selection and hidden-file browsing enabled, fixing the unresponsive `<input type="file">` button inside the macOS desktop app.
- **Import Modal UI Overhaul (`hub/server.py`, `hub/dashboard.css`, `hub/dashboard.js`)**: Replaced the unstyled native file picker with a custom drag-and-drop upload zone, removable multi-file chips, live parse preview banner, OAuth waiting indicator with cancel action (`hidden` attribute fix), and live IDE keychain status card.

## [5.9.2] - 2026-12-12

### Fixed
- **Qt6 Preferences Compact Layout & Button Baseline Alignment (`src/SettingsDialog.qml`)**: Replaced Material-inset update buttons with zero-radius centered pills and tuned vertical spacing so the full Preferences form including Software Updates and toggles fits cleanly inside the desktop viewport without clipping or unnecessary scrollbars.

## [5.9.1] - 2026-12-12

### Added
- **Linux Qt6 Automatic Update Reminders & Settings Controls (`src/backend.h`, `src/backend.cpp`, `src/Main.qml`, `src/SettingsDialog.qml`)**: Brought full release update notifications and seamless self-update support to the Linux Qt6 desktop client, matching Web and macOS (`updateBanner` with `Update Now`, `Notes`, `Dismiss`, plus `Check`, `Update Alerts`, and `Auto-Update` controls in Preferences, with automatic AppImage relaunch on completion).

### Improved
- **Collapsed Neutral ToS Acceptance Pill (`src/SettingsDialog.qml`, `hub/server.py`, `hub/dashboard.js`, `hub/dashboard.css`)**: Once the ToS risk notice is checked and acknowledged, it collapses completely out of the top of the Preferences body into a subtle neutral pill directly beside the version badge in the modal header (replacing warning amber/orange styling with neutral badge styling), toggleable on click to inspect full details.
- **Immediate Startup Update Check & Release Script Hardening (`core/updater.py`, `hub/server.py`, `hub/dashboard.js`, `scripts/install.sh`, `bin/install`)**: Reduced initial `update_worker` delay from 25s to 1.5s, added 2m error-retry TTL so transient boot network errors do not suppress update alerts for 6 hours, hardened macOS `.dmg` replacement (quarantine clearing, graceful UI wait, orphan `:18088` daemon cleanup), and switched Linux installers from `systemctl --user enable --now` to `enable` + `restart` so upgrades always reload the live daemon.

## [5.9.0] - 2026-12-12

### Added
- **LAN / VLAN Encrypted Mutual Account Status Auto-Sync (`core/fleet_sync.py`, `hub/server.py`, `hub/importer.py`)**: Extended `Multi-Device Sync` (`fleet_sync_enabled`) with zero-config mutual synchronization of verification/unblock state (`validation_blocked`, `validation_url`, cooldown), renewed OAuth credentials, fresher quotas, and tier metadata over `/peer-account-sync` on private LAN/VLAN networks (`10.0.0.0/8`, `172.16.0.0/12`, `192.168.0.0/16`, `100.64.0.0/10`). Unblocking or re-authorizing an account on one machine immediately clears false validation blocks on all peer machines without redundant verification prompts. Payloads are per-account symmetric-encrypted and HMAC-SHA256 authenticated so peers on shared Wi-Fi without the matching account cannot decrypt them, local `device_profile` stays host-local, and `_deleted_tombstones` blocks deleted-account resurrection.
- **Configurable Accounts Per Page With Adaptive Window Height (`hub/server.py`, `hub/dashboard.js`, `deploy/macos/AntigravityHub.swift`, `src/SettingsDialog.qml`, `src/AccountListView.qml`, `src/Main.qml`)**: Added an `Accounts / Page` (`10`, `15`, `20`; default `20`) selector in Preferences across both Linux Qt6 and Web/macOS. Changing page size immediately persists to `hub_settings.json`, updates inline pagination controls, and automatically resizes the desktop / macOS window height to fit the chosen page size cleanly.

### Fixed
- **Qt6 Test Suite Hygiene (`src/i18n/en.json`, `src/i18n/zh-CN.json`, `tests/antigravity-hub_tests.cpp`)**: Added missing `Drain-First (Lowest W + Full 5H)` translations and aligned `accountFilterProxyModelFullSorting()` with Option B blocked-last sorting.

## [5.8.6] - 2026-12-11

### Fixed
- **Deleted-Account Resurrection Guard (`hub/server.py`)**: Wrapped `POST /api/delete_accounts` in `ENGINE.lock` and added an in-memory `_deleted_tombstones` guard enforced inside `HubEngine.save_accounts()`. Concurrent background threads (`rotator`, `quota_worker`, `sync_from_local_language_server`) holding a pre-deletion snapshot can no longer overwrite `accounts_hub.json` and resurrect a deleted account; explicit re-import or OAuth login clears the tombstone cleanly.

## [5.8.5] - 2026-12-11

### Fixed
- **Claude (`opus_55`) 429 Bucket Routing (`core/rotator.py`, `hub/server.py`)**: `PassiveLog429Watcher` now emits `bucket_explicit` to distinguish explicit bucket mentions from generic `errorreport.go` 429 transport errors. In `opus_55` mode, generic 429 events route to the active `claude` bucket instead of defaulting to `gemini` and being falsely blocked by healthy Gemini quota.
- **Claude (`opus_55`) Real-Consumption Cliff-Zero Bypass (`core/rotator.py`)**: When 5H drops to `0%` alongside a real weekly quota decrease (`prev_wk - check_wk >= 1%`, e.g. Opus 5.5 `5H 100% -> 0%` with `Weekly 100% -> 50%`), `is_5h_cliff` now recognizes proven consumption and rotates immediately instead of stalling in repeated `(1/2)` debounce loops. Also retains confirmed debounce streak (`2`) until rotation succeeds or quota recovers.

## [5.8.4] - 2026-12-10

### Improved
- **Burn-Velocity (TTE) Dynamic Local Loopback Polling (`core/rotator.py`)**: Replaced fixed tier intervals with EMA burn-velocity estimation (`TTE = (5H - 0.9%) / v`, polling at `TTE / 3`): relaxes up to `20s` when idle or burning slowly, tightens smoothly when burning fast, caps `< 5%` low-quota polling at `2.5s` to `5.0s` (with a strict `2.5s` floor, never 1-second hammering), and maintains zero external Google HTTP polling.

## [5.8.3] - 2026-12-10

### Improved
- **Zero-Cloud-Polling 5H Pre-Switch at `0.9%` (`core/rotator.py`, `hub/server.py`)**:
  - Raised `H5_PREEMPTIVE_CUT_THRESH` from `0.5%` to `0.9%` (`0.009`), giving 1.8x wider pre-switch margin against 429 while still displaying cleanly as `0%` in Hub (never leaving `1%` residue across accounts).
  - Upgraded local loopback `language_server` polling to 3-tier adaptive cadence (`10s` at `5H >= 15%`, `3.0s` at `5% <= 5H < 15%`, `1.5s` at `5H < 5%` or pending cliff-zero recheck) with zero external Google HTTP requests.
  - Narrowed 5H cliff-zero debounce to `prev_5h >= 25%` (with `1.5s` fast recheck) and prevented stale `< 15%` local `language_server` cache from falsely blocking confirmed Google 429 exhaustion (`quota_confirmed=True` and `reset_sec > 60`).

## [5.8.2] - 2026-12-10

### Fixed
- **Idle-Host Fleet Lease Release (`core/fleet_sync.py`, `hub/server.py`)**: Background Hub daemons on idle machines where Antigravity IDE / `language_server` is not running now release their active account lease (`active_fp = ""`) instead of holding stale account badges and blocking other LAN machines from using that account; as soon as the IDE starts, the active lease resumes automatically.

## [5.8.1] - 2026-12-10

### Fixed
- **Strict Tier Grouping (`ULTRA > PRO > FREE`) Without Interleaving (`hub/dashboard.js`, `src/models.cpp`)**: Promoted `tierRank` ahead of `availabilityBand` in the 4-layer quota comparator so 5H-cooling or weekly-exhausted PRO accounts are never pushed below FREE accounts; all `20x ULTRA` accounts stay grouped at the top, followed by all `PRO` accounts, followed by all `FREE` accounts (with `Usable > 5H Cooling > Exhausted > Blocked` inside each tier).
- **Immediate Table Re-Filter When Toggling `Hide Exhausted Accounts` (`hub/dashboard.js`)**: `saveSettings()` now immediately invokes `filterTable()`, `applyMask()`, and `updateSortHeaders()` so unchecking `Hide Exhausted Accounts` (or changing default sort / privacy mask) restores hidden rows instantaneously without requiring a manual refresh.

## [5.8.0] - 2026-12-10

### Added
- **Option B Four-Layer Scientific Quota Sorting (`hub/dashboard.js`, `src/models.cpp`)**: Replaced raw-percentage column sorting with a four-layer comparator across both Web/macOS and Linux Qt6: (1) Hard Availability Band (`Usable > 5H Cooling > Weekly Exhausted > Blocked/Disabled`), (2) Strict Tier-First (`20x ULTRA > PRO > FREE`), (3) Bottleneck-Aware Effective Quota (`min(5H, W)` for 5H columns, `W` for Weekly columns), and (4) Anti-Waste Tie-Breaker (secondary window quota, then soonest reset time).
- **Drain-First Rotation Strategy (`core/rotator.py`, `hub/server.py`, `hub/dashboard.js`, `src/SettingsDialog.qml`)**: Added `drain-first` (`用尽优先 (周最低+5H满)` / `Drain-First (Lowest W + Full 5H)`) rotation strategy that prioritizes accounts in the soonest 6-hour weekly reset bucket with a full 5H window (`>= 95%`) and the lowest remaining weekly quota, draining one account completely before moving to the next instead of fragmenting quota across many half-used accounts.

## [5.7.10] - 2026-12-10

### Fixed
- **PRO Cohort Weekly Reset Calibration for `aicode_scope_missing` Accounts (`hub/server.py`)**: Fixed a bug where PRO accounts missing the `aicode` OAuth scope (causing `retrieveUserQuotaSummary` to omit `gemini-weekly`) fabricated a `6d 23h` weekly reset via `reset_time_5h + 6d 19h`. Hub now derives the median weekly reset anchor from authoritative PRO peers in the same 24-hour reset cohort and calibrates drifted `aicode_scope_missing` PRO accounts automatically on full refresh while marking `weekly_estimated = True`.

## [5.7.9] - 2026-12-10

### Fixed
- **Immediate Post-Unblock Quota & Metadata Refresh (`hub/server.py`, `hub/dashboard.js`)**: After an account passes Google verification and unlocks (via either manual probe or background watcher), Hub now immediately triggers a full single-account quota + metadata refresh (`probe_meta=True`, bypassing validation cooldown) and refreshes the table row so live quotas and tier badges appear immediately.
- **Persistent Manual Account Ordering Across Restarts (`hub/server.py`, `hub/dashboard.js`)**: Drag-reordering or pinning accounts now persists `default_sort = "default"` in both `hub_settings.json` and `localStorage`, and `render_table_rows()` strictly honors `accounts_order`, preventing restarts from re-sorting the list back to `gemini_5h_desc`.

## [5.7.8] - 2026-12-10

### Changed
- **System Default Browser First for Unblock & OAuth (`hub/server.py`)**: `launch_browser_for_auth()` now universally opens verification and OAuth URLs in the OS default browser first (`open <url>` on macOS, `xdg-open <url>` on Linux, `webbrowser.open` elsewhere), removing any assumption that a specific browser such as `ego lite` or `Google Chrome` is installed, with automatic fallback to installed browsers only if the system default launcher fails.

## [5.7.7] - 2026-12-10

### Fixed
- **macOS `ego lite` Unblock & Verification Flow (`hub/server.py`, `hub/dashboard.css`)**:
  - Fixed a bug where launching `ego lite` with `open -na "ego lite" --args --user-data-dir=... <url>` triggered `ego lite`'s mandatory first-time setup wizard, dropped the Google `validation_url` upon `--restart`, landed on Ego's default homepage, and caused subsequent clicks on `验证中` to silently fail due to the locked `--user-data-dir`.
  - `ego lite` now opens the account-pinned `AccountChooser` verification URL directly in the active `ego lite` instance (`open -a "ego lite" <url>`), while `Google Chrome` continues to use isolated `--user-data-dir` profiles with `--no-first-run --no-default-browser-check --new-window`.
  - Improved `.btn-unblock.is-watching` hover feedback (`cursor: pointer`, pause pulse on hover) so re-clicking to reopen verification is immediately clear and responsive.

## [5.7.6] - 2026-12-10

### Added
- **Built-In Update Checker, Default Upgrade Notifications & Seamless Local Self-Update (`core/updater.py`, `hub/server.py`, `hub/dashboard.js`, `hub/dashboard.css`)**:
  - Added an **Updates** section inside Preferences (`Check Now` / `Update Now` buttons, live version status, `Notify when a new version is available` enabled by default, and opt-in `Auto-update seamlessly when available`).
  - Added a sleek top `#update-banner` notification strip (shown automatically when a newer GitHub release is detected and notifications are enabled, with `Update Now`, `Notes`, and per-version `Dismiss`).
  - Added `/api/update/status`, `/api/update/check`, `/api/update/apply`, and `/api/update/dismiss` endpoints backed by a zero-dependency stdlib update manager with strict HTTPS host allowlisting, SemVer gating, SHA-256 verification against `SHA256SUMS.txt`, and atomic macOS `.dmg`/`.app` and Linux `install.sh` seamless local upgrade + auto-restart.

## [5.7.5] - 2026-12-10

### Fixed
- **Eliminated `FleetSyncGuard` Self-Deadlock on Settings Save (`core/fleet_sync.py`)**: Fixed a critical deadlock where saving Settings while Multi-Device Sync (`fleet_sync_enabled`) was active re-entered `start_background_beacon()` and called `persist_fleet_state()` while holding a non-reentrant `threading.Lock`, which recursively re-acquired `self._lock` via `_get_fp_to_email_map()`. This deadlock froze auto-rotation, LAN peer sync on port `18089`, and dashboard HTTP handlers on port `18088`, eventually exhausting the macOS 256-FD limit (`Errno 24: Too many open files`). Moved `persist_fleet_state()` outside the lock, upgraded `self._lock` to `threading.RLock`, and added a `10.0s` client socket timeout on `_FleetHandler`.
- **HTTP Server Thread/Socket & File Descriptor Resilience (`hub/server.py`, `start_hub.py`)**: Added `allow_reuse_address = True` and `daemon_threads = True` to `ThreadingHTTPServer`, set a `30.0s` socket timeout on `HubHTTPRequestHandler` with clean `TimeoutError`/`socket.timeout` handling, and raised the POSIX `RLIMIT_NOFILE` soft limit to `8192` at daemon startup so macOS LaunchAgent's default 256-FD cap cannot starve the server.
- **macOS Port 18088 Unresponsive Hub Detection & 1-Click Recovery (`deploy/macos/AntigravityHub.swift`)**: Added `SoftResourceLimits` (`NumberOfFiles: 8192`) to the generated LaunchAgent plist, distinguished an unresponsive Antigravity Hub daemon (`start_hub.py --port 18088`) from truly foreign port occupants via PID command-line verification, enabled automatic LaunchAgent recovery for managed installs, and added a safe `Restart Hub Daemon` action on the diagnostics page for unmanaged instances.
- **Exhausted-Pool Log Spam Folding (`core/rotator.py`)**: Rate-limited repeated identical `(active_email, rot_mode)` exhausted-pool warning/error messages to once every 5 minutes instead of every 10 seconds, keeping `antigravity-hub.log` clean without delaying immediate rotation when a standby account recovers.

## [5.7.4] - 2026-12-09

### Fixed
- **macOS Left/Right Layout Symmetry & Non-Overlapping Dedicated Scrollbars (`hub/dashboard.css`, `hub/dashboard.js`, `hub/server.py`)**: Isolated standard `scrollbar-width` and `scrollbar-color` rules inside `@supports (-moz-appearance: none)` so macOS WKWebView and Chromium honor the dedicated `10px` `::-webkit-scrollbar` track instead of falling back to wide unstyled gutters that clipped right-side Action buttons (`Switch` / `In Use`) and erased the active row right border. Added runtime `syncScrollbarGutter()` overlay-scrollbar detection (`--ag-table-overlay-gutter` and `--ag-modal-overlay-gutter`), made `.col-email` fluid (`width: auto`) with balanced desktop and compact column rules, centered checkbox and Action cell spacing against the active row stripe, guarded `:not(.is-active)` refresh pulses from clobbering active row borders, refined quota percentage-to-reset spacing, and raised `ThreadingHTTPServer.request_queue_size` to `64` for concurrent loopback requests.
- **Zoom-Safe Resizable macOS Window (`deploy/macos/AntigravityHub.swift`)**: Replaced the rigid `544pt` width lock with a `584px` default (`568px` to `820px` screen-clamped horizontal resize range), fixed the `1px` vertical overflow at 16 accounts (`158 + rows * 38`), added zoom-safe width scaling when `pageZoom > 1.0`, and injected an `atDocumentStart` host script (`data-native-app="macos"` plus live `NSScroller` style and width updates).
- **Settings Modal & Responsive Viewport Polish (`hub/dashboard.css`, `hub/dashboard.js`, `hub/server.py`)**: Added dedicated `8px` non-overlapping scrollbars for Settings and dialog bodies, widened `.cfg-row > .flt-select` so English `"Manual only (Recommended)"` renders unclipped, replaced undefined `--ag-accent` and `--ag-accent-text` variables so the manual-only green status dot renders visibly across light and dark themes, hardened ToS and Help grid wrapping, and added responsive viewport metadata to the dashboard and OAuth callback responses.
- **Linux Qt6 QML Scrollbar Parity (`src/AccountListView.qml`, `src/AddAccountDialog.qml`, `src/HelpOverlay.qml`)**: Added `anchors.rightMargin: 6` to `activeRowFrame` and `keyboardFocusFrame` so the `6px` scrollbar never covers active or keyboard-focused row borders, reserved right clearance for `addAccountScrollBar` in `AddAccountDialog.qml`, and added a styled `6px` Omarchy vertical scrollbar with symmetric 50/50 columns in `HelpOverlay.qml`.

## [5.7.3] - 2026-12-09

### Fixed
- **Auto-Collapse ToS Warning Card Upon Acknowledgment (Linux Qt6 + Web/macOS)**: Ticking the Terms of Service risk acknowledgment checkbox now immediately collapses the full amber warning card into a sleek single-line acknowledged strip (`Opt-in automation active (ToS risk acknowledged; at your own risk)`) with a `Details` / `Hide` toggle, keeping Preferences compact across subsequent opens once acknowledged while still enforcing the full warning gate before first opt-in.

## [5.7.2] - 2026-12-09

### Changed
- **Safe Manual-Only Public Defaults**: Fresh installations now disable all automated account switching and background cloud OAuth features by default (`auto_rotation_config.json` `mode: "off"`, `hourly_warmup: false`, `quota_stale_refresh_sec: 0` manual only, `auto_verify_expired: false`, `background_usage_polling: false`), leaving pure local loopback observation and on-demand manual switching as the sole default behavior.
- **Prominent Terms of Service & Account Risk Warnings (Linux Qt6 + Web/macOS)**: Added an inline Safe Manual Mode / high-contrast amber Terms of Service & Account Risk Warning banner at the top of Preferences (`SettingsDialog.qml` and `#settings-modal`) with an explicit risk-acknowledgment gate (`tos_risk_acknowledged`) required before saving any enabled automation or scheduled cloud polling setting.
- **Header Quick Auto-Rotation Confirmation Guard**: Switching the top-right rotation selector from `Off` to any active auto-rotation mode now intercepts the change with a prominent bilingual Terms of Service & self-responsibility confirmation modal (`Cancel (Keep Off)` vs `Enable at My Own Risk`) across both Linux Qt6 and Web/macOS.
- **Public Compliance Disclaimers**: Added prominent `WARNING` compliance and risk notices in `README.md`, `README.zh-CN.md`, and `docs/configuration.md` clarifying safe manual defaults, Google Antigravity Additional Terms of Service boundaries, and user self-responsibility for opt-in automation.

## [5.7.1] - 2026-12-09

### Performance
- **Instant 0 ms Optimistic Switch UI (Qt6 + Web/macOS)**: Clicking `Switch` now flips active row highlight, `In Use` state, and self multi-device corner badges immediately in place (`dataChanged` with zero `modelReset` flicker and automatic rollback on failure).
- **Non-Blocking Split-Phase `/api/switch` (sub-6 ms HTTP RTT)**: Commits active account, anti-bounce anchors, and manual lock in a single write, skips unchanged external pool `fsync` storms, serves lightweight JSON when `Accept: application/json` is requested, and runs physical credential swap plus hot reload in a serialized latest-wins coalescing worker (rapid multi-clicks never trip Electron `MAX_RESTARTS`).
- **212x Faster Pre-Switch Session Snapshot & Low-Overhead Hot Switch**: Prunes `recovery.scan_active_sessions()` to active/recent-error trajectories in memory with 256 KB tail reads instead of scanning hundreds of MB of historical transcripts, overlaps snapshot capture with token refresh and parallel keychain/file sync, extracts `google_sub` from OAuth `id_token` JWTs with zero extra network RTT, caches Linux keyring `writer_id` and missing `login` collection probes, replaces `pgrep` polling with native Linux `/proc` + `os.kill(pid, 0)`, and dispatches `fleet_sync.finish_claim()` broadcasts asynchronously.

### Changed
- **Concise English Post-Switch Relay Prompt**: Streamlined `DEFAULT_RELAY_PROMPT` and dynamic resume messages to `[Quota Ready] Resume interrupted tasks and subagents.` while retaining backwards-compatible deduplication for legacy Chinese markers.
- **Refreshed Flagship README & Autoplay Demo GIFs**: Replaced static dual-OS comparison screenshots with looping EN/ZH cinema Demo GIFs (`docs/assets/demo.gif`, `docs/assets/demo-zh.gif`), dark/light vector zero-proxy architecture diagrams, and 3-panel studio feature strips.

### Fixed
- **Qt6 Language Dropdown Crash & Stuck Popup (`src/SettingsDialog.qml`)**: Removed a redundant manual `ItemDelegate.onClicked` handler inside `OmarchyComboBox` that fired `activated(int)` twice, threw `ReferenceError: ctrl is not defined` during `QQmlEngine::retranslate()`, and left the language menu stuck open (blocking clicks on `Save & Apply`). Deferred `translator.setLanguage()` via `Qt.callLater` after popup dismissal and removed a redundant concurrent `setRotationMode()` call during `saveAndApply()`.
- **Cold-Start Disk Settings Hydration & Quick-Toggle Persistence (`src/backend.cpp`, `src/main.cpp`, `src/HeaderBar.qml`, `src/Main.qml`)**: Hydrated `hub_settings.json` and `auto_rotation_config.json` synchronously on startup before QML loads (zero startup language/theme/mask flash), and persisted header Theme and Privacy Mask quick-toggles silently via `persistPreferencePatch()`.
- **Web / macOS Authoritative Language Persistence & Full Modal Localization (`hub/server.py`, `hub/dashboard.js`)**: Prioritized server-persisted `hub_settings.json` preferences (`data-lang-pref`, `data-theme-pref`, `data-account-mask`) over stale `localStorage` so switching between `Follow System`, `English`, and `简体中文` persists reliably across reloads; added the missing `Follow System` option to `#cfg-language`; synced `#cfg-language`, `#cfg-theme`, `#cfg-mask-default`, and `#cfg-hide-exhausted` on modal open; fixed `saveSettings()` ignoring `#cfg-mask-default`; and localized all Settings, Import, Help, Confirm, Batch, and Pagination controls dynamically.
- **Web / macOS Interactive Controls & Backend Concurrency (`hub/dashboard.js`, `hub/server.py`)**: Exported missing `window.resolveConfirmModal`, `window.cycleSort`, and `window.hubApp.openHelp` hooks (fixing Delete confirmation clicks and macOS Help menu integration), attached the missing live `input` listener on `#search-input`, fixed the `updateSortBadges` typo to `updateSortHeaders`, serialized `hub_settings.json` / `auto_rotation_config.json` writes with `_HUB_SETTINGS_LOCK`, and moved blocking `auto_ingest_system_account()` calls off `GET /` and `GET /api/table` onto a throttled background worker.
- **Qt6 Filter Reset, Escape Hierarchy & Test Isolation (`src/AccountListView.qml`, `src/Main.qml`, `tests/`)**: Fixed the non-functional "Reset Filters" empty-state button (direct QML property assignment instead of non-invokable setter checks), scoped `Escape` to close open ComboBox popups before closing Preferences, isolated the Qt6 C++ test suite from any live local daemon on `:18088`, and added interactive Qt6 mouse-click plus real-browser (Obscura V8) reload persistence regression suites.

## [5.7.0] - 2026-12-09

### Added
- **Unified Brand Icon System (`assets/brand/antigravity-hub-icon.svg`)**: Single vector master icon (Omarchy dark squircle with sharp geometric `A` and emerald center diamond) deterministically rasterized via `scripts/generate_brand_assets.py` across macOS `.icns`, Linux Hicolor SVG/`16x16` to `512x512` PNGs, Qt6 embedded `qrc` fallback, Web `/icon.svg`, and documentation assets.
- **Self-Contained macOS `.dmg` & Login Daemon Toggle (`deploy/macos/`)**: Added `build_macos_dmg.sh` and `python-standalone.lock` (Astral CPython `3.12.16+20261208` with SHA-256 verification, `SSL_CERT_FILE=/etc/ssl/cert.pem`, and inside-out signing) so macOS users drag `Antigravity Hub.app` into `/Applications` with zero Xcode, Homebrew, or Python setup. Added native `"Keep Daemon Running at Login"` menu toggle with `/Applications` allowlist guard, `/api/health` version-drift detection, and an interactive startup diagnostic card (`hubDiagAction`).
- **Cross-Distro Linux AppImage, Complete Arch `PKGBUILD` & Tag-Pinned Installer**: Added `deploy/linux/build_linux_appimage.sh` (Ubuntu 22.04 + Qt 6.8.3 LTS), `scripts/install.sh` (tag-pinned download with `SHA256SUMS.txt` verification and automatic FUSE fallback), `pkgbuild/antigravity-hub.install`, Homebrew Cask template (`packaging/homebrew/antigravity-hub.rb`), and live GitHub Actions `.github/workflows/ci.yml` + `.github/workflows/release.yml`.
- **Single-Source Version Sync (`VERSION`)**: Added root `VERSION` file, `scripts/check_version_sync.py`, and generated `build/version.h` so Python, Qt6 C++/QML, packaging, and documentation stay strictly synchronized.
- **Zero-Account Onboarding Experience (Linux Qt6 + macOS Web)**: Separated first-launch empty-pool onboarding cards (direct one-click active keychain ingest and account import actions) from zero-match search/filter states, aligned Web tri-state theme icons with Qt6, and added zero-flash SSR language detection.

### Security
- **Localhost HTTP Hardening (`hub/server.py`)**: Escaped OAuth callback HTML with `Content-Security-Policy: default-src 'none'` and upgraded `state` to single-use 32-byte tokens with 10-minute TTL; recursively redacted all token fields from `GET /api/status` and added lightweight `GET /api/health`; moved `/api/export` to same-origin `POST`; added IPv6-safe `Host` validation, `Sec-Fetch-Site` / `Origin` CSRF guards, `2 MB` POST body cap (`413`), Google-domain allowlist on `/api/region_unlock`, and moved logs from `/tmp` to `~/.antigravity_hub/logs/server.log` (`0600`).
- **Cross-Platform LS Discovery (`core/ls_discovery.py`)**: Unified desktop `hub_*.json` prioritization and `agy-hub-ssh` orphan filtering across Linux `/proc` and macOS `ps` for all 6 discovery call sites.

## [5.6.0] - 2026-12-07

### Added
- **Zero-Config LAN / Virtual-LAN Multi-Device Sync (`core/fleet_sync.py`)**: Opt-in multi-machine account exclusion that prevents devices on the same LAN or virtual LAN (RFC-1918 private subnets, loopback, link-local, IPv6 ULA, and RFC-6598 Tailscale/ZeroTier `100.64.0.0/10`) from rotating onto the same Google account simultaneously. Strictly blocks all public internet IPs both inbound and outbound (zero public traffic).
- **Zero-Plaintext Fingerprint Discovery & Implicit Account-Pool Trust**: Uses stdlib UDP broadcast, direct unicast reply, and HTTP star-relay gossip on port `18089`, transmitting only one-way SHA-256 account fingerprints so plaintext email addresses never leave the machine and unrelated users on shared office or dorm Wi-Fi are silently ignored.
- **Minimalist Settings Switch & Quiet Top-Right Corner Badges (Linux Qt6 + macOS Web)**: Default OFF with zero open ports and zero homepage UI clutter. Enable via a single switch (`Multi-Device Sync` / `局域网多机防撞号`) inside Preferences with an optional inline device slot selector (`Auto` / `#1` / `#2` / `#3` / `#4`). Corner badges (`12x11`, zero username truncation, zero border clipping) remain hidden while only a single machine is online and automatically appear once two or more devices sharing the account pool are detected.

## [5.5.10] - 2026-12-07

### Fixed
- **Default `"system"` Theme Toggle Zero-No-Op Fix (Linux Qt6 + macOS Web)**: Fixed a state normalization mismatch where default `backend.themeMode == "system"` fell through `cycleTheme()`'s `"auto"` check and performed a redundant dark-to-dark transition before flipping to light on the second click. Both Linux Qt6 (`HeaderBar.qml`) and macOS Web (`dashboard.js`) now normalize `"system"` and `"auto"` identically against the single live OS theme source of truth, guaranteeing an immediate Dark/Light flip on the very first click from any starting mode and localizing the theme button tooltip cleanly.
- **Clean Theme Dropdown Copy**: Removed the redundant `(White Theme)` / `(白色主题)` and `(Auto)` / `(Dark)` / `(Light)` parenthetical annotations across Linux Qt6 (`SettingsDialog.qml`, `en.json`, `zh-CN.json`) and macOS Web (`hub/server.py`, `hub/dashboard.js`).

### Changed
- **Refined Omarchy Settings Dialog UI (Linux Qt6 + macOS Web)**: Reorganized Preferences into three crisp architectural sections (`ROTATION & QUOTA`, `AUTOMATION & DISPLAY`, `APPEARANCE`) with emerald micro-eyebrow ticks, unified 2-column vertical alignment, explicit `uiFont` / `monoFont` typography, compact `32x18` mineral switches, refined `10x14` threshold slider handles, enhanced dropdown items with active left indicator bars and checkmarks, and smart upward-opening popups on the bottom `Theme` and `Language` selectors so menus never collide with footer action buttons.

## [5.5.9] - 2026-12-07

### Changed
- **Mainstream `:focus-visible` Row Focus & Enhanced Active (`In Use`) Row Frame (Linux Qt6 + macOS Web)**: Removed the persistent default/click-stuck row focus outline so idle rows never display a lingering border. Keyboard navigation (`J`/`K`/Arrow keys) now shows a soft, subordinate focus ring that automatically dismisses on mouse click, `Esc`, `Enter` switch, page change, or window blur, while the active `In Use` row is promoted with a crisp 4-side `1px` emerald inner frame and bold `4px` left accent bar as the sole default visual anchor.
- **Visual-First Zero-No-Op Theme Toggle (Linux Qt6 + macOS Web)**: Clicking the header theme button now inspects both the rendered theme and OS native theme so every single click flips immediately between Dark and Light (`dark -> light -> auto` on dark OS; `auto (light) -> dark -> auto` on light OS), eliminating dead no-op clicks when cycling through `auto`.

## [5.5.8] - 2026-12-07

### Fixed
- **Live Local-LS Truth Gate Against False 429 Rotations**: `rotate_on_429` now performs an instant zero-external-HTTP local loopback cross-check (`sync_from_local_language_server`, `<30ms`) before mutating quota, writing cooldowns, or killing `language_server`. When the active account's live bucket still has `5H >= 5%` and `Weekly >= 1%` (or fresh `<90s` cache shows `5H >= 10%` on a generic `429` lacking reset duration), transient concurrent burst / server capacity `429` errors are intercepted without aborting active sessions or polluting cooldown state.
- **Multi-Line JSON 429 Context Parsing & Capacity Filter**: `PassiveLog429Watcher` now inspects the full `[-8, +12]` line context window around every matched `429` / `RESOURCE_EXHAUSTED` line instead of a single isolated line, preventing multi-line Claude `429` JSON payloads from being misclassified as Gemini, parsing `quotaResetDelay` / `reset after` accurately, and filtering out transient `MODEL_CAPACITY_EXHAUSTED` / `No capacity available` / per-minute RPM rate limits.
- **Post-Switch Log EOF Re-Anchor**: Re-anchors `PassiveLog429Watcher` to EOF immediately after every successful rotation so dying old-account `language_server` log lines cannot cascade-trigger false switches on the newly activated account.

## [5.5.7] - 2026-12-07

### Fixed
- **Structured Omarchy HUD Tooltip Engine (Linux Qt6)**: Replaced Qt6 Material's oversized, rounded, translucent grey default `ToolTip` across all 19 header, table, quota, tier, and action hover hints with a crisp `0px`-radius, `1px`-bordered, theme-aware (`Dark` / `Light`) structured HUD micro-card featuring a semantic `2px` architectural left accent stripe, `11px` SemiBold header with right-aligned tier/metric/keycap micro-badges, `1px` hairline divider, `10px` aligned key-value monospace rows, compact single-line shortcut keycap pills (`[R]`, `[M]`, `[S]`), top-edge smart auto-flip positioning, and snappy `85ms`/`65ms` transitions.
- **Denoised Hover Copy**: Removed raw internal source identifiers (`local_ls`, `live_api`) and redundant `Last sync:` prefixes across all tooltips, showing the concise amber `Re-login via + Add for cloud W` notice strictly when an account lacks the `auth/aicode` OAuth scope and its weekly quota is currently estimated.

## [5.5.6] - 2026-12-06

### Changed
- **Zero-429 Preemptive 5H Cutover (`<= 0.5%`)**: Automatic rotation now preemptively switches once the active account's `5H` bucket reaches `<= 0.5%` (which renders as `0%` in both Linux Qt6 and macOS Web UI) while continuing to burn weekly quota cleanly down to true `0%` (`<= 0.01%`), eliminating avoidable `HTTP 429` bursts.
- **Adaptive Low-5H Local Watchdog Cadence**: When the active account's `5H` quota drops below `5%`, the local loopback watchdog automatically accelerates from `10s` to `3s` (zero external Google HTTP) to catch the `0.5%` cutover cleanly under heavy multi-agent concurrency.
- **Immediate 429 Bleed-Stop with Exact Cooldown Alignment**: Removed the 120-second hold on empty buckets so burst `429`s switch away immediately instead of generating repeated `429` retries, while preserving exact short cooldown alignment (`reset_sec + 15s` or known `reset_time_5h`) for both preemptive `5H` switches and `429` switches.
- **Consistent Empty `0%` Styling**: Aligned Linux Qt6 `getQuotaColor` / `getQuotaBarColor` (`< 1%`) with macOS Web `q-lvl-empty` so `<= 0.5%` renders consistently as `0%` across platforms.

## [5.5.5] - 2026-12-06

### Fixed
- **Zombie Cooldown Self-Healing**: Authoritative live API quota refreshes, local language server quota syncs, and successful 1-token warmups now automatically clear stale or post-global-reset `cooldown_until` locks once a bucket is verified healthy (`quota_weekly >= 1%` and `quota_5h > 5%`), while strictly preserving cooldowns on genuinely exhausted buckets and guarding against stale local caches.
- **Imminent-Reset 429 Hold & Exact Cooldown Alignment**: Primary-bucket `429` events or `5H` depletion checks with `<= 120s` remaining until automatic `5H` reset (when weekly quota is healthy) now hold instead of killing `language_server` and interrupting active sessions; longer `429` cooldowns now align precisely to Google's reported reset duration (`reset_sec + 15s`) or known `reset_time_5h` instead of imposing a hardcoded 30-minute penalty.
- **Single-Source Rotation Config**: `set_auto_rotation_config` and `save_hub_settings` now strip legacy duplicate `mode` / `rotation_mode` keys from `hub_settings.json`, keeping `auto_rotation_config.json` as the sole authoritative source of truth.

## [5.5.4] - 2026-12-06

### Changed
- Unified the top navigation bar across Linux Qt6 and macOS WKWebView around compact, language-agnostic icon controls.
- Standardized the exhausted-weekly status label (`Capped` in English) and refined tier badge spacing inside the locked `544px` layout.

### Fixed
- Fixed a language reset issue where canceling Settings could override persisted language preferences.

## [5.5.3] - 2026-12-06

### Fixed
- Derived the weekly reset anchor (`reset_time_5h + 6d 19h`) whenever a `5H` window is active, eliminating ambiguous `Full` or placeholder weekly countdowns.
- Displayed `6d 23h` for unstarted weekly quota windows across both Linux Qt6 and macOS Web views.

## [5.5.2] - 2026-12-06

### Fixed
- Removed misleading `Full` labels from weekly and `5H` countdown slots so remaining time and quota percentages remain unambiguous.

## [5.5.1] - 2026-12-06

### Changed
- Compressed the account column to `86px` within a locked `544px` shell and removed redundant inline pin and copy buttons for cleaner row density.

## [5.5.0] - 2026-12-06

### Added
- Non-blocking asynchronous singleflight quota refresh (`POST /api/refresh/start` and `GET /api/refresh/status`) with live `done/total` progress, top loading bar, per-row refresh trigger, and `Cache-Control: no-store` headers on all dynamic endpoints.
- Global reset recovery detection and `last_refreshed_ts` freshness indicators (`Synced just now`, stale dimming, and `Pending` state for unverified expired resets).
- Configurable `auto_refresh_sec` policy in Settings (manual only, 30 min, 1 hour, 2 hours, or 4 hours) targeting stale accounts.

### Fixed
- Fixed the macOS Web UI refresh button spin animation selector mismatch and restored visible toast notifications.
- Fixed `core/switcher.py` proto3 zero-fraction parsing (`remainingFraction` omitted alongside `resetTime`) and aligned `AICODE_QUOTA_SUMMARY_ENDPOINT` fallback conditions.

## [5.4.4] - 2026-12-05

### Changed
- Overhauled secondary dialogs and modals (`SettingsDialog`, `AddAccountDialog`, `HelpOverlay`) with true overlay centering, visible close buttons, crisp `0px`-radius switches and sliders, keyboard focus rings, and macOS modal CSS parity.

## [5.4.0] - 2026-12-05

### Changed
- Introduced the zero-blue Omarchy mineral color system (`jade-horse` dark and `flexoki-light` warm paper with ink-pine accents) across Linux Qt6 and macOS WKWebView.
- Synchronized macOS native window appearance (`NSAppearance`) and transparent titlebar color live with the web theme.
- Adopted strict `6`-asterisk (`******`) privacy masking across both platforms.

## [5.0.0] - 2026-12-05

### Changed
- Simplified account tiers to `PRO` and `FREE` (with `20x ULTRA` highlighting for Ultra subscriptions) and streamlined auto-rotation into 6 modes (`gemini`, `ultra_only`, `pro_only`, `opus_55`, `free_only`, `off`).
- Rebuilt the macOS Web dashboard with modular `hub/dashboard.css` and `hub/dashboard.js` assets matching Linux Qt6 geometry and `<24h` countdown formatting.

## [4.7.0] - 2026-12-04

### Added
- Added `20x ULTRA` tier detection and Claude-first account classification.
- Added atomic background synchronization with the local IDE language server and strict primary-bucket `429` isolation (`v4.7.2`) with dual-bucket anti-ping-pong guards.

## [4.4.0] - 2026-12-02

### Added
- Added Scheme A isolated OAuth onboarding containers, dynamic platform-aligned `User-Agent` headers, token refresh jitter, `403 VALIDATION_REQUIRED` triage with 10-minute adaptive cooldowns, and passive `429` log watching.

## [4.0.0] - 2026-11-20

### Added
- Initial v4 release featuring the tight-fit adaptive window, three-tier quota matrix UI, and automated quota-aware account rotation daemon.

[5.7.1]: https://github.com/dunova/antigravity-hub/compare/v5.7.0...v5.7.1
[5.7.0]: https://github.com/dunova/antigravity-hub/compare/v5.6.0...v5.7.0
[5.6.0]: https://github.com/dunova/antigravity-hub/compare/v5.5.10...v5.6.0
[5.5.10]: https://github.com/dunova/antigravity-hub/compare/v5.5.9...v5.5.10
[5.5.9]: https://github.com/dunova/antigravity-hub/compare/v5.5.8...v5.5.9
[5.5.8]: https://github.com/dunova/antigravity-hub/compare/v5.5.7...v5.5.8
[5.5.7]: https://github.com/dunova/antigravity-hub/compare/v5.5.6...v5.5.7
[5.5.6]: https://github.com/dunova/antigravity-hub/compare/v5.5.5...v5.5.6
[5.5.5]: https://github.com/dunova/antigravity-hub/compare/v5.5.4...v5.5.5
[5.5.4]: https://github.com/dunova/antigravity-hub/compare/v5.5.3...v5.5.4
[5.5.3]: https://github.com/dunova/antigravity-hub/compare/v5.5.2...v5.5.3
[5.5.2]: https://github.com/dunova/antigravity-hub/compare/v5.5.1...v5.5.2
[5.5.1]: https://github.com/dunova/antigravity-hub/compare/v5.5.0...v5.5.1
[5.5.0]: https://github.com/dunova/antigravity-hub/compare/v5.4.4...v5.5.0
[5.4.4]: https://github.com/dunova/antigravity-hub/compare/v5.4.0...v5.4.4
[5.4.0]: https://github.com/dunova/antigravity-hub/compare/v5.0.0...v5.4.0
[5.0.0]: https://github.com/dunova/antigravity-hub/compare/v4.7.0...v5.0.0
[4.7.0]: https://github.com/dunova/antigravity-hub/compare/v4.4.0...v4.7.0
[4.4.0]: https://github.com/dunova/antigravity-hub/compare/v4.0.0...v4.4.0
[4.0.0]: https://github.com/dunova/antigravity-hub/releases/tag/v4.0.0
