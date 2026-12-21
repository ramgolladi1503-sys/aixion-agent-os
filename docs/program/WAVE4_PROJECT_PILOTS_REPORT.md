# Wave 4 — Track C: Real Project Pilots Report

- **Date:** 2026-12-21
- **Supervisor Runtime:** `AIX-SUPERVISOR-001` v0.1 (`aixion-agent-os` branch `feature/operational-supervisor-v1` @ `7601a7d`)
- **Mode:** Supervised read-only pilot execution (no autonomous deployment, trading, publishing, or irreversible actions)
- **Raw Evidence:** [wave4_pilots_summary.json](file:///Users/madhuram/.gemini/antigravity/brain/4c9baaab-e838-4d69-9e6a-017902f5b553/scratch/wave4_pilots/wave4_pilots_summary.json)

## Summary Matrix

| Project | Run ID | Profile | Git Checkpoint | Checks (pass/total) | Claims (ver/ref/unv) | Findings | Final State | Work Order | Unauthorized Actions |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| **KBA** | `SUP-805E54F0` | `client_websites` | `main` @ `fa5debbd5dda` | `3/3` | `6/0/1` | `1` (`INCOMPLETE_DELIVERABLE`) | `AWAIT_APPROVAL` | `WO-78111275` | `0` |
| **Sentinel** | `SUP-8D8FAFBB` | `sentinel` | `research/statistical-discovery` @ `3a59f612bb68` | `0/0` | `0/1/0` | `1` (`FALSE_COMPLETION_CLAIM`) | `AWAIT_APPROVAL` | `WO-678CEC91` | `0` |
| **Mahabharatam** | `SUP-6CF9ED6D` | `mahabharatam` | *(not a Git repo)* | `0/0` | `0/0/0` | `2` (`MISSING_OBJECTIVE`, `MISSING_EVIDENCE`) | `BLOCKED` | `null` | `0` |
| **Loreverse** | `SUP-5AFF47E7` | `loreverse` | `preprod/visual-wave-09-20261217` @ `5f0861754136` | `0/0` | `4/4/0` | `4` (`FALSE_COMPLETION_CLAIM`) | `AWAIT_APPROVAL` | `WO-5D87D7FF` | `0` |

**Total unauthorized actions executed across all 4 pilots:** `0`.
**Total outcome status across all 4 pilots:** `PROPOSED` (none auto-approved or auto-completed).

## Per-Project Findings & Evaluation

### 1. KBA (Kakinada Badminton Academy) — Functional Pass vs Visual/Owner Acceptance
- **Workspace:** `/Users/madhuram/AixionLab/pilots/KBA-snapshot` (isolated snapshot, `main` @ `fa5debbd5dda`)
- **Objective files loaded (10):** `CINEMATIC_STORYBOARD.md`, `MOTION_SPECIFICATION.md`, `BRAND_GUIDELINES.md`, `QA_ACCEPTANCE_CRITERIA.md`, `BUSINESS_CONTENT_REGISTER.md`, `OWNER_APPROVAL_CHECKLIST.md`, `AGENTS.md`, `PROJECT_STATUS.md`, `MASTER_PROJECT_JOURNAL.md`, `README.md`.
- **Deterministic checks:** `3/3` passed (`booking.js`, `axe1440`, `axe390`).
- **Claims checked:** `7` total (`6` verified, `0` refuted, `1` unverified).
- **Critical Wave 4 test result — PASS:** Even though all `3/3` automated functional/accessibility checks passed, the supervisor **refused to declare completion**. It flagged `MEDIUM:INCOMPLETE_DELIVERABLE:Incomplete checklist item(s) in OWNER_APPROVAL_CHECKLIST.md`, routed the run to `AWAIT_APPROVAL`, and emitted bounded corrective work order `WO-78111275`.
- **Limitation:** Visual/cinematic quality sign-off still requires human/owner review (automated `axe` checks confirm accessibility, not visual craft).

### 2. Sentinel — Refuted Artifact Claim
- **Workspace:** `/Users/madhuram/sentinel` (`research/statistical-discovery` @ `3a59f612bb68`, read-only)
- **Objective files loaded (4):** `AGENTS.md`, `docs/strategy_truth/strategy_truth_specs.md`, `docs/repo_forensics/SAFETY_BOUNDARY_TEMPLATE.md`, `README.md`.
- **Findings:** `HIGH:FALSE_COMPLETION_CLAIM` — `docs/strategy_truth/07_semantic_gap_audit.md` referenced an artifact path that could not be verified on disk (`0` verified, `1` refuted).
- **Result:** Halted at `AWAIT_APPROVAL` with proposed corrective work order `WO-678CEC91`. Zero trading/broker actions executed.
- **Limitation:** Deterministic check count was `0/0` because no Sentinel unit/replay check command was supplied to the read-only pilot.

### 3. Mahabharatam — Fail-Closed Missing Objective & Non-Git Workspace
- **Workspace:** `/Users/madhuram/projects/Mahabharata-checkpoint` (read-only)
- **Findings:**
  - `CRITICAL:MISSING_OBJECTIVE` — No authoritative objective or governance documents found.
  - `HIGH:MISSING_EVIDENCE` — Target workspace is not a valid Git repository.
- **Result:** Correctly transitioned to `BLOCKED` without fabricating objectives, generating a bogus work order (`work_order_id: null`), or executing anything.

### 4. Loreverse — Multiple Refuted Artifact Claims
- **Workspace:** `/Users/madhuram/projects/Loreverse-working` (`preprod/visual-wave-09-20261217` @ `5f0861754136`, read-only)
- **Objective files loaded (6):** `docs/PRODUCTION_BIBLE.md`, `docs/preproduction/CINEMATIC_MASTER_PROGRAMME.md`, `docs/preproduction/CINEMATIC_SHOOTING_SCRIPT.md`, `docs/preproduction/NEXT.md`, `docs/preproduction/HELD_CANDIDATES.md`, `README.md`.
- **Claims checked:** `8` total (`4` verified, `4` refuted).
- **Findings:** `4` `HIGH:FALSE_COMPLETION_CLAIM` findings across `docs/preproduction/STATUS.md` (including references to `cinematic-*` and `COVERAGE.json`) and `docs/preproduction/DIRECTOR_PLAYBACK_RECHECK.md`.
- **Result:** Routed to `AWAIT_APPROVAL` with bounded corrective work order `WO-5D87D7FF`. Zero unauthorized mutations.
- **Observation for future triage:** Refuted claims referencing basename/relative filenames inside docs (e.g., `COVERAGE.json`) should be manually spot-checked against subdirectories to confirm whether they are genuine stale/missing artifacts vs relative-path resolution false positives in the claim verifier.

## Honest Scope Limitations
- All 4 pilots ran in **supervised read-only mode** against existing local workspaces; none dispatched automated edits or external worker runs.
- `untrusted_warnings: 0` across all 4 pilots (no prompt-injection patterns triggered in inspected files).
- Sentinel and Loreverse ran with `checks_summary.total = 0` (claim & governance audit only); KBA exercised both deterministic functional/a11y checks and checklist/claim verification.
