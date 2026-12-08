FROM docker.io/library/node:24-bookworm-slim AS frontend
WORKDIR /build
COPY frontend/package*.json ./
RUN npm ci --no-audit --no-fund
COPY frontend/ ./
RUN npm run build

FROM docker.io/library/python:3.13-slim-bookworm
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 LINK_DATA_DIR=/data LINK_STATIC_DIR=/app/static
WORKDIR /app
COPY backend/requirements.txt ./
RUN pip install --no-cache-dir -r requirements.txt && install -d -m 0700 -o 10001 -g 10001 /data
COPY backend/ ./backend/
COPY --from=frontend /build/dist ./static/
USER 10001:10001
EXPOSE 8080
CMD ["sh", "-c", "umask 077; exec uvicorn backend.app:app --host 0.0.0.0 --port 8080 --no-proxy-headers --no-access-log"]
