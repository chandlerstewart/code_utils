import pytest
from pydantic import BaseModel
from starlette.requests import Request

from backendkit import BackendKit, Endpoint, EndpointCallError, ForbiddenError, UnauthorizedError

kit = BackendKit()


class Req(BaseModel):
    value: int = 0


class Res(BaseModel):
    value: int


# --- Hook ordering ---

call_log: list[str] = []


@kit.endpoint("/hook-order")
class HookOrderEndpoint(Endpoint[Req, Res]):
    async def authenticate(self) -> None:
        call_log.append("authenticate")

    async def before_handle(self, request: Req) -> None:
        call_log.append("before_handle")

    async def handle(self, request: Req) -> Res:
        call_log.append("handle")
        return Res(value=request.value)

    async def after_handle(self, request: Req, response: Res) -> Res:
        call_log.append("after_handle")
        return response


async def test_hooks_called_in_order():
    call_log.clear()
    await HookOrderEndpoint.call(Req())
    assert call_log == ["authenticate", "before_handle", "handle", "after_handle"]


async def test_all_hooks_called_on_every_request():
    call_log.clear()
    await HookOrderEndpoint.call(Req())
    await HookOrderEndpoint.call(Req())
    assert call_log.count("authenticate") == 2
    assert call_log.count("handle") == 2
    assert call_log.count("after_handle") == 2


# --- authenticate() blocks the request ---

@kit.endpoint("/auth-guard")
class AuthGuardEndpoint(Endpoint[Req, Res]):
    async def authenticate(self) -> None:
        token = self.context.headers.get("authorization", "")
        if not token:
            raise UnauthorizedError()

    async def handle(self, request: Req) -> Res:
        return Res(value=42)


async def test_authenticate_blocks_without_token():
    with pytest.raises(EndpointCallError) as exc_info:
        await AuthGuardEndpoint.call(Req())
    assert exc_info.value.status_code == 401


async def test_authenticate_passes_with_token():
    result = await AuthGuardEndpoint.call(
        Req(), headers={"authorization": "Bearer valid"}
    )
    assert result.value == 42


# --- authenticate() can be shared via inheritance ---

class BaseAuthEndpoint(Endpoint[Req, Res]):
    async def authenticate(self) -> None:
        if not self.context.headers.get("x-api-key"):
            raise ForbiddenError("API key required")


@kit.endpoint("/inherited-auth")
class InheritedAuthEndpoint(BaseAuthEndpoint):
    async def handle(self, request: Req) -> Res:
        return Res(value=request.value)


async def test_inherited_auth_blocks():
    with pytest.raises(EndpointCallError) as exc_info:
        await InheritedAuthEndpoint.call(Req(value=1))
    assert exc_info.value.status_code == 403


async def test_inherited_auth_passes():
    result = await InheritedAuthEndpoint.call(
        Req(value=7), headers={"x-api-key": "secret"}
    )
    assert result.value == 7


# --- before_handle() can modify state ---

@kit.endpoint("/before-hook")
class BeforeHookEndpoint(Endpoint[Req, Res]):
    def __init__(self):
        self.multiplier = 1

    async def before_handle(self, request: Req) -> None:
        self.multiplier = 10

    async def handle(self, request: Req) -> Res:
        return Res(value=request.value * self.multiplier)


async def test_before_handle_sets_instance_state():
    result = await BeforeHookEndpoint.call(Req(value=5))
    assert result.value == 50


# --- after_handle() can modify the response ---

@kit.endpoint("/after-hook")
class AfterHookEndpoint(Endpoint[Req, Res]):
    async def handle(self, request: Req) -> Res:
        return Res(value=request.value)

    async def after_handle(self, request: Req, response: Res) -> Res:
        return Res(value=response.value * 2)


async def test_after_handle_modifies_response():
    result = await AfterHookEndpoint.call(Req(value=3))
    assert result.value == 6


# --- Middleware ---

middleware_log: list[str] = []


@kit.middleware
async def tracking_middleware(request: Request, call_next):
    middleware_log.append(request.url.path)
    return await call_next(request)


async def test_middleware_is_called():
    middleware_log.clear()
    await HookOrderEndpoint.call(Req())
    assert len(middleware_log) == 1


async def test_middleware_sees_correct_path():
    middleware_log.clear()
    await HookOrderEndpoint.call(Req())
    assert middleware_log[0] == "/hook-order"
