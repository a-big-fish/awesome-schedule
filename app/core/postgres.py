"""Helpers for PostgreSQL database bootstrap."""

from threading import Lock

import psycopg
from psycopg import sql
from psycopg.conninfo import make_conninfo

from app.core.config import Settings

_prepared_databases: set[str] = set()
_prepared_database_lock = Lock()
_DATABASE_BOOTSTRAP_WAIT_SECONDS = 0.5
_ADMIN_STATEMENT_TIMEOUT_MS = 10_000


def ensure_postgres_database(settings: Settings) -> None:
    """Create the configured application database when it does not exist.

    A database outage at process start used to queue every request behind the one
    bootstrap thread waiting on the admin connection. Wait briefly for an in-flight
    bootstrap, then let the caller's normal query report the outage instead.
    """
    if settings.pg_dbname in _prepared_databases:
        return

    if not _prepared_database_lock.acquire(timeout=_DATABASE_BOOTSTRAP_WAIT_SECONDS):
        return
    try:
        if settings.pg_dbname in _prepared_databases:
            return
        try:
            admin_dsn = make_conninfo(
                settings.postgres_admin_dsn,
                options=f"-c statement_timeout={_ADMIN_STATEMENT_TIMEOUT_MS}",
            )
            with psycopg.connect(
                admin_dsn,
                autocommit=True,
                connect_timeout=int(settings.pg_connect_timeout_seconds),
            ) as connection:
                with connection.cursor() as cursor:
                    cursor.execute(
                        "SELECT 1 FROM pg_database WHERE datname = %s",
                        (settings.pg_dbname,),
                    )
                    if cursor.fetchone():
                        _prepared_databases.add(settings.pg_dbname)
                        return
                    cursor.execute(
                        sql.SQL("CREATE DATABASE {}").format(
                            sql.Identifier(settings.pg_dbname)
                        )
                    )
            _prepared_databases.add(settings.pg_dbname)
        except psycopg.errors.DuplicateDatabase:
            _prepared_databases.add(settings.pg_dbname)
    finally:
        _prepared_database_lock.release()
