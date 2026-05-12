import pytest
from pydantic import BaseModel

from backendkit import BackendKit, Endpoint


class Req(BaseModel):
    pass


class Res(BaseModel):
    ok: bool


def make_kit_with_endpoint():
    kit = BackendKit()

    @kit.endpoint("/probe")
    class ProbeEndpoint(Endpoint[Req, Res]):
        async def handle(self, request: Req) -> Res:
            return Res(ok=True)

    return kit, ProbeEndpoint


async def test_no_startup_falls_back_to_temporary_client():
    kit, ProbeEndpoint = make_kit_with_endpoint()
    assert kit._local_client is None
    result = await ProbeEndpoint.call(Req())
    assert result.ok is True
    assert kit._local_client is None  # still None — no side effect


async def test_startup_creates_local_client():
    kit, _ = make_kit_with_endpoint()
    await kit.startup()
    assert kit._local_client is not None
    await kit.shutdown()


async def test_shutdown_closes_local_client():
    kit, _ = make_kit_with_endpoint()
    await kit.startup()
    await kit.shutdown()
    assert kit._local_client is None


async def test_double_startup_is_safe():
    kit, _ = make_kit_with_endpoint()
    await kit.startup()
    client_first = kit._local_client
    await kit.startup()  # should be a no-op
    assert kit._local_client is client_first
    await kit.shutdown()


async def test_context_manager_starts_and_stops_client():
    kit, ProbeEndpoint = make_kit_with_endpoint()
    assert kit._local_client is None
    async with kit:
        assert kit._local_client is not None
        result = await ProbeEndpoint.call(Req())
        assert result.ok is True
    assert kit._local_client is None


async def test_persistent_client_calls_succeed():
    kit, ProbeEndpoint = make_kit_with_endpoint()
    async with kit:
        for _ in range(5):
            result = await ProbeEndpoint.call(Req())
            assert result.ok is True


async def test_fallback_still_works_after_shutdown():
    kit, ProbeEndpoint = make_kit_with_endpoint()
    async with kit:
        pass
    assert kit._local_client is None
    result = await ProbeEndpoint.call(Req())
    assert result.ok is True


async def test_no_remote_client_without_base_url():
    kit, _ = make_kit_with_endpoint()
    await kit.startup()
    assert kit._remote_client is None
    await kit.shutdown()


async def test_remote_client_created_with_base_url():
    kit = BackendKit(base_url="http://example.com")
    await kit.startup()
    assert kit._remote_client is not None
    await kit.shutdown()
    assert kit._remote_client is None
