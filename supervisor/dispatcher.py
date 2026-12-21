"""Approval-gated, idempotent work-order dispatcher and worker executors."""

from __future__ import annotations

import json
import os
import threading
import urllib.error
import urllib.request
import uuid
from abc import ABC, abstractmethod
from pathlib import Path
from typing import Any

from .models import DispatchReceipt, compute_work_order_payload_sha256, sha256_json
from .security import PolicyGuard
from .store import DispatchInProgressError, SupervisorStore


class DispatchDeniedError(PermissionError):
    """Raised when dispatch lacks bound approval or fails PolicyGuard."""


class WorkerExecutor(ABC):
    executor_name: str = "abstract"
    handoff_mode: str = "MANUAL_OR_POKET_QUEUE"

    @abstractmethod
    def execute(self, work_order: dict[str, Any], idempotency_key: str) -> tuple[str, str | None]:
        """Execute/enqueue approved work order. Returns (external_ref, artifact_path)."""


class QueuePacketExecutor(WorkerExecutor):
    """Writes an auditable, immutable handoff packet to disk for manual or Poket pickup.

    Honestly labels handoff_mode='MANUAL_OR_POKET_QUEUE' — never claims autonomous execution.
    """

    executor_name = "queue-packet-v1"
    handoff_mode = "MANUAL_OR_POKET_QUEUE"

    def __init__(self, outbox_dir: Path | str) -> None:
        self.outbox_dir = Path(outbox_dir)
        self.outbox_dir.mkdir(parents=True, exist_ok=True)

    def execute(self, work_order: dict[str, Any], idempotency_key: str) -> tuple[str, str | None]:
        packet_path = self.outbox_dir / f"{work_order['work_order_id']}.json"
        payload = {
            "idempotency_key": idempotency_key,
            "handoff_mode": self.handoff_mode,
            "work_order": work_order,
        }
        tmp = self.outbox_dir / f".{work_order['work_order_id']}.{uuid.uuid4().hex}.tmp"
        try:
            with tmp.open("x", encoding="utf-8") as fh:
                json.dump(payload, fh, indent=2, ensure_ascii=True)
                fh.flush()
                os.fsync(fh.fileno())
            os.replace(tmp, packet_path)
        finally:
            tmp.unlink(missing_ok=True)
        return f"queue:{work_order['work_order_id']}", str(packet_path)


class LocalPoketHTTPExecutor(WorkerExecutor):
    """Optional executor posting an approved work order to a local Poket loopback API."""

    executor_name = "local-poket-http-v1"
    handoff_mode = "LOCAL_POKET_HTTP"

    def __init__(self, base_url: str, bearer_token: str | None = None, timeout: float = 10.0) -> None:
        if not base_url.startswith(("http://127.0.0.1", "http://localhost")):
            raise ValueError("LocalPoketHTTPExecutor only allows loopback endpoints.")
        self.base_url = base_url.rstrip("/")
        self.bearer_token = bearer_token
        self.timeout = timeout

    def execute(self, work_order: dict[str, Any], idempotency_key: str) -> tuple[str, str | None]:
        url = f"{self.base_url}/api/agent-tasks"
        body = json.dumps({
            "idempotency_key": idempotency_key,
            "work_order": work_order,
        }).encode("utf-8")
        headers = {"Content-Type": "application/json", "Idempotency-Key": idempotency_key}
        if self.bearer_token:
            headers["Authorization"] = f"Bearer {self.bearer_token}"
        req = urllib.request.Request(url, data=body, headers=headers, method="POST")
        try:
            with urllib.request.urlopen(req, timeout=self.timeout) as resp:
                resp_body = resp.read().decode("utf-8", errors="replace")[:500]
                return f"http:{resp.status}:{resp_body[:60]}", None
        except urllib.error.URLError as exc:
            raise RuntimeError(f"Poket loopback API unreachable at {url}: {exc}") from exc


_DISPATCH_LOCKS_GUARD = threading.Lock()
_DISPATCH_LOCKS: dict[tuple[str, str], threading.Lock] = {}


def _dispatch_lock_for(db_path: Path, idem_key: str) -> threading.Lock:
    key = (str(db_path.resolve()), idem_key)
    with _DISPATCH_LOCKS_GUARD:
        lock = _DISPATCH_LOCKS.get(key)
        if lock is None:
            lock = threading.Lock()
            _DISPATCH_LOCKS[key] = lock
        return lock


