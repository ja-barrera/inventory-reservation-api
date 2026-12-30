# B01 — Establish the project foundation

**Project:** 01 — Inventory & Reservation API  
**Artifact:** A03 — Versioned Markdown task

**Priority:** High | **Status:** Done

**Assignee:** Software Engineer / portfolio owner

**Execution method:** Codex as explicitly authorized implementation and local
validation tool. The owner retains ownership, accountability and acceptance authority.

## Description

Establish a reproducible, typed Python service foundation so that subsequent tasks can implement and verify the inventory domain against a real local PostgreSQL engine. Deliver the repository structure, dependency and configuration management, local container deployment, migration/seed tooling, baseline automated checks and the living project README. This is enabling work, not a business feature.

Keep one application package, `src/inventory/`, with domain, application, infrastructure, HTTP/worker entrypoints and a composition root as defined in A02 §1. Establish the boundaries without adding business logic or empty directories merely to match a suggested tree.

## References and prerequisites

- Execution baseline: Framework v1.3.2, A01 v0.4.2 and A02 v0.4.3. Gate 01 and Gate 02 approved; no predecessor task. These are historical versions for the recorded implementation and evidence.
- Current alignment: Framework v1.7.0, [A01 v0.4.4](../docs/project-specification.md) and [A02 v0.4.10](../docs/technical-design.md). Approved scope, targets and design remain unchanged. See A07 for the current project checkpoint.
- Requirements: RNF-MAI-01/02 (foundation); contributes the scan/local-secret and test-isolation portion of RNF-SEC-02. Final acceptance remains in A01.
- Competencies: C01, C05, C06, C19, C21.
- ADR-001, ADR-002 and ADR-003 remain binding constraints for subsequent business behavior; B01 does not implement their transaction, receipt or expiry algorithms.
- Validation references: VAL-MAI-01 (CI/checks), VAL-MAI-02 (reproducible setup/migration tooling), VAL-SEC-02 (scans/secrets). All full-project scenarios remain Not Executed.
- Owner authorized local tracking and delegated B01 only. Owner reported WSL Compose v5.8.1, 8 CPUs and 20975345664 bytes RAM. The expiry clarification blocks B06 only.

## Acceptance criteria

- [x] **Repository and boundaries.** A clean Git repository contains the approved engineering documents and a minimal importable typed Python application organized according to A02 §1. The domain has no HTTP or ORM dependency; application dependencies point inward, adapters remain at the edges, and the composition root wires technical dependencies. No inventory/reservation business operations are implemented in B01.
- [x] **Dependencies and configuration.** Python/FastAPI, Uvicorn, PostgreSQL, SQLAlchemy 2 async, asyncpg and Alembic are configured for the foundation. Actual compatible dependency and container image versions are pinned and recorded; development/test tooling is reproducible. Local settings and secrets are separated from real AWS credentials/endpoints; the documented example configuration contains no secrets, and local/CI profiles fail closed on unexpected cloud configuration.
- [x] **Local deployment and health.** A reproducible Docker Compose configuration can build and start the API and real PostgreSQL with persistent storage and a private DB network. Keep resource allocations consistent with A02 §5 (DB 2 vCPU/4 GiB, API aggregate 1.25 vCPU/2.5 GiB, expiry allocation 0.5 vCPU/1 GiB and proxy/backup aggregate 0.25 vCPU/0.5 GiB reserved for their later work; total 4 vCPU/8 GiB). Use HTTP only on loopback if explicitly configured, TLS for any non-loopback client access. `/livez` reflects process health; `/readyz` uses a bounded real database probe and the expected migration state for the current foundation. It does not report ready for an unavailable DB or incorrect migration state. No proxy overload, expiry, backup or telemetry functionality is claimed at this stage.
- [x] **Migration and seed foundation.** Alembic can reach the expected initial revision on a fresh local database through the one-shot migration path with a dedicated migration role, not automatic migrations by every API replica. The seed entrypoint/tooling is repeatable for development and smoke validation with non-sensitive inputs and documented prerequisites. Domain tables, constraints, consistent reference dataset and buyer identity fixtures belong to B02/B03 and later validation; no fabricated or production data, unsafe credential handling, or premature implementation of their behavior.
- [x] **Automated smoke and quality checks.** Pytest exercises the foundation (including real PostgreSQL connectivity and readiness/migration behavior); no SQLite or mock substitute for persistence integration. Ruff, mypy, coverage reporting, Trivy and Gitleaks are configured as applicable to the foundation. GitHub Actions runs the applicable lint/type/test, build, migration/smoke, dependency/image and secret checks in an isolated local-container CI environment without real AWS API calls. The applicable checks pass on the reviewed commit; no committed secrets or unresolved critical/exploitable high-severity findings. A full >=85% domain/application branch coverage target cannot be established until the domain/application behavior exists; retain the exact target for RNF-MAI-01 and do not mark it Passed from skeleton coverage.
- [x] **Reproducibility and current documentation.** From a clean checkout the engineer can use documented commands (Makefile or equivalent) to set up, build/start, migrate, run the seed foundation, execute smoke/quality checks and perform safe teardown. A07 (`README.md`) records the approved artifact versions, local prerequisites, commands actually verified, issue mapping, current phase and pending work, and clearly labels the incomplete capabilities. It becomes the sole current checkpoint once created.
- [x] **Task Definition of Done.** The authorized implementer runs the checks, records evidence and reviews affected documentation and references. The owner reviews and integrates the changes into main. Record the integration commit. No phase or full-project requirement is marked complete merely because this issue closes.

