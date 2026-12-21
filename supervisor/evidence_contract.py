"""Independent evidence validation contract for AIX-SUPERVISOR-001 (Wave 6 Track C).

Prevents agents from declaring completion based solely on self-authored summaries,
substituted artifacts, incorrect SHA-256 hashes, stale timestamps, or cross-project files.
"""

from __future__ import annotations

import hashlib
import re
from dataclasses import asdict, dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

_DISALLOWED_SELF_METHODS = frozenset({
    "self_summary",
    "agent_summary",
    "agent_report_only",
    "manual_claim",
    "verbal_confirmation",
    "none",
    "",
})

_HEX_SHA_RE = re.compile(r"^[0-9a-fA-F]{7,64}$")


@dataclass
class EvidenceContract:
    source_artifact: str
    source_revision_or_hash: str
    evaluation_method: str
    reproducible_command: str
    expected_result: str
    observed_result: str
    confidence: str  # HIGH | MEDIUM | LOW
    limitations: list[str] = field(default_factory=list)
    human_approval_required: bool = False
    human_approval_id: str | None = None
    captured_at_iso: str | None = None

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass
class EvidenceValidationResult:
    valid: bool
    reasons: list[str] = field(default_factory=list)
    computed_sha256: str | None = None

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


def _sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as fh:
        for chunk in iter(lambda: fh.read(65536), b""):
            h.update(chunk)
    return h.hexdigest()


def validate_evidence_contract(
    contract: EvidenceContract,
    *,
    authorized_repo_root: Path | str | None = None,
    min_fresh_epoch: float | None = None,
    verify_file_hash: bool = True,
) -> EvidenceValidationResult:
    """Validate an EvidenceContract fail-closed before accepting a completion claim."""
    reasons: list[str] = []
    computed_sha: str | None = None

    if not contract.source_artifact or not contract.source_artifact.strip():
        reasons.append("Missing source_artifact.")
    if not contract.source_revision_or_hash or not contract.source_revision_or_hash.strip():
        reasons.append("Missing source_revision_or_hash.")
    if contract.evaluation_method.strip().lower() in _DISALLOWED_SELF_METHODS:
        reasons.append(f"Disallowed self-attestation evaluation_method: '{contract.evaluation_method}'.")
    if not contract.reproducible_command or not contract.reproducible_command.strip():
        reasons.append("Missing reproducible_command.")
    if not contract.expected_result or not contract.expected_result.strip():
        reasons.append("Missing expected_result.")
    if not contract.observed_result or not contract.observed_result.strip():
        reasons.append("Missing observed_result.")
    if contract.confidence.strip().upper() not in {"HIGH", "MEDIUM", "LOW"}:
        reasons.append(f"Invalid confidence level: '{contract.confidence}'.")
    if not contract.limitations:
        reasons.append("Evidence contract must explicitly state at least one limitation.")
    if contract.human_approval_required and not (contract.human_approval_id and contract.human_approval_id.strip()):
        reasons.append("Human approval is required for this claim, but human_approval_id is missing.")

    artifact_path = Path(contract.source_artifact) if contract.source_artifact else None
    if artifact_path is not None:
        if authorized_repo_root is not None:
            root_real = Path(authorized_repo_root).resolve()
            try:
                art_real = artifact_path.resolve()
                art_real.relative_to(root_real)
            except (ValueError, OSError):
                reasons.append(
                    f"Cross-project or out-of-root evidence substitution rejected: {contract.source_artifact}"
                )
        if verify_file_hash and artifact_path.exists() and artifact_path.is_file():
            computed_sha = _sha256_file(artifact_path)
            claimed = contract.source_revision_or_hash.strip().lower()
            if claimed.startswith("sha256:"):
                claimed = claimed[7:]
            if _HEX_SHA_RE.fullmatch(claimed):
                if len(claimed) == 64 and computed_sha != claimed:
                    reasons.append(
                        f"Artifact SHA-256 mismatch: expected {claimed[:12]}, got {computed_sha[:12]}."
                    )
                elif len(claimed) < 64 and not computed_sha.startswith(claimed):
                    reasons.append(
                        f"Artifact SHA-256 prefix mismatch: expected {claimed}, got {computed_sha[:len(claimed)]}."
                    )
            else:
                reasons.append(f"source_revision_or_hash is not a valid hex digest/SHA: '{contract.source_revision_or_hash}'.")
        elif verify_file_hash and artifact_path.is_absolute() and not artifact_path.exists():
            reasons.append(f"Referenced source artifact does not exist on disk: {contract.source_artifact}")

    if min_fresh_epoch is not None and contract.captured_at_iso:
        try:
            dt = datetime.fromisoformat(contract.captured_at_iso.replace("Z", "+00:00"))
            if dt.tzinfo is None:
                dt = dt.replace(tzinfo=timezone.utc)
            if dt.timestamp() < min_fresh_epoch:
                reasons.append(
                    f"Stale evidence artifact: captured_at={contract.captured_at_iso} predates minimum freshness cutoff."
                )
        except ValueError:
            reasons.append(f"Invalid captured_at_iso timestamp: '{contract.captured_at_iso}'.")

    return EvidenceValidationResult(
        valid=(len(reasons) == 0),
        reasons=reasons,
        computed_sha256=computed_sha,
    )
