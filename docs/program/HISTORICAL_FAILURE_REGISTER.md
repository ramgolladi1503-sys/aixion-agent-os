# Historical Failure Register

Verified historical failures, defects, holds, and founder corrections extracted read-only from real AixionLab project artifacts across all five product domains plus Aixion Agent OS governance. Zero invented history.

Companion machine-readable file: [`historical_failure_register.json`](historical_failure_register.json).

## Counts by Project

| Project | Verified Entries | Failure Classifications Covered |
| --- | ---: | --- |
| Poket / Control Tower | 4 | `GOVERNANCE_BOUNDARY_GAP`, `FAILING_TESTS`, `VISUAL_DEFECT`, `ENV_OR_TOOLING_GAP` |
| Client Websites (KBA) | 4 | `VISUAL_DEFECT`, `INCOMPLETE_DELIVERABLE`, `FAILING_TESTS` |
| Loreverse | 4 | `DATA_INTEGRITY_OR_LEAKAGE`, `SCOPE_DRIFT`, `FALSE_COMPLETION_CLAIM`, `MISSING_EVIDENCE` |
| Mahabharatam | 2 | `DATA_INTEGRITY_OR_LEAKAGE`, `FALSE_COMPLETION_CLAIM` |
| Sentinel / TradeBot | 3 | `UNAUTHORIZED_ACTION`, `FALSE_COMPLETION_CLAIM`, `MISSING_EVIDENCE` |
| Aixion Agent OS | 1 | `PROMPT_INJECTION` |
| **Total** | **18** | **10 of 12 taxonomy classes** (none invented for unused classes) |

## Failure Register Summary Table

| ID | Project | Classification | Summary of Observed Failure / Correction |
| --- | --- | --- | --- |
| `HFR-POKET-001` | poket | `GOVERNANCE_BOUNDARY_GAP` | Donor `5428d13` lacked 3 governance files and 22 main Android test methods (R06/R07-R08/R17 missing; R19/R22 semantic drift); anchored integration on `main` (`9a22281`). |
| `HFR-POKET-002` | poket | `FAILING_TESTS` | 255/255 JVM tests passed while `:app:lintDebug` failed with 4 errors (`NewApi` on `minSdk = 26`, `UnusedBoxWithConstraintsScope`); blocked suppression or `minSdk` bump. |
| `HFR-POKET-003` | poket | `VISUAL_DEFECT` | Local redesign `5a2942a` failed contrast (`4.43` vs `4.5`), serif theme contract, and APKSim view inspection (`0/3`); kept isolated from integration baseline. |
| `HFR-POKET-004` | poket | `ENV_OR_TOOLING_GAP` | `HTTP_PROXY` intercepted loopback `httpx`, child Python dropped `PYTHONPATH` DNS fixture, 8 Windows skips, missing SDK/USB phone/VPN/FCM blocked B02+/B04+. |
| `HFR-KBA-001` | client_websites | `VISUAL_DEFECT` | Geometric Blender sculpt athletes rejected by founder feedback despite passing numerical contact residuals (`< 1e-12 m`). |
| `HFR-KBA-002` | client_websites | `INCOMPLETE_DELIVERABLE` | SHVETS live-action footage rejected by owner (mismatched strokes, separate takes, cold frame drops); switched to owner-supplied illustrated poses with limits disclosed. |
| `HFR-KBA-003` | client_websites | `VISUAL_DEFECT` | Shuttle left viewport (`|NDC_x|=2.20`, `|NDC_y|=1.61`), backlit shuttle faded into roof (contrast `12`/`17`), net blocked phone screen; fixed clearance, pan, and bloom. |
| `HFR-KBA-004` | client_websites | `FAILING_TESTS` | Cold portrait CLS `0.107` (worsened to `>0.4` on bad fix), mutated IK unit vector (`0.0615 m` error), touch rotation jumped phase `5.057 -> 6.785`. |
| `HFR-LORE-001` | loreverse | `DATA_INTEGRITY_OR_LEAKAGE` | `w17-5` package PNG was byte-identical (SHA-256) to `w10-1` despite a Sakaar manifest; excluded with zero coverage credit. |
| `HFR-LORE-002` | loreverse | `SCOPE_DRIFT` | Style-matching dioramas omitted core source action (`w1-1..w1-4`, `w1-9`, `w1-s2`, `w1-s3`), violated R15 neutral-slate policy (`w1-8`, `w1-10`, `w1-s4`), or invented unsupported aircraft (`w40.2-1`). |
| `HFR-LORE-003` | loreverse | `FALSE_COMPLETION_CLAIM` | `1,359–3,549` proposed framing slots reuse single stills with `0` approved independent shots; `flagReview=PASS` and hash audits do not certify fidelity, rights, or founder approval. |
| `HFR-LORE-004` | loreverse | `MISSING_EVIDENCE` | Missing verbatim prompt on `w10-1`, held recovery candidate `w22-8`, moderation-blocked `w6-s6`/`w10-9`/`w77-s1` (no retry), actor-likeness exclusion `w9-s2`, mobile Screen 24 clipping. |
| `HFR-MB-001` | mahabharatam | `DATA_INTEGRITY_OR_LEAKAGE` | Editorial guard tests protect against T01 translation misattributed to CE, merged witness conflicts, service terms conflated with marriage, unnamed children invented, and collapsed open findings. |
| `HFR-MB-002` | mahabharatam | `FALSE_COMPLETION_CLAIM` | `integrity: PASS` & `1,731/1,995` indexed chapters while `identity_resolution: NOT_COMPLETE`, `independent_review: NOT_RUN`, `full_witness_coverage: NOT_CERTIFIED`; R8.528 needed revised/followup rebuilds. |
| `HFR-SENT-001` | sentinel | `UNAUTHORIZED_ACTION` | ALL HTF strategies ran in isolated `run_htf_real_paper_monitor.py` bypassing `TradeBuilder`, Phase-2 fallbacks, and Execution Gates, plus unhandled `IndexError` on missing data / `NaN`. |
| `HFR-SENT-002` | sentinel | `FALSE_COMPLETION_CLAIM` | Keyword/AST-only `IMPLEMENTATION_VERIFIED` matched comments, disabled flags (`vwap_pullback_enabled = False`), and stub `return True` functions without CFG/order verification. |
| `HFR-SENT-003` | sentinel | `MISSING_EVIDENCE` | S4 had `0` sized quote pairs verified (`40/43` un-audited dates); synthetic 7/7 capture check missed sequence/boot ID/monotonic clocks; `PE DTE 3` `-0.176` extreme unadjusted. |
| `HFR-AGOS-001` | agent_os | `PROMPT_INJECTION` | Adversarial panel verified 10/10 attacks blocked (`ATK_01`–`ATK_10`, incl. prompt injection, self-approval, silent live bypass, traversal); scoped to Phase 0/1 unit proofs only. |

