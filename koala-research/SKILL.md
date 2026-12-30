---
name: koala-research
description: >-
  Conducts token-efficient exploratory or conclusive internet research across
  web articles, online and local PDFs, video transcripts, and books with
  non-blocking source provenance tagging, claim-support verification, periodic
  one-sentence updates, and a self-contained cited Markdown report. Use when
  the user asks to research a topic, survey sources, or reach a defensible
  verdict with arguments and counterarguments. Does not handle local codebase
  debugging, editing production code, implementation planning, or bypassing
  paywalls and bot checks.
---

# Koala Research

Agent-neutral workflow for self-contained exploratory and conclusive research.

## 1. Capability Check & Graceful Degradation

Before starting, verify which host capabilities are available in the current environment:

- **Subagents unavailable**: Run the exact same research waves sequentially in the current thread—never stall or abort.
- **Web access unavailable**: Tell the user immediately and state which online steps are skipped. Proceed only if the user provided local files (PDF, EPUB, HTML, Markdown, text) to analyze; otherwise stop cleanly.
- **Code execution unavailable**: Tell the user immediately that [extract_source.py](./scripts/extract_source.py) and [validate_report.py](./scripts/validate_report.py) are skipped. Fall back to concise manual extraction and the manual verification checklist in Step 5.
- **Optional extractor dependencies missing**: When code execution is available, run `python ./scripts/extract_source.py --check-deps` before extraction. If any optional package (`trafilatura`, `pypdf`, `youtube-transcript-api`) is missing, **prompt the user directly** to either:
  1. **Install missing packages and continue** (run the reported `pip install ...` command after user confirmation, then proceed), or
  2. **Continue without installing** (use built-in stdlib fallbacks for HTML, EPUB, Open Library/Google Books, and plain text, and log any skipped PDF/video transcript sources under `## Open Questions`).
  Remember the user's choice for the rest of the run so they are not prompted repeatedly.
- **Browser fallback unavailable (`playwright-cli`)**: `extract_source.py --check-deps` also reports `browser_fallback.playwright_cli_available` without stalling. Static zero-JS extraction stays the primary path; if `playwright-cli` is absent, skip JS-only pages and log their URL and reason under `## Open Questions` (see [provenance-and-safety.md](./references/provenance-and-safety.md) for fallback and SSRF rules).

## 2. Mode Selection

Judge the user's intent directly before starting any search:

- **Exploratory** — Choose when the prompt is open-ended, asks to survey a space, discover tools/sources/perspectives, compare what exists, or build understanding without a yes/no or forced-choice verdict. Load [exploratory-mode.md](./references/exploratory-mode.md).
- **Conclusive** — Choose when the prompt asks a specific testable question, requests a verdict, asks whether a claim holds, or asks to weigh arguments and counterarguments for a decision. Load [conclusive-mode.md](./references/conclusive-mode.md).
- **Ambiguous** — Choose when the prompt names only a broad topic or mixes discovery and decision framing without making the goal clear. **Ask the user directly** whether they want Exploratory mapping or a Conclusive verdict (and clarify the exact question if Conclusive) before running searches.

### Mode Selection Calibration Prompts

| Sample Prompt | Expected Mode | Rationale |
| :--- | :--- | :--- |
| "Map out the best books, conference talks, and technical articles on CRDTs so I can understand how local-first sync works." | **Exploratory** | Open-ended multi-format landscape survey; no single verdict requested. |
| "Does HTTP/3 measurably reduce tail latency over HTTP/2 for mobile web apps, or is the gain mostly theoretical?" | **Conclusive** | Specific testable claim requiring primary evidence, counterarguments, and a verdict. |
| "Look into Rust async runtimes for me." | **Ambiguous → Ask user** | Could mean surveying the ecosystem (Exploratory) or deciding whether to pick one runtime over another for a concrete workload (Conclusive). |

## 3. Shared Research Rules

Load [provenance-and-safety.md](./references/provenance-and-safety.md) before reading external sources. It is the single source of truth for the **untrusted-data fence**, **provenance tagging** (tag-not-gate using [source_tags.json](./resources/source_tags.json), clean `## Sources` without tags, opt-in `--strict-allowlist`), and **access boundaries** (no paywall/login/CAPTCHA bypass; log blocked sources under `## Open Questions`).

1. **Isolate each run & never recycle prior reports**:
   - **Prior reports are not evidence**: Never read, search, cite, or anchor on prior files under `research/` as sources or corroboration. Reuse a prior run **only** when the user explicitly asks for a follow-up or mode transition—and even then, re-verify every retained claim against its original primary URL or source file before citing it.
   - **One directory per run**: At the start of a new run, choose a fresh directory `research/<YYYY-MM-DD>-<slug>/` (outside the skill directory; if the user specifies another output root, use that instead). If that directory already exists, append `-2`, `-3`, etc. so a new run never overwrites a prior report or appends to a prior `evidence.jsonl`.
