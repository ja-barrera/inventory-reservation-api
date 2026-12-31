# Inventory & Reservation API

Project 01 will protect stock under concurrent reservations. B01 only establishes
the local service, migration path and health probes.

## Current checkpoint

A07 v0.1.9 · Framework v1.7.0 · owner approved Gates 01 and 02.
[A01 v0.4.4](docs/project-specification.md) and
[A02 v0.4.10](docs/technical-design.md) govern the work. See A02 §§1, 5 and 8
for architecture, resource limits and cross-artifact review. §9 is historical.
[ADRs 001–003](docs/adr/) remain accepted. Confirm expiry decision time before B06.

[B01](backlog/B01-establish-project-foundation.md) is complete under the Software
Engineer's ownership and accountability. Codex was the explicitly authorized
implementation and validation tool. The owner approved
and merged PR #1 into main at `4f54122`. [Merge CI](https://github.com/ja-barrera/inventory-reservation-api/actions/runs/52632326382)
passed checkout, both scans and smoke. Codex verified local up, migrate,
seed and down on Debian with a fresh persistent volume.

The Software Engineer authorized Codex to execute the
[B02 task](backlog/B02-establish-domain-persistence.md) in reviewed steps.
Step 1 was approved and committed at `2f6f895`, including the SQLite
security correction. Step 2's immutable domain snapshots were approved and
committed at `8c0df50`. Step 3's stock movements and explicit-time policy
were approved and committed at `4f8093a`. Step 4 adds schema revision 0002,
database constraints, identity guards, indexes and restricted runtime grants.
Fresh-install and upgrade checks passed on PostgreSQL 16.16, with 307 tests
per path. The owner approved step 4 for commit. Next review step 5's approach
to reproducible synthetic seeds and fixtures before implementation.
B01 closure and its historical validation evidence remain valid.
No full A05 scenarios have run. No deployment or cloud validation.

## Local operation

Use Bash on Linux (tested on Debian 13.8 with Docker 29.10.2 and Compose v5.8.1),
OpenSSL, curl, Docker access, free loopback port 8000 and at least 4 CPUs / 8 GiB.
Run from the project root in an isolated shell. No AWS credentials or endpoints.
The wrapper ignores dotenv files. Set PROFILE=local (default) or ci.
Generated role passwords stay under ~/.local/share/inventory-local in a mode 0700
directory. Files allow container users to read individual mounted secrets.
Keep them with the persistent database. Never print or commit them.
The persistent Compose project is inventory-local. Images are
inventory-api:0.1.0 and inventory-db:16.16. These names and the secrets directory
initialize a fresh environment; commands do not reconnect to the former
inventory-b01-alpine project or reuse ~/.local/share/inventory-b01.
Previous volumes and credentials remain untouched. Stop a previous stack before
starting this one on port 8000. Existing-volume renaming and Bookworm-to-Alpine
data migration are not included.
Do not attach a Bookworm data directory to the Alpine PostgreSQL image.
The new schema is tested on fresh volumes, both directly and through revision 0001.

```bash
bash bin/local smoke  # fresh random project, removes its own volume on exit
bash bin/local up     # build, start persistent DB, migrate, seed, start API
curl -i http://127.0.0.1:8000/livez
curl -i http://127.0.0.1:8000/readyz
bash bin/local migrate
bash bin/local seed
bash bin/local down   # retain DB volume
```

The one-shot migration reaches revision 0002. Readiness requires this revision.
The smoke command checks fresh installation and upgrade from revision 0001
on separate temporary PostgreSQL volumes. API receives only runtime secrets.
The tools service also receives the migration secret for isolated schema tests;
the runtime role cannot write principals or manage the schema.

Run smoke separately with the persistent stack down. Use a clean checkout for
`bash bin/scan source` and run `bash bin/scan images` after smoke.
Scans require registry and vulnerability database downloads.
See the [task evidence](backlog/B01-establish-project-foundation.md) for execution status.

Python 3.12, FastAPI and Uvicorn serve HTTP. SQLAlchemy asyncpg reads the
Alembic revision with a bounded probe. The migration role alone manages DDL.
See uv.lock for exact Python versions and Dockerfile, db/Dockerfile, compose.yaml and bin/scan
for image tags. Optional host checks with uv 0.14.0 after `uv sync --locked`:
`uv run --locked ruff check src tests migrations`,
`uv run --locked mypy src tests migrations` and
`uv run --locked pytest -q tests/test_settings.py`.

The domain validates inventory and reservation snapshots and calculates restock,
reserve, confirm, cancel and expire results using Python's standard library.
Operations return new immutable state. Reservation creation accepts explicit
identities, time and a hold duration (default 300 s, range 1–3,600 s).
Timezone-aware timestamps are stored in UTC; naive timestamps are rejected.
These calculations do not persist effects or establish transaction guarantees.
Domain construction, movement and boundary tests run with
`uv run --locked pytest -q tests/domain`.

The schema contains principal, inventory and reservation tables. Secure buyer
provisioning and reproducible domain seeds remain pending. Use cases and worker
packages await their first behavior. No proxy, expiry worker, telemetry,
backup or load tests exist.
Seed checks readiness without writing data. Step 3 measured 100% domain branch
coverage for the implemented validation and operations. This does not establish
full-project RNF-MAI-01 acceptance.
