"""Agent-level tests that run without keys: consent gate, number guard, LiveKit text-mode wiring."""

import asyncio

import pytest

from runtime.agents.civic import consent_answer
from runtime.agents.helpline import HelplineKB, check_sentence, numbers_in
from studio_api.seed import SEED_AGENTS


def test_consent_words():
    assert consent_answer("ஆமா") is True
    assert consent_answer("aama sollunga") is True
    assert consent_answer("வேண்டாம்") is False
    assert consent_answer("illa venda") is False
    assert consent_answer("இல்ல இல்ல. 3 நாளா எரியல்.") is None
    assert consent_answer("hello?") is None


def test_number_guard():
    assert numbers_in("call 1 9 1 3 now") == {"1913"}
    assert check_sentence("Call 1913.", {"1913"})[0]
    ok, bad = check_sentence("Or 044 2561 9206.", {"1913"})
    assert not ok and bad == {"04425619206"}


def test_kb_has_no_personal_numbers():
    kb = HelplineKB()
    for e in kb.entries:
        assert len(e["number"]) <= 4, e  # short codes only (I4)


def test_seed_configs_valid():
    from studio_api.app import validate_config

    for a in SEED_AGENTS:
        assert validate_config(a["config"]) == [], a["id"]


def test_civic_agent_runs_inside_livekit_session_text_mode():
    """The civic agent's llm_node runs under a real AgentSession (no audio), replies come from code."""
    from livekit.agents import AgentSession

    from civic_core.engine import CivicEngine
    from runtime.agents.civic import CivicAgent
    from runtime.agents.code_only_llm import CodeOnlyLLM

    async def go():
        decisions = []
        cfg = SEED_AGENTS[0]["config"]
        agent = CivicAgent(call_id="t1", config=cfg, engine=CivicEngine(), on_decision=decisions.append)

        async def _skip():
            return None

        agent.on_enter = _skip
        from runtime.factory import turn_handling_from

        async with AgentSession(llm=CodeOnlyLLM(), turn_handling=turn_handling_from(cfg, vad_available=False)) as s:
            await s.start(agent)
            r1 = await s.run(user_input="ஆமா")
            r1.expect.next_event().is_message(role="assistant")
            r2 = await s.run(user_input="Anna Nagar Tower Park back side-la streetlight rendu naala eriyala")
            msg = r2.expect.next_event().is_message(role="assistant")
        return decisions, msg

    decisions, _ = asyncio.run(go())
    assert decisions[0]["kind"] == "consent_granted"
    assert decisions[1]["kind"] == "flow_turn" and decisions[1]["filled_slots"].get("ward") == "Ward 103"


def test_code_only_llm_refuses():
    from runtime.agents.code_only_llm import CodeOnlyLLM

    with pytest.raises(RuntimeError):
        CodeOnlyLLM().chat(chat_ctx=None)


def test_recorder_accepts_decisions_with_kind_and_scrubs_pii():
    """Regression: build 6 first live call crashed because a decision's "kind" clashed with emit()."""
    from runtime.recorder import Recorder
    from runtime.worker import _decision_summary

    async def go():
        r = Recorder("c1", api_url="http://127.0.0.1:9", token="t")
        r.emit("decision", _decision_summary({"kind": "flow_turn", "tts_text": "call me on " + "9" * 10, "x": 1}))
        ev = r._q[-1]
        await r._client.aclose()
        return ev

    ev = asyncio.run(go())
    assert ev["kind"] == "decision" and ev["data"]["kind"] == "flow_turn"
    assert "9" * 10 not in ev["data"]["tts_text"] and "x" not in ev["data"]


def test_civic_llm_node_applies_each_user_message_once():
    """LiveKit may call llm_node twice for one message; the flow must not apply the turn twice."""
    from livekit.agents import llm as lkllm

    from civic_core.engine import CivicEngine
    from runtime.agents.civic import CivicAgent

    async def go():
        seen = []
        agent = CivicAgent(call_id="t2", config=SEED_AGENTS[0]["config"], engine=CivicEngine(), on_decision=seen.append)
        ctx = lkllm.ChatContext()
        ctx.add_message(role="user", content="aama")
        outs = []
        for _ in range(2):
            outs.append([c async for c in agent.llm_node(ctx, [], None)])
        return seen, outs

    seen, outs = asyncio.run(go())
    assert len(seen) == 1 and seen[0]["kind"] == "consent_granted"
    assert outs[0] == outs[1]


def test_seal_near_miss_and_duration_and_draft():
    from civic_core.draft import build_draft, normalise_duration
    from runtime.agents.civic import seal_near_miss

    for heard in ("உன்னோடி", "உனதி", "உருத்தி"):
        assert seal_near_miss(heard), heard
    for other in ("உறுதி", "ஆமா", "சரி", "நன்றி", "இல்ல இல்ல மூணு நாளா எரியல"):
        assert not seal_near_miss(other), other
    assert not seal_near_miss("முறுதி", {"முறுதி"})  # an accepted variant from a real call (build 5 L20)
    assert normalise_duration("ரெண்டு நாளா")["en"] == "2 days"
    assert normalise_duration("3 நாளாய்")["days"] == 3
    assert normalise_duration("ரொம்ப நாளா") is None
    d = build_draft({"category": "street_lighting", "location_address": "Tower Park Back Side",
                     "jurisdiction": "Greater Chennai Corporation - Zone 8 (Anna Nagar)", "duration": "ரெண்டு நாளா"}, "CASE-X", 1, sealed=True)
    assert "Anna Nagar" in d["subject_en"] and "2 days" in d["text"] and "NOT SENT" in d["text"]
    assert "Ward" not in d["body_en"]  # no ward given -> none invented


def test_meta_intents_and_repair_cause():
    from runtime.agents import civic_repair as rp

    al = ["streetlight", "தெருவிளக்கு", "தண்ணீர்"]
    assert rp.classify_meta("என்ன பண்ண முடியும்?", al) == "help"
    assert rp.classify_meta("ஹலோ", al) == "greeting"
    assert rp.classify_meta("ketukutha", al) == "hear_check"
    assert rp.classify_meta("இணைங்க.", al) == "human"
    assert rp.classify_meta("ஆமா", al, offered_human=True) == "human"
    assert rp.classify_meta("ஆமா", al) is None
    assert rp.classify_meta("hello streetlight eriyala", al) is None  # a complaint first
    assert rp.classify_meta("தண்ணீர் இணைப்பு உடைஞ்சிருக்கு", al) is None
    assert rp.classify_meta("water connection illa", ["water"]) is None
    assert rp.repair_cause("", 1.0) == "unheard"
    assert rp.repair_cause("கடைக்கு போனேன்", 0.3) == "unheard"
    assert rp.repair_cause("கடைக்கு போனேன்", 1.0) == "not_understood"
    assert rp.repair_cause("asdf", None) == "not_understood"  # typed text is never "couldn't hear"


def test_recorder_scrub_keeps_line_breaks_and_still_redacts():
    from runtime.recorder import scrub

    out = scrub("GRIEVANCE PETITION\nPhone: 98765 43210\n\nWard 103")
    assert out.split("\n")[0] == "GRIEVANCE PETITION" and "Ward 103" in out.split("\n")[3]
    assert "43210" not in out and "REDACTED" in out
