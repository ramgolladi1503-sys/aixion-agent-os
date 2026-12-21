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

from .models import (
    SUPPORTED_WORK_ORDER_HASH_VERSIONS,
    WORK_ORDER_HASH_VERSION_V1,
    WORK_ORDER_HASH_VERSION_V2,
    DispatchReceipt,
    compute_work_order_payload_sha256,
    sha256_json,
)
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

    def execute(
        self,
        work_order: dict[str, Any],
        idempotency_key: str,
        *,
        scope_contract: dict[str, Any] | None = None,
        dispatch_receipt: dict[str, Any] | None = None,
    ) -> tuple[str, str | None]:
        packet_path = self.outbox_dir / f"{work_order['work_order_id']}.json"
        payload: dict[str, Any] = {
            "idempotency_key": idempotency_key,
            "handoff_mode": self.handoff_mode,
            "work_order": work_order,
        }
        if scope_contract is not None:
            payload["scope_contract"] = scope_contract
            payload["scope_contract_sha256"] = scope_contract.get("contract_sha256")
        if dispatch_receipt is not None:
            payload["dispatch_receipt"] = dispatch_receipt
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

    def execute(
        self,
        work_order: dict[str, Any],
        idempotency_key: str,
        *,
        signed_receipt_envelope: dict[str, Any] | None = None,
    ) -> tuple[str, str | None]:
        if signed_receipt_envelope is not None:
            task = deliver_receipt_to_control_tower(
                base_url=self.base_url,
                signed_receipt_envelope=signed_receipt_envelope,
                bearer_token=self.bearer_token,
                title=str(work_order.get("title") or "Governed dispatched task"),
                goal=str(work_order.get("summary") or "Execute approved work order within frozen Scope Contract."),
                timeout=self.timeout,
            )
            return f"task:{task['id']}", None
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


