---
topic: "Local-first sync architectures and CRDT foundations"
mode: exploratory
date: 2026-12-30
---

# Local-First Sync Architectures and CRDT Foundations

## Summary
Local-first software keeps primary application state on the user's device and synchronizes changes asynchronously across replicas. Across foundational papers, engineering talks, and reference books, two design families dominate: Conflict-Free Replicated Data Types (CRDTs) for automatic merge semantics and server-sequenced sync engines for relational schemas.

## Findings

### Core Concepts and Primary Literature
- The foundational CRDT framework distinguishes state-based (CvRDT) and operation-based (CmRDT) convergence guarantees under asynchronous networks ([A Comprehensive Study of CRDTs (Shapiro et al.)](https://www.example.com)).
- Standard distributed-systems books frame CRDTs as one point on the consistency/availability trade-off alongside operational transformation and last-write-wins registers ([Designing Data-Intensive Applications](https://www.example.com)).

### Practitioner Perspectives and Trade-offs
- Independent researcher talks emphasize metadata overhead and garbage-collection complexity in long-lived collaborative documents ([Martin Kleppmann — Local-First Software Talk](https://www.example.com)).
- Production write-ups note that many SaaS apps prefer central-authority sync queues over full peer-to-peer CRDTs when permissions or relational integrity dominate `[uncertain]`.

## Sources
- [A Comprehensive Study of Convergent and Commutative Replicated Data Types](https://www.example.com)
- [Designing Data-Intensive Applications (2017) by Martin Kleppmann](https://www.example.com)
- [Martin Kleppmann — Local-First Software (Conference Talk)](https://www.example.com)

## Open Questions
- How do modern text CRDT libraries compare on memory footprint for 100k+ edit histories in browser environments?
- **Suggested Conclusive follow-up**: "For a collaborative B2B web app with strict role-based permissions, should we choose a server-sequenced sync engine over peer-to-peer CRDTs?"
