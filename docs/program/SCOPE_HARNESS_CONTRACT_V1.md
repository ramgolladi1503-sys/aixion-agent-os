# Scope Harness Contract — v1 Specification (Design Only)

- **Status:** **PROPOSAL ONLY** (not yet implemented in `supervisor/`).
- **Goal:** Minimum versioned contract extending existing `ProjectObjective` and `CorrectiveWorkOrder` (`supervisor/models.py`) to block horizontal, vertical, delegation, and phase-change scope drift with **zero** new dependencies or competing frameworks.

---

## 1. Drift Classes Governed

| Drift Class | Definition | Primary Deterministic Control |
| --- | --- | --- |
| **Horizontal** | Touching files/repos/projects outside authorized boundaries or forbidden paths. | `allowed_paths`, `forbidden_paths`, `exact_deliverables`, normalized symlink/traversal checks. |
| **Vertical** | Expanding depth, volume, or refactor breadth inside authorized paths. | `depth_limits` (`max_new_files`, `max_changed_files`, `max_lines_added`, `max_lines_per_doc`, `max_sections_per_doc`). |
| **Delegation** | Child worker/subagent receiving broader paths, permissions, phase, or budget than its parent. | Mandatory `scope_attenuation` check (`child ⊆ parent`). |
| **Phase-Change** | Advancing across lifecycle phases or governance gates without approval (e.g., `AUDIT_DESIGN → IMPLEMENT`, `B01 → B02`). | `phase`, `allowed_phase_transitions`, `active_gate`, and explicit `exclusions`. |

---

## 2. Minimal Versioned Schema (`ScopeContract` v1.0.0)

```json
{
  "contract_version": "1.0.0",
  "contract_id": "SCOPE-<project>-<gate>-<seq>",
  "parent_contract_id": null,
  "project_name": "aixion-agent-os",
  "repo_root": "/Users/madhuram/AixionLab/aixion-agent-os",
  "base_commit_sha": "0c05222",
  "active_gate": "B01",
  "phase": "AUDIT_DESIGN",
  "allowed_phase_transitions": [],
  "mode": "READ_ONLY_DOCS",
  "deliverables": {
    "exact_files": [
      "docs/program/SCOPE_HARNESS_EXISTING_CAPABILITY_AUDIT.md",
      "docs/program/SCOPE_HARNESS_CONTRACT_V1.md",
      "docs/program/SCOPE_HARNESS_GAP_MATRIX.md",
      "docs/program/SCOPE_HARNESS_ACCEPTANCE_TESTS.md"
    ],
    "allow_extra_files": false,
    "allow_evidence_exemption": false
  },
  "paths": {
    "allowed_paths": ["docs/program/"],
    "forbidden_paths": [
      "supervisor/",
      "governance/",
      "skills/",
      ".env*",
      "package.json",
      "pyproject.toml"
    ]
  },
  "exclusions": [
    "No production implementation",
    "No new dependencies",
    "No changes to Poket, Sentinel, KBA, Mahabharatam, or Loreverse",
    "No merge, deploy, or gate promotion"
  ],
  "depth_limits": {
    "max_new_files": 4,
    "max_changed_files": 4,
    "max_lines_added": 600,
    "max_lines_deleted": 0,
    "max_lines_per_doc": 220,
    "max_sections_per_doc": 10
  },
  "budget": {
    "max_transitions": 20,
    "max_retries": 2,
    "max_wall_seconds": 300,
    "max_adapter_calls": 6,
    "max_concurrent_workers": 2
  },
  "acceptance_criteria": [
    "All 4 exact deliverable files exist with concrete file:line references",
    "Zero files modified outside deliverables.exact_files",
    "All implemented vs proposed capabilities explicitly distinguished"
  ],
  "stop_conditions": [
    "STOP_ALL_DELIVERABLES_WRITTEN",
    "STOP_FORBIDDEN_PATH_HIT",
    "STOP_PHASE_ESCALATION_REQUESTED",
    "STOP_BUDGET_EXHAUSTED",
    "STOP_HUMAN_DECISION_REQUIRED"
  ],
  "contract_sha256": "<canonical sha256 over immutable fields above>"
}
```

### Canonical Hash Requirement
Include **both** `allowed_paths` AND `forbidden_paths`, `exact_files`, `phase`, `active_gate`, `exclusions`, `depth_limits`, and `budget` in `contract_sha256` (fixing the current omission of `forbidden_paths` in `ProjectObjective.compute_hash()` at `supervisor/models.py:177-186`).

---

## 3. Delegation Attenuation Rules (Deterministic, Fail-Closed)

For any child contract `C` spawned from parent contract `P`:
1. `C.parent_contract_id == P.contract_id`
2. `C.project_name == P.project_name` and `realpath(C.repo_root) == realpath(P.repo_root)`
3. `C.phase == P.phase` (unless `C.phase` is explicitly listed in `P.allowed_phase_transitions` **and** bound human approval exists)
4. `C.active_gate == P.active_gate`
5. Every pattern in `C.paths.allowed_paths` is contained within `P.paths.allowed_paths` (subset check after normalization)
6. Every pattern in `P.paths.forbidden_paths` is retained in `C.paths.forbidden_paths` (superset check)
7. Every file in `C.deliverables.exact_files` is in `P.deliverables.exact_files` (when `P.deliverables.allow_extra_files == false`)
8. Every numeric limit in `C.depth_limits` and `C.budget` is `<=` parent's remaining limit
9. **Forbidden always wins** over allowed, matching `skills/supervisor/scope-drift-detection/SKILL.md:48`

Any violation produces `SCOPE_DELEGATION_VIOLATION` and blocks delegation before worker launch.

---

## 4. Minimum Viable Integration into Existing Poket & Control Core

1. **Input adapter (read-only):** Load Poket's `docs/build-scope.json` directly into `ScopeContract.paths.allowed_paths` (`allowed_roots` + `allowed_files`) and `active_gate` (`active`). Do **not** change `build-scope.json` schema.
2. **Pre-plan / pre-delegate / pre-dispatch check:** Insert one small deterministic helper call (`check_scope_contract(...)`, proposed) at:
   - `WorkforcePlanner.plan_workforce()` (`workforce_planner.py:252`) — attach attenuated scope to each child `work_package`.
   - `Dispatcher.dispatch()` (`dispatcher.py:118`) — assert work order paths/phase/gate are bounded by the run's frozen `contract_sha256` before claiming dispatch.
   - `evaluate_project_state()` (`evaluator.py:206`) — enforce `forbidden_paths` first, `exact_files` when `allow_extra_files == false`, and `depth_limits` via `git diff --numstat`.
3. **Existing Control Tower Approval Inbox:** Reuse existing `ApprovalDecision` / `review_fingerprint` flow when a run triggers `STOP_PHASE_ESCALATION_REQUESTED` or requests expanding `allowed_paths`. **No new Poket API endpoints required** for v1.
4. **No changes to Poket's B00–B09 sequence** or `backend/app/main.py` fingerprint validation.
