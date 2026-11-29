import logging

from app.checkpoint import resolve_checkpoint
from app.config import Settings


def fail_if_called(repo, filename):
    raise AssertionError("must not download")


def test_a_local_checkpoint_wins_over_the_hub(tmp_path):
    local = tmp_path / "model.pt"
    local.write_bytes(b"weights")
    settings = Settings(checkpoint_path=local, hf_model_repo="someone/model")

    assert resolve_checkpoint(settings, download=fail_if_called) == local


def test_without_a_repo_never_downloads(tmp_path):
    local = tmp_path / "missing.pt"

    assert resolve_checkpoint(Settings(checkpoint_path=local), fail_if_called) == local


def test_downloads_when_the_local_file_is_missing(tmp_path):
    downloaded = tmp_path / "cache" / "baseline_best.pt"
    calls = []

    def download(repo, filename):
        calls.append((repo, filename))
        return downloaded

    settings = Settings(
        checkpoint_path=tmp_path / "missing.pt", hf_model_repo="someone/model"
    )

    assert resolve_checkpoint(settings, download) == downloaded
    assert calls == [("someone/model", "baseline_best.pt")]


def test_a_failed_download_logs_and_returns_the_local_path(tmp_path, caplog):
    def download(repo, filename):
        raise OSError("401 Unauthorized")

    local = tmp_path / "missing.pt"
    settings = Settings(checkpoint_path=local, hf_model_repo="someone/model")

    with caplog.at_level(logging.WARNING):
        assert resolve_checkpoint(settings, download) == local

    assert "someone/model" in caplog.text
    assert "401 Unauthorized" in caplog.text
