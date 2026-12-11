"""PostgreSQL storage for standard 八股 cards and evidence."""

import json
import time
from datetime import datetime
from threading import Lock
from typing import Any, Callable

import psycopg
from psycopg.rows import dict_row

from app.core.config import Settings
from app.core.performance import timed_postgres_connect
from app.core.postgres import ensure_postgres_database
from app.mapper.base_bagu_card_mapper import BaseBaguCardMapper
from app.model.bagu_card import BaguCard, BaguReviewRecord
from app.service.bagu_taxonomy import LEGACY_TAXONOMY_TOPICS, repair_legacy_taxonomy, section_tags


_TAXONOMY_CACHE_SECONDS = 60


class PostgresBaguCardMapper(BaseBaguCardMapper):
    def __init__(self, settings: Settings | None = None,
                 connection_factory: Callable[[], psycopg.Connection] | None = None) -> None:
        self.settings = settings
        self._connection_factory = connection_factory or self._default_connection
        self._facets_cache = None
        self._facets_at = 0.0
        self._taxonomy_lock = Lock()
        self._taxonomy_cache: tuple[float, dict[str, dict]] | None = None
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
                CREATE TABLE IF NOT EXISTS bagu_cards (
                    id TEXT PRIMARY KEY,
                    content_hash TEXT NOT NULL UNIQUE,
                    category TEXT NOT NULL,
                    domain TEXT NOT NULL,
                    technology TEXT NOT NULL,
                    topic TEXT NOT NULL,
                    subtopic TEXT,
                    technical_depth INTEGER NOT NULL,
                    verification_status TEXT NOT NULL,
                    processing_version TEXT NOT NULL,
                    manual_edited BOOLEAN NOT NULL DEFAULT FALSE,
                    payload JSONB NOT NULL,
                    created_at TIMESTAMPTZ NOT NULL,
                    updated_at TIMESTAMPTZ NOT NULL
                )
                """
            )
            connection.execute(
                "CREATE INDEX IF NOT EXISTS idx_bagu_cards_query "
                "ON bagu_cards (technology, technical_depth, verification_status)"
            )
            connection.execute(
                "CREATE INDEX IF NOT EXISTS idx_bagu_cards_topic ON bagu_cards (topic)"
            )
            connection.execute(
                "CREATE INDEX IF NOT EXISTS idx_bagu_cards_category ON bagu_cards (category)"
            )
            connection.execute(
                """
                CREATE TABLE IF NOT EXISTS bagu_card_reviews (
                    review_id TEXT PRIMARY KEY,
                    card_id TEXT NOT NULL REFERENCES bagu_cards(id) ON DELETE CASCADE,
                    from_status TEXT NOT NULL,
                    to_status TEXT NOT NULL,
                    reason TEXT NOT NULL DEFAULT '',
                    actor TEXT NOT NULL DEFAULT 'system',
                    created_at TIMESTAMPTZ NOT NULL
                )
                """
            )
            connection.execute(
                "CREATE INDEX IF NOT EXISTS idx_bagu_reviews_card "
                "ON bagu_card_reviews (card_id, created_at DESC)"
            )
            connection.commit()

    @staticmethod
    def _payload(card: BaguCard) -> str:
        return json.dumps(card.model_dump(mode="json"), ensure_ascii=False, separators=(",", ":"))

    def upsert(self, card: BaguCard) -> BaguCard:
        self._facets_cache = None
        existing = self.get_by_hash(card.content_hash)
        if existing and existing.manual_edited and not card.manual_edited:
            return existing
        if existing:
            card.created_at = existing.created_at
        with self._connect() as connection:
            row = connection.execute(
                """
                INSERT INTO bagu_cards (id, content_hash, category, domain, technology, topic,
                    subtopic, technical_depth, verification_status, processing_version,
                    manual_edited, payload, created_at, updated_at)
                VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
                ON CONFLICT (content_hash) DO UPDATE SET
                    category = EXCLUDED.category, domain = EXCLUDED.domain,
                    technology = EXCLUDED.technology, topic = EXCLUDED.topic,
                    subtopic = EXCLUDED.subtopic, technical_depth = EXCLUDED.technical_depth,
                    verification_status = EXCLUDED.verification_status,
                    processing_version = EXCLUDED.processing_version,
                    manual_edited = EXCLUDED.manual_edited,
                    payload = EXCLUDED.payload, updated_at = EXCLUDED.updated_at
                WHERE bagu_cards.manual_edited = FALSE OR EXCLUDED.manual_edited = TRUE
                RETURNING payload
                """,
                (card.card_id, card.content_hash, card.category, card.domain, card.technology,
                 card.topic, card.subtopic, card.technical_depth, card.verification_status,
                 card.processing_version, card.manual_edited, self._payload(card),
                 card.created_at, card.updated_at),
            ).fetchone()
            connection.commit()
        with self._taxonomy_lock:
            self._taxonomy_cache = None
        return BaguCard.model_validate(row["payload"]) if row else (existing or card)

    def get(self, card_id: str) -> BaguCard | None:
        with self._connect() as connection:
            row = connection.execute(
                "SELECT payload FROM bagu_cards WHERE id = %s", (card_id,)
            ).fetchone()
        return BaguCard.model_validate(row["payload"]) if row else None

    def existing_ids(self, card_ids: list[str]) -> set[str]:
        if not card_ids:
            return set()
        with self._connect() as connection:
            rows = connection.execute(
                "SELECT id FROM bagu_cards WHERE id = ANY(%s)", (card_ids,)
            ).fetchall()
        return {row["id"] for row in rows}

    def get_by_hash(self, content_hash: str) -> BaguCard | None:
        with self._connect() as connection:
            row = connection.execute(
                "SELECT payload FROM bagu_cards WHERE content_hash = %s", (content_hash,)
            ).fetchone()
        return BaguCard.model_validate(row["payload"]) if row else None

    def query(self, *, category=None, technology=None, topic=None, min_depth=None,
              max_depth=None, status=None, limit=50, offset=0) -> list[BaguCard]:
        clauses, values = [], []
        for column, value in (("category", category), ("technology", technology),
                              ("topic", topic), ("verification_status", status)):
            if value:
                clauses.append(f"{column} = %s")
                values.append(value)
        if min_depth is not None:
            clauses.append("technical_depth >= %s")
            values.append(min_depth)
        if max_depth is not None:
            clauses.append("technical_depth <= %s")
            values.append(max_depth)
        where = f"WHERE {' AND '.join(clauses)}" if clauses else ""
        values.extend([limit, offset])
        with self._connect() as connection:
            rows = connection.execute(
                f"SELECT payload FROM bagu_cards {where} "
                "ORDER BY technology, technical_depth, id LIMIT %s OFFSET %s",
                values,
            ).fetchall()
        return [BaguCard.model_validate(row["payload"]) for row in rows]

    def technologies(self) -> list[dict]:
        with self._connect() as connection:
            rows = connection.execute(
                "SELECT technology, count(*) AS count FROM bagu_cards "
                "GROUP BY technology ORDER BY technology"
            ).fetchall()
        return [{"technology": row["technology"], "count": row["count"]} for row in rows]

    def progress(self) -> dict:
        with self._connect() as connection:
            statuses = connection.execute(
                "SELECT verification_status, count(*) AS count FROM bagu_cards "
                "GROUP BY verification_status"
            ).fetchall()
            technologies = connection.execute(
                "SELECT technology, count(*) AS count FROM bagu_cards GROUP BY technology"
            ).fetchall()
        return {
            "total": sum(row["count"] for row in statuses),
            "by_status": {row["verification_status"]: row["count"] for row in statuses},
            "technologies": {row["technology"]: row["count"] for row in technologies},
        }

    def add_review(self, review: BaguReviewRecord) -> None:
        with self._connect() as connection:
            connection.execute(
                "INSERT INTO bagu_card_reviews (review_id, card_id, from_status, to_status, "
                "reason, actor, created_at) VALUES (%s, %s, %s, %s, %s, %s, %s)",
                (review.review_id, review.card_id, review.from_status, review.to_status,
                 review.reason, review.actor, review.created_at),
            )
            connection.commit()
        with self._taxonomy_lock:
            self._taxonomy_cache = None

    def reviews(self, card_id: str) -> list[BaguReviewRecord]:
        with self._connect() as connection:
            rows = connection.execute(
                "SELECT review_id, card_id, from_status, to_status, reason, actor, created_at "
                "FROM bagu_card_reviews WHERE card_id = %s ORDER BY created_at DESC",
                (card_id,),
            ).fetchall()
        return [BaguReviewRecord.model_validate(dict(row)) for row in rows]

    def all_cards(self, limit: int = 500) -> list[BaguCard]:
        return self.query(limit=limit)

    def _plaza_taxonomy_overrides(self) -> dict[str, dict]:
        """Read only legacy classification candidates and never their answers."""
        with self._taxonomy_lock:
            if self._taxonomy_cache and time.monotonic() - self._taxonomy_cache[0] < _TAXONOMY_CACHE_SECONDS:
                return self._taxonomy_cache[1]
            with self._connect() as connection:
                candidates = connection.execute(
                    """
                    SELECT c.id, c.domain, c.technology, c.topic, c.subtopic, c.manual_edited,
                        c.payload->>'question' AS question,
                        ARRAY(SELECT ref->>'section'
                              FROM jsonb_array_elements(c.payload->'source_refs') AS ref) AS sections,
                        CASE WHEN c.manual_edited THEN
                            EXISTS (SELECT 1 FROM bagu_card_reviews r
                                    WHERE r.card_id=c.id AND r.actor='user_provided_source')
                            AND NOT EXISTS (SELECT 1 FROM bagu_card_reviews r
                                            WHERE r.card_id=c.id AND r.actor<>'user_provided_source')
                        ELSE FALSE END AS source_review_only
                    FROM bagu_cards c
                    WHERE c.topic = ANY(%s) AND COALESCE(c.subtopic, '') = ''
                    """,
                    (sorted(LEGACY_TAXONOMY_TOPICS),),
                ).fetchall()
            overrides = {}
            for row in candidates:
                labels = row["domain"], row["technology"], row["topic"], row["subtopic"]
                section = next((value for value in row["sections"] if section_tags(value)[1] != "general"), None)
                repaired = repair_legacy_taxonomy(
                    row["question"], *labels, section=section,
                    manual_edited=row["manual_edited"], source_review_only=row["source_review_only"],
                )
                if repaired != labels:
                    overrides[row["id"]] = dict(zip(("domain", "technology", "topic", "subtopic"), repaired))
            self._taxonomy_cache = time.monotonic(), overrides
            return overrides

    def search_page(self, *, q="", technology="", topic="", status="", depth=None,
                    marked_ids=None, limit=24, offset=0, seed=None):
        if marked_ids is not None and not marked_ids:
            return [], 0
        overrides = self._plaza_taxonomy_overrides() if seed is not None else {}
        source = "bagu_cards c"
        values = []
        if overrides:
            source += (" LEFT JOIN unnest(%s::text[], %s::text[], %s::text[]) AS labels(id, technology, topic)"
                       " ON labels.id = c.id")
            values = [list(overrides), [item["technology"] for item in overrides.values()],
                      [item["topic"] for item in overrides.values()]]
        clauses = []
        for column, value in (("technology", technology), ("topic", topic)):
            if value:
                label = f"COALESCE(labels.{column}, c.{column})" if overrides else f"c.{column}"
                clauses.append(f"{label} = %s")
                values.append(value)
        if status:
            clauses.append("c.verification_status = %s")
            values.append(status)
        else:
            clauses.append("c.verification_status <> 'REJECTED'")
        if depth is not None:
            clauses.append("c.technical_depth = %s")
            values.append(depth)
        if marked_ids is not None:
            clauses.append("c.id = ANY(%s)")
            values.append(list(marked_ids))
        if q:
            clauses.append("(c.payload->>'question' ILIKE %s OR c.payload->>'reference_answer' ILIKE %s)")
            needle = f"%{q}%"
            values.extend([needle, needle])
        where = f"WHERE {' AND '.join(clauses)}" if clauses else ""
        order = "c.technology, c.technical_depth, c.id"
        order_values = []
        if seed is not None:
            order = "md5(%s::text || ':' || c.id) COLLATE \"C\", c.id COLLATE \"C\""
            order_values.append(seed)
        with self._connect() as connection:
            rows = connection.execute(
                f"SELECT c.id, c.payload, count(*) OVER() AS total FROM {source} {where} "
                f"ORDER BY {order} LIMIT %s OFFSET %s",
                [*values, *order_values, limit, offset],
            ).fetchall()
            if rows:
                total = int(rows[0]["total"])
            else:
                total = int(connection.execute(
                    f"SELECT count(*) AS n FROM {source} {where}", values
                ).fetchone()["n"])
        cards = []
        for row in rows:
            card = BaguCard.model_validate(row["payload"])
            if (labels := overrides.get(row["id"])):
                card = card.model_copy(update=labels)
            cards.append(card)
        return cards, total

    def facets(self):
        if self._facets_cache is not None and time.monotonic() - self._facets_at < 60:
            return dict(self._facets_cache)
        with self._connect() as connection:
            row = connection.execute(
                "SELECT "
                "(SELECT array_agg(DISTINCT technology) FROM bagu_cards) AS technologies, "
                "(SELECT array_agg(DISTINCT topic) FROM bagu_cards) AS topics, "
                "count(*) AS total, "
                "count(*) FILTER (WHERE verification_status='VERIFIED') AS verified "
                "FROM bagu_cards"
            ).fetchone()
        self._facets_cache = {
            "technologies": sorted(row["technologies"] or []),
            "topics": sorted(row["topics"] or []),
            "card_count": int(row["total"]),
            "verified_count": int(row["verified"]),
        }
        self._facets_at = time.monotonic()
        return dict(self._facets_cache)
