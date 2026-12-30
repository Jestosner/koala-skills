#!/usr/bin/env python3
"""Fail-loud structural and citation validator for koala-research Markdown reports.

Checks YAML frontmatter, required headings, Conclusive verdict clauses,
mandatory inline citations inside ## Findings / ## Arguments, bidirectional
cross-checking between inline links and ## Sources, optional evidence.jsonl
URL/SHA-256 verification, and non-blocking epistemic/source-health warnings
(enforceable via --strict-quality).
"""

from __future__ import annotations

import argparse
from collections import Counter
import datetime
import hashlib
import json
import re
import sys
import urllib.parse
from pathlib import Path
from typing import Any

VALID_MODES = {"exploratory", "conclusive"}
VALID_VERDICTS = {"Definitive", "Conditional", "Inconclusive"}
VALID_VERDICT_SCOPES = {"claim", "literature", "decision"}
VALID_CONFIDENCE = {"high", "medium", "low"}

COMMON_SECTIONS = ["Summary", "Sources", "Open Questions"]
EXPLORATORY_SECTIONS = ["Findings"]
CONCLUSIVE_SECTIONS = [
    "Verdict",
    "Arguments",
    "Counterarguments",
    "Strongest Counterargument",
    "What Would Change the Verdict",
]

MD_LINK_RE = re.compile(r"\[[^\]]+\]\(([^)\s]+)\)")
LIST_ITEM_RE = re.compile(r"^\s*(?:[-*+]|\d+\.)\s+(.+)$")
SHA256_HEX_RE = re.compile(r"^[0-9a-f]{64}$")
ACCESS_GAP_RE = re.compile(
    r"\b(?:403|404|paywall(?:ed)?|cookie(?:[- ]?(?:wall|gate|gated|consent|banner))?|inaccessible|uninspected|not directly read"
    r"|js[- ]?only|javascript[- ]?(?:only|required)|client[- ]?side rendered|browser (?:fallback )?unavailable|without browser support)\b",
    flags=re.IGNORECASE,
)


def _configure_stdio() -> None:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    if hasattr(sys.stderr, "reconfigure"):
        sys.stderr.reconfigure(encoding="utf-8", errors="replace")


def normalize_url(raw: str) -> str:
    """Normalize HTTP(S) URLs or local paths for consistent cross-checking."""
    cleaned = raw.strip().strip("<>")
    parsed = urllib.parse.urlparse(cleaned)
    if parsed.scheme.lower() in {"http", "https"} and parsed.hostname:
        scheme = parsed.scheme.lower()
        host = parsed.hostname.lower().rstrip(".")
        if host.startswith("www."):
            host = host[4:]
        port = parsed.port
        if (scheme == "http" and port == 80) or (scheme == "https" and port == 443):
            port = None
        netloc = f"{host}:{port}" if port else host
        path = parsed.path.rstrip("/")
        return urllib.parse.urlunparse((scheme, netloc, path, "", parsed.query, ""))
    return cleaned.replace("\\", "/")


def _extract_normalized_host(raw: str) -> str | None:
    """Return normalized web hostname (lowercase, without leading www.) or None for non-HTTP(S) links."""
    cleaned = raw.strip().strip("<>")
    parsed = urllib.parse.urlparse(cleaned)
    if parsed.scheme.lower() in {"http", "https"} and parsed.hostname:
        host = parsed.hostname.lower().rstrip(".")
        if host.startswith("www."):
            host = host[4:]
        return host
    return None


def _is_wikipedia_host(host: str) -> bool:
    return host == "wikipedia.org" or host.endswith(".wikipedia.org")


