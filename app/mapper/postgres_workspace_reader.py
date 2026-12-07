"""Batch the reads for the native workspace in one PostgreSQL statement."""

from psycopg.rows import dict_row

from app.core.performance import timed_postgres_connect
from app.core.postgres_pool import release_shared_connection
from app.mapper.postgres_interview_experience_mapper import PostgresInterviewExperienceMapper
from app.mapper.postgres_personal_event_mapper import PostgresPersonalEventMapper
from app.mapper.postgres_personal_idea_mapper import PostgresPersonalIdeaMapper
from app.mapper.postgres_personal_todo_mapper import PostgresPersonalTodoMapper
from app.model.interview_experience import InterviewExperience, InterviewQuestion
from app.model.personal_event import PersonalEvent
from app.model.personal_idea import PersonalIdea
from app.model.personal_todo import PersonalTodo

# These private source fields are excluded by the native response contract.
_CALENDAR_READS = {
    "events": """SELECT payload - 'raw_invitation' FROM personal_schedule_events
                 WHERE owner_id = %(owner)s ORDER BY start_at, id""",
    "todos": """SELECT payload FROM personal_todos
                WHERE owner_id = %(owner)s ORDER BY due_date, id""",
    "ideas": """SELECT payload FROM personal_ideas
                WHERE owner_id = %(owner)s ORDER BY created_at DESC, id DESC""",
}
_WORKSPACE_READS = {
    **_CALENDAR_READS,
    "experiences": """SELECT payload - 'raw_text_draft' FROM personal_interview_experiences
                      WHERE owner_id = %(owner)s ORDER BY updated_at DESC, id DESC""",
    "questions": """SELECT q.payload FROM personal_interview_questions q
                    JOIN personal_interview_experiences e ON e.id = q.experience_id
                    WHERE e.owner_id = %(owner)s ORDER BY q.asked_order, q.id""",
}


def _payload_columns(reads: dict[str, str], *, conditional: bool = False) -> str:
    return ", ".join(
        (f"CASE WHEN revision IS DISTINCT FROM %(known)s THEN ARRAY({sql}) END" if conditional
         else f"ARRAY({sql})") + f" AS {name}"
        for name, sql in reads.items()
    )


_CALENDAR_SQL = "SELECT " + _payload_columns(_CALENDAR_READS)
_WORKSPACE_SQL = "SELECT " + _payload_columns(_WORKSPACE_READS)


# Row versions change on writes even when a legacy payload keeps its old updated_at.
# Compute the validator and optional payload in one statement so both use the same
# MVCC snapshot. The metadata read avoids deserializing note and question bodies.
_REVALIDATE_SQL = """
WITH revision AS (
    SELECT
        'W/"' || encode(sha256(convert_to(%(variant)s || extract(epoch FROM pg_postmaster_start_time())::text || ':' || COALESCE(
            string_agg(jsonb_build_array(kind, id, version)::text, chr(10) ORDER BY kind, id),
            ''), 'UTF8')), 'hex') || '"' AS revision
    FROM (
        SELECT 1 AS kind, id, xmin::text AS version FROM personal_schedule_events WHERE owner_id = %(owner)s
        UNION ALL SELECT 2, id, xmin::text FROM personal_todos WHERE owner_id = %(owner)s
        UNION ALL SELECT 3, id, xmin::text FROM personal_ideas WHERE owner_id = %(owner)s
        UNION ALL SELECT 4, id, xmin::text FROM personal_interview_experiences WHERE owner_id = %(owner)s
        UNION ALL SELECT 5, q.id, q.xmin::text FROM personal_interview_questions q
        JOIN personal_interview_experiences e ON e.id = q.experience_id WHERE e.owner_id = %(owner)s
    ) AS versions
)
SELECT revision, """ + _payload_columns(_WORKSPACE_READS, conditional=True) + " FROM revision"


def workspace_dsn(schedule, todos, ideas, experiences) -> str | None:
    """Use the bulk query only when every service reads the same PostgreSQL database."""
    sources = [(schedule, PostgresPersonalEventMapper), (todos, PostgresPersonalTodoMapper),
               (ideas, PostgresPersonalIdeaMapper)]
    if experiences is not None:
        sources.append((experiences, PostgresInterviewExperienceMapper))
    dsn = None
    for service, mapper_type in sources:
        mapper = service.mapper
        if (type(mapper) is not mapper_type or mapper.settings is None
                or mapper._connection_factory != mapper._default_connection
                or service.owner_id != schedule.owner_id):
            return None
        current_dsn = mapper.settings.postgres_dsn
        if dsn is not None and current_dsn != dsn:
            return None
        dsn = current_dsn
    return dsn


def read_workspace(
    dsn: str, owner_id: str, *, include_experiences: bool,
    variant: str | None = None, known_revision: str | None = None,
) -> tuple[dict | None, str | None]:
    """Fetch records and an optional validator; omit records on a matched validator."""
    if include_experiences and variant is not None:
        sql = _REVALIDATE_SQL
        params = {"owner": owner_id, "variant": variant, "known": known_revision}
    else:
        sql = _WORKSPACE_SQL if include_experiences else _CALENDAR_SQL
        params = {"owner": owner_id}
    with timed_postgres_connect(dsn, row_factory=dict_row) as connection:
        row = connection.execute(sql, params, binary=True).fetchone()
    # Validation, serialization and compression do not need to occupy a pooled connection.
    release_shared_connection()
    if row["events"] is None:
        return None, row["revision"]
    return {
        "events": [PersonalEvent.from_storage(item) for item in row["events"]],
        "todos": [PersonalTodo.model_validate(item) for item in row["todos"]],
        "ideas": [PersonalIdea.model_validate(item) for item in row["ideas"]],
        "experiences": [InterviewExperience.model_validate(item) for item in row.get("experiences", [])],
        "questions": [InterviewQuestion.model_validate(item) for item in row.get("questions", [])],
    }, row.get("revision")
