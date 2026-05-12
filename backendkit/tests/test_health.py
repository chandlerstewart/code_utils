import pytest
from backendkit import BackendKit, Endpoint, EndpointCallError
from pydantic import BaseModel


# --- basic health check ---

kit_basic = BackendKit()


async def test_health_returns_200():
    async with kit_basic:
        import httpx
        transport = httpx.ASGITransport(app=kit_basic.app)
        async with httpx.AsyncClient(transport=transport, base_url="http://testserver") as client:
            resp = await client.get("/health")
    assert resp.status_code == 200


async def test_health_returns_ok_status():
    async with kit_basic:
        import httpx
        transport = httpx.ASGITransport(app=kit_basic.app)
        async with httpx.AsyncClient(transport=transport, base_url="http://testserver") as client:
            resp = await client.get("/health")
    assert resp.json()["status"] == "ok"


async def test_health_no_checks_has_no_checks_key():
    async with kit_basic:
        import httpx
        transport = httpx.ASGITransport(app=kit_basic.app)
        async with httpx.AsyncClient(transport=transport, base_url="http://testserver") as client:
            resp = await client.get("/health")
    assert "checks" not in resp.json()


# --- with passing checks ---

kit_passing = BackendKit()

@kit_passing.health_check("database")
async def check_db_pass():
    pass  # healthy


@kit_passing.health_check("cache")
async def check_cache_pass():
    pass  # healthy


async def test_all_passing_checks_returns_200():
    async with kit_passing:
        import httpx
        transport = httpx.ASGITransport(app=kit_passing.app)
        async with httpx.AsyncClient(transport=transport, base_url="http://testserver") as client:
            resp = await client.get("/health")
    assert resp.status_code == 200


async def test_all_passing_checks_status_ok():
    async with kit_passing:
        import httpx
        transport = httpx.ASGITransport(app=kit_passing.app)
        async with httpx.AsyncClient(transport=transport, base_url="http://testserver") as client:
            resp = await client.get("/health")
    data = resp.json()
    assert data["status"] == "ok"
    assert data["checks"]["database"]["status"] == "ok"
    assert data["checks"]["cache"]["status"] == "ok"


# --- with a failing check ---

kit_failing = BackendKit()

@kit_failing.health_check("database")
async def check_db_fail():
    raise ConnectionError("could not connect to database")

@kit_failing.health_check("cache")
async def check_cache_ok():
    pass


async def test_failing_check_returns_503():
    async with kit_failing:
        import httpx
        transport = httpx.ASGITransport(app=kit_failing.app)
        async with httpx.AsyncClient(transport=transport, base_url="http://testserver") as client:
            resp = await client.get("/health")
    assert resp.status_code == 503


async def test_failing_check_status_degraded():
    async with kit_failing:
        import httpx
        transport = httpx.ASGITransport(app=kit_failing.app)
        async with httpx.AsyncClient(transport=transport, base_url="http://testserver") as client:
            resp = await client.get("/health")
    assert resp.json()["status"] == "degraded"


async def test_failing_check_includes_error_detail():
    async with kit_failing:
        import httpx
        transport = httpx.ASGITransport(app=kit_failing.app)
        async with httpx.AsyncClient(transport=transport, base_url="http://testserver") as client:
            resp = await client.get("/health")
    checks = resp.json()["checks"]
    assert checks["database"]["status"] == "error"
    assert "could not connect" in checks["database"]["detail"]


async def test_passing_check_still_ok_when_other_fails():
    async with kit_failing:
        import httpx
        transport = httpx.ASGITransport(app=kit_failing.app)
        async with httpx.AsyncClient(transport=transport, base_url="http://testserver") as client:
            resp = await client.get("/health")
    checks = resp.json()["checks"]
    assert checks["cache"]["status"] == "ok"


# --- custom health path ---

kit_custom_path = BackendKit(health_path="/ping")


async def test_custom_health_path():
    async with kit_custom_path:
        import httpx
        transport = httpx.ASGITransport(app=kit_custom_path.app)
        async with httpx.AsyncClient(transport=transport, base_url="http://testserver") as client:
            resp = await client.get("/ping")
    assert resp.status_code == 200


async def test_default_path_gone_when_custom_set():
    async with kit_custom_path:
        import httpx
        transport = httpx.ASGITransport(app=kit_custom_path.app)
        async with httpx.AsyncClient(transport=transport, base_url="http://testserver") as client:
            resp = await client.get("/health")
    assert resp.status_code == 404
