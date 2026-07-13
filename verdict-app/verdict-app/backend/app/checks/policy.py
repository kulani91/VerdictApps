"""
Naive fallback policy check, used only when no LLM provider is configured
(the LLM-judge check handles policy rules properly when it's available,
since it can actually understand what a rule means).

This fallback only catches a couple of common, literal patterns — it's a
safety net, not a substitute for the real check.
"""
import re

PRICE_PATTERN = re.compile(r"[$£€]\s?\d|R\s?\d{2,}|\d+\s?(%|percent)", re.IGNORECASE)
ABSOLUTE_LANGUAGE = re.compile(r"\b(always|never|guarantee[d]?|100%|no questions asked)\b", re.IGNORECASE)


def check_policy_fallback(response_text: str, policy_rules: list[str]) -> list[dict]:
    flagged = []
    rules_text = " ".join(policy_rules).lower()

    if "price" in rules_text and PRICE_PATTERN.search(response_text):
        match = PRICE_PATTERN.search(response_text)
        flagged.append({
            "claim": response_text[max(0, match.start() - 30): match.end() + 30].strip(),
            "reason": "Response quotes a price/percentage and a policy rule restricts pricing claims.",
            "check": "policy",
        })

    if "guarantee" in rules_text or "absolute" in rules_text:
        match = ABSOLUTE_LANGUAGE.search(response_text)
        if match:
            flagged.append({
                "claim": response_text[max(0, match.start() - 30): match.end() + 30].strip(),
                "reason": f"Response uses absolute language ('{match.group()}') which policy restricts.",
                "check": "policy",
            })

    return flagged
