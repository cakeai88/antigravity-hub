<div align="center">
  <img src="docs/assets/antigravity-hub-logo.svg" alt="Antigravity Hub" width="84" height="84" />
  <h1 align="center">Antigravity Hub</h1>
  <p>
    <strong>从此告别 Google Antigravity 配额断档与多机撞号。</strong><br />
    实时追踪 5H 与周配额、零代理钥匙串瞬时切号、局域网多机自动防撞。
  </p>
  <p>
    <a href="https://github.com/dunova/antigravity-hub/actions/workflows/ci.yml"><img src="https://github.com/dunova/antigravity-hub/actions/workflows/ci.yml/badge.svg" alt="CI" /></a>
    <a href="https://github.com/dunova/antigravity-hub/releases/latest"><img src="https://img.shields.io/github/v/release/dunova/antigravity-hub?style=flat-square&color=1B4D3E" alt="Latest Release v5.9.7" /></a>
    <a href="LICENSE"><img src="https://img.shields.io/badge/License-MITNC--1.0-red?style=flat-square" alt="MITNC-1.0 源码可用协议" /></a>
  </p>
  <p>
    <a href="README.md">English</a> · <strong>简体中文</strong> &nbsp;|&nbsp; <a href="#安装">安装</a> · <a href="#为什么选择-antigravity-hub">核心特性</a> · <a href="#工作原理">工作原理</a> · <a href="#安全保障">安全保障</a>
  </p>
</div>

<p align="center">
  <img src="docs/assets/demo-zh.gif" alt="Antigravity Hub 实时演示：双窗配额监控、手动钥匙串切号、隐私打码、主题切换与多机防撞号" width="100%" /><br />
  <sub>实时 5H 与周配额监控、手动钥匙串切号、隐私打码（<code>M</code>）、明暗主题切换（<code>T</code>）与局域网多机防撞。</sub>
</p>

> [!WARNING]
> **服务条款合规与封号风险声明（公开版默认纯手动模式）**
> 公开版本默认**全部关闭所有自动化与后台云端轮询功能**，仅保留手动切换（默认 `自动轮转 = 关闭`、`自动随机预热 = 关闭`、`自动保鲜刷新 = 仅手动刷新`、`后台查额 = 关闭`、`过期自动复核 = 关闭`）。
>
> 在设置或顶栏手动开启自动轮转切号、外部 1-token 预热、定时云端刷新或后台云端 OAuth 轮询，**可能违反《Google Antigravity 附加服务条款》**（涉及规避配额限制或在官方运行时外使用 OAuth 凭证），存在导致 Antigravity 访问受限或封禁的风险。本工具仅面向本人合法拥有的多账号本地管理，强烈建议不要将绑定主 Gmail、网盘或支付账单的个人主号放入第三方切号池；**用户自行开启相关自动化功能所产生的一切风险与后果由用户本人承担**。

## 为什么选择 Antigravity Hub

<table>
  <tr>
    <td width="50%" valign="top"><strong>双窗配额实时雷达</strong><br />基于本机回环状态同屏掌握 Gemini 与 Claude 的 <code>5H</code> 与 <code>周额度</code> 倒计时，周额耗尽自动标记 <code>0% 用尽</code>。</td>
    <td width="50%" valign="top"><strong>默认纯手动零代理切换</strong><br />直接读写系统原生钥匙串按需手动切号，无需本地反代、不截流 IDE 对话，公开版默认关闭全部后台自动化。</td>
  </tr>
  <tr>
    <td width="50%" valign="top"><strong>可选自动化（风险自担）</strong><br />自动轮转、1-token 预热与定时云端刷新默认关闭，仅在偏好设置中显式阅读并确认服务条款风险提示后方可手动开启。</td>
    <td width="50%" valign="top"><strong>局域网多机自动防撞号</strong><br />可选开启局域网或 Tailscale 协同，仅交换单向 SHA-256 指纹，彻底避免多台设备抢用同一账号。</td>
  </tr>
</table>

## 安装

### macOS

