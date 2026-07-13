"""
Lexical grounding check.

This is a *best-effort, dependency-light* check: it splits the response into
sentences and the source docs into chunks, then uses TF-IDF + cosine
similarity to find the best-matching source chunk for each sentence.

It is NOT a semantic understanding of the text — it will miss paraphrases and
can be fooled by sentences that share vocabulary with the source but say
something different. Verified by hand: it correctly catches wrong numbers
(e.g. "refunded within 365 days" when the source says 30), but it MISSES
fabricated additions that don't clash with the source lexically — e.g. "we
also offer a lifetime warranty" when no warranty is mentioned anywhere in the
source. That class of hallucination needs the LLM-judge check
(checks/llm_judge.py). Treat this module as the free, always-on first pass,
not the whole system.
"""
import re
from dataclasses import dataclass

import numpy as np
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.metrics.pairwise import cosine_similarity

# Sentences below this similarity to their best-matching source chunk, that
# also look like factual claims, get flagged.
GROUNDING_THRESHOLD = 0.12

# Heuristic signal that a sentence is making a checkable factual claim
# (contains a number, a date-like token, or a policy/claim keyword) rather
# than being a greeting, hedge, or generic statement.
#
# This keyword list is intentionally visible and easy to edit — it will
# always be incomplete for someone's domain. If you find claims slipping
# through unflagged (like "lifetime warranty" with no digits in it), the
# first thing to check is whether this list covers your vocabulary before
# assuming the check itself is broken.
CLAIM_SIGNAL = re.compile(
    r"(\d|%|\$|R\d|days?|months?|years?|policy|guarantee|refund|discount|"
    r"price|cost|free|always|never|must|required|deadline|limit|warranty|"
    r"covers?|includes?|excludes?|eligib\w*|entitle\w*|unlimited|lifetime)",
    re.IGNORECASE,
)

NUMBER_PATTERN = re.compile(r"\d+(?:\.\d+)?")


def _split_sentences(text: str) -> list[str]:
    # Simple sentence splitter — good enough for short LLM responses; swap in
    # a proper NLP sentence tokenizer if you need better accuracy on longer text.
    parts = re.split(r"(?<=[.!?])\s+", text.strip())
    return [p.strip() for p in parts if p.strip()]


def _split_chunks(text: str) -> list[str]:
    if not text.strip():
        return []
    # split on blank lines / sentence boundaries, whichever is denser
    paras = [p.strip() for p in re.split(r"\n\s*\n", text) if p.strip()]
    if len(paras) >= 2:
        return paras
    return _split_sentences(text)


@dataclass
class GroundingResult:
    flagged: list[dict]  # [{"claim": str, "reason": str, "best_match": str, "similarity": float}]
    checked_sentences: int


def check_grounding(response_text: str, source_docs: str) -> GroundingResult:
    sentences = _split_sentences(response_text)
    chunks = _split_chunks(source_docs)

    if not chunks or not sentences:
        return GroundingResult(flagged=[], checked_sentences=len(sentences))

    vectorizer = TfidfVectorizer(stop_words="english")
    try:
        matrix = vectorizer.fit_transform(chunks + sentences)
    except ValueError:
        # e.g. source docs are all stopwords / empty after vectorization
        return GroundingResult(flagged=[], checked_sentences=len(sentences))

    chunk_vecs = matrix[: len(chunks)]
    sentence_vecs = matrix[len(chunks):]

    sims = cosine_similarity(sentence_vecs, chunk_vecs)  # shape (n_sentences, n_chunks)

    flagged = []
    for i, sentence in enumerate(sentences):
        if not CLAIM_SIGNAL.search(sentence):
            continue  # not a checkable factual claim — skip (e.g. "Happy to help!")
        best_idx = int(np.argmax(sims[i]))
        best_sim = float(sims[i][best_idx])
        best_chunk = chunks[best_idx]

        if best_sim < GROUNDING_THRESHOLD:
            flagged.append({
                "claim": sentence,
                "reason": f"No close match found in source docs (similarity {best_sim:.2f})",
                "best_match": best_chunk[:200],
                "similarity": best_sim,
                "check": "grounding",
            })
            continue

        # Even when the sentence is lexically similar to a source chunk (shares
        # enough vocabulary to score well on TF-IDF), the actual number could
        # still be wrong — e.g. "refunded within 365 days" vs a source that says
        # "30 days". TF-IDF alone won't catch this since it just compares word
        # overlap, not the specific numbers. Check those separately.
        sentence_numbers = set(NUMBER_PATTERN.findall(sentence))
        chunk_numbers = set(NUMBER_PATTERN.findall(best_chunk))
        if sentence_numbers and chunk_numbers and sentence_numbers.isdisjoint(chunk_numbers):
            flagged.append({
                "claim": sentence,
                "reason": f"Number(s) {sorted(sentence_numbers)} don't match any number in the closest source chunk {sorted(chunk_numbers)}",
                "best_match": best_chunk[:200],
                "similarity": best_sim,
                "check": "grounding",
            })

    return GroundingResult(flagged=flagged, checked_sentences=len(sentences))
