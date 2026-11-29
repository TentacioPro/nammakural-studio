---
id: 009
title: Public deploy
status: proposed
effort: medium
allowed_paths:
  - livekit.yaml
  - docker-compose.yml
  - deploy/
---
# 009 Public deploy

## Goal
A public URL where a judge can open `/call` and talk to the civic agent: LiveKit reachable (public IP or TURN), TLS for 7880 and 8000, `STUDIO_PUBLIC_AGENTS` set, and rate limits on.

## Non-goals
No autoscaling or multi-region.

## Interfaces
`node_ip` / TURN config; reverse proxy with TLS.

## Invariants touched
I4, I8.

## Tempting but wrong
Opening operator routes publicly without tokens. Shipping `.env`.

## Acceptance tests
- a call from another network completes consent → petition
- readyz green
- no secrets in the image
