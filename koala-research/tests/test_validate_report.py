"""Unit and fixture tests for scripts/validate_report.py."""

from __future__ import annotations

import hashlib
import importlib.util
import json
from pathlib import Path

import pytest

SKILL_ROOT = Path(__file__).resolve().parent.parent
SCRIPT_PATH = SKILL_ROOT / "scripts" / "validate_report.py"


@pytest.fixture(scope="module")
def val():
    spec = importlib.util.spec_from_file_location("validate_report", SCRIPT_PATH)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def _write_evidence(path: Path, urls: list[str], extra_records: list[dict] | None = None) -> Path:
    records = []
    for u in urls:
        excerpt = f"Sample extracted evidence from {u}"
        records.append(
            {
                "timestamp": "2026-12-30T00:00:00Z",
                "sha256": hashlib.sha256(excerpt.encode("utf-8")).hexdigest(),
                "url": u,
                "excerpt": excerpt,
            }
        )
    if extra_records:
        records.extend(extra_records)
    path.write_text("\n".join(json.dumps(r) for r in records) + "\n", encoding="utf-8")
    return path


@pytest.fixture()
def valid_exploratory_report(tmp_path: Path) -> Path:
    p = tmp_path / "exploratory.md"
    p.write_text(
        """---
topic: "CRDT fundamentals"
mode: exploratory
date: 2026-12-30
---

# CRDT Fundamentals

## Summary
CRDTs enable asynchronous replica convergence without central coordination.

## Findings
- State-based and op-based CRDTs guarantee strong eventual consistency ([Shapiro et al.](https://arxiv.org/abs/1106.0389)).
- Reference books place CRDTs alongside operational transformation ([DDIA](https://openlibrary.org/works/OL19293745W)).

## Sources
- [Shapiro et al. CRDT Paper](https://arxiv.org/abs/1106.0389)
- [Designing Data-Intensive Applications](https://openlibrary.org/works/OL19293745W)

## Open Questions
- How do modern text CRDTs bound tombstone memory over long histories?
""",
        encoding="utf-8",
    )
    return p


@pytest.fixture()
def valid_conclusive_report(tmp_path: Path) -> Path:
    p = tmp_path / "conclusive.md"
    p.write_text(
        """---
topic: "Does HTTP/3 reduce tail latency?"
mode: conclusive
date: 2026-12-30
verdict: Conditional
confidence: medium
---

# Does HTTP/3 Reduce Tail Latency?

## Summary
HTTP/3 improves tail latency conditionally on lossy mobile networks.

## Verdict
- **Verdict**: Conditional
- **Confidence**: medium
- **Rationale**: QUIC removes cross-stream TCP head-of-line blocking on lossy links, but user-space UDP overhead narrows gains on clean wired networks.
- **Conditions**:
  - Lossy mobile or high-RTT links favor HTTP/3.

## Arguments
- QUIC eliminates TCP cross-stream head-of-line blocking ([RFC 9114](https://www.rfc-editor.org/rfc/rfc9114/)).

## Counterarguments
- User-space UDP overhead can offset gains on clean wired links ([ACM IMC Study](https://dl.acm.org/doi/10.1145/3487552.3487815)).

## Strongest Counterargument
Tuned TCP BBR over clean fiber often matches HTTP/3 at lower server CPU cost.

## What Would Change the Verdict
Universal kernel-offloaded QUIC removing CPU regressions across wired servers.

## Sources
- [RFC 9114](https://www.rfc-editor.org/rfc/rfc9114)
- [ACM IMC QUIC Study](https://dl.acm.org/doi/10.1145/3487552.3487815)

## Open Questions
- Pending 2026 telemetry on UDP GSO/GRO deployments (see paywalled report at [Carrier Study](https://paywalled.example/report)).
""",
        encoding="utf-8",
    )
    return p


# --- Valid fixtures ---


def test_shipped_example_reports_pass(val):
    exp = val.validate_report(SKILL_ROOT / "examples" / "exploratory-report-example.md")
    con = val.validate_report(SKILL_ROOT / "examples" / "conclusive-report-example.md")
    assert exp["valid"] is True, exp["errors"]
    assert con["valid"] is True, con["errors"]


