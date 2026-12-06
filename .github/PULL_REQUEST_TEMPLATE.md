## Summary

Describe the problem this pull request solves and summarize the changes made.

## Related Issue

- Closes #

## Changes

- 

## Verification

Run the applicable checks locally before requesting review:

- [ ] `python3 -m py_compile start_hub.py core/*.py hub/*.py cli/*.py`
- [ ] `node --check hub/dashboard.js`
- [ ] `PYTHONPATH=. pytest -q tests/`
- [ ] `./bin/test` (with `QT_QPA_PLATFORM=offscreen`)
- [ ] `./bin/build`

## Privacy & Quality Checklist

- [ ] No real emails, OAuth tokens, refresh tokens, LAN IPs, or personal filesystem paths are included in code, tests, docs, or screenshots (synthetic `example.com` data only).
- [ ] No prose em-dashes or tilde ranges (`~`) were introduced in UI strings or documentation.
- [ ] Documentation and i18n keys (`src/i18n/en.json` and `src/i18n/zh-CN.json`) remain symmetric if UI text changed.
