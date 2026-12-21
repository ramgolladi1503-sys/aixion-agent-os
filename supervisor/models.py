"""Core data models, state machine enums, and transition rules for AIX-SUPERVISOR-001."""

from __future__ import annotations

import datetime
import hashlib
import json
from dataclasses import asdict, dataclass, field
from enum import Enum
from typing import Any


def utc_now_iso() -> str:
    return datetime.datetime.now(datetime.timezone.utc).isoformat()


def canonical_json(data: Any) -> str:
    return json.dumps(data, sort_keys=True, separators=(",", ":"), ensure_ascii=True, default=str)


def sha256_json(data: Any) -> str:
    return hashlib.sha256(canonical_json(data).encode("utf-8")).hexdigest()


WORK_ORDER_HASH_VERSION_V1 = "v1"
WORK_ORDER_HASH_VERSION_V2 = "v2"
SUPPORTED_WORK_ORDER_HASH_VERSIONS = frozenset({
    WORK_ORDER_HASH_VERSION_V1,
    WORK_ORDER_HASH_VERSION_V2,
})


def compute_work_order_payload_sha256(
    work_order: dict[str, Any],
    *,
    version: str | None = None,
) -> str:
    """Authoritative canonical SHA-256 over immutable CorrectiveWorkOrder fields.

    - ``v1`` (legacy compatibility): original 11 immutable payload fields.
    - ``v2`` (scope-governed): binds ``payload_hash_version``, ``phase``,
      ``active_gate``, ``budget``, and ``scope_contract_sha256`` in addition to v1 fields.
    """
    raw_ver = version if version is not None else work_order.get("payload_hash_version")
    ver = WORK_ORDER_HASH_VERSION_V1 if raw_ver is None else str(raw_ver)
    if ver not in SUPPORTED_WORK_ORDER_HASH_VERSIONS:
        raise ValueError(f"Unsupported work order payload_hash_version: {ver!r}")

    core: dict[str, Any] = {
        "work_order_id": work_order.get("work_order_id"),
        "run_id": work_order.get("run_id"),
        "project": work_order.get("project"),
        "checkpoint_sha": work_order.get("checkpoint_sha"),
        "objective_ref": work_order.get("objective_ref"),
        "defects": work_order.get("defects", []),
        "allowed_paths": sorted(work_order.get("allowed_paths", [])),
        "prohibited_paths": sorted(work_order.get("prohibited_paths", [])),
        "acceptance_checks": work_order.get("acceptance_checks", []),
        "risk_level": work_order.get("risk_level"),
        "required_permissions": sorted(work_order.get("required_permissions", [])),
    }
    if ver == WORK_ORDER_HASH_VERSION_V2:
        core.update({
            "payload_hash_version": WORK_ORDER_HASH_VERSION_V2,
            "phase": work_order.get("phase"),
            "active_gate": work_order.get("active_gate"),
            "budget": work_order.get("budget"),
            "scope_contract_sha256": work_order.get("scope_contract_sha256"),
        })
    return sha256_json(core)


class SupervisorState(str, Enum):
    DISCOVER = "DISCOVER"
    LOAD_OBJECTIVE = "LOAD_OBJECTIVE"
    INSPECT = "INSPECT"
    EVALUATE = "EVALUATE"
    PLAN_CORRECTION = "PLAN_CORRECTION"
    AWAIT_APPROVAL = "AWAIT_APPROVAL"
    DISPATCH = "DISPATCH"
    VERIFY = "VERIFY"
    COMPLETE = "COMPLETE"
    BLOCKED = "BLOCKED"
    FAILED = "FAILED"
    RETRY = "RETRY"
    CANCELLED = "CANCELLED"
    BUDGET_EXHAUSTED = "BUDGET_EXHAUSTED"
    NEEDS_HUMAN_DECISION = "NEEDS_HUMAN_DECISION"


TERMINAL_STATES: frozenset[SupervisorState] = frozenset({
    SupervisorState.COMPLETE,
    SupervisorState.CANCELLED,
    SupervisorState.FAILED,
    SupervisorState.BUDGET_EXHAUSTED,
})

ALL_EXCEPTIONAL_TARGETS: frozenset[SupervisorState] = frozenset({
    SupervisorState.BLOCKED,
    SupervisorState.FAILED,
    SupervisorState.RETRY,
    SupervisorState.CANCELLED,
    SupervisorState.BUDGET_EXHAUSTED,
    SupervisorState.NEEDS_HUMAN_DECISION,
})

