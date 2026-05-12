import pytest
from pydantic import BaseModel

from backendkit import (
    BackendKit,
    BadRequestError,
    ConflictError,
    Endpoint,
    EndpointCallError,
    EndpointConfigError,
    RequestContext,
    ForbiddenError,
    NotFoundError,
    UnauthorizedError,
    UnprocessableError,
)

kit = BackendKit()


class SumRequest(BaseModel):
    a: float
    b: float


class SumResponse(BaseModel):
    result: float


@kit.endpoint("/sum")
class SumEndpoint(Endpoint[SumRequest, SumResponse]):
    async def handle(self, request: SumRequest) -> SumResponse:
        return SumResponse(result=request.a + request.b)


class EchoRequest(BaseModel):
    message: str


class EchoResponse(BaseModel):
    message: str


@kit.endpoint("/echo", method="GET")
class EchoEndpoint(Endpoint[EchoRequest, EchoResponse]):
    async def handle(self, request: EchoRequest) -> EchoResponse:
        return EchoResponse(message=request.message)


class ItemRequest(BaseModel):
    item_id: int


class ItemResponse(BaseModel):
    item_id: int


@kit.endpoint("/items")
class ItemEndpoint(Endpoint[ItemRequest, ItemResponse]):
    async def handle(self, request: ItemRequest) -> ItemResponse:
        if request.item_id == 0:
            raise NotFoundError("Item not found")
        if request.item_id < 0:
            raise BadRequestError("item_id must be positive")
        if request.item_id == 999:
            raise UnauthorizedError()
        if request.item_id == 998:
            raise ForbiddenError()
        if request.item_id == 997:
            raise ConflictError("Item already exists")
        if request.item_id == 996:
            raise UnprocessableError()
        return ItemResponse(item_id=request.item_id)


class DomainRequest(BaseModel):
    value: str


class DomainResponse(BaseModel):
    value: str


@kit.endpoint("/domain")
class DomainEndpoint(Endpoint[DomainRequest, DomainResponse]):
    async def handle(self, request: DomainRequest) -> DomainResponse:
        if request.value == "boom":
            raise ValueError("something went wrong")
        return DomainResponse(value=request.value)


kit.exception(ValueError, status_code=400, detail=lambda e: str(e))


# --- existing tests ---

async def test_sum_local():
    result = await SumEndpoint.call(SumRequest(a=3, b=4))
    assert result.result == 7.0


async def test_sum_explicit_local_mode():
    result = await SumEndpoint.call(SumRequest(a=1, b=2), mode="local")
    assert result.result == 3.0


async def test_sum_returns_correct_type():
    result = await SumEndpoint.call(SumRequest(a=0, b=0))
    assert isinstance(result, SumResponse)


async def test_echo_get_local():
    result = await EchoEndpoint.call(EchoRequest(message="hello"))
    assert result.message == "hello"


async def test_unregistered_endpoint_raises():
    class OrphanRequest(BaseModel):
        x: int

    class OrphanResponse(BaseModel):
        y: int

    class OrphanEndpoint(Endpoint[OrphanRequest, OrphanResponse]):
        async def handle(self, request: OrphanRequest) -> OrphanResponse:
            return OrphanResponse(y=request.x)

    with pytest.raises(EndpointConfigError, match="not registered"):
        await OrphanEndpoint.call(OrphanRequest(x=1))


async def test_remote_mode_no_base_url_raises():
    with pytest.raises(EndpointConfigError, match="base_url"):
        await SumEndpoint.call(SumRequest(a=1, b=2), mode="remote")


async def test_remote_mode_base_url_override():
    with pytest.raises(Exception) as exc_info:
        await SumEndpoint.call(
            SumRequest(a=1, b=2),
            mode="remote",
            base_url="http://localhost:19999",
        )
    assert not isinstance(exc_info.value, EndpointConfigError)


# --- EndpointError subclass tests ---

async def test_not_found_raises_404():
    with pytest.raises(EndpointCallError) as exc_info:
        await ItemEndpoint.call(ItemRequest(item_id=0))
    assert exc_info.value.status_code == 404
    assert exc_info.value.detail == "Item not found"


async def test_bad_request_raises_400():
    with pytest.raises(EndpointCallError) as exc_info:
        await ItemEndpoint.call(ItemRequest(item_id=-1))
    assert exc_info.value.status_code == 400


async def test_unauthorized_raises_401():
    with pytest.raises(EndpointCallError) as exc_info:
        await ItemEndpoint.call(ItemRequest(item_id=999))
    assert exc_info.value.status_code == 401


async def test_forbidden_raises_403():
    with pytest.raises(EndpointCallError) as exc_info:
        await ItemEndpoint.call(ItemRequest(item_id=998))
    assert exc_info.value.status_code == 403


async def test_conflict_raises_409():
    with pytest.raises(EndpointCallError) as exc_info:
        await ItemEndpoint.call(ItemRequest(item_id=997))
    assert exc_info.value.status_code == 409


async def test_unprocessable_raises_422():
    with pytest.raises(EndpointCallError) as exc_info:
        await ItemEndpoint.call(ItemRequest(item_id=996))
    assert exc_info.value.status_code == 422


async def test_happy_path_not_affected():
    result = await ItemEndpoint.call(ItemRequest(item_id=42))
    assert result.item_id == 42


# --- kit.exception() mapping tests ---

async def test_mapped_exception_static_detail():
    with pytest.raises(EndpointCallError) as exc_info:
        await DomainEndpoint.call(DomainRequest(value="boom"))
    assert exc_info.value.status_code == 400
    assert exc_info.value.detail == "something went wrong"


async def test_mapped_exception_happy_path():
    result = await DomainEndpoint.call(DomainRequest(value="hello"))
    assert result.value == "hello"


# --- RequestContext tests ---

class CtxRequest(BaseModel):
    pass


class CtxResponse(BaseModel):
    auth_header: str
    method: str


@kit.endpoint("/ctx")
class CtxEndpoint(Endpoint[CtxRequest, CtxResponse]):
    async def handle(self, request: CtxRequest) -> CtxResponse:
        assert isinstance(self.context, RequestContext)
        return CtxResponse(
            auth_header=self.context.headers.get("authorization", "none"),
            method=self.context.method,
        )


async def test_context_is_populated():
    result = await CtxEndpoint.call(CtxRequest())
    assert result.method == "POST"


async def test_context_custom_header_received():
    result = await CtxEndpoint.call(
        CtxRequest(),
        headers={"authorization": "Bearer abc123"},
    )
    assert result.auth_header == "Bearer abc123"


async def test_context_no_auth_header_defaults():
    result = await CtxEndpoint.call(CtxRequest())
    assert result.auth_header == "none"


async def test_context_header_case_insensitive():
    result = await CtxEndpoint.call(
        CtxRequest(),
        headers={"Authorization": "Bearer upper"},
    )
    assert result.auth_header == "Bearer upper"