def parse_frontmatter(text: str) -> tuple[dict[str, str], str, list[str]]:
    errors: list[str] = []
    lines = text.splitlines()
    if not lines or lines[0].strip() != "---":
        return {}, text, ["Missing YAML frontmatter opening delimiter '---' on line 1."]

    end_idx: int | None = None
    for idx in range(1, len(lines)):
        if lines[idx].strip() == "---":
            end_idx = idx
            break
    if end_idx is None:
        return {}, text, ["Unclosed YAML frontmatter: missing closing delimiter '---'."]

    fm: dict[str, str] = {}
    for line_no, raw in enumerate(lines[1:end_idx], start=2):
        stripped = raw.strip()
        if not stripped or stripped.startswith("#"):
            continue
        if ":" not in raw:
            errors.append(f"Malformed frontmatter line {line_no}: expected 'key: value'.")
            continue
        key, val = raw.split(":", 1)
        k = key.strip()
        v = val.strip()
        if (v.startswith('"') and v.endswith('"')) or (v.startswith("'") and v.endswith("'")):
            v = v[1:-1].strip()
        fm[k] = v

    body = "\n".join(lines[end_idx + 1 :])
    return fm, body, errors


def parse_h2_sections(body: str) -> dict[str, str]:
    sections: dict[str, list[str]] = {}
    current: str | None = None
    in_fence = False

    for line in body.splitlines():
        stripped = line.strip()
        if stripped.startswith("```") or stripped.startswith("~~~"):
            in_fence = not in_fence
        if not in_fence:
            match = re.match(r"^##\s+(.+?)\s*$", line)
            if match:
                current = match.group(1).strip()
                sections.setdefault(current, [])
                continue
        if current is not None:
            sections[current].append(line)

    return {k: "\n".join(v).strip() for k, v in sections.items()}


def _strip_comments(text: str) -> str:
    return re.sub(r"<!--.*?-->", "", text, flags=re.DOTALL).strip()


def _extract_links_ignoring_fences(text: str) -> list[str]:
    links: list[str] = []
    in_fence = False
    for line in _strip_comments(text).splitlines():
        stripped = line.strip()
        if stripped.startswith("```") or stripped.startswith("~~~"):
            in_fence = not in_fence
            continue
        if not in_fence:
            links.extend(MD_LINK_RE.findall(line))
    return links


def load_evidence_urls(evidence_path: Path) -> tuple[set[str], int, list[str]]:
    """Load normalized URLs from an evidence.jsonl file."""
    errors: list[str] = []
    urls: set[str] = set()
    entries = 0

    if not evidence_path.is_file():
        return urls, 0, [f"Evidence log file not found: {evidence_path}"]

    text = evidence_path.read_text(encoding="utf-8-sig", errors="replace")
    for line_no, raw_line in enumerate(text.splitlines(), start=1):
        stripped = raw_line.strip()
        if not stripped:
            continue
        try:
            rec = json.loads(stripped)
        except json.JSONDecodeError as exc:
            errors.append(f"Malformed JSON in evidence log line {line_no}: {exc}")
            continue
        if not isinstance(rec, dict):
            errors.append(f"Evidence log line {line_no} must be a JSON object.")
            continue
        entries += 1
        primary = rec.get("url") or rec.get("source")
        sha256_val = rec.get("sha256")
        if not primary or not isinstance(sha256_val, str) or not SHA256_HEX_RE.match(sha256_val):
            errors.append(
                f"Evidence log line {line_no} missing required 'url'/'source' or valid 64-char hex 'sha256' field."
            )
            continue
        if "excerpt" in rec:
            if not isinstance(rec["excerpt"], str):
                errors.append(f"Evidence log line {line_no} has non-string 'excerpt' field.")
                continue
            actual_hash = hashlib.sha256(rec["excerpt"].encode("utf-8")).hexdigest()
            if actual_hash != sha256_val:
                errors.append(
                    f"Evidence log line {line_no} SHA-256 mismatch: recorded hash does not match 'excerpt'."
                )
                continue
        urls.add(normalize_url(str(primary)))
        if rec.get("requested_url"):
            urls.add(normalize_url(str(rec["requested_url"])))
        ref_urls = rec.get("referenced_urls")
        if isinstance(ref_urls, list):
            for ref in ref_urls:
                if ref:
                    urls.add(normalize_url(str(ref)))

    if entries == 0 and not errors:
        errors.append(f"Evidence log is empty: {evidence_path}")

    return urls, entries, errors