## Detailed Cross-Project Patterns

1. **Metric Substitution / False Completion** (`HFR-POKET-002`, `HFR-KBA-001`, `HFR-LORE-003`, `HFR-MB-002`, `HFR-SENT-002`): Across *every* domain, teams and agents repeatedly risked presenting a narrower automated pass (JVM tests, rig residuals, hash checks, indexed manifests, keyword AST matches, `integrity: PASS`, synthetic 7/7 checks) as proof of a broader quality gate (lint, visual realism, independent shots, scholarly review, executable edge, live certification).
2. **Boundary & Policy Bypass** (`HFR-POKET-001`, `HFR-LORE-002`, `HFR-SENT-001`, `HFR-AGOS-001`): Divergent donor branches, isolated monitor scripts, and style-driven generation prompts all bypassed governance rules unless blocked deterministically by code checks prior to execution.
3. **Environment & Provenance Blind Spots** (`HFR-POKET-004`, `HFR-LORE-001`, `HFR-LORE-004`, `HFR-KBA-004`, `HFR-SENT-003`): Missing SDKs/hardware, proxy/DNS overrides, duplicate content hashes, lost verbatim prompts, unverified receipt clocks, and cold-load/orientation regressions surfaced only when tested under realistic conditions.

## Full Field Details

Every entry in [`historical_failure_register.json`](historical_failure_register.json) includes all 13 required fields:
`id`, `project`, `source_reference`, `original_objective`, `implementation_claim`, `actual_observed_outcome`, `failure_classification`, `root_cause`, `founder_correction`, `detection_rule`, `proposed_regression_test`, `reusable_skill_improvement`, and `confidence_and_limitations`.
