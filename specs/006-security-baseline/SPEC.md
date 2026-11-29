---
id: 006
title: Security baseline
status: done
effort: small
allowed_paths:
  - studio_api/auth.py
  - scripts/init_env.py
  - scripts/new_token.py
  - Dockerfile
  - docker-compose.yml
  - requirements*.lock
---
# 006 Security baseline

## Goal
Fail-closed auth:
- hashed operator tokens with viewer/operator/admin roles (503 when none are configured);
- a separate service token for worker routes;
- server-minted 10-minute LiveKit tokens with explicit dispatch.

Supply chain and containers: no default secrets; hash-locked deps; digest-pinned images; non-root, read-only, no-new-privileges containers; same-origin studio with security headers.

## Non-goals
No OIDC, TLS or rate limits beyond the public call endpoint.

## Interfaces
`STUDIO_OPERATOR_TOKENS=role:sha256,...`, `STUDIO_SERVICE_TOKEN`, `LIVEKIT_API_KEY/SECRET`, `STUDIO_PUBLIC_AGENTS`.

## Invariants touched
I4, I8.

## Tempting but wrong
A default admin password. CORS `*`. Trusting a role header.

## Acceptance tests
- test_operator_routes_fail_closed_without_tokens
- test_roles_enforced
- test_internal_routes_need_service_token
- CI image job: uid 10001
