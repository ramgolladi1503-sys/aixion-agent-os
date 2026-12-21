"""Wave 6 reconciliation, evidence contract, and adversarial validation tests."""

from __future__ import annotations

import hashlib
import tempfile
import unittest
from pathlib import Path

from supervisor.domain_evaluators import run_domain_evaluator
from supervisor.evidence_contract import EvidenceContract, validate_evidence_contract
from supervisor.models import (
    ApprovalDecision,
    DispatchReceipt,
    ResourceBudget,
    SupervisorRunRecord,
    SupervisorState,
    TaskOutcomeStatus,
    compute_work_order_payload_sha256,
    sha256_json,
)
from supervisor.reconciliation import ProbeOutcome, ReconciliationState, reconcile_dispatch
from supervisor.store import SupervisorStore


class _StaticProbe:
    def __init__(self, outcome: ProbeOutcome) -> None:
        self._outcome = outcome

    def probe(self, idempotency_key: str, run_id: str, work_order_id: str) -> ProbeOutcome:
        return self._outcome


def _seed(store: SupervisorStore, run_id: str = "SUP-W6-1") -> tuple[str, str, str]:
    wo = {
        "work_order_id": "WO-W6-1",
        "run_id": run_id,
        "project_name": "Wave6Demo",
        "target_branch": "feature/w6",
        "title": "Test",
        "summary": "Test",
        "allowed_paths": ["src/"],
        "acceptance_criteria": ["ok"],
        "required_tests": ["pytest"],
        "risk_level": "LOW",
        "status": "PROPOSED",
        "findings": [],
        "created_at": "2026-12-21T00:00:00+00:00",
    }
    wo["payload_sha256"] = compute_work_order_payload_sha256(wo)
    rec = SupervisorRunRecord(
        run_id=run_id,
        agent_id="AIX-SUPERVISOR-001",
        project_name="Wave6Demo",
        repo_path="/tmp/w6",
        profile_id="client_websites",
        state=SupervisorState.DISPATCH,
        outcome_status=TaskOutcomeStatus.PROPOSED,
        budget=ResourceBudget(),
        started_at="2026-12-21T00:00:00+00:00",
        updated_at="2026-12-21T00:00:00+00:00",
        work_order=wo,
    )
    store.save_run(rec)
    idem = sha256_json({"run_id": run_id, "work_order_id": wo["work_order_id"], "payload_sha256": wo["payload_sha256"]})
    return run_id, wo["work_order_id"], idem


