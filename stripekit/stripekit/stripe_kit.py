"""
Stripe payments wrapper — customers, checkout, subscriptions, and webhooks.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

import stripe


# ---------------------------------------------------------------------------
# Exceptions
# ---------------------------------------------------------------------------

class WebhookVerificationError(Exception):
    """Raised when a webhook payload fails signature verification."""


# ---------------------------------------------------------------------------
# Webhook event wrapper
# ---------------------------------------------------------------------------

class WebhookEvent:
    """
    Thin wrapper around a verified Stripe event.

    Attributes
    ----------
    type:
        Event type string, e.g. ``"checkout.session.completed"``.
    data:
        The primary Stripe object attached to the event
        (e.g. a ``stripe.checkout.Session``).
    raw:
        The underlying ``stripe.Event`` object for full access.
    """

    def __init__(self, event: stripe.Event) -> None:
        self._event = event

    @property
    def type(self) -> str:
        return self._event.type  # type: ignore[return-value]

    @property
    def data(self) -> Any:
        return self._event.data.object  # type: ignore[return-value]

    @property
    def raw(self) -> stripe.Event:
        return self._event

    def __repr__(self) -> str:
        return f"WebhookEvent(type={self.type!r})"


# ---------------------------------------------------------------------------
# Main client
# ---------------------------------------------------------------------------

class StripeKit:
    """
    Async Stripe client.

    Parameters
    ----------
    secret_key:
        Your Stripe secret key (``sk_live_...`` or ``sk_test_...``).
    webhook_secret:
        Signing secret for webhook verification (``whsec_...``).
        Required only if you call ``parse_webhook()``.
    """

    def __init__(
        self,
        secret_key: str,
        *,
        webhook_secret: str | None = None,
    ) -> None:
        self._webhook_secret = webhook_secret
        self._client = stripe.StripeClient(secret_key)

    async def __aenter__(self) -> "StripeKit":
        return self

    async def __aexit__(self, *_: Any) -> None:
        pass

    # ------------------------------------------------------------------
    # Customers
    # ------------------------------------------------------------------

    async def create_customer(
        self,
        email: str,
        *,
        name: str | None = None,
        metadata: dict[str, str] | None = None,
    ) -> stripe.Customer:
        """Create a Stripe customer and return the Customer object."""
        params: dict[str, Any] = {"email": email}
        if name:
            params["name"] = name
        if metadata:
            params["metadata"] = metadata
        return await self._client.v1.customers.create_async(params=params)

    async def get_customer(self, customer_id: str) -> stripe.Customer:
        """Retrieve a customer by ID."""
        return await self._client.v1.customers.retrieve_async(customer_id)

    async def delete_customer(self, customer_id: str) -> stripe.Customer:
        """Delete a customer (cancels all active subscriptions)."""
        return await self._client.v1.customers.delete_async(customer_id)

    # ------------------------------------------------------------------
    # Checkout sessions
    # ------------------------------------------------------------------

    async def create_checkout_session(
        self,
        price_id: str,
        success_url: str,
        cancel_url: str,
        *,
        customer_id: str | None = None,
        customer_email: str | None = None,
        mode: str = "subscription",
        quantity: int = 1,
        trial_days: int | None = None,
        metadata: dict[str, str] | None = None,
        allow_promotion_codes: bool = False,
    ) -> stripe.checkout.Session:
        """
        Create a Checkout Session.

        Parameters
        ----------
        price_id:
            Stripe Price ID (``price_...``).
        success_url:
            URL to redirect to after successful payment.
            Append ``?session_id={CHECKOUT_SESSION_ID}`` to capture the session.
        cancel_url:
            URL to redirect to when the user clicks "back".
        mode:
            ``"subscription"`` (default), ``"payment"`` (one-time), or
            ``"setup"`` (save payment method).
        trial_days:
            Free trial duration for subscription mode.
        """
        params: dict[str, Any] = {
            "mode": mode,
            "line_items": [{"price": price_id, "quantity": quantity}],
            "success_url": success_url,
            "cancel_url": cancel_url,
            "allow_promotion_codes": allow_promotion_codes,
        }
        if customer_id:
            params["customer"] = customer_id
        elif customer_email:
            params["customer_email"] = customer_email
        if metadata:
            params["metadata"] = metadata
        if trial_days and mode == "subscription":
            params["subscription_data"] = {"trial_period_days": trial_days}

        return await self._client.v1.checkout.sessions.create_async(params=params)

    async def get_checkout_session(self, session_id: str) -> stripe.checkout.Session:
        """Retrieve a Checkout Session by ID."""
        return await self._client.v1.checkout.sessions.retrieve_async(session_id)

    # ------------------------------------------------------------------
    # Billing portal
    # ------------------------------------------------------------------

    async def create_portal_session(
        self,
        customer_id: str,
        return_url: str,
    ) -> stripe.billing_portal.Session:
        """
        Create a Billing Portal session so customers can manage their subscription.

        Send the user to ``session.url``.
        """
        return await self._client.v1.billing_portal.sessions.create_async(
            params={"customer": customer_id, "return_url": return_url}
        )

    # ------------------------------------------------------------------
    # Subscriptions
    # ------------------------------------------------------------------

    async def get_subscription(self, subscription_id: str) -> stripe.Subscription:
        """Retrieve a subscription by ID."""
        return await self._client.v1.subscriptions.retrieve_async(subscription_id)

    async def cancel_subscription(
        self,
        subscription_id: str,
        *,
        at_period_end: bool = True,
    ) -> stripe.Subscription:
        """
        Cancel a subscription.

        Parameters
        ----------
        at_period_end:
            If ``True`` (default), the subscription stays active until the
            end of the billing period.  If ``False``, it is cancelled immediately.
        """
        if at_period_end:
            return await self._client.v1.subscriptions.update_async(
                subscription_id,
                params={"cancel_at_period_end": True},
            )
        return await self._client.v1.subscriptions.cancel_async(subscription_id)

    async def list_subscriptions(
        self,
        customer_id: str,
        *,
        status: str = "active",
    ) -> list[stripe.Subscription]:
        """List subscriptions for a customer."""
        result = await self._client.v1.subscriptions.list_async(
            params={"customer": customer_id, "status": status}
        )
        return list(result.data)

    # ------------------------------------------------------------------
    # Webhooks
    # ------------------------------------------------------------------

    def parse_webhook(self, payload: bytes | str, signature: str) -> WebhookEvent:
        """
        Verify a webhook signature and return a ``WebhookEvent``.

        Call this in your webhook endpoint before processing any event data.

        Parameters
        ----------
        payload:
            The raw request body exactly as received (do NOT parse as JSON first).
        signature:
            Value of the ``Stripe-Signature`` HTTP header.

        Raises
        ------
        WebhookVerificationError:
            If the signature is invalid or the timestamp is too old (>5 min).
        ValueError:
            If ``webhook_secret`` was not provided to ``StripeKit``.
        """
        if not self._webhook_secret:
            raise ValueError(
                "webhook_secret is required to verify webhooks. "
                "Pass it to StripeKit(webhook_secret=...)."
            )
        try:
            event = stripe.Webhook.construct_event(
                payload, signature, self._webhook_secret
            )
            return WebhookEvent(event)
        except stripe.SignatureVerificationError as e:
            raise WebhookVerificationError(str(e)) from e
