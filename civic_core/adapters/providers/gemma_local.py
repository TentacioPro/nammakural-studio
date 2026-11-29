"""Local Gemma 4 E2B Q4_K_M Adapter (Ollama / llama.cpp OpenAI-Compatible Fast Path).

Forces non-thinking mode (reasoning_effort="none") and prefix-cache-friendly prompt layout.
Recommended on GPU / Apple Silicon for sub-500ms TTFT; automatically falls back to Tier-0 CPU planner on timeout.
"""

from __future__ import annotations

import os
from typing import Optional

from civic_core.adapters.llm import LocalTemplatePlannerLLM, OpenAICompatibleFastLLM


def create_gemma4_e2b_llm(
    base_url: Optional[str] = None,
    model: Optional[str] = None,
    timeout_ms: int = 3500,
) -> OpenAICompatibleFastLLM:
    return OpenAICompatibleFastLLM(
        base_url=base_url or os.getenv("OVD_LLM_BASE_URL", "http://localhost:11434/v1"),
        model=model or os.getenv("OVD_LLM_MODEL", "gemma4:e2b-it-q4_K_M"),
        api_key=os.getenv("OVD_LLM_API_KEY", "ollama"),
        timeout_ms=timeout_ms,
        fallback=LocalTemplatePlannerLLM(),
    )
