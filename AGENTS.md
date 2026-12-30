# Project 01 handoff — Inventory & Reservation API

Read the portfolio-level `AGENTS.md` and `FRAMEWORK.md` from the companion engineering-portfolio-framework before acting. If they are missing, request the current framework package rather than guessing.

Read [A01](docs/project-specification.md), [A02](docs/technical-design.md), and all three accepted ADRs ([001](docs/adr/001-inventory-concurrency.md), [002](docs/adr/002-atomic-idempotency.md), [003](docs/adr/003-durable-expiry.md)).

A02 §8 contains initial backlog and validation scenario IDs. Use versioned Markdown task files under `backlog/` as A03; each file owns its criteria, status and evidence; the Software Engineer remains the assignee.

Read A02 §9 as the checkpoint until a living project README exists; thereafter use the README for current status.

The common handoff contract governs ownership, AI assistance and execution authorization.

No AWS emulation, real AWS credentials, provisioning or real AWS calls in local/CI work.

Real PostgreSQL transactions are essential. Read the actual local resource limits, deadline and receipt semantics; do not substitute SQLite/in-memory/mock state for real integration tests. Preserve all 20 requirements.

Apply implementation independence from FRAMEWORK.md §6; keep requirement, competency, task, ADR and validation references in engineering documentation, with links to actual code/tests rather than embedding them in implementation.
