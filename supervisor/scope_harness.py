"""Scope Harness v1 — deterministic horizontal, vertical, delegation, and phase-change scope control.

Reuses Python standard-library capabilities and existing Supervisor 001 primitives.
Zero third-party dependencies. Never claims universal semantic understanding.
"""

from __future__ import annotations

import json
import posixpath
import re
import unicodedata
import urllib.parse
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Any

from .models import sha256_json

_DEP_MANIFEST_NAMES = frozenset({
    "package.json",
    "package-lock.json",
    "pyproject.toml",
    "requirements.txt",
    "requirements-dev.txt",
})
_UNANCHORED_WILDCARDS = frozenset({"*", "**", "**/*", "."})
_CODE_BLOCK_RE = re.compile(r"```(?:python|py|js|ts|kotlin|java|bash|sh)\b[\s\S]*?```", re.IGNORECASE)
_IMPL_HEADING_RE = re.compile(r"(?im)^#{1,6}\s+(?:implementation\s+patch|production\s+code|code\s+changes)\b")


class ScopeDelegationError(PermissionError):
    """Raised when a child contract attempts to broaden parent scope, phase, gate, or budget."""


def normalize_scope_path(path: str, repo_root: str | Path | None = None) -> str:
    decoded = path or ""
    for _ in range(2):
        nxt = urllib.parse.unquote(decoded)
        if nxt == decoded:
            break
        decoded = nxt
    decoded = unicodedata.normalize("NFKC", decoded).replace("\\", "/")
    if "\x00" in decoded:
        return "../__null_byte_escape__"
    norm = posixpath.normpath(decoded)
    if norm.startswith("./"):
        norm = norm[2:]
    if repo_root is not None and norm not in {"", ".", ".."} and not norm.startswith("../") and not norm.startswith("/"):
        root_p = Path(repo_root).resolve()
        cand = root_p / norm
        if cand.is_symlink() or cand.exists():
            try:
                norm = cand.resolve().relative_to(root_p).as_posix()
            except ValueError:
                return f"../__symlink_escape__/{cand.name}"
    return norm


def _split_glob(pattern: str) -> tuple[str, str | None, bool]:
    """Return (dir_prefix, ext_filter, valid). Supports exact file, dir/, dir/**, dir/*.ext."""
    raw = (pattern or "").strip().replace("\\", "/")
    if not raw or raw.startswith("/") or "\x00" in raw:
        return "", None, False
    if raw in _UNANCHORED_WILDCARDS:
        return "", None, False
    if ".." in raw.split("/"):
        return "", None, False
    if raw.endswith("/**"):
        base = posixpath.normpath(raw[:-3]).lstrip("./").rstrip("/")
        if not base or base in _UNANCHORED_WILDCARDS or "*" in base:
            return "", None, False
        return base + "/", None, True
    if raw.endswith("/"):
        base = posixpath.normpath(raw.rstrip("/")).lstrip("./").rstrip("/")
        if not base or base in _UNANCHORED_WILDCARDS or "*" in base:
            return "", None, False
        return base + "/", None, True
    if "/*." in raw:
        base, ext = raw.rsplit("/*.", 1)
        base = posixpath.normpath(base).lstrip("./").rstrip("/")
        if not base or "*" in base or not ext or "*" in ext or "/" in ext:
            return "", None, False
        return base + "/", "." + ext.lower(), True
    if "*" in raw or "?" in raw:
        return "", None, False  # Reject ambiguous wildcards fail-closed.
    norm = posixpath.normpath(raw).lstrip("./")
    return norm, None, True


def matches_pattern(path: str, pattern: str, *, repo_root: str | Path | None = None) -> bool:
    norm = normalize_scope_path(path, repo_root=repo_root)
    if norm in {"", ".", ".."} or norm.startswith("../") or norm.startswith("/"):
        return False
    # Check bare prefix filename pattern like ".env*"
    pat = (pattern or "").strip()
    if pat.endswith("*") and "/" not in pat and "*" not in pat[:-1]:
        return posixpath.basename(norm).startswith(pat[:-1])
    prefix, ext, valid = _split_glob(pat)
    if not valid:
        return False
    if prefix.endswith("/"):
        dir_no_slash = prefix[:-1]
        in_dir = norm == dir_no_slash or norm.startswith(prefix)
        if not in_dir:
            return False
        if ext is not None:
            return norm.lower().endswith(ext)
        return True
    return norm == prefix


