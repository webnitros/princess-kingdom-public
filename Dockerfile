FROM python:3.12-slim

WORKDIR /app

RUN apt-get update && apt-get install -y --no-install-recommends curl && \
    rm -rf /var/lib/apt/lists/*

COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY app/      ./app/
COPY frontend/ ./frontend/

RUN mkdir -p /data

ENV PYTHONUNBUFFERED=1 \
    PYTHONDONTWRITEBYTECODE=1 \
    DB_PATH=/data/princess.db \
    PORT=5500

EXPOSE 5500

HEALTHCHECK --interval=30s --timeout=10s --retries=3 \
  CMD curl -f http://localhost:${PORT}/api/balance || exit 1

# Hot-reload включается через RELOAD=true в docker-compose
CMD sh -c "uvicorn app.main:app --host 0.0.0.0 --port ${PORT} ${RELOAD:+--reload}"
