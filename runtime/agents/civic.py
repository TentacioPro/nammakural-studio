"""Agent one: NammaKural civic grievance agent.

Architecture `civic_flow`: deterministic dialogue. Build 5's flow engine, NLU, safety guard,
privacy firewall and double-confirm seal decide every reply in code; no LLM writes the words.
LiveKit Agents supplies streaming STT/TTS, VAD, end of turn and barge-in around it.

Honesty rules kept from build 5 and tightened here:
- a sealed case is SEALED, never "submitted": it goes to the post-call outbox, which only a
  separate worker drains, and sandbox sends stop at SENT with sandbox=true;
- the seal needs two spoken confirmations, counted by the flow engine, not by a model;
- nothing is recorded before spoken consent, and "no" wipes the session.
"""

from __future__ import annotations

import logging
import re
import unicodedata
from typing import Any, AsyncIterable, Callable, Dict, Optional

from livekit.agents import Agent, llm
from livekit.agents.voice import ModelSettings

from civic_core.engine import CivicEngine
from runtime.agents.code_only_llm import CodeOnlyLLM

log = logging.getLogger("civic-agent")

_PUNCT = re.compile(r"[\s\.,!?।'\"-]+")

CONSENT_YES = {"ஆமாம்", "ஆமாங்க்", "aamam", "amam", "ok", "okay", "சரிதான்", "aama", "ama", "aamaa", "sari", "seri", "ok", "okay", "yes", "sure", "ஆமா", "ஆமாங்க", "ஆம்", "சரி", "சரிங்க", "சொல்லுங்க", "பண்ணுங்க"}
CONSENT_NO = {"no", "venda", "vendam", "illa", "illai", "வேண்டாம்", "இல்ல", "இல்லை", "முடியாது"}


def _norm(text: str) -> str:
    return _PUNCT.sub(" ", unicodedata.normalize("NFC", text or "").lower()).strip()


def consent_answer(text: str) -> Optional[bool]:
    """True/False for a clear yes/no, None when the reply is neither (ask again)."""
    toks = _norm(text).split()
    words = set(toks)
    # A refusal must be a short answer. "இல்ல இல்ல, மூணு நாளா எரியல" is a complaint, not a "no" (v6 voice probe).
    if words & CONSENT_NO and len(toks) <= 3:
        return False
    if words & CONSENT_YES and len(toks) <= 4:
        return True
    return None


def last_user_text(chat_ctx: llm.ChatContext) -> str:
    for item in reversed(chat_ctx.items):
        if getattr(item, "type", None) == "message" and item.role == "user":
            return item.text_content or ""
    return ""


class CivicAgent(Agent):
    def __init__(
        self,
        *,
        call_id: str,
        config: Dict[str, Any],
        engine: CivicEngine,
        on_decision: Optional[Callable[[Dict[str, Any]], None]] = None,
    ) -> None:
        super().__init__(instructions="Deterministic civic flow; replies come from code.", llm=CodeOnlyLLM())
        self.call_id = call_id
        self.cfg = config
        self.engine = engine
        self.on_decision = on_decision or (lambda d: None)
        self.consent_tries = 0
        self.ended = False

    @property
    def prompts(self) -> Dict[str, str]:
        return self.cfg.get("prompts", {})

    async def on_enter(self) -> None:
        self.session.say(self.prompts.get("consent", "வணக்கம்! உங்கள் புகாரை பதிவு செய்ய உங்கள் விவரங்களை குறித்துக்கொள்ளலாமா?"))

    async def handle_text(self, text: str) -> Dict[str, Any]:
        """One caller turn -> one decision record. Shared by the voice path and the evals."""
        if self.ended:
            return {"kind": "ignored_after_end", "tts_text": ""}
        if not self.engine.consent_given(self.call_id):
            ans = consent_answer(text)
            if ans is True:
                self.engine.grant_consent(self.call_id)
                d = {"kind": "consent_granted", "tts_text": self.prompts.get("after_consent", "கேக்குது, சொல்லுங்க — என்ன பிரச்சனை?")}
            elif ans is False:
                wipe = self.engine.withdraw_and_wipe(self.call_id)
                self.ended = True
                d = {"kind": "consent_refused", "wiped": wipe, "call_ended": True,
                     "tts_text": self.prompts.get("consent_refused", "சரிங்க, எதுவும் பதிவு செய்யவில்லை. நன்றி.")}
            else:
                self.consent_tries += 1
                if self.consent_tries >= int(self.cfg.get("consent_max_tries", 3)):
                    self.ended = True
                    d = {"kind": "consent_unclear_end", "call_ended": True,
                         "tts_text": self.prompts.get("consent_unclear_end", "ஒப்புதல் கிடைக்கவில்லை, அதனால் எதுவும் பதிவு செய்யவில்லை. நன்றி.")}
                else:
                    d = {"kind": "consent_reask", "tts_text": self.prompts.get("consent_reask", "ஆமா அல்லது வேண்டாம் என்று சொல்லுங்க.")}
            d["user_text"] = text
            self.on_decision(d)
            return d
        res = await self.engine.turn(self.call_id, text)
        res["user_text"] = text
        res["kind"] = "flow_turn"
        if res.get("case_status") == "APPROVED" and res.get("case_id") and not getattr(self, "_sealed_sent", False):
            # hand the sealed case to the studio API exactly once; the post-call worker takes it from there
            self._sealed_sent = True
            res["sealed_case"] = self.engine.case(res["case_id"])
        if res.get("call_ended"):
            self.ended = True
        self.on_decision(res)
        return res

    async def llm_node(
        self, chat_ctx: llm.ChatContext, tools: list, model_settings: ModelSettings
    ) -> AsyncIterable[str]:
        # The flow mutates case state, so each user message must be applied exactly once. LiveKit can run
        # llm_node more than once for the same message (preemptive generation, retries): replay the cached
        # decision instead of applying the turn again (seen as an intermittent CI failure).
        msg = next((i for i in reversed(chat_ctx.items) if getattr(i, "type", None) == "message" and i.role == "user"), None)
        key = (getattr(msg, "id", None), msg.text_content if msg else "")
        if getattr(self, "_last_key", None) == key and getattr(self, "_last_decision", None) is not None:
            d = self._last_decision
        else:
            d = await self.handle_text(key[1] or "")
            self._last_key, self._last_decision = key, d
        reply = d.get("tts_text") or ""
        if reply:
            yield reply
        if d.get("call_ended"):
            # hang up after the goodbye has played; the session closes the room
            self.session.shutdown(drain=True)
