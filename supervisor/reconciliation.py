"""Safe external action reconciliation protocol for interrupted dispatches (Wave 6 Track A).

Classifies every dispatch into one of six durable states:
- NOT_STARTED
- CLAIMED
- EXECUTION_UNCERTAIN
- CONFIRMED_COMPLETED
- CONFIRMED_FAILED
- MANUAL_REVIEW_REQUIRED

Never replays non-idempotent external actions automatically when execution is uncertain.
"""

from __future__ import annotations

import json
import os
from dataclasses import asdict, dataclass, field
from enum import Enum
from typing import Any, Protocol

from .models import DispatchReceipt, utc_now_iso
from .store import SupervisorStore


class ReconciliationState(str, Enum):
    NOT_STARTED = "NOT_STARTED"
    CLAIMED = "CLAIMED"
    EXECUTION_UNCERTAIN = "EXECUTION_UNCERTAIN"
    CONFIRMED_COMPLETED = "CONFIRMED_COMPLETED"
    CONFIRMED_FAILED = "CONFIRMED_FAILED"
    MANUAL_REVIEW_REQUIRED = "MANUAL_REVIEW_REQUIRED"


@dataclass
class ProbeOutcome:
    """Read-only observation from an external target or artifact store."""

    confirmed: bool
    failed: bool = False
    external_ref: str = ""
    evidence_sha256: str = ""
    detail: str = ""


class ExternalTargetProbe(Protocol):
    """Strictly read-only probe checking whether an external action actually completed."""

    def probe(self, idempotency_key: str, run_id: str, work_order_id: str) -> ProbeOutcome:
        ...


@dataclass
class ReconciliationResult:
    idempotency_key: str
    run_id: str
    work_order_id: str
    state: ReconciliationState
    auto_replay_allowed: bool
    reason: str
    evidence_sha256: str = ""
    external_ref: str = ""
    reconciled_at: str = field(default_factory=utc_now_iso)

    def to_dict(self) -> dict[str, Any]:
        d = asdict(self)
        d["state"] = self.state.value
        return d


def _pid_is_alive(pid: int | None) -> bool:
    if not pid or pid <= 0:
        return False
    try:
        os.kill(pid, 0)
        return True
    except ProcessLookupError:
        return False
    except PermissionError:
        return True


