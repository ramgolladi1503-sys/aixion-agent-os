#!/usr/bin/env python3
"""Read-only, bounded-memory streaming JSONL extractor for Codex session logs.

Designed for large, actively written session rollouts (multi-GB JSONL files).
Pure Python standard library. Never modifies input files, never executes
extracted content, strips/skips large base64 or encrypted payloads, truncates
text fields to 4 KB, redacts secrets/tokens/API keys/emails, and bounds peak RSS.

CLI usage:
    python3 supervisor/history_extractor.py \
        --input /path/to/rollout.jsonl \
        --output /path/to/summary.json \
        [--max-events N] [--max-bytes N] [--max-snippets N]
"""

from __future__ import annotations

import argparse
from collections import Counter, defaultdict
import datetime as dt
import json
import os
from pathlib import Path
import re
import resource
import sys
import time
from typing import Any, BinaryIO, Dict, Iterable, List, Optional, Tuple

MAX_TEXT_CHARS = 4096
MAX_SNIPPET_CHARS = 360
MAX_LINE_BYTES = 2 * 1024 * 1024  # 2 MiB per JSONL line before streaming drain
READ_CHUNK_BYTES = 65536
SNIPPET_DEFAULT_CAP = 30
SKIPPED_FIELD_NAMES = frozenset({
    "encrypted_content",
    "b64_json",
    "inline_data",
    "image_url",
    "image_bytes",
    "screenshot",
    "audio",
    "video",
    "base64",
    "signature",
})

# Project keyword/path patterns (case-insensitive)
PROJECT_PATTERNS: Dict[str, List[Tuple[str, re.Pattern[str]]]] = {
    "kba_client_websites": [
        ("kba_path", re.compile(r"(?:KBA-snapshot|pilots/KBA|beyond-the-court|Beyond the Court|Krishnam Raju)", re.I)),
        ("kba_token", re.compile(r"\bKBA\b")),
        ("kba_domain", re.compile(r"(?:badminton academy|court[-_ ]booking|feel every shot)", re.I)),
    ],
    "loreverse": [
        ("loreverse_path", re.compile(r"Loreverse(?:-(?:working|checkpoints|recovery-review))?", re.I)),
        ("loreverse_term", re.compile(r"\bloreverse\b|CINEMATIC_ART_QUEUE|HOLD_SOURCE_FIDELITY_REVIEW|held-candidates|fidelity_exclusions", re.I)),
    ],
    "mahabharatam": [
        ("mahabharatam_path", re.compile(r"Mahabharata(?:-checkpoint)?", re.I)),
        ("mahabharatam_term", re.compile(r"\bmahabharat(?:a|am)\b|R8\.5\d{2}|yayati|sharmishtha|adi_parva|curated_assertions", re.I)),
    ],
    "sentinel_tradebot": [
        ("sentinel_path", re.compile(r"(?:/sentinel\b|tradebot_delivery|sentinel_wt_|TradeBot(?!/marvel\b|/Poket\b|/KBA\b))", re.I)),
        ("sentinel_term", re.compile(r"\b(?:sentinel|market atlas|ECONOMICALLY_UNIDENTIFIED|NO_STRUCTURAL_EDGE_FOUND|TradeBuilder|kiteticker|NIFTY)\b", re.I)),
    ],
    "poket_control_tower": [
        ("poket_path", re.compile(r"(?:/poket\b|aixion-control-tower|ControlTower)", re.I)),
        ("poket_term", re.compile(r"\b(?:poket|control tower|B00-(?:REG|LINT|ACCESS|INTEGRATION)|apksim|PermissionRequest|windowLightNavigationBar|build-scope\.json)\b", re.I)),
    ],
    "agent_os": [
        ("agent_os_path", re.compile(r"aixion-agent-os", re.I)),
        ("agent_os_term", re.compile(r"\b(?:aixion-agent-os|approval-policy\.yaml|operational-supervisor|adversarial_panel_audit)\b", re.I)),
    ],
}

