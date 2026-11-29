---
id: 013
title: Civic conversation repair and LLM understanding
status: done
effort: medium
allowed_paths:
  - runtime/agents/civic.py
  - runtime/agents/civic_repair.py
  - runtime/agents/civic_understand.py
  - civic_core/core/orchestrator.py
  - civic_core/engine.py
  - civic_core/adapters/llm.py
  - civic_core/adapters/nlu.py
  - civic_core/assets/config/locales/tamil_tanglish.yaml
  - studio_api/app.py
  - evals/suites/civic_repair.jsonl
  - evals/suites/civic_understanding.jsonl
---
# 013 Civic conversation repair and LLM understanding

## Goal
The civic agent handles a real caller, not only scripted complaints. The owner's first human call (29 Nov, rev 4) showed the failures. Rev 5 fixes them:
- **Meta turns:** help, greeting, "can you hear me" and "connect me" are answered at every state, consent included, then bridged back to what the flow needs.
- **Repair by cause:** "couldn't hear" only for empty text or STT confidence below 0.6. Otherwise the agent says what it heard, then gives examples, then offers typing.
- **No repeats:** the same reply is never spoken twice in a row.
- **No false handoff:** no human is ever offered; when asked, the agent says plainly that none exists.
- **Natural speech:** a Sarvam LLM reads collecting-stage turns into JSON that code checks before use.

## Non-goals
- No LLM-written replies; the civic `CodeOnlyLLM` still raises.
- No LLM at consent, read-back or seal.
- No new categories or places beyond the vocab pack and resolver.
- No human handoff queue.

## Interfaces
- `CivicAgent.handle_text(text, confidence=None)`: `confidence` comes from STT; `None` means typed text.
- `CivicEngine.turn(session, text, confidence, hints=None)` calls `VoiceOrchestrator.process_utterance(..., slot_hints=None)`. Hints fill only the slots the keyword NLU missed. A key listed in `_override` replaces a generic place.
- `civic_understand.read(text, cfg)` returns `{intent, category, place, duration_days, ms}` or `None`.
- `civic_understand.hints_from(reading, said, known)` builds the slot hints.
- Config `understanding: {llm, model, timeout_s}`.
- Decision fields: `repair {cause, level, goal}`, `repeat_avoided`, `handoff_available`, `understanding {intent, ms, hints}`, `meta_from_llm`.

## Invariants touched
I2 (text updated in AGENTS.md: the LLM reads, code decides), I3, I4 (eval cases are synthetic look-alikes, never the owner's transcript), I7.

## Tempting but wrong
- Letting the LLM set a category without a problem cue: it invented a pothole for a place-only turn (golden live-13).
- Accepting an LLM place the caller never said.
- Running the LLM on seal words.
- Saying "couldn't hear" when STT heard fine.
- Offering a human that doesn't exist.
- Copying the owner's transcript into fixtures.

## Acceptance tests
- `civic_repair` 13/13 ×2.
- `civic_understanding` 10/10 ×2 with the live LLM; without a key its LLM cases are skipped, never passed.
- golden 22/22, consent 6/6, e2e 6/6.
- `tests/test_agents.py::test_meta_intents_and_repair_cause`; `tests/test_studio_api.py::test_ingest_interrupted_reply_is_not_merged_into_the_next_turn`.
- Voice probes: `evidence/voice/voice-probe-civic-grievance-20261129-223606.json` (rev 4 repairs) and `...-230818.json` (rev 5: garbled greeting and natural phrasing understood, sealed).
