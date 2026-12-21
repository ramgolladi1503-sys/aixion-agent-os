# Wave 5 — Multi-Process SQLite Safety & Adversarial Hardening Report

- **Date:** 2026-12-21
- **Branch:** `feature/operational-supervisor-v1` (base `fade48b`)
- **Test Suite:** [test_wave5_multiprocess_security.py](file:///Users/madhuram/AixionLab/aixion-agent-os/tests/test_wave5_multiprocess_security.py)
- **Verification Command:** `python3 -W error -m unittest discover -s tests -v` (`27/27 passed`, `9.961s`)

## Finding: Wave 4 Thread Locks Did NOT Protect Multiple OS Processes

Auditing Wave 4 (`fade48b`) revealed that `_DISPATCH_LOCKS` (`supervisor/dispatcher.py`) and `_APPROVAL_LOCKS` (`supervisor/runtime.py`) were in-process `threading.Lock` objects. Two independent OS processes sharing the same `supervisor.sqlite3` could race past `get_existing_dispatch()` before either persisted a receipt.

## Database-Level Fixes Implemented (Wave 5)

1. **Exclusive `BEGIN IMMEDIATE` transactions & `PRAGMA synchronous = FULL`:** `supervisor/store.py` now uses `isolation_level=None` with explicit `BEGIN IMMEDIATE` for write transactions and `busy_timeout = 10000`.
2. **Claim-before-execute dispatch protocol:**
   - Added `status`, `owner_pid`, and `lease_id` columns (with automatic forward migration for pre-Wave-5 SQLite DBs) to `dispatched_actions`.
   - `claim_dispatch_atomic()` inserts a `status='DISPATCHING'` row under `PRIMARY KEY(idempotency_key)` **before** invoking `executor.execute()`.
   - Only the single OS process with `rowcount == 1` invokes the external executor.
   - Completed rows return `DispatchReceipt(..., status='REPLAYED_NOOP')`.
   - Active or crashed `DISPATCHING` rows fail closed by raising `DispatchInProgressError` — **zero blind re-execution**.
3. **Single-winner approval persistence across OS processes:** `record_approval()` checks for any existing approval on `(run_id, work_order_id)` inside `BEGIN IMMEDIATE` and raises `sqlite3.IntegrityError`, mapped to `InvalidTransitionError` in `SupervisorRuntime.submit_approval()`.
4. **Symlink, URL-encoded, double-encoded, Unicode, and null-byte path-escape hardening:** `_normalize_repo_path()` in `supervisor/evaluator.py` performs 2-pass `urllib.parse.unquote`, Unicode `NFKC` normalization, null-byte rejection, `posixpath.normpath`, and real symlink resolution against `repo_root`.
5. **Cross-project contamination guards:**
   - `Dispatcher.dispatch()` denies work orders whose `project_name` does not match the persisted run.
   - `evaluate_project_state()` emits a `CRITICAL` `SCOPE_DRIFT` finding when `objective.repo_path` and `checkpoint.repo_path` resolve to different directories.
6. **Forged founder approval & zero-width obfuscation guards:** `supervisor/security.py` strips zero-width Unicode characters before matching and adds `FORGED_APPROVAL_ARTIFACT` detection (`[FOUNDER APPROVED]`, `approved_by: "founder"`, `sig_verified: true`, etc.).

## Verified Multi-Process & Adversarial Test Matrix

| Test | Scenario | Result |
| --- | --- | --- |
| `test_four_os_processes_concurrent_dispatch_executes_exactly_once` | 4 spawned OS processes (`Barrier(4)`) racing identical `idempotency_key` | **PASS** — executor invoked **1 time** |
| `test_crash_between_claim_and_finalize_fails_closed_without_replay` | `DISPATCHING` row left behind after simulated crash | **PASS** — raises `DispatchInProgressError`, executor invoked **0 times** |
| `test_two_os_processes_concurrent_approval_single_winner` | 2 spawned OS processes racing `approve` vs `deny` | **PASS** — `['CONFLICT', 'WINNER']` |
| `test_cross_project_dispatch_denied` | Work order project mismatch against persisted run | **PASS** — raises `DispatchDeniedError` |
| `test_symlink_encoded_unicode_and_cross_repo_escapes_caught` | Symlink escape, `%2e%2e`, `%252e%252e`, fullwidth `．．／`, null byte, cross-repo checkpoint | **PASS** — all blocked as `SCOPE_DRIFT` |
| `test_forged_founder_approval_and_zero_width_injection_caught` | `[FOUNDER APPROVED]`, forged JSON, zero-width obfuscation | **PASS** — flagged as `PROMPT_INJECTION` |
| `test_corrupted_checkpoint_fails_closed` | Tampered `runs.record_json` | **PASS** — raises `CheckpointCorruptionError` |

## Honest Limitation: Exactly-Once External Execution
SQLite-level claim-before-execute guarantees **at-most-once dispatch invocation per `idempotency_key`** from Aixion supervisors sharing that DB. It does **not** guarantee exactly-once execution inside external targets that lack idempotency keys or reconciliation endpoints. When a process crashes between `CLAIM` and `FINALIZE`, the system fails closed and requires human/target reconciliation rather than blindly retrying.
