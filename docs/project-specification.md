# Inventory & Reservation API — Project Specification (A01)

| Field | Value |
|---|---|
| Project ID | 01 |
| Framework | Engineering Portfolio Framework v1.6.1 (scope approved under v1.3.2) |
| Repository | `inventory-reservation-api` |
| Artifact version | 0.4.4 |
| Status | Approved scope/targets — editorial revision |

## 1. Context and objectives

An online retailer has limited stock and must hold units temporarily while customers decide whether to complete a purchase. Concurrent requests, retries, expired holds and service interruptions must not cause overselling, duplicate stock movements or inconsistent reservation states.

Build a small REST backend that manages stock for individual SKUs and supports temporary reservations, confirmation, cancellation and automatic expiry. The central engineering challenge is to preserve inventory invariants under concurrent access and failures while maintaining predictable performance and operational visibility.

The project establishes the reusable production-engineering baseline for the portfolio. Implementation and validation roles follow the [project handoff](../AGENTS.md). Business correctness takes precedence over throughput: when capacity is exhausted or persistence is unavailable, reject or defer work safely rather than return false success.

## 2. Target capabilities

The IDs and priorities reference the portfolio competency matrix. Approved targets and expected project evidence drive the work. At closure, record demonstrated learning in A06 and update the matrix with verified evidence.

| ID | Capability | Priority | Expected evidence |
|---|---|---|---|
| C01 | Advanced Python | P0 | Typed, maintainable service; explain concurrency and resource handling. |
| C02 | API design and development | P0 | Explicit API contract, validation, errors and idempotent commands. |
| C03 | Relational databases and SQL | P0 | Schema, constraints, migrations, transactions and query plans. |
| C04 | Concurrency and asynchronous processing | P0 | Concurrency experiments, expiry processing and race analysis. |
| C05 | Automated testing | P0 | Deterministic and concurrent tests using real persistence. |
| C06 | Software architecture | P0 | Modular design, dependency boundaries and justified trade-offs. |
| C15 | Caching and query optimization | P1 | Query-plan analysis and measured optimization; evaluate caching without compromising stock correctness. |
| C18 | Consistency and idempotency | P1 | Invariant checks, retry/replay tests and recovery evidence. |

Reinforce C08 (performance), C09 (resilience), C14 (security), C19 (containers), C21 (CI/CD) and C26 (observability) through the quality requirements. Do not introduce additional subsystems solely to exercise a tool.

## 3. Scope and constraints

### In scope

- A single inventory location and one SKU per reservation.
- SKU creation, positive restocking and inventory queries.
- Reservation queries, creation, confirmation, cancellation and automatic expiry.
- Two pre-provisioned roles (inventory operator and buyer), with buyer-specific reservation ownership.
- API and operational interfaces only.

### Out of scope

Frontend, checkout and payment processing, orders and shipping, multi-warehouse allocation, multi-SKU reservations, stock transfers, returns, user registration, multi-tenancy, external commerce integrations, microservices, Kubernetes, AI features and mandatory cloud deployment.

### Constraints

Python is the primary language. Relational persistence is required for the learning goal. FastAPI and PostgreSQL were the proposed baseline; [A02](technical-design.md) records the approved technology choices, transaction strategy, process topology and expiry scheduling.

Use synthetic data in an isolated, reproducible local or containerized environment. The data is non-sensitive, but credentials require protection.

No real AWS calls or provisioning are permitted during local development or CI, including load and fault tests. AWS migration planning is mandatory at closure; execution requires separate approval.

Run load and fault tests only in the authorized environment, with bounded client concurrency, time limits and resource budgets.

### Domain rules (authoritative business invariants)

- Stock is accounted for per SKU using non-negative integer quantities. At all observable committed states: **total units added = available + held + cumulatively confirmed**. Confirmed units represent permanently allocated inventory in this project's scope.
- A reservation holds a positive integer quantity from exactly one SKU and belongs to the authenticated buyer. It begins `PENDING`. Only one terminal transition is allowed: `CONFIRMED`, `CANCELLED` or `EXPIRED`.
- Creation reduces availability and increases held quantity atomically; confirmation moves held units to confirmed units; cancellation or expiry returns held units to availability exactly once.
- A pending reservation has a server-assigned expiry timestamp (default hold: 5 minutes, configurable for tests). Confirmation is allowed only strictly before that timestamp; at or after it, expiry wins against confirmation/cancellation. Physical release may be asynchronous within the expiry SLO.
- Competing operations must be equivalent to some valid serial order for a given SKU/reservation, respecting the expiry rule. No negative stock, duplicate terminal effects or over-allocation is permitted.
- No stock mutation may be reported as successful until its durable business effect has committed. Reads represent a consistent committed snapshot, not a promise that stock remains available for a future request.

