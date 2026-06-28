import os
import stripe

stripe.api_key = os.getenv("STRIPE_SECRET_KEY", "")

PLANS = {
    "pro": {
        "name": "Pro",
        "price": 19,
        "period": "month",
        "price_id_env": "STRIPE_PRO_PRICE_ID",
        "features": [
            "Unlimited video exports",
            "TikTok auto-posting",
            "Scheduled posts queue",
            "All filters & speed effects",
            "AI viral captions",
            "Trending sound insights",
            "Priority email support",
        ],
        "cta": "Start Pro — $19/mo",
    },
    "agency": {
        "name": "Agency",
        "price": 79,
        "period": "month",
        "price_id_env": "STRIPE_AGENCY_PRICE_ID",
        "features": [
            "Everything in Pro",
            "5 team seats",
            "API access",
            "White-label export watermark",
            "Bulk scheduling (up to 100 posts)",
            "Advanced analytics dashboard",
            "Dedicated Slack support",
        ],
        "cta": "Start Agency — $79/mo",
    },
}


def get_price_id(plan):
    env_key = PLANS[plan]["price_id_env"]
    return os.getenv(env_key, "")


def create_checkout_session(user_id, user_email, plan, success_url, cancel_url):
    price_id = get_price_id(plan)
    if not price_id:
        raise ValueError(f"Stripe price ID not configured. Set {PLANS[plan]['price_id_env']} in .env")
    session = stripe.checkout.Session.create(
        customer_email=user_email,
        line_items=[{"price": price_id, "quantity": 1}],
        mode="subscription",
        success_url=success_url + "?session_id={CHECKOUT_SESSION_ID}",
        cancel_url=cancel_url,
        metadata={"user_id": str(user_id), "plan": plan},
        allow_promotion_codes=True,
    )
    return session.url


def create_billing_portal(customer_id, return_url):
    session = stripe.billing_portal.Session.create(
        customer=customer_id,
        return_url=return_url,
    )
    return session.url


def construct_webhook_event(payload, sig_header):
    secret = os.getenv("STRIPE_WEBHOOK_SECRET", "")
    return stripe.Webhook.construct_event(payload, sig_header, secret)
