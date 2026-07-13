"""
LLM-judge check and auto-correction.

Unlike grounding.py (free, local, lexical), this makes a real call to an LLM
provider to do semantic grounding, conversation-consistency, and policy-rule
checking in one pass, and to rewrite the response if something is flagged.

Requires OPENAI_API_KEY or ANTHROPIC_API_KEY to be set — if neither is
configured, callers should skip this check entirely (see checks/engine.py).
This module makes real network calls and is NOT executed/tested in the build
sandbox (network is disabled there); verify it against a real API key in your
own environment before relying on it.
"""
import json
import httpx

from app.config import settings

JUDGE_SYSTEM_PROMPT = """You are a strict fact-checking judge for AI-generated responses. \
You will be given: a response to check, optional source documents, optional prior \
conversation turns, and optional policy rules. 

Check the response for:
1. Claims that contradict or are not supported by the source documents
2. Claims that contradict something said earlier in the conversation
3. Violations of any policy rule given

Respond with ONLY valid JSON, no other text, in this exact shape:
{
  "flagged": [{"claim": "<exact sentence from the response>", "reason": "<why it's wrong, one sentence>", "check": "grounding|consistency|policy"}],
  "confidence": <float 0.0 to 1.0, your confidence the response overall is accurate>
}

If nothing is wrong, return an empty "flagged" list and a high confidence score."""

CORRECT_SYSTEM_PROMPT = """You are correcting an AI-generated response that contains flagged errors. \
Rewrite the response so the flagged claims are fixed using the source documents provided, \
while keeping the same tone, structure, and everything that was NOT flagged. \
Respond with ONLY the corrected response text — no preamble, no explanation, no quotes around it."""


async def _call_openai(system: str, user: str) -> str:
    async with httpx.AsyncClient(timeout=30) as client:
        resp = await client.post(
            "https://api.openai.com/v1/chat/completions",
            headers={"Authorization": f"Bearer {settings.openai_api_key}"},
            json={
                "model": settings.openai_model,
                "messages": [
                    {"role": "system", "content": system},
                    {"role": "user", "content": user},
                ],
                "temperature": 0,
            },
        )
        resp.raise_for_status()
        return resp.json()["choices"][0]["message"]["content"]


async def _call_anthropic(system: str, user: str) -> str:
    async with httpx.AsyncClient(timeout=30) as client:
        resp = await client.post(
            "https://api.anthropic.com/v1/messages",
            headers={
                "x-api-key": settings.anthropic_api_key,
                "anthropic-version": "2023-06-01",
            },
            json={
                "model": settings.anthropic_model,
                "max_tokens": 1024,
                "system": system,
                "messages": [{"role": "user", "content": user}],
            },
        )
        resp.raise_for_status()
        return resp.json()["content"][0]["text"]


async def _call_llm(system: str, user: str) -> str:
    if settings.llm_provider == "anthropic":
        if not settings.anthropic_api_key:
            raise RuntimeError("ANTHROPIC_API_KEY not configured")
        return await _call_anthropic(system, user)
    if not settings.openai_api_key:
        raise RuntimeError("OPENAI_API_KEY not configured")
    return await _call_openai(system, user)


async def judge(
    response_text: str,
    source_docs: str,
    conversation_history: list[str],
    policy_rules: list[str],
) -> dict:
    user_prompt = json.dumps({
        "response_to_check": response_text,
        "source_documents": source_docs or "(none provided)",
        "prior_conversation": conversation_history or [],
        "policy_rules": policy_rules or [],
    })
    raw = await _call_llm(JUDGE_SYSTEM_PROMPT, user_prompt)
    try:
        # models sometimes wrap JSON in ```json fences despite instructions
        cleaned = raw.strip().removeprefix("```json").removeprefix("```").removesuffix("```").strip()
        parsed = json.loads(cleaned)
        parsed.setdefault("flagged", [])
        parsed.setdefault("confidence", 0.5)
        for item in parsed["flagged"]:
            item.setdefault("check", "llm_judge")
        return parsed
    except (json.JSONDecodeError, KeyError):
        # fail safe: if the judge's output isn't parseable, don't silently pass —
        # surface it as a low-confidence, unflagged result so it's visible in logs
        return {"flagged": [], "confidence": 0.3, "judge_parse_error": raw[:500]}


async def correct(response_text: str, source_docs: str, flagged: list[dict]) -> str:
    user_prompt = json.dumps({
        "original_response": response_text,
        "source_documents": source_docs or "(none provided)",
        "flagged_issues": flagged,
    })
    return (await _call_llm(CORRECT_SYSTEM_PROMPT, user_prompt)).strip()
