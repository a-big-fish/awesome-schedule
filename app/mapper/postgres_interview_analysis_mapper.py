"""PostgreSQL storage for derived interview analysis (B1)."""

import json
from typing import Callable

import psycopg
from psycopg.rows import dict_row

from app.core.config import Settings
from app.core.performance import timed_postgres_connect
from app.core.postgres import ensure_postgres_database
from app.mapper.base_interview_analysis_mapper import BaseInterviewAnalysisMapper
from app.model.interview_analysis import ExperienceAnalysis, ExperienceQuality, FollowUpRelation, QuestionAnalysis


class PostgresInterviewAnalysisMapper(BaseInterviewAnalysisMapper):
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

    @staticmethod
    def _json(model) -> str:
        return json.dumps(model.model_dump(mode="json"), ensure_ascii=False, separators=(",", ":"))

    def ensure_schema(self) -> None:
        with self._connect() as connection:
            connection.execute(
                """
                CREATE TABLE IF NOT EXISTS interview_question_analyses (
                    question_id TEXT NOT NULL,
                    experience_id TEXT NOT NULL,
                    analysis_version TEXT NOT NULL,
                    content_hash TEXT NOT NULL,
                    payload JSONB NOT NULL,
                    PRIMARY KEY (question_id, analysis_version)
                )
                """
            )
            connection.execute(
                "CREATE INDEX IF NOT EXISTS idx_interview_q_analysis_exp "
                "ON interview_question_analyses (experience_id, analysis_version)"
            )
            connection.execute(
                "CREATE INDEX IF NOT EXISTS idx_interview_q_analysis_tech "
                "ON interview_question_analyses ((payload->>'technology'), (payload->>'inferred_category'))"
            )
            connection.execute(
                """
                CREATE TABLE IF NOT EXISTS interview_followup_relations (
                    relation_id TEXT PRIMARY KEY,
                    experience_id TEXT NOT NULL,
                    parent_question_id TEXT NOT NULL,
                    child_question_id TEXT NOT NULL,
                    evidence_level TEXT NOT NULL,
                    review_status TEXT NOT NULL DEFAULT 'pending',
                    analysis_version TEXT NOT NULL,
                    content_hash TEXT NOT NULL,
                    payload JSONB NOT NULL
                )
                """
            )
            connection.execute(
                "CREATE INDEX IF NOT EXISTS idx_interview_relations_exp "
                "ON interview_followup_relations (experience_id, evidence_level, analysis_version)"
            )
            connection.execute(
                """
                CREATE TABLE IF NOT EXISTS interview_experience_quality (
                    experience_id TEXT NOT NULL,
                    analysis_version TEXT NOT NULL,
                    content_hash TEXT NOT NULL,
                    payload JSONB NOT NULL,
                    PRIMARY KEY (experience_id, analysis_version)
                )
                """
            )
            connection.commit()

    def upsert(self, analysis: ExperienceAnalysis) -> None:
        quality = analysis.quality
        with self._connect() as connection:
            connection.execute(
                "INSERT INTO interview_experience_quality "
                "(experience_id, analysis_version, content_hash, payload) VALUES (%s,%s,%s,%s) "
                "ON CONFLICT (experience_id, analysis_version) DO UPDATE SET "
                "content_hash = EXCLUDED.content_hash, payload = EXCLUDED.payload",
                (quality.experience_id, quality.analysis_version, quality.content_hash,
                 self._json(quality)),
            )
            for question in analysis.questions:
                connection.execute(
                    "INSERT INTO interview_question_analyses "
                    "(question_id, experience_id, analysis_version, content_hash, payload) "
                    "VALUES (%s,%s,%s,%s,%s) ON CONFLICT (question_id, analysis_version) DO UPDATE SET "
                    "content_hash = EXCLUDED.content_hash, payload = EXCLUDED.payload",
                    (question.question_id, question.experience_id, question.analysis_version,
                     question.content_hash, self._json(question)),
                )
            existing = connection.execute(
                "SELECT relation_id, review_status FROM interview_followup_relations "
                "WHERE experience_id = %s AND analysis_version = %s",
                (quality.experience_id, quality.analysis_version),
            ).fetchall()
            reviewed = {row["relation_id"] for row in existing if row["review_status"] != "pending"}
            keep = reviewed | {relation.relation_id for relation in analysis.relations}
            for row in existing:
                if row["relation_id"] not in keep:
                    connection.execute(
                        "DELETE FROM interview_followup_relations WHERE relation_id = %s",
                        (row["relation_id"],),
                    )
            for relation in analysis.relations:
                if relation.relation_id in reviewed:
                    continue
                connection.execute(
                    "INSERT INTO interview_followup_relations "
                    "(relation_id, experience_id, parent_question_id, child_question_id, "
                    "evidence_level, review_status, analysis_version, content_hash, payload) "
                    "VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s) "
                    "ON CONFLICT (relation_id) DO UPDATE SET "
                    "evidence_level = EXCLUDED.evidence_level, content_hash = EXCLUDED.content_hash, "
                    "payload = EXCLUDED.payload, review_status = EXCLUDED.review_status",
                    (relation.relation_id, relation.experience_id, relation.parent_question_id,
                     relation.child_question_id, relation.evidence_level, relation.review_status,
                     relation.analysis_version, relation.content_hash, self._json(relation)),
                )
            connection.commit()

    def quality(self, experience_id: str) -> ExperienceQuality | None:
        with self._connect() as connection:
            row = connection.execute(
                "SELECT payload FROM interview_experience_quality WHERE experience_id = %s "
                "ORDER BY analysis_version DESC LIMIT 1", (experience_id,)
            ).fetchone()
        return ExperienceQuality.model_validate(row["payload"]) if row else None

    def questions(self, experience_id: str) -> list[QuestionAnalysis]:
        with self._connect() as connection:
            rows = connection.execute(
                "SELECT payload FROM interview_question_analyses WHERE experience_id = %s "
                "ORDER BY payload->>'question_id'", (experience_id,)
            ).fetchall()
        return [QuestionAnalysis.model_validate(row["payload"]) for row in rows]

    def relations(self, experience_id: str, *, evidence_level=None) -> list[FollowUpRelation]:
        with self._connect() as connection:
            rows = connection.execute(
                "SELECT payload FROM interview_followup_relations WHERE experience_id = %s "
                "AND (%s IS NULL OR evidence_level = %s) ORDER BY relation_id",
                (experience_id, evidence_level, evidence_level),
            ).fetchall()
        return [FollowUpRelation.model_validate(row["payload"]) for row in rows]

    def query_questions(self, *, technology=None, category=None, experience_id=None,
                        limit=100) -> list[QuestionAnalysis]:
        clauses, values = [], []
        if technology:
            clauses.append("(payload->>'technology') = %s")
            values.append(technology)
        if category:
            clauses.append("(payload->>'inferred_category') = %s")
            values.append(category)
        if experience_id:
            clauses.append("experience_id = %s")
            values.append(experience_id)
        where = f"WHERE {' AND '.join(clauses)}" if clauses else ""
        values.append(limit)
        with self._connect() as connection:
            rows = connection.execute(
                f"SELECT payload FROM interview_question_analyses {where} LIMIT %s", values
            ).fetchall()
        return [QuestionAnalysis.model_validate(row["payload"]) for row in rows]

    def review_relation(self, relation_id: str, status: str, reason: str = "") -> FollowUpRelation | None:
        with self._connect() as connection:
            row = connection.execute(
                "SELECT payload FROM interview_followup_relations WHERE relation_id = %s",
                (relation_id,),
            ).fetchone()
            if not row:
                return None
            payload = row["payload"]
            payload["review_status"] = status
            connection.execute(
                "UPDATE interview_followup_relations SET review_status = %s, payload = %s "
                "WHERE relation_id = %s",
                (status, json.dumps(payload, ensure_ascii=False), relation_id),
            )
            connection.commit()
        return FollowUpRelation.model_validate(payload)

    def stats(self) -> dict:
        with self._connect() as connection:
            categories = {row["category"]: row["count"] for row in connection.execute(
                "SELECT payload->>'inferred_category' category, count(*) count "
                "FROM interview_question_analyses GROUP BY category"
            ).fetchall()}
            technologies = connection.execute(
                "SELECT count(*) n FROM interview_question_analyses "
                "WHERE payload->>'technology' <> 'general'").fetchone()["n"]
            relations = {row["level"]: row["count"] for row in connection.execute(
                "SELECT evidence_level level, count(*) count FROM interview_followup_relations "
                "GROUP BY evidence_level").fetchall()}
            quality = {row["quality"]: row["count"] for row in connection.execute(
                "SELECT payload->>'sequence_quality' quality, count(*) count "
                "FROM interview_experience_quality GROUP BY quality").fetchall()}
            completeness = {row["value"]: row["count"] for row in connection.execute(
                "SELECT payload->>'completeness' value, count(*) count "
                "FROM interview_experience_quality GROUP BY value").fetchall()}
            unresolved = connection.execute(
                "SELECT COALESCE(sum((payload->>'unresolved_adjacent_count')::int), 0) n "
                "FROM interview_experience_quality").fetchone()["n"]
            total_questions = connection.execute(
                "SELECT count(*) n FROM interview_question_analyses").fetchone()["n"]
            total_experiences = connection.execute(
                "SELECT count(*) n FROM interview_experience_quality").fetchone()["n"]
            duplicates = connection.execute(
                "SELECT count(*) n FROM ("
                "SELECT payload->>'duplicate_group_id' g, count(*) c "
                "FROM interview_experience_quality WHERE payload->>'duplicate_group_id' <> '' "
                "GROUP BY g HAVING count(*) > 1) x"
            ).fetchone()["n"]
            duplicate_experiences = int(connection.execute(
                "SELECT COALESCE(sum(c), 0) n FROM ("
                "SELECT payload->>'duplicate_group_id' g, count(*) c "
                "FROM interview_experience_quality WHERE payload->>'duplicate_group_id' <> '' "
                "GROUP BY g HAVING count(*) > 1) x"
            ).fetchone()["n"])
        return {"experiences": total_experiences, "questions": total_questions,
                "categories": categories, "tagged_questions": technologies,
                "relations": relations, "quality": quality, "completeness": completeness,
                "unresolved_adjacent": unresolved, "duplicates": duplicates,
                "duplicate_experiences": duplicate_experiences}

    def all_qualities(self, limit: int = 1000) -> list[ExperienceQuality]:
        with self._connect() as connection:
            rows = connection.execute(
                "SELECT payload FROM interview_experience_quality LIMIT %s", (limit,)
            ).fetchall()
        return [ExperienceQuality.model_validate(row["payload"]) for row in rows]

    def bulk_load(self, experience_ids: list[str]) -> dict[str, ExperienceAnalysis]:
        if not experience_ids:
            return {}
        with self._connect() as connection:
            quality_rows = connection.execute(
                "SELECT payload FROM interview_experience_quality WHERE experience_id=ANY(%s)",
                (list(experience_ids),),
            ).fetchall()
            question_rows = connection.execute(
                "SELECT payload FROM interview_question_analyses WHERE experience_id=ANY(%s)",
                (list(experience_ids),),
            ).fetchall()
            relation_rows = connection.execute(
                "SELECT payload FROM interview_followup_relations WHERE experience_id=ANY(%s)",
                (list(experience_ids),),
            ).fetchall()
        qualities = {row["payload"]["experience_id"]: ExperienceQuality.model_validate(row["payload"])
                     for row in quality_rows}
        questions: dict[str, list[QuestionAnalysis]] = {}
        for row in question_rows:
            item = QuestionAnalysis.model_validate(row["payload"])
            questions.setdefault(item.experience_id, []).append(item)
        relations: dict[str, list[FollowUpRelation]] = {}
        for row in relation_rows:
            item = FollowUpRelation.model_validate(row["payload"])
            relations.setdefault(item.experience_id, []).append(item)
        result = {}
        for experience_id, quality in qualities.items():
            result[experience_id] = ExperienceAnalysis(
                quality=quality,
                questions=[item for item in questions.get(experience_id, [])
                           if item.analysis_version == quality.analysis_version],
                relations=[item for item in relations.get(experience_id, [])
                           if item.analysis_version == quality.analysis_version],
            )
        return result
