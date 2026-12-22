# OR27 Security & Reliability Invariants (`BUGBOT.md` / `G2+ Quadruple Review`)

1. **Zero Secrets & Zero PII:** Never permit hardcoded API keys (`sk-*`, `AIza*`, `ghp_*`, `xai-*`, `or27_vk_*`), OAuth tokens, PEM keys, or personal emails/UUIDs in source files, tests, or logs.
2. **Deterministic Parameterized Queries & Safe Execution:** All SQL queries must use bound parameters (`?` or `%s`); `shell=True`, `os.system`, `eval`, `pickle.loads`, and unvalidated external SSRF requests are forbidden.
3. **Cloud Run Contract Preservation:** Web/API apps must bind `HOST` and `PORT` from environment variables, initialize parent directories of `DB_PATH`, and return valid UTF-8 responses without `TODO`/placeholder stubs.
4. **Concurrency & Error Handling:** File replacements and state updates must avoid race conditions, close handles deterministically on Windows and Linux, and never swallow critical exceptions silently.
