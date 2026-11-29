import pytest

from app.api.rate_limit import RateLimiter, client_ip


class FakeClock:
    def __init__(self):
        self.now = 1000.0

    def __call__(self):
        return self.now


@pytest.fixture
def clock():
    return FakeClock()


# --- RateLimiter ---


def test_allows_up_to_the_limit_then_refuses(clock):
    limiter = RateLimiter(limit=3, window_seconds=60, clock=clock)

    assert [limiter.hit("a") for _ in range(3)] == [None, None, None]
    assert limiter.hit("a") == pytest.approx(60)


def test_retry_after_counts_from_the_oldest_hit(clock):
    limiter = RateLimiter(limit=2, window_seconds=60, clock=clock)
    limiter.hit("a")
    clock.now += 20
    limiter.hit("a")
    clock.now += 10

    # The first hit leaves the window 60 s after it was made: 30 s from now
    assert limiter.hit("a") == pytest.approx(30)


def test_allows_again_once_the_oldest_hit_leaves_the_window(clock):
    limiter = RateLimiter(limit=1, window_seconds=60, clock=clock)
    limiter.hit("a")

    clock.now += 60

    assert limiter.hit("a") is None


def test_refused_hits_are_not_counted(clock):
    limiter = RateLimiter(limit=1, window_seconds=60, clock=clock)
    limiter.hit("a")
    for _ in range(5):
        clock.now += 1
        limiter.hit("a")

    # Only the first hit counts, so the window frees 60 s after it
    clock.now = 1060
    assert limiter.hit("a") is None


def test_keys_are_limited_separately(clock):
    limiter = RateLimiter(limit=1, window_seconds=60, clock=clock)
    limiter.hit("a")

    assert limiter.hit("b") is None
    assert limiter.hit("a") is not None


def test_forgets_clients_whose_hits_left_the_window(clock):
    limiter = RateLimiter(limit=5, window_seconds=60, clock=clock)
    limiter.hit("a")
    limiter.hit("b")

    clock.now += 61
    limiter.hit("c")

    assert set(limiter._hits) == {"c"}


# --- client_ip ---


def scope(client=("10.0.0.1", 1234), forwarded=()):
    headers = [(b"x-forwarded-for", value.encode()) for value in forwarded]
    return {"client": client, "headers": headers}


def test_without_trusted_proxies_uses_the_connection_address():
    assert client_ip(scope(forwarded=["1.2.3.4"]), trusted_proxy_hops=0) == "10.0.0.1"


def test_one_proxy_uses_the_entry_it_appended():
    # "6.6.6.6" was sent by the client itself, so it can't be trusted
    request = scope(forwarded=["6.6.6.6, 1.2.3.4"])

    assert client_ip(request, trusted_proxy_hops=1) == "1.2.3.4"


def test_two_proxies_use_the_second_entry_from_the_right():
    request = scope(forwarded=["6.6.6.6, 1.2.3.4, 172.16.0.9"])

    assert client_ip(request, trusted_proxy_hops=2) == "1.2.3.4"


def test_repeated_headers_are_read_as_one_list():
    request = scope(forwarded=["6.6.6.6", "1.2.3.4"])

    assert client_ip(request, trusted_proxy_hops=1) == "1.2.3.4"


def test_fewer_entries_than_proxies_uses_the_leftmost():
    assert client_ip(scope(forwarded=["1.2.3.4"]), trusted_proxy_hops=2) == "1.2.3.4"


def test_missing_header_falls_back_to_the_connection_address():
    assert client_ip(scope(), trusted_proxy_hops=1) == "10.0.0.1"


def test_no_address_at_all():
    assert client_ip(scope(client=None), trusted_proxy_hops=0) == "unknown"