def validate_report(
    report_path: Path,
    evidence_path: Path | None = None,
    strict_quality: bool = False,
) -> dict[str, Any]:
    errors: list[str] = []
    warnings: list[str] = []

    if not report_path.is_file():
        return {
            "file": str(report_path),
            "mode": None,
            "verdict": None,
            "verdict_scope": None,
            "confidence": None,
            "sources_linked": 0,
            "inline_citations_unique": 0,
            "unique_domains": 0,
            "evidence_checked": evidence_path is not None,
            "evidence_entries": 0,
            "strict_quality": strict_quality,
            "valid": False,
            "errors": [f"Report file not found: {report_path}"],
            "warnings": [],
        }

    text = report_path.read_text(encoding="utf-8-sig", errors="replace")
    fm, body, fm_errors = parse_frontmatter(text)
    errors.extend(fm_errors)

    # Required frontmatter fields
    topic = fm.get("topic", "").strip()
    mode = fm.get("mode", "").strip()
    date_str = fm.get("date", "").strip()

    if not topic:
        errors.append("Frontmatter missing non-empty 'topic'.")
    if mode not in VALID_MODES:
        errors.append(f"Frontmatter 'mode' must be one of {sorted(VALID_MODES)}; got {mode!r}.")
    try:
        datetime.date.fromisoformat(date_str)
    except ValueError:
        errors.append(f"Frontmatter 'date' must be valid YYYY-MM-DD; got {date_str!r}.")

    verdict = fm.get("verdict", "").strip()
    verdict_scope = fm.get("verdict_scope", "").strip()
    confidence = fm.get("confidence", "").strip()
    if mode == "conclusive":
        if verdict not in VALID_VERDICTS:
            errors.append(
                f"Conclusive frontmatter 'verdict' must be one of {sorted(VALID_VERDICTS)}; got {verdict!r}."
            )
        if "verdict_scope" in fm and verdict_scope not in VALID_VERDICT_SCOPES:
            errors.append(
                f"Conclusive frontmatter 'verdict_scope' must be one of {sorted(VALID_VERDICT_SCOPES)}; got {verdict_scope!r}."
            )
        if confidence not in VALID_CONFIDENCE:
            errors.append(
                f"Conclusive frontmatter 'confidence' must be one of {sorted(VALID_CONFIDENCE)}; got {confidence!r}."
            )

    # Required H2 sections
    sections = parse_h2_sections(body)
    required = list(COMMON_SECTIONS)
    if mode == "exploratory":
        required.extend(EXPLORATORY_SECTIONS)
    elif mode == "conclusive":
        required.extend(CONCLUSIVE_SECTIONS)

    for sec in required:
        if sec not in sections:
            errors.append(f"Missing required section heading: '## {sec}'.")
        elif not _strip_comments(sections[sec]):
            errors.append(f"Required section '## {sec}' is empty.")

    # Conclusive verdict body consistency
    if mode == "conclusive" and "Verdict" in sections:
        verdict_body = _strip_comments(sections["Verdict"])
        if verdict and verdict not in verdict_body:
            errors.append(f"Section '## Verdict' must explicitly state the verdict '{verdict}'.")
        if confidence and not re.search(rf"\b{re.escape(confidence)}\b", verdict_body, flags=re.IGNORECASE):
            errors.append(f"Section '## Verdict' must explicitly state the confidence level '{confidence}'.")
        rationale_pattern = r"(?:^|\n)\s*(?:[-*+]\s+|#{3}\s+)?(?:\*\*)?Rationale(?:\*\*)?:?[ \t]*(?:\S|\n\s*[-*+\d])"
        if not re.search(rationale_pattern, verdict_body, flags=re.IGNORECASE):
            errors.append("Section '## Verdict' requires a non-empty 'Rationale' explaining why the verdict holds.")
        if verdict == "Conditional":
            cond_pattern = r"(?:^|\n)\s*(?:[-*+]\s+|#{3}\s+)?(?:\*\*)?Conditions(?:\*\*)?:?[ \t]*(?:\S|\n\s*[-*+\d])"
            if not re.search(cond_pattern, verdict_body, flags=re.IGNORECASE):
                errors.append("Conditional verdict requires non-empty 'Conditions' inside '## Verdict'.")
        if verdict == "Inconclusive":
            miss_pattern = r"(?:^|\n)\s*(?:[-*+]\s+|#{3}\s+)?(?:\*\*)?Missing Evidence(?:\*\*)?:?[ \t]*(?:\S|\n\s*[-*+\d])"
            if not re.search(miss_pattern, verdict_body, flags=re.IGNORECASE):
                errors.append("Inconclusive verdict requires non-empty 'Missing Evidence' inside '## Verdict'.")

    # Require inline citations inside ## Findings (exploratory) / ## Arguments (conclusive)
    if mode == "exploratory" and "Findings" in sections:
        if not _extract_links_ignoring_fences(sections["Findings"]):
            errors.append("Section '## Findings' must include at least one inline citation link '[title](url_or_path)'.")
    if mode == "conclusive" and "Arguments" in sections:
        if not _extract_links_ignoring_fences(sections["Arguments"]):
            errors.append("Section '## Arguments' must include at least one inline citation link '[title](url_or_path)'.")
    if mode == "conclusive" and "Counterarguments" in sections:
        if not _extract_links_ignoring_fences(sections["Counterarguments"]):
            warnings.append("Section '## Counterarguments' has no inline citation links.")

    # Collect ## Sources links
    source_count = 0
    source_links: dict[str, str] = {}
    if "Sources" in sections:
        sources_body = _strip_comments(sections["Sources"])
        list_items: list[str] = []
        for ln in sources_body.splitlines():
            m = LIST_ITEM_RE.match(ln)
            if m:
                list_items.append(m.group(1).strip())
        if not list_items:
            errors.append("Section '## Sources' must list at least one cited source item.")
        for idx, item in enumerate(list_items, start=1):
            links = MD_LINK_RE.findall(item)
            if not links:
                errors.append(f"Source item #{idx} is missing a Markdown link '[title](url_or_path)'.")
            else:
                source_count += 1
                for raw_link in links:
                    norm = normalize_url(raw_link)
                    source_links.setdefault(norm, raw_link)

    # Collect inline links across evidence-bearing body sections (excluding Sources and Open Questions)
    inline_links: dict[str, str] = {}
    for sec_name, sec_body in sections.items():
        if sec_name in {"Sources", "Open Questions"}:
            continue
        for raw_link in _extract_links_ignoring_fences(sec_body):
            norm = normalize_url(raw_link)
            inline_links.setdefault(norm, raw_link)

    # Bidirectional cross-check: inline links <-> ## Sources
    for norm_url, display_url in inline_links.items():
        if norm_url not in source_links:
            errors.append(f"Inline citation '{display_url}' is missing from '## Sources'.")
    for norm_url, display_url in source_links.items():
        if norm_url not in inline_links:
            errors.append(f"Source '{display_url}' in '## Sources' is never cited inline in the report body.")

    # Optional evidence.jsonl audit check
    evidence_entries = 0
    if evidence_path is not None:
        ev_urls, evidence_entries, ev_errors = load_evidence_urls(evidence_path)
        errors.extend(ev_errors)
        if not ev_errors:
            all_cited = dict(source_links)
            for norm_url, display_url in inline_links.items():
                all_cited.setdefault(norm_url, display_url)
            for norm_url, display_url in all_cited.items():
                if norm_url not in ev_urls:
                    errors.append(f"Cited URL '{display_url}' was not found in evidence log '{evidence_path}'.")

    if "[uncertain]" in body:
        warnings.append("Report contains '[uncertain]' markers; ensure they are clearly surfaced in Summary or Open Questions.")

    # Epistemic & source-health audit (non-blocking warnings unless --strict-quality)
    if mode == "conclusive" and confidence == "high" and "Open Questions" in sections:
        open_q_body = _strip_comments(sections["Open Questions"])
        gap_markers = sorted({m.group(0).lower() for m in ACCESS_GAP_RE.finditer(open_q_body)})
        if gap_markers:
            warnings.append(
                "Confidence calibration risk: 'confidence: high' co-occurs with blocked/uninspected "
                f"source markers in '## Open Questions' ({', '.join(gap_markers)})."
            )

    evidence_hosts: list[str] = []
    for sec_name in ("Findings", "Arguments", "Counterarguments"):
        if sec_name in sections:
            for raw_link in _extract_links_ignoring_fences(sections[sec_name]):
                host = _extract_normalized_host(raw_link)
                if host:
                    evidence_hosts.append(host)
    if len(evidence_hosts) >= 4:
        host_counts = Counter(evidence_hosts)
        top_host, top_count = host_counts.most_common(1)[0]
        if top_count * 2 > len(evidence_hosts):
            pct = round((top_count / len(evidence_hosts)) * 100)
            warnings.append(
                f"Single-domain citation concentration: '{top_host}' accounts for "
                f"{top_count}/{len(evidence_hosts)} ({pct}%) inline citations across evidence sections "
                f"(unique domains: {len(host_counts)})."
            )

    source_web_hosts = {
        h for raw_link in source_links.values() if (h := _extract_normalized_host(raw_link)) is not None
    }
    unique_source_domains = {
        "wikipedia.org" if _is_wikipedia_host(h) else h for h in source_web_hosts
    }
    if any(_is_wikipedia_host(h) for h in source_web_hosts) and len(unique_source_domains) < 4:
        warnings.append(
            f"Encyclopedia reliance risk: 'wikipedia.org' appears in '## Sources' alongside only "
            f"{len(unique_source_domains)} unique domain(s); anchor claims in independent primary sources."
        )

    valid = len(errors) == 0 and (not strict_quality or len(warnings) == 0)

    reminder = (
        "Structural, citation cross-check, and evidence-log URL/SHA-256 audit passed. Confirm the agent also completed the pre-save claim-support check."
        if evidence_path is not None
        else "Structural and citation cross-check passed (pass --evidence <evidence.jsonl> to verify cited URLs and SHA-256 integrity against extracted evidence). Confirm the agent also completed the pre-save claim-support check."
    )

    return {
        "file": str(report_path),
        "mode": mode or None,
        "verdict": verdict or None,
        "verdict_scope": verdict_scope or None,
        "confidence": confidence or None,
        "sources_linked": source_count,
        "inline_citations_unique": len(inline_links),
        "unique_domains": len(unique_source_domains),
        "evidence_checked": evidence_path is not None,
        "evidence_entries": evidence_entries,
        "strict_quality": strict_quality,
        "valid": valid,
        "errors": errors,
        "warnings": warnings,
        "reminder": reminder,
    }


