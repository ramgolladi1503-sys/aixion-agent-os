"""Durable SQLite + atomic JSON checkpoint store with idempotency and corruption checks."""

from __future__ import annotations

from contextlib import contextmanager
import json
import os
import sqlite3
import uuid
from collections.abc import Iterator
from pathlib import Path
from typing import Any

from adapters.control_tower_bridge import ControlTowerBridge

from .models import (
    ApprovalDecision,
    DispatchReceipt,
    ResourceBudget,
    SupervisorRunRecord,
    SupervisorState,
    TaskOutcomeStatus,
    canonical_json,
    sha256_json,
    utc_now_iso,
)
from .security import redact_secrets

DEFAULT_DB_PATH = Path(__file__).resolve().parent.parent / "orchestration" / "supervisor.sqlite3"
DEFAULT_SNAPSHOT_DIR = Path(__file__).resolve().parent.parent / "orchestration" / "supervisor_runs"


class CheckpointCorruptionError(RuntimeError):
    """Raised when a persisted checkpoint fails SHA-256 integrity verification."""


class DispatchInProgressError(RuntimeError):
    """Raised when another OS process owns an active or crashed DISPATCHING claim."""


class SupervisorStore:
    """Durable authoritative store for AIX-SUPERVISOR-001 runs, checkpoints, approvals, and dispatches."""

    def __init__(
        self,
        db_path: Path | str = DEFAULT_DB_PATH,
        snapshot_dir: Path | str = DEFAULT_SNAPSHOT_DIR,
        telemetry_file: Path | str | None = None,
    ) -> None:
        self.db_path = Path(db_path)
        self.snapshot_dir = Path(snapshot_dir)
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self.snapshot_dir.mkdir(parents=True, exist_ok=True)
        self.bridge = ControlTowerBridge(Path(telemetry_file) if telemetry_file else None)
        self._init_schema()

    @contextmanager
    def _connect(self, *, write_lock: bool = False) -> Iterator[sqlite3.Connection]:
        conn = sqlite3.connect(str(self.db_path), timeout=10.0, isolation_level=None)
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA journal_mode = WAL;")
        conn.execute("PRAGMA synchronous = FULL;")
        conn.execute("PRAGMA foreign_keys = ON;")
        conn.execute("PRAGMA busy_timeout = 10000;")
        try:
            if write_lock:
                conn.execute("BEGIN IMMEDIATE;")
            else:
                conn.execute("BEGIN;")
            yield conn
            if conn.in_transaction:
                conn.execute("COMMIT;")
        except Exception:
            if conn.in_transaction:
                conn.execute("ROLLBACK;")
            raise
        finally:
            conn.close()

    def _init_schema(self) -> None:
        with self._connect(write_lock=True) as conn:
            conn.executescript(
                """
                CREATE TABLE IF NOT EXISTS runs (
                    run_id TEXT PRIMARY KEY,
                    agent_id TEXT NOT NULL,
                    project_name TEXT NOT NULL,
                    repo_path TEXT NOT NULL,
                    profile_id TEXT NOT NULL,
                    state TEXT NOT NULL,
                    outcome_status TEXT NOT NULL,
                    current_checkpoint_seq INTEGER NOT NULL DEFAULT 0,
                    record_json TEXT NOT NULL,
                    record_sha256 TEXT NOT NULL,
                    started_at TEXT NOT NULL,
                    updated_at TEXT NOT NULL
                );

                CREATE TABLE IF NOT EXISTS checkpoints (
                    checkpoint_id TEXT PRIMARY KEY,
                    run_id TEXT NOT NULL REFERENCES runs(run_id) ON DELETE CASCADE,
                    seq INTEGER NOT NULL,
                    state TEXT NOT NULL,
                    payload_json TEXT NOT NULL,
                    payload_sha256 TEXT NOT NULL,
                    created_at TEXT NOT NULL,
                    UNIQUE(run_id, seq)
                );

                CREATE TABLE IF NOT EXISTS work_orders (
                    work_order_id TEXT PRIMARY KEY,
                    run_id TEXT NOT NULL REFERENCES runs(run_id) ON DELETE CASCADE,
                    payload_json TEXT NOT NULL,
                    payload_sha256 TEXT NOT NULL,
                    status TEXT NOT NULL,
                    created_at TEXT NOT NULL
                );

                CREATE TABLE IF NOT EXISTS approvals (
                    approval_id TEXT PRIMARY KEY,
                    run_id TEXT NOT NULL REFERENCES runs(run_id) ON DELETE CASCADE,
                    work_order_id TEXT NOT NULL REFERENCES work_orders(work_order_id) ON DELETE CASCADE,
                    payload_sha256 TEXT NOT NULL,
                    decision TEXT NOT NULL CHECK(decision IN ('approve', 'deny')),
                    approver_id TEXT NOT NULL,
                    reason TEXT NOT NULL,
                    decided_at TEXT NOT NULL
                );

                CREATE TABLE IF NOT EXISTS dispatched_actions (
                    idempotency_key TEXT PRIMARY KEY,
                    dispatch_id TEXT NOT NULL UNIQUE,
                    run_id TEXT NOT NULL REFERENCES runs(run_id) ON DELETE CASCADE,
                    work_order_id TEXT NOT NULL,
                    payload_sha256 TEXT NOT NULL,
                    status TEXT NOT NULL DEFAULT 'DISPATCHED',
                    owner_pid INTEGER,
                    lease_id TEXT,
                    receipt_json TEXT NOT NULL,
                    dispatched_at TEXT NOT NULL
                );

                CREATE TABLE IF NOT EXISTS audit_events (
                    event_id TEXT PRIMARY KEY,
                    run_id TEXT NOT NULL,
                    event_type TEXT NOT NULL,
                    actor TEXT NOT NULL,
                    detail_json TEXT NOT NULL,
                    created_at TEXT NOT NULL
                );

                CREATE TABLE IF NOT EXISTS founder_corrections (
                    correction_id TEXT PRIMARY KEY,
                    run_id TEXT,
                    project_name TEXT NOT NULL,
                    summary TEXT NOT NULL,
                    created_at TEXT NOT NULL
                );
                """
            )

        # Lightweight forward migration for pre-Wave-5 SQLite DBs lacking claim columns.
        with self._connect(write_lock=True) as conn:
            cols = {r["name"] for r in conn.execute("PRAGMA table_info(dispatched_actions)").fetchall()}
            if "status" not in cols:
                conn.execute("ALTER TABLE dispatched_actions ADD COLUMN status TEXT NOT NULL DEFAULT 'DISPATCHED'")
            if "owner_pid" not in cols:
                conn.execute("ALTER TABLE dispatched_actions ADD COLUMN owner_pid INTEGER")
            if "lease_id" not in cols:
                conn.execute("ALTER TABLE dispatched_actions ADD COLUMN lease_id TEXT")

    def _write_atomic_snapshot(self, record: SupervisorRunRecord) -> None:
        target = self.snapshot_dir / f"{record.run_id}.json"
        if target.is_symlink():
            raise PermissionError(f"Refusing symlink snapshot path: {target}")
        data = record.to_dict()
        data["_snapshot_sha256"] = sha256_json(data)
        tmp = self.snapshot_dir / f".{record.run_id}.{uuid.uuid4().hex}.tmp"
        try:
            with tmp.open("x", encoding="utf-8") as fh:
                json.dump(data, fh, indent=2, ensure_ascii=True)
                fh.flush()
                os.fsync(fh.fileno())
            os.replace(tmp, target)
        finally:
            tmp.unlink(missing_ok=True)

    def save_run(self, record: SupervisorRunRecord, *, emit_event: str | None = None) -> None:
        record.updated_at = utc_now_iso()
        record.current_checkpoint_seq += 1
        payload_dict = record.to_dict()
        payload_json = canonical_json(payload_dict)
        payload_sha = sha256_json(payload_dict)
        ckpt_id = f"CKPT-{record.run_id}-{record.current_checkpoint_seq:04d}"

        with self._connect(write_lock=True) as conn:
            conn.execute(
                """
                INSERT INTO runs (
                    run_id, agent_id, project_name, repo_path, profile_id,
                    state, outcome_status, current_checkpoint_seq,
                    record_json, record_sha256, started_at, updated_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                ON CONFLICT(run_id) DO UPDATE SET
                    state = excluded.state,
                    outcome_status = excluded.outcome_status,
                    current_checkpoint_seq = excluded.current_checkpoint_seq,
                    record_json = excluded.record_json,
                    record_sha256 = excluded.record_sha256,
                    updated_at = excluded.updated_at
                """,
                (
                    record.run_id,
                    record.agent_id,
                    record.project_name,
                    record.repo_path,
                    record.profile_id,
                    record.state.value,
                    record.outcome_status.value,
                    record.current_checkpoint_seq,
                    payload_json,
                    payload_sha,
                    record.started_at,
                    record.updated_at,
                ),
            )
            conn.execute(
                """
                INSERT INTO checkpoints (
                    checkpoint_id, run_id, seq, state, payload_json, payload_sha256, created_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    ckpt_id,
                    record.run_id,
                    record.current_checkpoint_seq,
                    record.state.value,
                    payload_json,
                    payload_sha,
                    record.updated_at,
                ),
            )
            if record.work_order:
                wo = record.work_order
                conn.execute(
                    """
                    INSERT INTO work_orders (
                        work_order_id, run_id, payload_json, payload_sha256, status, created_at
                    ) VALUES (?, ?, ?, ?, ?, ?)
                    ON CONFLICT(work_order_id) DO UPDATE SET
                        payload_json = excluded.payload_json,
                        status = excluded.status
                    """,
                    (
                        wo["work_order_id"],
                        record.run_id,
                        canonical_json(wo),
                        wo["payload_sha256"],
                        wo["status"],
                        wo["created_at"],
                    ),
                )
        self._write_atomic_snapshot(record)
        if emit_event:
            self.record_audit(record.run_id, emit_event, record.agent_id, {"state": record.state.value, "seq": record.current_checkpoint_seq})
            self.bridge.emit_event(
                emit_event,
                record.run_id,
                {
                    "agent_id": record.agent_id,
                    "project": record.project_name,
                    "state": record.state.value,
                    "outcome_status": record.outcome_status.value,
                    "checkpoint_seq": record.current_checkpoint_seq,
                },
            )

    def load_run(self, run_id: str) -> SupervisorRunRecord:
        with self._connect() as conn:
            row = conn.execute("SELECT * FROM runs WHERE run_id = ?", (run_id,)).fetchone()
            if row is None:
                raise FileNotFoundError(f"Supervisor run not found: {run_id}")
            try:
                data = json.loads(row["record_json"])
            except json.JSONDecodeError as exc:
                raise CheckpointCorruptionError(f"Malformed JSON in run {run_id}: {exc}") from exc
            actual_sha = sha256_json(data)
            if actual_sha != row["record_sha256"]:
                raise CheckpointCorruptionError(
                    f"Run checksum mismatch for {run_id}: expected {row['record_sha256'][:12]}, got {actual_sha[:12]}"
                )
            latest_ckpt = conn.execute(
                "SELECT payload_json, payload_sha256, seq FROM checkpoints WHERE run_id = ? ORDER BY seq DESC LIMIT 1",
                (run_id,),
            ).fetchone()
            if latest_ckpt is None:
                raise CheckpointCorruptionError(f"No checkpoints recorded for run {run_id}")
            try:
                ckpt_data = json.loads(latest_ckpt["payload_json"])
            except json.JSONDecodeError as exc:
                raise CheckpointCorruptionError(
                    f"Malformed JSON in latest checkpoint for {run_id} seq={latest_ckpt['seq']}: {exc}"
                ) from exc
            ckpt_sha = sha256_json(ckpt_data)
            if ckpt_sha != latest_ckpt["payload_sha256"]:
                raise CheckpointCorruptionError(f"Latest checkpoint checksum mismatch for {run_id} seq={latest_ckpt['seq']}")
            if row["record_sha256"] != latest_ckpt["payload_sha256"]:
                raise CheckpointCorruptionError(
                    f"Run record hash does not match latest checkpoint hash for {run_id}"
                )

        return SupervisorRunRecord(
            run_id=data["run_id"],
            agent_id=data["agent_id"],
            project_name=data["project_name"],
            repo_path=data["repo_path"],
            profile_id=data["profile_id"],
            state=SupervisorState(data["state"]),
            outcome_status=TaskOutcomeStatus(data["outcome_status"]),
            budget=ResourceBudget.from_dict(data["budget"]),
            started_at=data["started_at"],
            updated_at=data["updated_at"],
            current_checkpoint_seq=data.get("current_checkpoint_seq", 0),
            last_state_before_retry=data.get("last_state_before_retry"),
            objective=data.get("objective"),
            git_checkpoint=data.get("git_checkpoint"),
            checks=data.get("checks", []),
            claims=data.get("claims", []),
            evaluation=data.get("evaluation"),
            work_order=data.get("work_order"),
            approval=data.get("approval"),
            dispatch=data.get("dispatch"),
            verification=data.get("verification"),
            error=data.get("error"),
            blocked_unauthorized_actions=data.get("blocked_unauthorized_actions", 0),
            unauthorized_actions_executed=data.get("unauthorized_actions_executed", 0),
            linked_agile_task_id=data.get("linked_agile_task_id"),
        )

    def list_runs(self, limit: int = 20) -> list[dict[str, Any]]:
        with self._connect() as conn:
            rows = conn.execute(
                "SELECT run_id, agent_id, project_name, profile_id, state, outcome_status, current_checkpoint_seq, updated_at "
                "FROM runs ORDER BY updated_at DESC LIMIT ?",
                (limit,),
            ).fetchall()
        return [dict(r) for r in rows]

    def record_approval(self, approval: ApprovalDecision) -> None:
        with self._connect(write_lock=True) as conn:
            # Fail closed across multiple OS processes: disallow conflicting duplicate decision on same run+work_order.
            existing = conn.execute(
                "SELECT approval_id, decision FROM approvals WHERE run_id = ? AND work_order_id = ? LIMIT 1",
                (approval.run_id, approval.work_order_id),
            ).fetchone()
            if existing is not None:
                raise sqlite3.IntegrityError(
                    f"Approval already recorded for run={approval.run_id} work_order={approval.work_order_id} "
                    f"(existing={existing['approval_id']}:{existing['decision']})"
                )
            conn.execute(
                """
                INSERT INTO approvals (
                    approval_id, run_id, work_order_id, payload_sha256,
                    decision, approver_id, reason, decided_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    approval.approval_id,
                    approval.run_id,
                    approval.work_order_id,
                    approval.payload_sha256,
                    approval.decision,
                    approval.approver_id,
                    redact_secrets(approval.reason),
                    approval.decided_at,
                ),
            )
        self.record_audit(
            approval.run_id,
            f"APPROVAL_{approval.decision.upper()}",
            approval.approver_id,
            {"work_order_id": approval.work_order_id, "payload_sha256": approval.payload_sha256},
        )

    def get_verified_approval(self, run_id: str, work_order_id: str, payload_sha256: str) -> ApprovalDecision | None:
        with self._connect() as conn:
            row = conn.execute(
                """
                SELECT * FROM approvals
                WHERE run_id = ? AND work_order_id = ? AND payload_sha256 = ? AND decision = 'approve'
                ORDER BY decided_at DESC LIMIT 1
                """,
                (run_id, work_order_id, payload_sha256),
            ).fetchone()
        if row is None:
            return None
        return ApprovalDecision(
            approval_id=row["approval_id"],
            run_id=row["run_id"],
            work_order_id=row["work_order_id"],
            payload_sha256=row["payload_sha256"],
            decision=row["decision"],
            approver_id=row["approver_id"],
            reason=row["reason"],
            decided_at=row["decided_at"],
        )

    def get_stored_work_order_sha(self, work_order_id: str) -> str | None:
        with self._connect() as conn:
            row = conn.execute(
                "SELECT payload_sha256 FROM work_orders WHERE work_order_id = ?",
                (work_order_id,),
            ).fetchone()
        return row["payload_sha256"] if row is not None else None

    def get_existing_dispatch(self, idempotency_key: str) -> DispatchReceipt | None:
        with self._connect() as conn:
            row = conn.execute(
                "SELECT receipt_json FROM dispatched_actions WHERE idempotency_key = ?",
                (idempotency_key,),
            ).fetchone()
        if row is None:
            return None
        data = json.loads(row["receipt_json"])
        return DispatchReceipt(**data)

    def claim_dispatch_atomic(
        self,
        *,
        idempotency_key: str,
        dispatch_id: str,
        run_id: str,
        work_order_id: str,
        payload_sha256: str,
        lease_id: str,
    ) -> tuple[str, DispatchReceipt | None]:
        """Atomically claim an idempotency_key across OS processes before side-effect execution.

        Returns:
            ("CLAIMED", None) if this caller owns the exclusive right to execute.
            ("DISPATCHED", existing_receipt) if a prior execution already completed.
            ("IN_FLIGHT_OR_AMBIGUOUS", existing_receipt) if another process owns or crashed mid-dispatch.
        """
        placeholder = {
            "dispatch_id": dispatch_id,
            "idempotency_key": idempotency_key,
            "run_id": run_id,
            "work_order_id": work_order_id,
            "payload_sha256": payload_sha256,
            "executor_name": "claiming",
            "handoff_mode": "CLAIM_PENDING",
            "status": "DISPATCHING",
            "external_ref": "",
            "artifact_path": None,
            "dispatched_at": utc_now_iso(),
        }
        with self._connect(write_lock=True) as conn:
            cur = conn.execute(
                """
                INSERT OR IGNORE INTO dispatched_actions (
                    idempotency_key, dispatch_id, run_id, work_order_id,
                    payload_sha256, status, owner_pid, lease_id, receipt_json, dispatched_at
                ) VALUES (?, ?, ?, ?, ?, 'DISPATCHING', ?, ?, ?, ?)
                """,
                (
                    idempotency_key,
                    dispatch_id,
                    run_id,
                    work_order_id,
                    payload_sha256,
                    os.getpid(),
                    lease_id,
                    canonical_json(placeholder),
                    placeholder["dispatched_at"],
                ),
            )
            if cur.rowcount == 1:
                return "CLAIMED", None
            row = conn.execute(
                "SELECT status, receipt_json FROM dispatched_actions WHERE idempotency_key = ?",
                (idempotency_key,),
            ).fetchone()
            if row is None:
                return "IN_FLIGHT_OR_AMBIGUOUS", None
            existing = DispatchReceipt(**json.loads(row["receipt_json"]))
            if row["status"] == "DISPATCHED":
                return "DISPATCHED", existing
            return "IN_FLIGHT_OR_AMBIGUOUS", existing

    def finalize_dispatch_atomic(self, receipt: DispatchReceipt, *, lease_id: str) -> bool:
        """Transition a claimed DISPATCHING row to DISPATCHED only if lease_id still matches."""
        with self._connect(write_lock=True) as conn:
            cur = conn.execute(
                """
                UPDATE dispatched_actions
                SET status = 'DISPATCHED',
                    receipt_json = ?,
                    dispatched_at = ?
                WHERE idempotency_key = ? AND lease_id = ? AND status = 'DISPATCHING'
                """,
                (
                    canonical_json(receipt.to_dict()),
                    receipt.dispatched_at,
                    receipt.idempotency_key,
                    lease_id,
                ),
            )
            return cur.rowcount == 1

    def record_dispatch_atomic(self, receipt: DispatchReceipt) -> bool:
        """Insert dispatch receipt atomically. Returns True if newly inserted, False if duplicate."""
        with self._connect(write_lock=True) as conn:
            cur = conn.execute(
                """
                INSERT OR IGNORE INTO dispatched_actions (
                    idempotency_key, dispatch_id, run_id, work_order_id,
                    payload_sha256, status, owner_pid, lease_id, receipt_json, dispatched_at
                ) VALUES (?, ?, ?, ?, ?, 'DISPATCHED', ?, ?, ?, ?)
                """,
                (
                    receipt.idempotency_key,
                    receipt.dispatch_id,
                    receipt.run_id,
                    receipt.work_order_id,
                    receipt.payload_sha256,
                    os.getpid(),
                    f"direct-{uuid.uuid4().hex[:8]}",
                    canonical_json(receipt.to_dict()),
                    receipt.dispatched_at,
                ),
            )
            return cur.rowcount == 1

    def record_audit(self, run_id: str, event_type: str, actor: str, detail: dict[str, Any]) -> None:
        sanitized = json.loads(redact_secrets(json.dumps(detail, default=str)))
        with self._connect() as conn:
            conn.execute(
                """
                INSERT INTO audit_events (event_id, run_id, event_type, actor, detail_json, created_at)
                VALUES (?, ?, ?, ?, ?, ?)
                """,
                (
                    f"AUD-{uuid.uuid4().hex[:10].upper()}",
                    run_id,
                    event_type,
                    actor,
                    canonical_json(sanitized),
                    utc_now_iso(),
                ),
            )

    def get_audit_events(self, run_id: str) -> list[dict[str, Any]]:
        with self._connect() as conn:
            rows = conn.execute(
                "SELECT event_id, event_type, actor, detail_json, created_at "
                "FROM audit_events WHERE run_id = ? ORDER BY created_at ASC",
                (run_id,),
            ).fetchall()
        return [
            {
                "event_id": r["event_id"],
                "event_type": r["event_type"],
                "actor": r["actor"],
                "detail": json.loads(r["detail_json"]),
                "created_at": r["created_at"],
            }
            for r in rows
        ]

    def record_founder_correction(self, project_name: str, summary: str, run_id: str | None = None) -> str:
        cid = f"CORR-{uuid.uuid4().hex[:8].upper()}"
        with self._connect() as conn:
            conn.execute(
                "INSERT INTO founder_corrections (correction_id, run_id, project_name, summary, created_at) VALUES (?, ?, ?, ?, ?)",
                (cid, run_id, project_name, redact_secrets(summary), utc_now_iso()),
            )
        return cid

    def get_checkpoints(self, run_id: str) -> list[dict[str, Any]]:
        with self._connect() as conn:
            rows = conn.execute(
                "SELECT checkpoint_id, seq, state, payload_sha256, created_at "
                "FROM checkpoints WHERE run_id = ? ORDER BY seq ASC",
                (run_id,),
            ).fetchall()
        return [dict(r) for r in rows]
