# B01 — Establish the project foundation

**Project:** 01 — Inventory & Reservation API  
**Artifact:** A03 — Owner-authorized local issue

**Priority:** High | **Status:** In progress

**Assignee:** Codex (Implementation Agent) | **Docker operator and reviewer:** Owner

## Description

Establish a reproducible, typed Python service foundation so that subsequent tasks can implement and verify the inventory domain against a real local PostgreSQL engine. Deliver the repository structure, dependency and configuration management, local container deployment, migration/seed tooling, baseline automated checks and the living project README. This is enabling work, not a business feature.

Keep one application package, `src/inventory/`, with domain, application, infrastructure, HTTP/worker entrypoints and a composition root as defined in A02 §1. Establish the boundaries without adding business logic or empty directories merely to match a suggested tree.

## References and prerequisites

- Framework v1.3.2; A01 v0.4.2 (`docs/project-specification.md`); A02 v0.4.3 (`docs/technical-design.md`), especially §§1–3, 5–6, 8–9. Gate 01 and Gate 02 approved; no predecessor issue.
- Requirements: RNF-MAI-01/02 (foundation); contributes the scan/local-secret and test-isolation portion of RNF-SEC-02. Final acceptance remains in A01.
- Competencies: C01, C05, C06, C19, C21.
- ADR-001, ADR-002 and ADR-003 remain binding constraints for subsequent business behavior; B01 does not implement their transaction, receipt or expiry algorithms.
- Validation references: VAL-MAI-01 (CI/checks), VAL-MAI-02 (reproducible setup/migration tooling), VAL-SEC-02 (scans/secrets). All full-project scenarios remain Not Executed.
- Owner authorized local tracking and delegated B01 only. Owner reported WSL Compose v5.8.1, 8 CPUs and 20975345664 bytes RAM. The expiry clarification blocks B06 only.

## Acceptance criteria

- [ ] **Repository and boundaries.** A clean Git repository contains the approved engineering documents and a minimal importable typed Python application organized according to A02 §1. The domain has no HTTP or ORM dependency; application dependencies point inward, adapters remain at the edges, and the composition root wires technical dependencies. No inventory/reservation business operations are implemented in B01.
- [ ] **Dependencies and configuration.** Python/FastAPI, Uvicorn, PostgreSQL, SQLAlchemy 2 async, asyncpg and Alembic are configured for the foundation. Actual compatible dependency and container image versions are pinned and recorded; development/test tooling is reproducible. Local settings and secrets are separated from real AWS credentials/endpoints; the documented example configuration contains no secrets, and local/CI profiles fail closed on unexpected cloud configuration.
- [ ] **Local deployment and health.** A reproducible Docker Compose configuration can build and start the API and real PostgreSQL with persistent storage and a private DB network. Keep resource allocations consistent with A02 §5 (DB 2 vCPU/4 GiB, API aggregate 1.25 vCPU/2.5 GiB, expiry allocation 0.5 vCPU/1 GiB and proxy/backup aggregate 0.25 vCPU/0.5 GiB reserved for their later work; total 4 vCPU/8 GiB). Use HTTP only on loopback if explicitly configured, TLS for any non-loopback client access. `/livez` reflects process health; `/readyz` uses a bounded real database probe and the expected migration state for the current foundation. It does not report ready for an unavailable DB or incorrect migration state. No proxy overload, expiry, backup or telemetry functionality is claimed at this stage.
- [ ] **Migration and seed foundation.** Alembic can reach the expected initial revision on a fresh local database through the one-shot migration path with a dedicated migration role, not automatic migrations by every API replica. The seed entrypoint/tooling is repeatable for development and smoke validation with non-sensitive inputs and documented prerequisites. Domain tables, constraints, consistent reference dataset and buyer identity fixtures belong to B02/B03 and later validation; no fabricated or production data, unsafe credential handling, or premature implementation of their behavior.
- [ ] **Automated smoke and quality checks.** Pytest exercises the foundation (including real PostgreSQL connectivity and readiness/migration behavior); no SQLite or mock substitute for persistence integration. Ruff, mypy, coverage reporting, Trivy and Gitleaks are configured as applicable to the foundation. GitHub Actions runs the applicable lint/type/test, build, migration/smoke, dependency/image and secret checks in an isolated local-container CI environment without real AWS API calls. The applicable checks pass on the reviewed commit; no committed secrets or unresolved critical/exploitable high-severity findings. A full >=85% domain/application branch coverage target cannot be established until the domain/application behavior exists; retain the exact target for RNF-MAI-01 and do not mark it Passed from skeleton coverage.
- [ ] **Reproducibility and current documentation.** From a clean checkout the engineer can use documented commands (Makefile or equivalent) to set up, build/start, migrate, run the seed foundation, execute smoke/quality checks and perform safe teardown. A07 (`README.md`) records the approved artifact versions, local prerequisites, commands actually verified, issue mapping, current phase and pending work, and clearly labels the incomplete capabilities. It becomes the sole current checkpoint once created.
- [ ] **Task Definition of Done.** The authorized human implements and runs the checks, records evidence against the issue, reviews affected documentation and references, integrates the reviewed changes into main and records the commit. No phase or full-project requirement is marked complete merely because this issue closes.

## Evidence to attach to the issue

| Check | Expected evidence |
|---|---|
| Repository / reproducibility | Commit SHA, GitHub issue reference and README commands verified from a clean checkout; tested runtime/dependency/image versions. |
| Local deployment / database | Actual Compose service/resource configuration, build/start result, real PostgreSQL check, liveness/readiness results including unavailable DB or migration mismatch; executed migration and seed-tool smoke results, environment and safe cleanup. |
| CI / quality / security | Workflow run reference tied to SHA, actual check outcomes (lint, types, tests, coverage reporting, builds, scans); redacted relevant output and any corrective actions. |

Record planned conditions and expected results before running checks; afterwards record actual commands, environment, observations, executor, status (Passed/Failed/Not Executed) and durable references. Keep secrets out of logs and artifacts. Report only B01-level evidence; link it to the planned VAL-MAI-01/02 and VAL-SEC-02 scenarios for A05, whose complete conditions and formal execution remain pending. Any failed mandatory B01 criterion blocks B01 completion; stop if local resource or safety limits are exceeded.

## Out of scope

B02–B12 deliver domain/schema and invariant behavior, tokens/authorization, idempotency, business endpoints, expiry/receipt cleanup, overload and proxy policy, telemetry, backups, load/fault experiments, and full project validation/release. Do not complete them in B01. Do not use AWS emulators, execute AWS migration or provision AWS resources. No initial competency assessment is required.

## Handoff

Owner retains review and integration authority. Attribute delegated implementation to Codex. Stop after B01.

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