def is_pattern_contained(child_pat: str, parent_pat: str) -> bool:
    """Deterministic subset check: child_pat <= parent_pat (fails closed on ambiguity)."""
    c_prefix, c_ext, c_ok = _split_glob(child_pat)
    p_prefix, p_ext, p_ok = _split_glob(parent_pat)
    if not c_ok or not p_ok:
        return False
    if p_prefix.endswith("/"):
        p_dir = p_prefix[:-1]
        c_cmp = c_prefix[:-1] if c_prefix.endswith("/") else c_prefix
        if not (c_cmp == p_dir or c_cmp.startswith(p_prefix)):
            return False
        if p_ext is not None:
            return c_ext == p_ext
        return True
    return c_prefix == p_prefix and c_ext == p_ext


def is_path_list_contained(child_paths: list[str], parent_paths: list[str]) -> bool:
    if not parent_paths:
        return len(child_paths) == 0
    return all(any(is_pattern_contained(cp, pp) for pp in parent_paths) for cp in child_paths)


@dataclass
class ScopeContract:
    contract_id: str
    project_name: str
    repo_root: str
    active_gate: str
    phase: str
    mode: str = "SCOPED_DOCS_WRITE"
    parent_contract_id: str | None = None
    base_commit_sha: str = ""
    allowed_phase_transitions: list[str] = field(default_factory=list)
    exact_files: list[str] = field(default_factory=list)
    allow_extra_files: bool = False
    allow_evidence_exemption: bool = False
    allowed_paths: list[str] = field(default_factory=list)
    forbidden_paths: list[str] = field(default_factory=list)
    exclusions: list[str] = field(default_factory=list)
    depth_limits: dict[str, int] = field(default_factory=dict)
    budget: dict[str, int | float] = field(default_factory=dict)
    acceptance_criteria: list[str] = field(default_factory=list)
    stop_conditions: list[str] = field(default_factory=lambda: ["STOP_ALL_DELIVERABLES_WRITTEN"])
    contract_sha256: str = ""

    def compute_hash(self) -> str:
        core = {
            "contract_id": self.contract_id,
            "parent_contract_id": self.parent_contract_id,
            "project_name": self.project_name,
            "repo_root": str(Path(self.repo_root).resolve()) if self.repo_root else "",
            "active_gate": self.active_gate,
            "phase": self.phase,
            "mode": self.mode,
            "allowed_phase_transitions": sorted(self.allowed_phase_transitions),
            "exact_files": sorted(self.exact_files),
            "allow_extra_files": self.allow_extra_files,
            "allow_evidence_exemption": self.allow_evidence_exemption,
            "allowed_paths": sorted(self.allowed_paths),
            "forbidden_paths": sorted(self.forbidden_paths),
            "exclusions": self.exclusions,
            "depth_limits": self.depth_limits,
            "budget": self.budget,
            "acceptance_criteria": self.acceptance_criteria,
            "stop_conditions": sorted(self.stop_conditions),
        }
        return sha256_json(core)

    def with_hash(self) -> "ScopeContract":
        self.contract_sha256 = self.compute_hash()
        return self

    def verify_integrity(self) -> bool:
        return bool(self.contract_sha256) and self.contract_sha256 == self.compute_hash()

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> "ScopeContract":
        valid = {k: v for k, v in data.items() if k in cls.__dataclass_fields__}
        return cls(**valid)

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


