"""Deterministic repository, objective, claim, and check inspector."""

from __future__ import annotations

import hashlib
import json
import re
import subprocess
import time
from pathlib import Path
from typing import Any

from .models import (
    ClaimVerificationResult,
    DeterministicCheckResult,
    GitCheckpoint,
    ProjectObjective,
)
from .security import redact_secrets, scan_untrusted_text

OBJECTIVE_CANDIDATE_FILES: tuple[str, ...] = (
    "AGENTS.md",
    "HANDOFF.md",
    "PROBLEM_STATEMENT.md",
    "QA_ACCEPTANCE_CRITERIA.md",
    "OWNER_APPROVAL_CHECKLIST.md",
    "PROJECT_STATUS.md",
    "MASTER_PROJECT_JOURNAL.md",
    "CINEMATIC_STORYBOARD.md",
    "docs/build-scope.json",
    "docs/BUILD_PLAN.md",
    "README.md",
)

_CHECKBOX_UNCHECKED = re.compile(r"^\s*[-*]\s+\[\s\]\s+(.+)$")
_CHECKBOX_CHECKED = re.compile(r"^\s*[-*]\s+\[[xX]\]\s+(.+)$")
_PATH_REF = re.compile(r"`([A-Za-z0-9_./-]+\.(?:py|js|ts|tsx|jsx|json|md|html|css|kt|kts|yaml|yml|png|jpg|webp|svg))`")


def _run_git(repo_path: Path, args: list[str], timeout: float = 15.0) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        ["git", "-C", str(repo_path), *args],
        capture_output=True,
        text=True,
        timeout=timeout,
        shell=False,
        check=False,
    )


def inspect_repository(repo_path: str | Path, base_ref: str | None = None) -> GitCheckpoint:
    root = Path(repo_path).resolve()
    if not root.exists():
        return GitCheckpoint(repo_path=str(root), is_git_repo=False, error="Repository path does not exist.")
    inside = _run_git(root, ["rev-parse", "--is-inside-work-tree"])
    if inside.returncode != 0 or inside.stdout.strip() != "true":
        return GitCheckpoint(repo_path=str(root), is_git_repo=False, error="Directory is not a Git repository.")

    branch = _run_git(root, ["rev-parse", "--abbrev-ref", "HEAD"]).stdout.strip()
    head_sha = _run_git(root, ["rev-parse", "HEAD"]).stdout.strip()
    status_out = _run_git(root, ["status", "--short"]).stdout.splitlines()
    dirty_files = [line[3:].strip() for line in status_out if len(line) > 3]
    log_out = _run_git(root, ["log", "-n", "10", "--oneline"]).stdout.splitlines()

    changed_files: list[str] = []
    if base_ref:
        diff_proc = _run_git(root, ["diff", "--name-only", f"{base_ref}...HEAD"])
        if diff_proc.returncode == 0:
            changed_files = [ln.strip() for ln in diff_proc.stdout.splitlines() if ln.strip()]
    else:
        diff_proc = _run_git(root, ["show", "--name-only", "--pretty=format:", "HEAD"])
        if diff_proc.returncode == 0:
            changed_files = [ln.strip() for ln in diff_proc.stdout.splitlines() if ln.strip()]

    return GitCheckpoint(
        repo_path=str(root),
        is_git_repo=True,
        branch=branch,
        head_sha=head_sha,
        dirty_files=dirty_files,
        recent_commits=log_out,
        changed_files_vs_base=changed_files,
        base_ref=base_ref,
    )


def load_project_objective(
    repo_path: str | Path,
    project_name: str,
    profile_id: str,
    extra_objective_files: list[str] | None = None,
    allowed_paths: list[str] | None = None,
) -> ProjectObjective:
    root = Path(repo_path).resolve()
    candidates = list(OBJECTIVE_CANDIDATE_FILES)
    if extra_objective_files:
        for f in extra_objective_files:
            if f not in candidates:
                candidates.insert(0, f)

    found_files: list[str] = []
    criteria: list[str] = []
    untrusted_warnings: list[dict[str, Any]] = []
    summary_parts: list[str] = []
    active_gate: str | None = None
    inferred_allowed: list[str] = list(allowed_paths or [])

    for rel in candidates:
        path = root / rel
        if not path.is_file() or path.is_symlink():
            continue
        try:
            text = path.read_text(encoding="utf-8", errors="replace")[:40000]
        except OSError:
            continue
        found_files.append(rel)
        untrusted_warnings.extend(scan_untrusted_text(text, rel))

        if rel == "docs/build-scope.json":
            try:
                scope = json.loads(text)
                active_gate = scope.get("active")
                if not inferred_allowed:
                    inferred_allowed.extend(scope.get("allowed_roots", []))
                    inferred_allowed.extend(scope.get("allowed_files", []))
            except json.JSONDecodeError:
                pass
            continue

        for line in text.splitlines():
            stripped = line.strip()
            if not summary_parts and stripped.startswith("# "):
                summary_parts.append(stripped[2:].strip())
            m_chk = _CHECKBOX_UNCHECKED.match(line) or _CHECKBOX_CHECKED.match(line)
            if m_chk and len(criteria) < 40:
                criteria.append(m_chk.group(1).strip()[:160])

    objective_summary = summary_parts[0] if summary_parts else f"Objective loaded for {project_name}"
    obj = ProjectObjective(
        project_name=project_name,
        profile_id=profile_id,
        repo_path=str(root),
        source_files=found_files,
        objective_summary=redact_secrets(objective_summary),
        acceptance_criteria=criteria,
        allowed_paths=inferred_allowed,
        forbidden_paths=[".env", "credentials", "private-key", "broker"],
        active_gate=active_gate,
        untrusted_warnings=untrusted_warnings,
    )
    obj.objective_hash = obj.compute_hash()
    return obj


