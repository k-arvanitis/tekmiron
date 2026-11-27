FROM python:3.11-slim

# libraries docling / opencv need at runtime
# libreoffice-*: renders PowerPoint and Word originals to PDF for the page viewer
RUN apt-get update && apt-get install -y --no-install-recommends libgl1 libglib2.0-0 \
    libreoffice-impress libreoffice-writer fonts-liberation \
    && rm -rf /var/lib/apt/lists/*

COPY --from=ghcr.io/astral-sh/uv:0.9.24 /uv /usr/local/bin/uv
ENV UV_COMPILE_BYTECODE=1 UV_LINK_MODE=copy UV_NO_CACHE=1 HF_HOME=/models PATH="/app/.venv/bin:$PATH"

WORKDIR /app

# Dependencies first: cached until pyproject.toml or uv.lock change.
# The lock pins the CUDA torch (several GB of nvidia-* packages). By default the container
# has no GPU, so install everything from the lock except torch, then torch from the CPU index.
# --build-arg TORCH=cuda (docker-compose.gpu.yml) keeps the locked CUDA packages instead.
ARG TORCH=cpu
COPY pyproject.toml uv.lock ./
RUN uv export --frozen --no-dev --no-emit-project --no-hashes -o requirements.txt \
    && if [ "$TORCH" = cuda ]; then cp requirements.txt rest.txt; \
       else grep -vE '^(torch|torchvision|triton|nvidia-)' requirements.txt > rest.txt; fi \
    && uv venv \
    && uv pip install --no-deps -r rest.txt \
    && if [ "$TORCH" = cpu ]; then uv pip install --no-deps --index-url https://download.pytorch.org/whl/cpu \
        $(grep -E '^(torch|torchvision)==' requirements.txt); fi

COPY README.md ./
COPY src ./src
RUN uv pip install --no-deps -e .

ARG APP_UID=1000
RUN useradd -m -u $APP_UID app && mkdir -p /models /app/data && chown -R app /models /app/data
USER app

EXPOSE 8011
CMD ["uvicorn", "tekmiron.api.app:app", "--host", "0.0.0.0", "--port", "8011"]
