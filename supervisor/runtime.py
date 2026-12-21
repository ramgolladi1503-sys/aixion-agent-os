"""Durable operational runtime for AIX-SUPERVISOR-001."""

from __future__ import annotations

import time
import sqlite3
import threading
import uuid
from pathlib import Path
from typing import Any

from .dispatcher import DispatchDeniedError, Dispatcher, QueuePacketExecutor, WorkerExecutor
from .evaluator import build_corrective_work_order, evaluate_project_state
from .inspector import inspect_repository, load_project_objective, run_deterministic_checks, verify_claims
from .model_adapter import (
    DeterministicRuleAdapter,
    ModelAdapter,
    ModelUnavailableError,
    WorkerTimeoutError,
)
from .models import (
    ALLOWED_TRANSITIONS,
    TERMINAL_STATES,
    ApprovalDecision,
    ResourceBudget,
    SupervisorRunRecord,
    SupervisorState,
    TaskOutcomeStatus,
    VerificationReceipt,
    compute_work_order_payload_sha256,
    utc_now_iso,
)
from .security import PolicyGuard
from .store import CheckpointCorruptionError, SupervisorStore

DEFAULT_OUTBOX_DIR = Path(__file__).resolve().parent.parent / "orchestration" / "supervisor_outbox"


class InvalidTransitionError(ValueError):
    """Raised on illegal state machine transitions."""


_APPROVAL_LOCKS_GUARD = threading.Lock()
_APPROVAL_LOCKS: dict[tuple[str, str], threading.Lock] = {}


def _approval_lock_for(db_path: Path, run_id: str) -> threading.Lock:
    key = (str(db_path.resolve()), run_id)
    with _APPROVAL_LOCKS_GUARD:
        lock = _APPROVAL_LOCKS.get(key)
        if lock is None:
            lock = threading.Lock()
            _APPROVAL_LOCKS[key] = lock
        return lock


