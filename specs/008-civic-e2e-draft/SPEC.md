---
id: 008
title: Civic end to end: draft card, screen confirm, petition
status: done
effort: medium
allowed_paths:
  - runtime/agents/civic.py
  - runtime/worker.py
  - civic_core/draft.py
  - civic_core/adapters/nlu.py
  - studio/assets/civic-card.js
  - studio/call.html
  - evals/suites/civic_e2e.jsonl
---
# 008 Civic end to end: draft card, screen confirm, petition

## Goal
The caller sees a live draft card: collected facts, what's missing, confirmations, then the sealed petition with portal, call and copy. They can consent, confirm or type on screen. A screen confirm counts at most once per revision. Near-misses of உறுதி are never counted. The petition is a deterministic bilingual Tamil + English draft that keeps the locality, normalises the duration, says how to submit, and is stamped NOT SENT.

## Non-goals
No LLM rewriting of the petition. No sending (spec 005 sandbox only). No collecting the complainant's identity on the call.

## Interfaces
RPC `nk.control` `{action: consent|confirm|text|card, text?}`. Data `nk.card` `{stage, facts[], missing[], revision, confirmations, required, can_confirm, screen_confirm_used, petition?, submission?, case_id?}`. `build_draft(slots, case_id, revision, sealed)`.

## Invariants touched
I1, I2, I3, I7.

## Tempting but wrong
Accepting near-miss words as the seal. Letting both confirmations come from the screen. Inventing a ward or street.

## Acceptance tests
- civic_e2e 6/6 ×2
- probe 20261129-182337: sealed by voice + screen → SENT (sandbox)
- UI check: the text flow reaches `.nk-petition` with Anna Nagar / 2 days / NOT SENT / portal