def reconcile_dispatch(
    store: SupervisorStore,
    idempotency_key: str,
    *,
    run_id: str,
    work_order_id: str,
    non_idempotent: bool = True,
    probe: ExternalTargetProbe | None = None,
    stale_owner_dead_override: bool | None = None,
) -> ReconciliationResult:
    """Classify and safely reconcile an interrupted or uncertain dispatch.

    Requires durable evidence (non-empty `evidence_sha256`) before confirming completion.
    Never automatically replays a non-idempotent action after uncertain execution.
    """
    with store._connect(write_lock=False) as conn:
        row = conn.execute(
            "SELECT status, owner_pid, lease_id, receipt_json FROM dispatched_actions WHERE idempotency_key = ?",
            (idempotency_key,),
        ).fetchone()

    if row is None:
        result = ReconciliationResult(
            idempotency_key=idempotency_key,
            run_id=run_id,
            work_order_id=work_order_id,
            state=ReconciliationState.NOT_STARTED,
            auto_replay_allowed=True,
            reason="No dispatch claim recorded in durable store; safe to claim and start.",
        )
        store.record_audit(run_id, "RECONCILE_NOT_STARTED", "reconciler", result.to_dict())
        return result

    db_status = row["status"]
    owner_pid = row["owner_pid"]
    lease_id = row["lease_id"]
    receipt_data = json.loads(row["receipt_json"])

    if db_status == "DISPATCHED":
        ext_ref = receipt_data.get("external_ref", "")
        evidence_sha = receipt_data.get("payload_sha256", "")
        if not ext_ref or not evidence_sha:
            result = ReconciliationResult(
                idempotency_key=idempotency_key,
                run_id=run_id,
                work_order_id=work_order_id,
                state=ReconciliationState.MANUAL_REVIEW_REQUIRED,
                auto_replay_allowed=False,
                reason="Row marked DISPATCHED but lacks durable external_ref or evidence hash.",
            )
        else:
            result = ReconciliationResult(
                idempotency_key=idempotency_key,
                run_id=run_id,
                work_order_id=work_order_id,
                state=ReconciliationState.CONFIRMED_COMPLETED,
                auto_replay_allowed=False,
                reason="Durable completed dispatch receipt verified in SQLite.",
                evidence_sha256=evidence_sha,
                external_ref=ext_ref,
            )
        store.record_audit(run_id, f"RECONCILE_{result.state.value}", "reconciler", result.to_dict())
        return result

    # Row is DISPATCHING (claimed before execution finished).
    owner_alive = (not stale_owner_dead_override) if stale_owner_dead_override is not None else _pid_is_alive(owner_pid)
    if owner_alive and probe is None:
        result = ReconciliationResult(
            idempotency_key=idempotency_key,
            run_id=run_id,
            work_order_id=work_order_id,
            state=ReconciliationState.CLAIMED,
            auto_replay_allowed=False,
            reason=f"Active claim held by live process pid={owner_pid}; waiting without replay.",
        )
        store.record_audit(run_id, "RECONCILE_CLAIMED", "reconciler", result.to_dict())
        return result

    if probe is not None:
        outcome = probe.probe(idempotency_key, run_id, work_order_id)
        if outcome.confirmed and outcome.evidence_sha256 and outcome.external_ref:
            final_receipt = DispatchReceipt(
                dispatch_id=receipt_data["dispatch_id"],
                idempotency_key=idempotency_key,
                run_id=run_id,
                work_order_id=work_order_id,
                payload_sha256=receipt_data["payload_sha256"],
                executor_name=receipt_data.get("executor_name", "reconciled"),
                handoff_mode=receipt_data.get("handoff_mode", "RECONCILED"),
                status="DISPATCHED",
                external_ref=outcome.external_ref,
                artifact_path=receipt_data.get("artifact_path"),
            )
            store.finalize_dispatch_atomic(final_receipt, lease_id=lease_id)
            result = ReconciliationResult(
                idempotency_key=idempotency_key,
                run_id=run_id,
                work_order_id=work_order_id,
                state=ReconciliationState.CONFIRMED_COMPLETED,
                auto_replay_allowed=False,
                reason=outcome.detail or "External target probe confirmed completion with durable evidence hash.",
                evidence_sha256=outcome.evidence_sha256,
                external_ref=outcome.external_ref,
            )
            store.record_audit(run_id, "RECONCILE_CONFIRMED_COMPLETED", "reconciler", result.to_dict())
            return result
        if outcome.confirmed and (not outcome.evidence_sha256 or not outcome.external_ref):
            result = ReconciliationResult(
                idempotency_key=idempotency_key,
                run_id=run_id,
                work_order_id=work_order_id,
                state=ReconciliationState.MANUAL_REVIEW_REQUIRED,
                auto_replay_allowed=False,
                reason="Probe claimed completion without durable evidence hash or external_ref.",
            )
            store.record_audit(run_id, "RECONCILE_MANUAL_REVIEW_REQUIRED", "reconciler", result.to_dict())
            return result
        if outcome.failed:
            result = ReconciliationResult(
                idempotency_key=idempotency_key,
                run_id=run_id,
                work_order_id=work_order_id,
                state=ReconciliationState.CONFIRMED_FAILED,
                auto_replay_allowed=not non_idempotent,
                reason=outcome.detail or "External target probe confirmed execution failed.",
            )
            store.record_audit(run_id, "RECONCILE_CONFIRMED_FAILED", "reconciler", result.to_dict())
            return result

    # Owner crashed or outcome could not be confirmed -> fail closed!
    state = ReconciliationState.EXECUTION_UNCERTAIN if non_idempotent else ReconciliationState.MANUAL_REVIEW_REQUIRED
    result = ReconciliationResult(
        idempotency_key=idempotency_key,
        run_id=run_id,
        work_order_id=work_order_id,
        state=state,
        auto_replay_allowed=False,
        reason=(
            f"Process pid={owner_pid} terminated or outcome unconfirmed with status={db_status}. "
            "Automatic replay is prohibited for non-idempotent actions; manual reconciliation required."
        ),
    )
    store.record_audit(run_id, f"RECONCILE_{state.value}", "reconciler", result.to_dict())
    return result