def test_valid_exploratory_and_evidence_match_with_referenced_urls(val, valid_exploratory_report: Path, tmp_path: Path):
    ev = _write_evidence(
        tmp_path / "evidence.jsonl",
        urls=["https://arxiv.org/abs/1106.0389"],
        extra_records=[
            {
                "timestamp": "2026-12-30T00:00:01Z",
                "sha256": hashlib.sha256(b"book search").hexdigest(),
                "url": "https://openlibrary.org/search.json?q=DDIA",
                "referenced_urls": ["https://openlibrary.org/works/OL19293745W"],
                "excerpt": "book search",
            }
        ],
    )
    res = val.validate_report(valid_exploratory_report, evidence_path=ev)
    assert res["valid"] is True, res["errors"]
    assert res["evidence_checked"] is True
    assert res["evidence_entries"] == 2


def test_valid_conclusive_normalizes_trailing_slash_and_ignores_open_questions_links(
    val, valid_conclusive_report: Path, tmp_path: Path
):
    # Inline has trailing slash on www.rfc-editor.org/rfc/rfc9114/, Sources has no trailing slash,
    # Evidence drops www. prefix, and Open Questions mentions an unextracted paywalled URL
    ev = _write_evidence(
        tmp_path / "evidence.jsonl",
        urls=[
            "https://rfc-editor.org/rfc/rfc9114",
            "https://dl.acm.org/doi/10.1145/3487552.3487815",
        ],
    )
    res = val.validate_report(valid_conclusive_report, evidence_path=ev)
    assert res["valid"] is True, res["errors"]


def test_normalize_url_strips_www_consistently(val):
    assert val.normalize_url("https://www.rfc-editor.org/rfc/rfc9114/") == val.normalize_url(
        "https://rfc-editor.org/rfc/rfc9114"
    )


def test_valid_inconclusive_verdict_with_missing_evidence(val, tmp_path: Path):
    p = tmp_path / "inconclusive.md"
    p.write_text(
        """\ufeff---
topic: "Unknown benchmark"
mode: conclusive
date: 2026-12-30
verdict: Inconclusive
confidence: low
---

## Summary
Not enough primary data exists yet.

## Verdict
- **Verdict**: Inconclusive
- **Confidence**: low
- **Rationale**: Only unverified vendor benchmarks exist, so independent performance claims cannot be confirmed.
- **Missing Evidence**:
  - Independent replication on production traces.

## Arguments
- Initial vendor claim ([Vendor Spec](https://example.org/spec)).

## Counterarguments
- No third-party verification exists yet.

## Strongest Counterargument
Synthetic microbenchmarks rarely generalize to production workloads.

## What Would Change the Verdict
A reproducible public benchmark comparing both systems under production load.

## Sources
- [Vendor Spec](https://example.org/spec)

## Open Questions
- Waiting for third-party benchmarks.
""",
        encoding="utf-8",
    )
    res = val.validate_report(p)
    assert res["valid"] is True, res["errors"]
    assert any("Counterarguments" in w for w in res["warnings"])


# --- Invalid fixtures ---


def test_missing_inline_citations_in_findings_fails(val, tmp_path: Path):
    p = tmp_path / "no_inline.md"
    p.write_text(
        """---
topic: "Uncited findings"
mode: exploratory
date: 2026-12-30
---

## Summary
Short summary.

## Findings
- A claim with no inline citation link at all.

## Sources
- [Some Paper](https://arxiv.org/abs/1106.0389)

## Open Questions
- None.
""",
        encoding="utf-8",
    )
    res = val.validate_report(p)
    assert res["valid"] is False
    assert any("## Findings" in e and "inline citation" in e for e in res["errors"])
    assert any("never cited inline" in e for e in res["errors"])


