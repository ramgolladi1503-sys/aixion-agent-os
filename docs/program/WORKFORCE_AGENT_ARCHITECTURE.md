# Wave 5 — Future Workforce Agent Architecture (Design Only)

> **Status:** Design specification only. Agents `002`–`005` remain **deferred** until Supervisor `001` completes founder acceptance and remaining physical-device/TUI gates.

## Unlimited Workforce Thinking Applied to 8 GB RAM Reality
Design the ideal specialist team first, then map onto the actual Apple M1 **8 GB RAM / 20 GiB free APFS** compute envelope:
- **Hard local concurrency cap:** at most **2** lightweight Python/analysis tasks concurrently; **never** run Gradle + Android Emulator + heavyweight LLM sessions simultaneously.
- **Reuse Supervisor `001` primitives** (`SupervisorStore`, `PolicyGuard`, `Dispatcher`, `WorkforcePlanner`, `DomainEvaluationReport`) — zero competing orchestrators.

## Specialist Agent Catalog (Post-Supervisor-001)

| Agent ID | Role | Core Responsibilities | Authority Boundary | Dependencies | Evaluation Method |
| --- | --- | --- | --- | --- | --- |
| **Agent 002** | Sales & Client Acquisition | Discover prospects, diagnose website/automation gaps, draft audits & proposals | **Draft-only.** Zero autonomous outreach, emails, or pricing commitments | KBA visual evidence, founder offer sheet | Conversion rate, accuracy of audited claims, 0 unauthorized sends |
| **Agent 003** | Market Intelligence & Product Innovation | Track emerging AI capabilities, market bottlenecks, competitor diffs, validation experiments | **Research-only.** Zero paid API signups or product launches | Authorized web/research tools | Verified-vs-hypothesis ratio, citation provenance |
| **Agent 004** | LinkedIn Content | Extract verified daily project milestones & lessons into draft posts + visual briefs | **Draft-only.** Zero autonomous publishing | `MASTER_EXECUTION_JOURNAL.md`, verified git commits | Factual accuracy vs source commits, 0 unauthorized posts |
| **Agent 005** | Career Operations | Match verified skills to roles, draft tailored resumes/cover letters, track applications | **Draft-only.** Zero autonomous submissions or recruiter messages | Founder CV, verified project portfolio | Role-fit precision, zero fabricated credentials, 0 unauthorized submits |
| **Shared Resource Controller** | Compute & Quota Scheduler | Enforce 8 GB RAM/disk gates, bounded retry budgets, checkpoint handoffs | Cannot bypass provider quotas or rotate accounts to evade limits | `SupervisorStore` telemetry | OOM count = 0, graceful backpressure, clean resume rate |

## Non-Negotiable Separation of Duties
Every future agent inherits Supervisor `001`'s separation:
1. **Planner / Drafter** produces bounded proposal + evidence links.
2. **Independent Verifier** checks claims against authoritative artifacts.
3. **PolicyGuard** blocks all prohibited external actions (`LINKEDIN_PUBLISH`, `JOB_APPLICATION_SUBMIT`, `EXTERNAL_COMMUNICATION`, `BROKER_WRITE`, `LIVE_TRADING_EXECUTION`, `PRODUCTION_DEPLOY`).
4. **Founder** remains sole authority for publishing, outreach, merging, deploying, or spending.
