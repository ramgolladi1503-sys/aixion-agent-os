# B01 Independent QA Reproduction Evidence — Poket (Aixion Control Tower)

- **Gate:** `B01` (scope unchanged: `docs/build-scope.json` remains `B01`, allowed roots `backend/`, `integrations/`)
- **Repository:** `/Users/madhuram/AixionLab/poket` (isolated native APFS clone, non-iCloud)
- **Branch:** `b01/codex-hook-backend`
- **Commit SHA:** `2851afe40212f360e8bc8c105e19732b9cdf6797`
- **Date:** 2026-12-21
- **Environment:** macOS 27.0 (`26A428`) arm64, Apple M1, 8 GB RAM, CPython `3.12.16` (`/Users/madhuram/AixionLab/.venvs/poket-b01`), `pytest 9.1.1`, `fastapi 0.168.3`, `NO_PROXY=127.0.0.1,localhost`
- **Status:** `INDEPENDENTLY_VERIFIED` for automated suites + live local backend/hook subprocess matrix. **Interactive Codex TUI prompt loop** and **founder B01 acceptance** remain pending.

---

## 1. Reproduced Automated Baseline Suites

| Suite | Command | Observed | Duration | Result |
|---|---|---|---|---|
| Integrations | `NO_PROXY=127.0.0.1,localhost .../python -m pytest -q -rs integrations --import-mode=importlib` | **328 passed, 8 skipped, 0 failed** | `8.03s` | **PASS** |
| Backend B01 (12 files) | `cd backend && NO_PROXY=127.0.0.1,localhost .../python -m pytest -q -rs test_approval_*.py test_antigravity_approval_wait.py test_codex_*.py test_sqlite_*.py` | **157 passed, 0 failed, 1 warning** (`StarletteDeprecationWarning`) | `83.94s` | **PASS** |
| Scope Checker | `python3 -m unittest scripts/test_build_scope.py` | **12 passed, 0 failed** | `16.84s` | **PASS** |

All 8 skips are Windows-only security tests requiring native Windows ACL, reparse points, and Credential Manager.

---

## 2. Live Local FastAPI + SQLite WAL + Real Codex Hook Subprocess Matrix

**Mode:** `HOOK_SUBPROCESS_LIVE_BACKEND` (`interactive_codex_tui: false`).  
Real spawned `uvicorn app.main:app` on ephemeral loopback port, isolated SQLite WAL database, registered `CODEX` agent, real `POST /approvals/{id}/decision`, and real `integrations/codex/aixion_permission_request_hook.py` subprocesses. Raw JSON saved to `scratch/b01_live_matrix.json`.

| Scenario | Observed Evidence | Passed |
|---|---|---|
| Approve once | `approval_3a2c4282175e`, HTTP `200`, hook `behavior: "allow"`, SQLite `approval_delivery_claims` count = **`1`** | **PASS** |
| Duplicate / replay consume denied | Replaying identical `PermissionRequest` returned `behavior: "deny"` (`"Approval delivery could not be claimed safely"`) | **PASS** |
| Deny with feedback | `approval_10ddc49be913`, HTTP `200`, hook `behavior: "deny"`, message **`"Control Tower decision: DENIED"`** (**GAP PG-11: reviewer `comment` was NOT propagated into `decision.message`!**) | **PASS** (deny works; feedback propagation gap logged!) |
| Concurrent approve vs deny race | `approval_0d86483ac4f0`, `approve=200`, `deny=409`, **`single_winner: true`**, hook `allow` | **PASS** |
| Timeout expiry fail-closed | 2s timeout → `behavior: "deny"` (`"Approval timed out; the request expired and the Codex request was denied"`) | **PASS** |
| API restart recovery | `approval_aa2d8bec5896` survived real `uvicorn` terminate + restart on SQLite WAL; post-restart `approve` → HTTP `200`, hook `allow` | **PASS** |
| Mismatched review fingerprint | Bogus `review_fingerprint` rejected with HTTP **`409`** | **PASS** |
| Audit evidence | `GET /audit/events` → HTTP `200`, **`17` persisted events** | **PASS** |

> **Security check bonus:** Hook automatically rejected a symlinked macOS `/var/folders/...` workspace path until canonicalized to `/private/var/folders/...` (`GateError` → fail-closed `deny`).

---

## 3. Clear Boundary Statement (Simulated vs Interactive Codex CLI)
- `codex-cli 0.167.0` is installed, **`Logged in using ChatGPT`**, and `codex features list` reports `hooks = stable true`.
- The matrix above proves the real Poket FastAPI backend, SQLite WAL persistence, concurrency lock, single-claim delivery table, and `aixion_permission_request_hook.py` subprocess end-to-end.
- It does **NOT** substitute for an interactive `codex` TUI terminal session pausing for a human user, firing `.codex/hooks.json`, and resuming/blocking the real shell tool. That final step remains `PENDING_INTERACTIVE_CLI` before advancing `B01 → B02`.
