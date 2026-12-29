FROM ghcr.io/astral-sh/uv:0.14.0 AS uv
FROM python:3.12.16-slim-bookworm
COPY --from=uv /uv /usr/local/bin/uv
WORKDIR /srv
COPY pyproject.toml uv.lock alembic.ini ./
COPY src src
COPY migrations migrations
COPY tests tests
RUN uv sync --locked --no-editable && mkdir /work && chown 10001 /work
ENV PATH="/srv/.venv/bin:$PATH" HOME=/work COVERAGE_FILE=/work/.coverage
USER 10001
CMD ["uvicorn","inventory.bootstrap:create_app","--factory","--host","0.0.0.0","--port","8000"]
