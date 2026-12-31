# B02 — Establish domain and persistence foundations

**Assignee:** Software Engineer / portfolio owner

**Priority:** High | **Status:** In Progress
**Evidence status:** Steps 1–3 approved and committed; step 4 local checks Passed and owner approved

## Description

Establish the inventory and reservation domain model and its relational persistence foundation. The objective is to represent valid inventory and reservation states, reject invalid state, and verify stock conservation against real PostgreSQL data.

B01 provides the repository, local database, migration and seed tooling, and CI foundation. Build on those existing facilities rather than replacing them.

This task delivers domain rules, database schema, reproducible fixtures, and tests. It does not deliver the public business endpoints or the complete transactional use cases.

## References and prerequisites

- **Approved baseline:** [Project Specification (A01)](../docs/project-specification.md) v0.4.4; [Technical Design (A02)](../docs/technical-design.md) v0.4.10, particularly §§1–4 and §§5–8; framework v1.7.0.
- **Requirements:** RF-01–RF-06 and RNF-REL-01. The task establishes the domain and persistence prerequisites for these requirements; their complete end-to-end acceptance remains with the later producing tasks and A05.
- **Focus capabilities:** C03 (relational databases and SQL), C04 (concurrency and asynchronous processing), C05 (automated testing), and C18 (consistency and idempotency).
- **Accepted decisions:** [ADR-001](../docs/adr/001-inventory-concurrency.md) governs locking and stock consistency; [ADR-002](../docs/adr/002-atomic-idempotency.md) and [ADR-003](../docs/adr/003-durable-expiry.md) constrain later receipt and expiry work. Preserve their compatibility.
- **Validation contributions:** VAL-FUN-01, VAL-REL-01, VAL-MAI-01 and VAL-MAI-02. Record the task-level contributions without marking those complete project scenarios as Passed.

