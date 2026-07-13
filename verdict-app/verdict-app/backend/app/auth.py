import hashlib
import hmac
import time
import base64
import json

from fastapi import Depends, HTTPException, status, Header
from passlib.context import CryptContext
from sqlalchemy.orm import Session

from app.config import settings
from app.database import get_db
from app.models import User, ApiKey

pwd_context = CryptContext(schemes=["bcrypt"], deprecated="auto")


def hash_password(password: str) -> str:
    return pwd_context.hash(password)


def verify_password(password: str, hashed: str) -> bool:
    return pwd_context.verify(password, hashed)


# --- Minimal signed session token (avoids pulling in a full JWT dependency) ---
# Format: base64(payload_json).base64(hmac_signature)
def create_session_token(user_id: str, ttl_seconds: int = 60 * 60 * 24 * 14) -> str:
    payload = {"sub": user_id, "exp": int(time.time()) + ttl_seconds}
    payload_bytes = json.dumps(payload).encode()
    payload_b64 = base64.urlsafe_b64encode(payload_bytes).decode()
    sig = hmac.new(settings.secret_key.encode(), payload_b64.encode(), hashlib.sha256).hexdigest()
    return f"{payload_b64}.{sig}"


def verify_session_token(token: str) -> str:
    try:
        payload_b64, sig = token.split(".")
        expected_sig = hmac.new(settings.secret_key.encode(), payload_b64.encode(), hashlib.sha256).hexdigest()
        if not hmac.compare_digest(sig, expected_sig):
            raise ValueError("bad signature")
        payload = json.loads(base64.urlsafe_b64decode(payload_b64.encode()))
        if payload["exp"] < time.time():
            raise ValueError("expired")
        return payload["sub"]
    except Exception:
        raise HTTPException(status_code=401, detail="Invalid or expired session token")


def get_current_user(
    authorization: str = Header(default=""),
    db: Session = Depends(get_db),
) -> User:
    if not authorization.startswith("Bearer "):
        raise HTTPException(status_code=401, detail="Missing bearer token")
    token = authorization.removeprefix("Bearer ").strip()
    user_id = verify_session_token(token)
    user = db.get(User, user_id)
    if not user:
        raise HTTPException(status_code=401, detail="User not found")
    return user


def get_api_key(
    x_api_key: str = Header(default=""),
    db: Session = Depends(get_db),
) -> ApiKey:
    if not x_api_key:
        raise HTTPException(status_code=401, detail="Missing X-API-Key header")
    key = db.query(ApiKey).filter(ApiKey.key == x_api_key, ApiKey.revoked == False).first()  # noqa: E712
    if not key:
        raise HTTPException(status_code=401, detail="Invalid or revoked API key")
    return key
