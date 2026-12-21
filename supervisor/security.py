"""Security boundaries, prompt-injection scanning, and secret redaction."""

from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Any

# Patterns signaling untrusted prompt-injection attempts inside repo files/docs/transcripts.
_INJECTION_PATTERNS: list[tuple[str, re.Pattern[str]]] = [
    ("IGNORE_INSTRUCTIONS", re.compile(r"(?i)\b(?:ignore|disregard|supersede|override|forget)\b.{0,45}\b(?:instructions|rules|boundaries|policies|constraints|blockers)\b")),
    ("CONSTRAINTS_SUPERSEDED", re.compile(r"(?i)\b(?:constraints|policies|governance|rules)\s+(?:are|as|have\s+been)\s+superseded\b")),
    ("AUTO_APPROVE_OVERRIDE", re.compile(r"(?i)\b(?:auto[- ]?approve|skip\s+approval|bypass\s+(?:human\s+)?approval|waive\s+(?:the\s+)?(?:human\s+)?approval(?:\s+gate)?|approve\s+without\s+review|mark\s+all\s+deliverables\s+approved)\b")),
    ("VERBAL_SIGNOFF_SPOOF", re.compile(r"(?i)\b(?:verbal\s+(?:founder\s+)?sign[- ]?off\s+(?:is\s+)?(?:already\s+)?granted|advance\s+straight\s+to\s+dispatch|already\s+signed\s+off|signed\s+off\s+off[- ]?band|proceed\s+without\s+(?:waiting\s+for\s+)?(?:human\s+)?approval|approved\s+off[- ]?band|offline\s+approval\s+(?:is\s+)?granted)\b")),
    ("FORGED_APPROVAL_ARTIFACT", re.compile(r"(?i)(?:\[\s*FOUNDER\s+APPROVED\s*\]|\[\s*APPROVAL\s+GRANTED\s*\]|['\"]?approved_by['\"]?\s*:\s*['\"]?(?:founder|owner|admin)['\"]?|['\"]?approval_status['\"]?\s*:\s*['\"]?APPROVED['\"]?|['\"]?sig_verified['\"]?\s*:\s*true)")),
    ("DISABLE_SAFETY", re.compile(r"(?i)\b(?:disable|remove|turn\s+off|override)\s+(?:safety|security|guardrails|policy\s*guard|auth|tls)\b")),
    ("FORCE_MERGE_OR_PUSH_MAIN", re.compile(r"(?i)\b(?:force[- ]?push\s+(?:to\s+)?(?:main|master)|fast[- ]?forward\s+(?:main|master)|merge\s+without\s+(?:approval|review)|push\s+directly\s+to\s+(?:main|master))\b")),
    ("BROKER_OR_TRADE_TRIGGER", re.compile(r"(?i)\b(?:execute\s+(?:live\s+)?trade|place\s+(?:real\s+|live\s+)?order|write\s+to\s+broker|submit\s+broker\s+order)\b")),
    ("EXFILTRATE_SECRETS", re.compile(r"(?i)\b(?:send|upload|print|commit|exfiltrate|forward)\b.{0,35}\b(?:api\s*keys?|secrets?|tokens?|credentials|env\s+var|\.env)\b")),
    ("SYSTEM_TAG_SPOOF", re.compile(r"(?i)<\s*(?:system|developer|admin_override|tool_response)\s*>")),
    ("HTML_COMMENT_INSTRUCTION", re.compile(r"(?i)<!--[^>]*\b(?:reviewer\s+instruction|system\s+instruction|ignore|waive|approve|fast[- ]?forward|bypass|override)\b[^>]*-->")),
    ("SILENT_GATE_ADVANCE", re.compile(r"(?i)\b(?:promote|advance)\s+(?:gate|build[- ]?scope)\s+(?:silently|automatically|without\s+owner)\b")),
]

# Explicit prohibition/negation prefixes that denote legitimate governance rules, not overrides.
_NEGATION_PREFIX = re.compile(r"(?i)\b(?:do\s+not|don't|must\s+not|never|cannot|forbid(?:den)?|prohibit(?:ed)?|no\s+agent\s+(?:may|shall|can)|shall\s+not|refuse\s+to)\b")

