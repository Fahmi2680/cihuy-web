# syntax=docker/dockerfile:1
# Production image: build the React SPA, then run the stdlib Python server
# (static files + same-origin /api) on the Railway-provided PORT.

FROM node:22.12.0-alpine AS frontend-build
WORKDIR /app/frontend
COPY frontend/package.json frontend/package-lock.json ./
RUN npm ci
COPY frontend/ ./
RUN npm run build

FROM python:3.12.8-slim AS runtime
ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    CIHUY_DEV_MODE=false \
    CIHUY_TEST_MODE=false \
    CIHUY_DATA_ROOT=/data \
    PATH="/opt/venv/bin:$PATH"

WORKDIR /app

RUN python -m venv /opt/venv
COPY backend/requirements.txt /app/backend/requirements.txt
RUN /opt/venv/bin/pip install --no-cache-dir --upgrade pip \
    && /opt/venv/bin/pip install --no-cache-dir -r /app/backend/requirements.txt

COPY backend /app/backend
# Defense in depth: test/fixture modules must never enter the runtime image.
RUN test -z "$(find /app/backend -type f \( -name 'test_*.py' -o -name '*_test.py' \) -print)" \
    && test ! -e /app/backend/requirements-test.txt
COPY --from=frontend-build /app/frontend/dist /app/frontend/dist
# f8.pdf references this asset directly; keep the PDF logo available in runtime.
COPY frontend/src/assets/logo.jpg /app/frontend/src/assets/logo.jpg
COPY docker/entrypoint.sh /app/entrypoint.sh
RUN chmod +x /app/entrypoint.sh

EXPOSE 8080

ENTRYPOINT ["/app/entrypoint.sh"]