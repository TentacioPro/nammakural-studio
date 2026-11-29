"""RBAC Operator Auth & Short-Lived HMAC STUN/TURN Credential Minter (Pillars 1 & 7)."""

from __future__ import annotations

import base64
import hashlib
import hmac
import os
import time
from typing import Dict, Optional, Set


VALID_ROLES: Set[str] = {"operator", "supervisor", "admin"}


def mint_turn_hmac_credentials(
    username_prefix: str = "ovd",
    ttl_sec: int = 300,
    shared_secret: Optional[str] = None,
) -> Dict[str, object]:
    """Generates short-lived RFC-style Coturn HMAC credentials (never exposes static secrets to clients)."""
    secret = shared_secret or os.getenv("TURN_HMAC_SECRET", "dev_ephemeral_turn_secret")
    expiry = int(time.time()) + max(60, ttl_sec)
    username = f"{expiry}:{username_prefix}"
    digest = hmac.new(secret.encode("utf-8"), username.encode("utf-8"), hashlib.sha1).digest()
    credential = base64.b64encode(digest).decode("ascii")
    return {
        "urls": [
            os.getenv("STUN_URL", "stun:stun.l.google.com:19302"),
            os.getenv("TURN_URL", "turn:localhost:3478?transport=udp"),
        ],
        "username": username,
        "credential": credential,
        "ttl_sec": ttl_sec,
        "expires_at_utc": expiry,
    }


def verify_operator_rbac(
    operator_role: Optional[str],
    api_key: Optional[str],
    required_roles: Set[str] = VALID_ROLES,
) -> tuple[bool, str]:
    """Enforces RBAC on HITL and Ops routes.

    In Tier-0 dev mode (when OVD_OPS_API_KEY is unset), checks role header validity.
    In production (when OVD_OPS_API_KEY is set), requires both valid API key AND role.
    """
    expected_key = os.getenv("OVD_OPS_API_KEY", "").strip()
    role = (operator_role or "operator").strip().lower()
    if role not in required_roles:
        return False, f"forbidden_role:{role}"
    if expected_key:
        if not api_key or not hmac.compare_digest(api_key.strip(), expected_key):
            return False, "invalid_or_missing_ops_api_key"
    return True, role
