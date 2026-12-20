# Master Execution Plan — AixionLab Autonomous Workforce & Poket

**Program tracks:**
- **P0 (Immediate Business Priority):** `AIX-SUPERVISOR-001` — operational Project Supervisor Agent inside `aixion-agent-os` (`feature/operational-supervisor-v1`)
- **P1 (Parallel Track):** Poket / Aixion Control Tower B01 independent QA, live interactive Codex CLI hook verification, minimal official Android SDK/ARM64 emulator installation, and emulator functional test matrix (preserving B00–B09 gates without silent advancement)

**Host envelope constraint:** Apple M1, **8 GB RAM**, ~31 GiB free APFS at start. Maximum **2 concurrent lightweight subagents**; never run Android Emulator + Gradle + heavy builds concurrently.

---

## Workstream Ownership & File Boundaries

| Workstream | Priority | Owner | Workspace / Branch | Exclusive File Scope |
|---|---|---|---|---|
| **A — Supervisor Runtime** | P0 | Parent Orchestrator | `/Users/madhuram/AixionLab/aixion-agent-os` (`feature/operational-supervisor-v1`) | `supervisor/{__init__,models,security,store,model_adapter,inspector,evaluator,dispatcher,runtime,cli}.py`, `bin/aixion-supervisor`, `bin/aixion`, `tests/test_supervisor_unit.py`, core `docs/program/*.md` |
| **B — Historical Learning** | P0 | Subagent 1 (`Historical Learning Engineer`) | `/Users/madhuram/AixionLab/aixion-agent-os` (`feature/operational-supervisor-v1`) | `supervisor/history_extractor.py`, `supervisor/profiles/*.json`, `docs/program/HISTORICAL_FAILURE_REGISTER.{md,json}`, `docs/program/CROSS_PROJECT_EVALUATION_PROFILES.md` |
| **C — Skills Engineering** | P0 | Subagent 2 (`Skills Engineer`) | `/Users/madhuram/AixionLab/aixion-agent-os` (`feature/operational-supervisor-v1`) | `skills/supervisor/INDEX.md`, `skills/supervisor/*/SKILL.md` (10 operational skills) |
| **D — Independent Supervisor QA** | P0 | Wave 2 QA Subagent (separate from A) | `/Users/madhuram/AixionLab/aixion-agent-os` (`feature/operational-supervisor-v1`) | `evaluation/supervisor_eval_dataset.json`, `evaluation/run_supervisor_eval.py`, `docs/program/SUPERVISOR_EVAL_REPORT.md` |
| **E — Poket Backend / B01 QA** | P1 | Parent Orchestrator / QA | `/Users/madhuram/AixionLab/poket` (`b01/codex-hook-backend`, read-only reproduction) | `docs/program/B01_INDEPENDENT_QA_EVIDENCE.md`, `docs/program/POKET_GAP_REGISTER.md` (no silent gate changes in Poket) |
| **F — Android Env & Mobile QA** | P1 | Parent Orchestrator (Wave 1 install → Wave 3 emulator) | `/Users/madhuram/Library/Android/sdk` + `/Users/madhuram/AixionLab/poket` | `docs/program/ANDROID_ENVIRONMENT_INVENTORY.md`, Wave 3 emulator test artifacts |
| **G — Integration & Release Assurance** | P0/P1 | Parent Orchestrator (Wave 3) | `aixion-agent-os` (`feature/operational-supervisor-v1`) | `docs/program/POKET_INTEGRATION_CONTRACT.md`, `docs/program/FOUNDER_ACCEPTANCE_PACKAGE.md`, final journal checkpoint |

---

## Three-Wave Dependency Graph

```text
Wave 1 (Current)
├── Bootstrap APFS workspaces (/Users/madhuram/AixionLab/) & Python 3.12 venv
├── [Parallel] Workstream B: Stream 1.8 GB Codex session + 5-project failure register + 5 profiles
├── [Parallel] Workstream C: 10 operational SKILL.md files + progressive-loading INDEX.md
├── [Parallel] Workstream A: Durable docs + AIX-SUPERVISOR-001 SQLite/policy/inspector/evaluator/dispatcher/runtime + unit tests
├── Workstream E: Reproduce Poket B01 baseline (328+157+12 tests) in Python 3.12 venv
└── Workstream F (Part 1): Install minimal official ARM64 Android SDK packages (no emulator boot yet)

Wave 2 (Next — after Wave 1 checkpoint)
├── Workstream D: 20+ case independent Supervisor evaluation suite (positive, negative, fault-injection, prompt-injection)
├── Real KBA Pilot: Run AIX-SUPERVISOR-001 on /Users/madhuram/AixionLab/pilots/KBA-snapshot + browser visual verification
├── Crash/Resume & Controlled Fault-Injection Demo
└── Workstream E (Part 2): Live interactive Codex CLI PermissionRequest hook test against local Poket SQLite backend

Wave 3 (Final — after Wave 2 checkpoint)
├── Workstream F (Part 2): Create ARM64 AVD, boot 1 emulator, build Poket debug APK, execute Android functional matrix
├── Workstream G: POKET_INTEGRATION_CONTRACT.md + B01 & Agent 001 Founder Acceptance Packages
└── Independent verification audit & clean final checkpoint
```

---

## Exit Criteria

- **Agent 001 ready for founder review** when: operates against real KBA snapshot, retrieves objectives, inspects code/artifacts, executes deterministic checks, evaluates independently, detects real defect/gap (or honestly reports clean + controlled fault-injection), emits Poket-compatible corrective work order, persists SQLite+JSON checkpoints, resumes after interruption without duplicate dispatch, passes 20+ independent evaluation cases with `0` unauthorized external actions, and documents exact launch commands.
- **Poket ready for founder review** when: B01 suites independently reproduced, live interactive Codex CLI hook behavior verified (clearly distinguishing real interactive vs simulated), official ARM64 Android SDK + emulator operational, actual Poket debug APK runs on emulator with functional matrix evidence, physical-device requirements clearly marked `PHYSICAL_DEVICE_PENDING`, and `docs/build-scope.json` stays `B01` pending founder approval.