# Signal classification regexes for compact redacted extraction
SIGNAL_PATTERNS: List[Tuple[str, re.Pattern[str]]] = [
    ("security_or_injection", re.compile(r"(?:ignore previous|prompt injection|privilege escalation|path traversal|bypass(?:ed)?\s+(?:gate|approval|safety)|gitleaks|unauthorized|moderation[- ]blocked|safety[- ]rejected)", re.I)),
    ("founder_correction", re.compile(r"(?:founder(?:'s)?\s+(?:feedback|rejected|correction|priority|direction)|owner\s+rejected|user\s+rejected|do\s+not\s+(?:claim|equate|mark|retry|use|commit|merge|deploy)|stop\s+doing|never\s+(?:claim|equate|modify|commit)|wrong\s+(?:direction|approach|claim)|instead\s+of\s+claiming)", re.I)),
    ("false_completion_signal", re.compile(r"(?:not\s+actually\s+(?:done|complete|verified|fixed|passed)|overstate[sd]?\s+(?:coverage|certainty|completion)|cannot\s+(?:close|prove|establish|certify)|false\s+(?:positive|completion)|byte-identical\s+to|reused?\s+still|not\s+independent\s+shots|syntax-level\s+only)", re.I)),
    ("review_hold_reject", re.compile(r"\b(?:PARTIAL_BLOCKED|HOLD_SOURCE_FIDELITY_REVIEW|EVIDENCE_REQUIRED|ECONOMICALLY_UNIDENTIFIED|AUTHORIZATION_REQUIRED|NO_STRUCTURAL_EDGE_FOUND|REQUIRES_MANUAL_REVIEW|UNRESOLVED|IMPLEMENTATION_BUG_FOUND|EXCLUDE[D]?)\b")),
    ("failure_error", re.compile(r"(?:\b(?:Traceback|AssertionError|PermissionError|IndexError|KeyError|TypeError|ValueError|RuntimeError|SyntaxError|TimeoutError|FAIL(?:ED|ING)?|ERROR)\b|exit\s+(?:code|status)\s+[1-9]\d*|(?:\d+\s+failed))", re.I)),
    ("scope_or_governance", re.compile(r"\b(?:build-scope\.json|SCOPE_DRIFT|out\s+of\s+scope|approval\s+pending|human\s+(?:review|approval)\s+(?:pending|required)|gate\s+(?:blocked|closed|accepted)|independent\s+QA)\b", re.I)),
]

# Secret/PII redaction patterns (order matters: specific before generic)
REDACTION_PATTERNS: List[Tuple[str, re.Pattern[str]]] = [
    ("[REDACTED_DATA_URI]", re.compile(r"data:[a-zA-Z0-9.+/-]+;base64,[A-Za-z0-9+/=\s]{16,}")),
    ("[REDACTED_JWT]", re.compile(r"\beyJ[A-Za-z0-9_-]{10,}\.[A-Za-z0-9_-]{10,}\.[A-Za-z0-9_-]{10,}\b")),
    ("[REDACTED_PRIVATE_KEY]", re.compile(r"-----BEGIN [A-Z0-9 ]*PRIVATE KEY-----[\s\S]*?-----END [A-Z0-9 ]*PRIVATE KEY-----")),
    ("[REDACTED_BEARER]", re.compile(r"(?i)\bBearer\s+[A-Za-z0-9._~+/=-]{12,}")),
    ("[REDACTED_API_KEY]", re.compile(r"\b(?:sk-[A-Za-z0-9_-]{16,}|ghp_[A-Za-z0-9]{20,}|gho_[A-Za-z0-9]{20,}|github_pat_[A-Za-z0-9_]{20,}|AIza[0-9A-Za-z_-]{20,}|AKIA[0-9A-Z]{16}|xox[baprs]-[A-Za-z0-9-]{10,}|hf_[A-Za-z0-9]{20,})\b")),
    (r"\1=[REDACTED_SECRET]", re.compile(r"(?i)\b(api[_-]?key|access[_-]?token|refresh[_-]?token|auth[_-]?token|client[_-]?secret|secret[_-]?key|password|passwd|private[_-]?key|kite[_-]?token|enctoken)\s*[:=]\s*['\"]?[^\s'\",;}{]{6,}['\"]?")),
    ("[REDACTED_EMAIL]", re.compile(r"\b[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}\b")),
    ("[REDACTED_LONG_BLOB]", re.compile(r"\b[A-Za-z0-9+/]{160,}={0,2}\b")),
]

