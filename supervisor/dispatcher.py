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
from .store import SupervisorStore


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

    def dispatch(self, run_id: str, work_order: dict[str, Any]) -> DispatchReceipt:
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

        # 2. Idempotency check & atomic single-flight execution — never repeat a dispatched external action.
        idem_key = sha256_json({
            "run_id": run_id,
            "work_order_id": wo_id,
            "payload_sha256": payload_sha,
            "executor": self.executor.executor_name,
        })
        lock = _dispatch_lock_for(self.store.db_path, idem_key)
        with lock:
            existing = self.store.get_existing_dispatch(idem_key)
            if existing is not None:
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

            # 3. Execute once and persist receipt atomically.
            ext_ref, artifact_path = self.executor.execute(work_order, idem_key)
            receipt = DispatchReceipt(
                dispatch_id=f"DSP-{uuid.uuid4().hex[:8].upper()}",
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
            inserted = self.store.record_dispatch_atomic(receipt)
            if not inserted:
                existing_after = self.store.get_existing_dispatch(idem_key)
                if existing_after is not None:
                    replayed = DispatchReceipt(
                        dispatch_id=existing_after.dispatch_id,
                        idempotency_key=existing_after.idempotency_key,
                        run_id=existing_after.run_id,
                        work_order_id=existing_after.work_order_id,
                        payload_sha256=existing_after.payload_sha256,
                        executor_name=existing_after.executor_name,
                        handoff_mode=existing_after.handoff_mode,
                        status="REPLAYED_NOOP",
                        external_ref=existing_after.external_ref,
                        artifact_path=existing_after.artifact_path,
                        dispatched_at=existing_after.dispatched_at,
                    )
                    self.store.record_audit(run_id, "DISPATCH_IDEMPOTENT_NOOP", "dispatcher", {"idempotency_key": idem_key})
                    return replayed
            self.store.record_audit(
                run_id,
                "DISPATCH_EXECUTED",
                self.executor.executor_name,
                {"dispatch_id": receipt.dispatch_id, "external_ref": ext_ref, "handoff_mode": receipt.handoff_mode},
            )
            return receipt
