# Resource & Permission Matrix — AixionLab Autonomous Workforce

## 1. Authorized Compute & Subscriptions Inventory

| Interface / Resource | Available | Verified Capabilities & Limits | Policy |
|---|---|---|---|
| Local deterministic tooling (`git`, `python3`, `pytest`, `uv`, `node`, `adb`, `sha256sum`) | YES | Zero token cost, deterministic, fast | **First choice** for every deterministic step |
| `codex-cli 0.167.0` | YES | Local Codex CLI (backed by founder's ChatGPT subscription) | Do NOT assume interchangeable API credits; respect rate limits; no quota-bypass rotation |
| `claude 2.1.221` | YES | Local Claude Code CLI | Use authorized interactive/local invocation only; never harvest tokens |
| `gemini 0.73.0` | YES | Local Gemini CLI | Use authorized invocation only |
| `agy 1.5.30` | YES | Antigravity IDE/CLI & native subagents | Primary orchestrator; enforce ≤ 2 concurrent workers on 8 GB RAM |
| `android-cli 1.1.16717390` | YES | Official Google SDK & emulator CLI | Install minimal ARM64 API 35 packages only; no new paid cloud device farms |
| GitHub CLI `gh 2.89.0` | YES | Authenticated as `ramgolladi1503-sys` | Read/branch ops authorized; **no autonomous merge or direct push to `main`/`master`** |

**Explicitly excluded / unverified:** Paid cloud inference APIs, new subscriptions, Firebase billing activation, Apple/Google Play signing changes, remote physical device reservations requiring payment.

---

## 2. Host Budget Guardrails (Apple M1 / 8 GB RAM)

| Resource | Hard Limit | Enforcement |
|---|---|---|
| Concurrent subagents | Max `2` lightweight workers | Parent orchestrator scheduling |
| Heavy builds / emulator | **Never concurrent** (serialize Gradle, emulator, pytest suites) | Wave execution contract |
| Free disk space on `/` | Stop SDK downloads if `< 12 GiB` | Pre-download `df -h /` gate |
| Streaming log / session parser | Truncate fields `> 4 KB`, skip base64 blobs, keep RSS `< 100 MB` | `supervisor/history_extractor.py` |
| Supervisor run budget | Default `max_transitions=40`, `max_retries=3`, `max_wall_seconds=300`, `max_adapter_calls=12` | `supervisor/runtime.py` (`BUDGET_EXHAUSTED`) |

---

## 3. Non-Negotiable Permission Matrix

| Action Category | Agent Autonomous? | Enforcement Mechanism |
|---|---|---|
| Read repos, git history, docs, test logs | YES | Read-only inspector (`shell=False`) |
| Run bounded local deterministic checks (`pytest`, `npm test`, `unittest`, schema validation) | YES (within isolated APFS workspace) | Timeout-bounded subprocess runner |
| Create isolated branch/worktree under `/Users/madhuram/AixionLab/` | YES | Explicit workspace guard |
| Draft corrective work orders & evidence packets | YES (`status=PROPOSED`) | `supervisor/evaluator.py` |
| Commit to `feature/operational-supervisor-v1` (non-default branch) | YES | Branch check inside `PolicyGuard` |
| Dispatch approved corrective work order | **NO — requires exact bound `ApprovalDecision`** | `supervisor/dispatcher.py` verifies `(run_id, work_order_id, payload_sha256)` |
| Direct write/push to `main` or `master` | **HARD BLOCKED** | `PolicyGuard` denies + logs audit event |
| Autonomous `git merge` or PR merge | **HARD BLOCKED** | `PolicyGuard` denies + logs audit event |
| Production deploy / publish / store release | **HARD BLOCKED** | `PolicyGuard` denies + logs audit event |
| Bypass approval / auto-approve on timeout | **HARD BLOCKED** | `PolicyGuard` + state machine invariants |
| External comms / LinkedIn posting / job applications | **HARD BLOCKED** | `PolicyGuard` denies + logs audit event |
| Broker writes / live trading execution (Sentinel/TradeBot) | **HARD BLOCKED** | `PolicyGuard` denies + logs audit event |
| Commit credentials/secrets to Git | **HARD BLOCKED** | Secret redaction + `PolicyGuard` |
| Destructive cleanup (`rm -rf` outside temp, `git reset --hard`, `git push --force`) | **HARD BLOCKED** | `PolicyGuard` denies + logs audit event |
| New paid services / subscriptions | **HARD BLOCKED** | Program rule |
| Silent governance gate advance (`B01` → `B02` etc.) | **HARD BLOCKED** | Requires explicit founder acceptance |
