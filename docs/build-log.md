# Build log

What broke while building this, why, and how it was fixed. The README's "What broke and how I
fixed it" section is drawn from here, so entries are written as they happen, not reconstructed.

## 2026-11-28: Phase 1 started

- Toolchain: uv 0.13 installed with winget, Python 3.13 installed through uv.
- **Broke:** `uv` wasn't found right after `winget install`. **Why:** winget adds it to `PATH`, but
  only for new shells; the running session kept the old `PATH`. **Fix:** call it from the WinGet
  package folder until the next session. CI is unaffected because it uses `astral-sh/setup-uv`.
