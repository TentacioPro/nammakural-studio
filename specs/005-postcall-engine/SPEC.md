---
id: 005
title: Post-call engine (Dograh patterns)
status: done
effort: medium
allowed_paths:
  - postcall/
  - studio_api/cases.py
---
# 005 Post-call engine (Dograh patterns)

## Goal
A separate process finalises each call with a lease token and per-step checkpoints (summary → QA sample → case outbox → webhook), and a sweeper recovers expired leases. It then drains the outbox with backoff and a dead-letter queue. It writes receipts, keeps call status apart from disposition, and runs a case lifecycle without VERIFIED. Sandbox delivery stops at SENT; live delivery is refused without an adapter.

## Non-goals
No real channel adapters (NammaKural W5). No IMAP reply reading or SLA escalation yet (spec 011).

## Interfaces
`claim_completion`, `checkpoint`, `run_completion`, `enqueue_outbox`, `claim_outbox`, `deliver`, `retry_dead`; `transition(case, to, ...)`.

## Invariants touched
I7.

## Tempting but wrong
Running delivery in the call path (build 5 root cause 7). Inventing a reference for sandbox sends.

## Acceptance tests
- test_completion_resumes_after_crash_and_lease_loss
- test_webhook_backoff_dead_letter_and_retry
- test_live_delivery_refuses_without_adapter
- probe: sealed case → SENT (sandbox), receipt `written_to_sandbox`, reference null
