"""PostgreSQL storage for private 八股 review schedules."""

from typing import Callable

import psycopg
from psycopg.rows import dict_row

from app.core.config import Settings
from app.core.performance import timed_postgres_connect
from app.core.postgres import ensure_postgres_database
from app.mapper.base_bagu_review_mapper import BaseBaguReviewMapper
from app.model.bagu_review_state import BaguReviewState


class PostgresBaguReviewMapper(BaseBaguReviewMapper):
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
                CREATE TABLE IF NOT EXISTS bagu_review_states (
                    user_id TEXT NOT NULL,
                    card_id TEXT NOT NULL,
                    review_count INTEGER NOT NULL DEFAULT 0,
                    last_reviewed_at TIMESTAMPTZ,
                    next_review_at TIMESTAMPTZ,
                    ease DOUBLE PRECISION NOT NULL DEFAULT 2.5,
                    interval_days INTEGER NOT NULL DEFAULT 0,
                    updated_at TIMESTAMPTZ NOT NULL,
                    PRIMARY KEY (user_id, card_id)
                )
                """
            )
            connection.execute(
                "CREATE INDEX IF NOT EXISTS idx_bagu_review_states_due "
                "ON bagu_review_states (user_id, next_review_at)"
            )
            connection.commit()

    @staticmethod
    def _row(state: BaguReviewState) -> tuple:
        return (state.user_id, state.card_id, state.review_count, state.last_reviewed_at,
                state.next_review_at, state.ease, state.interval_days, state.updated_at)

    def get(self, user_id: str, card_id: str) -> BaguReviewState | None:
        with self._connect() as connection:
            row = connection.execute(
                "SELECT user_id, card_id, review_count, last_reviewed_at, next_review_at, "
                "ease, interval_days, updated_at FROM bagu_review_states "
                "WHERE user_id=%s AND card_id=%s", (user_id, card_id)
            ).fetchone()
        return BaguReviewState.model_validate(dict(row)) if row else None

    def list_for_user(self, user_id: str) -> list[BaguReviewState]:
        with self._connect() as connection:
            rows = connection.execute(
                "SELECT user_id, card_id, review_count, last_reviewed_at, next_review_at, "
                "ease, interval_days, updated_at FROM bagu_review_states "
                "WHERE user_id=%s ORDER BY next_review_at NULLS FIRST, card_id", (user_id,)
            ).fetchall()
        return [BaguReviewState.model_validate(dict(row)) for row in rows]

    def save(self, state: BaguReviewState) -> BaguReviewState:
        with self._connect() as connection:
            row = connection.execute(
                "INSERT INTO bagu_review_states "
                "(user_id, card_id, review_count, last_reviewed_at, next_review_at, ease, "
                "interval_days, updated_at) VALUES (%s,%s,%s,%s,%s,%s,%s,%s) "
                "ON CONFLICT (user_id, card_id) DO UPDATE SET "
                "review_count=EXCLUDED.review_count, "
                "last_reviewed_at=EXCLUDED.last_reviewed_at, "
                "next_review_at=EXCLUDED.next_review_at, ease=EXCLUDED.ease, "
                "interval_days=EXCLUDED.interval_days, updated_at=EXCLUDED.updated_at "
                "RETURNING user_id, card_id, review_count, last_reviewed_at, next_review_at, "
                "ease, interval_days, updated_at",
                self._row(state),
            ).fetchone()
            connection.commit()
        return BaguReviewState.model_validate(dict(row))
