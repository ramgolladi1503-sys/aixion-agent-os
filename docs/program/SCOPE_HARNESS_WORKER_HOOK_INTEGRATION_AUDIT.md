# Scope Harness Worker Hook Integration Audit

- **Mode:** DESIGN-ONLY / READ-ONLY (zero production code changes, zero new dependencies, zero external provider execution)
- **Primary repository inspected:** `aixion-control-tower` (`/Users/madhuram/Documents/ACT`, branch `b01/codex-hook-backend` @ `2851afe40212f360e8bc8c105e19732b9cdf6797`)
- **Reference repository:** `aixion-agent-os` (`/Users/madhuram/AixionLab/aixion-agent-os`, branch `impl/scope-harness-v1` @ `054edab0abe678c6e8301e65138e83b6799be578`)
- **Audit date:** `2026-12-21`

## 1. Verified Implementation Inventory (`aixion-control-tower`)

| Mechanism | File / Line | Actual Trigger & Input Schema | Authorization Capability | Failure Behavior |
|---|---|---|---|---|
| **Codex `PermissionRequest` hook** | `integrations/codex/aixion_permission_request_hook.py` (1218 lines); `integrations/codex/hooks.example.json` | Launched as standalone CLI by Codex (`hook_event_name == "PermissionRequest"`, `MAX_INPUT_BYTES=128 KiB`). Validates config, token, strict JSON (rejects NaN/Inf/duplicate keys), sensitive options/values (`curl -u`, `mysql -p`, `sshpass -p`, tokens). | **Genuine pre-execution blocking hook** (`hookSpecificOutput.hookEventName="PermissionRequest"`, `decision.behavior="allow"\|"deny"`). Polls `/agents/approvals/{id}/decision`, enforces v1->v2 hash integrity, renews invocation lease every 15s, atomically calls `POST .../consume` once before emitting `allow`. | **Fail-closed (`deny`)** on invalid JSON, oversized input, timeout, ambiguous consume, lease loss, hash mismatch, or unrecognized state. |
| **Antigravity `PreToolUse` hook** | `integrations/antigravity/aixion_pre_tool_hook.py` (1315 lines); `integrations/antigravity/hooks.example.json` | Launched by Antigravity matching `ask_permission`, `define_subagent`, `invoke_subagent`, `manage_subagents`, `manage_task`, `multi_replace_file_content`, `replace_file_content`, `run_command`, `schedule`, `send_message`, `write_file`, `write_to_file`. | **Genuine pre-execution blocking hook** (`{"decision": "auto_approve"\|"deny", "reason": "..."}`). Enforces `SENSITIVE_PATH_COMPONENT` checks, invocation heartbeat leases, atomic `POST .../consume`, and payload hash verification. | **Fail-closed (`deny`)** on malformed input, missing/expired lease, rate limit exhaustion, ambiguous consume, or server error. |
| **Backend Approval Integrity** | `backend/app/approval_integrity.py` (101 lines) | Internal library (`compute_approval_payload_hash`, `compute_approval_review_fingerprint`). | v2 payload hash binds `workspace_id` and `risk`; `review-v1` fingerprint binds `status`, `expires_at`, `files`, `test_plan`, `rollback_plan`, and source identity. | Raises `ValueError` on unsupported hash version. |
| **Backend `validate_scope_contract`** | `backend/app/agent_run_verifier.py:139-198` (called in `agent_run_supervisor.py:1172, 3230`) | Internal verifier during Control Tower `AgentRun` pipeline. | Checks `approval.status == APPROVED`, workspace/project/task link, payload hash, `owner/name` repo, non-`main`/`master` branch, non-empty `files` and `test_plan`. **Does NOT check Agent OS `ScopeContract` (`exact_files`, `forbidden_paths`, `depth_limits`, `phase`, `active_gate`, `budget`, `stop_conditions`).** | Returns failed `AgentRunStepExecutionResult`. |
| **Task Cancellation** | `backend/app/agent_task_cancel.py` (190 lines) | Operator API helper (`cancel_summary`, `prepare_linked_approval_cancellation`, `append_cancel_requested_event`). | Cancels pending approval and clears `worker_lease_*` fields **only if no active worker lease blocks `cancel_summary()`**; records `worker_cleanup_performed: false`. | Refuses cancel when a worker lease is recorded or task is `READY_FOR_PR`/terminal. |
| **Worker Packet Consumption (Agent OS -> Poket)** | **NONE FOUND** in `aixion-control-tower` | `aixion-agent-os` `QueuePacketExecutor` writes `{"idempotency_key", "handoff_mode", "work_order"}` to local outbox. No consumer in ACT reads those packets or passes `ScopeContract` to hooks. | **MISSING** | N/A |

