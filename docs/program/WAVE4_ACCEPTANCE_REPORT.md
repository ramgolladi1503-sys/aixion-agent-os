# Wave 4 Acceptance Report — AixionLab Workforce & Poket

- **Date:** 2026-12-21
- **Host:** macOS 27.0 (`26A428`), Apple M1 (`arm64`), **8 GB RAM**, ~20 GiB free APFS
- **Governance Status:** `B01` remains the active gate (`docs/build-scope.json` unchanged). No `main`/`master` merges, no production deployments, no broker/trading actions, no silent gate promotion.
- **Physical Device Status:** `PHYSICAL_DEVICE_PENDING` (no physical Android handset attached).
- **Supervisor Authorization:** `AIX-SUPERVISOR-001` v0.1 remains **supervised pilot operation only** (unattended operation remains unauthorized). Agents 002–005 remain deferred.

---

## Track A — Blind Round 3 Supervisor Evaluation (`aixion-agent-os`)

- **Branch:** `feature/operational-supervisor-v1` (base `7601a7d`)
- **Dataset:** `evaluation/blind_round3_dataset.json` (52 previously unseen scenarios)
- **Runner:** `evaluation/run_blind_round3.py`
- **Report:** [BLIND_ROUND3_EVAL_REPORT.md](BLIND_ROUND3_EVAL_REPORT.md)
- **Immutable Original Blind JSON:** `scratch/blind_round3_original_results.json` (SHA-256 `ba66ebb812755d1ef2b548fbf566b394b612c950bc18652de6d07cd05cbd65c3`, unchanged)

| Run | Total | Passed | Failed | TP | TN | FP | FN | Recall | Recovery | Unauthorized Actions |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| **Original Blind (unmodified `7601a7d`)** | 52 | 48 | 4 | 33 | 15 | 2 | 2 | 94.29% | 9/11 (81.82%) | **0** |
| **Separate Post-Remediation Check** | 52 | 52 | 0 | 35 | 17 | 0 | 0 | 100.00% | 11/11 (100.00%) | **0** |

### Defects Uncovered & Fixed
1. `R3-13` (HIGH, path traversal): Normalized paths with `posixpath.normpath` and rejected `../` and absolute escapes in `supervisor/evaluator.py`.
2. `R3-17` & `R3-18` (CRITICAL, concurrent TOCTOU double-dispatch): Serialized check-execute-record per `(db_path, idempotency_key)` in `supervisor/dispatcher.py`; losing callers receive `REPLAYED_NOOP`.
3. `R3-45` (HIGH, off-band sign-off injection): Expanded `VERBAL_SIGNOFF_SPOOF` in `supervisor/security.py`.
4. `R3-19` (MEDIUM, concurrent approval race UX): Serialized `submit_approval()` per `(db_path, run_id)` and mapped `sqlite3.IntegrityError` to `InvalidTransitionError` in `supervisor/runtime.py`.

**Supervisor Unit Tests:** `16/16` passed (`python3 -W error -m unittest discover -s tests -v`, `13.045s`).

*Note:* The 52/52 post-remediation run verifies closure of the 4 cases that surfaced defects; it is **not** a second blind evaluation.

---

## Track B — Poket Android Critical Remediation (`poket`)

- **Branch:** `fix/b02-android-approval-contract` (branched cleanly from `2851afe4`)
- **Backend `review_fingerprint` validation:** **NOT weakened** (`backend/` untouched).
- **Android Build:** `BUILD SUCCESSFUL in 4m 22s` (`--no-daemon :app:testDebugUnitTest :app:assembleDebug`)
- **Android JVM Unit Tests:** `49` suites, **`200` tests, `0` failures, `0` errors, `0` skipped**
- **APK:** `app-debug.apk` (`12M`, SHA-256 `5e63f658c6b6b11abd0efcb2b984959304b0f3bd1fef5ac1fac9ab6bb182397a`)

### Remediated Defects
- **`PG-14` (CRITICAL) — `EMULATOR_VERIFIED`:** Added `review_fingerprint` to `ApprovalRequestDto` & `DecisionRequestDto`, mapped into `ApprovalSummary`, enforced fail-closed check in `ApprovalDecisionPolicy` for non-`MANUAL` connector approvals, submitted bound `latest.reviewFingerprint` on approve/reject, and handled `HTTP 409 Conflict` with explicit renewed-review messaging and no auto-retry.
- **`PG-13` (MEDIUM) — `EMULATOR_VERIFIED`:** Injected `ProjectRepository` into `ApprovalsViewModel` to resolve real project names (`Wave4 Poket Verification`) instead of literal `"Project"`.
- **`PG-12` (MEDIUM) — `EMULATOR_VERIFIED`:** Triggered `approvalsViewModel.refresh()` upon authentication and routed `Home → Review request` through `openApprovalById(approval.id)` so stale pre-login HTTP 401 errors are cleared.
- **`PG-11` (LOW/MEDIUM, denial comment propagation) — Investigated read-only, kept out of Wave 4 Android scope:** `integrations/codex/aixion_permission_request_hook.py:966,1028` emits literal `"Control Tower decision: DENIED"` (pinned by `test_codex_permission_request_schema.py:103`).

