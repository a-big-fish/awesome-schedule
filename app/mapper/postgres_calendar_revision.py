"""Durable account calendar revisions and commit-time notifications."""

import psycopg
from psycopg import sql
from psycopg.rows import dict_row

from app.core.config import Settings
from app.core.postgres import ensure_postgres_database
from app.core.postgres_pool import connection
from app.mapper.postgres_personal_event_mapper import PostgresPersonalEventMapper
from app.mapper.postgres_personal_idea_mapper import PostgresPersonalIdeaMapper
from app.mapper.postgres_personal_todo_mapper import PostgresPersonalTodoMapper


CHANNEL = "awesome_calendar_revision"
TRACKED_TABLES = ("personal_schedule_events", "personal_ideas", "personal_todos")
TRIGGER = "record_calendar_revision"
SCHEMA_LOCK = 6145001132820


def ensure_calendar_revision_schema(settings: Settings) -> None:
    """Install the additive schema once, coordinating parallel worker startups."""
    ensure_postgres_database(settings)
    with psycopg.connect(settings.postgres_dsn) as db:
        db.execute("SET LOCAL lock_timeout = '5s'")
        db.execute("SELECT pg_advisory_xact_lock(%s)", (SCHEMA_LOCK,))
        trigger_count = db.execute(
            "SELECT count(*) FROM pg_trigger WHERE tgname = %s AND tgrelid IN "
            "(to_regclass(%s), to_regclass(%s), to_regclass(%s)) AND tgenabled = 'O'",
            (TRIGGER, *TRACKED_TABLES),
        ).fetchone()[0]
        if trigger_count == len(TRACKED_TABLES):
            return

        tables = db.execute("SELECT to_regclass(%s), to_regclass(%s), to_regclass(%s)",
                            TRACKED_TABLES).fetchone()
        if None in tables:
            # On a fresh install the API may not have constructed these mappers yet.
            for mapper in (PostgresPersonalEventMapper, PostgresPersonalIdeaMapper, PostgresPersonalTodoMapper):
                mapper(settings)

        db.execute("""
            CREATE TABLE IF NOT EXISTS personal_calendar_revisions (
                owner_id TEXT PRIMARY KEY,
                revision BIGINT NOT NULL
            )
        """)
        db.execute("""
            CREATE OR REPLACE FUNCTION bump_personal_calendar_revision() RETURNS trigger
            LANGUAGE plpgsql AS $$
            DECLARE
                changed_owners TEXT[];
                changed_owner TEXT;
                new_revision BIGINT;
            BEGIN
                IF TG_OP = 'DELETE' THEN
                    changed_owners := ARRAY[OLD.owner_id];
                ELSIF TG_OP = 'UPDATE' AND NEW IS NOT DISTINCT FROM OLD THEN
                    RETURN NULL;
                ELSIF TG_OP = 'UPDATE' AND NEW.owner_id <> OLD.owner_id THEN
                    changed_owners := ARRAY[least(NEW.owner_id, OLD.owner_id),
                                            greatest(NEW.owner_id, OLD.owner_id)];
                ELSE
                    changed_owners := ARRAY[NEW.owner_id];
                END IF;
                FOREACH changed_owner IN ARRAY changed_owners LOOP
                    INSERT INTO personal_calendar_revisions AS revisions (owner_id, revision)
                    VALUES (changed_owner, 1)
                    ON CONFLICT (owner_id) DO UPDATE SET revision = revisions.revision + 1
                    RETURNING revision INTO new_revision;
                    PERFORM pg_notify('awesome_calendar_revision',
                        json_build_array(changed_owner, new_revision)::text);
                END LOOP;
                RETURN NULL;
            END;
            $$
        """)
        for table in TRACKED_TABLES:
            db.execute(sql.SQL("""
                CREATE OR REPLACE TRIGGER {trigger} AFTER INSERT OR UPDATE OR DELETE ON {table}
                FOR EACH ROW EXECUTE FUNCTION bump_personal_calendar_revision()
            """).format(trigger=sql.Identifier(TRIGGER), table=sql.Identifier(table)))


def calendar_revision(settings: Settings, owner_id: str) -> int:
    """Read one primary-key row. Accounts without calendar writes start at zero."""
    with connection(settings.postgres_dsn, row_factory=dict_row) as db:
        row = db.execute("SELECT revision FROM personal_calendar_revisions WHERE owner_id = %s",
                         (owner_id,)).fetchone()
    return row["revision"] if row else 0
