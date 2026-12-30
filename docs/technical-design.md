# Inventory & Reservation API — Technical Design (A02)

Framework: 1.7.0 | Project: 01 | Version: 0.4.10 | Status: Approved design — B02 handoff

Specification: [A01](project-specification.md) v0.4.4 (editorial revision of approved scope and targets). A01 and A02 retain their owner-approved requirements and design. Read the [project handoff](../AGENTS.md) and common framework before proceeding.

## 1. Architecture

The application is a layered monolith within a single inventory and reservation business context, backed by one PostgreSQL primary. A background expiry process uses the same codebase and container image. API instances are stateless with respect to business state.

The code boundaries follow hexagonal principles. This scope requires no additional business modules, broker, Redis, Kubernetes or microservices.

```mermaid
flowchart LR
  U["Buyer / inventory operator"]
  subgraph LAB["Isolated deployment — trust boundary"]
    P["Reverse proxy / TLS / admission"]
    A["FastAPI instances (1 or 2)"]
    W["Expiry process"]
    D[("PostgreSQL primary")]
    B["Backup job"]
    S[("Separate backup volume")]
    T["OTel Collector"]
    O["Prometheus / Loki / Tempo / Grafana"]
    P --> A
    A -->|SQL transactions| D
    W -->|SQL transactions| D
    B -->|consistent snapshot| D
    B --> S
    A -->|OTLP| T
    W -->|OTLP| T
    T --> O
  end
  U -->|HTTPS + bearer token| P
```

| Component | Responsibility |
|---|---|
| Proxy (Nginx) | TLS termination, request limits, bounded admission, routing to replicas. No automatic unsafe POST retries. |
| API | Authentication, input validation, OpenAPI, role/owner checks and transactional use cases. |
| Expiry process | Poll due reservations; execute guarded terminal transitions; prune expired idempotency records in small batches. |
| PostgreSQL | Source of truth for inventory, reservations, identities and durable command results. |
| Backup job | Consistent encrypted/restricted snapshots and restore verification. |
| Telemetry stack | Logs, traces, metrics, dashboards and alerts, outside the reference application budget. |

Code boundaries:

```text
src/inventory/
  domain/           # inventory invariants, reservation state policy
  application/      # use cases, authorization, repository/UoW ports
  infrastructure/   # SQLAlchemy repositories, database, settings, auth, OTel
  interfaces/http/  # FastAPI routers, validation, dependency wiring
  interfaces/worker/ # polling loop, shutdown, retry
  bootstrap.py      # composition root
```

Dependencies point from adapters toward the application and domain. The domain has no ORM or HTTP dependency.

Each command has a transaction-scoped unit of work that owns one AsyncSession. Never share sessions across concurrent tasks. Application use cases orchestrate locks and effects through repository ports.

SQL integration tests exercise actual persistence behavior rather than mocking concurrency.

## 2. Technology choices

| Choice | Rationale / trade-off |
|---|---|
| Python, FastAPI, Pydantic, Uvicorn | Async I/O for busy database-bound service, explicit validation and generated OpenAPI; no assumption that async increases database throughput. |
| PostgreSQL, SQLAlchemy 2 async, asyncpg, Alembic | Durable transactions, row locks, constraints and query-plan analysis; adds connection-pool and migration management. |
| READ COMMITTED + per-SKU row locking | Simpler explicit serialization of competing mutations than optimistic retries or distributed locks; hot SKU throughput is bounded. [ADR-001](adr/001-inventory-concurrency.md). |
| PostgreSQL-backed idempotency | Business changes and response receipt share a transaction. No cache/DB dual write. [ADR-002](adr/002-atomic-idempotency.md). |
| Deadline polling | Database remains scheduling authority; no broker or per-reservation timers. [ADR-003](adr/003-durable-expiry.md). |
| Docker Compose, Nginx, Makefile, GitHub Actions | Reproducible local operation and CI; avoid cloud cost and orchestration overhead. |
| Pytest, Testcontainers, k6, Ruff, mypy, coverage.py, Trivy, Gitleaks | Repeatable correctness, workload and quality/security evidence; pin tested dependencies and image versions at implementation. |
| OpenTelemetry, Prometheus, Loki, Tempo, Grafana | Consistent signals reusable in later projects; internal-only endpoints. |

A stale availability value cannot authorize reservations, so the design excludes a correctness-critical inventory cache.

First establish index and query baselines. Compare a deliberately stale read cache in an isolated experiment and document why it is rejected for authoritative RF-02 reads (C15). Optimize with EXPLAIN (ANALYZE, BUFFERS) on synthetic data and measure before/after.

## 3. Data and interfaces

### Logical model

