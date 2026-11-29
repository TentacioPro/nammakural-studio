# One image for the API, the LiveKit worker and the post-call worker (different commands).
FROM python:3.11.11-slim-bookworm@sha256:081075da77b2b55c23c088251026fb69a7b2bf92471e491ff5fd75c192fd38e5

ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 PIP_NO_CACHE_DIR=1 PIP_DISABLE_PIP_VERSION_CHECK=1
WORKDIR /app

COPY requirements.lock .
RUN pip install --require-hashes -r requirements.lock

# Code only: tests, evidence and local data stay out of the image (.dockerignore).
COPY civic_core ./civic_core
COPY runtime ./runtime
COPY studio_api ./studio_api
COPY postcall ./postcall
COPY evals ./evals
COPY studio ./studio
COPY docs/blueprint ./docs/blueprint
COPY coverage ./coverage
COPY scripts ./scripts

RUN useradd --uid 10001 --create-home --shell /usr/sbin/nologin studio \
 && mkdir -p /data && chown studio:studio /data
USER studio
ENV STUDIO_DB_PATH=/data/studio.db STUDIO_SANDBOX_DIR=/data/sandbox_outbox HF_HOME=/tmp/hf
EXPOSE 8000
CMD ["uvicorn", "studio_api.app:app", "--host", "0.0.0.0", "--port", "8000", "--proxy-headers"]
