---
id: 002
title: Civic grievance agent on build 5's core
status: done
effort: high
allowed_paths:
  - runtime/agents/civic.py
  - runtime/agents/code_only_llm.py
  - civic_core/
  - evals/suites/civic_golden.jsonl
  - evals/suites/civic_consent.jsonl
---
# 002 Civic grievance agent on build 5's core

## Goal
The civic agent's every reply comes from build 5's deterministic core (flow engine, NLU, safety table, PII firewall, double-confirm seal) behind `llm_node`. It has a spoken consent gate and a `CodeOnlyLLM` that raises if called. Each user message is applied once, even if LiveKit runs `llm_node` twice.

## Non-goals
No LLM wording. No change to build 5's routing data beyond spellings found in live STT output.

## Interfaces
`CivicAgent.handle_text(text) -> decision` (also used by evals and the text test). Decision kinds: `consent_*`, `flow_turn`, `seal_unclear`, `screen_confirm_refused`. A sealed decision carries `sealed_case` exactly once.

## Invariants touched
I2, I3, I4, I7.

## Tempting but wrong
Treating any 'இல்ல' as a refusal (that wiped a complaint live). Treating casual yes-words as seal words.

## Acceptance tests
- civic_golden 22/22 ×2
- civic_consent 6/6 ×2
- test_civic_agent_runs_inside_livekit_session_text_mode
- test_civic_llm_node_applies_each_user_message_once