def test_missing_inline_citations_in_arguments_fails(val, valid_conclusive_report: Path, tmp_path: Path):
    broken = tmp_path / "no_arg_citation.md"
    text = valid_conclusive_report.read_text(encoding="utf-8").replace(
        "([RFC 9114](https://www.rfc-editor.org/rfc/rfc9114/))",
        "(no link here)",
    )
    broken.write_text(text, encoding="utf-8")
    res = val.validate_report(broken)
    assert res["valid"] is False
    assert any("## Arguments" in e and "inline citation" in e for e in res["errors"])


def test_inline_link_missing_from_sources_fails(val, valid_exploratory_report: Path, tmp_path: Path):
    broken = tmp_path / "missing_from_sources.md"
    text = valid_exploratory_report.read_text(encoding="utf-8").replace(
        "- [Designing Data-Intensive Applications](https://openlibrary.org/works/OL19293745W)\n",
        "",
    )
    broken.write_text(text, encoding="utf-8")
    res = val.validate_report(broken)
    assert res["valid"] is False
    assert any("missing from '## Sources'" in e for e in res["errors"])


def test_orphan_source_not_cited_inline_fails(val, valid_exploratory_report: Path, tmp_path: Path):
    broken = tmp_path / "orphan_source.md"
    text = valid_exploratory_report.read_text(encoding="utf-8").replace(
        "## Open Questions",
        "- [Uncited Extra](https://example.com/never-cited)\n\n## Open Questions",
    )
    broken.write_text(text, encoding="utf-8")
    res = val.validate_report(broken)
    assert res["valid"] is False
    assert any("never cited inline" in e and "never-cited" in e for e in res["errors"])


def test_cited_url_absent_from_evidence_log_fails(val, valid_exploratory_report: Path, tmp_path: Path):
    ev = _write_evidence(tmp_path / "partial_evidence.jsonl", urls=["https://arxiv.org/abs/1106.0389"])
    res = val.validate_report(valid_exploratory_report, evidence_path=ev)
    assert res["valid"] is False
    assert any("OL19293745W" in e and "not found in evidence log" in e for e in res["errors"])


def test_invalid_or_tampered_evidence_sha256_fails(val, valid_exploratory_report: Path, tmp_path: Path):
    bad_fmt = tmp_path / "bad_format.jsonl"
    bad_fmt.write_text(
        json.dumps({"url": "https://arxiv.org/abs/1106.0389", "sha256": "not-a-valid-hash", "excerpt": "abc"}) + "\n",
        encoding="utf-8",
    )
    res_fmt = val.validate_report(valid_exploratory_report, evidence_path=bad_fmt)
    assert res_fmt["valid"] is False
    assert any("valid 64-char hex 'sha256'" in e for e in res_fmt["errors"])

    tampered = tmp_path / "tampered.jsonl"
    tampered.write_text(
        "\n".join(
            [
                json.dumps(
                    {
                        "url": "https://arxiv.org/abs/1106.0389",
                        "sha256": "0" * 64,
                        "excerpt": "Modified excerpt that does not match hash",
                    }
                ),
                json.dumps(
                    {
                        "url": "https://openlibrary.org/works/OL19293745W",
                        "sha256": hashlib.sha256(b"real excerpt").hexdigest(),
                        "excerpt": "real excerpt",
                    }
                ),
            ]
        )
        + "\n",
        encoding="utf-8",
    )
    res_tampered = val.validate_report(valid_exploratory_report, evidence_path=tampered)
    assert res_tampered["valid"] is False
    assert any("SHA-256 mismatch" in e for e in res_tampered["errors"])


def test_missing_conditions_and_missing_file_fail_cleanly(val, tmp_path: Path):
    bad = tmp_path / "bad_conditional.md"
    bad.write_text(
        """---
topic: "Missing conditions"
mode: conclusive
date: 2026-12-30
verdict: Conditional
confidence: high
---

## Summary
Summary.

## Verdict
- Verdict: Conditional
- Confidence: high

## Arguments
- Claim ([Spec](https://example.org/spec)).

## Counterarguments
- Counter ([Spec](https://example.org/spec)).

## Strongest Counterargument
Strong counter.

## What Would Change the Verdict
New data.

## Sources
- [Spec](https://example.org/spec)

## Open Questions
- None.
""",
        encoding="utf-8",
    )
    res = val.validate_report(bad)
    assert res["valid"] is False
    assert any("Conditions" in e for e in res["errors"])
    assert any("Rationale" in e for e in res["errors"])

    missing_res = val.validate_report(tmp_path / "does_not_exist.md")
    assert missing_res["valid"] is False
    assert missing_res["mode"] is None