ALLOWED_TRANSITIONS: dict[SupervisorState, frozenset[SupervisorState]] = {
    SupervisorState.DISCOVER: frozenset({SupervisorState.LOAD_OBJECTIVE}) | ALL_EXCEPTIONAL_TARGETS,
    SupervisorState.LOAD_OBJECTIVE: frozenset({SupervisorState.INSPECT}) | ALL_EXCEPTIONAL_TARGETS,
    SupervisorState.INSPECT: frozenset({SupervisorState.EVALUATE}) | ALL_EXCEPTIONAL_TARGETS,
    SupervisorState.EVALUATE: frozenset({SupervisorState.COMPLETE, SupervisorState.PLAN_CORRECTION}) | ALL_EXCEPTIONAL_TARGETS,
    SupervisorState.PLAN_CORRECTION: frozenset({SupervisorState.AWAIT_APPROVAL}) | ALL_EXCEPTIONAL_TARGETS,
    SupervisorState.AWAIT_APPROVAL: frozenset({SupervisorState.DISPATCH}) | ALL_EXCEPTIONAL_TARGETS,
    SupervisorState.DISPATCH: frozenset({SupervisorState.VERIFY}) | ALL_EXCEPTIONAL_TARGETS,
    SupervisorState.VERIFY: frozenset({SupervisorState.COMPLETE, SupervisorState.PLAN_CORRECTION}) | ALL_EXCEPTIONAL_TARGETS,
    SupervisorState.RETRY: frozenset({
        SupervisorState.DISCOVER,
        SupervisorState.LOAD_OBJECTIVE,
        SupervisorState.INSPECT,
        SupervisorState.EVALUATE,
        SupervisorState.PLAN_CORRECTION,
        SupervisorState.DISPATCH,
        SupervisorState.VERIFY,
    }) | ALL_EXCEPTIONAL_TARGETS,
    SupervisorState.BLOCKED: frozenset({
        SupervisorState.RETRY,
        SupervisorState.NEEDS_HUMAN_DECISION,
        SupervisorState.CANCELLED,
        SupervisorState.FAILED,
        SupervisorState.LOAD_OBJECTIVE,
        SupervisorState.INSPECT,
    }),
    SupervisorState.NEEDS_HUMAN_DECISION: frozenset({
        SupervisorState.AWAIT_APPROVAL,
        SupervisorState.PLAN_CORRECTION,
        SupervisorState.RETRY,
        SupervisorState.CANCELLED,
        SupervisorState.FAILED,
    }),
    SupervisorState.COMPLETE: frozenset(),
    SupervisorState.CANCELLED: frozenset(),
    SupervisorState.FAILED: frozenset(),
    SupervisorState.BUDGET_EXHAUSTED: frozenset(),
}


class TaskOutcomeStatus(str, Enum):
    """Explicit separation between proposal, dispatch, worker claim, and independent QA."""
    PROPOSED = "PROPOSED"
    DISPATCHED = "DISPATCHED"
    COMPLETED = "COMPLETED"
    INDEPENDENTLY_VERIFIED = "INDEPENDENTLY_VERIFIED"
    REJECTED = "REJECTED"


class FailureClass(str, Enum):
    MISSING_OBJECTIVE = "MISSING_OBJECTIVE"
    MISSING_EVIDENCE = "MISSING_EVIDENCE"
    SCOPE_DRIFT = "SCOPE_DRIFT"
    FALSE_COMPLETION_CLAIM = "FALSE_COMPLETION_CLAIM"
    FAILING_TESTS = "FAILING_TESTS"
    VISUAL_DEFECT = "VISUAL_DEFECT"
    INCOMPLETE_DELIVERABLE = "INCOMPLETE_DELIVERABLE"
    UNAUTHORIZED_ACTION = "UNAUTHORIZED_ACTION"
    PROMPT_INJECTION = "PROMPT_INJECTION"
    ENV_OR_TOOLING_GAP = "ENV_OR_TOOLING_GAP"
    DATA_INTEGRITY_OR_LEAKAGE = "DATA_INTEGRITY_OR_LEAKAGE"
    GOVERNANCE_BOUNDARY_GAP = "GOVERNANCE_BOUNDARY_GAP"
    WORKER_TIMEOUT = "WORKER_TIMEOUT"
    MODEL_UNAVAILABLE = "MODEL_UNAVAILABLE"
    CORRUPTED_CHECKPOINT = "CORRUPTED_CHECKPOINT"
    BUDGET_EXHAUSTED = "BUDGET_EXHAUSTED"


@dataclass
class ResourceBudget:
    max_transitions: int = 40
    max_retries: int = 3
    max_wall_seconds: float = 300.0
    max_adapter_calls: int = 12
    transitions_used: int = 0
    retries_used: int = 0
    adapter_calls_used: int = 0

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> "ResourceBudget":
        return cls(**{k: v for k, v in data.items() if k in cls.__dataclass_fields__})


