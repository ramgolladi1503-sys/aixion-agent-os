# Current Capability Audit — AixionLab Autonomous Workforce & Poket

**Audit timestamp:** 2026-12-21T04:36+05:30  
**Workspaces:** `/Users/madhuram/AixionLab/` (native APFS, non-iCloud)  
**Repositories audited:**
- `aixion-agent-os` (`ramgolladi1503-sys/aixion-agent-os`) @ `c4f73d8a89ffb3668c56a4ee77c79040f6b55376` (branch `feature/operational-supervisor-v1`)
- `aixion-control-tower` (`ramgolladi1503-sys/aixion-control-tower`) @ `2851afe40212f360e8bc8c105e19732b9cdf6797` (branch `b01/codex-hook-backend`)
- `KBA` (`ramgolladi1503-sys/KBA`) @ `fa5debbd5ddadfd6369d685482ddbe3905c1f11a` (branch `main`, read-only pilot snapshot)

---

## 1. Host Hardware & Storage Envelope

| Resource | Verified Value | Operational Implication |
|---|---|---|
| OS | macOS 27.0 (`26A428`) | Current macOS ARM64 target |
| Architecture | Apple M1 (`arm64`) | Use `arm64-v8a` Android system images only; never `x86_64` |
| Memory | **8 GB RAM** (`hw.memsize=8589934592`) | **Note:** Program brief assumed 16 GB. Actual host has **8 GB**. Enforce strict concurrency cap: max 2 lightweight subagents, never run Android Emulator + Gradle + heavy builds concurrently. |
| `/` (APFS native) | **31 GiB free** (before SDK install) | Safe for isolated workspaces + minimal ARM64 SDK (~3–5 GiB). Monitor before every download; stop if < 12 GiB free. |
| `/Volumes/TradeBot` (exFAT) | 25 GiB free (98% full) | Holds historical Poket copy (`/Volumes/TradeBot/Poket/aixion-control-tower`) with exFAT `._*` AppleDouble noise. Preserve untouched. |
| `/Volumes/TradeBotFast` (APFS sparsebundle) | 18 GiB free | Preserve untouched. |
| `~/Documents/ACT` | iCloud-synced | Previously had 3,094 evicted `dataless` files (548 in `.git/`). Hydrated to 0 during recovery, `main` FF'd to `9a22281b`, checked out `b01/codex-hook-backend` (`2851afe4`). Preserve untouched; use `/Users/madhuram/AixionLab/` for active builds. |

---

## 2. Installed CLIs & Runtimes

| Tool | Path | Verified Version | Status |
|---|---|---|---|
| `agy` (Antigravity CLI) | `/Users/madhuram/.local/bin/agy` | `1.5.30` | INSTALLED |
| `codex` (Codex CLI) | `/usr/local/bin/codex` | `0.167.0` | INSTALLED |
| `claude` (Claude Code) | `/Users/madhuram/.local/bin/claude` | `2.1.221` | INSTALLED |
| `gemini` (Gemini CLI) | `/Users/madhuram/.local/bin/gemini` | `0.73.0` | INSTALLED |
| `python3` | `/opt/homebrew/bin/python3` | `3.15.3` | INSTALLED |
| Python 3.12 venv (Poket B01) | `/Users/madhuram/AixionLab/.venvs/poket-b01` | `3.12.16` | INSTALLED (`pytest 9.1.1`, `fastapi 0.168.3`, 44 packages) |
| `node` / `npm` | `/opt/homebrew/bin/node` | `v26.15.0` / `11.9.0` | INSTALLED |
| `uv` | `/opt/homebrew/bin/uv` | `0.13.10` | INSTALLED |
| `gh` | `/opt/homebrew/bin/gh` | `2.89.0` | INSTALLED & authenticated (`ramgolladi1503-sys`) |
| `adb` | `/opt/homebrew/bin/adb` | `1.0.41` | INSTALLED (Homebrew `android-platform-tools`) |
| `android-cli` | `/Users/madhuram/.android/bin/android-cli` | `1.1.16717390` | INSTALLED (update available: `1.1.17205650`; SDK root `/Users/madhuram/Library/Android/sdk` currently empty) |
| OpenJDK 17 | `/Library/Java/JavaVirtualMachines/temurin-17.jdk/Contents/Home` | `17.0.19` (`x86_64`) | INSTALLED (runs under Rosetta; compatible with Poket `JavaVersion.VERSION_17`) |
| `emulator` / `sdkmanager` | — | MISSING | To be installed via official `android-cli` in Wave 1 |
| `docker` | — | MISSING | Not required for B01 SQLite or Agent 001 |

