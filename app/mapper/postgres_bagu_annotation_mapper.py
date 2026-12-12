"""PostgreSQL storage for private 八股 annotations."""

import json
from datetime import datetime
from typing import Callable

import psycopg
from psycopg.rows import dict_row

from app.core.config import Settings
from app.core.performance import timed_postgres_connect
from app.core.postgres import ensure_postgres_database
from app.mapper.base_bagu_annotation_mapper import BaseBaguAnnotationMapper
from app.model.bagu_annotation import BaguAnnotation


class PostgresBaguAnnotationMapper(BaseBaguAnnotationMapper):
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
                CREATE TABLE IF NOT EXISTS bagu_annotations (
                    owner_id TEXT NOT NULL,
                    card_id TEXT NOT NULL,
                    marked BOOLEAN NOT NULL DEFAULT FALSE,
                    note TEXT NOT NULL DEFAULT '',
                    updated_at TIMESTAMPTZ NOT NULL,
                    PRIMARY KEY (owner_id, card_id)
                )
                """
            )
            connection.execute(
                "CREATE INDEX IF NOT EXISTS idx_bagu_annotations_owner "
                "ON bagu_annotations (owner_id, marked, updated_at DESC)"
            )
            connection.commit()

    @staticmethod
    def _json(annotation: BaguAnnotation) -> str:
        return json.dumps(annotation.model_dump(mode="json"), ensure_ascii=False)

    def get(self, owner_id: str, card_id: str) -> BaguAnnotation | None:
        with self._connect() as connection:
            row = connection.execute(
                "SELECT owner_id, card_id, marked, note, updated_at FROM bagu_annotations "
                "WHERE owner_id=%s AND card_id=%s", (owner_id, card_id)
            ).fetchone()
        return BaguAnnotation.model_validate(dict(row)) if row else None

    def list_for_owner(self, owner_id: str) -> list[BaguAnnotation]:
        with self._connect() as connection:
            rows = connection.execute(
                "SELECT owner_id, card_id, marked, note, updated_at FROM bagu_annotations "
                "WHERE owner_id=%s ORDER BY updated_at DESC", (owner_id,)
            ).fetchall()
        return [BaguAnnotation.model_validate(dict(row)) for row in rows]

    def marked_ids(self, owner_id: str) -> list[str]:
        with self._connect() as connection:
            rows = connection.execute(
                "SELECT card_id FROM bagu_annotations WHERE owner_id=%s AND marked", (owner_id,)
            ).fetchall()
        return [row["card_id"] for row in rows]

    def for_cards(self, owner_id: str, card_ids: list[str]) -> list[BaguAnnotation]:
        if not card_ids:
            return []
        with self._connect() as connection:
            rows = connection.execute(
                "SELECT owner_id, card_id, marked, note, updated_at FROM bagu_annotations "
                "WHERE owner_id=%s AND card_id=ANY(%s)", (owner_id, card_ids)
            ).fetchall()
        return [BaguAnnotation.model_validate(dict(row)) for row in rows]

    def save(self, annotation: BaguAnnotation) -> BaguAnnotation:
        with self._connect() as connection:
            row = connection.execute(
                "INSERT INTO bagu_annotations "
                "(owner_id, card_id, marked, note, updated_at) VALUES (%s,%s,%s,%s,%s) "
                "ON CONFLICT (owner_id, card_id) DO UPDATE SET "
                "marked=EXCLUDED.marked, note=EXCLUDED.note, updated_at=EXCLUDED.updated_at "
                "RETURNING owner_id, card_id, marked, note, updated_at",
                (annotation.owner_id, annotation.card_id, annotation.marked,
                 annotation.note, annotation.updated_at),
            ).fetchone()
            connection.commit()
        return BaguAnnotation.model_validate(dict(row))

    def set_marked_batch(self, owner_id: str, changes: dict[str, bool], updated_at: datetime) -> None:
        if not changes:
            return
        with self._connect() as connection:
            connection.execute(
                """
                INSERT INTO bagu_annotations (owner_id, card_id, marked, updated_at)
                SELECT %s, card_id, marked, %s
                FROM unnest(%s::text[], %s::boolean[]) AS change(card_id, marked)
                ORDER BY card_id
                ON CONFLICT (owner_id, card_id) DO UPDATE
                SET marked = EXCLUDED.marked, updated_at = EXCLUDED.updated_at
                WHERE bagu_annotations.marked IS DISTINCT FROM EXCLUDED.marked
                """,
                (owner_id, updated_at, list(changes), list(changes.values())),
            )
            connection.commit()
