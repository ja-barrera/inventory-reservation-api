# Inventory & Reservation API

Project 01 will protect stock under concurrent reservations. B01 only establishes
the local service, migration path and health probes.

## Current checkpoint

A07 v0.1.5 · Framework v1.7.0 · owner approved Gates 01 and 02.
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

The owner-supplied [B02 task](backlog/B02-establish-domain-persistence.md)
is prepared for review. Its implementation and evidence remain pending.
Explicit task authorization is required before delegated implementation.

Implementation independence review found task IDs in the seed text, local
scripts and image names. Cleanup remains pending under the applicable
authorized task. B01 closure and its historical validation evidence remain valid.
No full A05 scenarios have run. No deployment or cloud validation.

## Local operation

Use Bash on Linux (tested on Debian 13.8 with Docker 29.10.2 and Compose v5.8.1),
OpenSSL, curl, Docker access, free loopback port 8000 and at least 4 CPUs / 8 GiB.
Run from the project root in an isolated shell. No AWS credentials or endpoints.
The wrapper ignores dotenv files. Set PROFILE=local (default) or ci.
Generated role passwords stay under ~/.local/share/inventory-b01 in a mode 0700
directory. Files allow container users to read individual mounted secrets.
Keep them with the persistent database. Never print or commit them.
The persistent project name is now inventory-b01-alpine to isolate the new
PostgreSQL 16.16 volume from any previous inventory-b01 stack. Do not attach a
Bookworm data directory to this image. Only fresh initialization was tested.

```bash
bash bin/local smoke  # fresh random project, removes its own volume on exit
bash bin/local up     # build, start persistent DB, migrate, seed, start API
curl -i http://127.0.0.1:8000/livez
curl -i http://127.0.0.1:8000/readyz
bash bin/local migrate
bash bin/local seed
bash bin/local down   # retain DB volume
```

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

Domain, use cases and worker packages await their first behavior. No business
tables, buyer fixtures, proxy, expiry, telemetry, backup or load tests exist.
Seed checks readiness without writing data. Skeleton coverage cannot establish
the ≥85% domain/application branch target.
