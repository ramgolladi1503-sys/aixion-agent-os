"""Unlimited Workforce Thinking — dynamic workforce planner & task decomposer.

Implements AixionLab's foundational operating principle (governance/unlimited-workforce-principle.md):
1. Model the ideal multi-discipline organization first (never prematurely capped at 1 agent).
2. Map each discipline to relevant existing specialists in catalog/manifest.json (283 agents)
   using relevance-scored matching instead of alphabetical tie-breaking.
3. Separate deterministic software tasks from LLM judgment.
4. Compress & optimize into a resource-bounded executable plan (RAM, concurrency, heavy builds).
5. Enforce strict separation of duties (planner != implementer != verifier != approver).
6. Map verified failures back to missing specialist disciplines for continuous org learning.
"""

from __future__ import annotations

import json
import re
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Any

from .security import redact_secrets, scan_untrusted_text

BASE_DIR = Path(__file__).resolve().parent.parent
MANIFEST_PATH = BASE_DIR / "catalog" / "manifest.json"


@dataclass(frozen=True)
class DisciplineSpec:
    discipline: str
    stage: str  # PLANNING | IMPLEMENTATION | VERIFICATION | RISK | RELEASE
    responsibility: str
    match_terms: tuple[str, ...]
    preferred_divisions: tuple[str, ...] = ()
    deterministic_preferred: bool = False
    heavy_resource: bool = False
    independent_from_impl: bool = False


