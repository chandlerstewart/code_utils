from __future__ import annotations

import datetime
from dataclasses import dataclass
from typing import Any

import bcrypt
import jwt

from .exceptions import ExpiredTokenError, InvalidTokenError, MissingTokenError, TokenError


@dataclass
class TokenPair:
    """Returned by create_token_pair(). Pass both tokens back to the client on login."""
    access_token: str
    refresh_token: str
    token_type: str = "bearer"


class AuthKit:
    """
    JWT-based user authentication.

    Usage:
        # Create once, share across your app (e.g. via configkit or module-level)
        auth = AuthKit(secret_key="your-secret-key")

        # On login — after verifying credentials:
        tokens = auth.create_token_pair(subject=str(user.id))

        # In a backendkit endpoint:
        class MyEndpoint(Endpoint[Req, Res]):
            async def authenticate(self):
                self.token_payload = auth.verify_request(self.context)

            async def handle(self, request: Req) -> Res:
                user_id = self.token_payload["sub"]

        # On token refresh:
        payload = auth.verify_refresh_token(incoming_refresh_token)
        new_tokens = auth.create_token_pair(subject=payload["sub"])
    """

    def __init__(
        self,
        secret_key: str,
        algorithm: str = "HS256",
        access_token_expire_minutes: int = 15,
        refresh_token_expire_days: int = 30,
    ) -> None:
        if len(secret_key.encode()) < 32:
            raise ValueError(
                "secret_key must be at least 32 bytes. "
                "Generate one with: python -c \"import secrets; print(secrets.token_hex(32))\""
            )
        self._secret = secret_key
        self._algorithm = algorithm
        self._access_expire = datetime.timedelta(minutes=access_token_expire_minutes)
        self._refresh_expire = datetime.timedelta(days=refresh_token_expire_days)

    # --- Passwords ---

    def hash_password(self, password: str) -> str:
        """Hash a plain-text password. Store the result — never the plain text."""
        return bcrypt.hashpw(password.encode(), bcrypt.gensalt()).decode()

    def verify_password(self, plain: str, hashed: str) -> bool:
        """Return True if plain matches the stored hash."""
        return bcrypt.checkpw(plain.encode(), hashed.encode())

    # --- Token creation ---

    def create_access_token(self, subject: str, **extra_claims: Any) -> str:
        """
        Create a short-lived access token.

        subject: a unique identifier for the user (e.g. str(user.id))
        extra_claims: any additional data to embed (e.g. role="admin")
        """
        now = datetime.datetime.now(datetime.timezone.utc)
        payload = {
            "sub": subject,
            "type": "access",
            "iat": now,
            "exp": now + self._access_expire,
            **extra_claims,
        }
        return jwt.encode(payload, self._secret, algorithm=self._algorithm)

    def create_refresh_token(self, subject: str) -> str:
        """Create a long-lived refresh token used to issue new access tokens."""
        now = datetime.datetime.now(datetime.timezone.utc)
        payload = {
            "sub": subject,
            "type": "refresh",
            "iat": now,
            "exp": now + self._refresh_expire,
        }
        return jwt.encode(payload, self._secret, algorithm=self._algorithm)

    def create_token_pair(self, subject: str, **extra_claims: Any) -> TokenPair:
        """Create both tokens at once. Use this on login."""
        return TokenPair(
            access_token=self.create_access_token(subject, **extra_claims),
            refresh_token=self.create_refresh_token(subject),
        )

    # --- Token verification ---

    def decode_token(self, token: str) -> dict:
        """
        Decode and verify a token's signature and expiry.
        Raises ExpiredTokenError or InvalidTokenError on failure.
        """
        try:
            return jwt.decode(token, self._secret, algorithms=[self._algorithm])
        except jwt.ExpiredSignatureError:
            raise ExpiredTokenError("Token has expired")
        except jwt.InvalidTokenError as e:
            raise InvalidTokenError(f"Invalid token: {e}")

    def verify_access_token(self, token: str) -> dict:
        """Verify a token and confirm it is an access token."""
        payload = self.decode_token(token)
        if payload.get("type") != "access":
            raise InvalidTokenError("Expected an access token")
        return payload

    def verify_refresh_token(self, token: str) -> dict:
        """Verify a token and confirm it is a refresh token."""
        payload = self.decode_token(token)
        if payload.get("type") != "refresh":
            raise InvalidTokenError("Expected a refresh token")
        return payload

    def verify_request(self, context) -> dict:
        """
        Extract and verify the Bearer token from a request context.

        Accepts backendkit's RequestContext (any object with a .headers mapping).
        Raises backendkit's UnauthorizedError on failure so the endpoint returns 401.

        Use inside backendkit's authenticate() hook:
            async def authenticate(self):
                self.token_payload = auth.verify_request(self.context)
        """
        from backendkit.exceptions import UnauthorizedError

        authorization: str | None = context.headers.get("authorization")
        if not authorization:
            raise UnauthorizedError("Missing Authorization header")

        parts = authorization.split()
        if len(parts) != 2 or parts[0].lower() != "bearer":
            raise UnauthorizedError("Authorization header must be 'Bearer <token>'")

        try:
            return self.verify_access_token(parts[1])
        except ExpiredTokenError:
            raise UnauthorizedError("Token has expired")
        except TokenError:
            raise UnauthorizedError("Invalid token")
