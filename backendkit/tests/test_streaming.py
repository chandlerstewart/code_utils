import pytest
from pydantic import BaseModel

from backendkit import BackendKit, EndpointCallError, StreamingEndpoint, UnauthorizedError

kit = BackendKit()


class CountRequest(BaseModel):
    n: int = 3


@kit.endpoint("/count-stream")
class CountStreamEndpoint(StreamingEndpoint[CountRequest]):
    async def stream(self, request: CountRequest):
        for i in range(request.n):
            yield str(i)


class WordRequest(BaseModel):
    words: list[str]


@kit.endpoint("/words-stream")
class WordStreamEndpoint(StreamingEndpoint[WordRequest]):
    async def stream(self, request: WordRequest):
        for word in request.words:
            yield word


@kit.endpoint("/auth-stream")
class AuthStreamEndpoint(StreamingEndpoint[CountRequest]):
    async def authenticate(self) -> None:
        if not self.context.headers.get("authorization"):
            raise UnauthorizedError()

    async def stream(self, request: CountRequest):
        yield "secret"


bg_stream_log: list[str] = []


@kit.endpoint("/bg-stream")
class BgStreamEndpoint(StreamingEndpoint[CountRequest]):
    async def stream(self, request: CountRequest):
        self.add_background_task(bg_stream_log.append, "bg-ran")
        yield "done"


# --- Tests ---

async def test_stream_yields_chunks():
    chunks = []
    async for chunk in CountStreamEndpoint.stream_call(CountRequest(n=3)):
        chunks.append(chunk)
    assert chunks == ["0", "1", "2"]


async def test_stream_custom_count():
    chunks = []
    async for chunk in CountStreamEndpoint.stream_call(CountRequest(n=5)):
        chunks.append(chunk)
    assert len(chunks) == 5


async def test_stream_zero_chunks():
    chunks = []
    async for chunk in CountStreamEndpoint.stream_call(CountRequest(n=0)):
        chunks.append(chunk)
    assert chunks == []


async def test_stream_words():
    chunks = []
    async for chunk in WordStreamEndpoint.stream_call(
        WordRequest(words=["hello", "world"])
    ):
        chunks.append(chunk)
    assert chunks == ["hello", "world"]


async def test_stream_auth_blocks_without_token():
    with pytest.raises(EndpointCallError) as exc_info:
        async for _ in AuthStreamEndpoint.stream_call(CountRequest()):
            pass
    assert exc_info.value.status_code == 401


async def test_stream_auth_passes_with_token():
    chunks = []
    async for chunk in AuthStreamEndpoint.stream_call(
        CountRequest(), headers={"authorization": "Bearer token"}
    ):
        chunks.append(chunk)
    assert chunks == ["secret"]


async def test_stream_background_task_runs():
    bg_stream_log.clear()
    async for _ in BgStreamEndpoint.stream_call(CountRequest(n=1)):
        pass
    assert "bg-ran" in bg_stream_log


async def test_stream_with_headers():
    chunks = []
    async for chunk in CountStreamEndpoint.stream_call(
        CountRequest(n=2), headers={"x-custom": "value"}
    ):
        chunks.append(chunk)
    assert chunks == ["0", "1"]
