from __future__ import annotations

import shutil
from dataclasses import dataclass, field
from datetime import datetime, timedelta, timezone
from pathlib import Path
from threading import Lock

from ai_engine.pole3 import SearchIndex


@dataclass
class SessionContext:
    session_id: str
    repo_url: str
    workspace_dir: Path
    source_dir: Path
    index: SearchIndex
    file_count: int
    total_bytes: int
    created_at: datetime = field(default_factory=lambda: datetime.now(timezone.utc))
    last_access_at: datetime = field(default_factory=lambda: datetime.now(timezone.utc))


class SessionStore:
    def __init__(self) -> None:
        self._sessions: dict[str, SessionContext] = {}
        self._lock = Lock()

    def set_context(self, context: SessionContext) -> None:
        with self._lock:
            self._sessions[context.session_id] = context

    def get_context(self, session_id: str) -> SessionContext | None:
        with self._lock:
            context = self._sessions.get(session_id)
            if context is None:
                return None
            context.last_access_at = datetime.now(timezone.utc)
            return context

    def remove_context(self, session_id: str) -> None:
        with self._lock:
            context = self._sessions.pop(session_id, None)
        if context is not None:
            shutil.rmtree(context.workspace_dir, ignore_errors=True)

    def cleanup_expired(self, ttl_minutes: int) -> None:
        expiration_cutoff = datetime.now(timezone.utc) - timedelta(minutes=ttl_minutes)
        expired_session_ids: list[str] = []

        with self._lock:
            for session_id, context in self._sessions.items():
                if context.last_access_at < expiration_cutoff:
                    expired_session_ids.append(session_id)

        for session_id in expired_session_ids:
            self.remove_context(session_id)


session_store = SessionStore()
