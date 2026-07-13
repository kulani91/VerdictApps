"""
Usage tracking is real: every check is counted from CheckLog rows for the
current calendar month, and enforced before a check runs.

Stripe billing is a *correct but untested* integration stub — the checkout
session and webhook handler follow Stripe's real API shape, but this was
written without network access and has not been run against a live Stripe
account. Before going live: set STRIPE_SECRET_KEY / STRIPE_WEBHOOK_SECRET /
STRIPE_PRICE_ID_TEAM in .env, and test the whole flow in Stripe test mode.
"""
from datetime import datetime, timezone
from sqlalchemy.orm import Session
from sqlalchemy import func

from app.config import settings
from app.models import User, ApiKey, CheckLog

PLAN_LIMITS = {
    "starter": settings.free_tier_monthly_checks,
    "team": settings.team_tier_monthly_checks,
    "enterprise": None,  # None = unlimited
}


def current_period_start() -> datetime:
    now = datetime.now(timezone.utc)
    return now.replace(day=1, hour=0, minute=0, second=0, microsecond=0)


def checks_used_this_period(db: Session, user: User) -> int:
    period_start = current_period_start()
    key_ids = [k.id for k in user.api_keys]
    if not key_ids:
        return 0
    count = (
        db.query(func.count(CheckLog.id))
        .filter(CheckLog.api_key_id.in_(key_ids), CheckLog.created_at >= period_start)
        .scalar()
    )
    return count or 0


def usage_limit_exceeded(db: Session, user: User) -> bool:
    limit = PLAN_LIMITS.get(user.plan)
    if limit is None:
        return False
    return checks_used_this_period(db, user) >= limit


def included_checks(user: User) -> int | None:
    return PLAN_LIMITS.get(user.plan)


# ---------- Stripe (stub — see module docstring) ----------
def create_checkout_session(user: User, success_url: str, cancel_url: str) -> str:
    if not settings.stripe_secret_key:
        raise RuntimeError("STRIPE_SECRET_KEY not configured — set it in .env to enable billing")
    import stripe
    stripe.api_key = settings.stripe_secret_key

    session = stripe.checkout.Session.create(
        mode="subscription",
        customer_email=user.email,
        line_items=[{"price": settings.stripe_price_id_team, "quantity": 1}],
        success_url=success_url,
        cancel_url=cancel_url,
        client_reference_id=user.id,
    )
    return session.url


def handle_webhook_event(event: dict, db: Session) -> None:
    event_type = event.get("type", "")
    data = event.get("data", {}).get("object", {})

    if event_type == "checkout.session.completed":
        user_id = data.get("client_reference_id")
        user = db.get(User, user_id) if user_id else None
        if user:
            user.plan = "team"
            user.stripe_customer_id = data.get("customer", "")
            user.stripe_subscription_id = data.get("subscription", "")
            db.commit()

    elif event_type in ("customer.subscription.deleted", "customer.subscription.canceled"):
        sub_id = data.get("id", "")
        user = db.query(User).filter(User.stripe_subscription_id == sub_id).first()
        if user:
            user.plan = "starter"
            db.commit()
