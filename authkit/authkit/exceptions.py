class TokenError(Exception):
    """Base class for all token errors."""


class ExpiredTokenError(TokenError):
    """Token signature is valid but the token has expired."""


class InvalidTokenError(TokenError):
    """Token is malformed, has an invalid signature, or wrong type."""


class MissingTokenError(TokenError):
    """No token was provided in the request."""