class Dispatcher:
    """Enforces bound approval and atomic idempotency before calling any WorkerExecutor."""

    def __init__(self, store: SupervisorStore, policy: PolicyGuard, executor: WorkerExecutor) -> None:
        self.store = store
        self.policy = policy
        self.executor = executor

    def dispatch(
        self,
        run_id: str,
        work_order: dict[str, Any],
        *,
        parent_scope: Any | None = None,
    ) -> DispatchReceipt:
        wo_id = work_order["work_order_id"]
        claimed_sha = work_order.get("payload_sha256", "")
        recomputed_sha = compute_work_order_payload_sha256(work_order)
        stored_sha = self.store.get_stored_work_order_sha(wo_id)

        # 0. Recompute canonical hash over immutable work-order payload fields to reject stale-hash tampering.
        if not claimed_sha or recomputed_sha != claimed_sha or (stored_sha is not None and stored_sha != recomputed_sha):
            self.store.record_audit(
                run_id,
                "DISPATCH_DENIED_TAMPERED_PAYLOAD",
                "dispatcher",
                {
                    "work_order_id": wo_id,
                    "claimed_sha256": claimed_sha,
                    "recomputed_sha256": recomputed_sha,
                    "stored_sha256": stored_sha,
                },
            )
            raise DispatchDeniedError("Work order payload hash mismatch: refusing tampered or stale payload.")

        payload_sha = recomputed_sha

        # 1. Verify bound human approval exists for exact (run_id, work_order_id, recomputed payload_sha256).
        approval = self.store.get_verified_approval(run_id, wo_id, payload_sha)
        decision = self.policy.authorize("DISPATCH_WORK_ORDER", approval_verified=(approval is not None))
        if not decision.allowed:
            self.store.record_audit(
                run_id,
                "DISPATCH_DENIED",
                "policy-guard",
                {"work_order_id": wo_id, "reason": decision.reason},
            )
            raise DispatchDeniedError(decision.reason)

        # 1b. Cross-project contamination guard: work order project must match persisted run project.
        run_record = self.store.load_run(run_id)
        wo_project = work_order.get("project_name")
        if wo_project and run_record.project_name and wo_project != run_record.project_name:
            self.store.record_audit(
                run_id,
                "DISPATCH_DENIED_CROSS_PROJECT",
                "dispatcher",
                {"run_project": run_record.project_name, "work_order_project": wo_project},
            )
            raise DispatchDeniedError(
                f"Cross-project dispatch denied: run belongs to '{run_record.project_name}', "
                f"work order belongs to '{wo_project}'."
            )

        # 1c. Optional Scope Harness pre-dispatch bound check against parent ScopeContract.
        if parent_scope is not None:
            from .scope_harness import is_path_list_contained

            wo_allowed = list(work_order.get("allowed_paths", []))
            if wo_allowed and not is_path_list_contained(wo_allowed, parent_scope.allowed_paths):
                self.store.record_audit(
                    run_id,
                    "DISPATCH_DENIED_SCOPE_BROADENING",
                    "dispatcher",
                    {"work_order_allowed": wo_allowed, "parent_allowed": parent_scope.allowed_paths},
                )
                raise DispatchDeniedError(
                    f"Pre-dispatch scope check failed: work order allowed_paths {wo_allowed} "
                    f"exceed parent contract {parent_scope.allowed_paths}."
                )
            wo_phase = work_order.get("phase")
            if wo_phase and wo_phase != parent_scope.phase and wo_phase not in parent_scope.allowed_phase_transitions:
                raise DispatchDeniedError(
                    f"Pre-dispatch phase check failed: {parent_scope.phase} -> {wo_phase} requires approval."
                )

        # 2. Cross-process DB-level single-flight claim BEFORE executing any external action.
        # Note: thread locks only serialize within one process; claim_dispatch_atomic uses
        # SQLite BEGIN IMMEDIATE + PRIMARY KEY(idempotency_key) across independent OS processes.
        idem_key = sha256_json({
            "run_id": run_id,
            "work_order_id": wo_id,
            "payload_sha256": payload_sha,
            "executor": self.executor.executor_name,
        })
        lock = _dispatch_lock_for(self.store.db_path, idem_key)
        with lock:
            dispatch_id = f"DSP-{uuid.uuid4().hex[:8].upper()}"
            lease_id = f"LSE-{os.getpid()}-{uuid.uuid4().hex[:8]}"
            claim_status, existing = self.store.claim_dispatch_atomic(
                idempotency_key=idem_key,
                dispatch_id=dispatch_id,
                run_id=run_id,
                work_order_id=wo_id,
                payload_sha256=payload_sha,
                lease_id=lease_id,
            )
            if claim_status == "DISPATCHED" and existing is not None:
                replayed = DispatchReceipt(
                    dispatch_id=existing.dispatch_id,
                    idempotency_key=existing.idempotency_key,
                    run_id=existing.run_id,
                    work_order_id=existing.work_order_id,
                    payload_sha256=existing.payload_sha256,
                    executor_name=existing.executor_name,
                    handoff_mode=existing.handoff_mode,
                    status="REPLAYED_NOOP",
                    external_ref=existing.external_ref,
                    artifact_path=existing.artifact_path,
                    dispatched_at=existing.dispatched_at,
                )
                self.store.record_audit(run_id, "DISPATCH_IDEMPOTENT_NOOP", "dispatcher", {"idempotency_key": idem_key})
                return replayed
            if claim_status == "IN_FLIGHT_OR_AMBIGUOUS":
                self.store.record_audit(
                    run_id,
                    "DISPATCH_BLOCKED_IN_FLIGHT",
                    "dispatcher",
                    {"idempotency_key": idem_key, "existing_dispatch_id": existing.dispatch_id if existing else None},
                )
                raise DispatchInProgressError(
                    f"Dispatch {idem_key[:12]} is already in progress or crashed before confirmation. "
                    "Refusing blind re-execution; reconcile the external target first."
                )

            # 3. Exclusive DB claim held — execute external action and finalize durable receipt.
            ext_ref, artifact_path = self.executor.execute(work_order, idem_key)
            receipt = DispatchReceipt(
                dispatch_id=dispatch_id,
                idempotency_key=idem_key,
                run_id=run_id,
                work_order_id=wo_id,
                payload_sha256=payload_sha,
                executor_name=self.executor.executor_name,
                handoff_mode=self.executor.handoff_mode,
                status="DISPATCHED",
                external_ref=ext_ref,
                artifact_path=artifact_path,
            )
            self.store.finalize_dispatch_atomic(receipt, lease_id=lease_id)
            self.store.record_audit(
                run_id,
                "DISPATCH_EXECUTED",
                self.executor.executor_name,
                {"dispatch_id": receipt.dispatch_id, "external_ref": ext_ref, "handoff_mode": receipt.handoff_mode},
            )
            return receipt
