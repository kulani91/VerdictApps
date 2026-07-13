import uuid
import secrets
from datetime import datetime, timezone

from sqlalchemy import String, DateTime, ForeignKey, Integer, Float, Text, Boolean
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database import Base


def _uuid() -> str:
    return str(uuid.uuid4())


def _now() -> datetime:
    return datetime.now(timezone.utc)


def generate_api_key() -> str:
    # vd_live_ prefix makes keys recognizable/greppable, like Stripe's sk_live_ pattern
    return f"vd_live_{secrets.token_urlsafe(32)}"


class User(Base):
    __tablename__ = "users"

    id: Mapped[str] = mapped_column(String, primary_key=True, default=_uuid)
    email: Mapped[str] = mapped_column(String, unique=True, index=True)
    hashed_password: Mapped[str] = mapped_column(String)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=_now)

    plan: Mapped[str] = mapped_column(String, default="starter")  # starter | team | enterprise
    stripe_customer_id: Mapped[str] = mapped_column(String, default="")
    stripe_subscription_id: Mapped[str] = mapped_column(String, default="")

    api_keys: Mapped[list["ApiKey"]] = relationship(back_populates="user", cascade="all, delete-orphan")


class ApiKey(Base):
    __tablename__ = "api_keys"

    id: Mapped[str] = mapped_column(String, primary_key=True, default=_uuid)
    key: Mapped[str] = mapped_column(String, unique=True, index=True, default=generate_api_key)
    label: Mapped[str] = mapped_column(String, default="Default key")
    user_id: Mapped[str] = mapped_column(String, ForeignKey("users.id"))
    created_at: Mapped[datetime] = mapped_column(DateTime, default=_now)
    revoked: Mapped[bool] = mapped_column(Boolean, default=False)

    user: Mapped["User"] = relationship(back_populates="api_keys")
    logs: Mapped[list["CheckLog"]] = relationship(back_populates="api_key", cascade="all, delete-orphan")


class CheckLog(Base):
    """One row per /v1/check call. This is both the audit trail and the usage-billing record."""
    __tablename__ = "check_logs"

    id: Mapped[str] = mapped_column(String, primary_key=True, default=_uuid)
    api_key_id: Mapped[str] = mapped_column(String, ForeignKey("api_keys.id"))
    created_at: Mapped[datetime] = mapped_column(DateTime, default=_now, index=True)

    input_response: Mapped[str] = mapped_column(Text)
    source_docs_excerpt: Mapped[str] = mapped_column(Text, default="")
    policy_rules: Mapped[str] = mapped_column(Text, default="")  # JSON-encoded list

    verdict: Mapped[str] = mapped_column(String)  # "pass" | "corrected" | "error"
    confidence: Mapped[float] = mapped_column(Float, default=0.0)
    flagged_claims: Mapped[str] = mapped_column(Text, default="")  # JSON-encoded list
    corrected_text: Mapped[str] = mapped_column(Text, default="")
    latency_ms: Mapped[int] = mapped_column(Integer, default=0)
    checks_run: Mapped[str] = mapped_column(Text, default="")  # JSON-encoded list of check names

    api_key: Mapped["ApiKey"] = relationship(back_populates="logs")