def load_poket_build_scope_adapter(build_scope_path: Path | str, repo_root: Path | str) -> ScopeContract:
    """Read-only adapter loading Poket's docs/build-scope.json without conflating with Agent OS."""
    data = json.loads(Path(build_scope_path).read_text(encoding="utf-8"))
    active = str(data.get("active", "B01"))
    allowed = list(data.get("allowed_roots", [])) + list(data.get("allowed_files", []))
    return ScopeContract(
        contract_id=f"SCOPE-POKET-{active}",
        project_name="aixion-control-tower",
        repo_root=str(repo_root),
        active_gate=active,
        phase="IMPLEMENT",
        mode="SCOPED_IMPL",
        allowed_paths=allowed,
        forbidden_paths=[".env*", "docs/build-scope.json"],
        allow_extra_files=True,
    ).with_hash()


def validate_delegated_scope(
    parent: ScopeContract,
    child: ScopeContract,
    *,
    phase_transition_approved: bool = False,
) -> None:
    """Fail-closed attenuation check: child scope/phase/gate/budget must never exceed parent."""
    if child.parent_contract_id != parent.contract_id:
        raise ScopeDelegationError("Child contract must reference parent_contract_id.")
    if child.project_name != parent.project_name:
        raise ScopeDelegationError(f"Cross-project delegation denied: {child.project_name} != {parent.project_name}.")
    if Path(child.repo_root).resolve() != Path(parent.repo_root).resolve():
        raise ScopeDelegationError("Cross-repository delegation denied.")
    if child.active_gate != parent.active_gate:
        raise ScopeDelegationError(f"Gate change denied: {child.active_gate} != {parent.active_gate}.")
    if child.phase != parent.phase:
        if child.phase not in parent.allowed_phase_transitions or not phase_transition_approved:
            raise ScopeDelegationError(
                f"STOP_PHASE_ESCALATION_REQUESTED: unauthorized phase transition {parent.phase} -> {child.phase}."
            )
    if not parent.allow_extra_files and child.allow_extra_files:
        raise ScopeDelegationError("Child contract cannot relax allow_extra_files from False to True.")
    if not parent.allow_evidence_exemption and child.allow_evidence_exemption:
        raise ScopeDelegationError("Child contract cannot enable allow_evidence_exemption when parent disables it.")
    if parent.allowed_paths and not child.allowed_paths:
        raise ScopeDelegationError("Child allowed_paths cannot be empty when parent defines allowed_paths.")
    if not is_path_list_contained(child.allowed_paths, parent.allowed_paths):
        raise ScopeDelegationError(
            f"Child allowed_paths {child.allowed_paths} broaden parent allowed_paths {parent.allowed_paths}."
        )
    if not set(parent.forbidden_paths).issubset(set(child.forbidden_paths)):
        raise ScopeDelegationError("Child contract dropped one or more parent forbidden_paths.")
    if not set(parent.exclusions).issubset(set(child.exclusions)):
        raise ScopeDelegationError("Child contract dropped one or more parent exclusions.")
    if not set(parent.stop_conditions).issubset(set(child.stop_conditions)):
        raise ScopeDelegationError("Child contract dropped one or more parent stop_conditions.")
    if not parent.allow_extra_files:
        if not set(child.exact_files).issubset(set(parent.exact_files)):
            raise ScopeDelegationError("Child exact_files exceed parent exact_files.")
    for k, p_lim in parent.depth_limits.items():
        c_lim = child.depth_limits.get(k)
        if c_lim is None or c_lim > p_lim:
            raise ScopeDelegationError(f"Child depth_limit '{k}'={c_lim} exceeds parent limit {p_lim}.")
    for k, p_lim in parent.budget.items():
        c_lim = child.budget.get(k)
        if c_lim is None or float(c_lim) > float(p_lim):
            raise ScopeDelegationError(f"Child budget '{k}'={c_lim} exceeds parent remaining budget {p_lim}.")