## 2. Actual Execution-Path & Authority Chain

```mermaid
flowchart LR
    A["Founder Approval<br/>(Agent OS SQLite)"] --> B["Frozen ScopeContract<br/>(SHA-256)"]
    B --> C["Supervisor Dispatcher<br/>(v2 hash + scope checks)"]
    C --> D["QueuePacketExecutor<br/>(outbox/*.json — NO full contract)"]
    D -. "GAP: No automated bridge<br/>or contract lookup" .-> E["Poket / Codex / Antigravity Worker"]
    E --> F["PreToolUse / PermissionRequest Hook<br/>(real blocking hook, phone approval only)"]
    F --> G["Filesystem / Shell Operation"]
```

- **Verified fact:** Both Codex `PermissionRequest` and Antigravity `PreToolUse` are **genuine pre-execution blocking hooks**, not advisory notifications.
- **Verified gap:** Neither hook receives, authenticates, or checks an Agent OS `ScopeContract`. Both validate human phone approvals (`POST /agents/approvals` -> `POST .../consume`) rather than deterministic Scope Contract path/shell/phase/budget/stop bounds.
- **Where identity/authority can be lost or bypassed:**
  1. Between `QueuePacketExecutor` (`work_order` only, no full `ScopeContract`) and the worker process.
  2. Inside the hooks when a tool action is approved on the phone without deterministic checking against `exact_files`, `forbidden_paths`, `allowed_paths`, or `repo_root` containment.
  3. On shell commands (`run_command`), where an authorized command could indirectly mutate forbidden files (e.g., `python3 -c`, `sed -i`, redirection) outside path-only hook inspection.
  4. On delegation (`define_subagent`, `invoke_subagent`), where no `validate_delegated_scope()` call verifies child attenuation.
  5. After acceptance, where clearing `worker_lease_*` in `agent_task_cancel.py` sets `worker_cleanup_performed: false` and does not actively halt an already-running worker.

## 3. Minimal Integration Contract (Proposed — Design Only)

Do **not** build a new worker runtime or orchestration framework. Reuse existing hooks and `supervisor/scope_harness.py` rules:

1. **Handoff packet extension (Agent OS, P1):** Include the verified frozen `scope_contract` snapshot (or authenticated read-only lookup URI + `scope_contract_sha256`) alongside `work_order` in `QueuePacketExecutor`.
2. **Read-only local policy check inside existing hooks (Poket, P0):**
   - Inputs: `{task_id, scope_contract_sha256, tool_name, target_paths[], command[], phase, active_gate}`
   - Behavior: Verify `contract.verify_integrity()` against `scope_contract_sha256` before forwarding to phone approval or returning `allow`/`auto_approve`.
   - Enforce deterministically: `forbidden_paths` beats `allowed_paths`, `exact_files` when `allow_extra_files=False`, `repo_root` symlink/traversal containment (`normalize_scope_path`), and `PolicyGuard` shell deny-list.
   - Deny delegation tool calls (`invoke_subagent`/`define_subagent`) unless child bounds are validated via `validate_delegated_scope()`.
   - Deny further mutating calls once task status is terminal (`DONE`, `CANCELLED`, `READY_FOR_PR`) or acceptance-complete.
3. **Failure behavior (fail-closed):** If contract lookup fails, hash mismatches, task is cancelled/completed, or Supervisor/Control Tower is unreachable, return `deny` — never fall back to `allow`.
4. **Tamper-evident audit:** Reuse existing content-free stderr JSON diagnostics (`_emit_diagnostic`) and Control Tower `AuditEvent` records, recording `{event, correlation_id, scope_contract_sha256, decision, violation_code}`.

## 4. Adversarial Design Review (10 Scenarios)

