<p align="center">
  <img src="docs/assets/antigravity-hub-logo.svg" alt="Antigravity Hub" width="96" height="96" />
</p>

<h1 align="center">Antigravity Hub</h1>

<p align="center">
  <strong>面向 Linux 与 macOS 的零中转多账号管理、双轨配额遥测与原子热切号中枢。</strong>
</p>

<p align="center">
  <a href="https://github.com/dunova/antigravity-hub/releases/latest"><img src="https://img.shields.io/github/v/release/dunova/antigravity-hub?style=flat-square&color=1B4D3E" alt="Latest Release" /></a>
  <img src="https://img.shields.io/badge/platform-Linux%20%7C%20macOS-1C2320?style=flat-square" alt="Linux and macOS" />
  <img src="https://img.shields.io/badge/UI-Qt6%20QML%20%7C%20macOS%20WKWebView-2E5A4C?style=flat-square" alt="Qt6 QML and macOS WKWebView" />
  <img src="https://img.shields.io/badge/tests-150%20passing-1B4D3E?style=flat-square" alt="Tests Passing" />
  <a href="LICENSE"><img src="https://img.shields.io/badge/license-MIT-4A5550?style=flat-square" alt="MIT License" /></a>
</p>

<p align="center">
  <a href="README.md">English</a> · <strong>简体中文</strong>
</p>

<p align="center">
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="docs/assets/hero-dark.png" />
    <source media="(prefers-color-scheme: light)" srcset="docs/assets/hero-light.png" />
    <img src="docs/assets/hero-dark.png" alt="Antigravity Hub 暗色与浅色双主题预览" width="100%" />
  </picture>
</p>

<p align="center">
  <em>高密 <code>544px</code> 仪器级界面，支持 Linux 原生 Qt6 与 macOS 原生 WKWebView（所有演示账号均为 <code>example.com</code> 合成数据）。</em>
</p>

---

## 为什么选择 Antigravity Hub？

| 维度 | 传统反代中转 / 手动切换 | Antigravity Hub |
| :--- | :--- | :--- |
| **网络架构** | 依赖本地或云端 HTTP 代理拦截流量，易丢包或触发风控 | **零中转直连**：原生 IDE 直连 Google 官方端点，零代理损耗 |
| **切号方式** | 手动退出登录、重新 OAuth 授权，打断开发会话 | **系统级原子热切号**：直接写入系统钥匙串并自动恢复在途会话 |
| **配额可见性** | 仅见模糊状态或被动等待 429 报错 | **双轨实时遥测**：同步展示 Gemini 与 Claude 的 `5H` + `W` 周额度及精确倒计时 |
| **周重置感知** | 长期依赖陈旧缓存，全局重置后仍误判枯竭 | **单飞异步刷新 + 自动校准**：5H 联动推导周重置，支持过期复核与全局重置传播 |
| **隐私安全** | 截图分享需手动马赛克涂抹邮箱 | **一键脱敏打码（`M`）**：全列即时掩码为 `******`，悬停与通知同步隐藏明文 |

---

## 跨平台视觉一致性

<p align="center">
  <img src="docs/assets/showcase-platforms.png" alt="Linux Qt6 与 macOS WKWebView 跨平台对比" width="100%" />
</p>

<table>
  <tr>
    <td align="center" width="50%">
      <img src="docs/assets/preview-masked.png" alt="一键隐私打码模式" width="100%" />
      <br />
      <sub><b>一键隐私打码（<code>M</code>）</b>：全列脱敏为 <code>******</code>，安全截图分享</sub>
    </td>
    <td align="center" width="50%">
      <img src="docs/assets/preview-settings.png" alt="控制台设置弹窗" width="100%" />
      <br />
      <sub><b>控制台设置</b>：轮转策略、阈值、错峰预热、主题、语言与保鲜周期</sub>
    </td>
  </tr>
  <tr>
    <td align="center" width="50%">
      <img src="docs/assets/preview-add-account.png" alt="账号纳管与导入弹窗" width="100%" />
      <br />
      <sub><b>账号纳管中心</b>：隔离沙盒 OAuth、系统钥匙串吸纳与 JSON 批量导入</sub>
    </td>
    <td align="center" width="50%">
      <img src="docs/assets/preview-help.png" alt="快捷键速查浮层" width="100%" />
      <br />
      <sub><b>键盘优先工作流</b>：按 <code>?</code> 或 <code>F1</code> 随时呼出全量快捷键速查</sub>
    </td>
  </tr>