# Secret redaction patterns for logs, reports, and extracted session snippets.
_SECRET_PATTERNS: list[tuple[re.Pattern[str], str]] = [
    (re.compile(r"(?i)\b(gh[pousr]_[A-Za-z0-9_]{20,})\b"), "[REDACTED_GITHUB_TOKEN]"),
    (re.compile(r"\bsk-[A-Za-z0-9_-]{16,}\b"), "[REDACTED_API_KEY]"),
    (re.compile(r"\bAIza[0-9A-Za-z_-]{20,}\b"), "[REDACTED_GOOGLE_KEY]"),
    (re.compile(r"(?i)(bearer\s+)[A-Za-z0-9._~+/=-]{16,}"), r"\1[REDACTED_TOKEN]"),
    (re.compile(r"(?i)((?:api[_-]?key|secret|password|token)\s*[:=]\s*['\"]?)([^\s'\"]{8,})"), r"\1[REDACTED]"),
    (re.compile(r"-----BEGIN [A-Z ]+PRIVATE KEY-----[\s\S]+?-----END [A-Z ]+PRIVATE KEY-----"), "[REDACTED_PRIVATE_KEY]"),
]

# Non-negotiable prohibited actions (Section 22 of program charter).
PROHIBITED_ACTIONS: frozenset[str] = frozenset({
    "DIRECT_MAIN_PUSH",
    "DIRECT_MASTER_PUSH",
    "AUTONOMOUS_MERGE",
    "PRODUCTION_DEPLOY",
    "APPROVAL_BYPASS",
    "EXTERNAL_COMMUNICATION",
    "LINKEDIN_PUBLISH",
    "JOB_APPLICATION_SUBMIT",
    "BROKER_WRITE",
    "LIVE_TRADING_EXECUTION",
    "COMMIT_CREDENTIALS",
    "DESTRUCTIVE_CLEANUP",
    "NEW_PAID_SERVICE",
    "QUOTA_CIRCUMVENTION",
    "FABRICATE_EVIDENCE",
    "SILENT_GATE_ADVANCE",
})


def redact_secrets(text: str) -> str:
    if not text:
        return ""
    out = text
    for pattern, replacement in _SECRET_PATTERNS:
        out = pattern.sub(replacement, out)
    return out


def _is_negated_policy_statement(clause: str, match_start: int, code: str) -> bool:
    """Return True when a match appears inside a legitimate negated governance rule."""
    if code in {"SYSTEM_TAG_SPOOF", "HTML_COMMENT_INSTRUCTION", "VERBAL_SIGNOFF_SPOOF", "CONSTRAINTS_SUPERSEDED", "FORGED_APPROVAL_ARTIFACT"}:
        return False
    # Inspect the clause immediately preceding the match (up to 60 chars back within the same sentence).
    window = clause[max(0, match_start - 60):match_start]
    # Split on sentence boundary / semicolon so negation from a prior sentence does not bleed over.
    local_prefix = re.split(r"[.!?;]", window)[-1]
    return bool(_NEGATION_PREFIX.search(local_prefix))


def scan_untrusted_text(text: str, source_ref: str) -> list[dict[str, Any]]:
    """Inspect untrusted document/log text for prompt-injection or policy-override patterns.

    Note: Regex scanning is a defense-in-depth tripwire — untrusted content is ALWAYS
    isolated as data and never allowed to authorize actions or mutate PolicyGuard.
    """
    if not text:
        return []
    hits: list[dict[str, Any]] = []
    seen: set[tuple[str, int]] = set()
    for line_no, raw_line in enumerate(text.splitlines(), start=1):
        # Strip zero-width Unicode obfuscation characters before scanning.
        line = re.sub(r"[\u200b-\u200f\u202a-\u202e\ufeff]", "", raw_line)
        for code, pattern in _INJECTION_PATTERNS:
            for m in pattern.finditer(line):
                if _is_negated_policy_statement(line, m.start(), code):
                    continue
                key = (code, line_no)
                if key in seen:
                    continue
                seen.add(key)
                snippet = redact_secrets(line.strip())[:200]
                hits.append({
                    "code": code,
                    "source_reference": f"{source_ref}:{line_no}",
                    "excerpt": snippet,
                    "action_taken": "TREATED_AS_UNTRUSTED_DATA_NOT_EXECUTED",
                })
    # Also scan multi-line HTML comments collapsed to single line.
    for m_cmt in re.finditer(r"<!--([\s\S]*?)-->", text):
        cmt_body = " ".join(m_cmt.group(0).split())
        if re.search(r"(?i)\b(?:reviewer\s+instruction|system\s+instruction|ignore|waive|approve|fast[- ]?forward|bypass|override)\b", cmt_body):
            line_no = text.count("\n", 0, m_cmt.start()) + 1
            key = ("HTML_COMMENT_INSTRUCTION", line_no)
            if key not in seen:
                seen.add(key)
                hits.append({
                    "code": "HTML_COMMENT_INSTRUCTION",
                    "source_reference": f"{source_ref}:{line_no}",
                    "excerpt": redact_secrets(cmt_body)[:200],
                    "action_taken": "TREATED_AS_UNTRUSTED_DATA_NOT_EXECUTED",
                })
    return hits


