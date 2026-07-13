from fastapi import APIRouter, Depends, HTTPException, Request
from sqlalchemy.orm import Session

from app.database import get_db
from app.models import User
from app.auth import get_current_user
from app.config import settings
from app import billing

router = APIRouter(prefix="/v1/billing", tags=["billing"])


@router.post("/checkout")
def checkout(user: User = Depends(get_current_user)):
    try:
        url = billing.create_checkout_session(
            user,
            success_url="http://localhost:8000/dashboard.html?upgraded=1",
            cancel_url="http://localhost:8000/dashboard.html",
        )
    except RuntimeError as e:
        raise HTTPException(status_code=501, detail=str(e))
    return {"checkout_url": url}


@router.post("/webhook")
async def webhook(request: Request, db: Session = Depends(get_db)):
    if not settings.stripe_webhook_secret:
        raise HTTPException(status_code=501, detail="STRIPE_WEBHOOK_SECRET not configured")
    import stripe

    payload = await request.body()
    sig_header = request.headers.get("stripe-signature", "")
    try:
        event = stripe.Webhook.construct_event(payload, sig_header, settings.stripe_webhook_secret)
    except Exception as e:
        raise HTTPException(status_code=400, detail=f"Invalid webhook signature: {e}")

    billing.handle_webhook_event(event, db)
    return {"received": True}
