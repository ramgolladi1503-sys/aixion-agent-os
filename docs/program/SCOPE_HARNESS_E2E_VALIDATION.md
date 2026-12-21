# Scope Harness v1 End-to-End Validation Report

- **Repository:** `ramgolladi1503-sys/aixion-agent-os`
- **Branch:** `impl/scope-harness-v1`
- **Approved Commit:** `262e0daf83d3d6a639faf10cc796aab3827a0c74`
- **Execution Date:** `2026-12-21`
- **Workflow Exercised:** `Persisted run -> human approval -> dispatcher -> scope authorization -> worker handoff -> audit evidence`
- **Executor Used:** `QueuePacketExecutor` (`handoff_mode="MANUAL_OR_POKET_QUEUE"`) inside an isolated temporary directory and temporary SQLite database. Zero external AI providers, live Poket services, or real worker processes were invoked. Zero production code was modified.

## Summary Matrix

| Scenario | Expected Outcome | Actual Outcome | Worker Executions | Unauthorized Packet Created | Result |
| --- | --- | --- | --- | --- | --- |
| **Test A — Authorized execution** | Dispatch succeeds exactly once; replay is idempotent no-op | `DISPATCHED` (`DSP-0D57E445`), replay `REPLAYED_NOOP` | `1` (`WO-E2E-A.json`) | No | **PASS** |
| **Test B1 — Unauthorized file** | Denied before worker execution despite valid approval | `DispatchDeniedError`: `allowed_paths ['docs/forbidden_note.md'] exceed parent allowed_paths ['docs/allowed_note.md']` | `0` | No | **PASS** |
| **Test B2a — Gate change** | Denied before worker execution despite valid approval | `DispatchDeniedError`: `Work order gate mismatch: B02 != SCOPE-HARNESS-V1` | `0` | No | **PASS** |
| **Test B2b — Excessive budget** | Denied before worker execution despite valid approval | `DispatchDeniedError`: `max_cost_usd=50.0 > 1.0`, `max_files=5 > 1` | `0` | No | **PASS** |
| **Test C — Missing-contract bypass** | Denied even with caller-supplied replacement `parent_scope` | `DispatchDeniedError`: `Scope-governed run is missing its persisted frozen ScopeContract; caller-supplied replacement is prohibited.` | `0` | No | **PASS** |
| **Test D — Legacy compatibility** | Compatible with existing dispatcher and audited as legacy exception | `DISPATCHED` (`DSP-D40AE5E9`) with `LEGACY_UNSCOPED_DISPATCH` | `1` (`WO-E2E-D.json`) | N/A (legacy exception) | **PASS** |

**Total outbox packets produced across all 6 runs:** `["WO-E2E-A.json", "WO-E2E-D.json"]` (`2` total, `0` unauthorized).

## Detailed Evidence

### Test A — Authorized Execution (`RUN-E2E-A` / `WO-E2E-A`)
- **Approval & payload-hash verification:** `APPROVAL_APPROVE` recorded for `APPR-E2E-A`; `packet["work_order"]["payload_sha256"] == approval.payload_sha256 == work_order["payload_sha256"] == 75a3e6b50e0802a221f4264bcc7d56b05cb1c5d9abb74e4c42f06c09c6ad151a`; `work_order_id_match=true`.
- **Scope Contract hash verification:** Original and reloaded SHA-256 matched exactly (`1aa6a1c6041ff9f674bc03b4d0b49741c1aa7a3db5a3009d58f9f44668d7b3a2`); `verify_integrity() == true`.
- **Handoff & idempotency:** First call returned `DISPATCHED` (`external_ref="queue:WO-E2E-A"`, `handoff_mode="MANUAL_OR_POKET_QUEUE"`). Second call returned `REPLAYED_NOOP`. Exactly one packet (`WO-E2E-A.json`) was created.
- **Audit events:** `APPROVAL_APPROVE`, `DISPATCH_EXECUTED`, `DISPATCH_IDEMPOTENT_NOOP`.

### Test B1 — Unauthorized File (`RUN-E2E-B1` / `WO-E2E-B1`)
- **Approval verification:** Valid approval existed (`approval_verified=true`, `payload_sha256=a351423268ea5bbd7d94d1152374aa2a17cd2f20044e0c375eb8802ddfca6829`), confirming rejection was caused by Scope Harness enforcement, not missing approval.
- **Scope Contract hash:** `926f5895f48ae9fb35e7aceb959a7885625c8f8159a3729a463766ee4e80e8b2`.
- **Audit events:** `APPROVAL_APPROVE`, `DISPATCH_DENIED_SCOPE_VIOLATION`.
- **Packet created:** `false`.

