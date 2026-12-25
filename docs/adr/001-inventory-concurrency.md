# ADR-001 — Serialize stock mutations per SKU

Status: Accepted | Related: RF-01–06, RNF-REL-01, RNF-SCA-01/02

## Context

One SKU may be targeted by thousands of concurrent requests. All related inventory counters and reservation states must commit atomically and respect deadlines; retries and horizontal scaling must not oversell.

## Alternatives

| Option | Benefits | Drawbacks |
|---|---|---|
| READ COMMITTED + pessimistic row locking | Explicit lock/transaction semantics; simple correctness reasoning | Hot SKU wait and bounded throughput |
| Optimistic version/CAS | Good under low write contention, no long lock waits | High retry amplification on hot SKU; more transition choreography |
| SERIALIZABLE | Strong isolation semantics and anomaly detection | Aborted transactions under contention; requires retry discipline |
| Distributed lock | Coordination across services | Extra failure mode, lease/fencing complexity, unnecessary with one DB |

## Decision

Use PostgreSQL READ COMMITTED and row-level FOR UPDATE on the SKU, then reservation when applicable. All writers follow the same order (preceded by receipt claim for HTTP commands). Recheck rules after locks and commit all effects together. Use database wall-clock time after locks for the deadline decision. Use a simple guarded atomic SQL update as a benchmark alternative where appropriate; do not mix algorithms casually.

## Consequences

Same-SKU writes serialize, independent SKUs can progress concurrently, and counters/state are visible atomically after commit. Bound lock and transaction time; retry transient failure safely. Explicit locking is not a general serializability guarantee for arbitrary new operations. Prove invariants under real PostgreSQL race tests and measure lock contention; revisit if observed capacity misses A01 targets.
