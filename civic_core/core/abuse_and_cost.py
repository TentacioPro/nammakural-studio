"""Abuse Rate Limiter, Spam Scorer, Cost Budget Ledger & DPDP Retention Controls (C78-C79)."""

from __future__ import annotations

import threading
import time
from collections import defaultdict, deque
from dataclasses import dataclass
from typing import Deque, Dict, Tuple


@dataclass(frozen=True)
class AbuseVerdict:
    allowed: bool
    spam_score: float
    reason: str


class AbuseAndCostController:
    def __init__(
        self,
        max_turns_per_minute: int = 30,
        daily_budget_inr: float = 500.0,
        dpdp_retention_days: int = 30,
    ) -> None:
        self.max_turns_per_minute = max_turns_per_minute
        self.daily_budget_inr = daily_budget_inr
        self.dpdp_retention_days = dpdp_retention_days
        self._lock = threading.Lock()
        self._turn_timestamps: Dict[str, Deque[float]] = defaultdict(lambda: deque(maxlen=100))
        self._provider_cost_inr: Dict[str, float] = defaultdict(float)

    def check_rate_and_spam(self, caller_key: str, text: str) -> AbuseVerdict:
        now = time.time()
        with self._lock:
            q = self._turn_timestamps[caller_key]
            while q and (now - q[0]) > 60.0:
                q.popleft()
            if len(q) >= self.max_turns_per_minute:
                return AbuseVerdict(allowed=False, spam_score=1.0, reason="rate_limit_exceeded")
            q.append(now)

        # Lightweight spam heuristic (repeated junk characters or promotional links)
        cleaned = (text or "").strip()
        spam_score = 0.0
        if len(cleaned) >= 12 and len(set(cleaned.lower())) <= 3:
            spam_score = 0.9
        elif any(tok in cleaned.lower() for tok in ("buy now", "click here", "lottery winner", "crypto giveaway")):
            spam_score = 0.95

        if spam_score >= 0.85:
            return AbuseVerdict(allowed=False, spam_score=spam_score, reason="spam_detected")
        return AbuseVerdict(allowed=True, spam_score=spam_score, reason="ok")

    def record_cost(self, provider: str, amount_inr: float) -> Tuple[bool, float]:
        with self._lock:
            self._provider_cost_inr[provider] += max(0.0, amount_inr)
            total = sum(self._provider_cost_inr.values())
            return (total <= self.daily_budget_inr), round(total, 4)

    def cost_summary(self) -> Dict[str, object]:
        with self._lock:
            total = round(sum(self._provider_cost_inr.values()), 4)
            return {
                "daily_budget_inr": self.daily_budget_inr,
                "total_spent_inr": total,
                "within_budget": total <= self.daily_budget_inr,
                "by_provider_inr": {k: round(v, 4) for k, v in self._provider_cost_inr.items()},
                "dpdp_retention_days": self.dpdp_retention_days,
            }
