FROM ghcr.io/astral-sh/uv:python3.12-bookworm-slim

WORKDIR /code

# Install packages before copying the code. Docker reuses this step until the
# packages change, so most builds take seconds.
COPY pyproject.toml uv.lock ./
RUN uv sync --frozen --no-dev --no-cache

COPY app ./app

# Don't run as root inside the container.
RUN useradd worker
USER worker

ENV PATH="/code/.venv/bin:$PATH"
CMD ["flask", "--app", "app", "flush-clicks", "--every", "60"]