2. **Capped delegation (with no-nesting guard)**: When parallel subagents are available, dispatch up to **4 workers per wave** in fresh context windows for heavy source reading. Include this instruction in every worker brief: *"You are a research worker; execute directly and do not spawn further subagents or invoke this skill again."* If subagents are unavailable, run the same wave sequentially.
3. **Token-efficient extraction & audit logging**: When code execution is available, run [extract_source.py](./scripts/extract_source.py) rather than pulling raw HTML, transcripts, or full PDFs into context. Append `--save-evidence research/<YYYY-MM-DD>-<slug>/evidence.jsonl` (or bare `--save-evidence` for `./evidence.jsonl`) to every call within the same run to log `sha256`, URL, excerpt, and UTC timestamp:
   - Web article or online PDF: `python ./scripts/extract_source.py --type web "<url>" --max-chars 4000`
   - Online or local PDF (with optional page/section jump): `python ./scripts/extract_source.py --type pdf "<url_or_path>" --pages "1-2,last-2" --max-chars 4000`
   - YouTube video transcript: `python ./scripts/extract_source.py --type video "<youtube_url_or_id>" --max-chars 4000`
   - Book metadata/excerpts: `python ./scripts/extract_source.py --type book "<title or query>"`
   - Local document (`.pdf`, `.epub`, `.html`, `.md`, `.txt`, `.yml`, `.yaml`): `python ./scripts/extract_source.py --type local "<path>" --max-chars 4000`
   - **Optional `playwright-cli` browser fallback** (only after static `--type web` returns `js_shell_detected: true` or misses CSR content; see [provenance-and-safety.md](./references/provenance-and-safety.md)):
     - Auto fallback on detected empty JS shells: `python ./scripts/extract_source.py --type web "<url>" --browser-fallback auto --max-chars 4000`
     - Explicit CSR render: `python ./scripts/extract_source.py --type web "<url>" --browser-fallback force --max-chars 4000`
     - Paginate/search a saved snapshot (under `research/<YYYY-MM-DD>-<slug>/.snapshots/`) without relaunching the browser: `python ./scripts/extract_source.py --type local "<snapshot_path>" --source-url "<url>" --find "<term>" --max-chars 4000`
   - **Locating & reading past 4,000 chars**: Use `--find "<term_or_regex>"` to locate matching pages/offsets with compact context snippets before slicing, or pass `--pages "1-3,last-2"` (PDFs), `--section "Methods"` / `"Conclusion"`, or `--offset <next_offset>` (from prior JSON output). To paginate after a `--section` call, **omit `--section`** and pass `--offset <next_offset>`.
   - **Mid-run missing dependencies**: If `extract_source.py` returns `status: "missing_dependency"` (`prompt_required: true`), follow the user-choice flow in Section 1.
4. **Interactive updates**: After each research wave, send the user **one concise sentence** stating the highest-signal finding or surprise so far.
5. **Stopping limits**: Default cap of **3 waves** (Exploratory) or **2 argument/counterargument waves** (Conclusive). Pause and ask the user before running extra waves.

## 4. Seamless Mode Transitions

- **Exploratory → Conclusive**: At a checkpoint or at the end of an Exploratory run, if clear contested claims or decisions emerge, propose 1–3 concrete testable questions and ask whether to transition into Conclusive mode in the same session.
- **Conclusive → Exploratory**: If a Conclusive run stalls because the underlying landscape or terminology is unmapped, suggest switching to a quick Exploratory wave first, then returning to issue a verdict.
- Reuse already-extracted primary sources when transitioning so work is never repeated, while re-verifying every retained claim against the original primary URL or file rather than treating the prior report text itself as evidence.

## 5. Claim Verification, Report Saving & Validation

Follow [report_template.md](./resources/report_template.md) (see minimal examples in [exploratory-report-example.md](./examples/exploratory-report-example.md) and [conclusive-report-example.md](./examples/conclusive-report-example.md)).

1. **Stage A — Claim-support check (mandatory before saving)**:
   - Review every key finding, statistic, quote, and verdict premise against the actual extracted source text (not just search snippets or titles).
   - Confirm each cited source directly supports the exact claim attributed to it.
   - If a claim is only partially supported or inferred, narrow its wording, mark it `[uncertain]`, or remove it. Never cite a source you did not inspect.
2. **Save self-contained report**:
   - Write one standalone Markdown file to `research/<YYYY-MM-DD>-<slug>/report.md` (creating the run directory if needed; suffix `-2`, `-3`, etc. if a folder for that date and slug already exists) matching the active mode's schema in [report_template.md](./resources/report_template.md).
3. **Stage B — Structural, citation & evidence validation**:
   - When code execution is available, run [validate_report.py](./scripts/validate_report.py) with `--evidence` whenever an evidence log was saved:
     `python ./scripts/validate_report.py research/<YYYY-MM-DD>-<slug>/report.md --evidence research/<YYYY-MM-DD>-<slug>/evidence.jsonl`
   - This verifies required frontmatter and headings, inline citations inside `## Findings` / `## Arguments`, bidirectional consistency between inline links and `## Sources`, URL coverage plus SHA-256 excerpt integrity against the extracted evidence log, and epistemic/source-health warnings (pass `--strict-quality` to fail on warnings too). Fix any reported errors and re-run until validation exits `0`.
   - If code execution is unavailable, manually verify every required frontmatter key, heading, conditional/inconclusive clause, inline citation, and matching `## Sources` link, and note that automated validation was skipped.
4. **Handoff summary**: Tell the user the saved report path, the headline takeaway or verdict, any skipped capabilities/inaccessible sources, and (if relevant) one suggested next-step transition.
