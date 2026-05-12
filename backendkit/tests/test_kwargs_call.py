import pytest
from pydantic import BaseModel, ValidationError

from backendkit import BackendKit, Endpoint, StreamingEndpoint

kit = BackendKit()


class SumRequest(BaseModel):
    a: float
    b: float


class SumResponse(BaseModel):
    result: float


@kit.endpoint("/kwargs-sum")
class KwargsSumEndpoint(Endpoint[SumRequest, SumResponse]):
    async def handle(self, request: SumRequest) -> SumResponse:
        return SumResponse(result=request.a + request.b)


class EmptyRequest(BaseModel):
    pass


class EmptyResponse(BaseModel):
    ok: bool


@kit.endpoint("/kwargs-empty")
class KwargsEmptyEndpoint(Endpoint[EmptyRequest, EmptyResponse]):
    async def handle(self, request: EmptyRequest) -> EmptyResponse:
        return EmptyResponse(ok=True)


class CountRequest(BaseModel):
    n: int = 3


@kit.endpoint("/kwargs-stream")
class KwargsStreamEndpoint(StreamingEndpoint[CountRequest]):
    async def stream(self, request: CountRequest):
        for i in range(request.n):
            yield str(i)


# --- call() kwargs ---

async def test_call_with_kwargs():
    result = await KwargsSumEndpoint.call(a=1, b=2)
    assert result.result == 3.0


async def test_call_with_instance_unchanged():
    result = await KwargsSumEndpoint.call(SumRequest(a=3, b=4))
    assert result.result == 7.0


async def test_call_no_args_empty_model():
    result = await KwargsEmptyEndpoint.call()
    assert result.ok is True


async def test_call_kwargs_with_mode_override():
    result = await KwargsSumEndpoint.call(a=5, b=5, mode="local")
    assert result.result == 10.0


async def test_call_both_instance_and_kwargs_raises():
    with pytest.raises(TypeError, match="both a request instance and keyword arguments"):
        await KwargsSumEndpoint.call(SumRequest(a=1, b=2), a=1)


async def test_call_kwargs_invalid_field_raises():
    with pytest.raises(ValidationError):
        await KwargsSumEndpoint.call(a=1)  # missing b


# --- stream_call() kwargs ---

async def test_stream_call_with_kwargs():
    chunks = []
    async for chunk in KwargsStreamEndpoint.stream_call(n=2):
        chunks.append(chunk)
    assert chunks == ["0", "1"]


async def test_stream_call_with_instance_unchanged():
    chunks = []
    async for chunk in KwargsStreamEndpoint.stream_call(CountRequest(n=3)):
        chunks.append(chunk)
    assert chunks == ["0", "1", "2"]


async def test_stream_call_no_args_uses_defaults():
    chunks = []
    async for chunk in KwargsStreamEndpoint.stream_call():
        chunks.append(chunk)
    assert len(chunks) == 3  # default n=3


async def test_stream_call_both_raises():
    with pytest.raises(TypeError, match="both a request instance and keyword arguments"):
        async for _ in KwargsStreamEndpoint.stream_call(CountRequest(n=1), n=1):
            pass
