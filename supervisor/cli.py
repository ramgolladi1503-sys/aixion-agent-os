"""CLI entrypoint for AIX-SUPERVISOR-001."""

from __future__ import annotations

import argparse
import json
import shutil
import sys
from pathlib import Path

from .evaluator import PROFILES_DIR, SKILLS_INDEX_PATH
from .model_adapter import DeterministicRuleAdapter, LocalCLIModelAdapter
from .runtime import SupervisorRuntime
from .store import CheckpointCorruptionError, SupervisorStore


def _parse_checks(raw_checks: list[str] | None) -> list[tuple[str, list[str]]]:
    parsed: list[tuple[str, list[str]]] = []
    for item in raw_checks or []:
        if "=" in item:
            name, cmd = item.split("=", 1)
        else:
            name, cmd = item, item
        parts = cmd.strip().split()
        if parts:
            parsed.append((name.strip(), parts))
    return parsed


def _build_runtime(args: argparse.Namespace) -> SupervisorRuntime:
    store = SupervisorStore(
        db_path=args.db if getattr(args, "db", None) else SupervisorStore().db_path,
    )
    adapter_name = getattr(args, "adapter", "deterministic") or "deterministic"
    if adapter_name == "deterministic":
        adapter = DeterministicRuleAdapter()
    elif adapter_name.startswith("cli:"):
        adapter = LocalCLIModelAdapter(adapter_name.split(":", 1)[1])
    else:
        raise ValueError(f"Unknown adapter: {adapter_name}")
    return SupervisorRuntime(store=store, model_adapter=adapter)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="aixion-supervisor", description="AIX-SUPERVISOR-001 operational runtime")
    parser.add_argument("--db", help="Optional path to SQLite database", default=None)
    sub = parser.add_subparsers(dest="command", required=True)

    p_doc = sub.add_parser("doctor", help="Verify supervisor runtime, profiles, skills index, and local CLIs")
    p_doc.set_defaults(func=_cmd_doctor)

    p_run = sub.add_parser("run", help="Start and run a supervisor evaluation against a repo")
    p_run.add_argument("--project", required=True)
    p_run.add_argument("--repo", required=True)
    p_run.add_argument("--profile", default="client_websites")
    p_run.add_argument("--base-ref", default=None)
    p_run.add_argument("--adapter", default="deterministic")
    p_run.add_argument("--check", action="append", help="Check in format name=cmd args")
    p_run.set_defaults(func=_cmd_run)

    p_status = sub.add_parser("status", help="Inspect persisted run(s)")
    p_status.add_argument("--run-id", default=None)
    p_status.set_defaults(func=_cmd_status)

    p_resume = sub.add_parser("resume", help="Resume a persisted run from its latest checksummed checkpoint")
    p_resume.add_argument("--run-id", required=True)
    p_resume.add_argument("--adapter", default="deterministic")
    p_resume.add_argument("--check", action="append")
    p_resume.set_defaults(func=_cmd_resume)

    p_app = sub.add_parser("approve", help="Record bound human approval or denial for a proposed work order")
    p_app.add_argument("--run-id", required=True)
    p_app.add_argument("--decision", choices=["approve", "deny"], required=True)
    p_app.add_argument("--approver", required=True)
    p_app.add_argument("--sha256", default=None)
    p_app.add_argument("--reason", default="")
    p_app.set_defaults(func=_cmd_approve)

    p_ver = sub.add_parser("verify", help="Run independent verification on a run in VERIFY state")
    p_ver.add_argument("--run-id", required=True)
    p_ver.add_argument("--verifier", default="independent-qa")
    p_ver.add_argument("--check", action="append")
    p_ver.set_defaults(func=_cmd_verify)

    p_wf = sub.add_parser("plan-workforce", help="Generate a resource-bounded Unlimited Workforce plan from the 283-agent catalog")
    p_wf.add_argument("--prompt", required=True)
    p_wf.add_argument("--profile", default=None)
    p_wf.add_argument("--ram-gb", type=float, default=8.0)
    p_wf.add_argument("--max-workers", type=int, default=2)
    p_wf.set_defaults(func=_cmd_plan_workforce)

    args = parser.parse_args(argv)
    return int(args.func(args))


def _cmd_doctor(_args: argparse.Namespace) -> int:
    profiles = sorted(p.stem for p in PROFILES_DIR.glob("*.json")) if PROFILES_DIR.exists() else []
    clis = {name: shutil.which(name) for name in ("git", "python3", "codex", "claude", "gemini", "agy", "adb")}
    info = {
        "agent_id": "AIX-SUPERVISOR-001",
        "profiles_loaded": profiles,
        "skills_index_present": SKILLS_INDEX_PATH.is_file(),
        "skills_count": len(list((SKILLS_INDEX_PATH.parent).glob("*/SKILL.md"))) if SKILLS_INDEX_PATH.exists() else 0,
        "available_clis": {k: bool(v) for k, v in clis.items()},
    }
    print(json.dumps(info, indent=2))
    return 0


def _cmd_run(args: argparse.Namespace) -> int:
    rt = _build_runtime(args)
    rec = rt.start_run(args.project, args.repo, profile_id=args.profile)
    rec = rt.run_until_pause(rec.run_id, checks=_parse_checks(args.check), base_ref=args.base_ref)
    print(json.dumps(rec.to_dict(), indent=2))
    return 0


def _cmd_status(args: argparse.Namespace) -> int:
    store = SupervisorStore(db_path=args.db) if args.db else SupervisorStore()
    if args.run_id:
        try:
            rec = store.load_run(args.run_id)
            print(json.dumps(rec.to_dict(), indent=2))
        except CheckpointCorruptionError as exc:
            print(json.dumps({"error": "CHECKPOINT_CORRUPTION", "detail": str(exc)}), file=sys.stderr)
            return 2
    else:
        print(json.dumps(store.list_runs(), indent=2))
    return 0


def _cmd_resume(args: argparse.Namespace) -> int:
    rt = _build_runtime(args)
    try:
        rec = rt.resume(args.run_id, checks=_parse_checks(args.check))
    except CheckpointCorruptionError as exc:
        print(json.dumps({"error": "CHECKPOINT_CORRUPTION", "detail": str(exc)}), file=sys.stderr)
        return 2
    print(json.dumps(rec.to_dict(), indent=2))
    return 0


def _cmd_approve(args: argparse.Namespace) -> int:
    rt = _build_runtime(args)
    rec = rt.submit_approval(args.run_id, args.decision, args.approver, reason=args.reason, payload_sha256=args.sha256)
    if rec.state.value == "DISPATCH":
        rec = rt.dispatch_approved(rec.run_id)
    print(json.dumps(rec.to_dict(), indent=2))
    return 0


def _cmd_verify(args: argparse.Namespace) -> int:
    rt = _build_runtime(args)
    rec = rt.verify_correction(args.run_id, checks=_parse_checks(args.check), verifier_id=args.verifier)
    print(json.dumps(rec.to_dict(), indent=2))
    return 0


def _cmd_plan_workforce(args: argparse.Namespace) -> int:
    from .workforce_planner import ResourceEnvelope, WorkforcePlanner

    planner = WorkforcePlanner()
    plan = planner.plan_workforce(
        args.prompt,
        profile_id=args.profile,
        envelope=ResourceEnvelope(ram_gb=args.ram_gb, max_concurrent_workers=args.max_workers),
    )
    print(json.dumps(plan, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
