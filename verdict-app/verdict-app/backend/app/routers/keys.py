from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from app.database import get_db
from app.models import User, ApiKey
from app.schemas import ApiKeyOut, ApiKeyCreate
from app.auth import get_current_user

router = APIRouter(prefix="/v1/keys", tags=["keys"])


@router.get("", response_model=list[ApiKeyOut])
def list_keys(user: User = Depends(get_current_user)):
    return user.api_keys


@router.post("", response_model=ApiKeyOut)
def create_key(payload: ApiKeyCreate, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    key = ApiKey(user_id=user.id, label=payload.label)
    db.add(key)
    db.commit()
    db.refresh(key)
    return key


@router.delete("/{key_id}")
def revoke_key(key_id: str, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    key = db.get(ApiKey, key_id)
    if not key or key.user_id != user.id:
        raise HTTPException(status_code=404, detail="API key not found")
    key.revoked = True
    db.commit()
    return {"revoked": True}
