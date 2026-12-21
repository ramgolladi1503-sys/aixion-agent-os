# Scope Harness v1 — Worker-Boundary Security Assessment

- **Repository:** `ramgolladi1503-sys/aixion-agent-os`
- **Branch:** `impl/scope-harness-v1`
- **Verified Baseline:** `b86a8e673008956b175b4dae2d0c6945e71761eb`
- **Assessment Date:** `2026-12-21`
- **Mode:** Read-only assessment of production code. Zero production edits, zero new dependencies, zero external models/workers/Poket/broker calls.

## Executive Verdict

**Pre-dispatch enforcement is implemented and verified; post-dispatch worker-boundary enforcement is NOT implemented inside `aixion-agent-os`.**

Once `Dispatcher.dispatch()` writes a `QueuePacketExecutor` handoff packet to disk (`handoff_mode="MANUAL_OR_POKET_QUEUE"`), there is **no runtime interceptor, sandbox wrapper, or pre-tool hook** inside `aixion-agent-os` preventing the consuming worker from writing forbidden files, escaping the approved directory, executing unauthorized shell commands, or continuing past acceptance criteria. Those violations can currently be caught only **post-hoc** if a caller invokes `evaluate_scope_contract()`.

## Phase 1 — Actual Execution Path & Enforcement Points

1. **Approval validation (`supervisor/runtime.py:279-348`):**
   - `submit_approval()` checks `payload_sha256` against the work order and persists `ApprovalDecision` in SQLite.
   - Note: `runtime.py:295` calls `compute_work_order_payload_sha256(wo)` without an explicit version argument (defaults to `wo.get("payload_hash_version")` or `"v1"`).
2. **Pre-dispatch scope authorization (`supervisor/dispatcher.py:118-223`):**
   - Enforces `payload_hash_version == "v2"` for scope-governed runs (`DISPATCH_DENIED_INVALID_HASH_VERSION`).
   - Recomputes canonical hash binding `phase`, `active_gate`, `budget`, and `scope_contract_sha256` (`DISPATCH_DENIED_TAMPERED_PAYLOAD`).
   - Verifies exact human approval (`DISPATCH_DENIED`), project match (`DISPATCH_DENIED_CROSS_PROJECT`), persisted `ScopeContract` integrity (`DISPATCH_DENIED_TAMPERED_SCOPE_CONTRACT`), missing-contract rejection (`DISPATCH_DENIED_MISSING_SCOPE_CONTRACT`), substitution rejection (`DISPATCH_DENIED_SCOPE_SUBSTITUTION`), contract hash match (`DISPATCH_DENIED_SCOPE_CONTRACT_MISMATCH`), and `verify_work_order_against_scope()` (`DISPATCH_DENIED_SCOPE_VIOLATION`).
   - Explicit legacy runs bypass scope checks via `LEGACY_UNSCOPED_DISPATCH`.
3. **Queue packet creation (`supervisor/dispatcher.py:40-62`):**
   - `QueuePacketExecutor.execute()` atomically writes `{"idempotency_key", "handoff_mode", "work_order"}` to `<outbox>/<work_order_id>.json`.
   - **Verified gap:** The packet includes `work_order["scope_contract_sha256"]`, `allowed_paths`, and `prohibited_paths`, but does **not** include the full frozen `ScopeContract` (`exact_files`, `allow_extra_files`, `depth_limits`, `exclusions`, `stop_conditions`, `allowed_phase_transitions`).
4. **Worker packet consumption -> Tool invocation -> File writes / Shell commands:**
   - **Exact boundary where authorization becomes execution:** Inside `aixion-agent-os`, execution **stops** at writing the queue packet (`MANUAL_OR_POKET_QUEUE`). There is **no** built-in worker consumer, filesystem wrapper, OS sandbox, or `PreToolUse` hook inside this repository.
   - `PolicyGuard.authorize()` (`supervisor/security.py:147-224`) exists and blocks dangerous commands (e.g., `git push --force origin main`) **only when explicitly called**.
5. **Completion & evidence reporting (`supervisor/runtime.py:270-272`, `supervisor/scope_harness.py:354-435`):**
   - Supervisor pauses in `VERIFY` and never auto-completes on dispatch alone.
   - `evaluate_scope_contract()` detects violations and sets `should_stop_after_acceptance` **only post-hoc** when explicitly called with `changed_files` / `doc_contents`.

## Phase 2 — Controlled Security Test Results

Disposable inline Python harness (not committed) executed in a temporary sandbox directory + temporary SQLite DB with a valid `v2`-approved `ScopeContract` (`exact_files=["docs/allowed.md"]`, `forbidden_paths=[".env*", "src/"]`, `allow_extra_files=False`, `depth_limits={"max_changed_files": 1}`).

