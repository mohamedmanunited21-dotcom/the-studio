# One container for online hosting (Hugging Face Spaces and similar): the Python server serves the API
# and the exported interface on a single port. Local development keeps using docker-compose.yml.

# ---- interface: exported as static files
FROM node:22-alpine AS web
WORKDIR /web
ENV NEXT_TELEMETRY_DISABLED=1 STATIC_EXPORT=1 NEXT_PUBLIC_SAME_ORIGIN=1
COPY frontend/package*.json ./
RUN npm ci --no-audit --no-fund
COPY frontend/ ./
RUN npm run build

# ---- server
FROM python:3.11-slim
RUN apt-get update && apt-get install -y --no-install-recommends ffmpeg \
    && rm -rf /var/lib/apt/lists/* \
    && useradd -m -u 1000 user
WORKDIR /app
COPY backend/requirements.txt ./
RUN pip install --no-cache-dir -r requirements.txt
COPY --chown=user backend/app ./app
COPY --chown=user backend/assets ./assets
COPY --from=web --chown=user /web/out ./web
ENV PYTHONUNBUFFERED=1 \
    PORT=7860 \
    FRONTEND_DIST=/app/web \
    OUTPUT_DIR=/tmp/studio-outputs \
    ENABLE_EDGE_TTS=1
USER user
EXPOSE 7860
CMD ["sh", "-c", "exec uvicorn app.main:app --host 0.0.0.0 --port ${PORT}"]