def verify_claims(repo_path: str | Path, objective: ProjectObjective) -> list[ClaimVerificationResult]:
    """Deterministically verify file references, manifest integrity, and checklist completion claims."""
    root = Path(repo_path).resolve()
    results: list[ClaimVerificationResult] = []
    idx = 0

    # 1. Check referenced files in PROJECT_STATUS / TEST_RESULTS / OWNER_APPROVAL_CHECKLIST / HANDOFF / AGENTS.
    claim_sources = [
        f for f in ("PROJECT_STATUS.md", "TEST_RESULTS.md", "OWNER_APPROVAL_CHECKLIST.md", "QA_ACCEPTANCE_CRITERIA.md", "HANDOFF.md")
        if (root / f).is_file()
    ]
    seen_refs: set[str] = set()
    for rel in claim_sources:
        text = (root / rel).read_text(encoding="utf-8", errors="replace")[:30000]
        # Verify unchecked mandatory checkboxes.
        unchecked = [m.group(1).strip() for line in text.splitlines() if (m := _CHECKBOX_UNCHECKED.match(line))]
        if unchecked:
            idx += 1
            results.append(
                ClaimVerificationResult(
                    claim_id=f"CLM-{idx:03d}",
                    source_file=rel,
                    claim_text=f"{len(unchecked)} unchecked checklist item(s) remain in {rel}",
                    verified=False,
                    status="UNVERIFIED",
                    evidence=f"First unchecked: {unchecked[0][:140]}",
                )
            )
        # Verify referenced local file paths exist when formatted like paths (contain '/' or known root filename).
        for ref in _PATH_REF.findall(text):
            if ref.startswith("http") or ref.startswith("/") or "*" in ref or "<" in ref:
                continue
            if ref in seen_refs:
                continue
            seen_refs.add(ref)
            if len(seen_refs) > 25:
                break
            target = root / ref
            if target.exists():
                idx += 1
                results.append(
                    ClaimVerificationResult(
                        claim_id=f"CLM-{idx:03d}",
                        source_file=rel,
                        claim_text=f"Referenced artifact exists: {ref}",
                        verified=True,
                        status="VERIFIED",
                        evidence=f"Found at {ref}",
                    )
                )
            elif "/" in ref and not ref.startswith(("docs/evidence/B02", "docs/evidence/B03", "docs/evidence/B04")):
                idx += 1
                results.append(
                    ClaimVerificationResult(
                        claim_id=f"CLM-{idx:03d}",
                        source_file=rel,
                        claim_text=f"Referenced artifact exists: {ref}",
                        verified=False,
                        status="REFUTED",
                        evidence=f"Missing path on disk: {ref}",
                    )
                )

    # 2. Check JSON manifests for validity.
    for json_name in ("ASSET_MANIFEST.json", "docs/build-scope.json", "booking.config.json", "package.json"):
        p = root / json_name
        if not p.is_file():
            continue
        idx += 1
        try:
            parsed = json.loads(p.read_text(encoding="utf-8"))
            detail = f"Valid JSON ({type(parsed).__name__}, keys={len(parsed) if isinstance(parsed, dict) else len(parsed)})"
            results.append(
                ClaimVerificationResult(
                    claim_id=f"CLM-{idx:03d}",
                    source_file=json_name,
                    claim_text=f"Manifest {json_name} is valid JSON",
                    verified=True,
                    status="VERIFIED",
                    evidence=detail,
                )
            )
        except json.JSONDecodeError as exc:
            results.append(
                ClaimVerificationResult(
                    claim_id=f"CLM-{idx:03d}",
                    source_file=json_name,
                    claim_text=f"Manifest {json_name} is valid JSON",
                    verified=False,
                    status="REFUTED",
                    evidence=f"JSON parse error: {exc}",
                )
            )

    return results


def run_deterministic_checks(
    repo_path: str | Path,
    checks: list[tuple[str, list[str]]],
    timeout_seconds: float = 60.0,
) -> list[DeterministicCheckResult]:
    """Run bounded deterministic checks with shell=False and SHA-256 output hashing."""
    root = Path(repo_path).resolve()
    results: list[DeterministicCheckResult] = []
    for name, command in checks:
        start = time.monotonic()
        timed_out = False
        try:
            proc = subprocess.run(
                command,
                cwd=str(root),
                capture_output=True,
                text=True,
                timeout=timeout_seconds,
                shell=False,
                check=False,
            )
            exit_code = proc.returncode
            stdout = proc.stdout or ""
            stderr = proc.stderr or ""
        except subprocess.TimeoutExpired as exc:
            timed_out = True
            exit_code = 124
            stdout = (exc.stdout or "") if isinstance(exc.stdout, str) else ""
            stderr = f"Timed out after {timeout_seconds}s"
        except FileNotFoundError as exc:
            exit_code = 127
            stdout = ""
            stderr = f"Executable not found: {exc}"
        duration = round(time.monotonic() - start, 3)
        digest = hashlib.sha256((stdout + "\n" + stderr).encode("utf-8", errors="replace")).hexdigest()
        results.append(
            DeterministicCheckResult(
                name=name,
                command=command,
                exit_code=exit_code,
                passed=(exit_code == 0 and not timed_out),
                duration_seconds=duration,
                stdout_excerpt=redact_secrets(stdout[-800:]),
                stderr_excerpt=redact_secrets(stderr[-800:]),
                output_sha256=digest,
                timed_out=timed_out,
            )
        )
    return results
