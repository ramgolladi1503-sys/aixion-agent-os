# Android Emulator Functional Verification — Poket (Aixion Control Tower)

- **Date:** 2026-12-21
- **Backend Commit:** `2851afe40212f360e8bc8c105e19732b9cdf6797` (`b01/codex-hook-backend`, `AIXION_PROFILE=local`, `AIXION_AUTH_ENABLED=true`, isolated SQLite DB)
- **APK:** `/Users/madhuram/AixionLab/poket/mobile/android/app/build/outputs/apk/debug/app-debug.apk` (`12 MB`, SHA-256 `3598914ed6655698b7ed9f375cce9e8aaf79c037bbbd91a0d98da835c8e06d6e`, `com.aixion.controltower.debug`, `compileSdk=35`, `targetSdk=35`, `minSdk=26`)
- **Emulator:** `aixion_arm64_api35` (`emulator-5554`, **Android 15 / API 35 / `arm64-v8a`**, Hypervisor.Framework `accel=0`, 2 GB guest RAM, `1080×2400`)
- **Device Status Boundary:** **`EMULATOR_VERIFIED` (with 1 critical B02 contract blocker `PG-14` discovered)** · **`PHYSICAL_DEVICE_PENDING`** (does NOT certify USB, real cellular, OEM battery optimization, or FCM push delivery).
- **Screenshots:** `16` real PNG captures saved under `/Users/madhuram/.gemini/antigravity/brain/4c9baaab-e838-4d69-9e6a-017902f5b553/scratch/emulator/` (`01_launch.png` through `16_approvals_history.png`).

---

## Functional Test Matrix Results

| Test ID | Scenario | Expected | Actual Observed Result | Screenshot | Status |
|---|---|---|---|---|---|
| `EMU-01` | Fresh Gradle APK build (`b01/codex-hook-backend`) | `BUILD SUCCESSFUL` | Gradle `8.10.2` `--no-daemon`, `38 actionable tasks`, `12 MB` debug APK (`3598914ed665...`) in `12m 1s` | — | **PASS** |
| `EMU-02` | Official ARM64 emulator boot & ADB | `sys.boot_completed=1` | Booted in `~18s` (`attempt 9`), `Android 15`, `arm64-v8a`, `API 35` | — | **PASS** |
| `EMU-03` | APK install | `Success` | `Performing Streamed Install -> Success` | — | **PASS** |
| `EMU-04` | Cold launch & auth gate | Login screen shown, 0 crashes | `Status: ok`, `TotalTime: 7555 ms`, `"Welcome back"`, `Log in` / `Create account`, 0 `AndroidRuntime:E` | `01_launch.png` | **PASS** |
| `EMU-05` | Real owner auth (`AIXION_AUTH_ENABLED=true`) | Verified login loads Home | Registered `emu-owner@example.com`, verified email, logged in via Android UI -> `Synced`, `"2 requests require review"`, `"KBA Emulator QA"` | `02_after_login.png` | **PASS** |
| `EMU-06` | Approvals inbox & badge count | Shows 2 live paused hooks | Red **`2`** badge, `"Needs review 2"`, `"Verified: Codex Emulator Round 2"`, `"Refresh"` works (**note PG-13:** shows literal `"Project"` instead of `"KBA Emulator QA"`) | `04_approvals_tab.png`, `09_r2_approvals.png` | **PASS** (minor polish `PG-13`) |
| `EMU-07` | Connect & Account tabs | Honest status, no fake FCM | Connect shows `"Phone flow not verified"`; Account shows `"SESSION ACTIVE"`, `"Ram Emulator QA • emu-owner@example.com • OWNER"`, `"Firebase is not configured for this app build. Push alerts are unavailable."` | `05_connect_tab.png`, `06_account_tab.png` | **PASS** |
| `EMU-08` | Session persistence (`am force-stop` + relaunch) | Stays signed in, 0 crashes | Relaunched directly to `Home` (`Synced`, `"All clear"` after first hooks expired), no login prompt | `07_relaunch_session.png` | **PASS** |
| `EMU-09` | Post-login `Home → Review request` navigation | Loads `Approval Detail` | **BUG `PG-12`:** Showed stale pre-login `"HTTP 401 Unauthorized"` with zero `GET /approvals/{id}` request sent! Works cleanly after cold relaunch / `Approvals → Refresh`. | `03_approval_detail.png` | **FAIL (`PG-12`)** |
| `EMU-10` | Approval Detail exact tool args & acknowledgment gate | Shows exact JSON & gates Approve | Displayed exact `codex://tool/Bash` JSON (`echo emu_live_APPROVE_check`), disabled `"Approve request"` until checkbox `"I reviewed the exact tool name and arguments above."` checked | `10_r2_detail.png`, `12_r2_exact_args.png`, `13_r2_approved.png` | **PASS** |
| `EMU-11` | **Approve request tap → backend → hook `allow`** | HTTP `200`, hook returns `allow` | **CRITICAL BUG `PG-14`:** Backend returned **`HTTP 409 Conflict`** (×2) because `ApprovalRepository.kt:83-86` omits `review_fingerprint` required by `backend/app/main.py:1693-1697`! No error banner shown in UI! | `14_r2_approve_confirm.png` | **FAIL (`PG-14` CRITICAL)** |
| `EMU-12` | **Reject tap → backend → hook `deny`** | HTTP `200`, hook returns `deny` | **CRITICAL BUG `PG-14`:** Also returned **`HTTP 409 Conflict`** (total backend 409s = `3`). No error banner shown in UI. | `15_r2_reject_tap.png` | **FAIL (`PG-14` CRITICAL)** |
| `EMU-13` | Hook timeout fail-closed (end-to-end w/ live emulator) | Unanswered hooks emit `deny` | Both Round 1 paused hooks (`approval_39be2bc26ea0`, `approval_b1efbc971661`) expired cleanly after 180s emitting `"behavior":"deny"` | — | **PASS** |
| `EMU-14` | History tab & empty state | Renders filters honestly | Rendered `All` / `Approved` / `Rejected` / `Revision requested` + honest `"No decisions recorded"` | `16_approvals_history.png` | **PASS** |
| `EMU-15` | Logcat stability (`AndroidRuntime:E`) | Zero crashes | **0** fatal exceptions / crashes across entire session | — | **PASS** |

---

## Why `EMU-11` & `EMU-12` Failed (Exact Fix Spec for Authorized B02 Branch)
- **Do NOT patch `mobile/` inside `B01`** (`docs/build-scope.json` restricts `B01` to `backend/` and `integrations/`).
- **Exact root cause:** `b01/codex-hook-backend` ported strict `review_fingerprint` enforcement in `backend/app/main.py:1693-1697` while retaining `main`'s Android client (`72c8f36c`) whose `DecisionRequestDto` only sends `{decision, reason}` (`ApprovalRepository.kt:83-86`).
- **Authorized B02 fix:** Parse `review_fingerprint` from `GET /approvals/{id}`, pass it in `DecisionRequestDto` on `POST /approvals/{id}/decision`, clear stale pre-login error state on auth transition (`PG-12`), pass resolved project names to `Approvals`/`ApprovalDetail` (`PG-13`), and visibly surface `409 Conflict` errors on `ApprovalDetailScreen`.