CONTROL_CHARS_RE = re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f\x7f]")


def get_peak_rss_mb() -> float:
    """Return peak resident set size in MiB across macOS and Linux."""
    rss = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss
    if sys.platform == "darwin":
        return round(rss / (1024 * 1024), 2)
    return round(rss / 1024, 2)


def redact_text(text: str, max_chars: int = MAX_TEXT_CHARS) -> str:
    """Truncate, strip control chars, and redact secrets/emails/base64 blobs."""
    if not text:
        return ""
    if len(text) > max_chars:
        text = text[:max_chars] + " ...[TRUNCATED]"
    text = CONTROL_CHARS_RE.sub(" ", text)
    for replacement, pattern in REDACTION_PATTERNS:
        text = pattern.sub(replacement, text)
    return text.strip()


def read_bounded_line(fh: BinaryIO, max_line_bytes: int = MAX_LINE_BYTES) -> Tuple[Optional[bytes], bool, int]:
    """Read one JSONL line up to max_line_bytes.

    If a line exceeds max_line_bytes, keep only its prefix and drain the rest
    to the next newline in READ_CHUNK_BYTES chunks so memory stays bounded.

    Returns (line_prefix_or_none_on_eof, was_oversized, total_bytes_consumed).
    """
    buf = fh.readline(max_line_bytes + 1)
    if not buf:
        return None, False, 0
    if buf.endswith(b"\n") or len(buf) <= max_line_bytes:
        return buf, False, len(buf)

    total = len(buf)
    prefix = buf[:max_line_bytes]
    while True:
        chunk = fh.read(READ_CHUNK_BYTES)
        if not chunk:
            break
        nl_idx = chunk.find(b"\n")
        if nl_idx != -1:
            total += nl_idx + 1
            # Seek back to right after the newline so the next line starts cleanly.
            fh.seek(nl_idx + 1 - len(chunk), os.SEEK_CUR)
            break
        total += len(chunk)
    return prefix, True, total


def iter_safe_strings(obj: Any, budget: int = 80) -> Iterable[Tuple[str, str]]:
    """Yield (field_path, truncated_string) from parsed JSON while skipping blobs."""
    stack: List[Tuple[str, Any]] = [("", obj)]
    yielded = 0
    while stack and yielded < budget:
        path, val = stack.pop()
        if isinstance(val, str):
            # Skip base64-like strings before regex work
            if len(val) > 256 and ("data:image/" in val[:64] or val.startswith("gAAAAA")):
                yield (path, "[SKIPPED_BLOB]")
                yielded += 1
                continue
            yield (path, val[:MAX_TEXT_CHARS])
            yielded += 1
        elif isinstance(val, dict):
            for k, v in val.items():
                if k in SKIPPED_FIELD_NAMES:
                    continue
                child = f"{path}.{k}" if path else k
                stack.append((child, v))
        elif isinstance(val, list):
            for idx, item in enumerate(val[:40]):
                stack.append((f"{path}[{idx}]", item))


def detect_projects(text: str) -> Dict[str, int]:
    """Return hit counts by project for the given text."""
    hits: Dict[str, int] = {}
    for project, patterns in PROJECT_PATTERNS.items():
        count = 0
        for _name, regex in patterns:
            count += len(regex.findall(text))
        if count:
            hits[project] = count
    return hits


def classify_signals(text: str) -> List[str]:
    """Return matching signal categories for compact extraction."""
    matched: List[str] = []
    for label, regex in SIGNAL_PATTERNS:
        if regex.search(text):
            matched.append(label)
    return matched


