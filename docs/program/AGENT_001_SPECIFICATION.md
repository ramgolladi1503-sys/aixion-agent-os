# AIX-SUPERVISOR-001 — Operational Specification

**Status:** Wave 1 Implementation (`feature/operational-supervisor-v1`)  
**Repository:** `aixion-agent-os`  
**Package:** `supervisor/` · CLI: `bin/aixion-supervisor` (also routed via `bin/aixion supervisor`)

---

## 1. Mission

Automate the supported portion of Ram's manual supervision loop:
1. Retrieve authoritative project objective & acceptance criteria.
2. Inspect actual Git checkpoint, commits, diff scope, and artifacts.
3. Run bounded deterministic checks and verify documented claims against observed state.
4. Independently evaluate completeness, scope drift, false completion claims, regressions, and missing evidence using project-specific profiles.
5. Produce a bounded, Poket-compatible `CorrectiveWorkOrder` (never mutating code without authorization).
6. Pause at `AWAIT_APPROVAL` for founder decision bound to `(run_id, work_order_id, payload_sha256)`.
7. Dispatch through an idempotent executor (never repeating a completed external action after restart).
8. Independently re-verify the resulting checkpoint before marking `COMPLETE`.

---

## 2. Reused `aixion-agent-os` Components

- `orchestration/engine.py` (`AgileWorkflowEngine`): optional linked governance task record with atomic save & evidence contract.
- `adapters/control_tower_bridge.py` (`ControlTowerBridge`): structured JSONL telemetry emission on transitions and work-order events.
- `routing/router.py` (`AgentRouter`): specialist role suggestions from `catalog/manifest.json` (283 agents) — flagged in audit as needing routing-score improvement in future iteration.
- `governance/*.yaml`: organization policy, risk tiers, approval rules, and evidence contract.

---

## 3. State Machine

```text
DISCOVER -> LOAD_OBJECTIVE -> INSPECT -> EVALUATE
EVALUATE -> COMPLETE (when zero blocking defects & all required evidence verified)
EVALUATE -> PLAN_CORRECTION (when defects or gaps found)
PLAN_CORRECTION -> AWAIT_APPROVAL
AWAIT_APPROVAL -> DISPATCH (only with valid bound ApprovalDecision=approve)
AWAIT_APPROVAL -> CANCELLED (when denied/cancelled)
AWAIT_APPROVAL -> NEEDS_HUMAN_DECISION (when ambiguous/expired)
DISPATCH -> VERIFY
VERIFY -> COMPLETE (when re-verification passes)
VERIFY -> PLAN_CORRECTION (when defects remain, within retry budget)
ANY -> RETRY -> previous state (bounded by max_retries)
ANY -> BLOCKED | FAILED | CANCELLED | BUDGET_EXHAUSTED | NEEDS_HUMAN_DECISION
```

**Distinction invariants:**
- `TaskOutcomeStatus.PROPOSED` ≠ `DISPATCHED` ≠ `COMPLETED` ≠ `INDEPENDENTLY_VERIFIED`.
- An agent's own completion report never transitions a run to `COMPLETE`.

---

## 4. Separation of Concerns (Model-Agnostic Identity)

| Layer | Implementation |
|---|---|
| Agent identity & lifecycle | `supervisor/runtime.py`, `supervisor/models.py` |
| Reusable skills (progressive loading) | `skills/supervisor/INDEX.md` + 10 `SKILL.md` files |
| Project evaluation profiles | `supervisor/profiles/{client_websites,loreverse,mahabharatam,sentinel,poket}.json` |
| Durable runtime state & checkpoints | `supervisor/store.py` (SQLite `WAL`, `foreign_keys=ON`, SHA-256 checksummed checkpoints, atomic JSON mirror) |
| Tool permissions & prompt-injection defense | `supervisor/security.py` (`PolicyGuard`, `scan_untrusted_text`) |
| Model adapter (swappable) | `supervisor/model_adapter.py` (`DeterministicRuleAdapter` default; `LocalCLIModelAdapter` optional; `FaultInjectingAdapter` for tests) |
| Evaluation & defect taxonomy | `supervisor/evaluator.py` |
| Idempotent dispatch | `supervisor/dispatcher.py` (UNIQUE `idempotency_key` in SQLite `dispatched_actions`) |

> Provider portability is **not** claimed until cross-adapter evaluation tests pass against real secondary providers.

---

## 5. Durability, Recovery & Security

- Every state transition writes a checksummed checkpoint row (`payload_sha256`) inside a SQLite transaction plus an atomic JSON snapshot (`temp` + `fsync` + `os.replace`).
- Loading a checkpoint whose recomputed SHA-256 does not match raises `CheckpointCorruptionError` and fails closed into `BLOCKED`.
- Every dispatch checks `dispatched_actions` for `idempotency_key = sha256(run_id:work_order_id:action_type:payload_sha256)` BEFORE calling the executor; on resume after a crash, previously recorded dispatches return the stored `DispatchReceipt` without re-executing.
- All untrusted repository text, journals, and historical transcripts are scanned by `scan_untrusted_text()`; detected override attempts generate `PROMPT_INJECTION` findings and never grant permissions or skip gates.
- All Section 22 prohibited actions are deterministically rejected by `PolicyGuard.authorize()`.

---

## 6. Future Workforce Foundation (Not Yet Implemented)

The runtime separates identity, profile, skill catalog, store, and adapter so future agents (`Agent 002 Sales`, `Agent 003 Market Intel`, `Agent 004 LinkedIn`, `Agent 005 Career Ops`, `Shared Resource Controller`) can reuse `supervisor/` after Agent 001 is accepted — without speculative implementation today.
