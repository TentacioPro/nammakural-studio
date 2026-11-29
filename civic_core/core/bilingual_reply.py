"""Bilingual Reply Parsing & Clause-Level TTS Chunking (C43, C45, H3).

Provides:
- parse_bilingual_json(): parses LLM JSON {"display_text", "tts_text"} safely with fallback
- split_tts_clauses(): splits Tamil/English replies at clause boundaries (? . ! , ।) for low-TTFB TTS
- contains_tamil_script(): verifies Rule H3 (Tamil Unicode tts_text)
"""

from __future__ import annotations

import json
import re
from typing import List, Tuple

_CLAUSE_SPLIT_RE = re.compile(r"(?<=[.!?,।])\s+")
_TAMIL_RE = re.compile(r"[\u0B80-\u0BFF]")


def contains_tamil_script(text: str) -> bool:
    return bool(_TAMIL_RE.search(text or ""))


def split_tts_clauses(text: str, max_len: int = 480) -> List[str]:
    cleaned = (text or "").strip()
    if not cleaned:
        return []
    parts = [p.strip() for p in _CLAUSE_SPLIT_RE.split(cleaned) if p.strip()]
    out: List[str] = []
    for p in parts:
        while len(p) > max_len:
            cut = p.rfind(" ", 0, max_len)
            if cut <= 0:
                cut = max_len
            out.append(p[:cut].strip())
            p = p[cut:].strip()
        if p:
            out.append(p)
    return out


def parse_bilingual_json(raw_output: str) -> Tuple[str, str]:
    """Parses {"display_text": ..., "tts_text": ...} from LLM output, falling back cleanly."""
    s = (raw_output or "").strip()
    if not s:
        return "", ""
    # Strip markdown code fences if present
    if s.startswith("```"):
        s = re.sub(r"^```(?:json)?\s*", "", s)
        s = re.sub(r"\s*```$", "", s)
    try:
        obj = json.loads(s)
        if isinstance(obj, dict):
            disp = str(obj.get("display_text") or obj.get("reply") or "").strip()
            tts = str(obj.get("tts_text") or disp).strip()
            if disp or tts:
                return disp or tts, tts or disp
    except Exception:
        pass
    return s, s
