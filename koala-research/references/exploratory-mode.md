# Exploratory Mode Guide

Load this guide when the user wants broad discovery, cross-format source mapping, or open-ended learning across a topic.

## Objective

Surface the landscape accurately from diverse, traceable sources—text articles, official docs, online/local PDFs, video talks/interviews, and books—without over-committing to a premature verdict.

## Multi-Wave Plan (Default Cap: 3 Waves)

### Wave 1 — Landscape & Primary Anchors
- Run 3–5 varied web queries to map core terminology, canonical primary sources (specs, official docs, foundational papers/PDFs, maintainer posts), and key practitioners.
- Extract the top 3–5 highest-signal sources via [extract_source.py](../scripts/extract_source.py) using `--save-evidence` (and pagination flags per `SKILL.md` §3).
- **Interactive update**: Share one concise sentence summarizing the core shape of the topic discovered so far.

### Wave 2 — Format Diversity (Videos, Books & Niche Experts)
- Explicitly expand beyond web articles:
  - **Videos**: Find high-signal conference talks, technical walkthroughs, or creator deep dives; extract transcripts via `--type video`.
  - **Books**: Query canonical books via `--type book "<topic or title>"` (or inspect user-supplied local `.epub`/`.pdf` files via `--type local`).
  - **Papers / PDFs**: Extract key online papers via `--type pdf "<url>"` (auto-detected by `--type web` too).
- Tag every source using [source_tags.json](../resources/source_tags.json) without excluding credible niche experts or independent creators.
- **Interactive update**: Share one concise sentence highlighting a key insight or cross-format contrast (e.g., where practitioner talks diverge from written docs).

### Wave 3 — Contrarian Views & Gap Filling (Optional if Waves 1–2 Suffice)
- Search specifically for criticisms, failure modes, edge cases, and recent updates.
- Fill unanswered questions from Waves 1–2 or mark unresolved gaps explicitly for `## Open Questions`.
- **Interactive update**: Share one concise sentence on the main caveat, disagreement, or remaining gap found.

## Output Requirements (`## Findings` & `## Open Questions`)

- Organize `## Findings` into 3–5 clear thematic subsections rather than a flat link dump.
- Trace every substantive claim back to a primary source whenever reachable (follow secondary summaries to the underlying doc, paper, talk, or book).
- Mark uncorroborated or single-source claims as `[uncertain]`.
- Under `## Open Questions`, list 1–3 concrete, falsifiable questions that emerged as candidates for a Conclusive follow-up (see `SKILL.md` §4).
