---
id: 012
title: Consent-gated caller-audio recording
status: proposed
effort: medium
allowed_paths:
  - runtime/
  - studio_api/
  - docker-compose.yml
---
# 012 Consent-gated caller-audio recording

## Goal
Per-turn caller audio via LiveKit egress, only after consent and only with retention configured, served to the operator role in call review, with a deletion job.

## Non-goals
No audio in git or evidence.

## Interfaces
`GET /v1/calls/{id}/turns/{n}/audio` (404 without consent or retention).

## Invariants touched
I4.

## Tempting but wrong
Recording before consent.

## Acceptance tests
- no file exists for a call without consent
- the retention job deletes on schedule
