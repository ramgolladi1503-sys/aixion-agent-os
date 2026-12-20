# B01 Independent QA Reproduction Evidence — Poket (Aixion Control Tower)

- **Gate:** `B01` (scope unchanged: `docs/build-scope.json` remains `B01`, allowed roots `backend/`, `integrations/`)
- **Repository:** `/Users/madhuram/AixionLab/poket` (isolated native APFS clone, non-iCloud)
- **Branch:** `b01/codex-hook-backend`
- **Commit SHA:** `2851afe40212f360e8bc8c105e19732b9cdf6797`
- **Date:** 2026-12-21
- **Environment:** macOS 27.0 (`26A428`) arm64, Apple M1, 8 GB RAM, CPython `3.12.16` (`/Users/madhuram/AixionLab/.venvs/poket-b01`), `pytest 9.1.1`, `fastapi 0.168.3`, `NO_PROXY=127.0.0.1,localhost`
- **Status:** `INDEPENDENTLY_VERIFIED` (automated suites only; live interactive Codex CLI prompt verification and founder acceptance remain pending)

---

## Reproduced Test Results

| Suite | Command | Expected | Observed | Duration | Result |
|---|---|---|---|---|---|
| Integrations | `NO_PROXY=127.0.0.1,localhost .../python -m pytest -q -rs integrations --import-mode=importlib` | 328 pass, 8 Windows skips | **328 passed, 8 skipped, 0 failed** | `8.03s` | **PASS** |
| Backend B01 (12 files) | `cd backend && NO_PROXY=127.0.0.1,localhost .../python -m pytest -q -rs test_approval_*.py test_antigravity_approval_wait.py test_codex_*.py test_sqlite_*.py` | 157 pass, 0 fail | **157 passed, 0 failed, 1 warning** (`StarletteDeprecationWarning`) | `83.94s` | **PASS** |
| Scope Checker | `python3 -m unittest scripts/test_build_scope.py` | 12 pass | **12 passed, 0 failed** | `16.84s` | **PASS** |

### Skipped Tests (Platform Boundary)
All 8 skips are Windows-only security tests (`integrations/antigravity/test_antigravity_host_security.py` × 2, `integrations/codex/test_codex_windows_security.py` × 6) requiring native Windows ACL, reparse points, and Credential Manager. None skipped on macOS logic paths.

---

## Important Distinction (Simulated vs Live)
These suites exercise real spawned `uvicorn`, isolated SQLite databases, and `integrations/codex/aixion_permission_request_hook.py` subprocesses — **NOT** an interactive live `codex` CLI terminal session prompting a real user. Live interactive Codex CLI verification is scheduled for **Wave 2**.