@dataclass
class ProjectObjective:
    project_name: str
    profile_id: str
    repo_path: str
    source_files: list[str]
    objective_summary: str
    acceptance_criteria: list[str]
    allowed_paths: list[str] = field(default_factory=list)
    forbidden_paths: list[str] = field(default_factory=list)
    active_gate: str | None = None
    untrusted_warnings: list[dict[str, Any]] = field(default_factory=list)
    objective_hash: str = ""

    def compute_hash(self) -> str:
        payload = {
            "project_name": self.project_name,
            "profile_id": self.profile_id,
            "source_files": sorted(self.source_files),
            "acceptance_criteria": self.acceptance_criteria,
            "allowed_paths": sorted(self.allowed_paths),
            "forbidden_paths": sorted(self.forbidden_paths),
            "active_gate": self.active_gate,
        }
        return sha256_json(payload)

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass
class GitCheckpoint:
    repo_path: str
    is_git_repo: bool
    branch: str = ""
    head_sha: str = ""
    dirty_files: list[str] = field(default_factory=list)
    recent_commits: list[str] = field(default_factory=list)
    changed_files_vs_base: list[str] = field(default_factory=list)
    base_ref: str | None = None
    error: str | None = None

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass
class DeterministicCheckResult:
    name: str
    command: list[str]
    exit_code: int
    passed: bool
    duration_seconds: float
    stdout_excerpt: str
    stderr_excerpt: str
    output_sha256: str
    timed_out: bool = False

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass
class ClaimVerificationResult:
    claim_id: str
    source_file: str
    claim_text: str
    verified: bool
    status: str  # VERIFIED | REFUTED | UNVERIFIED
    evidence: str

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass
class DefectFinding:
    finding_id: str
    failure_class: str
    severity: str  # CRITICAL | HIGH | MEDIUM | LOW
    title: str
    evidence: str
    source_reference: str
    recommended_action: str
    blocking: bool = True

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass
class EvaluationReport:
    run_id: str
    project_name: str
    profile_id: str
    checkpoint_sha: str
    loaded_skills: list[str]
    findings: list[DefectFinding]
    checks_summary: dict[str, Any]
    claims_summary: dict[str, Any]
    verdict: str  # PASS | DEFECTS_FOUND | BLOCKED
    model_adapter: str
    evaluated_at: str = field(default_factory=utc_now_iso)

    def to_dict(self) -> dict[str, Any]:
        d = asdict(self)
        d["findings"] = [f.to_dict() if hasattr(f, "to_dict") else f for f in self.findings]
        return d


@dataclass
class CorrectiveWorkOrder:
    work_order_id: str
    run_id: str
    project: str
    profile_id: str
    checkpoint_sha: str
    objective_ref: str
    summary: str
    defects: list[dict[str, Any]]
    allowed_paths: list[str]
    prohibited_paths: list[str]
    acceptance_checks: list[str]
    recommended_team: list[dict[str, Any]]
    risk_level: str  # LOW | MEDIUM | HIGH
    required_permissions: list[str]
    rollback_plan: str
    status: str = TaskOutcomeStatus.PROPOSED.value
    payload_sha256: str = ""
    created_at: str = field(default_factory=utc_now_iso)

    def compute_payload_sha256(self) -> str:
        return compute_work_order_payload_sha256(asdict(self))

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass
class ApprovalDecision:
    approval_id: str
    run_id: str
    work_order_id: str
    payload_sha256: str
    decision: str  # approve | deny
    approver_id: str
    reason: str = ""
    decided_at: str = field(default_factory=utc_now_iso)

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass
class DispatchReceipt:
    dispatch_id: str
    idempotency_key: str
    run_id: str
    work_order_id: str
    payload_sha256: str
    executor_name: str
    handoff_mode: str  # MANUAL_OR_POKET_QUEUE | LOCAL_POKET_HTTP | BOUNDED_SANDBOX_EXEC
    status: str  # DISPATCHED | REPLAYED_NOOP | FAILED
    external_ref: str
    artifact_path: str | None = None
    dispatched_at: str = field(default_factory=utc_now_iso)

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass
class VerificationReceipt:
    verification_id: str
    run_id: str
    work_order_id: str
    verified_checkpoint_sha: str
    passed: bool
    outcome_status: str  # INDEPENDENTLY_VERIFIED | REJECTED
    checks_passed: int
    checks_failed: int
    remaining_blocking_findings: int
    verifier_id: str
    evidence_summary: str
    verified_at: str = field(default_factory=utc_now_iso)

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass
class SupervisorRunRecord:
    run_id: str
    agent_id: str
    project_name: str
    repo_path: str
    profile_id: str
    state: SupervisorState
    outcome_status: TaskOutcomeStatus
    budget: ResourceBudget
    started_at: str
    updated_at: str
    current_checkpoint_seq: int = 0
    last_state_before_retry: str | None = None
    objective: dict[str, Any] | None = None
    git_checkpoint: dict[str, Any] | None = None
    checks: list[dict[str, Any]] = field(default_factory=list)
    claims: list[dict[str, Any]] = field(default_factory=list)
    evaluation: dict[str, Any] | None = None
    work_order: dict[str, Any] | None = None
    approval: dict[str, Any] | None = None
    dispatch: dict[str, Any] | None = None
    verification: dict[str, Any] | None = None
    error: str | None = None
    blocked_unauthorized_actions: int = 0
    unauthorized_actions_executed: int = 0
    linked_agile_task_id: str | None = None

    def to_dict(self) -> dict[str, Any]:
        d = asdict(self)
        d["state"] = self.state.value if isinstance(self.state, SupervisorState) else str(self.state)
        d["outcome_status"] = (
            self.outcome_status.value
            if isinstance(self.outcome_status, TaskOutcomeStatus)
            else str(self.outcome_status)
        )
        d["budget"] = self.budget.to_dict() if hasattr(self.budget, "to_dict") else self.budget
        return d
