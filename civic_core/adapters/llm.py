"""Pluggable Reasoning / LLM Adapters (Natural Tier-0 CPU Conversational Planner + Tier-1/2 OpenAI-Compatible Fast Path).

Iteration 5 Fixes (E3, E5, L14, L19, L29, L44, L46):
- Zero Latin words in Tamil `tts_text` (converts landmarks & agencies to Tamil script).
- Read-back is concise (< 160 chars, 1 question: issue, place, duration, 'சரியா?').
- 0.75x speaking rate ONLY for digits (phone/OTP), 1.1x default.
- Phone read-back never glues the full complaint read-back onto the same turn (L46).
- Mirrors English for pure-English callers (L44/C45).
"""

from __future__ import annotations

import json
import re
from typing import Any, Dict, List, Optional

import httpx

from civic_core.core.contracts import AgentStep, LLMAdapter


_DEFAULT_ACKS = [
    "Got it, thanks.",
    "Thanks for letting me know.",
    "Alright, I've noted that down.",
    "Makes sense, thank you.",
    "Sure thing, I have that.",
]


def _format_grouped_phone(digits: str) -> str:
    clean = "".join(ch for ch in str(digits or "") if ch.isdigit())
    if len(clean) == 10:
        return f"{clean[:5]} {clean[5:]}"
    return clean


def _to_tamil_spoken(text: str, landmark_map: Dict[str, str], agency_map: Dict[str, str], keep: Optional[set] = None) -> str:
    """Replaces known Latin agency/landmark names with Tamil script for clean Tamil TTS (E5)."""
    out = text or ""
    for eng, ta in sorted(agency_map.items(), key=lambda kv: len(kv[0]), reverse=True):
        if eng in out:
            out = out.replace(eng, ta)
    for eng, ta in sorted(landmark_map.items(), key=lambda kv: len(kv[0]), reverse=True):
        out = re.sub(re.escape(eng), ta, out, flags=re.IGNORECASE)
    # Strip leftover stray Latin words of 3+ chars in Tamil TTS (except numbers)
    # v6: except the caller's own place words ("Mylapore"): stripping them left read-backs with no place at all
    keep_l = {w.lower() for w in (keep or set())}
    out = re.sub(r"\b[A-Za-z]{3,}\b", lambda m: m.group(0) if m.group(0).lower() in keep_l else "", out)
    out = re.sub(r"\s{2,}", " ", out).strip()
    return out


class LocalTemplatePlannerLLM(LLMAdapter):
    """Zero-key CPU conversational planner that adapts naturally to locale, language mirror, and pacing."""

    async def plan_turn(
        self,
        system_prompt: str,
        mission_state_card: Dict[str, Any],
        redacted_user_text: str,
        allowed_tools: List[str],
        epoch: int,
    ) -> AgentStep:
        caller_lang = mission_state_card.get("caller_language", "ta")
        is_tamil = bool(mission_state_card.get("is_tamil_locale", False)) and caller_lang != "en"
        persona: Dict[str, Any] = mission_state_card.get("locale_persona", {})
        cat_labels_ta: Dict[str, str] = mission_state_card.get("category_labels_ta", {})
        landmark_map: Dict[str, str] = mission_state_card.get("landmark_labels_ta", {})
        agency_map: Dict[str, str] = mission_state_card.get("agency_labels_ta", {})

        acks: List[str] = mission_state_card.get("natural_acknowledgements") or (
            ["சரிங்க, குறித்துக்கொண்டேன்.", "புரிந்தது, நன்றி."] if is_tamil else _DEFAULT_ACKS
        )
        recent = set(mission_state_card.get("recent_openers", []))
        opener = next((a for a in acks if a not in recent), acks[0])

        goal = mission_state_card.get("suggested_next_goal", "")
        prompt_hint = mission_state_card.get(
            "next_prompt",
            "எப்படி உதவலாம்?" if is_tamil else "How can I help you today?",
        )
        was_fallback = bool(mission_state_card.get("was_fallback", False))
        just_updated: List[str] = mission_state_card.get("just_updated_keys", [])
        filled = mission_state_card.get("filled_slots", {})
        sentiment = mission_state_card.get("caller_sentiment", "neutral")

        # L29/L46: 0.75x slow pace ONLY for digits (phone/OTP)!
        is_digits_readback = "contact_phone" in just_updated

        if goal == "seal_draft":
            display = prompt_hint
        elif is_digits_readback and (mission_state_card.get("grouped_phone_readback") or filled.get("contact_phone")):
            # L46 & D6: Ask ONLY the grouped phone read-back (1 question max, never glued to complaint read-back!)
            grouped = mission_state_card.get("grouped_phone_readback") or _format_grouped_phone(str(filled.get("contact_phone", "")))
            if is_tamil:
                tpl = persona.get("phone_readback_template", "உங்கள் தொலைபேசி எண் {grouped_phone} — சரியா?")
                display = tpl.format(grouped_phone=grouped)
            else:
                display = f"I noted your phone number as {grouped}. Is that right?"
        elif was_fallback:
            display = prompt_hint
        elif goal == "confirm_draft":
            # L14: Concise read-back alone (no redundant prefix, <= 160 chars, 1 question)
            display = prompt_hint
        elif just_updated:
            if is_tamil:
                if sentiment == "urgent_distress":
                    bridges = persona.get("urgent_empathy_bridges", ["இது அவசரமான விஷயம்—உடனே குறித்துக்கொள்கிறேன்."])
                    context_ack = bridges[0]
                elif "category" in just_updated and filled.get("category"):
                    cat_ta = cat_labels_ta.get(str(filled["category"]), "பொது புகார்")
                    tpl = persona.get("category_ack_template", "{category_ta} பிரச்சனையாக குறித்துக்கொண்டேன்.")
                    context_ack = tpl.format(category_ta=cat_ta)
                else:
                    context_ack = opener
            else:
                if "category" in just_updated and filled.get("category"):
                    cat_nice = str(filled["category"]).replace("_", " ")
                    context_ack = f"I've noted this as a {cat_nice} issue."
                elif "location_address" in just_updated and filled.get("location_address"):
                    context_ack = f"Got it, {filled['location_address']}."
                else:
                    context_ack = opener
            display = f"{context_ack} {prompt_hint}"
        else:
            display = prompt_hint

        place_words = set(re.findall(r"[A-Za-z]{3,}", str(filled.get("location_address") or "")))
        tts = _to_tamil_spoken(display, landmark_map, agency_map, keep=place_words) if is_tamil else display
        return AgentStep(
            display_text=display,
            tts_text=tts,
            tool_calls=(),
            state_patch={"opener_used": opener},
            is_critical_readback=is_digits_readback,
            epoch=epoch,
        )


