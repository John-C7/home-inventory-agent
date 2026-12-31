# lastseen for several homes (spec 065). Build it from the top of the repository: docker build -f deploy/Dockerfile -t lastseen .
FROM node:22-slim AS web
WORKDIR /web
COPY web/package.json web/package-lock.json ./
RUN npm ci --no-audit --no-fund
COPY web/ ./
RUN npm run build

FROM python:3.13-slim-trixie
COPY --from=ghcr.io/astral-sh/uv:0.9 /uv /usr/local/bin/uv
RUN apt-get update && apt-get install -y --no-install-recommends git && rm -rf /var/lib/apt/lists/* \
  && useradd --system --uid 10001 --create-home lastseen && install -d -o lastseen -g lastseen -m 700 /data
WORKDIR /app/backend
ENV UV_COMPILE_BYTECODE=1 UV_LINK_MODE=copy UV_PYTHON_DOWNLOADS=never
COPY backend/pyproject.toml backend/uv.lock ./
RUN uv sync --locked --no-dev --no-install-project
COPY backend/lastseen ./lastseen
RUN uv sync --locked --no-dev
COPY --from=web /web/dist /app/web/dist
ENV PATH=/app/backend/.venv/bin:$PATH LASTSEEN_HOST_DATA=/data PYTHONUNBUFFERED=1
USER lastseen
VOLUME /data
EXPOSE 8000
HEALTHCHECK --interval=30s --timeout=5s --start-period=20s CMD ["python", "-c", "import urllib.request; urllib.request.urlopen('http://127.0.0.1:8000/api/health', timeout=4)"]
CMD ["lastseen", "host", "serve", "--listen", "0.0.0.0", "--port", "8000"]
