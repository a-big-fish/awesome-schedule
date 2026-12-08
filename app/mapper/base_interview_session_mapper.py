"""Persistence boundary for mock interview sessions."""

from abc import ABC, abstractmethod

from app.model.interview_engine import InterviewSession


class BaseInterviewSessionMapper(ABC):
    @abstractmethod
    def ensure_schema(self) -> None: ...

    @abstractmethod
    def create(self, session: InterviewSession) -> InterviewSession: ...

    @abstractmethod
    def get(self, session_id: str, owner_id: str) -> InterviewSession | None: ...

    @abstractmethod
    def save(self, session: InterviewSession, *, expected_version: int) -> bool: ...

    @abstractmethod
    def list_for_owner(self, owner_id: str, limit: int = 30) -> list[InterviewSession]: ...
