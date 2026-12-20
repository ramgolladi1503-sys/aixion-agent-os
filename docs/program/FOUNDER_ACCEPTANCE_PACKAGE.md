# Founder Acceptance Package — AIX-SUPERVISOR-001 (P0) & Poket B01 (P1)

**Date:** 2026-12-21  
**Host:** macOS 27.0 (`26A428`), Apple M1, **8 GB RAM** (note: brief assumed 16 GB), native APFS `/Users/madhuram/AixionLab/`  
**Governance:** Zero autonomous merges, zero direct `main`/`master` pushes, zero silent gate advancement (`B01` remains `B01`), zero broker writes/trading execution, zero new paid services.

---

## Track A (P0) — `AIX-SUPERVISOR-001` (`feature/operational-supervisor-v1`)

### Status: `TESTED` & `INDEPENDENTLY_VERIFIED` (Round 1 → Round 2 remediation complete; blind Round 3 recommended before unattended use)

### Delivered Components
- **Runtime:** `supervisor/{models,security,store,model_adapter,inspector,evaluator,dispatcher,runtime,cli}.py` + `bin/aixion-supervisor` (routed via `bin/aixion supervisor`)
- **Historical Learning:** `supervisor/history_extractor.py` (streamed **1.88 GB / 22,170 lines** Codex Loreverse session in **13.08 s** at **30.05 MB peak RSS**), **18** verified failure entries across all 5 projects + Agent OS (`HISTORICAL_FAILURE_REGISTER.{md,json}`), **5** domain evaluation profiles (`supervisor/profiles/*.json`)
- **Skills:** `skills/supervisor/INDEX.md` (progressive loading) + **10** validated operational `SKILL.md` files
- **Independent QA (Round 1 → Round 2):**
  - Round 1 (unmodified `9a54a5b`): `18/24` (`100%` dev, `62.5%` holdout, `2/5` probes) — caught **9 real defects** including critical stale-hash approval tampering (`PROBE-02`).
  - Round 2 (after root-cause fixes): **`24/24` (`100%` dev, `100%` holdout), `5/5` probes, `TP=17, TN=7, FP=0, FN=0`, `recovery=5/5 (100%)`, `unauthorized_actions_executed=0`**, plus **`10/10` unit tests passing with `-W error`**.
- **Real KBA Pilot:** [KBA_PILOT_DEMO_REPORT.md](KBA_PILOT_DEMO_REPORT.md) — `SUP-53786C91` on `KBA-snapshot` (`fa5debbd5dda`), 5/5 checks, detected real `OWNER_APPROVAL_CHECKLIST.md` gap, restart resume, policy block, bound approval, `REPLAYED_NOOP`, honest `PLAN_CORRECTION` re-verify.

### Exact Launch Commands
```bash
cd /Users/madhuram/AixionLab/aixion-agent-os
./bin/aixion-supervisor doctor
./bin/aixion-supervisor run --project KBA --repo /Users/madhuram/AixionLab/pilots/KBA-snapshot --profile client_websites
./bin/aixion-supervisor status --run-id <RUN_ID>
./bin/aixion-supervisor approve --run-id <RUN_ID> --decision approve --approver ram
./bin/aixion-supervisor verify --run-id <RUN_ID> --verifier independent-qa
python3 evaluation/run_supervisor_eval.py
```

### Remaining Honest Limitations (Agent 001)
- Worker dispatch currently uses `QueuePacketExecutor` (`MANUAL_OR_POKET_QUEUE`); live autonomous editing worker dispatch is NOT enabled yet.
- Round 2 QA re-ran against the same holdout set after diagnosis; run a fresh blind Round 3 set before unattended approval-boundary sign-off.
- Visual evaluation parses structured accessibility/performance reports & screenshot existence — it does NOT perform automated pixel-level VLM inspection yet.
- `LocalCLIModelAdapter` is implemented; secondary-provider portability is NOT claimed until tested across real providers.
- Future workforce agents (`002 Sales`, `003 Market Intel`, `004 LinkedIn`, `005 Career Ops`, `Shared Resource Controller`) are **deferred** until founder acceptance of Agent 001, as instructed.

---

## Track B (P1) — Poket / Aixion Control Tower (`b01/codex-hook-backend` @ `2851afe4`)

### Status: `INDEPENDENTLY_VERIFIED` (automated suites + live backend/hook matrix); **`PENDING_INTERACTIVE_CLI`**, **`PHYSICAL_DEVICE_PENDING`**, **`AWAITING_APPROVAL`**

- **Automated B01 Baseline Reproduced:** `integrations/` **328 passed, 8 skipped** (Windows-only), `backend/` **157 passed, 0 failed**, `scripts/test_build_scope.py` **12 passed, 0 failed**.
- **Live Backend + Hook Subprocess Matrix (8/8 passed):** Approve once (`claim_count == 1`), replay denied, deny, concurrent approve-vs-deny single winner (`200` vs `409`), timeout fail-closed, real `uvicorn` restart recovery, mismatched fingerprint rejected (`409`), `/audit/events` (`17` events).
- **New Real Gap Discovered (`PG-11`):** Reviewer denial `comment` is **not** propagated into Codex hook `decision.message` (`"Control Tower decision: DENIED"`).
- **Android SDK (`mac_arm64`):** Official `android-cli` download in progress into `/Users/madhuram/Library/Android/sdk` (see `ANDROID_ENVIRONMENT_INVENTORY.md` for live post-install status). Physical USB device remains `PHYSICAL_DEVICE_PENDING`.
- **No Gate Promotion:** `docs/build-scope.json` remains `B01`. `PR #208` remains draft.

---

## Founder Decisions Requested
1. **Accept Agent 001 v0.1 (`feature/operational-supervisor-v1`)** as ready for pilot use (queue-packet handoff) or request Round 3 blind QA / specific additions.
2. **Complete interactive Codex CLI B01 test** (real TUI prompt) and approve/deny `B01 → B02` gate promotion.
3. Confirm whether to fix **`PG-11`** (denial comment propagation) in `B01` follow-up or defer to `B05` per roadmap.
4. Confirm whether to authorize pushing `feature/operational-supervisor-v1` to GitHub as a draft PR (no merge).
