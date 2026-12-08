"""PostgreSQL storage for mock interview sessions."""

import json
from typing import Callable

import psycopg
from psycopg.rows import dict_row

from app.core.config import Settings
from app.core.performance import timed_postgres_connect
from app.core.postgres import ensure_postgres_database
from app.mapper.base_interview_session_mapper import BaseInterviewSessionMapper
from app.model.interview_engine import InterviewSession


class PostgresInterviewSessionMapper(BaseInterviewSessionMapper):
    def __init__(self, settings: Settings | None = None,
                 connection_factory: Callable[[], psycopg.Connection] | None = None) -> None:
        self.settings = settings
        self._connection_factory = connection_factory or self._default_connection
        if self.settings:
            ensure_postgres_database(self.settings)
        self.ensure_schema()

    def _default_connection(self) -> psycopg.Connection:
        if not self.settings:
            raise RuntimeError("PostgreSQL settings are required")
        return timed_postgres_connect(self.settings.postgres_dsn, row_factory=dict_row)

    def _connect(self) -> psycopg.Connection:
        return self._connection_factory()

    def ensure_schema(self) -> None:
        with self._connect() as connection:
            connection.execute(
                """
                CREATE TABLE IF NOT EXISTS interview_sessions (
                    session_id TEXT PRIMARY KEY,
                    owner_id TEXT NOT NULL,
                    phase TEXT NOT NULL,
                    version INTEGER NOT NULL,
                    updated_at TIMESTAMPTZ NOT NULL,
                    payload JSONB NOT NULL
                )
                """
            )
            connection.execute(
                "CREATE INDEX IF NOT EXISTS idx_interview_sessions_owner "
                "ON interview_sessions (owner_id, updated_at DESC)"
            )
            connection.commit()

    def create(self, session: InterviewSession) -> InterviewSession:
        session.version = 1
        with self._connect() as connection:
            connection.execute(
                "INSERT INTO interview_sessions "
                "(session_id, owner_id, phase, version, updated_at, payload) "
                "VALUES (%s,%s,%s,%s,%s,%s)",
                (session.session_id, session.owner_id, session.phase, session.version,
                 session.updated_at, json.dumps(session.model_dump(mode="json"), ensure_ascii=False)),
            )
            connection.commit()
        return session

    def get(self, session_id: str, owner_id: str) -> InterviewSession | None:
        with self._connect() as connection:
            row = connection.execute(
                "SELECT payload, version FROM interview_sessions WHERE session_id=%s AND owner_id=%s",
                (session_id, owner_id),
            ).fetchone()
        if not row:
            return None
        session = InterviewSession.model_validate(row["payload"])
        session.version = row["version"]
        return session

    def save(self, session: InterviewSession, *, expected_version: int) -> bool:
        with self._connect() as connection:
            row = connection.execute(
                "UPDATE interview_sessions SET phase=%s, version=version+1, updated_at=%s, "
                "payload=%s WHERE session_id=%s AND owner_id=%s AND version=%s "
                "RETURNING version",
                (session.phase, session.updated_at,
                 json.dumps(session.model_dump(mode="json"), ensure_ascii=False),
                 session.session_id, session.owner_id, expected_version),
            ).fetchone()
            connection.commit()
        if not row:
            return False
        session.version = row["version"]
        return True

    def list_for_owner(self, owner_id: str, limit: int = 30) -> list[InterviewSession]:
        with self._connect() as connection:
            rows = connection.execute(
                "SELECT payload, version FROM interview_sessions WHERE owner_id=%s "
                "ORDER BY updated_at DESC LIMIT %s", (owner_id, limit),
            ).fetchall()
        result = []
        for row in rows:
            session = InterviewSession.model_validate(row["payload"])
            session.version = row["version"]
            result.append(session)
        return result
