ARG NODE_BASE=node:24-bookworm-slim
ARG PYTHON_BASE=python:3.12-slim-bookworm
FROM ${NODE_BASE} AS node-app
WORKDIR /app
COPY simulator/package.json simulator/package-lock.json ./simulator/
RUN npm --prefix simulator ci --no-audit --no-fund
COPY simulator ./simulator
COPY dashboard ./dashboard
COPY shared ./shared
COPY simulation ./simulation
COPY mqtt ./mqtt
COPY macos ./macos
COPY package.json ./
ENV SMARTBIN_BIND_HOST=0.0.0.0
CMD ["node", "dashboard/server.mjs"]

FROM ${PYTHON_BASE} AS python-app
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1
WORKDIR /app/history
COPY history ./
COPY ontology /app/ontology
COPY profiles /app/profiles
CMD ["python", "-m", "twin_history", "serve", "--host", "0.0.0.0"]

FROM ${PYTHON_BASE} AS backend-app
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1
WORKDIR /app
COPY backend/requirements.txt ./backend/requirements.txt
RUN python -m pip install --no-cache-dir -r backend/requirements.txt
COPY backend/app.py backend/bins.yaml backend/__init__.py ./backend/
CMD ["python", "-m", "uvicorn", "backend.app:app", "--host", "0.0.0.0", "--port", "4324"]

FROM ${NODE_BASE} AS industrial-config
WORKDIR /app
COPY dashboard/public/warehouse-seed.mjs ./dashboard/public/
COPY deploy/laptop/warehouse-config.mjs ./deploy/laptop/
RUN node deploy/laptop/warehouse-config.mjs /app/industrial-bins.json

FROM backend-app AS industrial-backend
COPY --from=industrial-config /app/industrial-bins.json ./backend/industrial-bins.json
ENV SMARTBIN_CONFIG=/app/backend/industrial-bins.json
CMD ["python", "-m", "uvicorn", "backend.app:app", "--host", "0.0.0.0", "--port", "4324", "--no-access-log"]