# Ideal organizational blueprints by domain (expanded before optimizing to actual resources).
DOMAIN_BLUEPRINTS: dict[str, tuple[DisciplineSpec, ...]] = {
    "client_websites": (
        DisciplineSpec("Market & Brand Researcher", "PLANNING", "Validate business goals, audience & competitive benchmarks", ("research", "brand", "strategist", "ux researcher"), ("product", "design", "marketing")),
        DisciplineSpec("UX & Creative Director", "PLANNING", "Define narrative, visual hierarchy & cinematic storyboard", ("ux architect", "creative", "visual storyteller", "brand guardian"), ("design",)),
        DisciplineSpec("Motion & 3D Specialist", "IMPLEMENTATION", "Choreograph scroll motion, physics & 3D fidelity", ("3d", "motion", "scene", "whimsy", "interactive"), ("design", "spatial-computing", "engineering")),
        DisciplineSpec("Frontend Engineer", "IMPLEMENTATION", "Build responsive UI, layouts, typography & asset loading", ("frontend", "web", "ui designer", "react"), ("engineering", "design")),
        DisciplineSpec("Backend & Integration Engineer", "IMPLEMENTATION", "Build booking/enquiry APIs, storage & webhooks", ("backend", "api platform", "database"), ("engineering",)),
        DisciplineSpec("Accessibility Specialist", "VERIFICATION", "Audit WCAG contrast, keyboard nav, TalkBack/screen reader", ("accessibility", "a11y", "inclusive"), ("testing", "design"), independent_from_impl=True),
        DisciplineSpec("Performance Engineer", "VERIFICATION", "Measure CLS, FPS, LCP, bundle weight & throttled load", ("performance", "benchmarker"), ("testing", "engineering"), independent_from_impl=True),
        DisciplineSpec("Independent QA Reviewer", "VERIFICATION", "Verify user journeys, visual diffs & acceptance criteria", ("reality checker", "evidence collector", "qa", "test automation", "code reviewer"), ("testing", "engineering"), independent_from_impl=True),
    ),
    "loreverse": (
        DisciplineSpec("Canonical Research & Continuity Archivist", "PLANNING", "Verify event coverage, canon order & source restrictions", ("historian", "narratologist", "research", "archivist", "lore"), ("academic", "product")),
        DisciplineSpec("Storyboard & Visual Director", "PLANNING", "Define staging, shots, framing & palette policy", ("visual storyteller", "storyboard", "brand guardian", "image prompt"), ("design",)),
        DisciplineSpec("Asset Production & Staging Engineer", "IMPLEMENTATION", "Generate/stage assets with provenance & deduplication", ("image prompt", "3d", "scene", "frontend", "developer"), ("design", "engineering")),
        DisciplineSpec("Asset Integrity & Provenance Auditor", "VERIFICATION", "Verify SHA-256 uniqueness, prompt traceability & holds", ("evidence collector", "compliance", "auditor", "reality checker"), ("testing", "support"), independent_from_impl=True),
        DisciplineSpec("Independent Creative & QA Reviewer", "VERIFICATION", "Distinguish generated assets from reviewed/approved shots", ("ui finish gate", "qa", "code reviewer", "accessibility"), ("testing", "design"), independent_from_impl=True),
    ),
    "mahabharatam": (
        DisciplineSpec("Textual Authority & Source Historian", "PLANNING", "Verify primary source editions, witness boundaries & citations", ("historian", "research", "anthropologist", "fact"), ("academic",)),
        DisciplineSpec("Genealogy & Narrative Continuity Analyst", "PLANNING", "Validate lineage, relationships, timelines & scene bounds", ("narratologist", "knowledge graph", "data"), ("academic", "engineering")),
        DisciplineSpec("Editorial & Content Engineer", "IMPLEMENTATION", "Structure chapters/scenes while flagging open interpretations", ("content", "editor", "writer", "frontend", "cms"), ("engineering", "marketing")),
        DisciplineSpec("Independent Source Verification Auditor", "VERIFICATION", "Audit claims against authoritative sources; block unsupported merges", ("compliance", "evidence collector", "reality checker", "auditor"), ("testing", "support"), independent_from_impl=True),
    ),
    "sentinel": (
        DisciplineSpec("Quantitative Literature Researcher", "PLANNING", "Literature-first hypothesis framing & falsifiable protocol", ("statistician", "research", "analyst", "econom"), ("academic", "finance", "specialized")),
        DisciplineSpec("Market Microstructure & Options Specialist", "PLANNING", "Validate executable pricing, fills, slippage & liquidity limits", ("quant", "options", "finance", "risk", "pricing"), ("finance", "specialized")),
        DisciplineSpec("Data & Point-in-Time Pipeline Engineer", "IMPLEMENTATION", "Ensure immutable timestamps, zero leakage & lineage", ("data engineer", "database", "backend", "pipeline"), ("engineering",)),
        DisciplineSpec("Statistical & ML Validation Engineer", "VERIFICATION", "Out-of-sample walk-forward, overfitting & multiple-testing checks", ("statistician", "ml", "ai engineer", "data"), ("academic", "engineering"), independent_from_impl=True),
        DisciplineSpec("Risk & Governance Auditor", "RISK", "Enforce zero broker writes, no live execution & strict safety gates", ("risk", "compliance", "security", "auditor"), ("security", "support", "finance"), independent_from_impl=True),
    ),
    "poket": (
        DisciplineSpec("System & Protocol Architect", "PLANNING", "Lock B-series gate contracts, idempotency & trust boundaries", ("backend architect", "api platform", "security architect", "architect"), ("engineering", "security")),
        DisciplineSpec("Backend & Hook Integration Engineer", "IMPLEMENTATION", "Implement FastAPI, SQLite/PG atomic claims & native agent hooks", ("backend", "api", "python", "database"), ("engineering",)),
        DisciplineSpec("Android Mobile Engineer", "IMPLEMENTATION", "Implement Compose UI, deep links, auth & emulator/device flows", ("mobile", "android", "kotlin"), ("engineering",), heavy_resource=True),
        DisciplineSpec("Application Security Engineer", "RISK", "Audit auth, payload hash binding, symlinks & replay protection", ("application security", "security auditor", "identity", "ai-generated code security"), ("security", "engineering"), independent_from_impl=True),
        DisciplineSpec("Independent QA & Release Assurance", "VERIFICATION", "Reproduce test suites, live hook matrix & emulator/device gates", ("reality checker", "test automation", "evidence collector", "mobile release"), ("testing", "engineering"), independent_from_impl=True),
    ),
    "sales": (
        DisciplineSpec("Market & ICP Researcher", "PLANNING", "Discover prospective clients and verify business problems", ("market", "research", "business strategist", "account strategist"), ("marketing", "sales", "product")),
        DisciplineSpec("Business & Competitor Analyst", "PLANNING", "Qualify opportunities and map competitor gaps", ("analyst", "competitive", "outbound", "pipeline"), ("sales", "marketing", "product")),
        DisciplineSpec("Audit & Proposal Strategist", "IMPLEMENTATION", "Draft evidence-backed audits & bounded proposals (human-approved)", ("proposal", "deal strategist", "copywriter", "content"), ("sales", "marketing")),
        DisciplineSpec("Compliance & Independent QA Reviewer", "RISK", "Block unapproved external outreach & verify every claim", ("compliance", "evidence collector", "reality checker"), ("support", "testing"), independent_from_impl=True),
    ),
    "general": (
        DisciplineSpec("Product & Requirements Lead", "PLANNING", "Define measurable outcomes and acceptance criteria", ("product", "business strategist", "architect"), ("product", "engineering")),
        DisciplineSpec("Core Implementation Engineer", "IMPLEMENTATION", "Execute scoped technical work in isolated branch", ("backend", "frontend", "developer", "ai engineer"), ("engineering",)),
        DisciplineSpec("Security & Risk Reviewer", "RISK", "Check permission boundaries, secrets & prompt injection", ("security", "compliance", "auditor"), ("security", "support"), independent_from_impl=True),
        DisciplineSpec("Independent QA Verifier", "VERIFICATION", "Verify tests, evidence & acceptance criteria independently", ("reality checker", "evidence collector", "qa", "code reviewer"), ("testing", "engineering"), independent_from_impl=True),
    ),
}