</table>

---

## 账号分层与自动轮转策略

### 账号分层体系

| 徽章标识 | 内部类别 | 判定条件 | 表格渲染表现 |
| :--- | :--- | :--- | :--- |
| **`20x ULTRA`** | `PRO` (`is_ultra=true`) | 具备可用 Claude 能力且订阅 Google AI Ultra | 暖金微洗高亮底色，Gemini 与 Claude 均展示 `5H` + `W` 双轨 |
| **`PRO`** | `PRO` | 具备可用 Claude 能力（标准订阅或具备 Claude 权限） | 墨绿徽章，Gemini 与 Claude 均展示 `5H` + `W` 双轨 |
| **`FREE`** | `FREE` | 无 Claude 权限（`claude_disabled` 或仅基础免费额度） | Claude 列静音显示 `无 Claude`；Gemini 列按实际 `has_5h` 展示单轨或双轨 |

### 六态自动轮转模式

| 模式键 | 界面标签（中文 / 英文） | 主监控桶 | 候选账号池 |
| :--- | :--- | :--- | :--- |
| `gemini` | `全局轮转` / `All · Gemini` | Gemini | 全池可用账号 |
| `ultra_only` | `仅 Ultra` / `Ultra Only` | Gemini | 仅 `20x ULTRA` 账号 |
| `pro_only` | `PRO 轮转` / `PRO Only` | Gemini | 全部 `PRO` 账号（含 `20x ULTRA`） |
| `opus_55` | `Claude` / `Claude Only` | Claude | 全部 `PRO` 账号（严格隔离主桶 429） |
| `free_only` | `FREE` / `FREE Only` | Gemini | 仅 `FREE` 账号 |
| `off` | `关闭轮转` / `Rotation Off` | 禁用 | 仅手动切换，关闭自动看门狗 |

---

## 系统架构

```mermaid
flowchart LR
  subgraph UI["原生界面层 (544px 高密键盘优先)"]
    L["Linux 客户端 (C++17 / Qt6 QML)"]
    M["macOS 原生壳 (Swift WKWebView)"]
  end

  subgraph Daemon["本地守护中枢 (127.0.0.1:18088)"]
    API["HTTP API 与单飞刷新协调器"]
    Watchdog["六态轮转看门狗 (429 主桶隔离)"]
    Switcher["原子热切号引擎 + 会话恢复"]
  end

  subgraph Local["本机系统层 (零第三方上传)"]
    Store["~/.antigravity_hub/accounts_hub.json"]
    Keyring["Secret Service / macOS Keychain"]
    LS["本地 Language Server (127.0.0.1)"]
  end

  Cloud["Google Cloud Code 端点 (OAuth & 配额遥测)"]

  L <-->|HTTP REST + QFileSystemWatcher| API
  M <-->|HTTP REST + Cache-Control no-store| API
  API --> Watchdog --> Switcher
  API <--> Store
  Switcher <--> Keyring
  API <-->|低风险只读同步| LS
  API <-->|单飞限流 + 错峰抖动| Cloud
```

深入技术细节请参阅 [架构与原理解析](docs/architecture.md)。

---

## 快速开始

### macOS

零第三方 Python 依赖，开箱直接对接 macOS 钥匙串（`security`）：

```bash
git clone https://github.com/dunova/antigravity-hub.git
cd antigravity-hub

# 启动本地守护进程并打开看板 (http://127.0.0.1:18088)
python3 start_hub.py --port 18088 --open-browser

# 可选：首次运行从 macOS 钥匙串一键吸纳当前已登录账号
python3 start_hub.py --sync-active
```

如需构建原生 Swift `WKWebView` 桌面应用（`Antigravity Hub.app`）及配置 Aqua 后台常驻服务，请参阅 [macOS 部署指南](docs/macos-guide.md)。

### Linux（Arch / Omarchy）