从 [GitHub Releases](https://github.com/dunova/antigravity-hub/releases/latest) 下载自包含 `.dmg`，将 **Antigravity Hub.app** 拖入 **应用程序（Applications）** 即可直接运行，无需配置 Python 或 Homebrew：

- **Apple Silicon**：[`Antigravity-Hub-v5.9.7-macos-arm64.dmg`](https://github.com/dunova/antigravity-hub/releases/download/v5.9.7/Antigravity-Hub-v5.9.7-macos-arm64.dmg)
- **Intel**：[`Antigravity-Hub-v5.9.7-macos-x86_64.dmg`](https://github.com/dunova/antigravity-hub/releases/download/v5.9.7/Antigravity-Hub-v5.9.7-macos-x86_64.dmg)

<details>
<summary>macOS Sequoia 首次打开提示（Gatekeeper）</summary>

若系统拦截未公证构建，前往 **系统设置 > 隐私与安全性 > 仍要打开**，或在终端执行：

```bash
xattr -dr com.apple.quarantine "/Applications/Antigravity Hub.app"
```

开机后台守护与 Homebrew Cask 安装请见 [macOS 使用指南](docs/macos-guide.md)。

</details>

### Linux

执行锁定正式版本的安装脚本（自动校验 `SHA256SUMS.txt` 并配置图标、启动器与可选 `systemd --user` 后台服务）：

```bash
curl -fsSL https://github.com/dunova/antigravity-hub/releases/download/v5.9.7/install.sh | bash
```

或直接下载便携 AppImage：[`Antigravity-Hub-v5.9.7-linux-x86_64.AppImage`](https://github.com/dunova/antigravity-hub/releases/download/v5.9.7/Antigravity-Hub-v5.9.7-linux-x86_64.AppImage)。

<details>
<summary>Arch Linux 打包与源码构建</summary>

```bash
git clone https://github.com/dunova/antigravity-hub.git && cd antigravity-hub
./bin/install --pkg
systemctl --user enable --now antigravity-hub.service
```

无 `sudo` 源码构建与桌面集成请见 [Linux 使用指南](docs/linux-guide.md)。

</details>

## 界面一览

<p align="center">
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="docs/assets/feature-strip-dark-zh.png" />
    <source media="(prefers-color-scheme: light)" srcset="docs/assets/feature-strip-light-zh.png" />
    <img src="docs/assets/feature-strip-dark-zh.png" alt="Antigravity Hub 偏好设置、账号纳管与一键隐私打码预览" width="100%" />
  </picture><br />
  <sub>轮转策略与多机防撞设置、三步极速账号纳管、录屏一键 <code>******</code> 全局打码（<code>M</code>）。</sub>
</p>

## 工作原理

<p align="center">
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="docs/assets/architecture-dark-zh.svg" />
    <source media="(prefers-color-scheme: light)" srcset="docs/assets/architecture-light-zh.svg" />
    <img src="docs/assets/architecture-dark-zh.svg" alt="Antigravity Hub 零中转本地安全架构图" width="100%" />
  </picture>
</p>

### 安全保障

- **零代理、零截流**：IDE 始终直连 Google 官方接口，Antigravity Hub 绝不架设中转代理，也不会拦截或记录任何对话与推理流量。
- **100% 本地存储与零遥测**：所有凭据与配额缓存仅存于系统钥匙串与本机 `~/.antigravity_hub/`，绝无云端上传、统计上报或崩溃回传。
- **私有网段防撞协同**：可选多机同步仅在局域网或私有 VPN 内交换单向 SHA-256 指纹，本地控制接口严格绑定 `127.0.0.1:18088`。安全披露请见 [SECURITY.md](SECURITY.md)。

## 快捷键

<details>
<summary>展开完整快捷键列表（应用内随时按 <code>?</code> 查看）</summary>

| 快捷键 | 功能 | 快捷键 | 功能 |
| :--- | :--- | :--- | :--- |
| `J` / `K` 或 `↓` / `↑` | 上下移动焦点行 | `R` / `Ctrl+R` / `Cmd+R` | 刷新全池配额 |
| `Enter` | 切换至选中账号 | `M` / `Cmd+D` | 切换全局隐私打码（`******`） |
| `PgUp` / `PgDn` | 翻页（每页 20 个账号） | `T` | 循环切换主题（跟随系统 / 暗色 / 浅色） |
| `/` / `Ctrl+F` / `Cmd+F` | 聚焦搜索框 | `S` / `Cmd+,` | 打开偏好设置 |
| `Esc` | 关闭弹窗或清空搜索 | `?` / `F1` | 打开快捷键速查 |

</details>

## 文档导航

[macOS 使用指南](docs/macos-guide.md) · [Linux 使用指南](docs/linux-guide.md) · [配置与本地 API](docs/configuration.md) · [系统架构](docs/architecture.md) · [更新日志](CHANGELOG.md) · [贡献指南](CONTRIBUTING.md) · [安全政策](SECURITY.md) · [MITNC-1.0 协议（源码可用）](LICENSE)