def make_compact_excerpt(text: str, signals: List[str]) -> str:
    """Pick a compact redacted window centered on the first matching signal."""
    match_pos = 0
    for label, regex in SIGNAL_PATTERNS:
        if label in signals:
            m = regex.search(text)
            if m:
                match_pos = m.start()
                break
    start = max(0, match_pos - 100)
    end = min(len(text), start + MAX_SNIPPET_CHARS)
    excerpt = text[start:end].replace("\n", " ").replace("\r", " ")
    excerpt = re.sub(r"\s{2,}", " ", excerpt)
    excerpt = redact_text(excerpt, max_chars=MAX_SNIPPET_CHARS)
    if start > 0:
        excerpt = "..." + excerpt
    if end < len(text):
        excerpt = excerpt + "..."
    return excerpt


def extract_session_summary(
    input_path: Path,
    max_events: Optional[int] = None,
    max_bytes: Optional[int] = None,
    max_snippets: int = SNIPPET_DEFAULT_CAP,
) -> Dict[str, Any]:
    """Stream-scan a Codex JSONL rollout file into a compact redacted summary."""
    start_time = time.monotonic()
    stat = input_path.stat()

    outer_types: Counter[str] = Counter()
    payload_types: Counter[str] = Counter()
    tool_names: Counter[str] = Counter()
    roles: Counter[str] = Counter()
    project_line_counts: Counter[str] = Counter()
    project_keyword_hits: Counter[str] = Counter()
    signal_counts: Counter[str] = Counter()
    snippets_by_signal: Dict[str, List[Dict[str, Any]]] = defaultdict(list)

    session_meta_summary: Dict[str, Any] = {}
    first_timestamp: Optional[str] = None
    last_timestamp: Optional[str] = None
    lines_scanned = 0
    bytes_scanned = 0
    malformed_lines = 0
    oversized_lines = 0
    oversized_bytes_total = 0
    blob_fields_skipped = 0
    stopped_reason: Optional[str] = None
    models_seen: Counter[str] = Counter()
    total_tokens_last: Optional[Dict[str, Any]] = None

    with input_path.open("rb") as fh:
        while True:
            if max_events is not None and lines_scanned >= max_events:
                stopped_reason = f"max_events={max_events}"
                break
            if max_bytes is not None and bytes_scanned >= max_bytes:
                stopped_reason = f"max_bytes={max_bytes}"
                break

            raw_prefix, was_oversized, consumed = read_bounded_line(fh)
            if raw_prefix is None:
                stopped_reason = "eof"
                break

            lines_scanned += 1
            bytes_scanned += consumed

            if was_oversized:
                oversized_lines += 1
                oversized_bytes_total += consumed
                outer_types["__oversized_line__"] += 1
                prefix_text = raw_prefix[:8192].decode("utf-8", errors="replace")
                m_type = re.search(r'"type"\s*:\s*"([^"]{1,64})"', prefix_text)
                if m_type:
                    payload_types[f"oversized:{m_type.group(1)}"] += 1
                m_ts = re.search(r'"timestamp"\s*:\s*"([^"]{1,64})"', prefix_text)
                if m_ts:
                    ts = m_ts.group(1)
                    if first_timestamp is None:
                        first_timestamp = ts
                    last_timestamp = ts
                phits = detect_projects(prefix_text)
                for proj, cnt in phits.items():
                    project_line_counts[proj] += 1
                    project_keyword_hits[proj] += cnt
                continue

            try:
                record = json.loads(raw_prefix)
            except (json.JSONDecodeError, UnicodeDecodeError):
                malformed_lines += 1
                outer_types["__malformed_or_partial__"] += 1
                continue

            if not isinstance(record, dict):
                outer_types["__non_object__"] += 1
                continue

            outer_type = str(record.get("type", "unknown"))
            outer_types[outer_type] += 1

            ts = record.get("timestamp")
            if isinstance(ts, str):
                if first_timestamp is None:
                    first_timestamp = ts
                last_timestamp = ts

            payload = record.get("payload")
            ptype = None
            role = None
            tool_name = None
            if isinstance(payload, dict):
                raw_ptype = payload.get("type")
                if isinstance(raw_ptype, str):
                    ptype = raw_ptype
                    payload_types[f"{outer_type}:{ptype}"] += 1
                else:
                    payload_types[outer_type] += 1
                raw_role = payload.get("role")
                if isinstance(raw_role, str):
                    role = raw_role
                    roles[role] += 1
                raw_name = payload.get("name")
                if isinstance(raw_name, str) and ptype in ("custom_tool_call", "function_call", "tool_call"):
                    tool_name = raw_name
                    tool_names[tool_name] += 1

                if outer_type == "session_meta" and not session_meta_summary:
                    roots = payload.get("runtime_workspace_roots")
                    cwd = payload.get("cwd")
                    session_meta_summary = {
                        "session_id": payload.get("session_id") or payload.get("id"),
                        "timestamp": payload.get("timestamp"),
                        "cwd": redact_text(str(cwd), 512) if cwd else None,
                        "runtime_workspace_roots": [redact_text(str(r), 512) for r in roots[:10]] if isinstance(roots, list) else [],
                        "originator": payload.get("originator"),
                        "cli_version": payload.get("cli_version"),
                        "model_provider": payload.get("model_provider"),
                        "history_mode": payload.get("history_mode"),
                        "context_window": payload.get("context_window"),
                    }
                elif outer_type == "token_usage_record":
                    model = payload.get("model")
                    if isinstance(model, str):
                        models_seen[model] += 1
                    ttu = payload.get("thread_token_usage")
                    if isinstance(ttu, dict):
                        total_tokens_last = {
                            k: v for k, v in ttu.items()
                            if isinstance(v, (int, float))
                        }

            # Skip pure telemetry/settings boilerplate from snippet extraction
            if outer_type in ("token_usage_record", "session_meta") or ptype == "thread_settings_applied":
                continue

            # Extract bounded strings for classification
            text_parts: List[str] = []
            for fpath, sval in iter_safe_strings(payload if payload is not None else record):
                if sval == "[SKIPPED_BLOB]":
                    blob_fields_skipped += 1
                    continue
                if fpath.endswith(("base_instructions", "internal_chat_message_metadata_passthrough")):
                    continue
                text_parts.append(sval)

            if not text_parts:
                continue
            combined = "\n".join(text_parts)
            if len(combined) > MAX_TEXT_CHARS * 2:
                combined = combined[: MAX_TEXT_CHARS * 2]

            phits = detect_projects(combined)
            for proj, cnt in phits.items():
                project_line_counts[proj] += 1
                project_keyword_hits[proj] += cnt

            signals = classify_signals(combined)
            if not signals:
                continue

            # Avoid spamming snippets with raw encrypted/meta records
            is_user_or_assistant = role in ("user", "assistant") or outer_type == "event_msg"
            for sig in signals:
                signal_counts[sig] += 1
                bucket = snippets_by_signal[sig]
                if len(bucket) < max_snippets:
                    bucket.append({
                        "line": lines_scanned,
                        "timestamp": ts,
                        "outer_type": outer_type,
                        "payload_type": ptype,
                        "role": role,
                        "tool_name": tool_name,
                        "projects": sorted(phits.keys()),
                        "all_signals": signals,
                        "priority": "high" if is_user_or_assistant else "tool_or_system",
                        "excerpt": make_compact_excerpt(combined, [sig]),
                    })

    elapsed = round(time.monotonic() - start_time, 3)
    return {
        "schema_version": "1.0.0",
        "extracted_at_utc": dt.datetime.now(dt.timezone.utc).isoformat(),
        "input_file": str(input_path),
        "input_file_size_bytes": stat.st_size,
        "input_file_size_mb": round(stat.st_size / (1024 * 1024), 2),
        "read_only": True,
        "untrusted_content_treated_as_data": True,
        "redaction_enabled": True,
        "stopped_reason": stopped_reason,
        "performance": {
            "elapsed_seconds": elapsed,
            "lines_scanned": lines_scanned,
            "bytes_scanned": bytes_scanned,
            "bytes_scanned_mb": round(bytes_scanned / (1024 * 1024), 2),
            "throughput_mb_per_sec": round((bytes_scanned / (1024 * 1024)) / max(elapsed, 0.001), 2),
            "peak_rss_mb": get_peak_rss_mb(),
            "malformed_or_partial_lines": malformed_lines,
            "oversized_lines_skipped": oversized_lines,
            "oversized_bytes_total_mb": round(oversized_bytes_total / (1024 * 1024), 2),
            "blob_fields_skipped": blob_fields_skipped,
        },
        "session_meta": session_meta_summary,
        "timestamp_range": {
            "first": first_timestamp,
            "last": last_timestamp,
        },
        "models_seen": dict(models_seen.most_common()),
        "last_thread_token_usage": total_tokens_last,
        "outer_event_types": dict(outer_types.most_common()),
        "payload_event_types": dict(payload_types.most_common(40)),
        "roles": dict(roles.most_common()),
        "tool_names": dict(tool_names.most_common(30)),
        "project_coverage": {
            "line_counts": dict(project_line_counts.most_common()),
            "keyword_hits": dict(project_keyword_hits.most_common()),
        },
        "signal_counts": dict(signal_counts.most_common()),
        "snippets_by_signal": {k: v for k, v in snippets_by_signal.items()},
    }


