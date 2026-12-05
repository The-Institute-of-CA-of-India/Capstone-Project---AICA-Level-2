# InsureGuard AI API - container for Render, Railway or any Docker host.
#   docker build -t insureguard-ai-api services/ai-api
#   docker run -p 8000:8000 --env-file .env insureguard-ai-api
# Settings come from environment variables (see docs/deployment.md); no .env is copied in.
FROM python:3.13-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    PIP_DISABLE_PIP_VERSION_CHECK=1

WORKDIR /app

COPY requirements.txt .
RUN pip install -r requirements.txt

COPY app ./app

# Run as an unprivileged user.
RUN useradd --create-home --uid 10001 appuser
USER appuser

EXPOSE 8000
# Render and Railway set PORT; default 8000 elsewhere. --proxy-headers so client
# details come from the platform's proxy.
CMD ["sh", "-c", "exec uvicorn app.main:app --host 0.0.0.0 --port ${PORT:-8000} --proxy-headers --forwarded-allow-ips='*'"]
