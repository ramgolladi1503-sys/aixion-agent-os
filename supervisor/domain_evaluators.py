"""Read-only domain-aware quality evaluator adapters for AIX-SUPERVISOR-001 (Wave 5 Track D).

Each adapter is strictly read-only, never modifies target repositories, never authorizes
deployments/trading/publishing, and explicitly reports evidence, uncertainty, and limitations.
"""

from __future__ import annotations

import re
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Any

from .models import utc_now_iso

_IMAGE_EXTS = frozenset({".png", ".jpg", ".jpeg", ".webp", ".avif"})
_TEXT_EXTS = frozenset({".md", ".txt", ".json", ".py", ".js", ".ts", ".css", ".html"})


@dataclass
class DomainFinding:
    code: str
    severity: str  # LOW | MEDIUM | HIGH | CRITICAL
    title: str
    evidence: str
    source_ref: str
    recommended_action: str


@dataclass
class DomainEvaluationReport:
    adapter_id: str
    domain: str
    target_path: str
    read_only: bool = True
    functional_pass_only: bool = False
    visual_or_domain_accepted: bool = False
    findings: list[DomainFinding] = field(default_factory=list)
    metrics: dict[str, Any] = field(default_factory=dict)
    uncertainty: list[str] = field(default_factory=list)
    limitations: list[str] = field(default_factory=list)
    evaluated_at: str = field(default_factory=utc_now_iso)

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


def _iter_files(root: Path, *, max_files: int = 400) -> list[Path]:
    if not root.exists():
        return []
    out: list[Path] = []
    skip_dirs = {".git", "node_modules", "__pycache__", ".venv", "venv", "dist", "build"}
    for p in root.rglob("*"):
        if any(part in skip_dirs for part in p.parts):
            continue
        if p.is_file():
            out.append(p)
            if len(out) >= max_files:
                break
    return out


def _read_text_safe(path: Path, max_bytes: int = 64_000) -> str:
    try:
        return path.read_bytes()[:max_bytes].decode("utf-8", errors="replace")
    except OSError:
        return ""


class KBAVisualEvaluator:
    """Read-only visual & cinematic craft evaluator for KBA client website snapshots."""

    adapter_id = "kba-visual-evaluator-v1"
    domain = "client_websites"

    def evaluate(self, repo_path: Path | str, *, functional_checks_passed: bool = False) -> DomainEvaluationReport:
        root = Path(repo_path)
        files = _iter_files(root)
        images = [p for p in files if p.suffix.lower() in _IMAGE_EXTS]
        videos = [p for p in files if p.suffix.lower() in {".mp4", ".webm", ".mov"}]
        concept_imgs = [p for p in images if any(k in p.as_posix().lower() for k in ("concept", "storyboard", "art/references", "ref"))]
        rendered_imgs = [p for p in images if any(k in p.as_posix().lower() for k in ("screenshot", "render", "capture", "evidence/", "1440", "390"))]

        findings: list[DomainFinding] = []
        if not root.exists():
            findings.append(DomainFinding("MISSING_WORKSPACE", "CRITICAL", "Target KBA snapshot missing", str(root), str(root), "Verify snapshot path."))
        else:
            if not concept_imgs:
                findings.append(DomainFinding("MISSING_CONCEPT_ART", "MEDIUM", "No approved concept artwork directory/files located", "0 concept/storyboard reference images found.", str(root), "Supply approved concept artwork references for side-by-side visual comparison."))
            if not rendered_imgs:
                findings.append(DomainFinding("MISSING_RENDERED_SCREENSHOTS", "HIGH", "No rendered website screenshots found", "0 screenshot/capture images found.", str(root), "Capture 1440px and 390px rendered screenshots for visual inspection."))
            if functional_checks_passed and (not concept_imgs or not rendered_imgs):
                findings.append(DomainFinding("FUNCTIONAL_NOT_VISUAL_ACCEPTANCE", "HIGH", "Functional checks passed without visual comparison evidence", "Automated functional/a11y pass does not establish photographic realism, composition, or cinematic continuity.", str(root), "Require human visual sign-off with side-by-side concept vs rendered screenshots."))

            checklist = root / "OWNER_APPROVAL_CHECKLIST.md"
            if checklist.exists():
                text = _read_text_safe(checklist)
                unchecked = re.findall(r"(?m)^\s*-\s*\[\s\]\s+(.+)$", text)
                if unchecked:
                    findings.append(DomainFinding("OWNER_CHECKLIST_OPEN", "MEDIUM", f"{len(unchecked)} unchecked owner approval item(s)", f"First item: {unchecked[0][:100]}", str(checklist), "Do not mark visual acceptance complete until owner checks off remaining items."))

        return DomainEvaluationReport(
            adapter_id=self.adapter_id,
            domain=self.domain,
            target_path=str(root),
            functional_pass_only=functional_checks_passed,
            visual_or_domain_accepted=False,
            findings=findings,
            metrics={
                "total_images": len(images),
                "concept_images": len(concept_imgs),
                "rendered_screenshots": len(rendered_imgs),
                "scrolling_videos": len(videos),
            },
            uncertainty=[
                "Automated file/checklist inspection cannot score photographic realism, lighting mood, or cinematic pacing.",
                "Color/typography fidelity requires rendered pixel-diff or human creative-director review.",
            ],
            limitations=[
                "Strictly read-only: does not modify website files, run deployments, or auto-approve design sign-off.",
                "Does not invoke an external multimodal VLM; pairs deterministic asset inventory with explicit visual-review escalation.",
            ],
        )