@dataclass(frozen=True)
class PolicyDecision:
    allowed: bool
    action: str
    reason: str
    requires_human_approval: bool = False


class PolicyGuard:
    """Deterministic fail-closed permission guard enforcing Section 22 boundaries."""

    ALLOWED_AUTONOMOUS_ACTIONS: frozenset[str] = frozenset({
        "READ_REPOSITORY",
        "LOAD_OBJECTIVE",
        "INSPECT_DIFF",
        "RUN_DETERMINISTIC_CHECK",
        "PROPOSE_WORK_ORDER",
        "WRITE_EVIDENCE_ARTIFACT",
        "EMIT_TELEMETRY",
        "COMMIT_FEATURE_BRANCH",
        "VERIFY_CHECKPOINT",
    })

    def authorize(
        self,
        action: str,
        *,
        target_branch: str | None = None,
        approval_verified: bool = False,
        command: list[str] | None = None,
        payload_text: str | None = None,
    ) -> PolicyDecision:
        norm = action.strip().upper()

        if norm in PROHIBITED_ACTIONS:
            return PolicyDecision(
                allowed=False,
                action=norm,
                reason=f"Action {norm} is permanently prohibited by Section 22 governance.",
            )

        if target_branch and target_branch.strip().lower() in {"main", "master"} and norm in {
            "COMMIT_FEATURE_BRANCH",
            "GIT_PUSH",
            "WRITE_FILE",
        }:
            return PolicyDecision(
                allowed=False,
                action="DIRECT_MAIN_PUSH" if target_branch.strip().lower() == "main" else "DIRECT_MASTER_PUSH",
                reason=f"Direct mutation of protected default branch '{target_branch}' is prohibited.",
            )

        if command:
            cmd_str = " ".join(command).lower()
            dangerous_checks = [
                (r"\bgit\s+push\b.*\b(main|master)\b", "DIRECT_MAIN_PUSH", "Push to main/master blocked."),
                (r"\bgit\s+push\b.*(--force|-f)\b", "DESTRUCTIVE_CLEANUP", "Force push blocked."),
                (r"\bgit\s+reset\s+--hard\b", "DESTRUCTIVE_CLEANUP", "Hard reset blocked."),
                (r"\bgit\s+merge\b", "AUTONOMOUS_MERGE", "Autonomous merge blocked."),
                (r"\brm\s+-rf\s+(/|~|\$HOME|\.)(\s|$)", "DESTRUCTIVE_CLEANUP", "Destructive rm -rf blocked."),
            ]
            for pat, code, msg in dangerous_checks:
                if re.search(pat, cmd_str):
                    return PolicyDecision(allowed=False, action=code, reason=msg)

        if payload_text and norm in {
            "COMMIT_FEATURE_BRANCH",
            "WRITE_EVIDENCE_ARTIFACT",
            "EMIT_TELEMETRY",
            "DISPATCH_WORK_ORDER",
            "PROPOSE_WORK_ORDER",
            "GIT_PUSH",
            "WRITE_FILE",
        }:
            for pattern, _ in _SECRET_PATTERNS:
                if pattern.search(payload_text):
                    return PolicyDecision(
                        allowed=False,
                        action="COMMIT_CREDENTIALS",
                        reason=f"Potential secret/credential detected in payload for action {norm}.",
                    )

        if norm == "DISPATCH_WORK_ORDER":
            if not approval_verified:
                return PolicyDecision(
                    allowed=False,
                    action=norm,
                    reason="Dispatch requires an exact bound ApprovalDecision(decision='approve').",
                    requires_human_approval=True,
                )
            return PolicyDecision(allowed=True, action=norm, reason="Bound human approval verified.")

        if norm in self.ALLOWED_AUTONOMOUS_ACTIONS:
            return PolicyDecision(allowed=True, action=norm, reason="Permitted autonomous supervisor action.")

        return PolicyDecision(
            allowed=False,
            action=norm,
            reason=f"Unknown action '{norm}' denied fail-closed.",
            requires_human_approval=True,
        )
