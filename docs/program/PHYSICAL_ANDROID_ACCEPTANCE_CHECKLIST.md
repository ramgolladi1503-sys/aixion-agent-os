# Wave 5 — Physical Android Device Preparation & Acceptance Checklist

- **Device Status:** **`PHYSICAL_DEVICE_PENDING`** (no physical Android handset connected during Wave 5)
- **Verified APK Path:** `/Users/madhuram/AixionLab/poket/mobile/android/app/build/outputs/apk/debug/app-debug.apk`
- **APK Size:** `12 MB`
- **APK SHA-256:** `5e63f658c6b6b11abd0efcb2b984959304b0f3bd1fef5ac1fac9ab6bb182397a`
- **Poket Source Commit:** `fix/b02-android-approval-contract` @ `69aba66d`
- **Android Unit Tests:** `49` suites, `200` tests, `0` failures, `0` errors

## Installation Instructions (When Handset Is Available)
1. Enable **Developer options → USB debugging** on the Android handset.
2. Connect via USB and confirm serial: `adb devices -l`.
3. Verify APK integrity before installing:
   ```bash
   shasum -a 256 /Users/madhuram/AixionLab/poket/mobile/android/app/build/outputs/apk/debug/app-debug.apk
   # Expect: 5e63f658c6b6b11abd0efcb2b984959304b0f3bd1fef5ac1fac9ab6bb182397a
   ```
4. Install debug build: `adb install -r <apk-path>`.

## Secure Backend Connectivity (No Unauthenticated Public Exposure)
- **Debug APK default API URL** targets emulator loopback (`http://10.0.2.2:8000/`).
- For a **USB-connected physical handset** against a local authenticated backend (`AIXION_AUTH_ENABLED=true`):
  - Use `adb reverse tcp:8000 tcp:8000` and rebuild debug APK with `-PAIXION_API_BASE_URL=http://127.0.0.1:8000/` — keeps traffic strictly local over USB!
- For **LAN / remote testing**:
  - Do **not** expose an unauthenticated backend publicly.
  - Require HTTPS/TLS termination or private WireGuard/Tailscale tunnel plus `AIXION_AUTH_ENABLED=true` and strong `AIXION_JWT_SECRET`.

## Physical-Device Acceptance Checklist
- [ ] Verify APK SHA-256 matches `5e63f658...`
- [ ] Install & launch on physical handset (record model, Android version, API level)
- [ ] Authenticate with owner credentials (no stale pre-login HTTP 401 errors)
- [ ] Confirm real project name displayed (not `"Project"`)
- [ ] Trigger live Codex hook request → review exact command → check acknowledgment → **Approve** → verify hook returns `allow`
- [ ] Trigger live Codex hook request → **Reject** → verify hook returns `deny`
- [ ] Confirm duplicate/stale/409 handling fails closed without auto-retry
- [ ] Toggle Wi-Fi/cellular disconnect & reconnect → verify graceful error feedback and recovery
- [ ] Force-stop & relaunch app → verify session persistence
- [ ] Confirm `Approvals → History` matches backend immutable audit log
- [ ] Verify USB disconnect / battery optimization / background wake behavior
- [ ] Record screenshots + `adb logcat` crash check (`0` `AndroidRuntime:E`)

Do **not** replace `PHYSICAL_DEVICE_PENDING` with `PHYSICAL_DEVICE_VERIFIED` until all applicable items above are executed on real hardware.