## Evidence references

| Check | Expected evidence |
|---|---|
| Repository / reproducibility | Commit SHA, task file and PR references, README commands verified from a clean checkout; tested runtime/dependency/image versions. |
| Local deployment / database | Actual Compose service/resource configuration, build/start result, real PostgreSQL check, liveness/readiness results including unavailable DB or migration mismatch; executed migration and seed-tool smoke results, environment and safe cleanup. |
| CI / quality / security | Workflow run reference tied to SHA, actual check outcomes (lint, types, tests, coverage reporting, builds, scans); redacted relevant output and any corrective actions. |

Record planned conditions and expected results before running checks; afterwards record actual commands, environment, observations, executor, status (Passed/Failed/Not Executed) and durable references. Keep secrets out of logs and artifacts. Report only B01-level evidence; link it to the planned VAL-MAI-01/02 and VAL-SEC-02 scenarios for A05, whose complete conditions and formal execution remain pending. Any failed mandatory B01 criterion blocks B01 completion; stop if local resource or safety limits are exceeded.

## Out of scope

B02–B12 deliver domain/schema and invariant behavior, tokens/authorization, idempotency, business endpoints, expiry/receipt cleanup, overload and proxy policy, telemetry, backups, load/fault experiments, and full project validation/release. Do not complete them in B01. Do not use AWS emulators, execute AWS migration or provision AWS resources. No initial competency assessment is required.

## Handoff

The Software Engineer owns the implementation deliverables and retains review,
acceptance and integration authority. Preserve Codex's actual execution record
and material assistance without attributing direct manual execution or independent
proficiency to the owner. Await the next authorized implementation task.

## Framework alignment — 2026-12-30

Aligned current ownership, terminology and references with framework v1.7.0.
The owner ratified B01 closure as recorded in A02 §9. Historical criteria,
commands, failures, test results, commits and CI references below are preserved.
This alignment does not rerun validation or apply the new independence rule
retroactively to the recorded results. Existing seed text and runtime names
contain task IDs and require cleanup under the applicable authorized scope.

## Execution log — 2026-12-28

Windows, Codex, working tree based on e54525d. Expected a locked install,
clean static checks and rejection of unexpected external settings.
uv 0.14.0 sync passed on Python 3.12.16 after cache access approval.
Ruff initially reported six import ordering violations. After automated sorting,
`ruff check src tests migrations` and `ruff format --check src tests migrations` passed.
`mypy src tests migrations` passed (9 files). `pytest -q tests/test_settings.py`
passed (5 tests). No project-level coverage claim.

WSL owner check requested via `bash bin/local smoke`. Expect live 200,
ready 503 on fresh DB, 200 after migration and repeated seed, 503 with DB stopped,
and live 200 throughout API operation. Await owner evidence. Scans, CI,
clean-checkout validation and review remain Not Executed.

## Execution log — 2026-12-29