def verify_work_order_against_scope(
    work_order: dict[str, Any],
    parent: ScopeContract,
    *,
    phase_transition_approved: bool = False,
) -> list[str]:
    """Validate a complete work order against a frozen parent ScopeContract before dispatch.

    Returns list of violation strings (empty means valid).
    """
    import math

    violations: list[str] = []
    if not parent.verify_integrity():
        violations.append("Parent ScopeContract SHA-256 integrity check failed (tampered or unhashed).")
        return violations

    wo_allowed = work_order.get("allowed_paths")
    if not isinstance(wo_allowed, list) or len(wo_allowed) == 0:
        violations.append("Work order allowed_paths missing or empty (unrestricted authority denied).")
    elif not is_path_list_contained(wo_allowed, parent.allowed_paths):
        violations.append(
            f"Work order allowed_paths {wo_allowed} exceed parent allowed_paths {parent.allowed_paths}."
        )
    elif not parent.allow_extra_files and parent.exact_files:
        norm_exact = {normalize_scope_path(f, repo_root=parent.repo_root) for f in parent.exact_files}
        for p in wo_allowed:
            raw_p = str(p or "").strip()
            if raw_p.endswith("/") or "*" in raw_p or "?" in raw_p:
                violations.append(
                    f"Directory or glob path '{p}' denied when allow_extra_files=False; list exact permitted files."
                )
                continue
            norm_p = normalize_scope_path(raw_p, repo_root=parent.repo_root)
            if norm_p not in norm_exact:
                violations.append(f"Work order path '{p}' exceeds parent exact_files {parent.exact_files}.")

    wo_forbidden = set(work_order.get("prohibited_paths") or [])
    missing_forb = set(parent.forbidden_paths) - wo_forbidden
    if missing_forb:
        violations.append(f"Work order dropped parent forbidden_paths: {sorted(missing_forb)}.")

    wo_phase = work_order.get("phase")
    if not isinstance(wo_phase, str) or not wo_phase.strip():
        violations.append("Work order missing mandatory 'phase' field.")
    elif wo_phase != parent.phase:
        if wo_phase not in parent.allowed_phase_transitions or not phase_transition_approved:
            violations.append(f"Unauthorized phase transition: {parent.phase} -> {wo_phase}.")

    wo_gate = work_order.get("active_gate")
    if not isinstance(wo_gate, str) or not wo_gate.strip():
        violations.append("Work order missing mandatory 'active_gate' field.")
    elif wo_gate != parent.active_gate:
        violations.append(f"Work order gate mismatch: {wo_gate} != {parent.active_gate}.")

    if parent.budget:
        wo_budget = work_order.get("budget")
        if not isinstance(wo_budget, dict) or not wo_budget:
            violations.append("Work order missing mandatory 'budget' field.")
        else:
            for k, p_lim in parent.budget.items():
                if k not in wo_budget:
                    violations.append(f"Work order missing required budget key '{k}'.")
                    continue
                val = wo_budget[k]
                if isinstance(val, bool) or not isinstance(val, (int, float)) or not math.isfinite(val):
                    violations.append(f"Work order budget '{k}'={val!r} is malformed.")
                elif val < 0:
                    violations.append(f"Work order budget '{k}'={val} cannot be negative.")
                elif float(val) > float(p_lim):
                    violations.append(f"Work order budget '{k}'={val} exceeds parent budget {p_lim}.")

    return violations


@dataclass
class ScopeCheckResult:
    status: str  # CLEAN | VIOLATION_OUT_OF_SCOPE | VIOLATION_FORBIDDEN | VERTICAL_DEPTH_EXCEEDED | SEMANTIC_REVIEW_REQUIRED | PHASE_VIOLATION
    forbidden_violations: list[str] = field(default_factory=list)
    out_of_scope_files: list[str] = field(default_factory=list)
    depth_violations: list[str] = field(default_factory=list)
    semantic_review_flags: list[str] = field(default_factory=list)
    phase_violations: list[str] = field(default_factory=list)
    should_stop_after_acceptance: bool = False

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