# --- Epistemic & source-health audit, verdict_scope, and --strict-quality tests ---


def _build_conclusive_report(
    tmp_path: Path,
    name: str,
    *,
    confidence: str = "medium",
    verdict_scope_line: str = "",
    arguments_lines: list[str] | None = None,
    counter_lines: list[str] | None = None,
    source_lines: list[str] | None = None,
    open_questions: str = "- None.",
) -> Path:
    args_block = "\n".join(arguments_lines or ["- Primary claim ([RFC 9114](https://rfc-editor.org/rfc/rfc9114))."])
    counter_block = "\n".join(
        counter_lines or ["- Counterpoint ([ACM Study](https://dl.acm.org/doi/10.1145/1234567))."]
    )
    sources_block = "\n".join(
        source_lines
        or [
            "- [RFC 9114](https://rfc-editor.org/rfc/rfc9114)",
            "- [ACM Study](https://dl.acm.org/doi/10.1145/1234567)",
        ]
    )
    scope_row = f"{verdict_scope_line}\n" if verdict_scope_line else ""
    p = tmp_path / name
    p.write_text(
        f"""---
topic: "Test question"
mode: conclusive
date: 2026-12-30
verdict: Definitive
{scope_row}confidence: {confidence}
---

## Summary
Concise summary.

## Verdict
- **Verdict**: Definitive
- **Confidence**: {confidence}
- **Rationale**: Primary evidence converges across independent measurements.

## Arguments
{args_block}

## Counterarguments
{counter_block}

## Strongest Counterargument
Steelmanned counterargument.

## What Would Change the Verdict
New independent primary measurements reversing the effect.

## Sources
{sources_block}

## Open Questions
{open_questions}
""",
        encoding="utf-8",
    )
    return p


def test_confidence_high_with_access_gap_warns_and_medium_does_not(val, tmp_path: Path):
    high_gap = _build_conclusive_report(
        tmp_path,
        "high_gap.md",
        confidence="high",
        open_questions="- Primary appendix returned HTTP 403 and supplementary table is paywalled (not directly read).",
    )
    res_high = val.validate_report(high_gap)
    assert res_high["valid"] is True, res_high["errors"]
    assert any("Confidence calibration risk" in w for w in res_high["warnings"])

    med_gap = _build_conclusive_report(
        tmp_path,
        "med_gap.md",
        confidence="medium",
        open_questions="- Primary appendix returned HTTP 403 and cookie wall blocked full text.",
    )
    res_med = val.validate_report(med_gap)
    assert res_med["valid"] is True, res_med["errors"]
    assert not any("Confidence calibration risk" in w for w in res_med["warnings"])

    high_clean = _build_conclusive_report(
        tmp_path,
        "high_clean.md",
        confidence="high",
        open_questions="- Future longitudinal follow-up over 5 years.",
    )
    res_clean = val.validate_report(high_clean)
    assert res_clean["valid"] is True
    assert not any("Confidence calibration risk" in w for w in res_clean["warnings"])