Codex on Debian 13.8, Docker 29.10.2, Compose v5.8.1, 8 CPUs,
33330446336 bytes RAM. Branch temp/b01-foundation, base 133b8c0.
Local Debian execution supersedes the WSL request.

- VAL-MAI-01/02 subset. `bash bin/local smoke` failed on the clean commit
  because Ruff could not write /srv/.ruff_cache. Redirected Ruff, mypy
  and pytest caches to /work in the working tree without elevating the user.
  Retry passed with PostgreSQL 16.11. Ruff passed, mypy checked 9 files,
  1 pre-migration test passed, migration and two seed runs succeeded,
  6 tests passed after migration. Readiness returned 503, 200, 503
  before migration, after migration and during DB outage respectively.
  Liveness returned 200 before migration and during outage. Temporary
  Compose teardown exited successfully. Reported pytest coverage was 43%
  for measured foundation code only, excluding external HTTP checks.
- VAL-SEC-02 subset. `bash bin/scan source` passed. Gitleaks reported
  no leaks in 7 commits or directory scan. Trivy found zero HIGH/CRITICAL
  findings in uv.lock. `bash bin/scan images` failed (exit 1) on
  inventory-b01:0.1.0, Debian 12.15 packages, 87 HIGH and 2 CRITICAL
  (libsqlite3-0 CVE-2025-7458 and zlib1g CVE-2023-45853).
  Applicability unresolved. Stopped before PostgreSQL image scan.
  No exceptions granted. Full scenarios and CI remain Not Executed.

### Local remediation and retest — 2026-12-29

Codex, Debian working tree based on 133b8c0. Target zero HIGH/CRITICAL
reports on both built images and unchanged smoke behavior on a fresh DB.
Standalone Trivy scan of postgres:16.11-bookworm also found 195 HIGH
and 20 CRITICAL package findings. Rebased Python 3.12.16 and PostgreSQL
16.16 on digest-pinned Alpine 3.25 images. Updated BusyBox in both and
sqlite-libs in Python. Removed gosu from the DB image and run directly
as postgres. No vulnerability exclusions or threshold changes.

- `bash bin/scan images` passed, 0 HIGH/CRITICAL on each rebuilt image.
  Trivy 0.69.3 scanned Alpine packages but lacked Alpine 3.25 EOL metadata
  and reported using other vendors' severity ratings for some findings.
- `bash bin/local smoke` passed. Ruff and mypy passed, one pre-migration
  test and six post-migration tests passed, both seeds succeeded, measured
  coverage 43%. Readiness 503/200/503 and liveness 200/200 as expected.
  Temporary stack teardown succeeded. No persistent data migration tested.
- `bash bin/scan source` passed (7 commits and directory clean in Gitleaks,
  zero HIGH/CRITICAL in uv.lock). Persistent project renamed after smoke
  to avoid old volumes. Bash syntax, Compose config and git diff checks passed.

### CI evidence

Codex verified [GitHub Actions run 52630629347](https://github.com/ja-barrera/inventory-reservation-api/actions/runs/52630629347)
via the GitHub API. Push to temp/b01-foundation at
`8fa1f2020a3bab57e5cfb6af169af8416106c726`. Foundation passed checkout,
`bash bin/scan source`, `PROFILE=ci bash bin/local smoke` and
`bash bin/scan images`. This verifies the temporary stack on a clean runner.
Persistent stack operation and integration into main were not part of this run.

## Closure — 2026-12-29

Owner approved the delegated changes and merged [PR #1](https://github.com/ja-barrera/inventory-reservation-api/pull/1)
into main at `4f54122d158a9c979a137b03799f2bd4ac952d2b`. Codex verified
[Foundation on main](https://github.com/ja-barrera/inventory-reservation-api/actions/runs/52632326382)
via GitHub API. Checkout, source scans, CI smoke and image scans all passed.

Codex started the documented persistent stack from a clean main checkout
on Debian with a fresh volume. Expected successful startup, healthy API,
repeatable migration and seed, and teardown retaining storage. Observed
`bash bin/local up` readyz 200, curl livez 200, successful `bash bin/local migrate`
and `bash bin/local seed`, then successful `bash bin/local down` without volume
removal. No data migration or restoration claim. Task DoD satisfied for B01
under explicit delegation. No project gate or human proficiency inferred.
