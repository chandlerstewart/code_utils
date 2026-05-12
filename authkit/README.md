# authkit

JWT user authentication for backendkit — password hashing, access/refresh tokens, and request verification that plugs directly into backendkit's `authenticate()` hook.

## Installation

```bash
pip install -e .
```

Requires `backendkit` to be installed for `verify_request()`.

---

## Quick Start

```python
from authkit import AuthKit

auth = AuthKit(secret_key="your-32-byte-secret-here...")
```

Generate a secure secret key:

```bash
python -c "import secrets; print(secrets.token_hex(32))"
```

Store it in your `.env` and load it via configkit:

```python
auth = AuthKit(secret_key=config.jwt_secret.get_secret_value())
```

---

## Passwords

```python
# On registration — hash before storing
hashed = auth.hash_password(request.password)
await db.create_user(email=request.email, hashed_password=hashed)

# On login — verify against stored hash
if not auth.verify_password(request.password, user.hashed_password):
    raise UnauthorizedError()
```

Passwords are hashed with bcrypt. The hash includes a random salt — the same password always produces a different hash.

---

## Tokens

### Login — issue a token pair

```python
tokens = auth.create_token_pair(subject=str(user.id))

# Return to the client
return LoginResponse(
    access_token=tokens.access_token,
    refresh_token=tokens.refresh_token,
    token_type=tokens.token_type,  # "bearer"
)
```

Pass extra claims to embed in the access token (e.g. role, plan):

```python
tokens = auth.create_token_pair(subject=str(user.id), role=user.role, plan=user.plan)
```

### Token lifetimes

| Token | Default lifetime | Purpose |
|---|---|---|
| Access token | 15 minutes | Sent with every request |
| Refresh token | 30 days | Used only to get a new access token |

Customize at init:

```python
auth = AuthKit(
    secret_key="...",
    access_token_expire_minutes=30,
    refresh_token_expire_days=7,
)
```

### Refresh — issue new tokens

```python
@kit.endpoint("/auth/refresh")
class RefreshEndpoint(Endpoint[RefreshRequest, TokenResponse]):
    async def handle(self, request: RefreshRequest) -> TokenResponse:
        payload = auth.verify_refresh_token(request.refresh_token)
        tokens = auth.create_token_pair(subject=payload["sub"])
        return TokenResponse(access_token=tokens.access_token, refresh_token=tokens.refresh_token)
```

---

## Protecting endpoints

Call `auth.verify_request(self.context)` inside backendkit's `authenticate()` hook. It extracts the `Authorization: Bearer <token>` header, verifies the token, and raises `UnauthorizedError` (401) automatically if anything is wrong.

```python
from backendkit import Endpoint
from pydantic import BaseModel

class OrderRequest(BaseModel):
    item_id: int

class OrderResponse(BaseModel):
    order_id: str

@kit.endpoint("/orders")
class CreateOrderEndpoint(Endpoint[OrderRequest, OrderResponse]):
    async def authenticate(self):
        self.token_payload = auth.verify_request(self.context)

    async def handle(self, request: OrderRequest) -> OrderResponse:
        user_id = self.token_payload["sub"]
        role = self.token_payload.get("role")
        ...
```

`verify_request` rejects requests that are:
- Missing the `Authorization` header
- Not using `Bearer` scheme
- Carrying an expired token
- Carrying a tampered or invalid token
- Carrying a refresh token instead of an access token

---

## Exceptions

| Exception | Meaning |
|---|---|
| `ExpiredTokenError` | Token signature valid but expired |
| `InvalidTokenError` | Token malformed, wrong signature, or wrong type |
| `MissingTokenError` | No token provided |
| `TokenError` | Base class — catch this to handle all token errors |

These are raised by the lower-level methods (`decode_token`, `verify_access_token`, `verify_refresh_token`). `verify_request` converts them all to `UnauthorizedError` for you.

---

## Full login flow example

```python
from pydantic import BaseModel
from backendkit import BackendKit, Endpoint, UnauthorizedError
from authkit import AuthKit

kit = BackendKit()
auth = AuthKit(secret_key=config.jwt_secret.get_secret_value())


class LoginRequest(BaseModel):
    email: str
    password: str

class LoginResponse(BaseModel):
    access_token: str
    refresh_token: str
    token_type: str = "bearer"

class RefreshRequest(BaseModel):
    refresh_token: str

class MeResponse(BaseModel):
    user_id: str


@kit.endpoint("/auth/login")
class LoginEndpoint(Endpoint[LoginRequest, LoginResponse]):
    async def handle(self, request: LoginRequest) -> LoginResponse:
        user = await db.get_user_by_email(request.email)
        if not user or not auth.verify_password(request.password, user.hashed_password):
            raise UnauthorizedError("Invalid email or password")
        tokens = auth.create_token_pair(subject=str(user.id), role=user.role)
        return LoginResponse(access_token=tokens.access_token, refresh_token=tokens.refresh_token)


@kit.endpoint("/auth/refresh")
class RefreshEndpoint(Endpoint[RefreshRequest, LoginResponse]):
    async def handle(self, request: RefreshRequest) -> LoginResponse:
        payload = auth.verify_refresh_token(request.refresh_token)
        tokens = auth.create_token_pair(subject=payload["sub"])
        return LoginResponse(access_token=tokens.access_token, refresh_token=tokens.refresh_token)


@kit.endpoint("/me", method="GET")
class MeEndpoint(Endpoint[BaseModel, MeResponse]):
    async def authenticate(self):
        self.token_payload = auth.verify_request(self.context)

    async def handle(self, request) -> MeResponse:
        return MeResponse(user_id=self.token_payload["sub"])
```

---

## API reference

### `AuthKit(secret_key, algorithm, access_token_expire_minutes, refresh_token_expire_days)`

| Parameter | Default | Description |
|---|---|---|
| `secret_key` | required | Min 32 bytes. Used to sign and verify tokens. |
| `algorithm` | `"HS256"` | JWT signing algorithm. |
| `access_token_expire_minutes` | `15` | Access token lifetime. |
| `refresh_token_expire_days` | `30` | Refresh token lifetime. |

### Methods

| Method | Returns | Description |
|---|---|---|
| `hash_password(password)` | `str` | Bcrypt hash of the password. |
| `verify_password(plain, hashed)` | `bool` | Check plain against stored hash. |
| `create_token_pair(subject, **claims)` | `TokenPair` | Create access + refresh tokens. |
| `create_access_token(subject, **claims)` | `str` | Create an access token. |
| `create_refresh_token(subject)` | `str` | Create a refresh token. |
| `verify_request(context)` | `dict` | Verify Bearer token from request. Raises `UnauthorizedError`. |
| `verify_access_token(token)` | `dict` | Decode and verify an access token. |
| `verify_refresh_token(token)` | `dict` | Decode and verify a refresh token. |
| `decode_token(token)` | `dict` | Decode any token (no type check). |
