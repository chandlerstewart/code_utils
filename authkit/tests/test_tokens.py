import datetime
import pytest

from authkit import AuthKit, TokenPair, ExpiredTokenError, InvalidTokenError

SECRET = "f01741bca7f5d1bf6420ad48dc85397fdddff125d502f787992c0f4b52de2c79"
auth = AuthKit(secret_key=SECRET, access_token_expire_minutes=15, refresh_token_expire_days=30)


# --- access tokens ---

def test_create_access_token_returns_string():
    assert isinstance(auth.create_access_token("user_123"), str)


def test_access_token_has_correct_subject():
    payload = auth.verify_access_token(auth.create_access_token("user_42"))
    assert payload["sub"] == "user_42"


def test_access_token_type_is_access():
    payload = auth.verify_access_token(auth.create_access_token("user_1"))
    assert payload["type"] == "access"


def test_access_token_has_expiry():
    payload = auth.verify_access_token(auth.create_access_token("user_1"))
    assert "exp" in payload


def test_access_token_extra_claims():
    token = auth.create_access_token("user_1", role="admin", plan="pro")
    payload = auth.verify_access_token(token)
    assert payload["role"] == "admin"
    assert payload["plan"] == "pro"


def test_expired_access_token_raises():
    import jwt
    payload = {
        "sub": "user_1",
        "type": "access",
        "exp": datetime.datetime.now(datetime.timezone.utc) - datetime.timedelta(seconds=1),
    }
    token = jwt.encode(payload, SECRET, algorithm="HS256")
    with pytest.raises(ExpiredTokenError):
        auth.decode_token(token)


def test_tampered_token_raises():
    token = auth.create_access_token("user_1")
    tampered = token[:-5] + "XXXXX"
    with pytest.raises(InvalidTokenError):
        auth.decode_token(tampered)


def test_wrong_secret_raises():
    other_auth = AuthKit(secret_key="a" * 32)
    token = other_auth.create_access_token("user_1")
    with pytest.raises(InvalidTokenError):
        auth.decode_token(token)


def test_short_secret_raises():
    with pytest.raises(ValueError, match="32 bytes"):
        AuthKit(secret_key="tooshort")


# --- refresh tokens ---

def test_create_refresh_token_returns_string():
    assert isinstance(auth.create_refresh_token("user_1"), str)


def test_refresh_token_type_is_refresh():
    payload = auth.verify_refresh_token(auth.create_refresh_token("user_1"))
    assert payload["type"] == "refresh"


def test_verify_access_token_rejects_refresh_token():
    refresh = auth.create_refresh_token("user_1")
    with pytest.raises(InvalidTokenError):
        auth.verify_access_token(refresh)


def test_verify_refresh_token_rejects_access_token():
    access = auth.create_access_token("user_1")
    with pytest.raises(InvalidTokenError):
        auth.verify_refresh_token(access)


# --- token pair ---

def test_create_token_pair_returns_token_pair():
    pair = auth.create_token_pair("user_1")
    assert isinstance(pair, TokenPair)


def test_token_pair_both_tokens_valid():
    pair = auth.create_token_pair("user_1")
    access_payload = auth.verify_access_token(pair.access_token)
    refresh_payload = auth.verify_refresh_token(pair.refresh_token)
    assert access_payload["sub"] == "user_1"
    assert refresh_payload["sub"] == "user_1"


def test_token_pair_token_type_is_bearer():
    pair = auth.create_token_pair("user_1")
    assert pair.token_type == "bearer"


def test_token_pair_extra_claims_in_access():
    pair = auth.create_token_pair("user_1", role="admin")
    payload = auth.verify_access_token(pair.access_token)
    assert payload["role"] == "admin"
