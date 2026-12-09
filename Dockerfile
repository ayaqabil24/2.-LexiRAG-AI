# syntax=docker/dockerfile:1
FROM python:3.11-slim-bookworm AS dependencies
ENV PIP_DISABLE_PIP_VERSION_CHECK=1
WORKDIR /build
COPY requirements.txt requirements-api.txt ./
RUN python -m venv /opt/venv
RUN --mount=type=cache,target=/root/.cache/pip \
    /opt/venv/bin/python -m pip install -r requirements-api.txt \
    && /opt/venv/bin/python -m pip check

FROM python:3.11-slim-bookworm
ENV PATH="/opt/venv/bin:$PATH" \
    PYTHONPATH=/app/src \
    PYTHONUNBUFFERED=1 \
    PYTHONDONTWRITEBYTECODE=1 \
    LEXIRAG_ROOT=/app \
    MLFLOW_ENABLE_TELEMETRY=false \
    MLFLOW_DISABLE_AGENT_HINT=1
RUN groupadd --gid 10001 lexirag \
    && useradd --uid 10001 --gid 10001 --create-home lexirag \
    && mkdir -p /app/work/rag /app/artifacts/chroma \
    && chown -R 10001:10001 /app
WORKDIR /app
COPY --from=dependencies /opt/venv /opt/venv
COPY src/lexirag/ src/lexirag/
COPY apps/web/ apps/web/
COPY deploy/docker/seed_state.py deploy/docker/seed_state.py
USER 10001:10001
EXPOSE 8000
CMD ["python", "-m", "uvicorn", "lexirag.api.main:app", "--host", "0.0.0.0", "--port", "8000", "--no-access-log"]
