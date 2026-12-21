# Wave 6 — Domain Evidence Evaluation Report (Upgraded Repository-Aware Discovery)

- **Raw JSON:** [wave6_domain_eval_results.json](file:///Users/madhuram/.gemini/antigravity/brain/4c9baaab-e838-4d69-9e6a-017902f5b553/scratch/wave6_domain_eval_results.json)
- **Module:** [supervisor/domain_evaluators.py](file:///Users/madhuram/AixionLab/aixion-agent-os/supervisor/domain_evaluators.py)

## Wave 5 → Wave 6 Discovery Delta

| Project | Wave 5 (Shallow / Bounded Scan) | Wave 6 (Repository-Aware Discovery) | Verdict |
| --- | --- | --- | --- |
| **Loreverse** | `MISSING_STORYBOARD`, `MISSING_COVERAGE_MANIFEST` (missed by 400-file cap!) | `codes=[]`: **`storyboard_files=12`, `diorama_shot_manifests=17`, `preproduction_manifests=26`, `coverage_files=7`, `has_continuity_bible=True`** | Fixed false-missing artifacts; visual/art approval still human-gated |
| **Mahabharatam** | `NON_GIT_WORKSPACE`, `MISSING_SOURCE_LOCATORS` | `CHECKPOINT_ARCHIVE_LAYOUT` (**`archive_dirs=44`, `prior_ledgers=30`**), `MISSING_SOURCE_LOCATORS` | Accurately recognized as checkpoint archive rather than broken Git repo |
| **KBA** | `concept=14`, `rendered=68`, `OWNER_CHECKLIST_OPEN` | `concept=12`, `rendered=71`, **`scrolling_videos=9`**, `OWNER_CHECKLIST_OPEN` | Separates functional pass, still captures, and scrolling video evidence |
| **Sentinel** | 2 regex `LOOKAHEAD_SHIFT` hits | Same 2 hits traced at line level in [SENTINEL_LOOKAHEAD_AUDIT.md](SENTINEL_LOOKAHEAD_AUDIT.md) | Both `.shift(-1)` hits classified `FALSE_POSITIVE` for feature leakage; real **PnL misalignment bug** found at `options_trading_bot_starter.py:117` |

All 4 adapters remain strictly read-only (`read_only=True`, `visual_or_domain_accepted=False`).
