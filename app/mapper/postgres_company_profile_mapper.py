"""PostgreSQL storage for company aliases and generated profiles (B2)."""

from __future__ import annotations

from typing import Callable

import psycopg
from psycopg.rows import DictRow, dict_row
from psycopg.types.json import Json

from app.core.config import Settings
from app.core.performance import timed_postgres_connect
from app.core.postgres import ensure_postgres_database
from app.mapper.base_company_profile_mapper import BaseCompanyProfileMapper
from app.model.company_profile import CompanyEntity, ProfileSnapshot


class PostgresCompanyProfileMapper(BaseCompanyProfileMapper):
    def __init__(self, settings: Settings | None = None,
                 connection_factory: Callable[[], psycopg.Connection[DictRow]] | None = None) -> None:
        self.settings = settings
        self._connection_factory = connection_factory or self._default_connection
        if settings:
            ensure_postgres_database(settings)
        self.ensure_schema()

    def _default_connection(self) -> psycopg.Connection[DictRow]:
        if not self.settings:
            raise RuntimeError("PostgreSQL settings are required")
        return timed_postgres_connect(self.settings.postgres_dsn, row_factory=dict_row)

    def _connect(self) -> psycopg.Connection[DictRow]:
        return self._connection_factory()

    def ensure_schema(self) -> None:
        with self._connect() as connection:
            connection.execute(
                "CREATE TABLE IF NOT EXISTS company_profile_entities ("
                "company_id TEXT PRIMARY KEY, canonical_name TEXT NOT NULL, "
                "status TEXT NOT NULL, parent_company_id TEXT, "
                "updated_at TIMESTAMPTZ NOT NULL, payload JSONB NOT NULL)"
            )
            connection.execute(
                "CREATE INDEX IF NOT EXISTS idx_company_profile_entities_status "
                "ON company_profile_entities (status, canonical_name)"
            )
            connection.execute(
                "CREATE TABLE IF NOT EXISTS company_profile_snapshots ("
                "profile_key TEXT PRIMARY KEY, company_id TEXT NOT NULL, "
                "role_family TEXT NOT NULL, round_family TEXT NOT NULL, "
                "department TEXT, profile_scope TEXT NOT NULL, "
                "profile_version TEXT NOT NULL, source_fingerprint TEXT NOT NULL, "
                "generated_at TIMESTAMPTZ NOT NULL, payload JSONB NOT NULL)"
            )
            connection.execute(
                "CREATE INDEX IF NOT EXISTS idx_company_profile_snapshots_company "
                "ON company_profile_snapshots (company_id, profile_scope, role_family, round_family)"
            )
            connection.commit()

    def save_entity(self, entity: CompanyEntity) -> CompanyEntity:
        with self._connect() as connection:
            connection.execute(
                "INSERT INTO company_profile_entities "
                "(company_id, canonical_name, status, parent_company_id, updated_at, payload) "
                "VALUES (%s, %s, %s, %s, %s, %s) "
                "ON CONFLICT (company_id) DO UPDATE SET "
                "canonical_name=EXCLUDED.canonical_name, status=EXCLUDED.status, "
                "parent_company_id=EXCLUDED.parent_company_id, updated_at=EXCLUDED.updated_at, "
                "payload=EXCLUDED.payload",
                (entity.company_id, entity.canonical_name, entity.status,
                 entity.parent_company_id, entity.updated_at,
                 Json(entity.model_dump(mode="json"))),
            )
            connection.commit()
        return entity.model_copy(deep=True)

    def get_entity(self, company_id: str) -> CompanyEntity | None:
        with self._connect() as connection:
            row = connection.execute(
                "SELECT payload FROM company_profile_entities WHERE company_id=%s",
                (company_id,),
            ).fetchone()
        return CompanyEntity.model_validate(row["payload"]) if row else None

    def list_entities(self) -> list[CompanyEntity]:
        with self._connect() as connection:
            rows = connection.execute(
                "SELECT payload FROM company_profile_entities "
                "ORDER BY canonical_name, company_id"
            ).fetchall()
        return [CompanyEntity.model_validate(row["payload"]) for row in rows]

    def delete_entity(self, company_id: str) -> bool:
        with self._connect() as connection:
            cursor = connection.execute(
                "DELETE FROM company_profile_entities WHERE company_id=%s", (company_id,))
            connection.commit()
            return cursor.rowcount > 0

    def save_profile(self, snapshot: ProfileSnapshot) -> ProfileSnapshot:
        with self._connect() as connection:
            connection.execute(
                "INSERT INTO company_profile_snapshots "
                "(profile_key, company_id, role_family, round_family, department, "
                "profile_scope, profile_version, source_fingerprint, generated_at, payload) "
                "VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s) "
                "ON CONFLICT (profile_key) DO UPDATE SET "
                "company_id=EXCLUDED.company_id, role_family=EXCLUDED.role_family, "
                "round_family=EXCLUDED.round_family, department=EXCLUDED.department, "
                "profile_scope=EXCLUDED.profile_scope, profile_version=EXCLUDED.profile_version, "
                "source_fingerprint=EXCLUDED.source_fingerprint, "
                "generated_at=EXCLUDED.generated_at, payload=EXCLUDED.payload",
                (snapshot.profile_key, snapshot.company_id, snapshot.role_family,
                 snapshot.round_family, snapshot.department, snapshot.profile_scope,
                 snapshot.profile_version, snapshot.source_fingerprint,
                 snapshot.generated_at, Json(snapshot.model_dump(mode="json"))),
            )
            connection.commit()
        return snapshot.model_copy(deep=True)

    def get_profile(self, profile_key: str) -> ProfileSnapshot | None:
        with self._connect() as connection:
            row = connection.execute(
                "SELECT payload FROM company_profile_snapshots WHERE profile_key=%s",
                (profile_key,),
            ).fetchone()
        return ProfileSnapshot.model_validate(row["payload"]) if row else None

    def list_profiles(self, company_id: str | None = None) -> list[ProfileSnapshot]:
        with self._connect() as connection:
            if company_id is None:
                rows = connection.execute(
                    "SELECT payload FROM company_profile_snapshots "
                    "ORDER BY company_id, profile_scope, role_family, round_family"
                ).fetchall()
            else:
                rows = connection.execute(
                    "SELECT payload FROM company_profile_snapshots WHERE company_id=%s "
                    "ORDER BY profile_scope, role_family, round_family", (company_id,),
                ).fetchall()
        return [ProfileSnapshot.model_validate(row["payload"]) for row in rows]

    def delete_profiles(self, company_ids: list[str] | None = None) -> int:
        with self._connect() as connection:
            if company_ids is None:
                cursor = connection.execute("DELETE FROM company_profile_snapshots")
            else:
                cursor = connection.execute(
                    "DELETE FROM company_profile_snapshots WHERE company_id=ANY(%s)",
                    (list(company_ids),),
                )
            connection.commit()
            return cursor.rowcount
