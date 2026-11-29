"""Finds the model checkpoint, downloading it from Hugging Face if configured.

A local file always wins, so development and tests never touch the network.
The deployment has no checkpoint in its image: it sets
REALVISION_HF_MODEL_REPO (and HF_TOKEN for a private repo) and the file is
downloaded once at startup into the Hugging Face cache.
"""

import logging
from collections.abc import Callable
from pathlib import Path

from app.config import Settings

logger = logging.getLogger(__name__)


def download_from_hub(repo_id: str, filename: str) -> Path:
    # Imported here, so the dependency is only touched when a download is
    # actually configured
    from huggingface_hub import hf_hub_download

    # The token comes from HF_TOKEN; huggingface_hub reads it itself, so it
    # never passes through the app's settings or logs
    return Path(hf_hub_download(repo_id=repo_id, filename=filename))


def resolve_checkpoint(
    settings: Settings,
    download: Callable[[str, str], Path] = download_from_hub,
) -> Path:
    """The path to load the model from.

    Never raises: if the download fails, the reason is logged and the local
    path is returned, so loading it fails and the app starts degraded with
    the usual "checkpoint missing" reason.
    """
    local = settings.checkpoint_path

    if local.is_file() or settings.hf_model_repo is None:
        return local

    repo, filename = settings.hf_model_repo, settings.hf_model_filename
    logger.info("No checkpoint at %s; downloading %s from %s", local, filename, repo)

    try:
        return download(repo, filename)
    except Exception as error:  # noqa: BLE001
        # Any failure (network, missing token, wrong repo) means degraded,
        # never a crash at startup
        logger.warning(
            "Could not download %s from %s: %s: %s",
            filename,
            repo,
            type(error).__name__,
            error,
        )
        return local
