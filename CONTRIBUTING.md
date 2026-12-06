# Contributing to Antigravity Hub

Thank you for your interest in contributing to **Antigravity Hub**. Every pull request, bug report, and documentation improvement helps keep this zero-proxy multi-account and quota hub fast, reliable, and clean across Linux and macOS.

## Development Prerequisites

### Core Daemon and Web UI (Linux and macOS)

- **Python**: 3.9 or newer (the daemon and HTTP server use the Python standard library with zero mandatory third-party packages; see `requirements.txt`)
- **Test and lint tools**: `pytest`, `node` (for `hub/dashboard.js` syntax checks)

### Linux Native Desktop Client (Qt6 / QML)

- **Qt6**: `qt6-base-dev`, `qt6-declarative-dev`, `qt6-svg-dev`, `qmake6`, `libgl1-mesa-dev`, plus a C++17 compiler (`g++` or `clang++`) and `make`
- **QML linter** (optional, recommended): `qmllint` from Qt6

### macOS Native Wrapper (`WKWebView`)

- **macOS**: Xcode Command Line Tools (`swiftc` with `Cocoa` and `WebKit` frameworks)

## Local Setup and Build

Clone the repository and run the build script for the Linux Qt6 client:

```bash
git clone https://github.com/dunova/antigravity-hub.git
cd antigravity-hub
./bin/build
```

For macOS native wrapper verification (on macOS):

```bash
swiftc -typecheck deploy/macos/AntigravityHub.swift
```

See [docs/macos-guide.md](docs/macos-guide.md) for full `.app` bundle compilation steps.

To run the local Python HTTP daemon in isolation without touching your personal configuration directory, set `ANTIGRAVITY_HUB_DIR` to a temporary directory:

```bash
ANTIGRAVITY_HUB_DIR=/tmp/antigravity-hub-dev python3 start_hub.py --port 18088
```

## Test and Verification Commands

All pull requests must pass the full automated test suite and syntax checks before review:

```bash
# 1. Python syntax and unit/integration test suite
python3 -m py_compile hub/server.py core/*.py
PYTHONPATH=. pytest -q tests/

# 2. Web dashboard JavaScript syntax check
node --check hub/dashboard.js

# 3. Linux Qt6 / QML offscreen test suite (runs ./build/tests/antigravity-hub_tests)
./bin/test

# 4. Linux Qt6 single-binary build check
./bin/build
```

If you edit QML files in `src/`, also run `qmllint` on the modified files when available.

## Design and Architecture Invariants

Antigravity Hub enforces strict visual and behavioral invariants tested in CI:

1. **Locked 544px Geometry**: The desktop window and Web UI are engineered around a fixed `544px` width (`innerTableWidth = 520px`, `38px` row height, `20` accounts per page). Do not introduce horizontal overflow, extra table columns, or wider breakpoints.
2. **Omarchy Zero-Blue Palette**: Both dark (`jade-horse` mineral tones) and light (`flexoki-light` warm paper with ink-pine `#1B4D3E`) themes strictly forbid blue, sky, cyan, and indigo hex colors, as well as fluorescent greens in light mode. All controls use `0px` architectural corners and `1px` hairlines.
3. **Icon-First, Language-Agnostic Chrome**: Keep header and action controls compact so neither English nor Simplified Chinese labels wrap or clip. Every `qsTr(...)` string in `src/*.qml` must remain symmetric across `src/i18n/en.json` and `src/i18n/zh-CN.json`.
4. **Strict Primary-Bucket 429 Isolation**: Preserve primary-bucket cooldown isolation in `core/rotator.py` and `hub/server.py` (cross-bucket 429 responses must not trigger blind account switches when the active rotation bucket is healthy).
5. **Typography Hygiene**: Avoid em-dashes and tilde numeric ranges in UI copy, comments, and documentation; use colons, commas, parentheses, and `to` (or `至`/`到` in Chinese).

## Privacy and Synthetic Data Rules

Never commit or paste real user data anywhere in code, tests, fixtures, documentation, or screenshots:

- **Synthetic accounts only**: Use fictional `example.com` addresses (such as `alex.dev@example.com`, `elena.ops@example.com`, `marcus.ai@example.com`).
- **Zero secrets or local paths**: Never include real OAuth tokens, refresh tokens, Google `sub` IDs, LAN IP addresses, machine hostnames, or personal home directory paths.
- **Masking and screenshots**: Any screenshots attached to PRs or issues must be captured against synthetic data or with privacy masking enabled.

## Pull Request Workflow

1. Fork the repository and create a descriptive branch from `main` (for example, `fix/countdown-alignment` or `feat/linux-hotkey`).
2. Keep changes focused and minimal; avoid unrelated refactoring.
3. Update or add tests in `tests/` for any bug fix or new behavior.
4. Run the full verification commands listed above and confirm exit code `0`.
5. Open a pull request against `main` using the repository PR template, summarizing the change, test results, and screenshots (if UI-related).