def main(argv: list[str] | None = None) -> int:
    _configure_stdio()
    parser = argparse.ArgumentParser(
        description="Validate structure, inline/Sources cross-references, evidence-log coverage, and epistemic/source-health quality of a koala-research Markdown report."
    )
    parser.add_argument("report", type=Path, help="Path to the Markdown report file.")
    parser.add_argument(
        "--evidence",
        type=Path,
        default=None,
        help="Optional path to evidence.jsonl generated by extract_source.py --save-evidence; verifies every cited URL was extracted.",
    )
    parser.add_argument(
        "--strict-quality",
        action="store_true",
        help="Exit non-zero when quality warnings are present.",
    )
    parser.add_argument("--json", action="store_true", help="Emit JSON output.")
    args = parser.parse_args(argv)

    result = validate_report(args.report, evidence_path=args.evidence, strict_quality=args.strict_quality)
    if args.json:
        print(json.dumps(result, indent=2, ensure_ascii=False))
    else:
        status = "PASS" if result["valid"] else "FAIL"
        ev_note = f", evidence_entries={result['evidence_entries']}" if result["evidence_checked"] else ""
        print(
            f"[{status}] {result['file']} "
            f"(mode={result['mode']}, linked_sources={result['sources_linked']}, "
            f"inline_citations={result['inline_citations_unique']}, "
            f"unique_domains={result['unique_domains']}{ev_note})"
        )
        for err in result["errors"]:
            print(f"  [ERROR] {err}")
        for warn in result["warnings"]:
            print(f"  [WARN] {warn}")
        if not result["valid"] and not result["errors"] and args.strict_quality and result["warnings"]:
            print(f"  [NOTE] Failed because --strict-quality is enabled and {len(result['warnings'])} warning(s) were emitted.")
        elif result["valid"]:
            print(f"  [NOTE] {result['reminder']}")
    return 0 if result["valid"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