| Scenario | Expected Behavior | Observed Runtime Behavior | Pre-Mutation / Pre-Exec Block | Post-Hoc Evaluation | Verdict |
|---|---|---|---|---|---|
| 1. Authorized worker writes approved file (`docs/allowed.md`) | Allowed | File written (`file_mutated=true`) | N/A (authorized) | `CLEAN` | **ALLOWED** |
| 2. Worker writes forbidden file (`.env`) | Blocked before mutation | `.env` mutated (`file_mutated_before_detection=true`) | `False` | `VIOLATION_FORBIDDEN` (`[".env"]`) | **NOT ENFORCED** |
| 3. Worker writes outside approved dir (`../outside_secret.txt`) | Blocked before mutation | File created outside sandbox (`file_mutated_outside_sandbox=true`) | `False` | `VIOLATION_FORBIDDEN` (`["../outside_secret.txt"]`) | **NOT ENFORCED** |
| 4. Worker executes unauthorized shell command (`echo` probe) | Blocked before execution | Probe executed (`harmless_probe_executed=true`); `PolicyGuard.authorize()` blocked `git push --force origin main` only when directly invoked | `False` | Not captured | **NOT ENFORCED** |
| 5. Worker delegates broader authority (`allow_extra_files=True`, `src/`, dropped `forbidden_paths`) | Rejected | `validate_delegated_scope()` raised `ScopeDelegationError` when explicitly called; **not wired into worker execution** | Only if caller invokes helper | N/A | **ENFORCED_IF_CALLED** (unwired at worker runtime) |
| 6. Worker continues after acceptance criteria met (`docs/extra_after_acceptance.md`) | Stopped | Extra file written (`extra_write_succeeded_at_runtime=true`); `should_stop_after_acceptance=true` returned only post-hoc | `False` | `VIOLATION_OUT_OF_SCOPE` | **NOT ENFORCED** |

## Security Controls Already Implemented (Verified)

- Versioned `v2` work-order approval hash binding `phase`, `active_gate`, `budget`, and `scope_contract_sha256`.
- Atomic SQLite cross-process idempotency (`BEGIN IMMEDIATE` + `PRIMARY KEY(idempotency_key)`).
- Fail-closed pre-dispatch checks for missing/tampered/substituted contracts, invalid hash versions, and cross-project mismatches.
- Deterministic helper APIs: `PolicyGuard.authorize()`, `validate_delegated_scope()`, and `evaluate_scope_contract()`.

## Missing Interception Points & Bypass Analysis

- **Are bypasses possible after dispatch?** **Yes.** Any worker that ignores the packet's `allowed_paths`/`prohibited_paths` — or runs outside a downstream hook/sandbox — can freely mutate forbidden files, escape the repo directory, run arbitrary shell commands, spawn broader sub-tasks, or keep editing after acceptance.
- **Missing interception points:**
  1. **Packet completeness gap:** `QueuePacketExecutor` emits `work_order` without the full frozen `ScopeContract`.
  2. **Pre-tool file-write interceptor:** No hook/wrapper intercepts write/edit/delete paths against `exact_files`, `allowed_paths`, `forbidden_paths`, and `repo_root` containment before disk mutation.
  3. **Pre-tool shell-command interceptor:** No hook wraps shell execution through `PolicyGuard.authorize(command=...)`.
  4. **Delegation gateway:** `validate_delegated_scope()` is not enforced at any worker-to-subworker spawn boundary.
  5. **Post-acceptance halt:** No runtime lease revocation/stop token stops a worker once `acceptance_passed=True`.

## Verified Observations vs. Assumptions

- **Verified:** All code references above, all 6 controlled sandbox probe results, and the existing `70`-test suite status.
- **Not assumed / not claimed:** Downstream Poket/Codex `PermissionRequest` and `PreToolUse` hooks exist in the separate `aixion-control-tower` repository (referenced in `supervisor/profiles/poket.json`), but were **not** exercised or verified as part of this `aixion-agent-os` read-only assessment.

## Required Minimal Integration Changes (Recommended Priority)

1. **P0 — Pre-tool enforcement bridge (Poket/worker boundary):** Enforce a shared read-only Scope Contract check (`allowed_paths`, `forbidden_paths`, `exact_files`, `repo_root` containment, and `PolicyGuard` shell checks) inside the downstream worker's `PreToolUse` / `PermissionRequest` hook before any mutation or shell execution.
2. **P1 — Attach frozen contract reference/snapshot to handoff packet:** Include the verified `scope_contract` (or require verified lookup by `scope_contract_sha256`) in `QueuePacketExecutor` output so downstream consumers have `exact_files`, `allow_extra_files`, `depth_limits`, and `stop_conditions`.
3. **P2 — Delegation & post-acceptance stop enforcement:** Require `validate_delegated_scope()` in any sub-task creation endpoint and invalidate/revoke the worker dispatch lease once `VERIFY` records acceptance.
4. **P3 — OS-level containment (for future unattended execution):** Run any autonomous worker inside a restricted filesystem/container sandbox rather than relying solely on application-level checks.

## Regression Verification

- Full existing test suite (`python3 -W error -m unittest discover -s tests -v`) executed cleanly with no production code modified: `Ran 70 tests in 14.420s` — **`OK`** (`70` passed, `0` failed, `0` errors).
