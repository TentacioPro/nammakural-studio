---
id: 011
title: Iteration 6 milestones F–K on v6
status: proposed
effort: high
allowed_paths:
  - civic_core/
  - postcall/
  - studio_api/
---
# 011 Iteration 6 milestones F–K on v6

## Goal
Port NammaKural PROMPT_ITERATION_6 onto this runtime:
- F: data packs;
- G: IMAP replies and SLA escalation;
- H: contract-driven intake;
- I: location pipeline;
- J: Postgres and migrations;
- K: measurement.

Acceptance comes from that prompt (16 routing golden cases).

## Non-goals
No real delivery partners.

## Interfaces
See `D:\NammaKural\docs\build\bundle\PROMPT_ITERATION_6.md`.

## Invariants touched
I1, I3, I7.

## Tempting but wrong
Building email addresses from patterns.

## Acceptance tests
- routing_golden_cases 16/16
- post-call tests for ACKNOWLEDGED/ESCALATED