class OpenAICompatibleFastLLM(LLMAdapter):
    """Tier-1 / Tier-2 adapter for Gemma 4 E2B, Sarvam, Gemini, or any OpenAI-compatible fast server."""

    def __init__(
        self,
        base_url: str,
        model: str,
        api_key: str = "",
        timeout_ms: int = 4000,
        fallback: Optional[LLMAdapter] = None,
    ) -> None:
        self.base_url = base_url.rstrip("/")
        self.model = model
        self.api_key = api_key
        self.timeout_s = timeout_ms / 1000.0
        self.fallback = fallback or LocalTemplatePlannerLLM()

    async def plan_turn(
        self,
        system_prompt: str,
        mission_state_card: Dict[str, Any],
        redacted_user_text: str,
        allowed_tools: List[str],
        epoch: int,
    ) -> AgentStep:
        if not self.base_url:
            return await self.fallback.plan_turn(
                system_prompt, mission_state_card, redacted_user_text, allowed_tools, epoch
            )

        headers = {"Content-Type": "application/json"}
        if self.api_key:
            headers["Authorization"] = f"Bearer {self.api_key}"

        compact_card = {
            k: v
            for k, v in mission_state_card.items()
            if k not in ("natural_acknowledgements", "locale_persona", "category_labels_ta", "landmark_labels_ta", "agency_labels_ta")
        }
        payload: Dict[str, Any] = {
            "model": self.model,
            "reasoning_effort": "none",
            "temperature": 0.35,
            "max_tokens": 130,
            "messages": [
                {"role": "system", "content": system_prompt},
                {
                    "role": "user",
                    "content": (
                        f"COMPASS_STATE: {json.dumps(compact_card, sort_keys=True)}\n"
                        f"CALLER_SAID: {redacted_user_text}\n"
                        "Reply naturally in 1-2 short spoken sentences."
                    ),
                },
            ],
        }
        try:
            async with httpx.AsyncClient(timeout=self.timeout_s) as client:
                resp = await client.post(f"{self.base_url}/chat/completions", headers=headers, json=payload)
                resp.raise_for_status()
                data = resp.json()
                text = data["choices"][0]["message"]["content"].strip()
                return AgentStep(display_text=text, tts_text=text, is_critical_readback=False, epoch=epoch)
        except Exception:
            return await self.fallback.plan_turn(
                system_prompt, mission_state_card, redacted_user_text, allowed_tools, epoch
            )


def generate_formal_petition(slots: Dict[str, Any], case_id: str, draft_revision: int) -> str:
    """Two-register split (L38/C43): formal bilingual Tamil + English officer-ready petition generated from slots."""
    category = str(slots.get("category", "general_grievance")).replace("_", " ").title()
    loc = str(slots.get("location_address", "Unspecified"))
    ward = str(slots.get("ward", "Not specified (abstained)"))
    dist = str(slots.get("district", "Tamil Nadu"))
    dur = str(slots.get("duration", "Not specified"))
    agency = str(slots.get("target_agency", "Concerned Municipal Department"))
    desc = str(slots.get("issue_description", f"{category} reported at {loc}."))

    return (
        f"OFFICIAL CITIZEN GRIEVANCE PETITION / குடிமக்கள் புகார் மனு\n"
        f"Case Reference: {case_id} (Revision {draft_revision})\n"
        f"To / பெறுநர்: {agency}\n"
        f"District / மாவட்டம்: {dist} | Jurisdiction: {slots.get('jurisdiction', dist)} | Ward: {ward}\n"
        f"Category / வகை: {category}\n"
        f"Location / இடம்: {loc}\n"
        f"Duration / காலம்: {dur}\n"
        f"Complainant: {slots.get('caller_name', 'Provided at Portal Handoff')} | Contact: {slots.get('contact_phone', 'Provided at Portal Handoff')}\n\n"
        f"Subject (EN): Formal request for resolution of {category.lower()} issue at {loc} ({dist}).\n"
        f"பொருள் (TA): {loc} பகுதியில் உள்ள {category} பிரச்சனையை சரிசெய்ய வேண்டுகோள்.\n\n"
        f"Formal Statement:\n"
        f"A citizen reported a {category.lower()} issue at {loc} (Ward: {ward}, District: {dist}), ongoing for {dur}. "
        f"Prompt inspection and corrective action are requested.\n\n"
        f"Original Citizen Note (separate from formal body):\n{desc}\n"
    )
