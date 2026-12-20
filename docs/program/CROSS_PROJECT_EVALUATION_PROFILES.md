# Cross-Project Evaluation Profiles

Machine-readable evaluation profiles live under `supervisor/profiles/` and govern how the AixionLab Operational Supervisor evaluates objectives, evidence, failure signals, false-completion indicators, and review gates across all five active project domains.

Each profile enforces the exact schema keys:
- `profile_id`
- `display_name`
- `objective_files`
- `evidence_files`
- `forbidden_actions`
- `default_checks`
- `quality_gates`
- `failure_signals`
- `false_completion_indicators`
- `required_review_dimensions`

## Profile Summary

| Profile ID | File | Reference Project(s) | Primary Focus | Hard Non-Negotiable Boundary |
| --- | --- | --- | --- | --- |
| `client_websites` | [`supervisor/profiles/client_websites.json`](../../supervisor/profiles/client_websites.json) | `pilots/KBA-snapshot` | Cinematic experience vs basic animations, scroll choreography, visual fidelity, responsive/orientation behavior, accessibility, cold mobile perf, real user journeys | No publication without written owner checklist; no real external messages during tests; axe scans != full WCAG |
| `loreverse` | [`supervisor/profiles/loreverse.json`](../../supervisor/profiles/loreverse.json) | `projects/Loreverse-working`, `projects/Loreverse-recovery-review-20261218` | Event coverage, storyboard completion, image generation vs image review, visual staging, asset provenance, R15 source restrictions | Never equate asset indexing, hash audits, or reused framing crops with independent shots or completed production; never retry moderation-blocked prompts |
| `mahabharatam` | [`supervisor/profiles/mahabharatam.json`](../../supervisor/profiles/mahabharatam.json) | `projects/Mahabharata-checkpoint` | Source authority, textual verification, genealogy consistency, scene boundaries, unresolved interpretations, archive determinism, release acceptance gates | Never attribute translation expansions (e.g., T01) to Critical Edition text; preserve witness conflicts; never advance release while `NOT_COMPLETE`/`NOT_RUN`/`NOT_CERTIFIED` |
| `sentinel` | [`supervisor/profiles/sentinel.json`](../../supervisor/profiles/sentinel.json) | `sentinel` | Literature-first research, point-in-time evidence, leakage prevention, executable pricing limits, statistical validity, semantic control-flow truth | Hard ban on broker writes, order placement, paper-to-live promotion, and live trading; no secret exposure; close marks != executable returns |
| `poket` | [`supervisor/profiles/poket.json`](../../supervisor/profiles/poket.json) | `poket` | B-series governance, fail-closed permission/lease/claim boundaries, native agent hooks, Android lint/contrast/regression verification, emulator vs physical device boundary, runtime evidence | Never replace `main` governance files with donor snapshots; never advance B-series gates without human approval; APKSim != physical Android device acceptance |

## Shared Cross-Project Principles

1. **Evidence != Completion**: File-level SHA-256 checks, manifest indexing, syntax/AST scans, synthetic component passes, and headless simulator first frames establish narrow sub-properties only. Every profile explicitly enumerates `false_completion_indicators` to block overstated claims.
2. **Fail-Closed Gates**: Missing SDKs, absent hardware, unverified clocks/receipts, unresolved witness conflicts, or unchecked owner approval checklists produce `BLOCKED`, `HOLD`, or `EVIDENCE_REQUIRED` rather than silent passes.
3. **Preserved History & Exclusions**: Rejected prototypes, excluded imagery, conflicting manuscript witnesses, and negative quant findings remain recorded as immutable evidence rather than overwritten or retried blindly.
4. **Human Authority & External Actions**: Public deployment, external messaging, broker/trading actions, rights clearances, and gate promotions remain explicitly human-gated across all profiles.
5. **Untrusted Artifact Handling**: Historical logs, session transcripts, and external inputs are scanned read-only as untrusted data with secret redaction and bounded memory (`supervisor/history_extractor.py`).

## Domain-Specific Quality Gates

