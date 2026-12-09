# ── Stage 1: base ────────────────────────────────────────────────────────────
FROM python:3.11-slim AS base

WORKDIR /app

# System dependencies
RUN apt-get update && apt-get install -y --no-install-recommends \
    curl \
    && rm -rf /var/lib/apt/lists/*

# Install Python dependencies
COPY requirements.txt .
RUN pip install --no-cache-dir --extra-index-url https://download.pytorch.org/whl/cpu -r requirements.txt

# ── Stage 2: development ──────────────────────────────────────────────────────
FROM base AS development

# Copy application source
COPY . .

EXPOSE 8000

# Run with reload for development
CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000", "--reload"]

# ── Stage 3: production ───────────────────────────────────────────────────────
FROM base AS production

ENV APP_ENV=production \
    PYTHONUNBUFFERED=1
RUN useradd --create-home --uid 10001 app
COPY --chown=app:app . .
USER app

EXPOSE 8000

# Cloud Run sets PORT. One worker by default: the in-memory Redis fallback and the
# background monitor are per-process. Raise WEB_CONCURRENCY only with a real REDIS_URL.
CMD ["sh", "-c", "uvicorn app.main:app --host 0.0.0.0 --port ${PORT:-8000} --workers ${WEB_CONCURRENCY:-1} --proxy-headers --forwarded-allow-ips='*'"]