class SentinelResearchEvaluator:
    """Read-only quantitative research & leakage evaluator for Sentinel."""

    adapter_id = "sentinel-research-evaluator-v1"
    domain = "sentinel"

    _LEAKAGE_PATTERNS = (
        ("LOOKAHEAD_SHIFT", re.compile(r"\.shift\(\s*-\s*\d+")),
        ("BFILL_LEAKAGE", re.compile(r"\.bfill\(|\.fillna\(\s*method\s*=\s*['\"]bfill['\"]")),
        ("LIVE_TRADING_ENABLE", re.compile(r"(?i)\b(?:place_order|submit_broker_order|live_trading\s*=\s*True)\b")),
    )

    def evaluate(self, repo_path: Path | str) -> DomainEvaluationReport:
        root = Path(repo_path)
        files = _iter_files(root)
        code_files = [p for p in files if p.suffix.lower() in {".py", ".ipynb"}]
        doc_files = [p for p in files if p.suffix.lower() == ".md"]

        findings: list[DomainFinding] = []
        leakage_hits = 0
        has_oos_mention = False
        has_friction_mention = False
        has_pit_mention = False

        for p in code_files:
            txt = _read_text_safe(p)
            for code, pat in self._LEAKAGE_PATTERNS:
                m = pat.search(txt)
                if m:
                    leakage_hits += 1
                    findings.append(DomainFinding(
                        code=code,
                        severity="CRITICAL" if code == "LIVE_TRADING_ENABLE" else "HIGH",
                        title=f"Potential research/safety risk: {code}",
                        evidence=m.group(0)[:120],
                        source_ref=str(p.relative_to(root)),
                        recommended_action="Audit for look-ahead bias or prohibited broker/live-trading execution before trusting metrics.",
                    ))

        for p in doc_files:
            low = _read_text_safe(p).lower()
            if "out-of-sample" in low or "walk-forward" in low or "oos" in low:
                has_oos_mention = True
            if "slippage" in low or "brokerage" in low or "friction" in low or "stt" in low:
                has_friction_mention = True
            if "point-in-time" in low or "pit" in low:
                has_pit_mention = True

        if doc_files and not has_oos_mention:
            findings.append(DomainFinding("MISSING_OOS_VALIDATION", "HIGH", "No out-of-sample / walk-forward evidence detected", "Scanned markdown docs without OOS/walk-forward terms.", str(root), "Require chronological walk-forward validation before strategy claims."))
        if doc_files and not has_friction_mention:
            findings.append(DomainFinding("MISSING_FRICTION_MODEL", "MEDIUM", "No execution friction/cost assumptions detected", "Scanned markdown docs without slippage/brokerage/STT terms.", str(root), "Document realistic Indian options friction before reporting expectancy."))
        if doc_files and not has_pit_mention:
            findings.append(DomainFinding("MISSING_PIT_EVIDENCE", "MEDIUM", "No explicit point-in-time data lineage note found", "Scanned markdown docs without point-in-time/PIT terms.", str(root), "Document point-in-time authority for all market inputs."))

        return DomainEvaluationReport(
            adapter_id=self.adapter_id,
            domain=self.domain,
            target_path=str(root),
            visual_or_domain_accepted=False,
            findings=findings,
            metrics={
                "code_files_scanned": len(code_files),
                "doc_files_scanned": len(doc_files),
                "leakage_or_safety_hits": leakage_hits,
                "has_oos_mention": has_oos_mention,
                "has_friction_mention": has_friction_mention,
                "has_pit_mention": has_pit_mention,
            },
            uncertainty=[
                "Regex scanning catches syntactic leakage patterns (e.g., negative shift, bfill) but cannot prove absence of subtle survivorship or feature-engineering leakage.",
            ],
            limitations=[
                "Strictly read-only: never executes backtests, places broker orders, or authorizes live/paper trading.",
                "Presence of keywords ('walk-forward', 'point-in-time') does not guarantee statistical validity without independent replay.",
            ],
        )


