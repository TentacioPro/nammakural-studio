---
id: 004
title: Studio API and UI
status: done
effort: high
allowed_paths:
  - studio_api/
  - studio/
---
# 004 Studio API and UI

## Goal
Our own operator studio:
- agents, a config editor with validation, versions and diff, a publish gate on eval runs, rollback;
- calls (live/all) and per-turn call review (timings, interruption, decision, providers frozen at start, receipts, QA tags, replay);
- text and voice test, evals with repeats, an overview (p50/p90 per stage), post-call, blueprint coverage;
- a citizen `/call` page.

Real data only; empty states name the endpoint they read.

## Non-goals
No environments or canary. No per-turn audio (spec 012). No build step for the UI.

## Interfaces
`/v1/*` operator routes (see README), `/v1/public/calls`, `/internal/*` worker routes, `/healthz`, `/readyz`.

## Invariants touched
I6, I7, I8.

## Tempting but wrong
Setting innerHTML from data. A one-level DOM flatten (it rendered `[object HTMLDivElement]`).

## Acceptance tests
- 13 screens × 1440/768/390: 0 console/page errors, 0 overflow, no junk text
- impeccable `[]` on rendered screens
- test_studio_api.py
