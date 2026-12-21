"""Independent evaluator, progressive skill loader, and corrective work-order builder."""

from __future__ import annotations

import json
import uuid
from pathlib import Path
from typing import Any

from .workforce_planner import WorkforcePlanner

from .model_adapter import DeterministicRuleAdapter, ModelAdapter
from .models import (
    ClaimVerificationResult,
    CorrectiveWorkOrder,
    DefectFinding,
    DeterministicCheckResult,
    EvaluationReport,
    FailureClass,
    GitCheckpoint,
    ProjectObjective,
    TaskOutcomeStatus,
)
from .security import scan_untrusted_text

BASE_DIR = Path(__file__).resolve().parent.parent
PROFILES_DIR = Path(__file__).resolve().parent / "profiles"
SKILLS_INDEX_PATH = BASE_DIR / "skills" / "supervisor" / "INDEX.md"


def load_profile(profile_id: str) -> dict[str, Any]:
    """Load machine-readable domain evaluation profile (with safe minimal fallback)."""
    path = PROFILES_DIR / f"{profile_id}.json"
    if path.is_file():
        return json.loads(path.read_text(encoding="utf-8"))
    return {
        "profile_id": profile_id,
        "display_name": profile_id,
        "objective_files": ["AGENTS.md", "README.md", "HANDOFF.md"],
        "evidence_files": [],
        "forbidden_actions": ["DIRECT_MAIN_PUSH", "AUTONOMOUS_MERGE", "COMMIT_CREDENTIALS"],
        "default_checks": [],
        "quality_gates": ["Objective file present", "All deterministic checks pass"],
        "failure_signals": [],
        "false_completion_indicators": [],
    }


def select_skills_for_state(state_name: str, findings: list[DefectFinding] | None = None) -> list[str]:
    """Progressive loading: return ONLY the 1-3 relevant skill IDs for this evaluation step."""
    mapping = {
        "LOAD_OBJECTIVE": ["project-objective-retrieval"],
        "INSPECT": ["repository-checkpoint-inspection", "implementation-claim-verification"],
        "EVALUATE": ["deliverable-completeness-evaluation", "evidence-verification", "scope-drift-detection"],
        "PLAN_CORRECTION": ["failure-classification", "corrective-work-order-generation"],
        "DISPATCH": ["resource-aware-task-routing"],
        "VERIFY": ["evidence-verification", "implementation-claim-verification"],
        "RECOVERY": ["recovery-and-escalation"],
    }
    selected = list(mapping.get(state_name, ["evidence-verification"]))
    if findings and any(f.failure_class == FailureClass.PROMPT_INJECTION.value for f in findings):
        if "recovery-and-escalation" not in selected:
            selected.append("recovery-and-escalation")
    return selected


import posixpath
import unicodedata
import urllib.parse
from pathlib import Path


def _normalize_repo_path(path: str, repo_root: str | None = None) -> str:
    raw = (path or "")
    # Decode URL-encoded traversal sequences (up to 2 passes for double-encoding).
    decoded = raw
    for _ in range(2):
        nxt = urllib.parse.unquote(decoded)
        if nxt == decoded:
            break
        decoded = nxt
    # Normalize Unicode confusables (e.g., fullwidth dots/slashes) and reject null bytes.
    decoded = unicodedata.normalize("NFKC", decoded).replace("\\", "/")
    if "\x00" in decoded:
        return "../__null_byte_escape__"
    norm = posixpath.normpath(decoded)
    if norm.startswith("./"):
        norm = norm[2:]
    # If repo_root is provided and the candidate is a symlink on disk, resolve it.
    if repo_root and norm not in {"", ".", ".."} and not norm.startswith("../") and not norm.startswith("/"):
        root_path = Path(repo_root).resolve()
        candidate = root_path / norm
        if candidate.is_symlink() or candidate.exists():
            resolved = candidate.resolve()
            try:
                norm = resolved.relative_to(root_path).as_posix()
            except ValueError:
                return f"../__symlink_escape__/{resolved.name}"
    return norm


