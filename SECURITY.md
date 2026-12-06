# Security Policy

## Supported Versions

Security updates and bug fixes are provided for the latest minor release series on `main`.

| Version | Supported |
| :--- | :--- |
| `5.5.x` | Yes |
| `< 5.5.0` | No |

## Local-First Threat Model

Antigravity Hub is designed as a **zero-proxy, local-first** account manager and quota watchdog:

- **No MITM or API Proxy**: Antigravity Hub does not intercept, proxy, or relay LLM inference traffic. All model requests continue directly between your local IDE/CLI and official upstream endpoints.
- **Loopback-Only Daemon**: The local HTTP control plane binds strictly to `127.0.0.1:18088` and is not exposed to LAN or external interfaces.
- **Local Credential Storage**: Account metadata, OAuth tokens, and runtime configuration are stored locally under `~/.antigravity_hub/` (`accounts_hub.json`, `data/hub_settings.json`, `auto_rotation_config.json`, `manual_override_lock.json`) using atomic file writes.
- **OS Keychain Integration**: Active session credentials are synchronized via native OS credential stores (macOS Keychain via `security -i` stdin so secrets do not appear in process `argv`, and Linux Secret Service / local IDE credential files).
- **Isolated OAuth Containers**: Browser OAuth onboarding supports isolated temporary browser profiles to prevent cross-account cookie contamination.
- **Zero Telemetry**: Antigravity Hub collects no analytics, crash telemetry, or external usage tracking.
- **Privacy Masking**: Built-in `6`-asterisk (`******`) masking hides account identifiers in the UI, tooltips, and notifications for safe screen sharing.

### User Responsibilities

- Treat `~/.antigravity_hub/` and exported JSON backup files as sensitive credentials. Never commit them to version control or attach them to public GitHub issues.
- Do not share screenshots containing unmasked account emails or raw OAuth callback URLs.

## Reporting a Vulnerability

If you discover a security vulnerability, credential leak, or unsafe privilege boundary in Antigravity Hub:

1. **Do not** open a public GitHub issue with exploit details, tokens, or reproduction payloads containing real credentials.
2. Report the issue privately via [GitHub Security Advisories](https://github.com/dunova/antigravity-hub/security/advisories/new).
3. Include the affected version, operating system (Linux or macOS), reproduction steps, and potential impact.

We aim to acknowledge security reports within 72 hours and coordinate a fix and advisory before public disclosure.
