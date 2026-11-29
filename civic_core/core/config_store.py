"""Versioned No-Code Pipeline Config Store with Full Traceability & 1-Click Restore.

Persists every change to ANY pipeline config domain (providers, workflow, locale,
channel, agent_and_tools, vocab_pack) into an immutable SQLite revision log with
actor attribution, field-level change summary, and instant rollback to any revision.
"""

from __future__ import annotations

import copy
import json
import sqlite3
import threading
import time
import uuid
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Any, Callable, Dict, List, Optional


VALID_DOMAINS = {"providers", "workflow", "locale", "channel", "agent_and_tools", "vocab_pack"}


@dataclass(frozen=True)
class ConfigRevision:
    rev_id: str
    version_num: int
    domain: str
    actor: str
    reason: str
    changed_keys: List[str]
    snapshot: Dict[str, Any]
    created_at_utc: float


class VersionedConfigStore:
    def __init__(self, db_path: str = "data/open_voice_drafter.db") -> None:
        self.db_path = db_path
        if db_path != ":memory:":
            Path(db_path).parent.mkdir(parents=True, exist_ok=True)
        self._lock = threading.Lock()
        self._conn = sqlite3.connect(db_path, check_same_thread=False)
        self._conn.row_factory = sqlite3.Row
        self._current: Dict[str, Dict[str, Any]] = {}
        self._on_apply: Dict[str, Callable[[Dict[str, Any]], None]] = {}
        self._init_schema()

    def _init_schema(self) -> None:
        with self._lock, self._conn:
            self._conn.execute(
                """
                CREATE TABLE IF NOT EXISTS config_revisions (
                    rev_id TEXT PRIMARY KEY,
                    version_num INTEGER NOT NULL,
                    domain TEXT NOT NULL,
                    actor TEXT NOT NULL,
                    reason TEXT NOT NULL,
                    changed_keys_json TEXT NOT NULL,
                    snapshot_json TEXT NOT NULL,
                    created_at_utc REAL NOT NULL
                );
                """
            )

    def register_domain(
        self,
        domain: str,
        initial_config: Dict[str, Any],
        apply_callback: Optional[Callable[[Dict[str, Any]], None]] = None,
    ) -> None:
        if domain not in VALID_DOMAINS:
            raise ValueError(f"Unsupported config domain: {domain}")
        self._current[domain] = copy.deepcopy(initial_config)
        if apply_callback:
            self._on_apply[domain] = apply_callback
        # Seed baseline revision v1 if no revisions exist yet for this domain
        if not self.list_revisions(domain=domain, limit=1):
            self._insert_revision(domain, "system_boot", "initial_baseline", ["*"], initial_config)

    def get(self, domain: str) -> Dict[str, Any]:
        if domain not in self._current:
            raise KeyError(f"Config domain not registered: {domain}")
        return copy.deepcopy(self._current[domain])

    def get_all(self) -> Dict[str, Dict[str, Any]]:
        return {k: copy.deepcopy(v) for k, v in self._current.items()}

    def _diff_keys(self, old: Dict[str, Any], new: Dict[str, Any], prefix: str = "") -> List[str]:
        changed: List[str] = []
        keys = set(old.keys()) | set(new.keys())
        for k in sorted(keys):
            path = f"{prefix}.{k}" if prefix else k
            if k not in old or k not in new:
                changed.append(path)
            elif isinstance(old[k], dict) and isinstance(new[k], dict):
                changed.extend(self._diff_keys(old[k], new[k], path))
            elif old[k] != new[k]:
                changed.append(path)
        return changed

    def _insert_revision(
        self, domain: str, actor: str, reason: str, changed_keys: List[str], snapshot: Dict[str, Any]
    ) -> ConfigRevision:
        with self._lock, self._conn:
            row = self._conn.execute(
                "SELECT COALESCE(MAX(version_num), 0) AS max_v FROM config_revisions WHERE domain = ?", (domain,)
            ).fetchone()
            next_v = int(row["max_v"]) + 1
            rev = ConfigRevision(
                rev_id=f"CFG-{domain[:4].upper()}-V{next_v}-{uuid.uuid4().hex[:6].upper()}",
                version_num=next_v,
                domain=domain,
                actor=actor,
                reason=reason,
                changed_keys=changed_keys,
                snapshot=copy.deepcopy(snapshot),
                created_at_utc=time.time(),
            )
            self._conn.execute(
                """
                INSERT INTO config_revisions (
                    rev_id, version_num, domain, actor, reason,
                    changed_keys_json, snapshot_json, created_at_utc
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    rev.rev_id,
                    rev.version_num,
                    rev.domain,
                    rev.actor,
                    rev.reason,
                    json.dumps(rev.changed_keys),
                    json.dumps(rev.snapshot),
                    rev.created_at_utc,
                ),
            )
            return rev

    def update(self, domain: str, new_config: Dict[str, Any], actor: str = "operator", reason: str = "ui_edit") -> ConfigRevision:
        if domain not in self._current:
            raise KeyError(f"Unknown config domain: {domain}")
        old = self._current[domain]
        changed = self._diff_keys(old, new_config)
        self._current[domain] = copy.deepcopy(new_config)
        rev = self._insert_revision(domain, actor, reason, changed or ["no_op"], new_config)
        if domain in self._on_apply:
            self._on_apply[domain](copy.deepcopy(new_config))
        return rev

    def restore(self, rev_id: str, actor: str = "operator") -> ConfigRevision:
        """Restores any historical revision cleanly as a new traceable forward revision."""
        with self._lock:
            row = self._conn.execute("SELECT * FROM config_revisions WHERE rev_id = ?", (rev_id,)).fetchone()
        if not row:
            raise KeyError(f"Revision not found: {rev_id}")
        domain = row["domain"]
        target_snapshot = json.loads(row["snapshot_json"])
        return self.update(
            domain=domain,
            new_config=target_snapshot,
            actor=actor,
            reason=f"restore_from:{rev_id}",
        )

    def list_revisions(self, domain: Optional[str] = None, limit: int = 50) -> List[Dict[str, Any]]:
        with self._lock:
            if domain:
                rows = self._conn.execute(
                    "SELECT * FROM config_revisions WHERE domain = ? ORDER BY version_num DESC LIMIT ?",
                    (domain, limit),
                ).fetchall()
            else:
                rows = self._conn.execute(
                    "SELECT * FROM config_revisions ORDER BY created_at_utc DESC LIMIT ?", (limit,)
                ).fetchall()
        return [
            {
                "rev_id": r["rev_id"],
                "version_num": r["version_num"],
                "domain": r["domain"],
                "actor": r["actor"],
                "reason": r["reason"],
                "changed_keys": json.loads(r["changed_keys_json"]),
                "created_at_utc": r["created_at_utc"],
            }
            for r in rows
        ]
