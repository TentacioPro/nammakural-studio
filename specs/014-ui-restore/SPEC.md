---
id: 014
title: Mockup UI on real data (citizen app + operator studio)
status: done
effort: high
allowed_paths:
  - studio/
  - studio_api/app.py
  - runtime/agents/civic.py
  - runtime/recorder.py
  - scripts/ui_check.py
  - evidence/ui/
---
# 014 Mockup UI on real data

## Goal
The 26-screen mockup (`D:\NammaKural\frontend\mockups\nammakural-revamp.html`) is ported onto real data, with the citizen and operator UIs kept separate.
- **Citizen `/call`** (`citizen.css/js`):
  - welcome and consent;
  - live call: voice ring, latest captions, petition slip from `nk.card`;
  - hazard alert;
  - read-back with confirm ticks;
  - sealed draft;
  - receipt with a status timeline;
  - My requests: case ids kept in this browser only.
- **Operator studio**:
  - Overview: funnel, alerts, providers;
  - Calls Live/All, refreshing while a call is live;
  - call review tabs: conversation, turn trace, state, event log, review;
  - 13 agent Configure panels that save a new revision;
  - Cases list and case view: petition, routing evidence, dispatch, audit.

## Non-goals
- Not yet ported: pipeline, flow graph, knowledge, quality & cost, releases, ops, citizen phone sign-in.
- No fake data. A panel without an endpoint shows an empty state that names the missing endpoint (lexicon, retention, integrations/approvals).

## Interfaces
- `GET /v1/public/cases/{id}`: status and timeline only; rate-limited; always returns the sandbox flag.
- `GET /v1/agents/{id}/runtime`: hazard rules, tools, slots, redaction kinds, checks before speech.
- `POST /v1/agents/{id}/hazard-test`.
- `/v1/overview` adds `funnel`, `alerts` and `providers`.
- `/v1/cases/{id}` adds `routing`, `receipts` and the petition (admin only).
- The `nk.card` packet adds `hazard` and `ended`.
- `window.NKCitizenPreview(card)` is a hook for the UI gate only.

## Invariants touched
I4 (the gate's DB copy must have real human calls deleted first), I6, I7 (the citizen page says that nothing reached an office).

## Tempting but wrong
- Rendering `null` through native `replaceChildren`.
- Screenshotting a real call into `evidence/`.
- Showing a petition to non-admin roles.
- Polling with no stop when the route changes.

## Acceptance tests
- `python scripts/ui_check.py --db <copy without human calls>`: 94 checks at 1440/768/390, 0 errors, 0 overflow.
- `impeccable detect --json` = `[]` on `evidence/ui/*.rendered.html` and the sources.
- `tests/test_studio_api.py::test_public_case_status_is_status_only_and_says_sandbox`, `::test_runtime_facts_and_hazard_tester`.
- `tests/test_agents.py::test_recorder_scrub_keeps_line_breaks_and_still_redacts`.
