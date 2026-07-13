from datetime import datetime
from typing import Optional
from pydantic import BaseModel, EmailStr, Field


# ---------- Auth ----------
class SignupRequest(BaseModel):
    email: EmailStr
    password: str = Field(min_length=8)


class LoginRequest(BaseModel):
    email: EmailStr
    password: str


class TokenResponse(BaseModel):
    access_token: str
    token_type: str = "bearer"


# ---------- API keys ----------
class ApiKeyOut(BaseModel):
    id: str
    key: str
    label: str
    created_at: datetime
    revoked: bool

    class Config:
        from_attributes = True


class ApiKeyCreate(BaseModel):
    label: str = "Default key"


# ---------- Check ----------
class CheckRequest(BaseModel):
    response_text: str = Field(..., description="The LLM's raw response to check")
    source_docs: str = Field(default="", description="Reference text to check claims against")
    policy_rules: list[str] = Field(default_factory=list, description="Plain-language rules, e.g. 'never quote a price'")
    conversation_history: list[str] = Field(default_factory=list, description="Prior turns, for consistency checking")
    auto_correct: bool = True


class FlaggedClaim(BaseModel):
    claim: str
    reason: str
    check: str  # which check flagged it: "grounding" | "consistency" | "policy" | "llm_judge"


class CheckResponse(BaseModel):
    verdict: str  # "pass" | "corrected" | "error"
    text: str     # the response to actually show the user (original or corrected)
    original_text: str
    confidence: float
    flagged_claims: list[FlaggedClaim]
    checks_run: list[str]
    latency_ms: int


# ---------- Usage ----------
class UsageOut(BaseModel):
    period_start: datetime
    checks_used: int
    checks_included: int
    plan: str


class CheckLogOut(BaseModel):
    id: str
    created_at: datetime
    verdict: str
    confidence: float
    latency_ms: int

    class Config:
        from_attributes = True