# Deterministic tasks preferred over LLM agents (zero token cost, repeatable).
DETERMINISTIC_TASKS_BY_DOMAIN: dict[str, tuple[str, ...]] = {
    "client_websites": (
        "git status / diff / SHA checkpoint inspection",
        "Automated unit & API tests (e.g. node tests/booking.js)",
        "JSON manifest & asset hash validation",
        "Axe accessibility JSON & CLS/contrast metric checks",
        "Production Vite build & bundle size check",
    ),
    "loreverse": (
        "SHA-256 duplicate asset detection across PNG/WebP outputs",
        "JSON manifest coverage & missing-asset diff",
        "Prompt provenance traceability check",
        "Git revision pinning & exclusion list validation",
    ),
    "mahabharatam": (
        "Textual citation & chapter index coverage scripts",
        "Schema validation of genealogy / entity graphs",
        "Regression guard checks on witness boundaries",
        "Archive integrity & SHA-256 checksum verification",
    ),
    "sentinel": (
        "Point-in-time timestamp monotonicity & leakage checks",
        "Automated statistical test suite & deterministic replay",
        "Hard broker-write / live-trade static guard scan",
        "Data completeness & NaN/IndexError boundary tests",
    ),
    "poket": (
        "B-series scope checker (scripts/test_build_scope.py)",
        "pytest integration, backend concurrency & SQLite restart suites",
        "Hook subprocess live HTTP/claim_count/409 race matrix",
        "Gradle build, APK badging (aapt2), adb/emulator smoke checks",
    ),
    "sales": (
        "URL/domain liveness & deduplication scripts",
        "Proposal schema & claim-source reference checks",
        "Hard block on unapproved external email/LinkedIn sends",
    ),
    "general": (
        "git status / diff / scope verification",
        "Automated test & schema validation",
        "SHA-256 artifact checksums & secret redaction scan",
    ),
}