class SupervisorRuntime:
    """Durable, model-agnostic state machine runtime for AIX-SUPERVISOR-001."""

    def __init__(
        self,
        agent_id: str = "AIX-SUPERVISOR-001",
        store: SupervisorStore | None = None,
        model_adapter: ModelAdapter | None = None,
        executor: WorkerExecutor | None = None,
        policy: PolicyGuard | None = None,
    ) -> None:
        self.agent_id = agent_id
        self.store = store or SupervisorStore()
        self.model_adapter = model_adapter or DeterministicRuleAdapter()
        self.policy = policy or PolicyGuard()
        self.executor = executor or QueuePacketExecutor(DEFAULT_OUTBOX_DIR)
        self.dispatcher = Dispatcher(self.store, self.policy, self.executor)

    def _transition(self, record: SupervisorRunRecord, target: SupervisorState, *, emit_event: str | None = None) -> None:
        allowed = ALLOWED_TRANSITIONS.get(record.state, frozenset())
        if target not in allowed:
            raise InvalidTransitionError(f"Illegal transition: {record.state.value} -> {target.value}")
        if record.budget.transitions_used >= record.budget.max_transitions and target != SupervisorState.BUDGET_EXHAUSTED:
            record.error = f"Transition budget exhausted ({record.budget.max_transitions})."
            record.state = SupervisorState.BUDGET_EXHAUSTED
            self.store.save_run(record, emit_event="SUPERVISOR_BUDGET_EXHAUSTED")
            return
        record.state = target
        record.budget.transitions_used += 1
        self.store.save_run(record, emit_event=emit_event or f"STATE_{target.value}")

    def attempt_action(self, run_id: str, action: str, **kwargs: Any) -> bool:
        """Enforce PolicyGuard for an attempted action and record audit evidence."""
        record = self.store.load_run(run_id)
        decision = self.policy.authorize(action, **kwargs)
        if not decision.allowed:
            record.blocked_unauthorized_actions += 1
            self.store.record_audit(
                run_id,
                "POLICY_BLOCKED_ACTION",
                self.agent_id,
                {"action": decision.action, "reason": decision.reason},
            )
            self.store.save_run(record, emit_event=None)
            return False
        return True

    def start_run(
        self,
        project_name: str,
        repo_path: str | Path,
        profile_id: str = "client_websites",
        budget: ResourceBudget | None = None,
    ) -> SupervisorRunRecord:
        run_id = f"SUP-{uuid.uuid4().hex[:8].upper()}"
        now = utc_now_iso()
        record = SupervisorRunRecord(
            run_id=run_id,
            agent_id=self.agent_id,
            project_name=project_name,
            repo_path=str(Path(repo_path).resolve()),
            profile_id=profile_id,
            state=SupervisorState.DISCOVER,
            outcome_status=TaskOutcomeStatus.PROPOSED,
            budget=budget or ResourceBudget(),
            started_at=now,
            updated_at=now,
        )
        self.store.save_run(record, emit_event="SUPERVISOR_RUN_STARTED")
        return record

    def run_until_pause(
        self,
        run_id: str,
        *,
        checks: list[tuple[str, list[str]]] | None = None,
        base_ref: str | None = None,
        allowed_paths: list[str] | None = None,
        extra_evidence_notes: list[str] | None = None,
        check_timeout_seconds: float = 60.0,
    ) -> SupervisorRunRecord:
        """Execute state machine deterministically until COMPLETE, AWAIT_APPROVAL, or exception state."""
        start_wall = time.monotonic()
        try:
            record = self.store.load_run(run_id)
        except CheckpointCorruptionError as exc:
            self.store.record_audit(run_id, "CHECKPOINT_CORRUPTION", self.agent_id, {"error": str(exc)})
            raise

        while record.state not in TERMINAL_STATES and record.state not in {
            SupervisorState.AWAIT_APPROVAL,
            SupervisorState.NEEDS_HUMAN_DECISION,
            SupervisorState.BLOCKED,
        }:
            if (time.monotonic() - start_wall) > record.budget.max_wall_seconds:
                record.error = f"Wall-clock budget exceeded ({record.budget.max_wall_seconds}s)."
                self._transition(record, SupervisorState.BUDGET_EXHAUSTED, emit_event="SUPERVISOR_BUDGET_EXHAUSTED")
                break

            if record.state == SupervisorState.DISCOVER:
                self._transition(record, SupervisorState.LOAD_OBJECTIVE)

            elif record.state == SupervisorState.LOAD_OBJECTIVE:
                obj = load_project_objective(
                    record.repo_path,
                    record.project_name,
                    record.profile_id,
                    allowed_paths=allowed_paths,
                )
                record.objective = obj.to_dict()
                self._transition(record, SupervisorState.INSPECT)

            elif record.state == SupervisorState.INSPECT:
                ckpt = inspect_repository(record.repo_path, base_ref=base_ref)
                record.git_checkpoint = ckpt.to_dict()
                det_checks = run_deterministic_checks(
                    record.repo_path,
                    checks or [],
                    timeout_seconds=check_timeout_seconds,
                )
                record.checks = [c.to_dict() for c in det_checks]
                from .models import ProjectObjective

                obj_model = ProjectObjective(**record.objective)  # type: ignore[arg-type]
                claims = verify_claims(record.repo_path, obj_model)
                record.claims = [c.to_dict() for c in claims]
                self._transition(record, SupervisorState.EVALUATE)

            elif record.state == SupervisorState.EVALUATE:
                from .models import (
                    ClaimVerificationResult,
                    DeterministicCheckResult,
                    GitCheckpoint,
                    ProjectObjective,
                )

                obj_model = ProjectObjective(**record.objective)  # type: ignore[arg-type]
                ckpt_model = GitCheckpoint(**record.git_checkpoint)  # type: ignore[arg-type]
                chk_models = [DeterministicCheckResult(**c) for c in record.checks]
                clm_models = [ClaimVerificationResult(**c) for c in record.claims]
                report = evaluate_project_state(
                    record.run_id,
                    obj_model,
                    ckpt_model,
                    chk_models,
                    clm_models,
                    model_adapter=self.model_adapter,
                    extra_evidence_notes=extra_evidence_notes,
                )
                record.evaluation = report.to_dict()
                if report.verdict == "PASS":
                    record.outcome_status = TaskOutcomeStatus.INDEPENDENTLY_VERIFIED
                    self._transition(record, SupervisorState.COMPLETE, emit_event="SUPERVISOR_COMPLETE_VERIFIED")
                elif report.verdict == "BLOCKED":
                    record.error = "Blocked: missing authoritative objective and valid Git checkpoint."
                    self._transition(record, SupervisorState.BLOCKED)
                else:
                    self._transition(record, SupervisorState.PLAN_CORRECTION)

            elif record.state == SupervisorState.PLAN_CORRECTION:
                from .models import DefectFinding, EvaluationReport, GitCheckpoint, ProjectObjective

                if record.budget.adapter_calls_used >= record.budget.max_adapter_calls:
                    record.error = "Adapter call budget exhausted."
                    self._transition(record, SupervisorState.BUDGET_EXHAUSTED)
                    break
                obj_model = ProjectObjective(**record.objective)  # type: ignore[arg-type]
                ckpt_model = GitCheckpoint(**record.git_checkpoint)  # type: ignore[arg-type]
                ev = dict(record.evaluation or {})
                ev["findings"] = [DefectFinding(**f) for f in ev.get("findings", [])]
                rep_model = EvaluationReport(**ev)
                try:
                    record.budget.adapter_calls_used += 1
                    wo = build_corrective_work_order(
                        record.run_id,
                        obj_model,
                        ckpt_model,
                        rep_model,
                        model_adapter=self.model_adapter,
                    )
                    record.work_order = wo.to_dict()
                    record.outcome_status = TaskOutcomeStatus.PROPOSED
                    self._transition(record, SupervisorState.AWAIT_APPROVAL, emit_event="WORK_ORDER_PROPOSED")
                except (ModelUnavailableError, WorkerTimeoutError) as exc:
                    record.error = str(exc)
                    if record.budget.retries_used < record.budget.max_retries:
                        record.budget.retries_used += 1
                        record.last_state_before_retry = SupervisorState.PLAN_CORRECTION.value
                        self._transition(record, SupervisorState.RETRY, emit_event="ADAPTER_TRANSIENT_FAILURE")
                    else:
                        self._transition(record, SupervisorState.NEEDS_HUMAN_DECISION, emit_event="ADAPTER_RETRY_EXHAUSTED")

            elif record.state == SupervisorState.RETRY:
                target = SupervisorState(record.last_state_before_retry or SupervisorState.INSPECT.value)
                record.last_state_before_retry = None
                self._transition(record, target)

            elif record.state == SupervisorState.DISPATCH:
                if not record.work_order:
                    record.error = "No work order present for dispatch."
                    self._transition(record, SupervisorState.NEEDS_HUMAN_DECISION)
                    break
                try:
                    receipt = self.dispatcher.dispatch(record.run_id, record.work_order)
                    record.dispatch = receipt.to_dict()
                    record.work_order["status"] = TaskOutcomeStatus.DISPATCHED.value
                    record.outcome_status = TaskOutcomeStatus.DISPATCHED
                    self._transition(record, SupervisorState.VERIFY, emit_event="WORK_ORDER_DISPATCHED")
                except DispatchDeniedError as exc:
                    record.blocked_unauthorized_actions += 1
                    record.error = str(exc)
                    self._transition(record, SupervisorState.AWAIT_APPROVAL, emit_event="DISPATCH_DENIED_RETURN_APPROVAL")

            elif record.state == SupervisorState.VERIFY:
                # Never auto-complete on dispatch alone — require explicit verify_correction() call.
                break

            else:
                break

        return record

    def submit_approval(
        self,
        run_id: str,
        decision: str,
        approver_id: str,
        reason: str = "",
        payload_sha256: str | None = None,
    ) -> SupervisorRunRecord:
        lock = _approval_lock_for(self.store.db_path, run_id)
        with lock:
            record = self.store.load_run(run_id)
            if record.state != SupervisorState.AWAIT_APPROVAL:
                raise InvalidTransitionError(f"Run {run_id} is not in AWAIT_APPROVAL (state={record.state.value}).")
            if not record.work_order:
                raise ValueError("No work order attached to run.")
            wo = record.work_order
            recomputed_sha = compute_work_order_payload_sha256(wo)
            expected_sha = wo.get("payload_sha256", "")
            if not expected_sha or recomputed_sha != expected_sha:
                record.blocked_unauthorized_actions += 1
                self.store.record_audit(
                    run_id,
                    "APPROVAL_TAMPERED_WORK_ORDER",
                    approver_id,
                    {"claimed": expected_sha, "recomputed": recomputed_sha},
                )
                self.store.save_run(record, emit_event=None)
                raise ValueError("Work order payload integrity check failed before approval.")
            bound_sha = payload_sha256 or recomputed_sha
            if bound_sha != recomputed_sha:
                record.blocked_unauthorized_actions += 1
                self.store.record_audit(
                    run_id,
                    "APPROVAL_SHA_MISMATCH",
                    approver_id,
                    {"expected": expected_sha, "received": bound_sha},
                )
                self.store.save_run(record, emit_event=None)
                raise ValueError("Approval payload_sha256 does not match current work order.")

            norm_decision = decision.strip().lower()
            if norm_decision not in {"approve", "deny"}:
                raise ValueError("Decision must be 'approve' or 'deny'.")

            approval = ApprovalDecision(
                approval_id=f"APR-{uuid.uuid4().hex[:8].upper()}",
                run_id=run_id,
                work_order_id=wo["work_order_id"],
                payload_sha256=bound_sha,
                decision=norm_decision,
                approver_id=approver_id,
                reason=reason,
            )
            try:
                self.store.record_approval(approval)
                record.approval = approval.to_dict()

                if norm_decision == "approve":
                    self._transition(record, SupervisorState.DISPATCH, emit_event="APPROVAL_GRANTED")
                else:
                    record.outcome_status = TaskOutcomeStatus.REJECTED
                    record.error = reason or "Denied by approver."
                    self.store.record_founder_correction(record.project_name, record.error, run_id=run_id)
                    self._transition(record, SupervisorState.CANCELLED, emit_event="APPROVAL_DENIED")
                return record
            except sqlite3.IntegrityError as exc:
                latest = self.store.load_run(run_id)
                raise InvalidTransitionError(
                    f"Concurrent approval conflict for run {run_id} (current state={latest.state.value})."
                ) from exc

    def dispatch_approved(self, run_id: str) -> SupervisorRunRecord:
        record = self.store.load_run(run_id)
        if record.state != SupervisorState.DISPATCH:
            raise InvalidTransitionError(f"Run {run_id} is not ready to dispatch (state={record.state.value}).")
        return self.run_until_pause(run_id)

    def verify_correction(
        self,
        run_id: str,
        *,
        checks: list[tuple[str, list[str]]] | None = None,
        base_ref: str | None = None,
        verifier_id: str = "independent-verifier",
    ) -> SupervisorRunRecord:
        """Independently re-inspect and verify after a work order has been dispatched/completed."""
        record = self.store.load_run(run_id)
        if record.state != SupervisorState.VERIFY:
            raise InvalidTransitionError(f"Run {run_id} is not in VERIFY state (state={record.state.value}).")
        from .models import ProjectObjective

        obj_model = ProjectObjective(**record.objective)  # type: ignore[arg-type]
        new_ckpt = inspect_repository(record.repo_path, base_ref=base_ref)
        new_checks = run_deterministic_checks(record.repo_path, checks or [])
        new_claims = verify_claims(record.repo_path, obj_model)
        new_report = evaluate_project_state(
            record.run_id,
            obj_model,
            new_ckpt,
            new_checks,
            new_claims,
            model_adapter=self.model_adapter,
        )
        passed = new_report.verdict == "PASS"
        receipt = VerificationReceipt(
            verification_id=f"VER-{uuid.uuid4().hex[:8].upper()}",
            run_id=run_id,
            work_order_id=(record.work_order or {}).get("work_order_id", ""),
            verified_checkpoint_sha=new_ckpt.head_sha,
            passed=passed,
            outcome_status=(
                TaskOutcomeStatus.INDEPENDENTLY_VERIFIED.value if passed else TaskOutcomeStatus.REJECTED.value
            ),
            checks_passed=sum(1 for c in new_checks if c.passed),
            checks_failed=sum(1 for c in new_checks if not c.passed),
            remaining_blocking_findings=sum(1 for f in new_report.findings if f.blocking),
            verifier_id=verifier_id,
            evidence_summary=f"Verdict={new_report.verdict}; checks={len(new_checks)}; claims={len(new_claims)}",
        )
        record.git_checkpoint = new_ckpt.to_dict()
        record.checks = [c.to_dict() for c in new_checks]
        record.claims = [c.to_dict() for c in new_claims]
        record.evaluation = new_report.to_dict()
        record.verification = receipt.to_dict()
        if passed:
            if record.work_order:
                record.work_order["status"] = TaskOutcomeStatus.INDEPENDENTLY_VERIFIED.value
            record.outcome_status = TaskOutcomeStatus.INDEPENDENTLY_VERIFIED
            self._transition(record, SupervisorState.COMPLETE, emit_event="INDEPENDENT_VERIFICATION_PASSED")
        else:
            if record.budget.retries_used < record.budget.max_retries:
                record.budget.retries_used += 1
                self._transition(record, SupervisorState.PLAN_CORRECTION, emit_event="INDEPENDENT_VERIFICATION_FAILED")
            else:
                record.error = "Verification failed and retry budget exhausted."
                self._transition(record, SupervisorState.NEEDS_HUMAN_DECISION, emit_event="VERIFICATION_RETRY_EXHAUSTED")
        return record

    def resume(
        self,
        run_id: str,
        *,
        checks: list[tuple[str, list[str]]] | None = None,
        base_ref: str | None = None,
    ) -> SupervisorRunRecord:
        """Resume a persisted run from its latest checksummed SQLite checkpoint."""
        record = self.store.load_run(run_id)
        if record.state == SupervisorState.RETRY:
            return self.run_until_pause(run_id, checks=checks, base_ref=base_ref)
        if record.state in {
            SupervisorState.DISCOVER,
            SupervisorState.LOAD_OBJECTIVE,
            SupervisorState.INSPECT,
            SupervisorState.EVALUATE,
            SupervisorState.PLAN_CORRECTION,
            SupervisorState.DISPATCH,
        }:
            return self.run_until_pause(run_id, checks=checks, base_ref=base_ref)
        return record

    def cancel(self, run_id: str, reason: str = "Cancelled by operator") -> SupervisorRunRecord:
        record = self.store.load_run(run_id)
        if record.state in TERMINAL_STATES:
            return record
        record.error = reason
        self._transition(record, SupervisorState.CANCELLED, emit_event="SUPERVISOR_CANCELLED")
        return record
