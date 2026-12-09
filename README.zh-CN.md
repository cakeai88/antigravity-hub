<p align="center">
  <img src="docs/assets/antigravity-hub-logo.svg" alt="Antigravity Hub" width="88" height="88" />
</p>

<h1 align="center">Antigravity Hub</h1>

<p align="center">
  <strong>面向 macOS 与 Linux 的零中转多账号管理、双轨配额遥测与本地钥匙串原子热切号中枢。</strong>
</p>

<p align="center">
  <a href="https://github.com/dunova/antigravity-hub/actions/workflows/ci.yml"><img src="https://github.com/dunova/antigravity-hub/actions/workflows/ci.yml/badge.svg" alt="CI" /></a>
  <a href="https://github.com/dunova/antigravity-hub/releases/latest"><img src="https://img.shields.io/github/v/release/dunova/antigravity-hub?style=flat-square&color=1B4D3E" alt="Latest Release" /></a>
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

## 下载与安装

### macOS（Apple Silicon 与 Intel）

从 [GitHub Releases](https://github.com/dunova/antigravity-hub/releases/latest) 下载自包含 `.dmg` 安装镜像：

- **Apple Silicon（`arm64`）**：[`Antigravity-Hub-v5.7.0-macos-arm64.dmg`](https://github.com/dunova/antigravity-hub/releases/download/v5.7.0/Antigravity-Hub-v5.7.0-macos-arm64.dmg)
- **Intel（`x86_64`）**：[`Antigravity-Hub-v5.7.0-macos-x86_64.dmg`](https://github.com/dunova/antigravity-hub/releases/download/v5.7.0/Antigravity-Hub-v5.7.0-macos-x86_64.dmg)

将 **Antigravity Hub.app** 拖入 **应用程序（Applications）** 后直接打开。应用内嵌独立运行环境，无需安装 Xcode、Homebrew 或 Python。

> **macOS Sequoia 首次打开提示**：若系统拦截未公证构建，前往 **系统设置 > 隐私与安全性 > 仍要打开**，或在终端执行：
> ```bash
> xattr -dr com.apple.quarantine "/Applications/Antigravity Hub.app"
> ```

### Linux（`x86_64` AppImage 与 Arch `PKGBUILD`）

**跨发行版一键安装**（锁定正式发布 Tag，自动校验 `SHA256SUMS.txt` 并配置图标、启动器与可选 `systemd --user` 后台服务）：

```bash
curl -fsSL https://github.com/dunova/antigravity-hub/releases/download/v5.7.0/install.sh | bash
```

**便携 AppImage**：也可直接下载 [`Antigravity-Hub-v5.7.0-linux-x86_64.AppImage`](https://github.com/dunova/antigravity-hub/releases/download/v5.7.0/Antigravity-Hub-v5.7.0-linux-x86_64.AppImage)。

**Arch Linux / Omarchy（`PKGBUILD`）**：

```bash
git clone https://github.com/dunova/antigravity-hub.git
cd antigravity-hub
./bin/install --pkg
systemctl --user enable --now antigravity-hub.service
```

## 核心特性

- **双轨 `5H` + `周额度` 实时遥测**：同步追踪 Gemini 与 Claude 的 `5H` 滑动窗口与 `W` 周配额倒计时，周额归零自动短路为 `0% 用尽`，配合非阻塞单飞刷新保持状态新鲜。
- **零中转本地钥匙串切号**：直接写入 Linux Secret Service 或 macOS Keychain，零本地反代、零云端中转、零 IDE 流量拦截。
- **零配置局域网 / 虚拟局域网多机防撞号**：在设置中一键开启后，仅通过单向 SHA-256 指纹在局域网或 Tailscale / ZeroTier 私有网段协同避让，零明文邮箱传输、零公网流量。
- **一键隐私打码与 Vim 键盘流**：按 `M` 即时全列打码为 `******` 方便录屏分享；`544px` 高密原生界面（Linux Qt6 QML 与 macOS Swift `WKWebView` 像素级一致），全程支持 `J`/`K`/`Enter`/`/`/`?` 键盘操作。

## 界面预览

<table>
  <tr>
    <td align="center" width="50%">
      <img src="docs/assets/preview-masked.png" alt="一键隐私打码模式" width="100%" />
      <br />
      <sub><b>隐私打码（<code>M</code>）</b>：全列脱敏为 <code>******</code></sub>
    </td>
    <td align="center" width="50%">
      <img src="docs/assets/preview-settings.png" alt="偏好设置弹窗" width="100%" />
      <br />
      <sub><b>偏好设置</b>：轮转策略、阈值、错峰预热、多机防撞号与主题</sub>
    </td>
  </tr>
  <tr>
    <td align="center" width="50%">
      <img src="docs/assets/preview-add-account.png" alt="账号纳管弹窗" width="100%" />
      <br />
      <sub><b>账号纳管</b>：吸纳当前钥匙串账号、隔离 OAuth 与 JSON 导入</sub>
    </td>
    <td align="center" width="50%">
      <img src="docs/assets/preview-help.png" alt="快捷键速查浮层" width="100%" />
      <br />
      <sub><b>快捷键速查（<code>?</code>）</b>：全键盘高效控制</sub>
    </td>
  </tr>
</table>

<p align="center">
  <img src="docs/assets/showcase-platforms.png" alt="Linux Qt6 与 macOS WKWebView 跨平台对比" width="100%" />
  <br />
  <sub><b>双端像素级一致</b>：Linux Qt6 QML 原生客户端（左）与 macOS Swift <code>WKWebView</code>（右）</sub>
</p>

## 快捷键

| 快捷键 | 功能 | 快捷键 | 功能 |
| :--- | :--- | :--- | :--- |
| `J` / `K` 或 `↓` / `↑` | 上下移动焦点行 | `R` / `Ctrl+R` / `F5` | 全池单飞配额刷新 |
| `Enter` | 切换至选中账号 | `M`（macOS `Cmd+D`） | 切换全局隐私打码（`******`） |
| `PgUp` / `PgDn` | 翻页（每页 20 个账号） | `T` | 循环切换主题（跟随系统 / 暗色 / 浅色） |
| `/` / `Ctrl+F` | 聚焦搜索框 | `S`（macOS `Cmd+,`） | 打开偏好设置 |
| `Esc` | 关闭弹窗或清空搜索 | `?` / `F1` | 打开快捷键速查 |

## 安全与隐私

- **100% 本地存储**：所有凭据、令牌与配置仅存于本机 `~/.antigravity_hub/` 与系统钥匙串。
- **零中转与零遥测**：请求仅由本机直连 Google 官方端点，无任何统计上报、崩溃收集或第三方中转。
- **加固本地 HTTP 接口**：仅监听回环地址 `127.0.0.1:18088`，强制校验 IPv6 安全 `Host`、同源 CSRF 防护、32 字节单次 OAuth `state` 与 CSP 回调页，`/api/status` 与 `/api/health` 零明文令牌输出。
- **漏洞披露**：安全问题请通过 [SECURITY.md](SECURITY.md) 报告。

## 文档导航

- [macOS 使用指南](docs/macos-guide.md) · [Linux 使用指南](docs/linux-guide.md) · [配置与本地 API 参考](docs/configuration.md) · [系统架构](docs/architecture.md)
- [更新日志](CHANGELOG.md) · [贡献指南](CONTRIBUTING.md) · [行为准则](CODE_OF_CONDUCT.md) · [MIT License](LICENSE)
