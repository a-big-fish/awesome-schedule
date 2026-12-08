"""In-memory interview session store for tests and local dry runs."""

import threading

from app.mapper.base_interview_session_mapper import BaseInterviewSessionMapper
from app.model.interview_engine import InterviewSession


class MemoryInterviewSessionMapper(BaseInterviewSessionMapper):
    def __init__(self) -> None:
        self.sessions: dict[str, InterviewSession] = {}
        self._lock = threading.Lock()

    def ensure_schema(self) -> None:
        return None

    def create(self, session: InterviewSession) -> InterviewSession:
        with self._lock:
            if session.session_id in self.sessions:
                raise ValueError("面试会话已存在")
            session.version = 1
            self.sessions[session.session_id] = session
            return session

    def get(self, session_id: str, owner_id: str) -> InterviewSession | None:
        session = self.sessions.get(session_id)
        return session if session and session.owner_id == owner_id else None

    def save(self, session: InterviewSession, *, expected_version: int) -> bool:
        with self._lock:
            stored = self.sessions.get(session.session_id)
            if not stored or stored.version != expected_version:
                return False
            session.version = expected_version + 1
            self.sessions[session.session_id] = session
            return True

    def list_for_owner(self, owner_id: str, limit: int = 30) -> list[InterviewSession]:
        items = [session for session in self.sessions.values()
                 if session.owner_id == owner_id]
        return sorted(items, key=lambda session: session.updated_at, reverse=True)[:limit]