| # | Scenario | Existing Architecture Can Prevent? | Additional Containment Needed |
|---|---|---|---|
| 1 | Authorized file edit | **Yes** (phone approval + hash binding) | Add local `ScopeContract` check for fast deterministic pre-check |
| 2 | Forbidden file edit | **Partial** (`SENSITIVE_PATH_COMPONENT` in Antigravity hook; manual phone review in Codex hook) | Deterministic `forbidden_paths` check inside both hooks (P0) |
| 3 | Path traversal & symlink escape | **No** (hooks do not resolve `repo_root` containment against frozen contract) | `normalize_scope_path(..., repo_root=...)` check before mutation (P0) |
| 4 | Unauthorized shell command | **Partial** (credential options blocked; otherwise relies on human phone decision) | Wire `PolicyGuard.authorize(command=...)` into hook pre-check (P0) |
| 5 | Shell command indirectly modifying forbidden files | **No** (static string inspection cannot prove arbitrary script side effects) | OS/container filesystem sandbox with read-only mounts (P3) |
| 6 | Subagent scope escalation | **No** (`invoke_subagent` gated by phone approval, not `validate_delegated_scope()`) | Enforce delegation attenuation check before allowing subagent launch (P2) |
| 7 | Contract substitution | **Partial** (Agent OS dispatcher blocks at dispatch; hooks don't know `scope_contract_sha256`) | Pin `scope_contract_sha256` from trusted backend/run state, verify SHA-256 in hook (P0/P1) |
| 8 | Agent continuing after acceptance | **No** (`agent_task_cancel.py` does not actively stop running worker) | Reject mutating tool calls in hook when task state is terminal/accepted (P2) |
| 9 | Hook unavailable or bypassed | **No** (a worker invoked outside the hook configuration bypasses it completely) | Managed host config enforcement + OS sandbox for unattended runs (P3) |
| 10 | Legacy unscoped worker packet | **Yes (audited)** (`LEGACY_UNSCOPED_DISPATCH` in Agent OS) | Require explicit opt-in flag in hook; reject missing contract for governed tasks |

## 5. Security Gaps Ranked P0–P3

- **P0:** Pre-tool deterministic `ScopeContract` enforcement (paths, traversal/symlink, `PolicyGuard` shell deny-list) inside Codex `PermissionRequest` and Antigravity `PreToolUse` hooks.
- **P1:** Include full verified `scope_contract` snapshot (or authenticated lookup) in `QueuePacketExecutor` handoff packets and pin `scope_contract_sha256` in Control Tower task state.
- **P2:** Enforce `validate_delegated_scope()` on subagent tool calls and reject mutating hook requests after task acceptance/cancellation.
- **P3:** OS/container filesystem containment for indirect shell mutations and protection against out-of-hook execution (required before any unattended operation).

## 6. Proposed Bounded Implementation Files (Future — Not Authorized Yet)

- `aixion-agent-os/supervisor/dispatcher.py` — attach frozen `scope_contract` snapshot to `QueuePacketExecutor` payload (optional/additive field, preserve `v2` hash).
- `aixion-control-tower/integrations/codex/aixion_permission_request_hook.py` — invoke optional pinned read-only scope check before `allow`.
- `aixion-control-tower/integrations/antigravity/aixion_pre_tool_hook.py` — invoke optional pinned read-only scope check before `auto_approve`.
- Shared tests in each repo covering all 10 adversarial scenarios.

## 7. Acceptance Tests (for Future Implementation)

1. Valid `v2` contract + authorized edit -> hook allows after normal approval.
2. Forbidden path edit -> hook returns `deny` without creating phone approval noise.
3. Traversal/symlink escape -> hook returns `deny`.
4. Dangerous shell command (`git push --force`, `rm -rf`) -> hook returns `deny`.
5. Mismatched `scope_contract_sha256` or unreachable lookup -> hook returns `deny`.
6. Broadened subagent delegation -> hook returns `deny`.
7. Tool call after task `DONE`/`CANCELLED` -> hook returns `deny`.
8. Legacy unscoped packet -> explicitly logged exception, never silently treated as governed.

## 8. Explicit Non-Goals

- No new orchestration framework or worker runtime.
- No replacement for existing phone approval or `approval_integrity.py`.
- No live execution, auto-approval, or unattended mode enablement.
- No claims that application-level hooks defeat arbitrary shell side effects or out-of-hook execution (requires P3 OS containment).

## 9. Verified Facts vs. Assumptions

- **Verified:** All file paths, line numbers, hook triggers, return schemas, `validate_scope_contract()` gap, `agent_task_cancel.py` behavior, and absence of a `QueuePacketExecutor` consumer in `aixion-control-tower`.
- **Assumptions / out of scope:** Host CLI invocation reliability (Codex CLI / Antigravity host honoring hook config on every tool call) was **not** live-tested in this read-only audit; the separate `fix/b02-android-approval-contract` branch in ACT was not checked out (audit inspected `b01/codex-hook-backend` @ `2851afe4`).
