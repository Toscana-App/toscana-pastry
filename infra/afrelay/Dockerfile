# syntax=docker/dockerfile:1
ARG AFRELAY_REF=f9869d8f7c5f61534f29ae8c63ddfc8a635eefd3

FROM python:3.11-slim AS builder

ARG AFRELAY_REF
ARG AFRELAY_REPO=https://github.com/NehuenLian/AFRelay.git

RUN apt-get update && apt-get install -y --no-install-recommends \
        git gcc libxml2-dev libxslt1-dev \
    && rm -rf /var/lib/apt/lists/*

RUN git clone ${AFRELAY_REPO} /src \
    && git -C /src checkout --detach ${AFRELAY_REF}

COPY 0001-env-flag.patch /src/0001-env-flag.patch
RUN cd /src \
    && git apply --check 0001-env-flag.patch \
    && git apply 0001-env-flag.patch \
    && rm 0001-env-flag.patch

RUN pip install --no-cache-dir --prefix=/install -r /src/requirements.txt

FROM python:3.11-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1

RUN apt-get update && apt-get install -y --no-install-recommends \
        libxml2 libxslt1.1 curl \
    && rm -rf /var/lib/apt/lists/*

COPY --from=builder /install /usr/local
COPY --from=builder /src /app

WORKDIR /app

RUN groupadd -g 1000 appuser && useradd -u 1000 -g 1000 appuser \
    && chown -R appuser:appuser /app

USER appuser
EXPOSE 8000

HEALTHCHECK --interval=30s --timeout=5s --start-period=10s --retries=3 \
    CMD curl -f http://localhost:8000/health/liveness || exit 1

CMD ["gunicorn", "-w", "2", "-k", "uvicorn.workers.UvicornWorker", "--bind", "0.0.0.0:8000", "--access-logfile", "-", "--error-logfile", "-", "src.shared.main:app"]