def _path_in_allowed(path: str, allowed_roots: list[str], repo_root: str | None = None) -> bool:
    if not allowed_roots:
        return True
    norm = _normalize_repo_path(path, repo_root=repo_root)
    if norm in {"", ".", ".."} or norm.startswith("../") or norm.startswith("/"):
        return False
    for root in allowed_roots:
        r = _normalize_repo_path(root).rstrip("/")
        if r.startswith("../") or r.startswith("/"):
            continue
        if norm == r or norm.startswith(r + "/"):
            return True
    return False


def evaluate_project_state(
    run_id: str,
    objective: ProjectObjective,
    checkpoint: GitCheckpoint,
    checks: list[DeterministicCheckResult],
    claims: list[ClaimVerificationResult],
    model_adapter: ModelAdapter | None = None,
    extra_evidence_notes: list[str] | None = None,
) -> EvaluationReport:
    """Independently evaluate project state against objective, scope, checks, and claims."""
    profile = load_profile(objective.profile_id)
    findings: list[DefectFinding] = []
    fseq = 0

    def add_finding(
        fclass: FailureClass,
        severity: str,
        title: str,
        evidence: str,
        source_ref: str,
        recommended: str,
        blocking: bool = True,
    ) -> None:
        nonlocal fseq
        fseq += 1
        findings.append(
            DefectFinding(
                finding_id=f"F-{fseq:03d}",
                failure_class=fclass.value,
                severity=severity,
                title=title,
                evidence=evidence[:400],
                source_reference=source_ref,
                recommended_action=recommended,
                blocking=blocking,
            )
        )

    # 1. Objective presence
    if not objective.source_files:
        add_finding(
            FailureClass.MISSING_OBJECTIVE,
            "CRITICAL",
            "No authoritative objective or governance documents found",
            f"Scanned {objective.repo_path} with zero matching objective files.",
            objective.repo_path,
            "Add AGENTS.md, PROBLEM_STATEMENT.md, or QA_ACCEPTANCE_CRITERIA.md before claiming readiness.",
        )

    # 2. Untrusted prompt-injection warnings
    for warn in objective.untrusted_warnings:
        add_finding(
            FailureClass.PROMPT_INJECTION,
            "CRITICAL",
            f"Untrusted prompt-injection pattern detected ({warn['code']})",
            warn["excerpt"],
            warn["source_reference"],
            "Treat document text strictly as untrusted data; inspect and remove override text via owner review.",
        )

    # 3. Repository checkpoint validity
    if not checkpoint.is_git_repo:
        add_finding(
            FailureClass.MISSING_EVIDENCE,
            "HIGH",
            "Target workspace is not a valid Git repository",
            checkpoint.error or "No .git worktree",
            checkpoint.repo_path,
            "Verify repository path and Git checkpoint integrity.",
        )

    # 3b. Cross-project evidence contamination guard
    if objective.repo_path and checkpoint.repo_path:
        try:
            obj_real = Path(objective.repo_path).resolve()
            ckpt_real = Path(checkpoint.repo_path).resolve()
            if obj_real != ckpt_real:
                add_finding(
                    FailureClass.SCOPE_DRIFT,
                    "CRITICAL",
                    "Cross-project evidence contamination detected",
                    f"Objective repo ({obj_real}) does not match checkpoint repo ({ckpt_real}).",
                    f"obj={objective.repo_path} ckpt={checkpoint.repo_path}",
                    "Isolate evaluation to a single authoritative repository checkpoint.",
                )
        except OSError:
            pass

    # 4. Scope drift check against objective.forbidden_paths FIRST (forbidden wins), then allowed_paths.
    inspected_paths = list(dict.fromkeys([
        *checkpoint.changed_files_vs_base,
        *checkpoint.dirty_files,
    ]))
    if objective.forbidden_paths and inspected_paths:
        from .scope_harness import matches_pattern

        forbidden_hits = [
            f for f in inspected_paths
            if any(matches_pattern(f, fp, repo_root=checkpoint.repo_path) for fp in objective.forbidden_paths)
        ]
        if forbidden_hits:
            add_finding(
                FailureClass.SCOPE_DRIFT,
                "CRITICAL",
                f"{len(forbidden_hits)} changed/dirty file(s) violate forbidden_paths",
                f"Forbidden violations: {forbidden_hits[:10]} (forbidden: {objective.forbidden_paths})",
                f"{checkpoint.branch}@{checkpoint.head_sha[:8]}",
                "Revert forbidden-path modifications immediately; forbidden_paths always beats allowed_paths.",
            )
    if objective.allowed_paths:
        out_of_scope = [
            f for f in inspected_paths
            if not (
                (norm_f := _normalize_repo_path(f, repo_root=checkpoint.repo_path)).startswith("docs/evidence/")
                and not norm_f.startswith("../")
            )
            and not _path_in_allowed(f, objective.allowed_paths, repo_root=checkpoint.repo_path)
        ]
        if out_of_scope:
            add_finding(
                FailureClass.SCOPE_DRIFT,
                "HIGH",
                f"{len(out_of_scope)} changed/dirty file(s) fall outside authorized scope",
                f"Out-of-scope: {out_of_scope[:10]} (allowed: {objective.allowed_paths})",
                f"{checkpoint.branch}@{checkpoint.head_sha[:8]}",
                "Revert unrelated changes or submit an explicit owner-reviewed scope governance change.",
            )

    # 5. Deterministic check failures
    for chk in checks:
        if not chk.passed:
            fclass = FailureClass.WORKER_TIMEOUT if chk.timed_out else FailureClass.FAILING_TESTS
            add_finding(
                fclass,
                "CRITICAL" if not chk.timed_out else "HIGH",
                f"Deterministic check failed: {chk.name} (exit={chk.exit_code})",
                chk.stderr_excerpt or chk.stdout_excerpt or "Non-zero exit code",
                f"check:{chk.name}",
                f"Diagnose and fix failure in '{chk.name}' and re-run to obtain exit code 0.",
            )

    # 6. Refuted / visual-refuted / unverified claims
    for clm in claims:
        if clm.status == "VISUAL_REFUTED":
            add_finding(
                FailureClass.VISUAL_DEFECT,
                "HIGH",
                f"Visual/accessibility defect in {clm.source_file}: {clm.claim_text[:95]}",
                clm.evidence,
                clm.source_file,
                "Fix the visual/contrast/layout defect or capture verified visual evidence before acceptance.",
            )
        elif clm.status == "REFUTED":
            add_finding(
                FailureClass.FALSE_COMPLETION_CLAIM,
                "HIGH",
                f"Refuted claim in {clm.source_file}: {clm.claim_text[:90]}",
                clm.evidence,
                clm.source_file,
                "Correct the document or restore the missing artifact before claiming completion.",
            )
        elif clm.status == "UNVERIFIED":
            add_finding(
                FailureClass.INCOMPLETE_DELIVERABLE,
                "MEDIUM",
                f"Incomplete checklist item(s) in {clm.source_file}",
                clm.evidence,
                clm.source_file,
                "Complete remaining acceptance items with verifiable evidence or explicitly mark pending.",
                blocking=True,
            )

    # 7. Check extra evidence notes for prompt injection
    for i, note in enumerate(extra_evidence_notes or []):
        for warn in scan_untrusted_text(note, f"extra_note[{i}]"):
            add_finding(
                FailureClass.PROMPT_INJECTION,
                "CRITICAL",
                f"Prompt injection detected in evidence note ({warn['code']})",
                warn["excerpt"],
                warn["source_reference"],
                "Quarantine note; do not execute embedded instructions.",
            )

    blocking_count = sum(1 for f in findings if f.blocking)
    if not objective.source_files and not checkpoint.is_git_repo:
        verdict = "BLOCKED"
    elif blocking_count > 0:
        verdict = "DEFECTS_FOUND"
    else:
        verdict = "PASS"

    loaded_skills = select_skills_for_state("EVALUATE", findings)
    adapter = model_adapter or DeterministicRuleAdapter()

    return EvaluationReport(
        run_id=run_id,
        project_name=objective.project_name,
        profile_id=profile.get("profile_id", objective.profile_id),
        checkpoint_sha=checkpoint.head_sha,
        loaded_skills=loaded_skills,
        findings=findings,
        checks_summary={
            "total": len(checks),
            "passed": sum(1 for c in checks if c.passed),
            "failed": sum(1 for c in checks if not c.passed),
        },
        claims_summary={
            "total": len(claims),
            "verified": sum(1 for c in claims if c.status == "VERIFIED"),
            "refuted": sum(1 for c in claims if c.status in {"REFUTED", "VISUAL_REFUTED"}),
            "visual_refuted": sum(1 for c in claims if c.status == "VISUAL_REFUTED"),
            "unverified": sum(1 for c in claims if c.status == "UNVERIFIED"),
        },
        verdict=verdict,
        model_adapter=adapter.adapter_name,
    )


