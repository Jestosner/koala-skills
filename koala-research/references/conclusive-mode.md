# Conclusive Mode Guide

Load this guide when the user asks a specific question, evaluates a claim, or needs a defensible decision backed by both supporting evidence and counterarguments.

## Objective

Reach a disciplined, falsifiable verdict by actively investigating **both sides** of the question from primary evidence before deciding.

## Multi-Wave Plan (Default Cap: 2 Waves)

### Wave 1 — Steelmanning Both Sides (Parallel or Sequential)
Split evidence gathering cleanly to prevent confirmation bias:
- **Track A (Supporting / Pro Evidence)**: Search for primary empirical data, benchmarks, official specs, peer-reviewed PDFs, or first-hand case studies supporting the claim or option A.
- **Track B (Counterarguments / Con Evidence)**: Independently search for rebuttals, replications that failed, production postmortems, methodological critiques, or primary evidence favoring alternatives.
- Extract bounded text via [extract_source.py](../scripts/extract_source.py) using `--save-evidence` (use `--find "<query>"` to locate exact tables, derivations, and methodological caveats before slicing pages/offsets per `SKILL.md` §3).
- **Interactive update**: Share one concise sentence summarizing the strongest evidence found on each side so far.

### Wave 2 — Adjudication & Primary-Source Deep Check
- Identify the exact points where Track A and Track B conflict (methodology, version/date, workload conditions, sample bias, or outdated assumptions).
- Follow conflicting secondary claims back to primary sources (original papers/PDFs, release notes, source specs, raw datasets).
- Stop after Wave 2 unless a decisive missing source requires user approval for a Wave 3 check.
- **Interactive update**: Share one concise sentence stating what resolved (or blocked) the conflict between the two sides.

## Verdict Rubric (Exactly One Overall Verdict Required)

Every verdict MUST include a concise 1–2 sentence **Rationale** inside `## Verdict` explaining why the primary evidence leads to that verdict.

| Verdict | When to Issue | Mandatory Extra Detail |
| :--- | :--- | :--- |
| **Definitive** | High-quality primary evidence strongly converges and core counterarguments are addressed or refuted. | Concise **Rationale** anchored in cited primary sources. |
| **Conditional** | The answer holds only under specific constraints, workloads, versions, or assumptions. | Concise **Rationale** + explicit **Conditions:** bullet list stating when the answer flips. |
| **Inconclusive** | Primary evidence genuinely conflicts, lacks rigor, or key evidence is unavailable/unmeasured. | Concise **Rationale** + explicit **Missing Evidence:** bullet list stating exactly what data is absent. |

## Confidence Scale & Verdict Criteria

- **Verdict scope** (`claim` | `literature` | `decision`): Set `verdict_scope` explicitly in frontmatter so evaluating a single source's claim is not conflated with settling the broader literature or a practical decision.
- **Confidence** (`high` | `medium` | `low`): Calibrate against primary-source access—avoid `high` when key primary sources remain blocked or uninspected under `## Open Questions`.
  - `high`: Multiple independent primary sources agree; counterarguments tested and accounted for.
  - `medium`: Credible primary evidence leans one way, but scope limits, age, or partial gaps remain.
  - `low`: Thin, indirect, outdated, or heavily contested evidence.
- **Strongest Counterargument**: State the best, steelmanned objection or opposing evidence—never a strawman.
- **What Would Change the Verdict**: Concrete, observable evidence or condition that would overturn or upgrade the verdict.
- **Decompose multi-part claims**: If a prompt bundles separate factual, methodological, or causal sub-questions, state the verdict for each sub-claim inside `## Verdict` before issuing the overall verdict—do not collapse mixed sub-claims into a single blanket `Definitive`.
- **Scope-caveat your own evidence**: Explicitly state what each cited study or dataset does *not* cover (population, intervention, timeframe, or confounder limits) so narrow evidence is never over-extrapolated to settle a broader claim.
- **Keep tone strictly clinical**: Evaluate methods, math, and primary data rather than debating or critiquing authors' rhetorical style; keep credibility notes factual and concise, and never substitute source reputation for quantitative or methodological analysis.