```mermaid
erDiagram
  PRINCIPAL ||--o{ RESERVATION : owns
  PRINCIPAL ||--o{ IDEMPOTENCY_RECORD : issues
  INVENTORY ||--o{ RESERVATION : holds
  PRINCIPAL {
    uuid id PK
    string role
    bytes token_digest UK
    bool active
  }
  INVENTORY {
    string sku PK
    bigint total_received
    bigint available
    bigint held
    bigint confirmed
  }
  RESERVATION {
    uuid id PK
    string sku FK
    uuid buyer_id FK
    bigint quantity
    string status
    timestamptz created_at
    timestamptz expires_at
    timestamptz finalized_at
  }
  IDEMPOTENCY_RECORD {
    uuid principal_id FK
    string operation
    string key
    bytes request_digest
    int response_status
    jsonb response_body
    map response_headers
    timestamptz retained_from
  }
```

- Inventory counters are bounded signed BIGINTs with nonnegative CHECKs and equality `total_received = available + held + confirmed` (use numeric arithmetic or a bounded total to avoid overflow). SKU canonical form: uppercase ASCII letters/digits/hyphen, 1–64 characters. Immutable keys and no delete/return API.
- Reservation quantity > 0, timestamps in UTC, status constrained to PENDING/CONFIRMED/CANCELLED/EXPIRED, finalized_at null only for PENDING, expiry > creation. SKU and buyer immutable. Foreign keys disallow deleting referenced data. State-transition guards plus locks prohibit terminal-to-terminal changes. Confirmed and held counters must reconcile with sums of CONFIRMED and PENDING reservations respectively, including expired-but-not-yet-released holds. Cross-table invariants are verified in one consistent snapshot; not claimed as expressible by a row CHECK.
- Idempotency unique primary key (principal_id, operation, key); response headers required for replay (e.g. Location) also retained. No committed incomplete receipt. Keep records at least 24h from commit using a conservative 25h TTL from DB finalization with transaction duration bounded well below 1h; daily size and cleanup budget measured. Retain reservation history for this project's datasets; no silent pruning. Secrets are never stored in receipts.
- Indexes: reservation (sku, status), (buyer_id, id), partial (expires_at, id) WHERE status=PENDING; idempotency (retained_from), unique token digest. Add indexes only on measured need. Alembic forward migration per release; seeded data represents consistent ledger totals. Use separate migration credentials, never auto-migrate from every replica.

### HTTP interface (contract outline)

Prefix `/v1`. The versioned Pydantic/OpenAPI contract is authoritative for implementation details once implemented; it must conform to A01, A02 and accepted ADRs. Buyer-specific owner predicates apply to query and mutation; absent and foreign reservations both return 404 to avoid existence disclosure.

| Method and path | Caller | Success | RF |
|---|---|---|---|
| POST /inventory | Operator | 201, SKU and initial counters | RF-01 |
| POST /inventory/{sku}/restocks | Operator | 200, updated inventory snapshot | RF-01 |
| GET /inventory/{sku} | Authenticated | 200, committed counters | RF-02 |
| POST /reservations | Buyer | 201, reservation + Location | RF-03 |
| GET /reservations/{id} | Owner | 200, reservation snapshot | RF-07 |
| POST /reservations/{id}/confirm | Owner | 200, committed terminal state | RF-04 |
| POST /reservations/{id}/cancel | Owner | 200, committed terminal state | RF-05 |

All POSTs require `Idempotency-Key` (1–128 ASCII chars). JSON bodies have strict integer quantities (SKU creation 0..1e9, restock/reserve 1..1e9), reject unknown fields, cap body at 16 KiB and inventory total at 1e15.

GET returns the stored PENDING state even when its deadline has passed until the release commits; include expires_at so callers can distinguish an overdue hold. Reservation creation assigns server TTL (default 300 s; configurable 1–3,600 s).

Errors use consistent structured fields (code, message, request_id), without SQL details: 400 missing/malformed key, 401 absent/invalid token, 403 role denied, 404 missing/not-owned, 409 insufficient stock, duplicate SKU, invalid transition or key/payload mismatch, 422 invalid body, 429 principal throttle, 503 transient/admission/DB failure.

Retry-After for overload; replays preserve business status/body/Location; correlation headers reflect the current request.

Auth is checked before replay. Auth/validation/throttling/transient errors do not create receipts.

## 4. Critical flows and concurrency

### Reserve stock

```mermaid
sequenceDiagram
  participant C as Buyer
  participant A as API
  participant D as PostgreSQL
  C->>A: POST reservation + key
  A->>A: Authenticate, authorize, validate
  A->>D: BEGIN, claim receipt key
  alt Equivalent committed receipt exists
    D-->>A: Stored status/body
    A->>D: End transaction
    A-->>C: Original outcome
  else New key
    A->>D: Lock SKU row FOR UPDATE
    A->>D: Check stock, insert hold and update counters if sufficient
    A->>D: Store success or business conflict receipt
    A->>D: COMMIT
    D-->>A: Commit acknowledged
    A-->>C: 201 or 409
  end
```

