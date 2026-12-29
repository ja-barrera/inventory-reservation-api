FROM ghcr.io/astral-sh/uv:0.14.0 AS uv
FROM python:3.12.16-alpine3.25@sha256:3ed2b2d6f92e4b4fce1ae0ea0e6759f05799626387ec288962e947565ab7d3dc
RUN apk add --no-cache --upgrade busybox=1.38.0-r13 sqlite-libs=3.54.1-r1
COPY --from=uv /uv /usr/local/bin/uv
WORKDIR /srv
COPY pyproject.toml uv.lock alembic.ini ./
COPY src src
COPY migrations migrations
COPY tests tests
RUN uv sync --locked --no-editable && mkdir /work && chown 10001 /work
ENV PATH="/srv/.venv/bin:$PATH" HOME=/work COVERAGE_FILE=/work/.coverage
ENV RUFF_CACHE_DIR=/work/ruff MYPY_CACHE_DIR=/work/mypy PYTEST_ADDOPTS="-o cache_dir=/work/pytest"
USER 10001
CMD ["uvicorn","inventory.bootstrap:create_app","--factory","--host","0.0.0.0","--port","8000"]