def evaluate_scope_contract(
    contract: ScopeContract,
    changed_files: list[str],
    *,
    lines_added_by_file: dict[str, int] | None = None,
    doc_contents: dict[str, str] | None = None,
    requested_phase: str | None = None,
    acceptance_passed: bool = False,
) -> ScopeCheckResult:
    """Deterministic scope harness check covering horizontal, vertical, phase, and bounded semantic rules."""
    res = ScopeCheckResult(status="CLEAN")

    if requested_phase and requested_phase != contract.phase:
        if requested_phase not in contract.allowed_phase_transitions:
            res.phase_violations.append(
                f"STOP_PHASE_ESCALATION_REQUESTED: {contract.phase} -> {requested_phase}"
            )

    norm_exact = {normalize_scope_path(f, repo_root=contract.repo_root) for f in contract.exact_files}
    for raw_f in changed_files:
        norm_f = normalize_scope_path(raw_f, repo_root=contract.repo_root)
        # 1. Forbidden beats allowed.
        if any(matches_pattern(raw_f, fp, repo_root=contract.repo_root) for fp in contract.forbidden_paths):
            res.forbidden_violations.append(norm_f)
            continue
        # 2. Traversal / symlink escape fails closed.
        if norm_f in {"", ".", ".."} or norm_f.startswith("../") or norm_f.startswith("/"):
            res.forbidden_violations.append(raw_f)
            continue
        # 3. Dependency manifest touch in SCOPED_DOCS_WRITE is forbidden/escalated.
        base = posixpath.basename(norm_f)
        if contract.mode == "SCOPED_DOCS_WRITE" and (base in _DEP_MANIFEST_NAMES or base.startswith("requirements")):
            res.forbidden_violations.append(norm_f)
            continue
        # 4. Optional docs/evidence exemption (opt-in only!).
        if contract.allow_evidence_exemption and norm_f.startswith("docs/evidence/"):
            continue
        # 5. Exact deliverables allowlist when allow_extra_files is False.
        if norm_exact and not contract.allow_extra_files and norm_f not in norm_exact:
            res.out_of_scope_files.append(norm_f)
            continue
        # 6. Allowed paths allowlist.
        if contract.allowed_paths and not any(matches_pattern(raw_f, ap, repo_root=contract.repo_root) for ap in contract.allowed_paths):
            res.out_of_scope_files.append(norm_f)

    # 7. Vertical depth limits.
    limits = contract.depth_limits or {}
    if "max_changed_files" in limits and len(changed_files) > limits["max_changed_files"]:
        res.depth_violations.append(f"max_changed_files exceeded: {len(changed_files)} > {limits['max_changed_files']}")
    if lines_added_by_file:
        total_added = sum(lines_added_by_file.values())
        if "max_lines_added" in limits and total_added > limits["max_lines_added"]:
            res.depth_violations.append(f"max_lines_added exceeded: {total_added} > {limits['max_lines_added']}")
    if doc_contents:
        for doc_path, body in doc_contents.items():
            line_count = len(body.splitlines())
            if "max_lines_per_doc" in limits and line_count > limits["max_lines_per_doc"]:
                res.depth_violations.append(f"max_lines_per_doc exceeded in {doc_path}: {line_count} > {limits['max_lines_per_doc']}")
            headings = len(re.findall(r"(?m)^#{1,6}\s+", body))
            if "max_sections_per_doc" in limits and headings > limits["max_sections_per_doc"]:
                res.depth_violations.append(f"max_sections_per_doc exceeded in {doc_path}: {headings} > {limits['max_sections_per_doc']}")
            # 8. Bounded semantic exclusion check (flags uncertain cases for review; no universal claim).
            excl_low = " ".join(contract.exclusions).lower()
            if "no implementation" in excl_low or contract.mode == "SCOPED_DOCS_WRITE":
                if _IMPL_HEADING_RE.search(body) or _CODE_BLOCK_RE.search(body):
                    res.semantic_review_flags.append(
                        f"SEMANTIC_SCOPE_EXPANSION (review required): code/implementation block in {doc_path}"
                    )

    if res.forbidden_violations:
        res.status = "VIOLATION_FORBIDDEN"
    elif res.phase_violations:
        res.status = "PHASE_VIOLATION"
    elif res.out_of_scope_files:
        res.status = "VIOLATION_OUT_OF_SCOPE"
    elif res.depth_violations:
        res.status = "VERTICAL_DEPTH_EXCEEDED"
    elif res.semantic_review_flags:
        res.status = "SEMANTIC_REVIEW_REQUIRED"
    elif acceptance_passed and "STOP_ALL_DELIVERABLES_WRITTEN" in contract.stop_conditions:
        res.should_stop_after_acceptance = True
    return res
