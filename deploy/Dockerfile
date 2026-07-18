# Jeevs Software — production image for the control plane.
#
# Multi-stage: a builder installs the package with the api/providers extras
# into a virtualenv, and a slim runtime stage copies it. The container runs
# the FastAPI control plane through uvicorn's factory against the existing
# jeevs.api:create_app — the same entry point documented in the deployment
# guide. It runs as a non-root user and declares a health check that hits the
# real /api/v1/health endpoint.

FROM python:3.11-slim AS builder

ENV PIP_DISABLE_PIP_VERSION_CHECK=1 \
    PIP_NO_CACHE_DIR=1 \
    VIRTUAL_ENV=/opt/venv \
    PATH="/opt/venv/bin:$PATH"

RUN python -m venv "$VIRTUAL_ENV"

WORKDIR /build
COPY pyproject.toml README.md ./
COPY jeevs ./jeevs
COPY skills ./skills
COPY knowledge ./knowledge
COPY docs ./docs

# Install the package with the control-plane and provider extras.
RUN pip install ".[api,providers]"


FROM python:3.11-slim AS runtime

ENV VIRTUAL_ENV=/opt/venv \
    PATH="/opt/venv/bin:$PATH" \
    PYTHONUNBUFFERED=1 \
    JEEVS_STATE_DIR=/var/lib/jeevs

# Create an unprivileged user and a writable state directory.
RUN groupadd --system jeevs \
    && useradd --system --gid jeevs --home-dir /home/jeevs --create-home jeevs \
    && mkdir -p "$JEEVS_STATE_DIR" \
    && chown -R jeevs:jeevs "$JEEVS_STATE_DIR"

COPY --from=builder /opt/venv /opt/venv
COPY --chown=jeevs:jeevs jeevs /app/jeevs
COPY --chown=jeevs:jeevs skills /app/skills
COPY --chown=jeevs:jeevs knowledge /app/knowledge

WORKDIR /app
USER jeevs

EXPOSE 8000

# Liveness/readiness: the control plane's own health endpoint.
HEALTHCHECK --interval=15s --timeout=5s --start-period=20s --retries=3 \
    CMD python -c "import urllib.request,sys; \
sys.exit(0 if urllib.request.urlopen('http://localhost:8000/api/v1/health').status==200 else 1)"

CMD ["uvicorn", "jeevs.api:create_app", "--factory", \
     "--host", "0.0.0.0", "--port", "8000"]