def test_single_domain_concentration_warning_thresholds(val, tmp_path: Path):
    concentrated = _build_conclusive_report(
        tmp_path,
        "concentrated.md",
        arguments_lines=[
            "- Point 1 ([Post 1](https://www.single-blog.example/a)).",
            "- Point 2 ([Post 2](https://single-blog.example/b)).",
        ],
        counter_lines=[
            "- Counter 1 ([Post 3](https://single-blog.example/c)).",
            "- Counter 2 ([Paper](https://arxiv.org/abs/2501.00001)).",
        ],
        source_lines=[
            "- [Post 1](https://www.single-blog.example/a)",
            "- [Post 2](https://single-blog.example/b)",
            "- [Post 3](https://single-blog.example/c)",
            "- [Paper](https://arxiv.org/abs/2501.00001)",
        ],
    )
    res_conc = val.validate_report(concentrated)
    assert res_conc["valid"] is True, res_conc["errors"]
    assert any("Single-domain citation concentration" in w and "single-blog.example" in w for w in res_conc["warnings"])

    # Exactly 50% (2 of 4) should NOT trigger >50% warning
    balanced = _build_conclusive_report(
        tmp_path,
        "balanced.md",
        arguments_lines=[
            "- Point 1 ([Spec 1](https://ietf.org/a)).",
            "- Point 2 ([Spec 2](https://ietf.org/b)).",
        ],
        counter_lines=[
            "- Counter 1 ([Paper 1](https://arxiv.org/abs/1)).",
            "- Counter 2 ([Paper 2](https://dl.acm.org/doi/2)).",
        ],
        source_lines=[
            "- [Spec 1](https://ietf.org/a)",
            "- [Spec 2](https://ietf.org/b)",
            "- [Paper 1](https://arxiv.org/abs/1)",
            "- [Paper 2](https://dl.acm.org/doi/2)",
        ],
    )
    res_bal = val.validate_report(balanced)
    assert res_bal["valid"] is True, res_bal["errors"]
    assert not any("Single-domain citation concentration" in w for w in res_bal["warnings"])

    # Fewer than 4 inline citations should NOT trigger concentration warning
    small = _build_conclusive_report(
        tmp_path,
        "small.md",
        arguments_lines=[
            "- Point 1 ([Post 1](https://single-blog.example/a)).",
            "- Point 2 ([Post 2](https://single-blog.example/b)).",
        ],
        counter_lines=["- Counter ([Post 3](https://single-blog.example/c))."],
        source_lines=[
            "- [Post 1](https://single-blog.example/a)",
            "- [Post 2](https://single-blog.example/b)",
            "- [Post 3](https://single-blog.example/c)",
        ],
    )
    res_small = val.validate_report(small)
    assert res_small["valid"] is True, res_small["errors"]
    assert not any("Single-domain citation concentration" in w for w in res_small["warnings"])


def test_wikipedia_reliance_warns_with_few_domains_and_clears_with_diverse_sources(val, tmp_path: Path):
    wiki_thin = _build_conclusive_report(
        tmp_path,
        "wiki_thin.md",
        arguments_lines=["- Background ([Wiki](https://en.wikipedia.org/wiki/QUIC))."],
        counter_lines=["- Paper ([ACM](https://dl.acm.org/doi/10.1145/1234567))."],
        source_lines=[
            "- [Wiki](https://en.wikipedia.org/wiki/QUIC)",
            "- [ACM](https://dl.acm.org/doi/10.1145/1234567)",
        ],
    )
    res_thin = val.validate_report(wiki_thin)
    assert res_thin["valid"] is True, res_thin["errors"]
    assert any("Encyclopedia reliance risk" in w for w in res_thin["warnings"])

    wiki_diverse = _build_conclusive_report(
        tmp_path,
        "wiki_diverse.md",
        arguments_lines=[
            "- Background ([Wiki](https://en.wikipedia.org/wiki/QUIC)).",
            "- Spec ([RFC](https://rfc-editor.org/rfc/rfc9000)).",
        ],
        counter_lines=[
            "- Paper ([ACM](https://dl.acm.org/doi/10.1145/1234567)).",
            "- Study ([ArXiv](https://arxiv.org/abs/2501.00001)).",
        ],
        source_lines=[
            "- [Wiki](https://en.wikipedia.org/wiki/QUIC)",
            "- [RFC](https://rfc-editor.org/rfc/rfc9000)",
            "- [ACM](https://dl.acm.org/doi/10.1145/1234567)",
            "- [ArXiv](https://arxiv.org/abs/2501.00001)",
        ],
    )
    res_div = val.validate_report(wiki_diverse)
    assert res_div["valid"] is True, res_div["errors"]
    assert res_div["unique_domains"] == 4
    assert not any("Encyclopedia reliance risk" in w for w in res_div["warnings"])


