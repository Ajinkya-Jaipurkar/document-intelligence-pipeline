# The digest pins the exact base image, so a rebuild cannot change it silently.
# Step 1: install the locked packages.
FROM python:3.11-slim-bookworm@sha256:239247b4474bd06f64928957080b8b3f0e6b889288c1d1c9cbe77ad489628254 AS build
RUN pip install --no-cache-dir uv==0.13.13
WORKDIR /app
ENV UV_COMPILE_BYTECODE=1 UV_LINK_MODE=copy UV_PYTHON_DOWNLOADS=never
# Dependencies first: this slow layer is reused until uv.lock changes.
COPY pyproject.toml uv.lock README.md ./
RUN uv sync --locked --no-dev --extra tracing --no-install-project
COPY src ./src
RUN uv sync --locked --no-dev --extra tracing --no-editable

# Step 2: a clean image with only Python and those packages. No uv, no build files.
FROM python:3.11-slim-bookworm@sha256:239247b4474bd06f64928957080b8b3f0e6b889288c1d1c9cbe77ad489628254
RUN useradd --create-home --uid 1000 app && install -d -o app /app/data
WORKDIR /app
COPY --from=build /app/.venv /app/.venv
ENV PATH="/app/.venv/bin:$PATH" PYTHONUNBUFFERED=1
USER app
EXPOSE 8000
HEALTHCHECK --interval=30s --start-period=10s --start-interval=1s CMD \
    ["python", "-c", "import urllib.request as u; u.urlopen('http://localhost:8000/health', timeout=3)"]
CMD ["uvicorn", "contract_pipeline.api:create_app", "--factory", "--host", "0.0.0.0"]