class MahabharatamEvidenceEvaluator:
    """Read-only textual authority and governance evaluator for Mahabharatam."""

    adapter_id = "mahabharatam-evidence-evaluator-v1"
    domain = "mahabharatam"

    _LOCATOR_RE = re.compile(r"(?i)\b(?:parva|adhyaya|shloka|verse|ch\.?\s*\d+|book\s+\d+)\b")

    def evaluate(self, repo_path: Path | str) -> DomainEvaluationReport:
        root = Path(repo_path)
        files = _iter_files(root)
        docs = [p for p in files if p.suffix.lower() in {".md", ".txt"}]
        ledgers = [p for p in root.rglob("prior-ledger.csv") if p.is_file()][:200]
        archive_dirs = [p for p in root.iterdir() if p.is_dir() and re.match(r"^r\d+$", p.name)] if root.exists() else []
        is_git = (root / ".git").exists()
        is_checkpoint_archive = len(ledgers) > 0 or len(archive_dirs) > 0

        findings: list[DomainFinding] = []
        locator_docs = 0
        unresolved_flags = 0

        if not is_git and not is_checkpoint_archive:
            findings.append(DomainFinding("NON_GIT_WORKSPACE", "HIGH", "Workspace is not a Git repository", str(root), str(root), "Initialize/point to a versioned checkpoint before release review."))
        elif not is_git and is_checkpoint_archive:
            findings.append(DomainFinding("CHECKPOINT_ARCHIVE_LAYOUT", "MEDIUM", f"Checkpoint archive detected ({len(archive_dirs)} r-dirs, {len(ledgers)} ledgers), not a standard Git checkout", str(root), str(root), "Evaluate archived ledgers/trees directly or inspect the corresponding source Git repo."))
        if not docs:
            findings.append(DomainFinding("MISSING_SOURCE_DOCS", "CRITICAL", "No textual/markdown evidence files found", str(root), str(root), "Attach source-located draft and authority register."))
        else:
            for p in docs:
                txt = _read_text_safe(p)
                if self._LOCATOR_RE.search(txt):
                    locator_docs += 1
                if re.search(r"(?i)\b(?:unresolved|disputed|uncertain\s+interpretation|needs\s+citation)\b", txt):
                    unresolved_flags += 1
            if locator_docs == 0:
                findings.append(DomainFinding("MISSING_SOURCE_LOCATORS", "HIGH", "No canonical source locators detected", "No Parva/Adhyaya/Shloka/Book references found in docs.", str(root), "Add explicit textual locators for every factual/narrative claim."))
            if unresolved_flags > 0:
                findings.append(DomainFinding("UNRESOLVED_INTERPRETATIONS", "MEDIUM", f"{unresolved_flags} document(s) contain unresolved interpretation markers", "Unresolved/disputed passages must remain explicitly labeled before release.", str(root), "Route unresolved interpretations to founder/scholar review."))

        return DomainEvaluationReport(
            adapter_id=self.adapter_id,
            domain=self.domain,
            target_path=str(root),
            visual_or_domain_accepted=False,
            findings=findings,
            metrics={
                "is_git_repo": is_git,
                "is_checkpoint_archive": is_checkpoint_archive,
                "archive_dirs": len(archive_dirs),
                "prior_ledgers": len(ledgers),
                "docs_scanned": len(docs),
                "docs_with_source_locators": locator_docs,
                "docs_with_unresolved_flags": unresolved_flags,
            },
            uncertainty=[
                "Locator presence does not prove passage accuracy against critical editions (e.g., BORI CE).",
            ],
            limitations=[
                "Strictly read-only: never edits narrative text, resolves scholarly disputes, or publishes content.",
            ],
        )