Use READ COMMITTED, a short transaction and an explicit row lock per SKU.

The lock order for HTTP mutations is idempotency receipt → inventory row → reservation row (when applicable).

- **Confirmation and cancellation:** read the immutable SKU and owner without a lock, then lock the SKU and reservation and recheck the owner and status.
- **Expiry:** lock the SKU before the reservation. Never lock a reservation before its SKU.
- **Restocking:** lock the SKU.
- **SKU creation:** use unique key insertion. For row creation, use INSERT ON CONFLICT DO NOTHING and handle the business conflict in the same transaction.

Guard counters at both database and application layers. Do not make external requests while holding locks.

### Confirm, cancel and expire

```mermaid
stateDiagram-v2
    [*] --> PENDING: reservation committed
    PENDING --> CONFIRMED: eligible confirm
    PENDING --> CANCELLED: eligible cancel
    PENDING --> EXPIRED: deadline reached + release committed
    CONFIRMED --> [*]
    CANCELLED --> [*]
    EXPIRED --> [*]
```

The terminal transitions are exclusive. Eligibility and effects are described below; an overdue PENDING row is still physically held until expiry processing commits. Exact decision-time versus commit-time interpretation remains a recorded owner clarification before B06.

After acquiring both locks, obtain one authoritative database wall-clock timestamp with clock_timestamp(), not transaction-start now().

- If the reservation is PENDING and the timestamp is strictly before expires_at, confirmation moves held units into confirmed units, while cancellation moves held units into available units. Write finalized_at using that decision time.
- At or after expiry, reject confirmation and cancellation with a stored conflict. Only expiry processing releases stock.
- Terminal rows never mutate again.

The guarded transition is the decision/linearization point if the transaction commits; a failed commit means the transition never happened. A transition decided before expiry may commit just afterwards, whereas an operation queued before expiry but deciding afterwards cannot confirm. This interpretation must be verified against A01.

The expiry process discovers due reservations in small ordered batches (for example, 100 candidates) without acquiring reservation locks. It then processes each candidate in one short transaction, following the same lock order and rechecking eligibility.

- Use bounded concurrency across SKUs (initially 4). Never mark expiry complete outside the transaction.
- Sleep for up to 250 ms when no work is due; keep draining while a backlog exists.
- Use a bounded retry delay for transient errors and record failures.

Multiple processes may select the same candidate. The second observes the terminal state and performs no additional work. Start with one expiry process; horizontal API growth does not require changing it.

### Retry and failure semantics

Claim the receipt with INSERT ON CONFLICT DO NOTHING under a unique key. If another transaction commits, read its stored receipt in a subsequent statement. Compare the canonical digest (method/operation, canonical path parameters and validated body), then return the original outcome or 409 on mismatch.

The claim and receipt finalization share the inventory transaction; a rollback removes the claim. Store committed business conflicts as well as successful results. After restocking, a new attempt at a previously insufficient-stock command uses a new key.

If the commit outcome is ambiguous or the network fails, return a transient failure when possible. Never assert success. Retry the same key in a fresh transaction and session.

No separate Redis lock or response cache is needed. Cleanup removes only eligible old receipts in bounded batches, preserving the 24h guarantee.

## 5. Production design

### Security (RNF-SEC-01/02)

Assets: stock integrity, reservation ownership, stored credentials/digests, backups and availability. Public/client boundary terminates at proxy; DB/admin/telemetry ports stay on private networks.

Seed pre-provisioned opaque random 256-bit tokens through a local secure provisioning command, store only SHA-256 digests and role/active flags in PostgreSQL; keep plaintext in ignored restricted fixture/secret files, never logs/env examples.

This is a lab auth choice, not customer identity lifecycle or OAuth. Revoke by disabling a principal or rotating token.

Parameterized SQL, strict schemas, request bounds and limited runtime DB privileges.

Separate roles for app, worker (no principal writes), backup and migration. CI scans code/dependencies/images; fix critical/exploitable high issues before closure.

| Threat | Control / validation |
|---|---|
| Cross-owner access or privilege escalation | Server-derived principal, role gates and owner predicates; cross-owner/role negative tests. |
| Replay and altered requests | Scoped transactional receipts; equivalent/mismatch/restart tests. |
| Injection, overflow and oversized payload | Parameterized SQL, bounds, strict schema and proxy size cap; invalid/fuzz cases. |
| Credential/backup/telemetry leak | TLS for non-loopback access, local secret files, restricted backup storage, redaction and leak scans. |
| Resource exhaustion | Proxy connection cap, bounded in-flight requests/DB pool, per-principal token bucket and rate limit; abuse and burst tests. |