```bash
# 1. 安装编译依赖
sudo pacman -S --needed base-devel qt6-base qt6-declarative qt6-svg hicolor-icon-theme python

# 2. 克隆仓库并编译原生二进制 (产物位于 build/antigravity-hub)
git clone https://github.com/dunova/antigravity-hub.git
cd antigravity-hub
./bin/build

# 3. 运行全量测试 (Qt6 离屏测试 + Python 测试)
./bin/test
PYTHONPATH=. pytest -q tests/

# 4. 安装至用户目录 (~/.local/bin/antigravity-hub，无需 sudo) 并启动服务
./bin/install --local
python3 start_hub.py --port 18088
# 或使用 systemd 用户服务:
# cp deploy/antigravity-hub.service ~/.config/systemd/user/
# systemctl --user enable --now antigravity-hub.service

# 5. 启动原生 Qt6 客户端
antigravity-hub
```

关于 PKGBUILD 打包、Hyprland 窗口规则与 Omarchy `colors.toml` 动态主题联动，请参阅 [Linux 部署指南](docs/linux-guide.md)。

---

## 快捷键速查

| 快捷键 | 功能说明 |
| :--- | :--- |
| `J` / `K` 或 `↓` / `↑` | 上下移动焦点行 |
| `Enter` | 原子热切号至当前选中账号 |
| `PgUp` / `PgDn` | 翻页浏览（严格每页 20 个账号） |
| `/` 或 `Ctrl+F` | 聚焦搜索输入框 |
| `R` 或 `Ctrl+R` / `F5` | 触发全池单飞配额刷新 |
| `M`（macOS `Cmd+D`） | 切换全局隐私打码（`******`） |
| `T` | 循环切换主题（跟随系统 / 暗色 / 浅色） |
| `S`（macOS `Cmd+,`） | 打开控制台设置弹窗 |
| `?` 或 `F1` | 打开或关闭快捷键速查浮层 |
| `Esc` | 逐级关闭弹窗、清空搜索或释放焦点 |
| `Q` | 退出桌面前端（后台守护进程保持运行） |

---

## 常见问题（FAQ）

<details>
<summary><b>为什么 Antigravity Hub 不使用本地 HTTP 反代中转？</b></summary>

反代中转不仅增加额外的网络延迟与崩溃风险，还容易因请求头或 TLS 指纹差异触发风控。Antigravity Hub 直接将刷新后的 OAuth 凭据原子写入系统原生钥匙串（Linux Secret Service 或 macOS Keychain），由官方 IDE 与 Language Server 直接向 Google 发起请求，实现零开销、零中转损耗的原生体验。

</details>

<details>
<summary><b><code>5H</code> 与 <code>W</code>（周额度）倒计时是如何计算的？什么是 <code>0% Capped</code>？</b></summary>

当账号的 `5H` 滑动窗口激活并拿到重置时间戳后，若云端未下发周重置锚点，系统会基于已验证的 `586800s`（`6 天 19 小时`）耦合偏移量同秒推导周重置时间。当周配额彻底归零（`< 1%`）时，界面自动短路并将 `5H` 同步标记为 `0% 用尽`（`0% Capped`），防止出现“周额度已空却显示 5H 100%”的误导。

</details>

<details>
<summary><b>刷新或遇到 <code>403 VALIDATION_REQUIRED</code> 时如何避免误封？</b></summary>

全池刷新采用单飞协调器与有界并发（含随机错峰抖动与动态平台一致 UA）。一旦账号遇到 `403 VALIDATION_REQUIRED`，系统会立即将其隔离并提取官方验证链接供用户在隔离浏览器容器内完成验证，绝不会在后续自动轮询中高频撞击风控账号。

</details>

<details>
<summary><b>隐私打码模式（<code>M</code>）在截图和录屏时真的安全吗？</b></summary>

开启打码模式后，列表账号列、悬浮提示（Tooltip）、切号通知 Toast 与 DOM 属性均统一脱敏为严格 6 星号（`******`），彻底消除同前缀跨域名碰撞与悬停明文泄漏风险。

</details>

---

## 文档导航与社区规范

- **深度指南**：[架构与原理解析](docs/architecture.md) · [macOS 部署指南](docs/macos-guide.md) · [Linux 部署指南](docs/linux-guide.md) · [配置与本地 API 参考](docs/configuration.md)
- **项目治理**：[更新日志 (CHANGELOG)](CHANGELOG.md) · [贡献指南](CONTRIBUTING.md) · [安全政策](SECURITY.md) · [行为准则](CODE_OF_CONDUCT.md)
- **开源许可**：本项目基于 [MIT License](LICENSE) 开源。