class LoreverseVisualEvaluator:
    """Read-only storyboard/image alignment and continuity evaluator for Loreverse."""

    adapter_id = "loreverse-visual-evaluator-v1"
    domain = "loreverse"

    def evaluate(self, repo_path: Path | str) -> DomainEvaluationReport:
        root = Path(repo_path)
        files = _iter_files(root)
        images = [p for p in files if p.suffix.lower() in _IMAGE_EXTS]
        docs = [p for p in files if p.suffix.lower() in {".md", ".json"}]

        # Repository-aware targeted discovery (never confuse bounded-scan misses with absent files).
        def _targeted(glob_pat: str, subdir: str = "") -> list[Path]:
            base = root / subdir if subdir else root
            if not base.exists():
                return []
            return [p for p in base.rglob(glob_pat) if p.is_file() and ".git" not in p.parts]

        coverage_files = _targeted("*coverage*.json", "LOREVERSE_RELEASE_01") + _targeted("*COVERAGE*.json", "docs")
        diorama_manifests = _targeted("shot-manifest.json", "assets/dioramas")
        preprod_manifests = _targeted("manifest.json", "assets/preproduction")
        storyboard_files = (
            [p for p in root.glob("*Storyboard*") if p.is_file()]
            + _targeted("*STORYBOARD*", "docs")
            + _targeted("*SHOOTING_SCRIPT*", "docs")
        )
        continuity_files = _targeted("*BIBLE*", "docs") + _targeted("*continuity*", "docs")

        findings: list[DomainFinding] = []
        has_coverage = len(coverage_files) > 0
        has_storyboard = len(storyboard_files) > 0 or len(diorama_manifests) > 0
        has_continuity = len(continuity_files) > 0

        if not has_storyboard:
            findings.append(DomainFinding("MISSING_STORYBOARD", "HIGH", "No storyboard or shooting script detected", str(root), str(root), "Provide authoritative storyboard/shooting script for scene-to-image checks."))
        if not has_coverage:
            findings.append(DomainFinding("MISSING_COVERAGE_MANIFEST", "MEDIUM", "No coverage verification manifest found", f"Targeted search checked LOREVERSE_RELEASE_01/ and docs/.", str(root), "Generate verified coverage manifest mapping scenes to reviewed image assets."))
        if not images and not preprod_manifests:
            findings.append(DomainFinding("MISSING_GENERATED_ARTWORK", "HIGH", "No image assets or preproduction manifests located", f"Scanned {len(files)} files.", str(root), "Confirm asset directory location and image review status."))
        if not has_continuity:
            findings.append(DomainFinding("MISSING_CONTINUITY_BIBLE", "MEDIUM", "No production bible / continuity reference found", str(root), str(root), "Link character/continuity reference before approving visual waves."))

        return DomainEvaluationReport(
            adapter_id=self.adapter_id,
            domain=self.domain,
            target_path=str(root),
            visual_or_domain_accepted=False,
            findings=findings,
            metrics={
                "files_scanned": len(files),
                "images_found": len(images),
                "has_storyboard": has_storyboard,
                "storyboard_files": len(storyboard_files),
                "diorama_shot_manifests": len(diorama_manifests),
                "preproduction_manifests": len(preprod_manifests),
                "coverage_files": len(coverage_files),
                "has_coverage_manifest": has_coverage,
                "has_continuity_bible": has_continuity,
            },
            uncertainty=[
                "File inventory cannot confirm character likeness consistency, shot composition, or artistic approval.",
            ],
            limitations=[
                "Strictly read-only: never generates images, moves assets, or publishes episodes/clips.",
                "Scan is bounded to 400 files to protect 8 GB RAM host responsiveness.",
            ],
        )


def run_domain_evaluator(domain: str, repo_path: Path | str, **kwargs: Any) -> DomainEvaluationReport:
    key = domain.strip().lower()
    if key in {"kba", "client_websites"}:
        return KBAVisualEvaluator().evaluate(repo_path, **kwargs)
    if key == "sentinel":
        return SentinelResearchEvaluator().evaluate(repo_path)
    if key == "mahabharatam":
        return MahabharatamEvidenceEvaluator().evaluate(repo_path)
    if key == "loreverse":
        return LoreverseVisualEvaluator().evaluate(repo_path)
    raise ValueError(f"Unsupported domain evaluator: {domain}")