### Reliability and scalability (RNF-REL-01–04; RNF-SCA-01/02)

Initial application budget including gateway/backup tooling: PostgreSQL 2 vCPU/4 GiB, API aggregate 1.25 vCPU/2.5 GiB, expiry 0.5 vCPU/1 GiB, proxy/backup aggregate 0.25 vCPU/0.5 GiB.

Total 4 vCPU/8 GiB; enforce and measure; telemetry/load generation separately measured.

Compare one vs two API replicas by dividing API CPU/RAM and aggregate pool/concurrency limits, keeping other budgets unchanged.

| Control | Initial configuration (tune with evidence) |
|---|---|
| Connections | PostgreSQL max_connections 80; API aggregate pool 24 (no overflow), expiry 8, backup/admin reserve. |
| Admission | API aggregate 128 in-flight; proxy max 512 concurrent upstream-facing requests, bounded pending connections; reject excess 503 rather than accumulating. Fairness: per-principal token bucket 20/s, burst 40 per instance, bounded key map; aggregate not globally exact (document as local protection). |
| Time budgets | Pool acquire 250 ms; lock timeout 500 ms, statement timeout 1 s, transaction deadline 2 s, end-to-end server deadline 3 s, proxy timeout 4 s. Roll back on cancellable failures; resolve unknown commit with same key. |
| Retries | No automatic proxy POST retry. Client retry only transient 429/503/network errors with same key, jittered capped backoff and absolute deadline; no retry on committed 409. Expiry retries use fresh transactions. |
| Scaling | Start with one API and expiry process; load-balance two API replicas for comparison. Hot SKU row serializes writes regardless of replica count; quantify lock wait and throughput knee. |
| Persistence | fsync and synchronous_commit on, durable PostgreSQL volume, no unlogged business tables. Single primary is a known availability bottleneck; no automatic failover claim. |

The contention harness launches 10,000 logical operations at a barrier, with bounded network admission and retry rather than 10,000 DB sessions.

Spread across the 1,000 seeded buyers (10 per buyer); configurable jitter 100 ms to 2 s and 120 s overall deadline.

Record logical operations and physical attempts separately; success means 100 committed holds and 9,900 terminal insufficient-stock conflicts exactly. Normal overload rejection is not a successful outcome of the contention test unless the logical operation resolves within the target.

Enforce a 1,000-overdue expiry drill and run mixed create/terminal races; use actual DB time and barriers rather than sleeps for critical boundary assertions.

### Maintainability and observability (RNF-MAI-01/02; RNF-OBS-01/02)

#### Tests and continuous integration

Cover domain state and quantity rules, real PostgreSQL fixtures and transaction races, HTTP contracts and authorization, migrations, replay and restore. Use k6 scenarios and a dedicated async contention harness.

Use bounded seeded data, deterministic barriers and the commit SHA and configuration for evidence.

CI runs Ruff, mypy, pytest coverage (>=85% branch coverage of domain/application code), security scans, build, smoke and migration checks. Release and deploy locally only after checks pass. Pin dependency and image versions.

#### Telemetry

Structured JSON logs include timestamp, severity, service/version, bounded route or operation, status/error code, request_id, trace_id and duration. Exclude tokens, request bodies and raw keys.

Record metrics as follows:

| Metric type | Signals |
|---|---|
| Histograms | Latency, pool wait, lock wait and expiry lag |
| Counters | Outcomes, conflicts, replays, expiry and failures |
| Gauges | In-flight requests, connections, backlog, oldest overdue age and worker heartbeat |
| Resource metrics | Node/container CPU, RSS, disk and DB saturation |

Use only route/status labels, not IDs. Use finalized_at minus expires_at as a decision-time diagnostic; validate RNF-REL-03 against committed release visibility, not the pre-commit timestamp alone.

Instrument API→SQL spans through OpenTelemetry, propagate trace context and add expiry transaction spans. Disable sensitive SQL parameter capture. The collector routes to Prometheus-compatible metrics, Loki logs and Tempo traces; Grafana provides dashboards and alerts.

Validate sampled successful and failed traces with 100% tracing in dedicated diagnostic drills. Measure bounded sampling and export queues under load. Telemetry outage must not block committed transactions.

#### Dashboards and alerts

Scrape and evaluate every 10 seconds. Alert when:

- DB readiness or probe fails for 20 seconds.
- Overdue age exceeds 5 seconds for 20 seconds, including worker heartbeat loss exceeding 10 seconds.

Verify delivery within A01's 60 seconds of the configured breach. Dashboards show latency, rate, errors, saturation, conflicts and expiry backlog. Alert labels include subsystem, runbook and environment, not secrets.

