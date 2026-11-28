# Build log

What broke while building this, why, and how it was fixed. The README's "What broke and how I
fixed it" section is drawn from here, so entries are written as they happen, not reconstructed.

## 2026-11-28: Phase 1 started

- Toolchain: uv 0.13 installed with winget, Python 3.13 installed through uv.
- **Broke:** `uv` wasn't found right after `winget install`. **Why:** winget adds it to `PATH`, but
  only for new shells; the running session kept the old `PATH`. **Fix:** call it from the WinGet
  package folder until the next session. CI is unaffected because it uses `astral-sh/setup-uv`.

## 2026-11-28: Database tests hung on Windows

- **Broke:** the first integration run never finished, and Postgres showed no connection from it.
- **Why:** the connection strings used `localhost`. On Windows that resolves to IPv6 `::1` first,
  but Docker Desktop publishes Postgres on `127.0.0.1` only, and the IPv6 attempt hangs instead of
  being refused. A timed probe showed it: `127.0.0.1` connected in 0.03 s, `localhost` in 10 s
  (the full `connect_timeout`). Each test opens several connections, so the suite looked frozen.
- **Fix:** `helpdesk init` now writes `127.0.0.1`, with a test pinning it. Existing `.env` files
  needed their host changed by hand, because `init` never overwrites values.
- **Also:** psycopg's async mode can't use Windows' default Proactor event loop, so the test suite
  asks pytest-asyncio for a selector loop on Windows (`pytest_asyncio_loop_factories`).
- **Note:** the KB ingest runs as the migration owner (the `postgres` superuser locally and in CI),
  which bypasses RLS by design. Every runtime read goes through `mcp_server`, which can't.

## 2026-11-28: Article titles with a colon broke the loader

- **Broke:** the first full corpus run crashed with a raw `yaml.scanner.ScannerError` on
  "Teams meetings: can't join, or no audio".
- **Why:** in YAML, an unquoted `: ` inside a value starts a mapping. Five of the 84 titles had one.
  Worse, the loader let the YAML library's error escape, so the message didn't say which file.
- **Fix:** the loader now wraps YAML errors in `ArticleError` naming the file (with a test), and the
  five titles are quoted.

## 2026-11-28: Retrieval baseline

- First run of `helpdesk evals retrieval` on the seeded database: **100 cases, recall@5 1.000,
  0 leaks.** The CI bar is set at 0.95 (baseline minus 0.05), and any leak fails the job.
- **Caveat, written down on purpose:** the same author wrote the questions and the articles, so the
  wording overlaps more than real employees' questions will. Perfect recall here is an optimistic
  number. The live agent eval in phase 2, and later real pilot questions, are the honest test.
