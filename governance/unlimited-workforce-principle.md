# Foundational Operating Principle — Unlimited Workforce Thinking

**Adopted:** 2026-12-21  
**Applies to:** All current and future AixionLab projects (Poket / Control Tower, client websites including KBA, Loreverse, Mahabharatam, Sentinel / TradeBot, sales, product innovation, content operations, career operations).  
**Inspiration & source reference:** Vaibhav Sisinty's problem-solving framework discussed in Raj Shamani's *Figuring Out* podcast, episode FO602 (~52:01–53:50): https://www.youtube.com/watch?v=Vq4w8JAWjtE&t=3121s *(conceptual inspiration only; existing AixionLab security, approval, and project-specific governance remain strictly authoritative).*

---

## Core Principle

Before solving any substantial problem, ask:

> **If AixionLab had access to an unlimited number of highly qualified employees, specialists, and departments, how would an exceptional organization solve this problem from beginning to end?**

Design the **ideal organizational workflow first**, then compress and optimize it into a bounded, resource-aware, executable AI workforce using deterministic software, reusable skills, and the existing `aixion-agent-os` catalog (283 specialists).

Unlimited workforce thinking is a **solution-design discipline**, **not** authorization for unlimited token spend, recursive agent spawning, or bypassing resource/permission boundaries.

---

## Mandatory 13-Step Procedure

1. **Define the ideal outcome** and measurable acceptance criteria.
2. **Identify all professional disciplines** required to deliver that outcome.
3. **Design the ideal team structure** across departments.
4. **Assign clear responsibilities** for each specialist role.
5. **Decompose the objective** into bounded, non-overlapping work packages.
6. **Map dependencies and parallelism** (dependent = sequential; independent = parallel).
7. **Specify required inputs**: knowledge, skills, tools, permissions, and evidence contracts.
8. **Map to existing Agent OS specialists** from `catalog/manifest.json` before inventing new definitions.
9. **Separate deterministic work** (scripts, tests, builds, hashes, schemas, git ops) from LLM judgment.
10. **Enforce independent verification** (`planning != implementation != verification != risk != approval != release`).
11. **Define escalation, recovery, and completion conditions** (fail closed on missing evidence/approval).
12. **Optimize against actual host & budget resources** (consolidate compatible roles, use skills over persistent agents, cap concurrency to RAM/storage/quota limits — currently **8 GB RAM / max 2 lightweight workers / 1 heavy build at a time** on the Apple M1 host).
13. **Execute, evaluate, correct, and repeat** until independently verified completion.

---

## Organizational Controls (Non-Negotiable)

| Control | Rule |
|---|---|
| Separation of duties | Implementation worker is NEVER the sole authority verifying its own completion. |
| Approval authority | The founder remains final authority for consequential decisions, merges, deploys, spending, external comms, and live trading bans. |
| Resource optimization | Never spawn agents to increase count. Measure effectiveness by verified outcomes, quality, latency, resource use, and reduced founder intervention. |
| Continuous learning | Every meaningful failure captures: evidence, root cause, **missing specialist discipline or procedure**, regression eval case, skill/workflow update, and verified re-test. |
| Precedence | Project-specific safety rules, `approval-policy.yaml`, `PolicyGuard`, and founder authorizations always override workflow convenience. |

---

## Operational Integration

- **Executable module:** `supervisor/workforce_planner.py` (`WorkforcePlanner`), wired into `supervisor/evaluator.py` and `bin/aixion-supervisor plan-workforce`.
- **Reusable skill:** `skills/supervisor/unlimited-workforce-planning/SKILL.md`.
- **Catalog:** Reuses `catalog/manifest.json` (283 indexed Agency Agents) with discipline-aware scoring (no competing orchestration system).
