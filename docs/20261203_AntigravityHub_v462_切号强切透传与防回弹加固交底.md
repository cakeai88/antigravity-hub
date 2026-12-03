# Antigravity Hub v4.6.2 技术交底：强切参数透传、credential-user-scope 同步与防回弹加固

- **日期**：2026-12-03
- **版本**：`v4.6.1` -> `v4.6.2`
- **关联资产**：`core/switch_hardening.py`、`core/switcher.py`、`core/rotator.py`、`hub/server.py`、`src/main.cpp`、`tests/test_v460_switcher.py`、`tests/test_rotator_precision.py`

## 1. 背景与目标

`v4.6.1`（`845bf17`）对齐双端并修复了 macOS Keychain 5 字段结构、`/api/unblock` Token 续签与旧缓存洗白问题后，用户在实机连续切号与自动 429 轮换期间仍出现以下异常现象：
1. 手动点击切换账号后，新号凭据落盘但前端/IDE 仍停留在旧号或持续转圈；
2. 自动或手动切换至健康账号后约 30~50 秒，本地凭据偶发被旧账号重新写回并触发 Hub 自动倒切（例如 `10:55:03` 与 `11:31:36` 的 `cakeid66@gmail.com -> dunova888@gmail.com` 回弹）；
3. Antigravity `2.37.0` 原生依赖的 `credential-user-scope` 作用域文件未随切号更新，且切换失败时 `/api/switch` 仍返回 HTTP `200`。

本次 `v4.6.2` 专门聚焦 **Hub 端切换稳定性、作用域一致性与抗回弹防御**（不涉及路由器网络配置）。

## 2. 根因剖析与确凿证据

1. **`perform_real_switch` 丢弃 `force=True` 参数**：
   - `hub/server.py` 手动切号调用 `mgr.perform_real_switch(..., force=True)`；
   - 原 `core/switcher.py` 中 `perform_real_switch()` 未把 `force` 传给 `switch_account()`，导致 `execute_hot_switch()` 默认 `force=False`，在 `_HOT_SWITCH_SAFE_INTERVAL`（35s）内跳过终止并重启 `language_server` 却仍返回 `True`（如 `11:32:22` 距上次自动切号 `29.8s` 时发生）。
2. **`credential-user-scope` 缺失同步**：
   - 经对 `language_server` 2.37.0 二进制及 macOS `~/Library/Application Support/Antigravity/credential-user-scope` 实测比对，该文件格式为 `'u' + sha256(google_sub).hexdigest()[:16]`（例如 `dunova8888` `sub=101145727051619955651` -> `u6497d0078def2579`，`cakeid66` `sub=104154839235742582631` -> `ude517fd647f23c36`）。旧版切号未同步该文件，易导致 `aborted_auth_change` 或登录状态错配。
3. **`auto_ingest_system_account` 无切号防回弹保护与旧锁残留**：
   - `10:55:03`（切往 `cakeid66` 后 `48s`）及 `11:31:36`（`429` 切往 `cakeid66` 后 `54s`），底层钥匙串短时出现 `dunova888@gmail.com`（携带相同 `refresh_token`），`auto_ingest_system_account()` 无条件将其视为人工登录并将 `active_email` 与 `~/.gemini/*` 翻回已耗尽的 `dunova888@gmail.com`，引发下一轮 `rotator` 在 `11:31:51` 被迫再次切回 `cakeid66`；
   - 此外，自动轮换穿透旧账号人工锁定后未清理过期/旧号 `manual_override_lock.json`，且 `execute_hot_switch()` 仅等待 `0.1s` 即执行 `Post-Kill Re-assert`。
4. **`/api/switch` 失败状态码失真**：
   - 切换返回 `ok=False` 时仍返回 HTTP `200`，导致 Web UI 与 Qt 端误报切换成功。

## 3. 变更清单

| 文件 | 变更内容 |
|---|---|
| `core/switch_hardening.py` | 新增 `get_credential_user_scope_path()`、`compute_credential_user_scope()`、`sync_credential_user_scope()` 与有界等待旧 PID 退出的 `wait_for_pids_exit()` |
| `core/switcher.py` | ① `switch_account()` 与 `perform_real_switch()` 透传 `force` 到 `execute_hot_switch()`；② `execute_hot_switch()` 在 `time.sleep(0.1)` 后调用 `wait_for_pids_exit()` 再做 `Post-Kill Re-assert`；③ 新增 `fetch_google_sub()` 缓存 `google_sub`，在 `sync_local_credentials()`、`ensure_fresh_token()` 与二次断言中同步 `credential-user-scope` 与 `onboardingPersonaId`；④ 在 `accounts_hub.json` 持久化 `last_switch_ts`/`last_switch_from`/`last_switch_to` |
| `hub/server.py` | ① `__version__ = "4.6.2"`；② 新增 `HubEngine.should_reject_system_account_bounce()`、`HubEngine._probe_active_language_server_email()` 与 `HubEngine._reassert_account_to_system()`；③ 在 `auto_ingest_system_account()` 与 `sync_from_local_language_server()` 增加防回弹拦截与 20s 热切过渡保护；④ `sync_active_credentials_to_system()` 透传 `google_sub`；⑤ `rotate_on_429()` 清理旧号遗留人工锁；⑥ `/api/switch` 失败时返回 HTTP `500` |
| `core/rotator.py` | 新增 `clear_manual_lock()`，自动轮换成功后清理指向旧账号的残留 `manual_override_lock.json` |
| `src/main.cpp` | 客户端版本号递增至 `4.6.2` |
| `tests/test_v460_switcher.py`、`tests/test_rotator_precision.py` | 新增 `TestV462SwitchHardeningAndAntiBounce`（`force` 透传、`credential-user-scope` 计算与清理、`wait_for_pids_exit`、防回弹重锚与旧锁清理），修复 `rotate_on_429` 测试未隔离 `hub.server.BASE_DATA_DIR` 问题 |

## 4. 实测验证记录

- `01`（Mac mini M4）Python 单测：`ANTIGRAVITY_FAST_TEST=1 /Users/dunova/.local/bin/python3.14 -m unittest discover -s tests -v` 全池 **80/80 通过**；
- `01` 运行验证：`http://127.0.0.1:18088/` 返回 `v4.6.2`，`~/.local/bin/antigravity-hub --version` 输出 `antigravity-hub 4.6.2-macos-arm64`。

## 5. 回退方案（Rollback）

```bash
git -C /Users/dunova/Projects/antigravity-hub checkout v4.6.1 && pkill -TERM -f "Projects/antigravity-hub/start_hub.py" || true; open -a "/Applications/Antigravity Hub.app"
```