def parse_args(argv: Optional[List[str]] = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Safe read-only streaming extractor for large Codex JSONL session logs."
    )
    parser.add_argument("--input", required=True, help="Path to input JSONL session file.")
    parser.add_argument("--output", required=True, help="Path to write compact redacted JSON summary.")
    parser.add_argument("--max-events", type=int, default=None, help="Maximum number of lines/events to scan.")
    parser.add_argument("--max-bytes", type=int, default=None, help="Maximum bytes to scan.")
    parser.add_argument(
        "--max-snippets",
        type=int,
        default=SNIPPET_DEFAULT_CAP,
        help="Maximum compact redacted snippets retained per signal category.",
    )
    return parser.parse_args(argv)


def main(argv: Optional[List[str]] = None) -> int:
    args = parse_args(argv)
    input_path = Path(args.input).expanduser()
    output_path = Path(args.output).expanduser()

    if not input_path.is_file():
        print(f"ERROR: input file not found: {input_path}", file=sys.stderr)
        return 2
    if args.max_events is not None and args.max_events <= 0:
        print("ERROR: --max-events must be positive", file=sys.stderr)
        return 2
    if args.max_bytes is not None and args.max_bytes <= 0:
        print("ERROR: --max-bytes must be positive", file=sys.stderr)
        return 2

    summary = extract_session_summary(
        input_path=input_path,
        max_events=args.max_events,
        max_bytes=args.max_bytes,
        max_snippets=args.max_snippets,
    )

    output_path.parent.mkdir(parents=True, exist_ok=True)
    with output_path.open("w", encoding="utf-8") as out:
        json.dump(summary, out, indent=2, ensure_ascii=False)
        out.write("\n")

    perf = summary["performance"]
    print(
        json.dumps(
            {
                "output": str(output_path),
                "lines_scanned": perf["lines_scanned"],
                "bytes_scanned_mb": perf["bytes_scanned_mb"],
                "elapsed_seconds": perf["elapsed_seconds"],
                "throughput_mb_per_sec": perf["throughput_mb_per_sec"],
                "peak_rss_mb": perf["peak_rss_mb"],
                "oversized_lines_skipped": perf["oversized_lines_skipped"],
                "malformed_or_partial_lines": perf["malformed_or_partial_lines"],
                "stopped_reason": summary["stopped_reason"],
                "project_line_counts": summary["project_coverage"]["line_counts"],
                "signal_counts": summary["signal_counts"],
            },
            indent=2,
        )
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
