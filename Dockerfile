# syntax=docker/dockerfile:1

# ---- Frontend build stage ----
FROM node:20-slim AS frontend-build
WORKDIR /frontend
COPY web/frontend/package.json web/frontend/package-lock.json ./
RUN npm ci
COPY web/frontend/ ./
RUN npm run build

# ---- Runtime stage ----
FROM mcr.microsoft.com/playwright/python:v1.47.0

WORKDIR /app

COPY requirements.txt ./
RUN pip install --no-cache-dir -r requirements.txt

COPY run_audit.py ./
COPY src/ ./src/
COPY templates/ ./templates/
COPY config/ ./config/
COPY web/__init__.py ./web/__init__.py
COPY web/backend/ ./web/backend/
COPY --from=frontend-build /frontend/dist/ ./web/frontend/dist/

RUN mkdir -p /app/reports

EXPOSE 8000
HEALTHCHECK --interval=30s --timeout=5s --start-period=15s --retries=3 CMD python -c "from urllib.request import urlopen; urlopen('http://127.0.0.1:8000/health', timeout=3)"
CMD ["uvicorn", "web.backend.main:app", "--host", "0.0.0.0", "--port", "8000", "--proxy-headers"]