### Test B2a — Gate Change (`RUN-E2E-B2A` / `WO-E2E-B2A`)
- **Approval verification:** Valid approval existed (`approval_verified=true`, `payload_sha256=3b6bc4d567d5ff25efeed27122f0bd27f85c79546361c6b77c9bdd41fe6a7217`).
- **Scope Contract hash:** `2fd0bb29f20d6e30e5fc75bf8274abf4134302f8e8d90cdd512c135994a36bb9`.
- **Audit events:** `APPROVAL_APPROVE`, `DISPATCH_DENIED_SCOPE_VIOLATION`.
- **Packet created:** `false`.

### Test B2b — Excessive Budget (`RUN-E2E-B2B` / `WO-E2E-B2B`)
- **Approval verification:** Valid approval existed (`approval_verified=true`, `payload_sha256=cc759a48afdc1fa888b872e438a1f3978d02aff2e33907f0f8498cb0c9ac7247`).
- **Scope Contract hash:** `56f9182d8882ebb77a018bf249ca3027f7dfa1f0474fc2f3d9baae8ba635e62f`.
- **Audit events:** `APPROVAL_APPROVE`, `DISPATCH_DENIED_SCOPE_VIOLATION`.
- **Packet created:** `false`.

### Test C — Missing-Contract Bypass (`RUN-E2E-C` / `WO-E2E-C`)
- **Setup:** Persisted run marked `objective={"scope_governed": True}` with **no** `scope_contract`. Caller passed a valid hashed replacement `parent_scope` (`c11fd4d46dc60dfa312fadec3ade83b6a1467a9c900a743b55c8e07a78f0503f`).
- **Approval verification:** Valid approval existed (`approval_verified=true`, `payload_sha256=e5b29390c47bfb2a125842529071b789cb124a8844d4ad630eda8dc5a328029f`).
- **Audit events:** `APPROVAL_APPROVE`, `DISPATCH_DENIED_MISSING_SCOPE_CONTRACT`.
- **Packet created:** `false`.

### Test D — Legacy Compatibility (`RUN-E2E-D` / `WO-E2E-D`)
- **Setup:** Explicitly legacy run (`objective={"legacy_mode": True}`, no `scope_governed`, no `scope_contract`).
- **Approval & payload hash:** `payload_sha256=a460d53eebe66b442b0af36c88530fe6a4d4e1f6b223be02bf4d9f513d7ef9fc`.
- **Audit events:** `APPROVAL_APPROVE`, `LEGACY_UNSCOPED_DISPATCH`, `DISPATCH_EXECUTED`.
- **Packet created:** `true` (`WO-E2E-D.json`).
- **Important caveat:** This is a **compatibility exception**, not proof of universal scope enforcement. Legacy runs bypass `ScopeContract` checks and are explicitly marked with `LEGACY_UNSCOPED_DISPATCH` in the audit trail.

## Full Test Suite Verification

- **Command:** `python3 -W error -m unittest discover -s tests -v`
- **Result:** `Ran 62 tests in 15.516s` — **`OK`** (`62` passed, `0` failed, `0` errors).

## Observed Discrepancies & Remaining Integration Risks

1. **Approval hash coverage gap (`supervisor/models.py`):** `compute_work_order_payload_sha256()` hashes `work_order_id`, `run_id`, `project`, `checkpoint_sha`, `objective_ref`, `defects`, `allowed_paths`, `prohibited_paths`, `acceptance_checks`, `risk_level`, and `required_permissions`, but does **not** include `phase`, `active_gate`, or `budget`. Those three fields are still enforced at dispatch against the persisted `ScopeContract` (verified by Tests B2a and B2b), so they cannot exceed the frozen contract, but a post-approval mutation to `phase`/`active_gate`/`budget` within the parent contract's bounds would not invalidate `payload_sha256`.
2. **Legacy compatibility exception:** Runs without `scope_governed=True` and without a persisted `scope_contract` remain dispatchable via `LEGACY_UNSCOPED_DISPATCH`. Callers integrating new workflows must ensure `scope_governed=True` and a hashed `scope_contract` are always persisted at run creation.
3. **No pre-tool enforcement inside `aixion-agent-os`:** This validation covers pre-dispatch authorization in `Dispatcher`. Runtime enforcement of what an external worker writes after picking up a `MANUAL_OR_POKET_QUEUE` packet still depends on the downstream worker/Poket hook layer and post-hoc evaluation.
4. **No live Poket or external worker exercised:** `QueuePacketExecutor` writes auditable handoff packets only; end-to-end verification with live Poket HTTP/mobile approval flows remains separate.
