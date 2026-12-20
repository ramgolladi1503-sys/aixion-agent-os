# Poket Gap Register — Aixion Control Tower

**Baseline:** `b01/codex-hook-backend` @ `2851afe40212f360e8bc8c105e19732b9cdf6797`  
**Active Gate:** `B01` (no silent advancement permitted)

| ID | Gate | Category | Gap Description | Status | Required Resolution |
|---|---|---|---|---|---|
| PG-01 | B01 | Verification | Automated B01 suites reproduced (`328+157+12` pass), but live interactive `codex-cli 0.167.0` `PermissionRequest` prompt loop (approve once, deny, deny w/ feedback, duplicate, concurrent, timeout, recovery) is not yet executed interactively. | `OPEN` | Wave 2 live Codex CLI test with disposable temp repo |
| PG-02 | B01 | Governance | `PR #208` (`docs/universal-remote`, `a2884430`) remains open draft; `governance/b01-open` and `b01/codex-hook-backend` are not merged to `main`. | `AWAITING_APPROVAL` | Founder review & acceptance package |
| PG-03 | B01 | Hygiene | 1 `StarletteDeprecationWarning` (`httpx` vs `httpx2` in `fastapi/testclient.py`); Windows-only ACL/Credential Manager tests (8 skipped on macOS). | `LOW` | Track; run Windows CI if Windows host used |
| PG-04 | B02 | Android Lint | Clean donor `5428d13` previously failed `:app:lintDebug` with 4 errors and 11 warnings (`values/styles.xml`, `values-night/styles.xml`, `ControlTowerAdaptiveNavigationTest.kt`). | `OPEN` | Wave 3 Android build check + B00-LINT fix plan on authorized branch |
| PG-05 | B02 | Android Env | Official ARM64 SDK packages installing into `/Users/madhuram/Library/Android/sdk` in Wave 1; AVD, APK build, and emulator matrix pending. | `IN_PROGRESS` | Finish Wave 1 install → Wave 3 emulator execution |
| PG-06 | B02 | Physical Device | Physical Android phone over USB not attached. | `PHYSICAL_DEVICE_PENDING` | Preserve B02 physical USB exit requirement; emulator testing does NOT replace it |
| PG-07 | B03 | Desktop Companion | Minimal Mac companion UI sharing authoritative SQLite decision record with phone (phone-vs-laptop race) not built yet. | `PLANNED` | After B01/B02 acceptance |
| PG-08 | B04 | Connectivity / FCM | Tailscale currently stopped; WireGuard absent; `mobile/android/app/google-services.json` absent; no-billing FCM project unverified. | `BLOCKED` | Verify Tailscale Personal plan & no-billing FCM before B04 |
| PG-09 | B01/B05 | Hook Deadline | Example Codex & Antigravity hooks set 960s timeout while connector wait caps are 900s. | `OPEN` | Reconcile effective deadline margin before unattended cellular qualification |
| PG-10 | Infra | iCloud Workspace | Original `~/Documents/ACT` lives inside iCloud Drive (previously had 3,094 evicted `dataless` files). | `MITIGATED` | Active dev moved to native APFS `/Users/madhuram/AixionLab/poket`; original preserved untouched |
| PG-11 | B05 | Denial Feedback | Live B01 matrix verified `POST /approvals/{id}/decision` with `decision="deny"` and `comment="Use the existing live chain..."` returns `"Control Tower decision: DENIED"` to `aixion_permission_request_hook.py` — **reviewer comment is NOT propagated to Codex (`feedback_propagated: false`)**. | `OPEN` | Add safe, redacted feedback propagation in authorized B05 slice (`backend/` + `integrations/codex/`) |
