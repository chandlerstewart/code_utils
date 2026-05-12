"""Tests for StripeKit — all network calls are mocked."""

import json
import time
import hmac
import hashlib

import pytest
import stripe
from unittest.mock import AsyncMock, MagicMock, patch

from stripekit import StripeKit, WebhookEvent, WebhookVerificationError


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _make_customer(id="cus_123", email="alice@example.com"):
    c = MagicMock(spec=stripe.Customer)
    c.id = id
    c.email = email
    return c


def _make_session(id="cs_123", url="https://checkout.stripe.com/pay/cs_123"):
    s = MagicMock(spec=stripe.checkout.Session)
    s.id = id
    s.url = url
    return s


def _make_subscription(id="sub_123", status="active"):
    s = MagicMock(spec=stripe.Subscription)
    s.id = id
    s.status = status
    return s


def _make_portal_session(url="https://billing.stripe.com/p/session_123"):
    s = MagicMock(spec=stripe.billing_portal.Session)
    s.url = url
    return s


def _sign_payload(payload: bytes, secret: str) -> str:
    """Generate a valid Stripe-Signature header for testing."""
    ts = int(time.time())
    signed_payload = f"{ts}.{payload.decode()}"
    sig = hmac.new(secret.encode(), signed_payload.encode(), hashlib.sha256).hexdigest()
    return f"t={ts},v1={sig}"


# ---------------------------------------------------------------------------
# Init
# ---------------------------------------------------------------------------

def test_init_stores_webhook_secret():
    kit = StripeKit("sk_test_xxx", webhook_secret="whsec_abc")
    assert kit._webhook_secret == "whsec_abc"


def test_init_no_webhook_secret():
    kit = StripeKit("sk_test_xxx")
    assert kit._webhook_secret is None


# ---------------------------------------------------------------------------
# Customers
# ---------------------------------------------------------------------------

async def test_create_customer_calls_stripe():
    kit = StripeKit("sk_test_xxx")
    mock_create = AsyncMock(return_value=_make_customer())
    kit._client.v1.customers.create_async = mock_create

    customer = await kit.create_customer("alice@example.com", name="Alice")

    mock_create.assert_called_once()
    params = mock_create.call_args.kwargs["params"]
    assert params["email"] == "alice@example.com"
    assert params["name"] == "Alice"


async def test_create_customer_with_metadata():
    kit = StripeKit("sk_test_xxx")
    mock_create = AsyncMock(return_value=_make_customer())
    kit._client.v1.customers.create_async = mock_create

    await kit.create_customer("alice@example.com", metadata={"user_id": "42"})

    params = mock_create.call_args.kwargs["params"]
    assert params["metadata"] == {"user_id": "42"}


async def test_get_customer_calls_stripe():
    kit = StripeKit("sk_test_xxx")
    mock_retrieve = AsyncMock(return_value=_make_customer())
    kit._client.v1.customers.retrieve_async = mock_retrieve

    result = await kit.get_customer("cus_123")

    mock_retrieve.assert_called_once_with("cus_123")
    assert result.id == "cus_123"


async def test_delete_customer_calls_stripe():
    kit = StripeKit("sk_test_xxx")
    mock_delete = AsyncMock(return_value=_make_customer())
    kit._client.v1.customers.delete_async = mock_delete

    await kit.delete_customer("cus_123")

    mock_delete.assert_called_once_with("cus_123")


# ---------------------------------------------------------------------------
# Checkout
# ---------------------------------------------------------------------------

async def test_create_checkout_session_subscription():
    kit = StripeKit("sk_test_xxx")
    mock_create = AsyncMock(return_value=_make_session())
    kit._client.v1.checkout.sessions.create_async = mock_create

    session = await kit.create_checkout_session(
        price_id="price_abc",
        success_url="https://myapp.com/success",
        cancel_url="https://myapp.com/cancel",
        customer_id="cus_123",
    )

    params = mock_create.call_args.kwargs["params"]
    assert params["mode"] == "subscription"
    assert params["line_items"][0]["price"] == "price_abc"
    assert params["customer"] == "cus_123"
    assert session.url.startswith("https://")


async def test_create_checkout_session_one_time():
    kit = StripeKit("sk_test_xxx")
    mock_create = AsyncMock(return_value=_make_session())
    kit._client.v1.checkout.sessions.create_async = mock_create

    await kit.create_checkout_session(
        price_id="price_abc",
        success_url="https://myapp.com/success",
        cancel_url="https://myapp.com/cancel",
        mode="payment",
    )

    params = mock_create.call_args.kwargs["params"]
    assert params["mode"] == "payment"


async def test_create_checkout_with_trial():
    kit = StripeKit("sk_test_xxx")
    mock_create = AsyncMock(return_value=_make_session())
    kit._client.v1.checkout.sessions.create_async = mock_create

    await kit.create_checkout_session(
        price_id="price_abc",
        success_url="https://myapp.com/success",
        cancel_url="https://myapp.com/cancel",
        trial_days=14,
    )

    params = mock_create.call_args.kwargs["params"]
    assert params["subscription_data"]["trial_period_days"] == 14


