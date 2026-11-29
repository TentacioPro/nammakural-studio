"""Gemini Voice Fast-Path Adapter (Gemini 2.5 Flash OpenAI-Compatible Endpoint with Non-Thinking Mode).

Set GEMINI_API_KEY in your environment to run with Gemini's low-latency OpenAI-compatible endpoint
while keeping reasoning_effort="none" and automatic circuit-breaker fallback to Tier-0 CPU.
"""

from __future__ import annotations

import os
from typing import Optional

from civic_core.adapters.llm import LocalTemplatePlannerLLM, OpenAICompatibleFastLLM


def create_gemini_voice_llm(
    api_key: Optional[str] = None,
    model: str = "gemini-2.5-flash",
    timeout_ms: int = 3500,
) -> OpenAICompatibleFastLLM:
    return OpenAICompatibleFastLLM(
        base_url="https://generativelanguage.googleapis.com/v1beta/openai",
        model=model,
        api_key=api_key or os.getenv("GEMINI_API_KEY", ""),
        timeout_ms=timeout_ms,
        fallback=LocalTemplatePlannerLLM(),
    )