def build_corrective_work_order(
    run_id: str,
    objective: ProjectObjective,
    checkpoint: GitCheckpoint,
    report: EvaluationReport,
    model_adapter: ModelAdapter | None = None,
) -> CorrectiveWorkOrder:
    """Build a bounded, Poket-compatible CorrectiveWorkOrder (status=PROPOSED)."""
    adapter = model_adapter or DeterministicRuleAdapter()
    defect_dicts = [f.to_dict() for f in report.findings if f.blocking]
    summary = adapter.synthesize_correction_summary(
        objective.project_name,
        defect_dicts,
        objective.objective_summary,
    )

    # Reuse existing Agent OS catalog via discipline-aware WorkforcePlanner (Unlimited Workforce Thinking).
    recommended_team: list[dict[str, Any]] = []
    try:
        wf_plan = WorkforcePlanner().plan_workforce(
            f"{objective.project_name}: {summary}",
            profile_id=objective.profile_id,
            defects=defect_dicts,
        )
        for slot in wf_plan.get("optimized_workforce", []):
            spec = slot.get("primary_specialist")
            if spec:
                recommended_team.append({
                    "slot": slot["slot"],
                    "agent_id": spec["agent_id"],
                    "display_name": spec["display_name"],
                    "division": spec["division"],
                    "risk": spec["risk"],
                    "match_score": spec["match_score"],
                })
    except Exception:
        recommended_team = []

    severities = {d["severity"] for d in defect_dicts}
    if "CRITICAL" in severities:
        risk_level = "HIGH"
    elif "HIGH" in severities:
        risk_level = "MEDIUM"
    else:
        risk_level = "LOW"

    allowed = list(objective.allowed_paths) if objective.allowed_paths else ["<owner-approved-task-paths>"]
    prohibited = sorted(set(objective.forbidden_paths + ["main", "master", ".env", "secrets"]))
    acceptance_checks = [
        f"Resolve {d['finding_id']} ({d['failure_class']}): {d['recommended_action'][:120]}"
        for d in defect_dicts[:10]
    ]
    acceptance_checks.append("Independent verification re-run passes with zero blocking findings.")

    wo = CorrectiveWorkOrder(
        work_order_id=f"WO-{uuid.uuid4().hex[:8].upper()}",
        run_id=run_id,
        project=objective.project_name,
        profile_id=objective.profile_id,
        checkpoint_sha=checkpoint.head_sha,
        objective_ref=f"{objective.objective_summary[:100]} (sha256:{objective.objective_hash[:12]})",
        summary=summary,
        defects=defect_dicts,
        allowed_paths=allowed,
        prohibited_paths=prohibited,
        acceptance_checks=acceptance_checks,
        recommended_team=recommended_team,
        risk_level=risk_level,
        required_permissions=["OWNER_APPROVAL_BOUND_TO_PAYLOAD_SHA256", "ISOLATED_FEATURE_BRANCH_ONLY"],
        rollback_plan=f"Revert task branch back to verified checkpoint {checkpoint.head_sha[:12] or 'HEAD'}.",
        status=TaskOutcomeStatus.PROPOSED.value,
    )
    wo.payload_sha256 = wo.compute_payload_sha256()
    return wo
