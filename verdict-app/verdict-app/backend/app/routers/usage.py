from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.database import get_db
from app.models import User, CheckLog
from app.schemas import UsageOut, CheckLogOut
from app.auth import get_current_user
from app.billing import checks_used_this_period, included_checks, current_period_start

router = APIRouter(prefix="/v1/usage", tags=["usage"])


@router.get("", response_model=UsageOut)
def get_usage(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    limit = included_checks(user)
    return UsageOut(
        period_start=current_period_start(),
        checks_used=checks_used_this_period(db, user),
        checks_included=limit if limit is not None else -1,  # -1 = unlimited, for the dashboard to render "∞"
        plan=user.plan,
    )


@router.get("/logs", response_model=list[CheckLogOut])
def get_logs(limit: int = 50, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    key_ids = [k.id for k in user.api_keys]
    if not key_ids:
        return []
    return (
        db.query(CheckLog)
        .filter(CheckLog.api_key_id.in_(key_ids))
        .order_by(CheckLog.created_at.desc())
        .limit(limit)
        .all()
    )
