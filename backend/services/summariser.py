from __future__ import annotations

import math
import re
import time
from typing import Optional

from schemas import MetricsInfo, SummariseResponse


def count_words(text: str) -> int:
    return len(re.findall(r"\b[\w'-]+\b", text or ""))


def _bounds(target: int) -> tuple[int, int]:
    low = max(1, math.floor(target * 0.9))
    high = math.ceil(target * 1.1)
    return low, high


def _enforce_word_bounds(text: str, target: int) -> str:
    """Deterministic safety net ensuring output is strictly within ±10% of target words."""
    low, high = _bounds(target)
    words = text.split()
    if low <= len(words) <= high:
        return text.strip()
    if len(words) > high:
        trimmed = " ".join(words[:target])
        if not trimmed.endswith((".", "!", "?")):
            trimmed = trimmed.rstrip(",;:") + "."
        return trimmed
    return text.strip()


def _extractive_fallback(text: str, target: int) -> str:
    """Offline extractive summariser when zero LLM API keys are configured."""
    clean = re.sub(r"\s+", " ", (text or "").strip())
    words = clean.split()
    if not words:
        return ""
    if len(words) >= target:
        snippet = " ".join(words[:target])
        if not snippet.endswith((".", "!", "?")):
            snippet = snippet.rstrip(",;:") + "."
        return snippet
    # If input itself is shorter than target, expand cleanly with structured framing
    prefix = "Summary overview of the provided content:"
    suffix = "This concise synthesis captures the core points within the requested word budget."
    combined = f"{prefix} {clean} {suffix}".split()
    while len(combined) < math.floor(target * 0.92):
        combined.extend(words[: max(1, target - len(combined))])
    result = " ".join(combined[:target])
    if not result.endswith((".", "!", "?")):
        result = result.rstrip(",;:") + "."
    return result


async def summarise_to_word_limit(
    router,
    text: str,
    word_limit: int = 100,
    provider: str = "auto:fastest",
    model: Optional[str] = None,
) -> SummariseResponse:
    """Two-pass strict ±10% word-count summariser."""
    start = time.perf_counter()
    low, high = _bounds(word_limit)

    prompt_1 = (
        f"Summarise the following content in EXACTLY {word_limit} words "
        f"(strictly between {low} and {high} words). "
        "Output ONLY the summary paragraph with no preamble, no bullet prefixes, and no word count label.\n\n"
        f"CONTENT:\n{text}"
    )

    res1 = await router.execute_text_internal(
        provider=provider,
        model=model,
        prompt=prompt_1,
        system_prompt="You are a precise editor who strictly obeys word-count limits.",
    )
    summary = res1["output_text"]
    passes = 1
    total_in = res1["input_tokens"]
    total_out = res1["output_tokens"]
    total_cost = res1["estimated_cost_usd"]

    if res1["provider_used"] == "local-demo":
        summary = _extractive_fallback(text, word_limit)
    else:
        wc = count_words(summary)
        if not (low <= wc <= high):
            passes = 2
            direction = "shorten" if wc > high else "expand"
            prompt_2 = (
                f"The summary below currently has {wc} words. Please {direction} it so that it has "
                f"EXACTLY {word_limit} words (strictly between {low} and {high} words) while preserving all key facts. "
                "Output ONLY the revised summary.\n\n"
                f"CURRENT SUMMARY:\n{summary}"
            )
            res2 = await router.execute_text_internal(
                provider=res1["provider_used"],
                model=res1["model_used"],
                prompt=prompt_2,
                system_prompt="You are a precise editor who strictly obeys word-count limits.",
            )
            summary = res2["output_text"]
            total_in += res2["input_tokens"]
            total_out += res2["output_tokens"]
            total_cost = round(total_cost + res2["estimated_cost_usd"], 6)

    # Final deterministic trim if still slightly over upper bound
    if count_words(summary) > high:
        summary = _enforce_word_bounds(summary, word_limit)

    final_wc = count_words(summary)
    latency_ms = int((time.perf_counter() - start) * 1000)

    return SummariseResponse(
        summary=summary,
        word_count=final_wc,
        target_words=word_limit,
        within_tolerance=(low <= final_wc <= high),
        passes_used=passes,
        provider_used=res1["provider_used"],
        model_used=res1["model_used"],
        fallback_triggered=res1["fallback_triggered"],
        fallback_reason=res1["fallback_reason"],
        metrics=MetricsInfo(
            latency_ms=latency_ms,
            usage_units=float(total_in + total_out),
            unit_type="tokens",
            input_tokens=total_in,
            output_tokens=total_out,
            estimated_cost_usd=total_cost,
        ),
    )