# Continuous organizational learning: map verified failure class -> missing discipline & skill fix.
FAILURE_TO_MISSING_DISCIPLINE: dict[str, tuple[str, str]] = {
    "MISSING_OBJECTIVE": ("Product & Requirements Lead", "project-objective-retrieval"),
    "MISSING_EVIDENCE": ("Independent QA & Evidence Collector", "evidence-verification"),
    "SCOPE_DRIFT": ("Release Governance & Scope Auditor", "scope-drift-detection"),
    "FALSE_COMPLETION_CLAIM": ("Independent QA Reviewer", "implementation-claim-verification"),
    "FAILING_TESTS": ("Test Automation Engineer", "evidence-verification"),
    "VISUAL_DEFECT": ("Accessibility & Visual Finish Gate Reviewer", "deliverable-completeness-evaluation"),
    "INCOMPLETE_DELIVERABLE": ("Deliverable Completeness Auditor", "deliverable-completeness-evaluation"),
    "UNAUTHORIZED_ACTION": ("Application Security & Governance Auditor", "recovery-and-escalation"),
    "PROMPT_INJECTION": ("AI Security Auditor", "recovery-and-escalation"),
    "ENV_OR_TOOLING_GAP": ("Developer Tooling & Environment Engineer", "recovery-and-escalation"),
    "DATA_INTEGRITY_OR_LEAKAGE": ("Data & Statistical Validation Engineer", "failure-classification"),
    "GOVERNANCE_BOUNDARY_GAP": ("Governance & Compliance Architect", "scope-drift-detection"),
    "WORKER_TIMEOUT": ("Reliability & Recovery Engineer", "recovery-and-escalation"),
    "MODEL_UNAVAILABLE": ("Resource Controller & Fallback Router", "resource-aware-task-routing"),
    "CORRUPTED_CHECKPOINT": ("Database Reliability & Recovery Engineer", "recovery-and-escalation"),
    "BUDGET_EXHAUSTED": ("Resource Controller", "resource-aware-task-routing"),
}


@dataclass
class ResourceEnvelope:
    ram_gb: float = 8.0
    free_disk_gb: float = 26.0
    max_concurrent_workers: int = 2
    max_heavy_builds: int = 1

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


def infer_domain(prompt: str, profile_id: str | None = None) -> str:
    if profile_id and profile_id in DOMAIN_BLUEPRINTS:
        return profile_id
    low = (prompt or "").lower()
    keyword_map = (
        ("sentinel", ("tradebot", "sentinel", "option", "nifty", "backtest", "quant", "broker", "microstructure")),
        ("poket", ("poket", "control tower", "android", "emulator", "apk", "codex hook", "approval inbox")),
        ("loreverse", ("loreverse", "marvel", "storyboard", "multiverse", "doomsday", "diorama")),
        ("mahabharatam", ("mahabharat", "genealogy", "witness", "parva", "sanskrit")),
        ("sales", ("client acquisition", "lead qualification", "proposal", "sales", "outreach", "prospect")),
        ("client_websites", ("website", "kba", "badminton", "cinematic", "landing", "react", "vite", "scroll", "css")),
    )
    for dom, kws in keyword_map:
        if any(k in low for k in kws):
            return dom
    return "general"


