import json
from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from app.database import get_db
from app.models import ApiKey, CheckLog, User
from app.schemas import CheckRequest, CheckResponse, FlaggedClaim
from app.auth import get_api_key
from app.checks.engine import run_check
from app.billing import usage_limit_exceeded

router = APIRouter(prefix="/v1", tags=["check"])


@router.post("/check", response_model=CheckResponse)
async def check(
    payload: CheckRequest,
    api_key: ApiKey = Depends(get_api_key),
    db: Session = Depends(get_db),
):
    user = db.get(User, api_key.user_id)
    if usage_limit_exceeded(db, user):
        raise HTTPException(
            status_code=429,
            detail="Monthly check limit reached for your plan. Upgrade at /v1/billing/checkout or wait for next billing period.",
        )

    result = await run_check(
        response_text=payload.response_text,
        source_docs=payload.source_docs,
        policy_rules=payload.policy_rules,
        conversation_history=payload.conversation_history,
        auto_correct=payload.auto_correct,
    )

    log = CheckLog(
        api_key_id=api_key.id,
        input_response=payload.response_text,
        source_docs_excerpt=payload.source_docs[:2000],
        policy_rules=json.dumps(payload.policy_rules),
        verdict=result.verdict,
        confidence=result.confidence,
        flagged_claims=json.dumps(result.flagged_claims),
        corrected_text=result.text if result.verdict == "corrected" else "",
        latency_ms=result.latency_ms,
        checks_run=json.dumps(result.checks_run),
    )
    db.add(log)
    db.commit()

    return CheckResponse(
        verdict=result.verdict,
        text=result.text,
        original_text=result.original_text,
        confidence=result.confidence,
        flagged_claims=[FlaggedClaim(**f) for f in result.flagged_claims],
        checks_run=result.checks_run,
        latency_ms=result.latency_ms,
    )
