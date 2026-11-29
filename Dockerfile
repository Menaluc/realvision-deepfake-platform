# RealVision: one image with the API and the built frontend.
# Runs as a non-root user (uid 1000) on port 7860.

# --- 1. Build the frontend ---
FROM node:22-slim AS frontend

WORKDIR /build/frontend
COPY frontend/package.json frontend/package-lock.json ./
RUN npm ci
COPY frontend/ ./
RUN npm run build


# --- 2. The app ---
FROM python:3.11-slim

COPY --from=ghcr.io/astral-sh/uv:0.12.4 /uv /bin/uv

# Everything the app writes (uploads in temp, the downloaded checkpoint in
# ~/.cache) must belong to this user
RUN useradd --create-home --uid 1000 user
USER user
ENV HOME=/home/user
WORKDIR /home/user/app

# Dependencies first, so code changes don't reinstall PyTorch. The lock
# resolves torch from the CPU-only index on Linux (see pyproject.toml).
ENV UV_COMPILE_BYTECODE=1 \
    UV_LINK_MODE=copy \
    UV_PYTHON_DOWNLOADS=never
COPY --chown=user backend/pyproject.toml backend/uv.lock backend/
RUN cd backend && uv sync --frozen --no-dev --no-install-project

COPY --chown=user backend/app backend/app
COPY --chown=user --from=frontend /build/frontend/dist frontend/dist

ENV PATH="/home/user/app/backend/.venv/bin:$PATH" \
    PYTHONUNBUFFERED=1

# No checkpoint in the image: set REALVISION_HF_MODEL_REPO (and HF_TOKEN for
# a private repo), or mount a file at
# /home/user/app/backend/models/baseline_best.pt

WORKDIR /home/user/app/backend
EXPOSE 7860
# One worker: analyses live in an in-memory cache
CMD ["uvicorn", "app.main:create_app", "--factory", "--host", "0.0.0.0", "--port", "7860"]