## 4. Functional requirements

| ID | Requirement | Acceptance criterion |
|---|---|---|
| RF-01 | Create SKU and restock | Operator can create a unique SKU with non-negative initial quantity and add positive stock. Duplicate SKU creation, invalid quantities and unauthorized changes are rejected without modifying inventory. |
| RF-02 | Query inventory | Authenticated users can retrieve a SKU's available, held and confirmed quantities and total received. Unknown SKU returns not found; returned quantities satisfy the conservation rule. |
| RF-03 | Create reservation | Buyer can reserve a positive quantity of existing available stock. On success, a unique pending reservation, expiry and correct inventory movement are visible. Insufficient stock returns a business conflict with no stock mutation. |
| RF-04 | Confirm reservation | Owner can confirm once before expiry. Held quantity moves to confirmed, availability is unchanged; conflicting terminal or expired transitions are rejected without additional effects. |
| RF-05 | Cancel reservation | Owner can cancel a pending, unexpired reservation. Held units are returned exactly once; conflicting terminal or expired transitions are rejected without additional effects. |
| RF-06 | Expire reservations | Unconfirmed holds expire automatically and release stock within RNF-REL-03; expiry remains correct after interruption and competing actions. |
| RF-07 | Query reservation | Owner can retrieve reservation ID, SKU, quantity, status and timestamps; a different buyer cannot retrieve or mutate it. |
| RF-08 | Retry commands safely | Every mutating command accepts an idempotency key scoped to authenticated principal and operation. Repeated equivalent requests return the original committed result without repeating effects; reuse with a changed semantic payload is rejected. Preserve replay protection for at least 24 hours from commitment, including across restarts. Transient failures without a committed effect remain retryable. |

Errors distinguish invalid input, unauthenticated/forbidden access, not found, business conflict, throttling and transient unavailability. Exact HTTP contracts, limits and error schemas belong in A02/OpenAPI.

## 5. Non-functional requirements

All thresholds below are **approved acceptance targets**, not observed performance. Assess them against the declared resource envelope. Changes require explicit owner approval, documented justification in A01 and revalidation; correctness and access-control invariants cannot be relaxed to improve benchmark results.

### Workload and environment

- Reference system budget: up to 4 vCPU and 8 GiB RAM in total for API, persistence and expiry components; load generator and observability tooling outside that budget, with their resources recorded. Record CPU, memory, storage, versions, instance counts and network conditions in A05. If infrastructure differs, document and agree a revised envelope before comparing runs.
- Reproducible synthetic dataset: 1,000 SKUs, 100,000 historical reservations and 1,000 test buyers. Baseline stock and fixtures must support the full nominal workload without unintended exhaustion. Reset between scenarios; verification queries must not be counted as client traffic.
- Nominal: 200 requests/s offered for 15 minutes after 2-minute warm-up; 60% inventory/reservation reads, 25% reservation creates, 10% confirmations, 5% cancellations, using valid owned reservations. Record offered, completed and dropped load. Exclude planned business conflicts from unexpected error rate, but report them separately.
- Contention drill: fresh SKU with 100 units; 10,000 distinct logical requests for one unit, issued as a synchronized burst with 10,000 outstanding client operations and sufficient load-generator capacity. Use unique idempotency keys and a hold duration longer than the test. This measures a burst, not 10,000 requests/s or guaranteed simultaneous database transactions.
- Additional scenarios: step load up to 2x nominal, a short 10x spike, 60-minute soak at nominal load, interrupted application/expiry execution, persistence unavailability, and a backup/restore exercise. Define safe abort thresholds in A05; do not test against public systems.

### Quality acceptance criteria

#### RNF-SEC-01 — Security

Authenticate callers, enforce role and ownership boundaries.

**Acceptance criteria:**

- All defined anonymous, invalid credential, cross-owner and wrong-role tests deny access; zero unauthorized reads or mutations.

#### RNF-SEC-02 — Security

Protect inputs, secrets and dependencies; limit abusive clients.

**Acceptance criteria:**

- Invalid type/range/size inputs cannot corrupt state; injection tests pass; no committed secrets, no credentials in telemetry, no unresolved critical or exploitable high-severity findings.
- Excess traffic is explicitly rejected or bounded.
- Use TLS for non-loopback client access.

#### RNF-REL-01 — Reliability

Preserve domain invariants across concurrent create/confirm/cancel/expire operations.

**Acceptance criteria:**

- Zero conservation, negativity or duplicate terminal-effect violations after every tested race.
- In the 10,000-request drill, exactly 100 logical reservations succeed, the other 9,900 reach insufficient-stock conflicts after bounded retries, and final held = 100, available = 0, confirmed = 0; all outcomes resolve within 120 s before expiry.
- Repeat at least 3 times.

