from fastapi.testclient import TestClient

from app.config import Settings
from app.main import create_app
from tests.fakes import FakePredictor

URL = "/api/analyses"


def make_client(upload_dir, tmp_path, **settings):
    app = create_app(
        Settings(
            temp_dir=upload_dir,
            frontend_dist=tmp_path / "no-frontend-build",
            **settings,
        ),
        predictor=FakePredictor(),
    )
    return TestClient(app)


def upload(client, video_file, headers=None):
    files = {"video": (video_file.name, video_file.read_bytes(), "video/mp4")}
    return client.post(URL, files=files, headers=headers)


def test_uploads_over_the_limit_get_429(upload_dir, tmp_path, video_file):
    client = make_client(upload_dir, tmp_path, rate_limit_uploads=2)

    assert upload(client, video_file).status_code == 201
    assert upload(client, video_file).status_code == 201
    response = upload(client, video_file)

    assert response.status_code == 429
    assert response.json() == {
        "error": {
            "code": "RATE_LIMITED",
            "message": "Too many uploads. Please wait a few minutes and try again.",
        }
    }
    assert int(response.headers["retry-after"]) > 0
    # The refused upload never reached the route, so nothing was written
    assert list(upload_dir.iterdir()) == []


def test_other_requests_are_not_limited(upload_dir, tmp_path, video_file):
    client = make_client(upload_dir, tmp_path, rate_limit_uploads=1)
    upload(client, video_file)

    for _ in range(5):
        assert client.get("/api/health").status_code == 200


def test_clients_behind_the_proxy_are_limited_separately(
    upload_dir, tmp_path, video_file
):
    client = make_client(
        upload_dir, tmp_path, rate_limit_uploads=1, trusted_proxy_hops=1
    )

    first = {"X-Forwarded-For": "1.1.1.1"}
    second = {"X-Forwarded-For": "2.2.2.2"}

    assert upload(client, video_file, first).status_code == 201
    assert upload(client, video_file, second).status_code == 201
    assert upload(client, video_file, first).status_code == 429


def test_zero_turns_the_limit_off(upload_dir, tmp_path, video_file):
    client = make_client(upload_dir, tmp_path, rate_limit_uploads=0)

    for _ in range(5):
        assert upload(client, video_file).status_code == 201


def test_degraded_mode_answers_503_not_429(upload_dir, tmp_path, video_file):
    app = create_app(
        Settings(
            checkpoint_path=tmp_path / "missing.pt",
            temp_dir=upload_dir,
            rate_limit_uploads=1,
        )
    )
    client = TestClient(app)

    for _ in range(3):
        assert upload(client, video_file).status_code == 503
