# Wave 5 — Interactive Codex TUI Acceptance Evidence & Runbook

- **Date:** 2026-12-21
- **Installed CLI:** `codex-cli 0.167.0`
- **Feature Flag:** `hooks = stable / true` (`plugin_hooks = removed / false`)
- **Existing Global Hook File:** `/Users/madhuram/.codex/hooks.json` (`251` bytes, untouched)
- **Poket Branch:** `fix/b02-android-approval-contract` @ `69aba66d`

## What Is Already Verified End-to-End
Using the exact installed hook binary (`integrations/codex/aixion_permission_request_hook.py`), an authenticated local backend (`AIXION_AUTH_ENABLED=true`), and the ARM64 Android emulator (`app-debug.apk` SHA-256 `5e63f658...`):

1. **Hook creates approval & backend binds `review_fingerprint`** (`HTTP 200`).
2. **Android displays exact reviewed tool action & arguments** (`codex://tool/Bash`, `{"command":"echo wave4-android-approve-e2e"}`).
3. **Android Approve tap** → `approval_77b211157a80` (`HTTP 200`, `'Approved from mobile detail review.'`) → live hook subprocess returned `{"behavior":"allow"}` (`rc=0`).
4. **Android Reject tap** → `approval_2b365677cb53` (`HTTP 200`, `'Rejected from mobile detail review.'`) → live hook subprocess returned `{"behavior":"deny","message":"Control Tower decision: DENIED"}` (`rc=0`).
5. **Missing / wrong / duplicate fingerprints & concurrent race** → `409`, `409`, `409`, `[200, 409]`.
6. **Timeout (2s)** → fails closed with `behavior: "deny"`.
7. **History** → immutable backend events displayed in Android `Approvals → History`.
8. **`PG-11` retained open** → denial comment stored in backend history but hook returns literal `"Control Tower decision: DENIED"`.

## What Still Requires Interactive Terminal Execution
Running a full interactive `codex` TUI keystroke session inside a PTY requires founder-controlled terminal interaction (and avoids modifying global `~/.codex/hooks.json` unattended).

### Exact Safe Founder Runbook (Harmless, Reversible Test Action)
1. Start local authenticated Poket backend (`AIXION_PROFILE=local`, `AIXION_AUTH_ENABLED=true`, port `8000`).
2. Create an isolated temp workspace: `mkdir -p /tmp/aixion-tui-test && cd /tmp/aixion-tui-test`.
3. Configure `.codex/hooks.json` inside `/tmp/aixion-tui-test` (do **not** overwrite `~/.codex/hooks.json`) pointing `PermissionRequest` to `integrations/codex/aixion_permission_request_hook.py` with a protected `0600` token file.
4. Launch `codex` in `/tmp/aixion-tui-test` and ask it to run a harmless command: `echo aixion-tui-approve-check`.
5. Confirm Android displays exact command + project name, tap **Approve request**, verify Codex prints `aixion-tui-approve-check`.
6. Repeat with `echo aixion-tui-reject-check`, tap **Reject**, verify Codex does **not** execute the command.
7. Repeat with `echo aixion-tui-timeout-check` without tapping, verify timeout fails closed.
8. Confirm `Approvals → History` matches all 3 outcomes.

**Current Status:**
- `HOOK_SUBPROCESS_LIVE_BACKEND`: **VERIFIED**
- `EMULATOR_VERIFIED`: **VERIFIED (`PG-12`, `PG-13`, `PG-14` fixed)**
- `INTERACTIVE_CODEX_TUI_KEYSTROKE_SESSION`: **PENDING_FOUNDER_TERMINAL**
- `B01 / B02 Gate Promotion`: **NOT PROMOTED** (`docs/build-scope.json` stays `B01`)
