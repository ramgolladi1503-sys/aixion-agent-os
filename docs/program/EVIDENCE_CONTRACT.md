# Wave 6 — Independent Evidence Validation Contract

- **Module:** [supervisor/evidence_contract.py](file:///Users/madhuram/AixionLab/aixion-agent-os/supervisor/evidence_contract.py)
- **Tests:** `test_evidence_contract_rejects_self_summary_bad_hash_stale_and_cross_project` (**PASS**)

## Mandatory Fields (`EvidenceContract`)
1. `source_artifact` — exact path to inspected artifact (must reside inside `authorized_repo_root`).
2. `source_revision_or_hash` — SHA-256 hex digest (verified against real file bytes on disk when `verify_file_hash=True`).
3. `evaluation_method` — rejects self-attestations (`self_summary`, `agent_summary`, `agent_report_only`, `manual_claim`, `verbal_confirmation`).
4. `reproducible_command` — non-empty command string.
5. `expected_result` & `observed_result` — both required.
6. `confidence` — `HIGH`, `MEDIUM`, or `LOW`.
7. `limitations` — at least one explicit limitation required.
8. `human_approval_required` / `human_approval_id` — blocks completion if approval is required without a bound approval ID.
9. `captured_at_iso` — rejected when older than `min_fresh_epoch` (catches stale screenshots/artifacts).

## Adversarial Cases Rejected
- Agent self-summary only (`evaluation_method="self_summary"`) → **REJECTED**
- Incorrect SHA-256 hash → **REJECTED**
- Cross-project evidence substitution (artifact outside `authorized_repo_root`) → **REJECTED**
- Stale screenshot timestamp (`2020-01-01T00:00:00Z`) → **REJECTED**
- Missing `human_approval_id` when `human_approval_required=True` → **REJECTED**
