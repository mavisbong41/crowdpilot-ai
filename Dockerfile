FROM node:22-bookworm-slim AS ui
WORKDIR /ui
COPY frontend/package.json frontend/package-lock.json ./
RUN npm ci --ignore-scripts --no-audit --no-fund
COPY frontend/ ./
ENV VITE_PLANNING_ONLY=true
RUN npm run build

FROM python:3.12-slim
WORKDIR /app
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 PLANNING_DB=/data/planning.sqlite3 PLANNING_DEMO_DB=/data/sandbox.sqlite3
RUN pip install --no-cache-dir fastapi==0.168.0 uvicorn==0.56.0 pydantic==2.14.4 \
    && mkdir -p /data && chown 10001:10001 /data
COPY backend/planning/ ./planning/
COPY backend/container_app.py ./
COPY --from=ui /ui/dist ./static
USER 10001:10001
EXPOSE 8000
CMD ["python", "-m", "uvicorn", "container_app:app", "--host", "0.0.0.0", "--port", "8000", "--no-access-log"]