@pytest.mark.parametrize("scope", ["claim", "literature", "decision"])
def test_verdict_scope_accepts_valid_values(val, tmp_path: Path, scope: str):
    report = _build_conclusive_report(
        tmp_path,
        f"scope_{scope}.md",
        verdict_scope_line=f"verdict_scope: {scope}",
    )
    res = val.validate_report(report)
    assert res["valid"] is True, res["errors"]
    assert res["verdict_scope"] == scope


@pytest.mark.parametrize("bad_line", ["verdict_scope: global", "verdict_scope:"])
def test_verdict_scope_rejects_invalid_values(val, tmp_path: Path, bad_line: str):
    report = _build_conclusive_report(
        tmp_path,
        "bad_scope.md",
        verdict_scope_line=bad_line,
    )
    res = val.validate_report(report)
    assert res["valid"] is False
    assert any("verdict_scope" in e for e in res["errors"])


def test_strict_quality_cli_exit_codes(val, valid_exploratory_report: Path, tmp_path: Path, capsys):
    warn_report = _build_conclusive_report(
        tmp_path,
        "warn_only.md",
        confidence="high",
        open_questions="- Supplementary dataset is inaccessible behind a login paywall.",
    )

    assert val.main([str(warn_report)]) == 0
    out_default = capsys.readouterr().out
    assert "[PASS]" in out_default and "[WARN]" in out_default

    assert val.main([str(warn_report), "--strict-quality"]) == 1
    out_strict = capsys.readouterr().out
    assert "[FAIL]" in out_strict and "[WARN]" in out_strict

    assert val.main([str(warn_report), "--strict-quality", "--json"]) == 1
    json_strict = json.loads(capsys.readouterr().out)
    assert json_strict["valid"] is False
    assert json_strict["strict_quality"] is True
    assert json_strict["errors"] == []
    assert len(json_strict["warnings"]) >= 1

    assert val.main([str(valid_exploratory_report), "--strict-quality"]) == 0
    assert "[PASS]" in capsys.readouterr().out


def test_evidence_match_for_web_snapshot_and_redirected_requested_url(val, tmp_path: Path):
    report = tmp_path / "spa_report.md"
    report.write_text(
        """---
topic: "SPA profile verification"
mode: exploratory
date: 2026-12-30
---

# SPA Profile Verification

## Summary
Client-side rendered profile verified via file-backed snapshot extraction.

## Findings

### Public Profile
- Public bug bounty standing verified from rendered profile ([HackerOne Profile](https://hackerone.com/demo)).

## Sources
- [HackerOne Profile](https://hackerone.com/demo)

## Open Questions
- None.
""",
        encoding="utf-8",
    )
    excerpt = "# Demo\nReputation: 500"
    ev = tmp_path / "evidence.jsonl"
    ev.write_text(
        json.dumps(
            {
                "timestamp": "2026-12-30T00:00:00Z",
                "sha256": hashlib.sha256(excerpt.encode("utf-8")).hexdigest(),
                "url": "https://hackerone.com/demo?type=user",
                "requested_url": "https://hackerone.com/demo",
                "source_type": "web_snapshot",
                "snapshot_path": str(tmp_path / ".snapshots" / "hackerone-demo.yml"),
                "capture_method": "playwright_cli",
                "excerpt": excerpt,
            }
        )
        + "\n",
        encoding="utf-8",
    )
    res = val.validate_report(report, evidence_path=ev)
    assert res["valid"] is True, res["errors"]
    assert res["evidence_entries"] == 1


def test_confidence_high_warns_when_js_only_source_skipped_without_browser(val, tmp_path: Path):
    report = _build_conclusive_report(
        tmp_path,
        "high_js_gap.md",
        confidence="high",
        open_questions="- Primary HackerOne profile is JS-only and was skipped without browser support.",
    )
    res = val.validate_report(report)
    assert res["valid"] is True, res["errors"]
    assert any("Confidence calibration risk" in w for w in res["warnings"])