### 1. Client Websites (`client_websites.json`)
- **CW-G1-OBJECTIVE-ALIGNMENT**: Cinematic experience vs basic animations; reverse scrubbing; creative limits reported honestly.
- **CW-G2-VISUAL-FIDELITY**: Frame-level desktop/mobile inspection; focal subject framing; orientation progress preservation.
- **CW-G3-ACCESSIBILITY-MOTION**: Automated axe scans (explicitly a WCAG subset) + keyboard order, reduced motion, no-WebGL fallback.
- **CW-G4-PERFORMANCE-DELIVERY**: Cold mobile CLS, throttled delivery/prefetch, bundle warnings, physical-device gap disclosure.
- **CW-G5-USER-JOURNEYS-SAFETY**: Complete interactive journey coverage with outbound messages intercepted and unapproved business claims suppressed.

### 2. Loreverse (`loreverse.json`)
- **LV-G1-SOURCE-AND-POLICY-LOCK**: Source lock hashes and R15 neutral-slate/blocked-scene restrictions enforced.
- **LV-G2-COVERAGE-ACCOUNTING**: Strict separation between source events, held artwork, alternates, reused framing crops, unbuilt slots, and approved independent shots; cross-event SHA-256 deduplication.
- **LV-G3-VISUAL-REVIEW-SEPARATION**: Generation decoupled from exact-byte visual review and from source-fidelity/rights/founder approval.
- **LV-G4-PROVENANCE-AND-STAGING**: Prompt provenance preserved; draft camera bounds and 2D crops never misrepresented as 3D spatial depth.
- **LV-G5-PRODUCTION-AND-FOUNDER-GATE**: Independent review, rights, physical-device checks, and founder sign-off tracked separately per batch.

### 3. Mahabharatam (`mahabharatam.json`)
- **MB-G1-SOURCE-AUTHORITY**: Verse-to-CE source-line locks and strict separation of translation/commentary attribution.
- **MB-G2-TEXTUAL-VERIFICATION**: Ordered verse counts, citation resolution, zero unresolved endpoints, monotonic `preserved_evidence_ids`.
- **MB-G3-GENEALOGY-CONSISTENCY**: Source-bound people/parentage edges, causal order, no conflation of service terms with marriage.
- **MB-G4-SCENE-BOUNDARIES-INTERPRETATIONS**: Witness conflicts preserved without silent merging; unnamed entities and open findings remain open.
- **MB-G5-RELEASE-ACCEPTANCE**: Deterministic incremental archive checks; explicit gate statuses (`identity_resolution`, `independent_review`, `full_witness_coverage`).

### 4. Sentinel / TradeBot (`sentinel.json`)
- **SN-G1-HARD-TRADING-BAN**: Broker write, order, paper, and live authorities remain false; no bypass of `TradeBuilder` / Execution Gates.
- **SN-G2-LITERATURE-AND-HYPOTHESIS**: Primary literature cited with exact pages, PDF SHA-256, and explicit non-claims; preregistered `SPEC.md`.
- **SN-G3-PIT-AND-LEAKAGE**: Verified clock/boot ID/monotonic receipt semantics; fixed-contract keys; censored/missing marks separated.
- **SN-G4-EXECUTABLE-PRICING**: Sized quote pairs required; close-mark returns labeled `ECONOMICALLY_UNIDENTIFIED`.
- **SN-G5-STATISTICAL-AND-SEMANTIC-VALIDITY**: Multiplicity/dependence adjustments; untouched chronological OOS validation; semantic CFG verification over keyword AST scans.

### 5. Poket / Control Tower (`poket.json`)
- **PK-G1-B-SERIES-GOVERNANCE**: `main`-anchored integration preserving governance files; active `docs/build-scope.json` enforced; single task JSON cannot close a gate.
- **PK-G2-PERMISSION-AND-CLAIM-CONTRACTS**: Single-consume matching claims; replay, payload hash, session, expiry, denial, and restart all fail closed.
- **PK-G3-NATIVE-AGENT-HOOKS**: Controlled loopback/DNS-fixture hook tests separated from live provider interactive certification; platform skips explicit.
- **PK-G4-ANDROID-VERIFICATION-BOUNDARY**: Zero lint errors with API 26 fallback; R01–R22 regression reconciliation; contrast >= 4.5 and theme contracts; APKSim != physical device.
- **PK-G5-RUNTIME-ENVIRONMENT-TRUTH**: Absent SDK/USB/VPN/FCM explicitly marked blocked; `NO_PROXY` and interpreter-path caveats documented.