async def test_create_checkout_with_customer_email():
    kit = StripeKit("sk_test_xxx")
    mock_create = AsyncMock(return_value=_make_session())
    kit._client.v1.checkout.sessions.create_async = mock_create

    await kit.create_checkout_session(
        price_id="price_abc",
        success_url="https://myapp.com/success",
        cancel_url="https://myapp.com/cancel",
        customer_email="alice@example.com",
    )

    params = mock_create.call_args.kwargs["params"]
    assert params["customer_email"] == "alice@example.com"
    assert "customer" not in params


async def test_get_checkout_session():
    kit = StripeKit("sk_test_xxx")
    mock_retrieve = AsyncMock(return_value=_make_session(id="cs_abc"))
    kit._client.v1.checkout.sessions.retrieve_async = mock_retrieve

    session = await kit.get_checkout_session("cs_abc")

    mock_retrieve.assert_called_once_with("cs_abc")
    assert session.id == "cs_abc"


# ---------------------------------------------------------------------------
# Billing portal
# ---------------------------------------------------------------------------

async def test_create_portal_session():
    kit = StripeKit("sk_test_xxx")
    mock_create = AsyncMock(return_value=_make_portal_session())
    kit._client.v1.billing_portal.sessions.create_async = mock_create

    session = await kit.create_portal_session(
        customer_id="cus_123",
        return_url="https://myapp.com/billing",
    )

    params = mock_create.call_args.kwargs["params"]
    assert params["customer"] == "cus_123"
    assert params["return_url"] == "https://myapp.com/billing"
    assert "billing.stripe.com" in session.url


# ---------------------------------------------------------------------------
# Subscriptions
# ---------------------------------------------------------------------------

async def test_get_subscription():
    kit = StripeKit("sk_test_xxx")
    mock_retrieve = AsyncMock(return_value=_make_subscription())
    kit._client.v1.subscriptions.retrieve_async = mock_retrieve

    sub = await kit.get_subscription("sub_123")

    mock_retrieve.assert_called_once_with("sub_123")
    assert sub.status == "active"


async def test_cancel_subscription_at_period_end():
    kit = StripeKit("sk_test_xxx")
    mock_update = AsyncMock(return_value=_make_subscription())
    kit._client.v1.subscriptions.update_async = mock_update

    await kit.cancel_subscription("sub_123", at_period_end=True)

    mock_update.assert_called_once_with(
        "sub_123", params={"cancel_at_period_end": True}
    )


async def test_cancel_subscription_immediately():
    kit = StripeKit("sk_test_xxx")
    mock_cancel = AsyncMock(return_value=_make_subscription(status="canceled"))
    kit._client.v1.subscriptions.cancel_async = mock_cancel

    await kit.cancel_subscription("sub_123", at_period_end=False)

    mock_cancel.assert_called_once_with("sub_123")


async def test_list_subscriptions():
    kit = StripeKit("sk_test_xxx")
    mock_result = MagicMock()
    mock_result.data = [_make_subscription("sub_1"), _make_subscription("sub_2")]
    mock_list = AsyncMock(return_value=mock_result)
    kit._client.v1.subscriptions.list_async = mock_list

    subs = await kit.list_subscriptions("cus_123")

    assert len(subs) == 2
    params = mock_list.call_args.kwargs["params"]
    assert params["customer"] == "cus_123"
    assert params["status"] == "active"


# ---------------------------------------------------------------------------
# Webhooks
# ---------------------------------------------------------------------------

def test_parse_webhook_valid():
    secret = "whsec_testsecret"
    kit = StripeKit("sk_test_xxx", webhook_secret=secret)

    payload = json.dumps({
        "id": "evt_123",
        "object": "event",
        "type": "checkout.session.completed",
        "api_version": "2024-06-20",
        "created": int(time.time()),
        "livemode": False,
        "pending_webhooks": 0,
        "request": None,
        "data": {"object": {"id": "cs_123", "object": "checkout.session"}},
    }).encode()

    signature = _sign_payload(payload, secret)

    event = kit.parse_webhook(payload, signature)
    assert isinstance(event, WebhookEvent)
    assert event.type == "checkout.session.completed"


def test_parse_webhook_invalid_signature():
    kit = StripeKit("sk_test_xxx", webhook_secret="whsec_real")

    payload = b'{"id": "evt_123", "type": "checkout.session.completed"}'
    bad_sig = "t=1234567890,v1=badsignature"

    with pytest.raises(WebhookVerificationError):
        kit.parse_webhook(payload, bad_sig)


def test_parse_webhook_no_secret_raises():
    kit = StripeKit("sk_test_xxx")
    with pytest.raises(ValueError, match="webhook_secret"):
        kit.parse_webhook(b"payload", "sig")


def test_webhook_event_repr():
    event_mock = MagicMock()
    event_mock.type = "invoice.payment_succeeded"
    event_mock.data = MagicMock()
    event_mock.data.object = {"id": "in_123"}
    ev = WebhookEvent(event_mock)
    assert "invoice.payment_succeeded" in repr(ev)


def test_webhook_event_data_and_raw():
    event_mock = MagicMock()
    event_mock.type = "customer.subscription.deleted"
    obj = {"id": "sub_123", "status": "canceled"}
    event_mock.data.object = obj
    ev = WebhookEvent(event_mock)

    assert ev.data == obj
    assert ev.raw is event_mock


# ---------------------------------------------------------------------------
# Lifecycle
# ---------------------------------------------------------------------------

async def test_context_manager_exits_cleanly():
    async with StripeKit("sk_test_xxx") as kit:
        assert kit._client is not None
    # No error on exit — that's all we need to verify
