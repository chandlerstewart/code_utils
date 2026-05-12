# stripekit

Async Stripe client for Python backends — customers, checkout, subscriptions, billing portal, and webhook verification.

## Installation

```bash
pip install -e .
```

## Quick Start

```python
from stripekit import StripeKit

stripe = StripeKit(
    secret_key="sk_live_...",
    webhook_secret="whsec_...",
)

# Create a customer
customer = await stripe.create_customer("user@example.com", name="Alice")

# Create a checkout session
session = await stripe.create_checkout_session(
    price_id="price_xxx",
    success_url="https://myapp.com/success?session_id={CHECKOUT_SESSION_ID}",
    cancel_url="https://myapp.com/pricing",
    customer_id=customer.id,
)

# Redirect the user to session.url
```

---

## Customers

```python
# Create
customer = await stripe.create_customer(
    "user@example.com",
    name="Alice",
    metadata={"user_id": "123"},
)

# Retrieve
customer = await stripe.get_customer("cus_xxx")

# Delete (also cancels all active subscriptions)
await stripe.delete_customer("cus_xxx")
```

---

## Checkout Sessions

```python
# Subscription (default)
session = await stripe.create_checkout_session(
    price_id="price_xxx",
    success_url="https://myapp.com/success?session_id={CHECKOUT_SESSION_ID}",
    cancel_url="https://myapp.com/pricing",
    customer_id="cus_xxx",        # attach to existing customer
    trial_days=14,                 # optional free trial
    allow_promotion_codes=True,    # let users enter promo codes
)

# One-time payment
session = await stripe.create_checkout_session(
    price_id="price_xxx",
    success_url="https://myapp.com/success",
    cancel_url="https://myapp.com/cart",
    mode="payment",
)

# New customer (no account yet)
session = await stripe.create_checkout_session(
    price_id="price_xxx",
    success_url="https://myapp.com/success",
    cancel_url="https://myapp.com/pricing",
    customer_email="new@example.com",  # pre-fill email
)

# Retrieve session (e.g. on success page)
session = await stripe.get_checkout_session(request.query_params["session_id"])
print(session.customer)  # Stripe customer ID
```

---

## Billing Portal

Let customers manage their subscription (cancel, upgrade, update payment method):

```python
portal = await stripe.create_portal_session(
    customer_id="cus_xxx",
    return_url="https://myapp.com/account",
)
# Redirect user to portal.url
```

---

## Subscriptions

```python
# Retrieve
sub = await stripe.get_subscription("sub_xxx")
print(sub.status)  # "active", "trialing", "past_due", "canceled", etc.

# Cancel at end of billing period (recommended)
sub = await stripe.cancel_subscription("sub_xxx")

# Cancel immediately
sub = await stripe.cancel_subscription("sub_xxx", at_period_end=False)

# List all active subscriptions for a customer
subs = await stripe.list_subscriptions("cus_xxx")
subs = await stripe.list_subscriptions("cus_xxx", status="all")
```

---

## Webhooks

Stripe sends events to your server when things happen — payment succeeded, subscription cancelled, etc. Always verify the signature before trusting the payload.

```python
from backendkit import Endpoint
from stripekit import StripeKit, WebhookVerificationError

stripe = StripeKit(secret_key="sk_...", webhook_secret="whsec_...")

@kit.endpoint("/webhooks/stripe", method="POST")
class StripeWebhookEndpoint(Endpoint[...]):
    async def handle(self, request) -> ...:
        body = await self.context.raw.body()
        signature = self.context.headers.get("stripe-signature", "")

        try:
            event = stripe.parse_webhook(body, signature)
        except WebhookVerificationError:
            raise BadRequestError("Invalid webhook signature")

        if event.type == "checkout.session.completed":
            session = event.data
            await handle_checkout_completed(session)

        elif event.type == "customer.subscription.deleted":
            subscription = event.data
            await handle_subscription_cancelled(subscription)

        elif event.type == "invoice.payment_failed":
            invoice = event.data
            await handle_payment_failed(invoice)

        return {"received": True}
```

### Common webhook events

| Event | When it fires |
|---|---|
| `checkout.session.completed` | User completes checkout — provision access |
| `customer.subscription.updated` | Plan changed, status changed |
| `customer.subscription.deleted` | Subscription ended — revoke access |
| `invoice.payment_succeeded` | Renewal payment went through |
| `invoice.payment_failed` | Payment failed — notify user |

---

## Integration with backendkit + dbkit

Typical SaaS subscription flow:

```python
from backendkit import Endpoint
from stripekit import StripeKit

stripe = StripeKit(secret_key=config.stripe_secret_key.get_secret_value())

# 1. On signup — create a Stripe customer and save the ID
@kit.endpoint("/users", method="POST")
class CreateUserEndpoint(Endpoint[CreateUserRequest, CreateUserResponse]):
    async def handle(self, request: CreateUserRequest) -> CreateUserResponse:
        user = await db.add(User(email=request.email, name=request.name))
        customer = await stripe.create_customer(request.email, name=request.name,
                                                metadata={"user_id": str(user.id)})
        user = await db.update(user, stripe_customer_id=customer.id)
        return CreateUserResponse(id=user.id)

# 2. On subscribe — create a checkout session
@kit.endpoint("/billing/checkout", method="POST")
class CheckoutEndpoint(Endpoint[CheckoutRequest, CheckoutResponse]):
    async def handle(self, request: CheckoutRequest) -> CheckoutResponse:
        user = await db.get_or_raise(User, request.user_id)
        session = await stripe.create_checkout_session(
            price_id=request.price_id,
            success_url="https://myapp.com/billing/success?session_id={CHECKOUT_SESSION_ID}",
            cancel_url="https://myapp.com/pricing",
            customer_id=user.stripe_customer_id,
        )
        return CheckoutResponse(checkout_url=session.url)

# 3. On webhook — update subscription status in DB
@kit.endpoint("/webhooks/stripe", method="POST")
class StripeWebhookEndpoint(Endpoint[...]):
    async def handle(self, request) -> ...:
        event = stripe.parse_webhook(
            await self.context.raw.body(),
            self.context.headers.get("stripe-signature", ""),
        )
        if event.type == "checkout.session.completed":
            session = event.data
            user = await db.first(select(User).where(
                User.stripe_customer_id == session.customer
            ))
            await db.update(user, subscription_status="active",
                            stripe_subscription_id=session.subscription)
        return {"ok": True}
```

---

## Testing

Mock the stripe client's `v1.*` methods directly:

```python
from unittest.mock import AsyncMock, MagicMock
from stripekit import StripeKit

async def test_creates_customer():
    stripe = StripeKit("sk_test_xxx")
    mock = MagicMock()
    mock.id = "cus_abc"
    stripe._client.v1.customers.create_async = AsyncMock(return_value=mock)

    customer = await stripe.create_customer("alice@example.com")
    assert customer.id == "cus_abc"
```
