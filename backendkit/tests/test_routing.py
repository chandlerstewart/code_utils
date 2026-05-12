from pydantic import BaseModel

from backendkit import BackendKit, Endpoint


class PingRequest(BaseModel):
    pass


class PingResponse(BaseModel):
    path: str


def make_ping_endpoint(kit: BackendKit, route: str) -> type:
    @kit.endpoint(route)
    class PingEndpoint(Endpoint[PingRequest, PingResponse]):
        async def handle(self, request: PingRequest) -> PingResponse:
            return PingResponse(path=self.context.url.path)

    return PingEndpoint


# --- Kit prefix ---

prefixed_kit = BackendKit(prefix="/api/v1")
PrefixedEndpoint = make_ping_endpoint(prefixed_kit, "/ping")


async def test_kit_prefix_applied_to_path():
    assert PrefixedEndpoint._path == "/api/v1/ping"


async def test_kit_prefix_route_reachable():
    result = await PrefixedEndpoint.call(PingRequest())
    assert result.path == "/api/v1/ping"


# --- include() with no extra prefix ---

users_kit = BackendKit(prefix="/users")
UsersEndpoint = make_ping_endpoint(users_kit, "/list")

root_a = BackendKit()
root_a.include(users_kit)


async def test_include_updates_path():
    assert UsersEndpoint._path == "/users/list"


async def test_include_routes_through_root_app():
    result = await UsersEndpoint.call(PingRequest())
    assert result.path == "/users/list"


# --- include() with additional prefix ---

items_kit = BackendKit(prefix="/items")
ItemsEndpoint = make_ping_endpoint(items_kit, "/search")

root_b = BackendKit()
root_b.include(items_kit, prefix="/api/v2")


async def test_include_with_extra_prefix_path():
    assert ItemsEndpoint._path == "/api/v2/items/search"


async def test_include_with_extra_prefix_reachable():
    result = await ItemsEndpoint.call(PingRequest())
    assert result.path == "/api/v2/items/search"


# --- include() with no sub-kit prefix ---

bare_kit = BackendKit()
BareEndpoint = make_ping_endpoint(bare_kit, "/bare")

root_c = BackendKit()
root_c.include(bare_kit, prefix="/v3")


async def test_include_no_sub_prefix():
    assert BareEndpoint._path == "/v3/bare"


async def test_include_no_sub_prefix_reachable():
    result = await BareEndpoint.call(PingRequest())
    assert result.path == "/v3/bare"


# --- Multiple kits included on the same root ---

orders_kit = BackendKit(prefix="/orders")
OrdersEndpoint = make_ping_endpoint(orders_kit, "/create")

root_d = BackendKit()
root_d.include(users_kit)   # re-include to root_d for this test group
root_d.include(orders_kit)


async def test_multiple_includes_correct_paths():
    assert UsersEndpoint._path == "/users/list"
    assert OrdersEndpoint._path == "/orders/create"
