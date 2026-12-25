# ADR-003 — Use durable deadline polling for expiration

Status: Accepted | Related: RF-04–06, RNF-REL-03

## Context

A hold must not be confirmed at or after its deadline; physical stock release may be delayed briefly. Expiry must survive process death without in-memory timers or duplicate effects.

## Alternatives

| Option | Benefits | Drawbacks |
|---|---|---|
| Indexed DB polling | Deadline and state in one durable store; easy recovery | Poll overhead and possible backlog |
| Delayed queue/scheduled message | Independent delivery and scaling | Extra broker, duplicate/delayed messages and dual-write coordination |
| Per-process timers | Easy demo | Lost on restart; poorly bounded at scale |
| Lazy expiry on reads/writes only | No worker | Does not meet automatic release deadline under idle traffic |

## Decision

Poll indexed due PENDING rows with bounded batches and concurrency. Each candidate is rechecked in a short transaction using SKU→reservation lock order and DB wall-clock; change state and release counters once. Candidate discovery acquires no reservation locks. Start with one expiry process from the shared app image; independently restart it. Confirmation/cancellation after expiry are rejected even before background release.

## Consequences

Work is durable without a broker; duplicates are harmless, but lag and DB contention must be measured. Pending rows may remain overdue briefly; the API exposes the deadline. Validate nominal expiry delay and recovery of 1,000 overdue holds. If polling cannot meet the target, optimize index/batch sizing and reconsider scheduling architecture with evidence.
