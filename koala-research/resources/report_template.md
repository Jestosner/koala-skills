# Koala Research Report Templates

Save every completed run to `research/<YYYY-MM-DD>-<slug>/report.md` (with its companion `evidence.jsonl` in the same run directory; suffix `-2`, `-3`, etc. if the folder already exists) using the template matching the active mode.

---

## Exploratory Template

```markdown
---
topic: "<Research topic>"
mode: exploratory
date: YYYY-MM-DD
---

# <Report Title>

## Summary
2–4 sentences summarizing what the landscape looks like, key themes across formats (web, PDFs, videos, books), and the most important takeaway.

## Findings

### <Theme 1>
- Concise finding grounded in inspected source text ([Source Name](https://www.example.com)).

### <Theme 2>
- Concise finding across another format such as a talk, paper/PDF, or book ([Source Name](https://www.example.com)).

## Sources
- [Source Title](https://www.example.com)
- [Creator Talk or Expert Post](https://www.example.com)
- [Book Title (Year) by Author](https://www.example.com)

## Open Questions
- Unresolved gap or inaccessible/paywalled source (if any).
- **Suggested Conclusive follow-up**: "<Specific testable question worth evaluating in Conclusive mode?>"
```

---

## Conclusive Template

```markdown
---
topic: "<Exact question evaluated>"
mode: conclusive
date: YYYY-MM-DD
verdict: Definitive | Conditional | Inconclusive
verdict_scope: claim | literature | decision
confidence: high | medium | low
---

# <Question Title>

## Summary
2–4 sentences stating the question, the verdict and confidence level, and the decisive evidence behind it.

## Verdict
- **Verdict**: Definitive | Conditional | Inconclusive
- **Confidence**: high | medium | low
- **Rationale**: 1–2 concise sentences explaining why the primary evidence leads to this verdict (and sub-claim breakdown if the question has multiple parts).
- **Conditions**: *(Required if verdict is Conditional; omit otherwise)*
  - Condition 1 under which the conclusion holds or flips.
- **Missing Evidence**: *(Required if verdict is Inconclusive; omit otherwise)*
  - Specific primary evidence that is missing or conflicting.

## Arguments
- Primary evidence supporting the claim, noting its exact scope and limits ([Source Name](https://www.example.com)).

## Counterarguments
- Contrasting evidence, methodological limitations, or alternative explanations, noting their scope and limits ([Source Name](https://www.example.com)).

## Strongest Counterargument
Steelmanned statement of the single most credible objection or opposing dataset, and how it weighs against the verdict.

## What Would Change the Verdict
Concrete, observable evidence, benchmark, or condition that would overturn or upgrade this verdict.

## Sources
- [Primary Paper / Spec](https://www.example.com)
- [Practitioner Postmortem / Talk](https://www.example.com)

## Open Questions
- Remaining uncertainties, scope limits, or inaccessible sources not resolved in this run.
```