B01 is closed with owner ratification ([recorded CI run](https://github.com/ja-barrera/inventory-reservation-api/actions/runs/52779702594)). Before coding, inspect the current repository, its living README and the completed B01 task. Merge the approved documentation and verify that the foundation remains usable on the current main branch.

Review existing implementation artifacts against the implementation-independence rule in framework §6. If methodological references are present, remove them without altering behavior; preserve the original B01 evidence and verify the affected checks. Record any resulting cleanup separately from the new domain work in the task evidence. The mentor has not inspected the current implementation for this rule.

## Acceptance criteria

### Domain model and rules

- [ ] Model inventory and reservations in the approved domain boundary. Keep business rules independent of HTTP and ORM dependencies. Use immutable SKU and buyer identity for a reservation, positive integer reservation quantities, and the four approved statuses: PENDING, CONFIRMED, CANCELLED and EXPIRED.
- [ ] Represent inventory counters using integer quantities. Enforce the conservation rule `total_received = available + held + confirmed`; each counter is non-negative. Initial stock can be zero; restock and reserve quantities are positive. A reservation cannot exceed available stock. Apply the approved SKU format, quantity bounds and total limits in A02 §3, including explicit rejection of out-of-range values and protection against integer overflow.
- [ ] Express the stock movements for reservation creation, confirmation, cancellation and expiration. Creation transfers available units to held; confirmation transfers held units to confirmed; cancellation and expiry release held units to available exactly once. Terminal states are final. Invalid transitions and insufficient-stock operations leave the previous domain state unchanged.
- [ ] Cover the approved deadline rule in domain policy. Reservations have server-assigned UTC timestamps and a positive hold duration (default 300 s, configurable 1–3,600 s). Test eligibility using an explicit time input, including the exact expiry boundary. A pending hold remains held until release is committed. Preserve the open clarification in A02 §9: the decision-time versus commit-time semantics require owner confirmation before B06. B02 must not settle that clarification or implement the final transaction orchestration.

### PostgreSQL persistence

- [ ] Add a forward Alembic migration using the existing B01 migration path. Establish the inventory and reservation schema defined in A02 §3, including primary keys, the required foreign keys, bounded BIGINT counters, nonnegative and conservation CHECK constraints, positive reservation quantity, constrained status, UTC-compatible timestamps, expiry after creation, and finalized_at null only for PENDING. Preserve immutable identities and prevent deletion of referenced entities. Use overflow-safe arithmetic for the conservation constraint.
- [ ] Establish the principal identity schema needed by the reservation foreign key, consistently with the approved logical model (ID, role, token digest, active flag and unique digest). Use synthetic test principals where needed. Credential provisioning, authentication, authorization and role/ownership enforcement at the API are delivered in B03; receipt persistence and atomic replay belong to B04.
- [ ] Include the approved reservation indexes on (sku, status), (buyer_id, id), and the partial (expires_at, id) index for PENDING rows. Verify migration and constraint behavior against real PostgreSQL. Reuse the dedicated migration role and one-shot migration approach; preserve application startup and readiness behavior after the schema changes.
- [ ] Extend the seed and fixture foundation with reproducible synthetic inventory and reservation data that reconciles exactly. Include pending, confirmed, cancelled, expired and overdue-but-still-pending reservations. Provide a bounded test fixture and retain compatibility with the approved reference dataset of 1,000 SKUs, 100,000 historical reservations and 1,000 test buyers. Complete secure buyer provisioning in B03 and use the full reference dataset for the applicable project validation scenarios.

### Correctness testing and reconciliation

- [ ] Write focused automated domain tests for valid and invalid quantities and SKU values, conservation, available-stock limits, each permitted stock movement, invalid and repeated terminal transitions, and expiry eligibility at the boundary. Verify that failed domain operations leave state unchanged.
- [ ] Use real PostgreSQL integration tests to demonstrate that invalid rows or references are rejected and that valid fixtures can be migrated, inserted and queried. Verify the database constraint failures, including duplicate SKU, invalid counters, invalid quantity/status/timestamps, orphan references and overflow or out-of-bound values where applicable. Separate domain/application constraints from database constraints and document where each invariant is enforced.
- [ ] Implement and test a reconciliation query or equivalent persistence verification against one consistent committed snapshot. Check the per-SKU conservation equation and equality of held and confirmed counters to sums of PENDING and CONFIRMED reservations respectively. Include overdue pending holds in the held sum; cancelled and expired reservations must not contribute to it. Demonstrate that the check detects a deliberately inconsistent fixture that satisfies row-level checks but violates a cross-table invariant. Run these checks on an isolated database and restore clean fixtures afterwards.
- [ ] Exercise bounded real-PostgreSQL transaction behavior relevant to the foundation, such as rollback of partial writes and concurrent insertion of the same SKU. Use independent sessions and deterministic coordination where concurrency matters. Verify that rejected or rolled-back writes leave no unintended committed effects. These are foundation tests, not substitutes for the guarded multi-operation races in B06/B07 or the 10,000-operation contention drill in B11.

### Quality, reproducibility and integration

- [ ] Use the approved local resource limits, real PostgreSQL, pinned existing dependencies and the B01 CI workflow. From a clean checkout, the documented migration, seed, test and quality commands work with the new schema. Relevant tests, lint, type checks, builds and applicable dependency/image/secret scans pass. Report actual domain/application branch coverage; preserve the project target of at least 85%, along with tests for every implemented inventory invariant. Full project coverage and all authorization boundaries are verified later as defined in A01.
- [ ] Keep implementation artifacts independent of the portfolio methodology. Use domain and technical naming in code, comments, tests, scripts and CI configuration. Establish traceability here using actual paths and behavioral test names.
- [ ] Apply the Task Definition of Done, update the living README with verified commands and checkpoint, and record evidence tied to the reviewed and integrated version. Keep the task status in this file. Close only after mentor review and owner acceptance.

## Evidence and closure

Record the following evidence after execution. Use durable references and actual commands, environment, results and commit SHA. Include the execution method and relevant AI assistance where applicable.

| Check | Expected evidence |
|---|---|
| Domain policy | Test names and outcomes for the domain rules, stock conservation, invalid transitions and expiry boundary. |
| Persistence | Alembic revision and executed migration commands; PostgreSQL version and actual schema/constraint test results; verified readiness and seed commands. |
| Reconciliation | Consistent snapshot results for valid and deliberately inconsistent fixtures, including overdue pending reservations. |
| Transaction behavior | Actual rollback and bounded concurrency test outcomes, isolation conditions and reconciliation after the checks. |
| Quality and integration | Local test/coverage, lint, type, build and security scan results; CI run and commit/PR references; evidence of implementation-independence review and any cleanup. |

At handoff, all checks were Not Executed. See the execution record below for
subsequent task evidence. Stop on invariant violations, security failures or
unsafe local resource consumption; correct and retest. Do not use public
targets or AWS for validation.

### Step 1 — Implementation independence

Owner authorized this step on 2026-12-31. Software Engineer is the assignee;
Codex is the authorized implementation and validation tool. Working branch:
`task/b02-domain-persistence`, based on handoff commit `101dd96`.
Review and commit approval are required before advancing to domain work.

Changes replace task IDs in `compose.yaml`, `bin/local`, `bin/scan`
and `src/inventory/seed.py` with technical names. Runtime images become
`inventory-api:0.1.0` and `inventory-db:16.16`; persistent project and
secret directory use `inventory-local`; temporary projects use
`inventory-smoke-<random>`. No schema or business behavior change.
Old volumes and credentials are not migrated or removed. Historical B01
records remain unchanged.

Planned checks: Bash syntax and Compose configuration; implementation-reference
review; `bash bin/local smoke` with real PostgreSQL; source and image scans.
Expect unchanged migration, repeated seed and health behavior, passing quality
checks, no leaked secrets and no HIGH/CRITICAL scan findings. Record actual
results before requesting review.

Actual environment: Debian 13.8, Docker 29.10.2, Compose 5.8.1,
8 CPUs and 33330446336 bytes RAM. Existing pinned dependencies unchanged.

- Passed: Bash syntax for both scripts, Compose configuration, implementation
  reference search and `git diff --check`. Historical B01 file unchanged.
- Passed: `bash bin/scan source` (exit 0). Gitleaks scanned 19 commits
  and the directory without leaks. Trivy reported zero HIGH/CRITICAL
  findings in uv.lock with the script's configured production dependency scope.
- Failed: `bash bin/scan images` (exit 1) on `inventory-api:0.1.0`.
  Trivy 0.69.3 reported CVE-2026-154739 and CVE-2026-154740, both HIGH,
  in sqlite-libs 3.54.1-r1. The report lists 3.54.1-r2 as fixed.
  The SQLite pin predates this step; exploitability has not been assessed.
  PostgreSQL image scan Not Executed because the script stopped at the API.
  No findings excluded and no dependency changes made.
- Passed: `bash bin/local smoke` (exit 0), started before the security
  failure. Both renamed images built. Ruff passed; mypy checked 9 files.
  `tests/test_database.py::test_actual_revision` passed before migration
  (1 test) and the full suite passed after migration (6 tests).
  Both seeds printed `Schema ready. No fixtures configured.`
  Readiness returned 503 before migration, 200 after migration and 503
  during DB outage; liveness returned 200 before migration and during
  outage. Foundation coverage remained 43%; no domain coverage claim.
  Temporary project `inventory-smoke-ed89c72d5c217c99` and its volume
  were removed successfully by the script.

### Step 1 — Authorized security correction and retest

On 2026-12-31 the owner authorized fixing the findings. Updated the
Dockerfile pin from sqlite-libs 3.54.1-r1 to 3.54.1-r2. The image package
list verified sqlite-libs 3.54.1-r2 and its resolved musl dependency
1.2.6-r9. Same environment and branch as the initial step.

- Passed: `bash bin/local smoke` (exit 0). Both images built, Ruff passed
  and mypy checked 9 files. One test passed before migration and six after
  migration. Migration and both seeds succeeded. Readiness 503/200/503
  and liveness 200/200 matched expectations; foundation coverage 43%.
  Temporary project `inventory-smoke-a61d1fcf28d19025` and its volume
  were removed successfully.
- Passed: `bash bin/scan source` (exit 0). Gitleaks scanned 19 commits
  and the directory without leaks. Trivy reported zero HIGH/CRITICAL
  findings in uv.lock under the configured production dependency scope.
- Passed: `bash bin/scan images` (exit 0). Both `inventory-api:0.1.0`
  and `inventory-db:16.16` reported zero HIGH/CRITICAL findings.
  No vulnerability exclusions or threshold changes. Trivy warned that
  Alpine 3.25 was absent from its EOL metadata and that some severity
  ratings came from other vendors. These results apply to this scan date.

The security blocker was resolved. The owner approved step 1 and its commit
on 2026-12-31. Committed as `2f6f895` on `task/b02-domain-persistence`.
No push performed.

### Step 2 — Valid domain state

Owner approved the proposed step on 2026-12-31. Software Engineer is the
assignee; Codex implemented and validated the changes using the existing
Python 3.12.16 virtual environment, Ruff 0.17.8, mypy 2.5.0 and locked
dependencies. Working tree based on `2f6f895`. No new dependencies.

Implemented `src/inventory/domain/models.py` and shared value validation in
`src/inventory/domain/validation.py`, exported through the domain package.
Inventory and reservation snapshots are immutable. Inventory construction
enforces bounded integer counters, conservation and canonical SKU format;
`Inventory.create` enforces the separate initial-stock quantity limit.
Reservation construction validates UUID identities, quantity, enum status,
timezone-aware timestamps, expiry after creation and finalization presence.
Aware timestamps normalize to UTC; finalization cannot precede creation.
Snapshot construction does not execute transitions or decide deadline
eligibility. Those policies remain in the next reviewed step.

Expected evidence: valid snapshots at accepted boundaries; invalid values
rejected without coercion; immutable state; no HTTP/ORM dependencies; passing
focused tests and static checks. Test coverage includes:

- `tests/domain/test_inventory.py::test_initial_stock_is_available`,
  `test_represent_accumulated_stock_up_to_total_limit`,
  `test_reject_invalid_counter` and `test_reject_unbalanced_counters`.
- `tests/domain/test_reservation.py::test_reject_invalid_quantity`,
  `test_reject_untyped_identity`, `test_reject_terminal_state_without_finalization`,
  `test_expiry_must_follow_creation` and `test_normalize_aware_timestamps_to_utc`.
- Invalid SKU values, naive/absent timestamps, integer overflow boundaries,
  booleans, floats and numeric strings; both models' immutable fields.

Actual checks:

- Initial mypy execution failed on intentionally invalid runtime values in
  negative tests. Localized casts in those tests make the runtime-validation
  intent explicit without weakening implementation types or disabling checks.
- Passed: `.venv/bin/ruff format --check src tests migrations`,
  `.venv/bin/ruff check src tests migrations` and
  `.venv/bin/mypy src tests migrations` (14 files).
- Passed: `.venv/bin/coverage run -m pytest -q`: 130 passed, including
  125 domain cases; one PostgreSQL-only readiness test skipped because this
  host run does not provide the Compose integration environment.
- `.venv/bin/coverage report --include='*/inventory/domain/*' --show-missing`
  measured 100% domain coverage, all 22 branches covered. Application
  behavior is not yet implemented; no full-project coverage claim.

Persistence and integration checks were not repeated for this pure domain
step. The owner approved step 2 and authorized its commit on 2026-12-31.
Codex reviewed the working tree and repeated formatting, lint, types and tests
before committing. No unintended review changes were found.
Committed as `8c0df50`. No push performed.

### Step 3 — Stock movements and deadline eligibility

Owner approved the approach on 2026-12-31. Software Engineer remains the
assignee; Codex implemented and validated the changes in the existing
Python 3.12.16 environment with Ruff 0.17.8 and mypy 2.5.0.
Working tree based on `8c0df50`; no dependency changes.

Added `src/inventory/domain/operations.py`, exported through the domain
package. Pure operations return new inventory state; reservation operations
return inventory and reservation together. Restocking increases total and
available within approved quantity/total limits. Reservation creation
transfers available to held and accepts explicit identities, time and
hold duration (default 300 s, integer range 1–3,600 s). It rejects insufficient
stock and timestamp overflow. Confirmation transfers held to confirmed;
cancellation and expiration return held to available.

Finalization checks matching SKUs, pending status, sufficient held quantity
and explicit UTC-compatible time not preceding creation. Confirmation and
cancellation require time strictly before expiry; expiration requires time
at or after expiry. Terminal transitions are rejected on terminal input
state. Failures leave supplied snapshots unchanged. Insufficient stock and
invalid transitions have distinct domain exception types.

These functions calculate candidate state only. They do not read a clock,
persist results, acquire locks, detect duplicate reservation IDs or make
claims about concurrent application of stale snapshots. An overdue pending
hold remains held until explicitly processed. Database orchestration must
commit returned effects together in later work. The decision-time versus
commit-time clarification remains open before B06.

Expected checks: precise stock movements, conservation, strict quantity and
hold bounds, immutable input state, terminal guards and exact deadline
eligibility. Added `tests/domain/test_operations.py`, including:

- `test_restock_rejects_total_overflow_without_changing_state` and
  `test_reserve_rejects_insufficient_stock_without_changing_state`.
- `test_confirm_and_cancel_reject_at_or_after_deadline`,
  `test_expire_rejects_before_deadline` and
  `test_expire_releases_overdue_pending_hold`.
- `test_terminal_state_prevents_repeated_or_conflicting_effects`
  covers all nine ordered pairs of terminal actions.
- `test_mixed_lifecycle_preserves_other_holds_and_confirmed_stock`
  verifies partial releases, accumulated confirmations and restocking
  across three distinct reservations.
- Invalid quantities, identities, naive time, hold-duration bounds,
  timestamp overflow, mismatched SKUs and insufficient held counters.

Actual results:

- Passed: Ruff format and lint; mypy checked 16 files.
- Passed: `.venv/bin/coverage run -m pytest -q`, 217 passed
  (87 new operation cases), one PostgreSQL-only readiness test skipped.
- `.venv/bin/coverage report --include='*/inventory/domain/*' --show-missing`
  measured 100% domain coverage with all 40 branches covered.
- Domain import verification passed without FastAPI, Pydantic, SQLAlchemy
  or infrastructure imports.

No database, container or security checks repeated for this pure domain step.
No full-project coverage or validation scenario declared Passed. The owner
approved step 3 and authorized its commit. Committed as `4f8093a`.
No push performed.

### Step 4 — Schema, privileges and readiness

Owner approved the approach on 2026-12-31. Software Engineer is the assignee;
Codex is the implementation and validation tool. Working tree based on
`4f8093a`. Existing pinned Python and PostgreSQL dependencies unchanged.

Added `migrations/versions/0002_inventory_schema.py`, a forward migration
from 0001. Creates principal, inventory and reservation tables and the
three approved reservation indexes. Principal roles are OPERATOR/BUYER;
digests are unique 32-byte values. No credential provisioning implemented.
Migration objects remain owned by migrator.

| Invariant or boundary | Enforcement |
|---|---|
| Canonical SKU, nonnegative counters, storage total cap and conservation | Domain validation and database CHECKs; SQL casts counters to numeric before summing |
| Per-command quantity bounds | Domain operations; reservation storage also checks 1–1e9, while inventory storage accommodates accumulated totals up to 1e15 |
| Unique identities, valid references and deletion protection | Primary/unique keys and restrictive foreign keys |
| Immutable principal ID, inventory SKU and reservation identity/quantity/creation/expiry facts | Database update triggers, including for migrator; runtime receives no update grants for these columns |
| Status, finite timestamps, expiry/creation order and finalization presence/order | Database CHECKs and domain snapshot validation |
| Transition eligibility, terminal guards and stock movements | Domain operations; database locking and final orchestration remain later work |
| Cross-table inventory reconciliation | Deferred to the dedicated reconciliation step |
| Principal writes and DDL | Migration role only; runtime has principal lookup, inventory/reservation SELECT/INSERT and column-limited UPDATE |

Changed the bounded readiness probe to revision 0002. Only the tools service
receives both runtime and migration secrets so integration tests can provision
synthetic records and exercise restricted runtime access. API receives runtime
only; migrations remain one-shot.

Added `tests/test_schema.py`. Tests use real PostgreSQL, per-test transactions
and unique synthetic records. Runtime privilege cases commit their own test
records through migrator, then remove those records through migrator afterwards.
The test suite is enabled only for isolated schema checks.

Expected verification: successful fresh installation and 0001 upgrade on
separate temporary volumes; passing constraint, identity, privilege and index
checks; readiness 503 before migration, 200 after migration and 503 during DB
outage; liveness 200. The smoke script verifies both paths within the approved
resource envelope and removes only its temporary stacks.

Actual environment: Debian 13.8, Docker 29.10.2, Compose 5.8.1,
8 CPUs and 33330446336 bytes RAM. The database binary reported PostgreSQL
16.16. Compose limits remain DB 2 CPU/4 GiB, API 1.25 CPU/2.5 GiB and
tools 0.25 CPU/512 MiB. Migration paths run sequentially.

Actual results:

- Initial static checks found an unused test binding and SQLSTATE adapter
  typing issues. Corrected the tests using an explicit SQLSTATE protocol,
  then reran checks successfully.
- Passed: Ruff format and lint, mypy (18 files), Bash syntax,
  Compose configuration, implementation-independence review and
  `git diff --check`. Historical B01 evidence unchanged.
- Initial `bash bin/local smoke` passed 300 tests on each migration path.
  Added explicit accepted-boundary, null-counter and operator-role cases
  during review, then repeated both paths against the final version.
- Final `bash bin/local smoke` passed (exit 0). Fresh project
  `inventory-smoke-cbcf733b1ff434be` migrated directly to head; upgrade
  project `inventory-smoke-64452d4df65e70bb` first reached 0001 and then
  head. Each passed 307 tests, including 89 schema cases, with no skips.
  Both also passed their pre-head readiness test. Repeated seed commands
  succeeded. Readiness returned 503 before head, 200 after head and 503
  during outage; liveness stayed 200. Temporary volumes and stacks removed.
- Domain coverage remained 100% (40 branches) on both paths. The report
  covered pytest's process; separately executed API and migration processes
  were not instrumented. No full-project validation claim.

Representative checks in `tests/test_schema.py`:

- `test_schema_revision_valid_rows_and_indexes`.
- `test_database_accepts_quantity_total_and_sku_boundaries`,
  `test_database_rejects_counter_bounds` and
  `test_database_rejects_unbalanced_counters_without_overflow`.
- `test_database_rejects_invalid_reservation` and
  `test_database_rejects_infinite_timestamps`.
- `test_identity_guards_apply_even_to_migration_role`.
- `test_runtime_cannot_manage_schema_principals_or_immutable_fields`
  and `test_runtime_can_read_and_apply_permitted_stock_updates`.

No existing persistent stack or data was migrated. Destructive downgrade
was not executed. No new dependency or security scan result is claimed.
Reproducible domain seeds, reconciliation and dedicated transaction drills
remain for subsequent steps. The owner approved step 4 and authorized its
commit. Pre-commit review passed formatting, lint, types, Bash and Compose
checks. Migration, readiness code and integration tests matched the tested
Docker image. The executable permission on bin/local is preserved.
Step 5 awaits approach review before implementation. No push performed.

The full RNF-REL-01 acceptance target remains: zero conservation, negativity or duplicate terminal-effect violations after every tested race; exactly 100 successes and 9,900 terminal insufficient-stock conflicts in the 10,000-request drill, with held = 100, available = 0, confirmed = 0, all outcomes resolved within 120 s before expiry, repeated at least three times. B02 evidence contributes to this target without claiming the complete scenario or a later quality gate.

After implementation, provide the updated task file and the repository commit/PR and CI run references for mentor review. Record observed outcomes, unresolved findings and the owner decision. Set Done only after the Task Definition of Done is satisfied and the owner ratifies closure.

## Out of scope

B03 authentication and authorization; B04 atomic idempotency receipts; B05 inventory HTTP endpoints; B06 reservation HTTP endpoints and full locked transaction flows; B07 expiry worker and receipt cleanup; later overload, observability, backup, performance and project validation work.

The unresolved decision-time versus commit-time question is intentionally deferred to the approved clarification point before B06. Keep the design and acceptance targets unchanged; request owner approval for material changes.