def deliver_receipt_to_control_tower(
    *,
    base_url: str,
    signed_receipt_envelope: dict[str, Any],
    bearer_token: str | None = None,
    title: str = "Governed dispatched task",
    goal: str = "Execute approved work order within frozen Scope Contract.",
    timeout: float = 10.0,
) -> dict[str, Any]:
    """POST a signed DispatchReceiptV1 envelope to Control Tower /agents/tasks/from-dispatch.

    Returns the authoritative persisted AgentTask JSON dict containing the created task `id`.
    Fails closed (raises RuntimeError) on any transport, HTTP, or malformed-response failure.
    Never creates an ungoverned fallback task.
    """
    if not base_url.startswith(("http://127.0.0.1", "http://localhost")):
        raise ValueError("deliver_receipt_to_control_tower only allows loopback endpoints.")
    url = f"{base_url.rstrip('/')}/agents/tasks/from-dispatch"
    body = json.dumps({
        "receipt": signed_receipt_envelope["receipt"],
        "key_id": signed_receipt_envelope["key_id"],
        "signature": signed_receipt_envelope["signature"],
        "title": title,
        "goal": goal,
    }).encode("utf-8")
    headers = {"Content-Type": "application/json"}
    if bearer_token:
        headers["Authorization"] = f"Bearer {bearer_token}"
    req = urllib.request.Request(url, data=body, headers=headers, method="POST")
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            if resp.status not in {200, 201}:
                raise RuntimeError(f"Control Tower returned unexpected HTTP {resp.status}.")
            data = json.loads(resp.read().decode("utf-8"))
    except urllib.error.HTTPError as exc:
        detail = exc.read().decode("utf-8", errors="replace")[:300]
        raise RuntimeError(f"Control Tower rejected dispatch receipt (HTTP {exc.code}): {detail}") from exc
    except (urllib.error.URLError, json.JSONDecodeError, UnicodeDecodeError) as exc:
        raise RuntimeError(f"Control Tower dispatch delivery failed at {url}: {exc}") from exc
    if not isinstance(data, dict) or not isinstance(data.get("id"), str) or not data["id"].strip():
        raise RuntimeError("Control Tower response missing valid governed task id.")
    return data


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
        run_record = self.store.load_run(run_id)
        stored_obj = run_record.objective or {}
        stored_raw = stored_obj.get("scope_contract") if isinstance(stored_obj, dict) else None
        is_scope_governed = bool(
            (isinstance(stored_obj, dict) and stored_obj.get("scope_governed"))
            or stored_raw is not None
        )

        # 0a. Versioned approval-hash policy: scope-governed runs require explicit v2 hash.
        # Legacy runs without scope governance may use v1 (explicitly or omitted).
        raw_hash_ver = work_order.get("payload_hash_version")
        if is_scope_governed:
            if raw_hash_ver != WORK_ORDER_HASH_VERSION_V2:
                self.store.record_audit(
                    run_id,
                    "DISPATCH_DENIED_INVALID_HASH_VERSION",
                    "dispatcher",
                    {
                        "work_order_id": wo_id,
                        "payload_hash_version": raw_hash_ver,
                        "required_version": WORK_ORDER_HASH_VERSION_V2,
                    },
                )
                raise DispatchDeniedError(
                    f"Scope-governed work order requires payload_hash_version='{WORK_ORDER_HASH_VERSION_V2}'; "
                    f"got {raw_hash_ver!r}."
                )
            effective_hash_ver = WORK_ORDER_HASH_VERSION_V2
        else:
            effective_hash_ver = WORK_ORDER_HASH_VERSION_V1 if raw_hash_ver is None else str(raw_hash_ver)
            if effective_hash_ver not in SUPPORTED_WORK_ORDER_HASH_VERSIONS:
                self.store.record_audit(
                    run_id,
                    "DISPATCH_DENIED_INVALID_HASH_VERSION",
                    "dispatcher",
                    {
                        "work_order_id": wo_id,
                        "payload_hash_version": raw_hash_ver,
                    },
                )
                raise DispatchDeniedError(
                    f"Unsupported work order payload_hash_version: {raw_hash_ver!r}."
                )

        recomputed_sha = compute_work_order_payload_sha256(work_order, version=effective_hash_ver)
        stored_sha = self.store.get_stored_work_order_sha(wo_id)

        # 0b. Recompute canonical hash over immutable work-order payload fields to reject stale-hash tampering.
        if not claimed_sha or recomputed_sha != claimed_sha or (stored_sha is not None and stored_sha != recomputed_sha):
            self.store.record_audit(
                run_id,
                "DISPATCH_DENIED_TAMPERED_PAYLOAD",
                "dispatcher",
                {
                    "work_order_id": wo_id,
                    "payload_hash_version": effective_hash_ver,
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

        # 1c. Authoritative Scope Harness pre-dispatch bound check.
        # Load frozen scope from trusted run storage even if caller omits parent_scope.
        from .scope_harness import ScopeContract, verify_work_order_against_scope

        effective_scope: ScopeContract | None = None
        if stored_raw is not None:
            if not isinstance(stored_raw, dict):
                raise DispatchDeniedError("Stored scope_contract is malformed; failing closed.")
            effective_scope = ScopeContract.from_dict(stored_raw)
            if not effective_scope.verify_integrity():
                self.store.record_audit(run_id, "DISPATCH_DENIED_TAMPERED_SCOPE_CONTRACT", "dispatcher", {})
                raise DispatchDeniedError("Stored ScopeContract failed SHA-256 integrity verification.")
            if parent_scope is not None and parent_scope.compute_hash() != effective_scope.compute_hash():
                self.store.record_audit(run_id, "DISPATCH_DENIED_SCOPE_SUBSTITUTION", "dispatcher", {})
                raise DispatchDeniedError("Caller-supplied parent_scope does not match trusted stored ScopeContract.")
        elif is_scope_governed:
            # Never accept a caller-supplied replacement when the persisted contract is absent.
            self.store.record_audit(run_id, "DISPATCH_DENIED_MISSING_SCOPE_CONTRACT", "dispatcher", {})
            raise DispatchDeniedError(
                "Scope-governed run is missing its persisted frozen ScopeContract; "
                "caller-supplied replacement is prohibited."
            )
        elif parent_scope is not None:
            effective_scope = parent_scope

        if effective_scope is not None:
            if is_scope_governed:
                wo_contract_sha = work_order.get("scope_contract_sha256")
                expected_contract_sha = effective_scope.compute_hash()
                if not wo_contract_sha or wo_contract_sha != expected_contract_sha:
                    self.store.record_audit(
                        run_id,
                        "DISPATCH_DENIED_SCOPE_CONTRACT_MISMATCH",
                        "dispatcher",
                        {
                            "work_order_id": wo_id,
                            "work_order_scope_contract_sha256": wo_contract_sha,
                            "expected_scope_contract_sha256": expected_contract_sha,
                        },
                    )
                    raise DispatchDeniedError(
                        "Work order scope_contract_sha256 does not match the persisted frozen ScopeContract."
                    )
            violations = verify_work_order_against_scope(work_order, effective_scope)
            if violations:
                self.store.record_audit(
                    run_id,
                    "DISPATCH_DENIED_SCOPE_VIOLATION",
                    "dispatcher",
                    {"violations": violations},
                )
                raise DispatchDeniedError(f"Pre-dispatch ScopeContract check failed: {'; '.join(violations)}")
        else:
            # Explicit legacy-run compatibility path (never silently claimed as scope-governed).
            self.store.record_audit(
                run_id,
                "LEGACY_UNSCOPED_DISPATCH",
                "dispatcher",
                {"work_order_id": wo_id, "note": "Run has no frozen ScopeContract."},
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
            trusted_contract_snapshot = (
                effective_scope.to_dict()
                if effective_scope is not None and isinstance(self.executor, QueuePacketExecutor)
                else None
            )
            signed_receipt_envelope: dict[str, Any] | None = None
            signing_key_id = os.environ.get("AIXION_DISPATCH_SIGNING_KEY_ID", "").strip()
            signing_secret = os.environ.get("AIXION_DISPATCH_SIGNING_SECRET", "").strip()
            if (
                effective_scope is not None
                and signing_key_id
                and signing_secret
                and approval is not None
            ):
                from .dispatch_receipt import build_signed_dispatch_receipt

                signed_receipt_envelope = build_signed_dispatch_receipt(
                    dispatch_id=dispatch_id,
                    idempotency_key=idem_key,
                    work_order_id=wo_id,
                    work_order_payload_sha256=payload_sha,
                    approval_id=approval.approval_id,
                    project_id=run_record.project_name,
                    repository=str(work_order.get("repository") or run_record.project_name),
                    external_agent_id=str(work_order.get("external_agent_id") or run_record.agent_id),
                    scope_contract_id=effective_scope.contract_id,
                    scope_contract_sha256=effective_scope.compute_hash(),
                    key_id=signing_key_id,
                    secret=signing_secret,
                    approval_hash_version=str(work_order.get("payload_hash_version") or "v2"),
                )
            if trusted_contract_snapshot is not None:
                ext_ref, artifact_path = self.executor.execute(
                    work_order,
                    idem_key,
                    scope_contract=trusted_contract_snapshot,
                    dispatch_receipt=signed_receipt_envelope,
                )
            elif signed_receipt_envelope is not None and isinstance(self.executor, LocalPoketHTTPExecutor):
                ext_ref, artifact_path = self.executor.execute(
                    work_order,
                    idem_key,
                    signed_receipt_envelope=signed_receipt_envelope,
                )
            else:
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
            audit_detail = {
                "dispatch_id": receipt.dispatch_id,
                "external_ref": ext_ref,
                "handoff_mode": receipt.handoff_mode,
            }
            if effective_scope is not None:
                audit_detail["scope_contract_sha256"] = effective_scope.compute_hash()
            self.store.record_audit(
                run_id,
                "DISPATCH_EXECUTED",
                self.executor.executor_name,
                audit_detail,
            )
            return receipt
