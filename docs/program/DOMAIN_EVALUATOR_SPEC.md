# Wave 5 — Read-Only Domain Evaluator Specification & Pilot Results

- **Module:** [supervisor/domain_evaluators.py](file:///Users/madhuram/AixionLab/aixion-agent-os/supervisor/domain_evaluators.py)
- **Tests:** [tests/test_domain_evaluators.py](file:///Users/madhuram/AixionLab/aixion-agent-os/tests/test_domain_evaluators.py) (`4/4` passing)
- **Raw Evidence JSON:** [wave5_domain_eval_results.json](file:///Users/madhuram/.gemini/antigravity/brain/4c9baaab-e838-4d69-9e6a-017902f5b553/scratch/wave5_domain_eval_results.json)
- **Execution Mode:** Strictly read-only (`read_only=True`, `visual_or_domain_accepted=False` by design). No adapter may deploy websites, place trades, edit source text, or publish content.

## Implemented Adapters & Live Workspace Findings

| Adapter ID | Domain | Target Workspace | Key Metrics | Findings |
| --- | --- | --- | --- | --- |
| `kba-visual-evaluator-v1` | `client_websites` | `/Users/madhuram/AixionLab/pilots/KBA-snapshot` | `total_images=124`, `concept_images=14`, `rendered_screenshots=68` | `1` (`OWNER_CHECKLIST_OPEN`) |
| `sentinel-research-evaluator-v1` | `sentinel` | `/Users/madhuram/sentinel` | `code_files_scanned=60`, `doc_files_scanned=185`, `leakage_or_safety_hits=2`, `oos=True`, `friction=True`, `pit=True` | `2` (`LOOKAHEAD_SHIFT`, `LOOKAHEAD_SHIFT`) |
| `mahabharatam-evidence-evaluator-v1` | `mahabharatam` | `/Users/madhuram/projects/Mahabharata-checkpoint` | `is_git_repo=False`, `docs_scanned=10`, `docs_with_source_locators=0` | `2` (`NON_GIT_WORKSPACE`, `MISSING_SOURCE_LOCATORS`) |
| `loreverse-visual-evaluator-v1` | `loreverse` | `/Users/madhuram/projects/Loreverse-working` | `files_scanned=400` (bounded), `images_found=40`, `has_continuity_bible=True` | `2` (`MISSING_STORYBOARD`, `MISSING_COVERAGE_MANIFEST`) |

## Contract Guarantees
Every `DomainEvaluationReport` explicitly includes:
- `read_only: bool` (always `True`)
- `functional_pass_only: bool` (distinguishes automated pass from visual/domain acceptance)
- `visual_or_domain_accepted: bool` (always `False` pending human/owner sign-off)
- `findings[]` with `code`, `severity`, `title`, `evidence`, `source_ref`, `recommended_action`
- `uncertainty[]` documenting what deterministic inspection cannot prove
- `limitations[]` documenting scan bounds and non-authorization rules

## Explicit Limitations
- **KBA:** Does not invoke a multimodal VLM for pixel-level lighting/realism scoring; pairs asset inventory + checklist gate with explicit human visual sign-off.
- **Sentinel:** Detects syntactic look-ahead/live-trading patterns (`.shift(-n)`, `.bfill`, `place_order`), not subtle survivorship bias. Keyword presence does not establish statistical validity.
- **Mahabharatam:** Presence of locator terms (`Parva`, `Adhyaya`, `Shloka`) does not verify factual accuracy against critical editions.
- **Loreverse:** File scan is bounded to `400` files to protect the 8 GB RAM host; `MISSING_STORYBOARD` / `MISSING_COVERAGE_MANIFEST` may live outside the first 400 traversed paths and should be verified against explicit manifest paths in the next iteration.
