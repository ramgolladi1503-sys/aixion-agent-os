# Scope Harness — Gap Matrix (Implemented vs Proposed)

- **Baseline:** `aixion-agent-os` `feature/operational-supervisor-v1` @ `0c05222`
- **Rule:** Minimum necessary delta only. No new frameworks, agents, or third-party dependencies.

| ID | Capability | Drift Type | Current Status | Exact Code Reference | Minimum Required Change (Proposed) | Priority |
| --- | --- | --- | --- | --- | --- | --- |
| **SH-01** | Evaluate `forbidden_paths` before `allowed_paths` (forbidden wins) | Horizontal | **GAP — NOT ENFORCED** | Stored in `models.py:172`, specified in `SKILL.md:39,48`, **ignored** in `evaluator.py:206-227` | Check `forbidden_paths` first in `evaluate_project_state()`; return `CRITICAL` `SCOPE_DRIFT` | **P0** |
| **SH-02** | Include `forbidden_paths` in objective hash | Horizontal | **GAP** | `models.py:177-186` omits `forbidden_paths` from `compute_hash()` | Add `forbidden_paths` (and new contract fields) to canonical SHA-256 | **P0** |
| **SH-03** | Enforce `exact_deliverables` (`allow_extra_files: false`) & control `docs/evidence/` exemption | Horizontal / Vertical | **GAP** | `evaluator.py:214` unconditionally exempts `docs/evidence/`; no `exact_files` allowlist | Add `exact_files` check + make `docs/evidence/` exemption opt-in (`allow_evidence_exemption`) | **P0** |
| **SH-04** | Enforce vertical `depth_limits` (`max_new_files`, `max_changed_files`, `max_lines_added`, `max_lines_per_doc`, `max_sections_per_doc`) | Vertical | **GAP** | Mentioned as creep heuristic in `SKILL.md:42`; absent in `evaluator.py` | Add deterministic `git diff --numstat` + markdown heading/line counter check | **P1** |
| **SH-05** | Enforce `phase` & `allowed_phase_transitions` (`AUDIT_DESIGN` vs `IMPLEMENT`, `B01` vs `B02`) | Phase-Change | **GAP** | `active_gate` stored in `models.py:173` but never enforced; Poket `docs/build-scope.json` not ingested | Add phase/gate check in evaluator & dispatcher; ingest `build-scope.json` read-only | **P0** |
| **SH-06** | Pre-delegation scope attenuation (`child ⊆ parent`) | Delegation | **GAP** | `workforce_planner.py:291-347` emits generic `work_packages` with no inherited scope bounds | Attach attenuated scope slice to child work packages & reject broadening deterministically | **P0** |
| **SH-07** | Pre-dispatch scope-bound check in `Dispatcher.dispatch()` | Horizontal / Phase-Change | **PARTIAL** | `dispatcher.py:140-154` checks `project_name` & `payload_sha256`, but not `allowed_paths`/`forbidden_paths`/`phase` vs parent objective | Validate work order scope ⊆ parent `ScopeContract` before `claim_dispatch_atomic()` | **P0** |
| **SH-08** | Rename source+destination path checking | Horizontal | **PARTIAL** | Specified in `SKILL.md:52`; `evaluator.py` checks `changed_files_vs_base` list (depends on caller passing both old+new paths) | Ensure git collector uses `--name-status` and emits both old and new rename paths | **P1** |
| **SH-09** | Dependency-manifest escalation (`package.json`, `pyproject.toml`, `requirements*.txt`) | Vertical / Phase-Change | **GAP** | Specified in `SKILL.md:42`; not checked in `evaluator.py` | Flag manifest additions/edits when not in `exact_files` or `allowed_paths` | **P1** |
| **SH-10** | Path normalization, URL/double-decode, Unicode `NFKC`, null-byte, symlink escape, cross-repo check | Horizontal | **IMPLEMENTED** | `evaluator.py:67-115`, `189-203` | Reuse as-is | — |
| **SH-11** | Bound approval + canonical `payload_sha256` + DB-level single-flight dispatch | Horizontal / Integrity | **IMPLEMENTED** | `dispatcher.py`, `store.py` (Waves 5–6) | Reuse as-is | — |
| **SH-12** | Prompt-injection / forged-approval tripwire & secret redaction | Policy Bypass | **IMPLEMENTED** | `security.py` (Waves 4–5) | Reuse as-is | — |
| **SH-13** | Resource budget counters (`max_transitions`, `max_retries`, `max_wall_seconds`, `max_adapter_calls`) | Budget | **IMPLEMENTED** | `models.py:145-153` | Reuse; pass remaining budget down to child contracts in `SH-06` | **P2** |
| **SH-14** | Evidence contract (hash, freshness, root containment, reject self-summary) | Completion Integrity | **IMPLEMENTED** | `evidence_contract.py` (Wave 6) | Reuse as-is | — |
