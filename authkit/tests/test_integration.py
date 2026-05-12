import datetime
import pytest
import jwt as pyjwt

from backendkit import BackendKit, Endpoint, EndpointCallError
from pydantic import BaseModel

from authkit import AuthKit

SECRET = "f01741bca7f5d1bf6420ad48dc85397fdddff125d502f787992c0f4b52de2c79"
auth = AuthKit(secret_key=SECRET)
kit = BackendKit()


class EmptyRequest(BaseModel):
    pass


class UserResponse(BaseModel):
    user_id: str


class MessageResponse(BaseModel):
    message: str


# Protected endpoint — requires valid Bearer token
@kit.endpoint("/protected")
class ProtectedEndpoint(Endpoint[EmptyRequest, UserResponse]):
    async def authenticate(self):
        self.token_payload = auth.verify_request(self.context)

    async def handle(self, request: EmptyRequest) -> UserResponse:
        return UserResponse(user_id=self.token_payload["sub"])


# Unprotected endpoint — no auth required
@kit.endpoint("/public")
class PublicEndpoint(Endpoint[EmptyRequest, MessageResponse]):
    async def handle(self, request: EmptyRequest) -> MessageResponse:
        return MessageResponse(message="hello")


# --- verify_request ---

def make_context(authorization: str | None):
    class FakeContext:
        headers = {}

    ctx = FakeContext()
    if authorization:
        ctx.headers = {"authorization": authorization}
    return ctx


def test_verify_request_valid_token():
    token = auth.create_access_token("user_99")
    payload = auth.verify_request(make_context(f"Bearer {token}"))
    assert payload["sub"] == "user_99"


def test_verify_request_missing_header_raises():
    from backendkit.exceptions import UnauthorizedError
    with pytest.raises(UnauthorizedError):
        auth.verify_request(make_context(None))


def test_verify_request_invalid_format_raises():
    from backendkit.exceptions import UnauthorizedError
    with pytest.raises(UnauthorizedError):
        auth.verify_request(make_context("Token abc123"))


def test_verify_request_expired_token_raises():
    from backendkit.exceptions import UnauthorizedError
    payload = {
        "sub": "user_1",
        "type": "access",
        "exp": datetime.datetime.now(datetime.timezone.utc) - datetime.timedelta(seconds=1),
    }
    token = pyjwt.encode(payload, SECRET, algorithm="HS256")
    with pytest.raises(UnauthorizedError):
        auth.verify_request(make_context(f"Bearer {token}"))


def test_verify_request_tampered_token_raises():
    from backendkit.exceptions import UnauthorizedError
    token = auth.create_access_token("user_1")
    tampered = token[:-4] + "XXXX"
    with pytest.raises(UnauthorizedError):
        auth.verify_request(make_context(f"Bearer {tampered}"))


def test_verify_request_refresh_token_rejected():
    from backendkit.exceptions import UnauthorizedError
    refresh = auth.create_refresh_token("user_1")
    with pytest.raises(UnauthorizedError):
        auth.verify_request(make_context(f"Bearer {refresh}"))


# --- full backendkit endpoint integration ---

async def test_protected_endpoint_with_valid_token():
    token = auth.create_access_token("user_42")
    result = await ProtectedEndpoint.call(headers={"Authorization": f"Bearer {token}"})
    assert result.user_id == "user_42"


async def test_protected_endpoint_without_token_returns_401():
    with pytest.raises(EndpointCallError) as exc_info:
        await ProtectedEndpoint.call()
    assert exc_info.value.status_code == 401


async def test_protected_endpoint_expired_token_returns_401():
    payload = {
        "sub": "user_1",
        "type": "access",
        "exp": datetime.datetime.now(datetime.timezone.utc) - datetime.timedelta(seconds=1),
    }
    token = pyjwt.encode(payload, SECRET, algorithm="HS256")
    with pytest.raises(EndpointCallError) as exc_info:
        await ProtectedEndpoint.call(headers={"Authorization": f"Bearer {token}"})
    assert exc_info.value.status_code == 401


async def test_public_endpoint_requires_no_token():
    result = await PublicEndpoint.call()
    assert result.message == "hello"


async def test_token_subject_flows_through_to_response():
    token = auth.create_access_token("user_007")
    result = await ProtectedEndpoint.call(headers={"Authorization": f"Bearer {token}"})
    assert result.user_id == "user_007"


async def test_extra_claims_accessible_in_endpoint():
    kit2 = BackendKit()

    class ClaimResponse(BaseModel):
        role: str

    @kit2.endpoint("/claims")
    class ClaimsEndpoint(Endpoint[EmptyRequest, ClaimResponse]):
        async def authenticate(self):
            self.token_payload = auth.verify_request(self.context)

        async def handle(self, request: EmptyRequest) -> ClaimResponse:
            return ClaimResponse(role=self.token_payload.get("role", "none"))

    token = auth.create_access_token("user_1", role="admin")
    result = await ClaimsEndpoint.call(headers={"Authorization": f"Bearer {token}"})
    assert result.role == "admin"
