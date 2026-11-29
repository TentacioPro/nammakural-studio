---
id: 003
title: Helpline guide (LLM + retrieval + number check)
status: done
effort: medium
allowed_paths:
  - runtime/agents/helpline.py
  - runtime/knowledge/helplines.json
  - evals/suites/helpline.jsonl
---
# 003 Helpline guide (LLM + retrieval + number check)

## Goal
A second architecture proving the studio is generic. Sarvam `sarvam-105b` writes the replies. Retrieval over a small knowledge base of public short codes runs inside `llm_node` before every reply. Each streamed sentence is checked, and one with a number that wasn't retrieved is dropped before TTS.

## Non-goals
No filing and no cases. No personal or office phone numbers in the knowledge base.

## Interfaces
`HelplineKB.search(q, k)`, `check_sentence(sentence, allowed)`, and a decision of kind `rag_turn` carrying `retrieved`, `allowed_numbers` and `dropped_sentences`.

## Invariants touched
I1, I4, I7.

## Tempting but wrong
Retrieval in `on_user_turn_completed`: text-mode runs skip it, and the model invented 14422.

## Acceptance tests
- helpline 13/13 ×2 including 3 live LLM cases
- voice probe: 1913 for garbage, 1916 for water after barge-in
