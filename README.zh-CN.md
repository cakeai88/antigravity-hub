<p align="center">
  <img src="docs/assets/antigravity-hub-logo.svg" alt="Antigravity Hub" width="96" height="96" />
</p>

<h1 align="center">Antigravity Hub</h1>

<p align="center">
  <strong>面向 Linux 与 macOS 的 Google Antigravity 本地多账号管理、配额监控与自动轮转中枢。</strong>
</p>

<p align="center">
  <a href="https://github.com/dunova/antigravity-hub/releases/latest"><img src="https://img.shields.io/github/v/release/dunova/antigravity-hub?style=flat-square&color=1B4D3E" alt="Latest Release" /></a>
  <img src="https://img.shields.io/badge/platform-Linux%20%7C%20macOS-1C2320?style=flat-square" alt="Linux and macOS" />
  <img src="https://img.shields.io/badge/UI-Qt6%20QML%20%7C%20Web%20%2F%20WKWebView-2E5A4C?style=flat-square" alt="Qt6 and macOS" />
  <img src="https://img.shields.io/badge/tests-144%20passing-1B4D3E?style=flat-square" alt="Tests Passing" />
  <a href="LICENSE"><img src="https://img.shields.io/badge/license-MIT-4A5550?style=flat-square" alt="MIT License" /></a>
</p>

<p align="center">
  <a href="README.md">English</a> · <strong>简体中文</strong>
</p>

<p align="center">
  <img src="docs/assets/preview-hero.png" alt="Antigravity Hub 暗色与浅色界面预览" width="100%" />
</p>

<p align="center">
  <em>原生桌面客户端暗色（英文）与浅色（中文）实拍，所有演示数据均为 100% 合成虚拟账号。</em>
</p>

## 项目简介

Antigravity Hub 是一款完全运行在本机的 Google Antigravity 多账号管理工具，无需任何中转代理或云端服务。它提供实时双轨配额（`5H` 滑动窗口与 `W` 周总额度）监控、耗尽自动轮转、系统级原子热切号与会话接力，并在 Linux（C++17 / Qt6 QML 原生客户端）与 macOS（Swift WKWebView 原生壳 + 本地 HTTP 守护进程）上保持一致的 `544px` 高密键盘优先体验。

## 核心特性

- **双窗口配额实时遥测**：同步展示 **Gemini** 与 **Claude** 的 `5H` 和 `W`（周额度）双轨进度条、整数百分比与等宽倒计时；5H 窗口一旦激活自动联动推导周重置倒计时，周额度归零时自动短路标记为 `0% Capped`，`FREE` 账号自动居中展示单轨周额度。
- **零反代原子切号与会话恢复**：直接读写本机钥匙串（Linux Secret Service / macOS Keychain）与本地凭据文件，内置 OAuth 临期自动续签与在途会话精准恢复。
- **六态自动轮转策略**：顶栏一键切换 `全局轮转`、`仅 Ultra`、`PRO 轮转`、`Claude`、`FREE` 或 `关闭轮转`，支持 `0%` 至 `50%` 保底阈值与多种选号策略（最高配额优先、轮流循环、最少使用优先、黏性锁定当前）。
- **智能刷新与保鲜策略**：支持单飞并发全池刷新与实时进度展示（`done/total`）、单行悬浮即时刷新、全局额度重置自动恢复，以及可调后台自动刷新周期（`仅手动刷新` 或每 `30 分钟` 至 `4 小时`）。
- **账号强隔离与一键隐私打码**：OAuth 授权与账号验证默认按账号隔离独立浏览器配置目录，支持单账号独立代理；按 `M` 键即可一键将全部账号名脱敏为 `******`，方便截图与录屏分享。
- **高密跨语言极简界面**：顶栏采用无语言截断的纯图标设计（刷新、打码、主题、设置），支持中英文实时无重启切换、暗色 / 浅色 / 跟随系统三态主题（Linux 自动联动 Omarchy `colors.toml`）、拖拽排序与全键盘导航。

## 界面展示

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
      <sub><b>控制台设置</b>：轮转模式、策略、阈值、错峰预热、主题、语言与自动刷新周期</sub>
    </td>
  </tr>
</table>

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

### Linux（Arch / Omarchy）

#### 1. 安装编译依赖

```bash
sudo pacman -S --needed base-devel qt6-base qt6-declarative qt6-svg hicolor-icon-theme python
```

#### 2. 编译并运行自动化测试

```bash
git clone https://github.com/dunova/antigravity-hub.git
cd antigravity-hub

# 编译原生二进制（产物位于 build/antigravity-hub）
./bin/build

# 运行 Qt6 离屏单元测试与 Python 自动化测试
./bin/test
PYTHONPATH=. pytest -q tests/
```

#### 3. 安装与启动

```bash
# 安装至用户目录 (~/.local/bin/antigravity-hub 及桌面入口，无需 sudo)
./bin/install --local

# 启动本地守护服务（默认监听 127.0.0.1:18088）
python3 start_hub.py --port 18088
# 或启用 systemd 用户服务：
# cp deploy/antigravity-hub.service ~/.config/systemd/user/
# systemctl --user enable --now antigravity-hub.service

# 启动原生 Qt6 桌面客户端
antigravity-hub
```

## 快捷键速查

| 快捷键 | 功能 |
| :--- | :--- |
| `J` / `K` 或 `↓` / `↑` | 上下移动焦点行 |
| `Enter` | 热切换至当前选中账号 |
| `PgUp` / `PgDn` | 翻页（每页 20 个账号） |
| `/` | 聚焦搜索输入框 |
| `R` | 刷新全池配额 |
| `M` | 切换隐私打码（`******`） |
| `T` | 循环切换主题（跟随系统 / 暗色 / 浅色） |
| `S` | 打开控制台设置 |
| `?` / `F1` | 打开或关闭快捷键速查浮层 |
| `Esc` | 关闭弹窗、清空搜索或释放焦点 |
| `Q` | 退出桌面界面（后台守护进程保持运行） |

## 项目结构

```text
antigravity-hub/
├── src/               # Linux 原生 C++17 + Qt6 QML 桌面客户端
│   ├── main.cpp       # 入口、CLI 参数与 QML 上下文装配
│   ├── models.*       # AccountModel、配额解析、倒计时与代理过滤排序
│   ├── backend.*      # 异步 HTTP 通信与守护控制
│   ├── theme.*        # 暗色 / 浅色 / 跟随系统与 Omarchy 主题实时监听
│   ├── *.qml          # HeaderBar、FilterBar、AccountListView、SettingsDialog
│   └── i18n/          # 中英文热切换词库 (en.json / zh-CN.json)
├── hub/               # 本地 HTTP 守护中枢 (127.0.0.1:18088) 与 Web / WKWebView 看板
├── core/              # 自动轮转看门狗、原子切号引擎与会话恢复
├── deploy/            # systemd 用户服务模板与 macOS Swift WKWebView 外壳
├── tests/             # Qt6 离屏测试 (36 项) + Python 单元与回归测试 (108 项)
└── bin/               # 编译、测试与安装脚本
```

## 隐私与安全

- **100% 本地持久化**：所有账号凭据、Token 与配额缓存仅保存在本机 `~/.antigravity_hub/` 目录，绝不向任何第三方服务器上传。
- **零中转架构**：仅在本机守护进程、本地 IDE 与 Google 官方端点之间直接通信。
- **全合成演示素材**：本仓库内所有截图、文档与测试用例均使用 `example.com` 合成演示数据，不含任何真实账号信息。

## 开源许可

本项目基于 [MIT License](LICENSE) 开源。
