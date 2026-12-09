"""Keep default route tests on local storage regardless of deployment .env."""

import os
from pathlib import Path

import pytest
from psycopg.conninfo import conninfo_to_dict


os.environ["APP_MODE"] = "local"
os.environ["STORAGE_BACKEND"] = "memory"
# Test traffic must not land in the deployment's performance database, or the admin
# dashboard stops describing real use. Automated samples get their own file instead.
os.environ.setdefault("PERFORMANCE_DB_PATH",
                      str(Path(__file__).resolve().parents[1] / ".performance-tests.sqlite3"))

# The resume pipeline is the other shared backend. Without this, a test that exercises an
# upload route without injecting its own service writes a synthetic ~800 byte PDF into the
# deployment's RustFS bucket and a matching row into its PostgreSQL metadata under owner
# "local" (527 such rows had accumulated before this guard). Test files land under
# data/test-runtime/ instead, which is covered by .gitignore.
_TEST_RUNTIME = Path(__file__).resolve().parents[1] / "data" / "test-runtime"

import app.core.dependencies as dependencies  # noqa: E402
from app.mapper.local_resume_file_storage import LocalResumeFileStorage  # noqa: E402
from app.mapper.memory_resume_mapper import MemoryResumeMapper  # noqa: E402

_TEST_RESUME_STORAGE = LocalResumeFileStorage(_TEST_RUNTIME)
_TEST_RESUME_MAPPER = MemoryResumeMapper()
# Patch the internal builders, not the cached factories: FastAPI matches dependency
# overrides by function identity, and replacing `get_resume_mapper` itself would stop the
# per-test overrides in _public_fixture from matching.
dependencies._build_resume_file_storage = lambda settings: _TEST_RESUME_STORAGE
dependencies._build_resume_mapper = lambda settings: _TEST_RESUME_MAPPER
for factory in (dependencies.get_resume_file_storage,
                dependencies.get_resume_mapper,
                dependencies.get_resume_parser_service,
                dependencies.get_ai_interview_service,
                dependencies.get_my_interview_service):
    factory.cache_clear()


@pytest.fixture(scope="session")
def postgres_settings():
    """Use an explicitly configured PostgreSQL database reserved for testing."""
    from app.core.config import Settings

    dsn = os.environ.get("AWESOME_SCHEDULE_TEST_POSTGRES_DSN")
    if not dsn:
        pytest.skip("未配置专用测试库 AWESOME_SCHEDULE_TEST_POSTGRES_DSN")
    connection = conninfo_to_dict(dsn)
    database = connection.get("dbname")
    if not database or database in {"postgres", "template0", "template1", Settings().pg_dbname}:
        pytest.fail("请为 PostgreSQL 集成测试指定独立数据库", pytrace=False)
    return Settings(
        _env_file=None, storage_backend="postgres",
        pg_dbname=database, pg_host=connection.get("host", "127.0.0.1"),
        pg_port=connection.get("port", 5432), pg_user=connection.get("user", "postgres"),
        pg_password=connection.get("password", ""),
    )