## 6. Infrastructure and operations

Docker Compose defines gateway, API, expiry, PostgreSQL and periodic backup job; separate monitoring profile.

Expose HTTPS to non-loopback clients; local test CA trusted by harness, no disabling verification. HTTP only on loopback if explicitly configured. Run services non-root where supported, restrict writable volumes and secrets, private DB network.

One-shot migration/seed under dedicated role before API readiness. Health endpoints: /livez process-only; /readyz bounded DB probe and expected schema; metrics/admin internal only.

Graceful stop: stop admission, finish or roll back bounded transactions, close pool and drain telemetry.

Rollouts use backward-compatible schema changes first and verified image rollback; never blindly downgrade a destructive migration.

Backup: scheduled consistent logical dumps every 2 min, timestamp at snapshot acquisition (or conservative start time), checksummed, atomically promote only complete dumps, retain recent copies on separate restricted storage outside DB volume, record completion/duration and alert on stale last-good recovery point.

A backup must complete within the cadence or the design fails its target; measure impact during nominal load.

Restore into isolated fresh PostgreSQL with roles/migrations checked; verify backup checksum, restore data, reconcile counts and run smoke tests within 5 min; compare snapshot/incident timestamps for <=5 min RPO.

No PITR or multi-region claims. Physical data loss may lose acknowledged writes after snapshot; distinct from restart durability.

**Runbook — DB outage**

- Observe readiness, errors and pool wait
- Identify DB/connection failure, stop unnecessary load, restore DB and verify migration/health, retry ambiguous commands with same keys, reconcile stock, confirm SLO.

**Expiry backlog**

- Inspect heartbeat, oldest overdue and lock waits
- Restore worker/dependency, drain bounded batches, verify no late confirms and reconciliation.

**Data loss**

- Isolate writes
- Restore verified snapshot separately
- Validate schema/invariants, report RPO/RTO and lost writes before switching traffic.

**Overload**

- Inspect rate/latency/saturation, reduce offered load, check hot SKU lock and pool pressure
- Increase API replicas only within agreed budget and retest.

### Local-first policy and initial AWS mapping

The reference deployment and every load/fault/recovery test remain local. No real AWS endpoints or credentials in local/CI profiles; fail closed if configured for cloud use. Do not provision any AWS resource.

The mapping below is a proposed **future target**, not deployed infrastructure or validated service parity.

Finalize the actual migration sequence, data transfer, security, validation, budget, rollback and cleanup in A06 after local validation.

| Local component | Candidate AWS target | Principal migration consideration |
|---|---|---|
| Docker Compose, API and expiry containers | Amazon ECS on Fargate; images in Amazon ECR | Preserve image, commands and domain behavior; task sizing, execution/task roles, service networking, health and worker lifecycle. |
| Nginx | Application Load Balancer + AWS Certificate Manager | TLS, routing, timeouts and health; retain Nginx or app-level admission controls until equivalent controls are validated. |
| PostgreSQL | Amazon RDS for PostgreSQL | Version/extensions, TLS, connection budget, private subnets/security groups, migrations and restore checks; single-primary limits persist. |
| Local backup schedule + separate volume | RDS automated backups/snapshots; Amazon S3 for logical exports if needed | Verify recovery-point/restore timing and retention; use least privilege/encryption; avoid assuming local RPO/RTO transfers. |
| Restricted local secrets and Docker network | AWS Secrets Manager, IAM, VPC and security groups | Keep app-level buyer/operator access rules; validate actual IAM and network boundaries separately. |
| OTel, Prometheus, Loki, Tempo, Grafana | OTel collector on ECS; Amazon CloudWatch Logs/metrics/alarms and AWS X-Ray; managed Prometheus/Grafana if justified | Map signals and dashboards, check trace propagation, retention, cardinality, alert delivery and ingestion cost. |
| Compose / CI pipeline | Terraform for AWS infrastructure; GitHub Actions with approved AWS identity federation | Keep Compose as default test deployment; separate AWS state, region and deployment workflow; require manual approval. |

Explicitly review cost drivers (Fargate/ECR/RDS, ALB, networking, storage/backups, secrets, telemetry), limits and eligibility before any real deployment. No assumption of free tier or zero charge. Only separately approved minimal cloud smoke/compatibility checks; heavy performance and resilience tests remain local.

## 7. Risks and decisions

