"""App settings, read once from the environment (prefix REALVISION_)."""

import os
from dataclasses import dataclass
from pathlib import Path

# backend/, so the default checkpoint path works from any working directory
BACKEND_DIR = Path(__file__).resolve().parents[1]

ENV_PREFIX = "REALVISION_"


@dataclass(frozen=True)
class Settings:
    checkpoint_path: Path = BACKEND_DIR / "models" / "baseline_best.pt"
    # "cpu" unless CUDA is configured explicitly
    device: str = "cpu"
    cache_max_entries: int = 20
    cache_ttl_seconds: float = 30 * 60
    # 20 MB, counted as MiB; frontend/src/constants/upload.ts checks the same number
    max_upload_bytes: int = 20 * 1024 * 1024
    # Where uploads are written while they are checked; None = system temp
    temp_dir: Path | None = None
    # The built frontend (npm run build), served at "/" when it exists
    frontend_dist: Path = BACKEND_DIR.parent / "frontend" / "dist"
    # Hugging Face model repo to download the checkpoint from when
    # checkpoint_path does not exist; None = never download. A private repo
    # needs a read token in HF_TOKEN, which huggingface_hub reads itself.
    hf_model_repo: str | None = None
    hf_model_filename: str = "baseline_best.pt"
    # Uploads (POST /api/analyses) allowed per client IP in each window;
    # 0 turns the limit off
    rate_limit_uploads: int = 10
    rate_limit_window_seconds: float = 10 * 60
    # Reverse proxies in front of the app that append to X-Forwarded-For.
    # 0 = use the connection's address (local runs). Behind N proxies the
    # client is the Nth address from the right: entries further left were
    # sent by the client and can be forged.
    trusted_proxy_hops: int = 0

    @classmethod
    def from_env(cls) -> "Settings":
        defaults = cls()

        # An unset variable keeps its default. A value that can't be parsed
        # raises, so a misconfigured deploy fails at startup instead of
        # running with a setting nobody chose.
        def read(name, default, parse):
            value = os.environ.get(ENV_PREFIX + name)
            return default if value is None else parse(value)

        return cls(
            checkpoint_path=read("CHECKPOINT_PATH", defaults.checkpoint_path, Path),
            device=read("DEVICE", defaults.device, str),
            cache_max_entries=read(
                "CACHE_MAX_ENTRIES", defaults.cache_max_entries, int
            ),
            cache_ttl_seconds=read(
                "CACHE_TTL_SECONDS", defaults.cache_ttl_seconds, float
            ),
            max_upload_bytes=read("MAX_UPLOAD_BYTES", defaults.max_upload_bytes, int),
            temp_dir=read("TEMP_DIR", defaults.temp_dir, Path),
            frontend_dist=read("FRONTEND_DIST", defaults.frontend_dist, Path),
            hf_model_repo=read("HF_MODEL_REPO", defaults.hf_model_repo, str),
            hf_model_filename=read(
                "HF_MODEL_FILENAME", defaults.hf_model_filename, str
            ),
            rate_limit_uploads=read(
                "RATE_LIMIT_UPLOADS", defaults.rate_limit_uploads, int
            ),
            rate_limit_window_seconds=read(
                "RATE_LIMIT_WINDOW_SECONDS", defaults.rate_limit_window_seconds, float
            ),
            trusted_proxy_hops=read(
                "TRUSTED_PROXY_HOPS", defaults.trusted_proxy_hops, int
            ),
        )