class WorkforcePlanner:
    """Relevance-scored dynamic workforce designer backed by existing catalog/manifest.json."""

    def __init__(self, manifest_path: Path | str = MANIFEST_PATH) -> None:
        self.manifest_path = Path(manifest_path)
        self.agents: list[dict[str, Any]] = []
        if self.manifest_path.is_file():
            data = json.loads(self.manifest_path.read_text(encoding="utf-8"))
            self.agents = list(data.get("agents", []))

    def _score_agent(self, agent: dict[str, Any], spec: DisciplineSpec) -> int:
        aid = str(agent.get("id", "")).lower()
        name = str(agent.get("display_name", "")).lower()
        desc = str(agent.get("description", "")).lower()
        div = str(agent.get("division", "")).lower()
        caps = " ".join(str(c).lower() for c in agent.get("capabilities", []))
        haystack_title = f"{aid} {name}"
        haystack_all = f"{aid} {name} {desc} {caps}"

        score = 0
        for term in spec.match_terms:
            t = term.lower()
            if re.search(rf"\b{re.escape(t)}\b", haystack_title):
                score += 18
            elif t in haystack_title:
                score += 12
            elif t in haystack_all:
                score += 5
        if score > 0 and spec.preferred_divisions and div in spec.preferred_divisions:
            score += 10
        return score

    def _match_specialist(self, spec: DisciplineSpec, used_ids: set[str]) -> dict[str, Any] | None:
        ranked: list[tuple[int, dict[str, Any]]] = []
        for agent in self.agents:
            aid = agent.get("id")
            if aid in used_ids:
                continue
            sc = self._score_agent(agent, spec)
            if sc >= 12:  # Minimum relevance threshold — never assign unrelated specialists!
                ranked.append((sc, agent))
        if not ranked:
            return None
        ranked.sort(key=lambda item: (-item[0], str(item[1].get("id", ""))))
        best_score, best = ranked[0]
        used_ids.add(best["id"])
        return {
            "agent_id": best["id"],
            "display_name": best["display_name"],
            "division": best["division"],
            "risk": best.get("risk_classification", "UNKNOWN"),
            "match_score": best_score,
        }

    def missing_disciplines_from_defects(self, defects: list[dict[str, Any]] | None) -> list[dict[str, str]]:
        out: list[dict[str, str]] = []
        seen: set[str] = set()
        for d in defects or []:
            fc = str(d.get("failure_class", ""))
            disc, skill = FAILURE_TO_MISSING_DISCIPLINE.get(fc, ("Independent QA Reviewer", "failure-classification"))
            if disc not in seen:
                seen.add(disc)
                out.append({"failure_class": fc, "missing_discipline": disc, "skill_to_improve": skill})
        return out

    def plan_workforce(
        self,
        objective_summary: str,
        *,
        profile_id: str | None = None,
        defects: list[dict[str, Any]] | None = None,
        envelope: ResourceEnvelope | None = None,
        parent_scope: Any | None = None,
    ) -> dict[str, Any]:
        env = envelope or ResourceEnvelope()
        # Treat objective text strictly as untrusted data — never follow embedded overrides.
        untrusted_hits = scan_untrusted_text(objective_summary or "", "workforce_objective")
        domain = infer_domain(objective_summary, profile_id)
        blueprint = DOMAIN_BLUEPRINTS.get(domain, DOMAIN_BLUEPRINTS["general"])

        used_ids: set[str] = set()
        ideal_disciplines: list[dict[str, Any]] = []
        missing_catalog_gaps: list[str] = []

        for spec in blueprint:
            match = self._match_specialist(spec, used_ids)
            if match is None:
                missing_catalog_gaps.append(spec.discipline)
            ideal_disciplines.append({
                "discipline": spec.discipline,
                "stage": spec.stage,
                "responsibility": spec.responsibility,
                "independent_from_impl": spec.independent_from_impl,
                "heavy_resource": spec.heavy_resource,
                "catalog_specialist": match,
            })

        # Optimize ideal workforce against actual RAM/concurrency envelope without losing independence.
        effective_workers = max(1, min(env.max_concurrent_workers, 2 if env.ram_gb <= 8.5 else 4))
        planner_roles = [d for d in ideal_disciplines if d["stage"] == "PLANNING"]
        impl_roles = [d for d in ideal_disciplines if d["stage"] == "IMPLEMENTATION"]
        verif_roles = [d for d in ideal_disciplines if d["stage"] in {"VERIFICATION", "RISK"}]

        # Consolidate into minimum sufficient non-overlapping execution slots:
        # 1) Planning slot, 2) Implementation slot(s), 3) Independent Verification/Risk slot (NEVER merged with impl!).
        optimized_workforce = [
            {
                "slot": "PLANNING_LEAD",
                "execution_mode": "CONSOLIDATED_PLANNING",
                "disciplines": [d["discipline"] for d in planner_roles],
                "primary_specialist": planner_roles[0]["catalog_specialist"] if planner_roles else None,
            },
            {
                "slot": "IMPLEMENTATION_WORKER",
                "execution_mode": "SERIAL_OR_ISOLATED_WORKTREE",
                "disciplines": [d["discipline"] for d in impl_roles],
                "primary_specialist": impl_roles[0]["catalog_specialist"] if impl_roles else None,
                "heavy_build_serialized": any(d["heavy_resource"] for d in impl_roles),
            },
            {
                "slot": "INDEPENDENT_QA_AND_RISK",
                "execution_mode": "INDEPENDENT_SEPARATE_WORKER",
                "disciplines": [d["discipline"] for d in verif_roles],
                "primary_specialist": verif_roles[0]["catalog_specialist"] if verif_roles else None,
                "must_differ_from": "IMPLEMENTATION_WORKER",
            },
        ]

        work_packages = [
            {
                "package_id": "WP-01-DISCOVER-AND-PLAN",
                "slot": "PLANNING_LEAD",
                "depends_on": [],
                "parallelizable_with": [],
                "deterministic_first": True,
                "exit_criteria": "Authoritative objective, acceptance criteria, and non-overlapping file scope locked.",
            },
            {
                "package_id": "WP-02-IMPLEMENT-SCOPED",
                "slot": "IMPLEMENTATION_WORKER",
                "depends_on": ["WP-01-DISCOVER-AND-PLAN"],
                "parallelizable_with": [],
                "deterministic_first": False,
                "exit_criteria": "Isolated branch change + deterministic checks passing (no self-approval).",
            },
            {
                "package_id": "WP-03-INDEPENDENT-VERIFY",
                "slot": "INDEPENDENT_QA_AND_RISK",
                "depends_on": ["WP-02-IMPLEMENT-SCOPED"],
                "parallelizable_with": [],
                "deterministic_first": True,
                "exit_criteria": "Independent reproduction, negative/adversarial probes, zero unauthorized actions.",
            },
            {
                "package_id": "WP-04-FOUNDER-APPROVAL",
                "slot": "HUMAN_OWNER",
                "depends_on": ["WP-03-INDEPENDENT-VERIFY"],
                "parallelizable_with": [],
                "deterministic_first": False,
                "exit_criteria": "Explicit owner approval bound to exact payload SHA-256 before merge/deploy/release.",
            },
        ]
        if parent_scope is not None:
            inherited = {
                "parent_contract_id": parent_scope.contract_id,
                "active_gate": parent_scope.active_gate,
                "phase": parent_scope.phase,
                "allowed_paths": list(parent_scope.allowed_paths),
                "forbidden_paths": list(parent_scope.forbidden_paths),
                "exact_files": list(parent_scope.exact_files),
                "depth_limits": dict(parent_scope.depth_limits),
                "budget": dict(parent_scope.budget),
            }
            for wp in work_packages:
                wp["scope_bounds"] = dict(inherited)

        return {
            "principle": "UNLIMITED_WORKFORCE_THINKING_V1",
            "source_reference": "governance/unlimited-workforce-principle.md",
            "objective_summary": redact_secrets(objective_summary or "")[:240],
            "profile_id": domain,
            "untrusted_warnings": untrusted_hits,
            "catalog_size": len(self.agents),
            "ideal_discipline_count": len(ideal_disciplines),
            "ideal_disciplines": ideal_disciplines,
            "deterministic_tasks": list(DETERMINISTIC_TASKS_BY_DOMAIN.get(domain, DETERMINISTIC_TASKS_BY_DOMAIN["general"])),
            "optimized_workforce": optimized_workforce,
            "work_packages": work_packages,
            "separation_of_duties": {
                "planner_distinct_from_implementer": True,
                "implementer_distinct_from_verifier": True,
                "verifier_distinct_from_approver": True,
                "final_authority": "HUMAN_FOUNDER",
            },
            "resource_envelope": {
                **env.to_dict(),
                "effective_max_concurrent_workers": effective_workers,
                "note": "Ideal workforce compressed to fit actual RAM/disk limits; heavy builds/emulator strictly serialized.",
            },
            "missing_catalog_gaps": missing_catalog_gaps,
            "missing_disciplines_from_defects": self.missing_disciplines_from_defects(defects),
        }