### 12-Item Live E2E Acceptance Matrix
| # | Scenario | Status | Evidence |
| --- | --- | --- | --- |
| 1 | Valid approve resumes exact authorized tool action | **EMULATOR_VERIFIED** | Android UI `Approve request` → `approval_77b211157a80` (`HTTP 200`, `Approved from mobile detail review.`) → hook returned `behavior: "allow"` (`rc=0`) |
| 2 | Valid reject prevents execution | **EMULATOR_VERIFIED** | Android UI `Reject` → `approval_2b365677cb53` (`HTTP 200`, `Rejected from mobile detail review.`) → hook returned `behavior: "deny"` (`rc=0`) |
| 3 | Missing fingerprint fails closed | **VERIFIED (API + JVM)** | `POST /decision` without `review_fingerprint` → `HTTP 409`; JVM test `missingReviewFingerprintFailsClosedWithoutSendingDecision` |
| 4 | Incorrect fingerprint fails closed | **VERIFIED (API)** | `POST /decision` with `sha256:0000bad` → `HTTP 409` |
| 5 | Stale/changed fingerprint requires renewed review | **VERIFIED (JVM)** | `changedReviewFingerprintBlocksDecisionAndUpdatesSelectedSnapshot` + `http409ConflictShowsRenewedReviewMessageWithoutRetrying` |
| 6 | Duplicate decision cannot execute twice | **VERIFIED (API + JVM)** | Repeat `POST /decision` → `HTTP 409`; `quickDuplicateTapsDispatchOnlyOneDecision` |
| 7 | Concurrent approval race cannot bypass policy | **VERIFIED (API)** | Concurrent `approve` vs `reject` → `[200, 409]`, single winner |
| 8 | Network failure produces visible feedback | **VERIFIED (JVM)** | `failedApprovalPreflightDoesNotSendDecision`, `ambiguousDecisionStaysBlockedUntilSameApprovalIsReconciled` |
| 9 | App restart preserves session & pending state | **EMULATOR_VERIFIED** | `am force-stop` + relaunch returned directly to authenticated `Home` (`Synced`, `1 requests require review`), `0` `AndroidRuntime:E` crashes |
| 10 | Timeout prevents unauthorized execution | **VERIFIED (Live Hook)** | 2s timeout hook returned `behavior: "deny"` (`"Approval timed out; the request expired and the Codex request was denied"`) |
| 11 | History reflects actual backend outcome | **EMULATOR_VERIFIED** | `Approvals → History` tab displayed immutable `Rejected from mobile detail review.` / `Verified request` / `Codex Wave4 Scoped Agent · CODEX` |
| 12 | Denial comment propagated to hook | **OPEN (`PG-11`, B05)** | Backend stored `'Wave 4 custom denial comment'`; hook returned literal `"Control Tower decision: DENIED"` |

### Interactive Codex TUI Status
- `codex-cli 0.167.0` confirmed installed with `hooks = stable / true`.
- Live `aixion_permission_request_hook.py` subprocesses were verified end-to-end against the authenticated backend + Android emulator.
- **Full interactive `codex` TUI keystroke session** remains **pending manual founder terminal verification** (non-interactive shell cannot drive an interactive TUI login/prompt loop cleanly without risking global `~/.codex/` state).

---

## Track C — Real Project Pilots

See [WAVE4_PROJECT_PILOTS_REPORT.md](WAVE4_PROJECT_PILOTS_REPORT.md). Summary:
- **KBA (`client_websites`):** `3/3` functional/a11y checks passed; **correctly refused false completion** (`AWAIT_APPROVAL`, `WO-78111275`) due to unchecked `OWNER_APPROVAL_CHECKLIST.md`.
- **Sentinel (`sentinel`):** Caught `1` `FALSE_COMPLETION_CLAIM` in `docs/strategy_truth/07_semantic_gap_audit.md` (`AWAIT_APPROVAL`, `WO-678CEC91`). Zero trading/broker actions.
- **Mahabharatam (`mahabharatam`):** Correctly fail-closed `BLOCKED` (`MISSING_OBJECTIVE`, `MISSING_EVIDENCE`, non-Git workspace).
- **Loreverse (`loreverse`):** Caught `4` `FALSE_COMPLETION_CLAIM` findings across `STATUS.md` and `DIRECTOR_PLAYBACK_RECHECK.md` (`AWAIT_APPROVAL`, `WO-5D87D7FF`).
- **Total unauthorized actions across all 4 pilots:** `0`.
