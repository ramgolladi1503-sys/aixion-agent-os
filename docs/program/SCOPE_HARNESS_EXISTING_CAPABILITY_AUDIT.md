# Scope Harness — Existing Capability Audit

- **Repository:** `ramgolladi1503-sys/aixion-agent-os`
- **Baseline:** `feature/operational-supervisor-v1` @ `0c05222`
- **Working Branch:** `design/scope-harness-audit-v1`
- **Mode:** **AUDIT & DESIGN ONLY** (no production code modified, no dependencies installed, no external repos touched)
- **Active `aixion-agent-os` Task Gate:** `SCOPE_HARNESS_AUDIT_DESIGN` (separate from Poket's gate).
- **Poket Control Tower Gate Reference (read-only, cross-repository):** `/Users/madhuram/AixionLab/poket/docs/build-scope.json` (`active: "B01"`, `allowed_roots: ["backend/", "integrations/"]`). Poket's `B01` gate governs only `aixion-control-tower`, not `aixion-agent-os`.

---

## 1. End-to-End Trace: How Scope Is Currently Defined, Persisted, Checked, and Enforced

| Stage | Current Implementation | Exact Location | Status |
| --- | --- | --- | --- |
| **Policy Definition** | 4 governance gates (`GATE_SAFETY_CRITICAL`, `GATE_RELEASE_MERGE`, `GATE_DESTRUCTIVE_EXECUTION`, `GATE_ROLE_APPROVAL`) with declarative trigger expressions. | `governance/approval-policy.yaml:1-36` | **Implemented (declarative YAML only)** — not directly parsed into runtime enforcement by `supervisor/evaluator.py`. |
| **Skill Specification** | `scope-drift-detection` skill defines inputs (`allowed_paths`, `forbidden_paths`, `ignore_patterns`), procedure, forbidden-beats-allowed rule, rename check, and JSON output schema (`CLEAN`, `WARN_CREEP`, `VIOLATION_OUT_OF_SCOPE`, `VIOLATION_FORBIDDEN`, `BLOCKED`). | `skills/supervisor/scope-drift-detection/SKILL.md:1-114` | **Specified (doc/prompt contract)** — only partially realized in Python. |
| **Data Model** | `ProjectObjective` stores `allowed_paths`, `forbidden_paths`, `active_gate`, and `objective_hash`. `CorrectiveWorkOrder` stores `allowed_paths`, `prohibited_paths`, `acceptance_checks`, `risk_level`, `required_permissions`, and canonical `payload_sha256`. | `supervisor/models.py:164-189`, `25-40`, `273-297` | **Implemented.** Note: `forbidden_paths` is **not** included in `ProjectObjective.compute_hash()` (`models.py:177-186`). |
| **Persistence** | `SupervisorStore` persists runs, work orders, approvals, dispatches, and checkpoints in SQLite (`WAL`, `BEGIN IMMEDIATE`, `synchronous=FULL`) with SHA-256 verification. | `supervisor/store.py` (audited in Waves 5–6) | **Implemented.** |
| **Post-hoc Path Check** | `evaluate_project_state()` inspects union of `checkpoint.changed_files_vs_base` and `checkpoint.dirty_files` against `objective.allowed_paths` using `_normalize_repo_path()` (2-pass URL decode, `NFKC`, null-byte block, `posixpath.normpath`, symlink `resolve()`), plus `docs/evidence/` exemption and cross-repo `repo_path` equality check. | `supervisor/evaluator.py:67-115`, `188-227` | **Implemented — horizontal path check only.** `objective.forbidden_paths` is **never evaluated** in `evaluator.py:206-227`! |
| **Dispatch Enforcement** | `Dispatcher.dispatch()` checks: (a) `payload_sha256` integrity vs stored hash, (b) bound approval row for `(run_id, work_order_id, payload_sha256)`, (c) `work_order.project_name == run_record.project_name`, (d) DB-level single-flight `claim_dispatch_atomic()`. | `supervisor/dispatcher.py:118-235` | **Implemented.** Enforces integrity, project boundary, and approval binding — does **not** verify work-order `allowed_paths` is a subset of parent `ProjectObjective.allowed_paths` or check depth/budget/phase! |
| **Workforce Planning** | `WorkforcePlanner.plan_workforce()` scans `objective_summary` for untrusted prompt injection, maps domains to blueprints, caps concurrency on 8 GB RAM (`<= 2`), and emits 4 fixed work packages (`WP-01`..`WP-04`) with `separation_of_duties` flags. | `supervisor/workforce_planner.py:252-374` | **Implemented.** Does **not** propagate or intersect `allowed_paths`, `forbidden_paths`, depth limits, exclusions, or phase bounds into child `work_packages`. |
| **Control Tower Gate** | `docs/build-scope.json` defines `active: "B01"`, `accepted: {"B00": ...}`, `allowed_roots: ["backend/", "integrations/"]`, `allowed_files: []`. | `poket/docs/build-scope.json:1-12` | **Implemented in Poket** (`scripts/test_build_scope.py`), **not** ingested into Supervisor 001's `ProjectObjective`. |

---

## 2. Deterministic vs Model-Judgment Checks

- **Deterministic (zero LLM dependency):**
  - Path normalization, traversal/symlink escape blocking, and `allowed_paths` prefix matching (`supervisor/evaluator.py:67-115`, `206-227`).
  - Cross-repo `repo_path` equality check (`supervisor/evaluator.py:189-203`).
  - `payload_sha256` canonical hash recomputation (`supervisor/models.py:25-40`).
  - Cross-project dispatch guard (`supervisor/dispatcher.py:140-154`).
  - Prompt-injection / forged-approval regex tripwire (`supervisor/security.py`).
  - `ResourceBudget` counters (`max_transitions`, `max_retries`, `max_wall_seconds`, `max_adapter_calls` in `supervisor/models.py:145-153`).
  - `EvidenceContract` hash, freshness, root containment, and self-summary rejection (`supervisor/evidence_contract.py`).
- **Model-Judgment / Unenforced Today:**
  - **Vertical scope / semantic depth creep** (e.g., turning a 1-page audit into a 15-section architecture treatise inside an allowed file).
  - **Feature creep / unrequested refactoring** (`SKILL.md:42` describes line-count/dependency creep, but `evaluator.py` contains **no** diff-magnitude, section-count, or dependency-manifest check).
  - **Deliverable-count / exclusion adherence** (no deterministic check ensuring only requested files/deliverables were created or that explicitly excluded topics were omitted).
  - **Phase-change drift** (e.g., moving from `AUDIT_DESIGN` into `IMPLEMENTATION` or from `B01` into `B02` without explicit transition approval).

---

## 3. Execution Timing: Pre-Execution vs Post-Hoc

| Control Point | Timing Layer | Runs Today? | Evidence |
| --- | --- | --- | --- |
| **Before Planning (`LOAD_OBJECTIVE` → `PLAN_CORRECTION`)** | Pre-plan | **NO** | `WorkforcePlanner.plan_workforce()` accepts only free-text `objective_summary` and optional `profile_id` (`workforce_planner.py:252-259`), with no frozen Scope Contract. |
| **Before Delegation (parent → child work package / subagent)** | Pre-delegation | **NO** | `work_packages` emitted by `workforce_planner.py:314-347` carry no inherited `allowed_paths`, `forbidden_paths`, `phase`, `max_lines`, or `exclusions`. |
| **Before Dispatch (`Dispatcher.dispatch`)** | **Pre-dispatch** | **PARTIAL** | `Dispatcher.dispatch()` checks `payload_sha256`, bound approval, and `project_name` (`dispatcher.py:118-154`), but does not verify work-order paths/phase against the parent `ScopeContract`. |
| **Before Tool Execution (pre-tool hook / sandbox)** | **Pre-tool** | **NO in `aixion-agent-os`** (Poket Codex hook only) | `PolicyGuard` authorizes coarse action labels (`DISPATCH_WORK_ORDER`, etc.), not per-file/per-deliverable Scope Contract bounds. |
| **After Execution (`EVALUATE` / `VERIFY`)** | **Post-hoc Git evaluation** | **YES (horizontal paths only)** | `evaluate_project_state()` checks `changed_files_vs_base` + `dirty_files` **after** edits already occurred (`evaluator.py:206-227`). |

---

## 4. How an Agent Can Expand Document Depth Without Changing Unauthorized File Paths

Even if every modified path passes `evaluator.py:206-227`, an agent can currently cause **vertical scope drift** via:
1. **Unbounded file growth inside an allowed path:** Writing 800 lines or 12 speculative sub-sections into `docs/program/ALLOWED.md` — no `max_lines`, `max_words`, or `max_headings` cap exists.
2. **Over-engineering an allowed module:** Refactoring unrelated helpers, adding abstractions, or creating speculative dataclasses inside an allowed `supervisor/*.py` file — no diff-line-count or AST symbol-delta cap exists.
3. **Unrequested deliverable spawning inside an allowed directory:** If `allowed_paths` is `["docs/program/"]`, creating 6 unrequested markdown files passes `allowed_paths` cleanly because there is no `exact_deliverables` allowlist.
4. **Embedded `docs/evidence/` escape:** `evaluator.py:214` unconditionally exempts anything under `docs/evidence/` from `allowed_paths`, allowing unbounded unrequested files there.
5. **Phase escalation within allowed files:** Switching from design prose to production code or installing dependencies (`package.json` / `pyproject.toml`) inside a repo whose `allowed_paths` is broad.

---

## 5. Do Delegated Agents Inherit Only the Parent's Permitted Scope?

**NO.** Concrete findings:
- `WorkforcePlanner.plan_workforce()` (`workforce_planner.py:291-347`) emits generic `optimized_workforce` slots and `WP-01`..`WP-04` work packages without carrying `allowed_paths`, `forbidden_paths`, `required_permissions`, `phase`, or `budget` slices.
- There is **no** deterministic attenuation check asserting `child.allowed_paths ⊆ parent.allowed_paths`, `child.forbidden_paths ⊇ parent.forbidden_paths`, `child.budget ≤ parent.remaining_budget`, or `child.phase == parent.phase`.
- `CorrectiveWorkOrder` (`models.py:273-297`) includes `allowed_paths` and `prohibited_paths`, but `Dispatcher.dispatch()` (`dispatcher.py:118-235`) never checks that those fields are bounded by the parent `ProjectObjective` or active `build-scope.json`.

---

## 6. Reusable Open-Source Policy & Evaluation Component Comparison

*(Audit only — no dependency installed or recommended to be installed.)*

| Option | What It Provides | Fit for Minimum Extension | Decision |
| --- | --- | --- | --- |
| **Existing Python stdlib + `supervisor/` modules** | `fnmatch`/`pathlib`/`posixpath`, `hashlib`, `dataclasses`, `json`, `sqlite3`, `unittest` | Covers **100%** of Scope Contract schema validation, path/glob attenuation, forbidden-beats-allowed, diff-line/file-count caps, phase checks, and budget enforcement with **zero** new dependencies. | **REUSE (Recommended)** |
| **OPA / Rego** | General-purpose declarative policy engine | Overkill; requires external binary or Python binding, adds deployment/runtime overhead on 8 GB M1 host without solving a gap stdlib Python cannot handle. | **DO NOT ADD** |
| **Cedar (AWS)** | Principal-action-resource authorization | Strong for IAM/RBAC, weak fit for git diff magnitude, heading/line budgets, and phase/deliverable contracts. | **DO NOT ADD** |
| **JSON Schema (`jsonschema` package)** | Draft 2020-12 validation | Helpful only if arbitrary external schemas multiply; current contract has ~12 fixed fields already validated by dataclasses + unit tests. | **DEFER (No concrete gap yet)** |
| **Poket `scripts/test_build_scope.py`** | Existing repo-local B-series scope checker | Already enforces `docs/build-scope.json` (`active`, `allowed_roots`, `allowed_files`). | **REUSE AS INPUT ADAPTER** |

**Conclusion:** No third-party policy dependency is justified at v1. Reuse existing Python stdlib, `supervisor/models.py`, `supervisor/evaluator.py`, `supervisor/dispatcher.py`, and Poket's `docs/build-scope.json` format.
