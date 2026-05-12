import pytest
import httpx
from backendkit import BackendKit, Endpoint
from pydantic import BaseModel


class Req(BaseModel):
    pass

class Res(BaseModel):
    ok: bool = True


kit = BackendKit()
kit.cors(origins=["https://myapp.com"], allow_credentials=True)

@kit.endpoint("/cors-test")
class CorsEndpoint(Endpoint[Req, Res]):
    async def handle(self, request: Req) -> Res:
        return Res()


async def _client(app):
    transport = httpx.ASGITransport(app=app)
    return httpx.AsyncClient(transport=transport, base_url="http://testserver")


async def test_cors_allowed_origin():
    async with kit:
        async with httpx.AsyncClient(
            transport=httpx.ASGITransport(app=kit.app), base_url="http://testserver"
        ) as client:
            resp = await client.options(
                "/cors-test",
                headers={
                    "Origin": "https://myapp.com",
                    "Access-Control-Request-Method": "POST",
                },
            )
    assert resp.headers.get("access-control-allow-origin") == "https://myapp.com"


async def test_cors_disallowed_origin_not_reflected():
    async with kit:
        async with httpx.AsyncClient(
            transport=httpx.ASGITransport(app=kit.app), base_url="http://testserver"
        ) as client:
            resp = await client.options(
                "/cors-test",
                headers={
                    "Origin": "https://evil.com",
                    "Access-Control-Request-Method": "POST",
                },
            )
    assert resp.headers.get("access-control-allow-origin") != "https://evil.com"


async def test_cors_allow_credentials_header():
    async with kit:
        async with httpx.AsyncClient(
            transport=httpx.ASGITransport(app=kit.app), base_url="http://testserver"
        ) as client:
            resp = await client.options(
                "/cors-test",
                headers={
                    "Origin": "https://myapp.com",
                    "Access-Control-Request-Method": "POST",
                },
            )
    assert resp.headers.get("access-control-allow-credentials") == "true"


async def test_cors_wildcard():
    wild_kit = BackendKit()
    wild_kit.cors(origins=["*"])

    @wild_kit.endpoint("/wildcard")
    class WildEndpoint(Endpoint[Req, Res]):
        async def handle(self, request: Req) -> Res:
            return Res()

    async with wild_kit:
        async with httpx.AsyncClient(
            transport=httpx.ASGITransport(app=wild_kit.app), base_url="http://testserver"
        ) as client:
            resp = await client.options(
                "/wildcard",
                headers={
                    "Origin": "https://anything.com",
                    "Access-Control-Request-Method": "POST",
                },
            )
    assert resp.headers.get("access-control-allow-origin") == "*"
