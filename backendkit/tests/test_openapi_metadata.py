from pydantic import BaseModel

from backendkit import BackendKit, Endpoint

kit = BackendKit()


class Req(BaseModel):
    pass


class Res(BaseModel):
    ok: bool


@kit.endpoint(
    "/tagged",
    tags=["users", "admin"],
    summary="Tagged endpoint",
    description="A fully documented endpoint.",
    deprecated=False,
)
class TaggedEndpoint(Endpoint[Req, Res]):
    async def handle(self, request: Req) -> Res:
        return Res(ok=True)


@kit.endpoint("/deprecated", deprecated=True, summary="Old endpoint")
class DeprecatedEndpoint(Endpoint[Req, Res]):
    async def handle(self, request: Req) -> Res:
        return Res(ok=True)


@kit.endpoint("/no-meta")
class NoMetaEndpoint(Endpoint[Req, Res]):
    async def handle(self, request: Req) -> Res:
        return Res(ok=True)


def _get_route(app, path: str):
    for route in app.routes:
        if hasattr(route, "path") and route.path == path:
            return route
    return None


async def test_tags_stored_on_class():
    assert TaggedEndpoint._tags == ["users", "admin"]


async def test_summary_stored_on_class():
    assert TaggedEndpoint._summary == "Tagged endpoint"


async def test_description_stored_on_class():
    assert TaggedEndpoint._description == "A fully documented endpoint."


async def test_deprecated_stored_on_class():
    assert DeprecatedEndpoint._deprecated is True


async def test_no_meta_defaults():
    assert NoMetaEndpoint._tags is None
    assert NoMetaEndpoint._summary is None
    assert NoMetaEndpoint._deprecated is False


async def test_tags_registered_on_route():
    route = _get_route(kit.app, "/tagged")
    assert route is not None
    assert route.tags == ["users", "admin"]


async def test_summary_registered_on_route():
    route = _get_route(kit.app, "/tagged")
    assert route.summary == "Tagged endpoint"


async def test_deprecated_registered_on_route():
    route = _get_route(kit.app, "/deprecated")
    assert route.deprecated is True


async def test_endpoint_still_callable_with_metadata():
    result = await TaggedEndpoint.call(Req())
    assert result.ok is True


async def test_deprecated_endpoint_still_callable():
    result = await DeprecatedEndpoint.call(Req())
    assert result.ok is True