| Risk | Mitigation / accepted trade-off | Reference |
|---|---|---|
| One hot SKU serializes writes | Short transactions, bounded retry, query profiling; no linear scaling promise. | ADR-001 / RNF-REL-01 |
| Receipt growth under 24h retention | Bounded cleanup, measure disk/index cost; no early eviction. | ADR-002 / RNF-REL-02 |
| Expiry lag or clustered duplicate work | Indexed oldest-first polling, guarded transitions, lag alert, drain test. | ADR-003 / RNF-REL-03 |
| Single DB and snapshot cadence | Fail closed, restore drill, document limits; if RPO/RTO misses, revisit physical/WAL backup. | RNF-REL-04 |
| Clock skew or discontinuity | DB UTC authoritative; monitor clock synchronization; tests at boundary, avoid uncontrolled wall-clock shifts. Lab assumes synchronized DB host. | RF-04–06 |
| Per-instance throttling not global | Bound aggregate concurrency; document scaling effects; no Redis solely for quotas. | RNF-SEC-02 |
| Reference budget targets unproven | Profile with load generator separated; fix bottlenecks or seek explicit target revision; never relax correctness. | RNF-SCA-01/02 |

### Artifact selection (framework v1.7.0)

The table applies the common triggers to the **already approved scope**. Selection means required/planned, not implemented. A01/A02/three ADRs exist; the design selection does not assert implementation or validation status. See A07/A03 in the implementation repository for current evidence.

| Artifact / trigger | Status | Rationale / requirements | Location or planned task |
|---|---|---|---|
| A01, A02, A03, A05, A06, A07 | Selected | Common artifacts; 20 requirements, five attributes and closure plan | A01/A02 exist; A03/A05 seeded here, detailed tasks in `backlog/BNN-title.md` and validation plan in A05 before applicable execution; maintain A07 during implementation; B12 completes A05/A06/A07 with actual evidence |
| Container overview; context/component/deployment detail | Selected (embedded) | Single modular service + worker, proxy/DB/telemetry/backup; boundaries and topology | A02 §§1, 6; external actor and module responsibilities included, no separate diagrams needed |
| HTTP interface / OpenAPI | Selected | RF-01–05, RF-07/08; auth and error contracts | A02 §3; generated OpenAPI and contract checks B03/B05/B06 |
| Asynchronous event/message or external tool contract | Not Applicable | Internal DB polling has no broker/pub-sub or external tool API; RF-06 is worker state, not published events | A02 §§1, 4; no broker or AsyncAPI |
| Relational data model, migrations, backup/restore | Selected | RF-01–08, RNF-REL-01/04, RNF-MAI-02 | ER diagram §3; Migration/seed foundation B01, domain schema/fixtures B02, compatible migration B12; backup B10 |
| Reservation state and critical transaction flows | Selected | RF-03–06/08, RNF-REL-01/02/03; guard, lock, receipt and failure semantics | A02 §4 (state and reserve sequence, other flows in prose); B04/B06/B07 |
| ADRs for material decisions | Selected | Lock ordering/concurrency, atomic receipts and durable expiry | Three existing accepted ADRs; no new architectural decision |
| Threat model/trust boundaries | Selected (embedded) | RNF-SEC-01/02; private DB, TLS, owner and role checks | A02 §§1, 5; security tests B03/B08; no separate threat report |
| Local deployment/config, CI, limits and rollback | Selected | RNF-MAI-01/02, RNF-SCA-01/02, RNF-SEC-02 | A02 §§5–6; Compose/Nginx, CI/Makefile B01/B08, release/migration checks B12; separate AWS provisioning/IaC execution N/A, closure migration plan remains mandatory |
| Operational runbooks | Selected (embedded) | RNF-REL-02/03/04, RNF-OBS-02; DB outage, expiry backlog, data loss, overload | A02 §6; B09/B10/B11 update and validate |
| LLM/ML/RAG artifacts and agent/tool contracts | Not Applicable | A01 excludes AI; no model, prompt, retrieval or agent execution in scope | No AI evaluation dataset or tool contracts |
| Automated tests, production load/fault tests and security scans | Selected | All RF/RNF, real PostgreSQL; test cases/coverage and safe stop conditions | B01 CI/scans, B02–B11 tests; k6/async harness B11, evidence consolidated B12 |
| Instrumentation, dashboards/alerts and validation evidence | Selected | RNF-OBS-01/02 and all quality requirements | B09; A05 scenario mapping below; raw evidence, no fabricated measurements |

The only open behavior clarification is the pre-deadline decision vs post-deadline commit rule (§9); obtain owner confirmation before B06.

## 8. Initial implementation backlog and validation plan

This section seeds A03 during design.

Prepare detailed versioned Markdown task files under `backlog/BNN-descriptive-task-name.md` as each task is ready for handoff. Preserve the seed IDs as stable cross-references.

Each A03 task file is authoritative for task status, acceptance details and evidence within approved A01/A02. Follow the project handoff for ownership, execution authorization and implementation independence.

Record requirement/task/validation references in A03 and A05 with actual implementation paths, behavioral test names and evidence.

