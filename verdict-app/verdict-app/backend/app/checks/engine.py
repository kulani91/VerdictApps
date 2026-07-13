import time
from dataclasses import dataclass, field

from app.config import settings
from app.checks.grounding import check_grounding
from app.checks.policy import check_policy_fallback
from app.checks import llm_judge


@dataclass
class EngineResult:
    verdict: str  # "pass" | "corrected" | "flagged" | "error"
    text: str
    original_text: str
    confidence: float
    flagged_claims: list[dict] = field(default_factory=list)
    checks_run: list[str] = field(default_factory=list)
    latency_ms: int = 0
    error: str = ""


async def run_check(
    response_text: str,
    source_docs: str,
    policy_rules: list[str],
    conversation_history: list[str],
    auto_correct: bool,
) -> EngineResult:
    start = time.perf_counter()
    checks_run: list[str] = []
    flagged: list[dict] = []
    confidence_signals: list[float] = []

    # 1. Always-on, free, local grounding check
    grounding_result = check_grounding(response_text, source_docs)
    checks_run.append("grounding")
    flagged.extend(grounding_result.flagged)
    if grounding_result.checked_sentences:
        clean_ratio = 1 - (len(grounding_result.flagged) / grounding_result.checked_sentences)
        confidence_signals.append(clean_ratio)

    # 2. Deeper semantic check via LLM, if configured
    used_llm = False
    if settings.llm_configured:
        try:
            judge_result = await llm_judge.judge(response_text, source_docs, conversation_history, policy_rules)
            checks_run.append("llm_judge")
            flagged.extend(judge_result.get("flagged", []))
            confidence_signals.append(float(judge_result.get("confidence", 0.5)))
            used_llm = True
        except Exception as e:
            checks_run.append("llm_judge_failed")
            confidence_signals.append(0.4)
    else:
        # 3. Fallback policy check only runs when the LLM judge isn't available
        #    to handle policy rules properly
        if policy_rules:
            policy_flags = check_policy_fallback(response_text, policy_rules)
            checks_run.append("policy_fallback")
            flagged.extend(policy_flags)

    # De-dupe flagged claims that overlap between checks (same sentence flagged twice)
    seen = set()
    deduped = []
    for f in flagged:
        key = f["claim"].strip().lower()
        if key not in seen:
            seen.add(key)
            deduped.append(f)
    flagged = deduped

    confidence = sum(confidence_signals) / len(confidence_signals) if confidence_signals else (0.5 if flagged else 0.9)
    confidence = max(0.0, min(1.0, confidence))

    corrected_text = response_text
    verdict = "pass"

    if flagged:
        if auto_correct and used_llm:
            try:
                corrected_text = await llm_judge.correct(response_text, source_docs, flagged)
                verdict = "corrected"
                checks_run.append("auto_correct")
            except Exception:
                verdict = "flagged"
                checks_run.append("auto_correct_failed")
        else:
            # We know something's wrong but either auto_correct is off, or we
            # have no LLM available to rewrite it — surface the flag, don't
            # silently pass it through, and don't fabricate a "fix" without an LLM.
            verdict = "flagged"

    latency_ms = int((time.perf_counter() - start) * 1000)

    return EngineResult(
        verdict=verdict,
        text=corrected_text if verdict == "corrected" else response_text,
        original_text=response_text,
        confidence=round(confidence, 3),
        flagged_claims=flagged,
        checks_run=checks_run,
        latency_ms=latency_ms,
    )