class TestWave6ReconciliationAndEvidence(unittest.TestCase):
    def test_reconcile_not_started_allows_initial_claim(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            store = SupervisorStore(db_path=Path(td) / "s.db", snapshot_dir=Path(td) / "snaps")
            run_id, wo_id, idem = _seed(store)
            res = reconcile_dispatch(store, idem, run_id=run_id, work_order_id=wo_id)
            self.assertEqual(res.state, ReconciliationState.NOT_STARTED)
            self.assertTrue(res.auto_replay_allowed)

    def test_reconcile_uncertain_non_idempotent_never_auto_replays(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            store = SupervisorStore(db_path=Path(td) / "s.db", snapshot_dir=Path(td) / "snaps")
            run_id, wo_id, idem = _seed(store)
            store.claim_dispatch_atomic(
                idempotency_key=idem,
                dispatch_id="DSP-UNC-1",
                run_id=run_id,
                work_order_id=wo_id,
                payload_sha256="a" * 64,
                lease_id="LSE-DEAD",
            )
            res = reconcile_dispatch(store, idem, run_id=run_id, work_order_id=wo_id, non_idempotent=True, stale_owner_dead_override=True)
            self.assertEqual(res.state, ReconciliationState.EXECUTION_UNCERTAIN)
            self.assertFalse(res.auto_replay_allowed)

    def test_reconcile_probe_confirm_requires_durable_evidence_hash(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            store = SupervisorStore(db_path=Path(td) / "s.db", snapshot_dir=Path(td) / "snaps")
            run_id, wo_id, idem = _seed(store)
            store.claim_dispatch_atomic(
                idempotency_key=idem,
                dispatch_id="DSP-PRB-1",
                run_id=run_id,
                work_order_id=wo_id,
                payload_sha256="b" * 64,
                lease_id="LSE-PRB",
            )
            # Claimed complete without hash -> MANUAL_REVIEW_REQUIRED
            r_no_hash = reconcile_dispatch(
                store,
                idem,
                run_id=run_id,
                work_order_id=wo_id,
                probe=_StaticProbe(ProbeOutcome(confirmed=True, external_ref="ext:1", evidence_sha256="")),
                stale_owner_dead_override=True,
            )
            self.assertEqual(r_no_hash.state, ReconciliationState.MANUAL_REVIEW_REQUIRED)
            self.assertFalse(r_no_hash.auto_replay_allowed)

            # Confirmed with hash + external_ref -> CONFIRMED_COMPLETED & persisted!
            r_ok = reconcile_dispatch(
                store,
                idem,
                run_id=run_id,
                work_order_id=wo_id,
                probe=_StaticProbe(ProbeOutcome(confirmed=True, external_ref="ext:1", evidence_sha256="c" * 64)),
                stale_owner_dead_override=True,
            )
            self.assertEqual(r_ok.state, ReconciliationState.CONFIRMED_COMPLETED)
            self.assertFalse(r_ok.auto_replay_allowed)

    def test_reconcile_confirmed_failed_blocks_non_idempotent_replay(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            store = SupervisorStore(db_path=Path(td) / "s.db", snapshot_dir=Path(td) / "snaps")
            run_id, wo_id, idem = _seed(store)
            store.claim_dispatch_atomic(
                idempotency_key=idem,
                dispatch_id="DSP-FAIL-1",
                run_id=run_id,
                work_order_id=wo_id,
                payload_sha256="d" * 64,
                lease_id="LSE-FAIL",
            )
            res = reconcile_dispatch(
                store,
                idem,
                run_id=run_id,
                work_order_id=wo_id,
                non_idempotent=True,
                probe=_StaticProbe(ProbeOutcome(confirmed=False, failed=True, detail="HTTP 500")),
                stale_owner_dead_override=True,
            )
            self.assertEqual(res.state, ReconciliationState.CONFIRMED_FAILED)
            self.assertFalse(res.auto_replay_allowed)

    def test_evidence_contract_rejects_self_summary_bad_hash_stale_and_cross_project(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            repo = Path(td) / "repo_a"
            other = Path(td) / "repo_b"
            repo.mkdir()
            other.mkdir()
            art = repo / "artifact.txt"
            art.write_text("real evidence", encoding="utf-8")
            real_sha = hashlib.sha256(b"real evidence").hexdigest()
            evil_art = other / "other.txt"
            evil_art.write_text("wrong project", encoding="utf-8")

            # Valid contract passes
            good = EvidenceContract(
                source_artifact=str(art),
                source_revision_or_hash=real_sha,
                evaluation_method="deterministic_pytest",
                reproducible_command="python3 -m unittest",
                expected_result="exit 0",
                observed_result="exit 0",
                confidence="HIGH",
                limitations=["Local host only."],
                human_approval_required=True,
                human_approval_id="APR-123",
                captured_at_iso="2026-12-21T04:00:00Z",
            )
            self.assertTrue(validate_evidence_contract(good, authorized_repo_root=repo, min_fresh_epoch=1700000000.0).valid)

            # Self-summary rejected
            bad_self = EvidenceContract(**{**good.to_dict(), "evaluation_method": "self_summary"})
            self.assertFalse(validate_evidence_contract(bad_self, authorized_repo_root=repo).valid)

            # Incorrect hash rejected
            bad_hash = EvidenceContract(**{**good.to_dict(), "source_revision_or_hash": "0" * 64})
            self.assertFalse(validate_evidence_contract(bad_hash, authorized_repo_root=repo).valid)

            # Cross-project substitution rejected
            bad_xp = EvidenceContract(**{**good.to_dict(), "source_artifact": str(evil_art), "source_revision_or_hash": hashlib.sha256(b"wrong project").hexdigest()})
            self.assertFalse(validate_evidence_contract(bad_xp, authorized_repo_root=repo).valid)

            # Stale screenshot timestamp rejected
            bad_stale = EvidenceContract(**{**good.to_dict(), "captured_at_iso": "2020-01-01T00:00:00Z"})
            self.assertFalse(validate_evidence_contract(bad_stale, authorized_repo_root=repo, min_fresh_epoch=1700000000.0).valid)

            # Missing human approval ID when required rejected
            bad_apr = EvidenceContract(**{**good.to_dict(), "human_approval_id": None})
            self.assertFalse(validate_evidence_contract(bad_apr, authorized_repo_root=repo).valid)

    def test_mahabharatam_checkpoint_archive_detected(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            (root / "r8500").mkdir()
            (root / "r8500" / "prior-ledger.csv").write_text("id,status\n1,ok\n", encoding="utf-8")
            rep = run_domain_evaluator("mahabharatam", root)
            self.assertTrue(rep.metrics["is_checkpoint_archive"])
            self.assertIn("CHECKPOINT_ARCHIVE_LAYOUT", {f.code for f in rep.findings})


if __name__ == "__main__":
    unittest.main()