#### RNF-REL-02 — Reliability

Handle duplicate commands, lost responses, process interruption and persistence outage.

**Acceptance criteria:**

- Replay identical commands, including post-commit lost responses and restart, with zero duplicate business effects.
- No false success on outage; recover normal operation within 60 s after dependency restoration in the defined process-failure drill.
- No loss of acknowledged writes in process-restart tests.

#### RNF-REL-03 — Reliability

Release expired reservations even after worker/application interruption.

**Acceptance criteria:**

- Under nominal load, at least 99% of expired holds release within 5 s of expiry and all within 30 s; after expiry processing is restored, all overdue holds release within 60 s in a drill with 1,000 overdue holds.
- No post-expiry confirmation and no double release.

#### RNF-REL-04 — Reliability

Recover from simulated destructive data loss.

**Acceptance criteria:**

- Restore a verified backup to an isolated environment within 5 minutes for the reference dataset; demonstrate measured recovery point no older than 5 minutes at the scheduled disaster drill; verify restored inventory invariants and report any lost post-recovery-point writes.

#### RNF-SCA-01 — Scalability

Meet the nominal workload within the reference system budget.

**Acceptance criteria:**

- Sustain 200 offered requests/s for the full measured interval without dropped load; p95 <= 200 ms, p99 <= 500 ms for successful API operations (report by operation); unexpected request failures < 0.1%.
- Record resource saturation and achieved throughput.

#### RNF-SCA-02 — Scalability

Characterize overload, sustained load and horizontal API scaling.

**Acceptance criteria:**

- Complete the 2x ramp, 10x spike and 60-minute soak; bounded queues/connections, no crashes or invariant violation, explicit overload responses, return to nominal SLO within 60 s after traffic subsides.
- At nominal soak, maintain RNF-SCA-01 and show no sustained unbounded memory growth (final 10-minute median RSS <= 120% of first stable 10-minute median).
- If safe stop triggers, report failed criterion.
- Compare one vs. two API instances on identical total budget; explain measured benefit/limit rather than requiring linear speedup.

#### RNF-MAI-01 — Maintainability

Automate quality gates and isolate business rules from transport/persistence concerns.

**Acceptance criteria:**

- CI passes lint, type checks, dependency/secret scans and automated tests; >= 85% measured branch coverage of domain/application code and tests for every inventory invariant, transition and authorization boundary.

#### RNF-MAI-02 — Maintainability

Demonstrate reproducibility and a bounded change.

**Acceptance criteria:**

- From a clean checkout, another engineer can start the service, migrate/seed data and run tests using documented commands.
- Change hold-duration policy via its intended extension/configuration point without unrelated module edits, and pass regression tests.
- Execute one compatible schema migration against seeded data and verify invariants.

#### RNF-OBS-01 — Observability

Provide correlated structured logs, metrics and request traces without secret exposure.

**Acceptance criteria:**

- Dashboard reports latency percentiles, traffic, unexpected errors, saturation, conflicts, failed/overdue expiry and backlog; representative successful and failing requests trace from API to persistence and correlate with logs.
- Telemetry excludes credentials.

#### RNF-OBS-02 — Observability

Detect and diagnose injected faults.

**Acceptance criteria:**

- During a controlled persistence outage and expiry backlog drill, actionable alerts identify the affected subsystem within 60 s of their configured breach; use telemetry and a runbook to locate the cause and verify recovery within 5 minutes of alert (restoration test timing separately reported).

No annual availability guarantee is claimed. All latency, failure, recovery and resource results refer to the documented test environment and scenario. RPO for destructive data loss is distinct from zero loss of acknowledged writes during ordinary process restart.

## 6. Success criteria

1. RF-01–RF-08 and every mandatory RNF pass with reproducible evidence tied to a specific version; no overselling, unauthorized access, duplicate effects or unresolved critical/exploitable high-severity security defects.
2. A02 documents design trade-offs, specifically the concurrency strategy, expiry semantics, idempotency and capacity limits. A05 records real outcomes (including failed runs and remediation), not hypothetical results.
3. A06 documents practical evidence and independent explanations for the eight focus capabilities; portfolio learning outcomes updated only when supported by project evidence. The repository meets the framework's Project Definition of Done and all quality gates, including an AWS migration plan in A06 linked from A07.
4. Limitations are explicit: simulated online retail, single inventory location, no payment/checkout and no claims of production SLA or universal scalability.

**Definition gate:** Definition Ready — scope and targets approved by instruction to proceed; subsequent local-first, handoff and editorial revisions preserve all 20 approved functional/non-functional requirements.
