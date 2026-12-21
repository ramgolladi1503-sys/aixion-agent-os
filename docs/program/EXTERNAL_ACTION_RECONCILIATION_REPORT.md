# Wave 6 — External Action Reconciliation Report

- **Module:** [supervisor/reconciliation.py](file:///Users/madhuram/AixionLab/aixion-agent-os/supervisor/reconciliation.py)
- **Tests:** [tests/test_wave6_reconciliation_and_evidence.py](file:///Users/madhuram/AixionLab/aixion-agent-os/tests/test_wave6_reconciliation_and_evidence.py) (`4/4` reconciliation tests passing under `-W error`)
- **Governance:** Non-idempotent actions are **never** replayed automatically after uncertain execution.

## Six-State Reconciliation Protocol

| State | Meaning | `auto_replay_allowed` |
| --- | --- | --- |
| `NOT_STARTED` | No claim row in `dispatched_actions` | `True` (safe to claim) |
| `CLAIMED` | Active `DISPATCHING` lease held by live PID | `False` |
| `EXECUTION_UNCERTAIN` | Dead PID or unconfirmed outcome on non-idempotent action | `False` |
| `CONFIRMED_COMPLETED` | Durable receipt **or** read-only probe with `external_ref` + `evidence_sha256` | `False` |
| `CONFIRMED_FAILED` | Read-only probe confirmed failure | `False` if `non_idempotent`, else `True` |
| `MANUAL_REVIEW_REQUIRED` | Missing durable evidence hash / inconsistent row / probe claimed completion without proof | `False` |

## Crash Scenarios Verified
1. **No claim (`NOT_STARTED`):** returns `auto_replay_allowed=True`.
2. **Dead owner after claim (`EXECUTION_UNCERTAIN`):** refuses replay (`auto_replay_allowed=False`) and records audit event.
3. **Probe claims completion without `evidence_sha256`:** escalates to `MANUAL_REVIEW_REQUIRED` (does not finalize).
4. **Probe confirms completion with `external_ref` + `evidence_sha256`:** atomically finalizes DB row to `DISPATCHED` and returns `CONFIRMED_COMPLETED`.
5. **Probe confirms failure on non-idempotent action:** returns `CONFIRMED_FAILED` with `auto_replay_allowed=False`.
