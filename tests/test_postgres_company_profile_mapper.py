"""PostgreSQL persistence for company aliases and profile snapshots (B2)."""

import uuid
from datetime import datetime, timezone

import pytest

from app.core.config import Settings
from app.mapper.postgres_company_profile_mapper import PostgresCompanyProfileMapper
from app.model.company_profile import CompanyAlias, CompanyEntity, CompanyProfile, ProfileSnapshot
from app.service.company_profile.names import normalize_company_key


@pytest.fixture
def postgres_settings() -> Settings:
    settings = Settings(_env_file=".env")
    if settings.storage_backend not in {"postgres", "rustfs", "minio"}:
        pytest.skip("PostgreSQL metadata backend is not configured")
    return settings


def test_postgres_company_profile_round_trip(postgres_settings):
    mapper = PostgresCompanyProfileMapper(settings=postgres_settings)
    company_id = f"b2-test-{uuid.uuid4().hex[:12]}"
    profile_key = f"{company_id}|all|all||company_all|b2-test"
    entity = CompanyEntity(
        company_id=company_id, canonical_name="B2 测试公司", status="confirmed",
        aliases=[CompanyAlias(value="B2 测试公司", normalized=normalize_company_key("B2 测试公司"),
                              alias_type="full_name", status="confirmed", source="test")],
    )
    profile = CompanyProfile(
        company_id=company_id, company_name="B2 测试公司",
        profile_scope="company_all", profile_version="b2-test",
        generated_at=datetime.now(timezone.utc),
    )
    snapshot = ProfileSnapshot(
        profile_key=profile_key, company_id=company_id, role_family="all",
        round_family="all", department=None, profile_scope="company_all",
        profile_version="b2-test", source_fingerprint="test-fingerprint",
        generated_at=profile.generated_at, profile=profile,
    )
    try:
        mapper.save_entity(entity)
        loaded = mapper.get_entity(company_id)
        assert loaded is not None and loaded.canonical_name == "B2 测试公司"
        assert company_id in {item.company_id for item in mapper.list_entities()}

        mapper.save_profile(snapshot)
        cached = mapper.get_profile(profile_key)
        assert cached is not None
        assert cached.source_fingerprint == "test-fingerprint"
        assert cached.profile.company_name == "B2 测试公司"
        assert profile_key in {item.profile_key for item in mapper.list_profiles(company_id)}

        assert mapper.delete_profiles([company_id]) >= 1
        assert mapper.get_profile(profile_key) is None
        assert mapper.delete_entity(company_id) is True
        assert mapper.get_entity(company_id) is None
    finally:
        mapper.delete_profiles([company_id])
        mapper.delete_entity(company_id)
