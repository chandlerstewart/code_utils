import pytest
from backendkit import BackendKit, Endpoint, EndpointCallError, TooManyRequestsError
from backendkit.kit import _parse_rate, _RateLimiter
from pydantic import BaseModel


class Req(BaseModel):
    pass

class Res(BaseModel):
    count: int = 0


# --- _parse_rate ---

def test_parse_rate_minute():
    assert _parse_rate("10/minute") == (10, 60)

def test_parse_rate_second():
    assert _parse_rate("5/second") == (5, 1)

def test_parse_rate_hour():
    assert _parse_rate("100/hour") == (100, 3600)

def test_parse_rate_day():
    assert _parse_rate("1000/day") == (1000, 86400)

def test_parse_rate_invalid_period():
    with pytest.raises(ValueError, match="Invalid rate limit"):
        _parse_rate("10/week")

def test_parse_rate_invalid_format():
    with pytest.raises(ValueError):
        _parse_rate("no-slash")


# --- _RateLimiter ---

def test_rate_limiter_allows_under_limit():
    rl = _RateLimiter(limit=3, window_seconds=60)
    assert rl.is_allowed("key") is True
    assert rl.is_allowed("key") is True
    assert rl.is_allowed("key") is True

def test_rate_limiter_blocks_over_limit():
    rl = _RateLimiter(limit=2, window_seconds=60)
    rl.is_allowed("key")
    rl.is_allowed("key")
    assert rl.is_allowed("key") is False

def test_rate_limiter_different_keys_independent():
    rl = _RateLimiter(limit=1, window_seconds=60)
    assert rl.is_allowed("user:1") is True
    assert rl.is_allowed("user:2") is True
    assert rl.is_allowed("user:1") is False

def test_rate_limiter_window_expires(monkeypatch):
    import time
    rl = _RateLimiter(limit=1, window_seconds=1)
    rl.is_allowed("key")
    # Capture real monotonic before patching to avoid recursion
    real_monotonic = time.monotonic
    monkeypatch.setattr(time, "monotonic", lambda: real_monotonic() + 2)
    assert rl.is_allowed("key") is True


# --- endpoint rate_limit integration ---

kit = BackendKit()
call_count = 0

@kit.endpoint("/limited", rate_limit="3/minute")
class LimitedEndpoint(Endpoint[Req, Res]):
    async def handle(self, request: Req) -> Res:
        global call_count
        call_count += 1
        return Res(count=call_count)


async def test_rate_limited_endpoint_allows_under_limit():
    for _ in range(3):
        result = await LimitedEndpoint.call()
        assert isinstance(result, Res)


async def test_rate_limited_endpoint_blocks_over_limit():
    # The limiter is shared — exhaust the remaining quota then expect 429
    limited_kit = BackendKit()

    @limited_kit.endpoint("/tight", rate_limit="2/minute")
    class TightEndpoint(Endpoint[Req, Res]):
        async def handle(self, request: Req) -> Res:
            return Res()

    await TightEndpoint.call()
    await TightEndpoint.call()

    with pytest.raises(EndpointCallError) as exc_info:
        await TightEndpoint.call()
    assert exc_info.value.status_code == 429


async def test_rate_limit_invalid_string_raises_at_registration():
    kit2 = BackendKit()
    with pytest.raises(ValueError, match="Invalid rate limit"):
        @kit2.endpoint("/bad", rate_limit="10/fortnight")
        class BadEndpoint(Endpoint[Req, Res]):
            async def handle(self, request: Req) -> Res:
                return Res()


async def test_no_rate_limit_unrestricted():
    free_kit = BackendKit()

    @free_kit.endpoint("/free")
    class FreeEndpoint(Endpoint[Req, Res]):
        async def handle(self, request: Req) -> Res:
            return Res()

    for _ in range(10):
        result = await FreeEndpoint.call()
        assert isinstance(result, Res)