| Item | Priority | Deliverable / acceptance | Requirements |
|---|---|---|---|
| B01 | High | Repository, typed modules, Compose, migrations, seeds, CI smoke passing | RNF-MAI-01/02 |
| B02 | High | Domain policy, constraints, schema and reconciliation tests | RF-01–06, RNF-REL-01 |
| B03 | High | Tokens/roles/owner policy, error contract, negative tests | RF-07, RNF-SEC-01/02 |
| B04 | High | Atomic receipt claim/replay and restart/lost-response tests | RF-08, RNF-REL-02 |
| B05 | High | Create/restock/query SKU API; valid and conflict tests | RF-01/02 |
| B06 | High | Reservation create/query/confirm/cancel, locked transitions and race tests | RF-03–05/07, RNF-REL-01 |
| B07 | High | Expiry loop, cleanup, lag and interruption tests | RF-06/08, RNF-REL-03 |
| B08 | High | Proxy limits, deadline/pool/shutdown and overload controls | RNF-SEC-02, RNF-SCA-02, RNF-REL-02 |
| B09 | High | Traces, metrics, alerts, dashboard and runbooks | RNF-OBS-01/02 |
| B10 | High | Scheduled backups and isolated restore script/drill | RNF-REL-04 |
| B11 | High | Reproducible k6/async harness, query/caching and replica experiments | RNF-SCA-01/02, RNF-REL-01, C15 |
| B12 | High | Complete regression, compatible schema migration and change exercise; finalize A05, A06 including AWS migration plan, and living README | all RF/RNF |

B01–B04 establish foundations (B01 establishes migration/seed tooling; B02 defines and tests the domain schema and constraints); B05–B07 deliver vertical slices; B08–B10 may evolve alongside them; B11–B12 integrate and verify. Each task must satisfy the framework Task DoD.

| Item | Prerequisites | Competency references |
|---|---|---|
| B01 | Design approval, explicit assignee and task acceptance criteria | C01, C05, C06, C19, C21 |
| B02 | B01 | C03, C04, C05, C18 |
| B03 | B01, B02 | C02, C14 |
| B04 | B02, B03 | C03, C04, C18 |
| B05 | B02, B03, B04 | C01, C02, C03, C18 |
| B06 | B05 | C01, C02, C03, C04, C05, C18 |
| B07 | B06 | C04, C09, C18 |
| B08 | B01; integrate with B05–B07 | C08, C09, C14 |
| B09 | B01; integrate with B05–B08 | C26, C08, C09 |
| B10 | B02; verify after B07 | C03, C09 |
| B11 | B05–B10 | C04, C08, C15, C18, C26 |
| B12 | B01–B11; actual evidence available | all project focus IDs |

For each task, use the referenced A01 criteria and scenario table below to define acceptance, and approved design/ADRs as constraints. B01 is not authorization to implement all later tasks. B12 closes only after the owner reviews evidence and the required gates; publication follows Gate 05 approval.

Initial A05 scenario mapping (all Not Executed; expected values authoritative in A01):

| Validation | Scenario | Requirement | Design | Producing tasks |
|---|---|---|---|---|
| VAL-FUN-01 | HTTP happy paths, invalid inputs, state/ownership and expiry behavior | RF-01–07 | §§3–5 | B02, B03, B05, B06, B07 |
| VAL-FUN-02 | Every POST replay, mismatch, 24h retention | RF-08 | §§3–4 / ADR-002 | B04, B05, B06, B07 |
| VAL-SEC-01 | Negative authentication/role/owner matrix | RNF-SEC-01 | §§3, 5 | B03, B05, B06 |
| VAL-SEC-02 | Injection, input limits, scans, abusive client, TLS and redaction | RNF-SEC-02 | §§3, 5–6 | B01, B03, B08, B09 |
| VAL-REL-01 | Three 10k bursts; confirm/cancel/expiry races, reconcile snapshots | RNF-REL-01 | §§3–5 / ADR-001, ADR-003 | B02, B06, B07, B11 |
| VAL-REL-02 | Duplicate key, kill process pre/post commit, DB outage and recovery | RNF-REL-02 | §§4–6 / ADR-002 | B04, B08 |
| VAL-REL-03 | Nominal expiry timing; interruption and 1k overdue drain | RNF-REL-03 | §§4–5 / ADR-003 | B07, B11 |
| VAL-REL-04 | Scripted destructive-loss snapshot restore and timing | RNF-REL-04 | §6 | B10 |
| VAL-SCA-01 | A01 nominal load; per-route percentiles and dropped load | RNF-SCA-01 | §§2, 5 | B08, B09, B11 |
| VAL-SCA-02 | Ramp, spike, soak, equal-budget replica comparison | RNF-SCA-02 | §§5–6 | B08, B09, B11 |
| VAL-MAI-01 | CI checks, coverage and invariant test review | RNF-MAI-01 | §§1, 3, 5 | B01, B02, B06, B12 |
| VAL-MAI-02 | Clean checkout, duration change and compatible migration | RNF-MAI-02 | §§3, 5–6 | B01, B02, B12 |
| VAL-OBS-01 | Dashboard, trace/log correlation; redaction smoke | RNF-OBS-01 | §5 | B09 |
| VAL-OBS-02 | DB outage and expiry backlog alert/diagnosis drills | RNF-OBS-02 | §§5–6 | B09 |

