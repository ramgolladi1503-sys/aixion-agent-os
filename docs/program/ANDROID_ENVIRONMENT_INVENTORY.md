# Android Environment Inventory — Poket (Aixion Control Tower)

**Updated:** 2026-12-21T04:36+05:30 (pre-installation discovery)  
**Physical device status:** `PHYSICAL_DEVICE_PENDING` (emulator-first authorized for development; physical USB & cellular gates remain intact in B02/B04)

---

## 1. Discovery Findings

| Item | Discovered State | Notes |
|---|---|---|
| Host CPU | Apple M1 (`arm64`) | Must use **`arm64-v8a`** Android system image |
| Host RAM | **8 GB RAM** | Run **1 emulator only**; never overlap Gradle builds + emulator boot |
| `/` Free Disk (APFS, non-iCloud) | **31 GiB free** | Adequate for minimal SDK + 1 ARM64 system image (~3–5 GiB) |
| `ANDROID_HOME` / `ANDROID_SDK_ROOT` | Unset | Must pass `--sdk=/Users/madhuram/Library/Android/sdk` or export per session |
| `~/Library/Android/sdk` | Missing (pre-install) | Default official SDK root (outside iCloud) |
| Official Google `android-cli` | **FOUND:** `/Users/madhuram/.android/bin/android-cli` (`1.1.16717390`) | Update available: `1.1.17205650`; `android-cli info` reports `sdk: /Users/madhuram/Library/Android/sdk` |
| `adb` | **FOUND:** `/opt/homebrew/bin/adb` (`1.0.41`) | From Homebrew cask `android-platform-tools` |
| Java / JDK | **FOUND:** `/Library/Java/JavaVirtualMachines/temurin-17.jdk/Contents/Home` (`17.0.19`, `x86_64`) | Matches Poket `JavaVersion.VERSION_17` (runs via Rosetta; note `arm64` JDK 17 is faster if ever needed) |
| Android Studio | Not installed | Not required; CLI-only SDK + emulator is smaller and faster on 8 GB RAM |
| Historical emulator trace | `~/.android/medium_phone/emulator.log` (2026-10-31) | Previously ran `/Volumes/AixionAndroidSDK/emulator/emulator @medium_phone` using `system-images/android-36/google_apis_playstore/x86_64/`. That external volume is currently unmounted and used `x86_64` (suboptimal on M1). |
| `~/.android/avd` | Empty | Ready for new ARM64 AVD |

---

## 2. Poket Android Build Requirements (Verified from `mobile/android/`)

- `compileSdk = 35`
- `minSdk = 26`
- `targetSdk = 35`
- `sourceCompatibility = JavaVersion.VERSION_17`
- `targetCompatibility = JavaVersion.VERSION_17`
- `jvmTarget = "17"`
- Kotlin: `1.9.25`
- Gradle wrapper: `8.10.2`

---

## 3. Minimal Official Installation Plan (Wave 1 Step 4)

Install ONLY these official Google packages into `/Users/madhuram/Library/Android/sdk` (no x86 images, no extra API levels, no full Android Studio IDE):
1. `platform-tools`
2. `build-tools/35.0.0` (or latest `35.x` matching AGP)
3. `platforms/android-35`
4. `emulator`
5. `system-images/android-35/google_apis/arm64-v8a` (or closest official API 35 ARM64 Google APIs image)

AVD creation, boot, debug APK build, installation, and functional test matrix execute in **Wave 3** after Wave 1/2 memory-isolated steps complete.

*Post-install verification results will be appended here at the end of Wave 1 Step 4.*

---

## 4. Verified Installed Environment (2026-12-21)

- **SDK Root:** `/Users/madhuram/Library/Android/sdk` (native APFS, outside iCloud)
- **Installed Packages (`android-cli --platform=mac_arm64` + Gradle):**
  - `platform-tools` `37.0.3`
  - `build-tools/35.0.0` (`35.0.0`) + `build-tools/34.0.0` (auto-installed by Gradle)
  - `platforms/android-35` (`2.0.0`)
  - `emulator` `37.3.10` (**`Mach-O 64-bit executable arm64`**)
  - `system-images/android-35/google_apis/arm64-v8a` (`9.0.0`)
- **Acceleration:** `Hypervisor.Framework OS X Version 27.0` (`accel: 0`)
- **AVD Created:** `aixion_arm64_api35` (`~/.android/avd/aixion_arm64_api35.avd`, API 35, `arm64-v8a`, `1080×2400`, 2 GB guest RAM)
- **Gradle:** `8.10.2` cached locally at `~/.gradle/wrapper/dists/gradle-8.10.2-bin/`
- **Free Disk After SDK + Gradle + APK Build:** **`22 GiB` free** on `/` APFS
- **Emulator Verification Report:** [ANDROID_EMULATOR_VERIFICATION.md](ANDROID_EMULATOR_VERIFICATION.md) (`EMULATOR_VERIFIED` with `PG-14` B02 blocker documented; `PHYSICAL_DEVICE_PENDING`).