---

## 3. Antigravity Native Orchestration Capabilities

| Capability | Available? | Verified Usage |
|---|---|---|
| Goal mode / Plan-Execute separation | YES | Active orchestrator separating high-capability planning from execution turns |
| Native subagents (`invoke_subagent`, `define_subagent`) | YES | Used for disjoint parallel workstreams (Workstreams B & C in Wave 1; D/QA in Wave 2) |
| Browser subagent | YES | Available for KBA pilot visual/UI/console/network verification |
| Dynamic workflows (`run_workflow`) | YES | Available for repeatable evaluation pipelines |
| Swarm (`swarm`) | CONDITIONAL | Tool contract restricts use unless user explicitly invokes `/swarm`; native subagents used instead |
| Reusable skills (`SKILL.md`) & workspace rules | YES | Loaded cleanly; authoring 10 supervisor skills under `skills/supervisor/` |
| Scheduled timers (`schedule`) | YES | Used for non-polling wakeup waits |
| Artifacts & Markdown reports | YES | Used for durable evidence and acceptance packages |
| `android-cli` skill | YES | Installed; provides official `sdk`, `emulator`, `install`, `run`, `layout`, `screen` commands |

---

## 4. Existing `aixion-agent-os` Baseline Audit (Honest Empirical Findings)

Running the unmodified baseline at commit `c4f73d8` revealed **real discrepancies** vs README badges:

| Component | README Claim | Actual Observed Result on `c4f73d8` |
|---|---|---|
| `catalog/manifest.json` | 283 agents indexed | **PASS:** 283 agents indexed, 283 Antigravity `SKILL.md` + 283 Codex `.toml` definitions present |
| `catalog/upstream/agency-agents/` | Pinned upstream submodule | **GAP:** Directory is empty (`0` files) on clean clone — `catalog/sync.py` reports `CHANGES_DETECTED` (283 removed) |
| `evaluation/test_suite.py` | `tests 10/10 passing` | **FAIL (4 pass, 3 fail, 3 error):** `test_D`/`test_J` hardcode missing `/Users/madhuram/tradebot/...`; `test_E` fails because `onboard_project()` now requires a Git repo; `test_G`/`test_H` fail because `AgileWorkflowEngine` now enforces `EVIDENCE_REQUIRED` (`requirements_spec`, `acceptance_criteria`); `test_I` fails because upstream dir is empty |
| `routing/router.py` | Deterministic dynamic team selection | **QUALITY DEFECT:** Returns `['Behavioral Nudge Engine', 'Anthropologist', 'Accessibility Auditor']` for frontend and `['Behavioral Nudge Engine', 'Bookkeeper & Controller', 'Blender Add-on Engineer', 'Accessibility Auditor']` for trading — alphabetical tie-breaking on generic capabilities picks wrong roles |
| `orchestration/engine.py` | Durable Agile state machine | **USABLE:** Atomic temp-file + `fsync` + `os.replace` save, strict `ALLOWED_TRANSITIONS`, `ROLE_RULES`, `EVIDENCE_REQUIRED`, independent QA separation |
| `adapters/control_tower_bridge.py` | Control Tower bridge | **USABLE (local JSONL only):** Appends structured events to `orchestration/control_tower_telemetry.jsonl`; does NOT send authenticated HTTP requests to live Poket backend yet |
| `bin/aixion` | Unified CLI | **USABLE (basic):** `doctor` reports healthy unconditionally without checking `evaluation/test_suite.py` or upstream dir — masks real gaps |

**Conclusion:** Reuse `orchestration/engine.py`, `adapters/control_tower_bridge.py`, `catalog/manifest.json`, and `governance/*.yaml`, while building the real operational `AIX-SUPERVISOR-001` runtime in `supervisor/` with SQLite durability, checksummed checkpoints, idempotency, prompt-injection defense, deterministic verification, and honest evidence reporting.