Before execution, record the planned version, environment, commands, load and safe-stop thresholds in A05; after execution, record actual conditions, observations and raw result references. Abort on data corruption, host safety limit or runaway disk/queue growth. No live public targets or AWS calls. Report cloud-specific checks as unvalidated unless separately approved and executed.

### Documentary cross-artifact review (v0.4.2)

- Basis: A01/A02 v0.4.2; ADR-001/002/003 Accepted and unchanged; A03 seed B01–B12 and A05 seed VAL-FUN-01–VAL-OBS-02. Prior owner approvals cover A01 scope and design; this is process alignment, not new approval of results.
- Forward review: 8/8 RF and 12/12 RNF have design, producing task and planned validation links in the table above; all five attributes and eight focus competencies are mapped. Use the complete acceptance conditions in A01 for each linked scenario (including every numeric threshold/zero-violation condition), not the short labels in the table. At the design-review snapshot, no validation scenarios had been executed; see current A03/A07 for subsequent task evidence.
- Reverse review: all 12 seed items have approved requirement, risk, focus or enabling-work purpose; dependencies are acyclic; all 14 planned validation IDs reference A01. Selection documented above; no orphaned required artifact identified at design level. B12 is not the only producing link for any requirement.
- Quality review outcome: Editorially aligned with the framework; no scope, target, architecture or ADR changed. One prior semantic ambiguity remains open (decision time vs commit time); block B06 until owner confirmation. Detailed A03 files were pending at the design-review snapshot. Implementation/validation cannot be marked complete from this document.

## 9. Current handoff checkpoint

The living project README is the authoritative checkpoint. This section records the handoff snapshot.

### Approved baseline

Gate 01 and Gate 02 are approved. A01 v0.4.4 remains approved. A02 v0.4.10 records the B02 handoff under framework v1.7.0. The approved 20 requirements, three accepted ADRs, technical design, targets and seed dependencies remain unchanged.

### B01 — Foundation (closed)

B01 was delivered under the Software Engineer's ownership and accountability, using Codex as the explicitly authorized implementation and validation tool. The mentor reviewed the evidence against the Task Definition of Done, and the owner ratified the favorable closure decision. This attribution does not imply direct manual execution or rewrite the execution record.

| Evidence | Reference |
|---|---|
| Merged PR #1 | `4f54122d158a9c979a137b03799f2bd4ac952d2b` |
| Reviewed main commit | `d17c5ec2cde6c5f0c8da92650bdffec68f912b72` |
| Foundation CI run | [52779702594](https://github.com/ja-barrera/inventory-reservation-api/actions/runs/52779702594) — succeeded |
| Task evidence | [Completed B01 file](https://github.com/ja-barrera/inventory-reservation-api/blob/d17c5ec2cde6c5f0c8da92650bdffec68f912b72/backlog/B01-establish-project-foundation.md) |

The mentor reviewed recorded evidence and CI status, not private detailed CI logs or an independent execution. No personal proficiency is inferred, and no full A05 validation scenario or later gate is claimed complete.

### Continuation

Use the [live repository](https://github.com/ja-barrera/inventory-reservation-api), its A07 README and A03 `backlog/` files. Merge updated documentation while preserving completed task evidence and live work.

The owner has completed the current framework review and authorized preparation of [B02 — Establish domain and persistence foundations](../backlog/B02-establish-domain-persistence.md). The task is ready for the Software Engineer to review and implement once its prerequisites are verified. Implementation and task evidence remain pending. Discuss any further framework observations after B02 closes, if requested.

Before resuming implementation, review existing implementation artifacts against the independence rule. Any necessary cleanup is performed by the Software Engineer or their explicitly authorized tool. B01 closure and prior validation evidence remain valid; repository compliance with the rule has not been verified in this release.

### Open design clarification

§4 specifies the guarded transition uses the DB timestamp sampled after locks, and only committed effects count. A pre-deadline decision may commit afterwards. This preserves A02 interpretation; A01 could be read as requiring commit before expiry. Obtain explicit owner confirmation of the decision-time interpretation before B06; if the owner requires commit-time semantics, revise A01/A02/ADR as appropriate and reapprove before implementing that transition. Do not silently choose another semantics. Other gaps or failures follow the same change-control rule.
