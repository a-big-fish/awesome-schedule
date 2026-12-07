"""Company normalization and alias maintenance (B2)."""

from app.mapper.memory_company_profile_mapper import MemoryCompanyProfileMapper
from app.model.company_profile import CompanyAlias, CompanyEntity
from app.model.interview_experience import InterviewExperience
from app.service.company_profile.names import normalize_company_key
from app.service.company_profile.normalization import CompanyNormalizationService


def _service() -> CompanyNormalizationService:
    service = CompanyNormalizationService(MemoryCompanyProfileMapper())
    service.ensure_seeded()
    return service


def test_normalize_company_key_handles_fullwidth_punctuation_and_legal_suffix():
    assert normalize_company_key(" 字节跳动（中国交易与广告） ") == "字节跳动中国交易与广告"
    assert normalize_company_key("深圳市新威尔电子有限公司") == "深圳市新威尔电子"
    assert normalize_company_key("Ｍｏｋａ") == "moka"


def test_seeded_aliases_resolve_to_canonical_company():
    service = _service()
    assert service.resolve("字节").company_id == "bytedance"
    assert service.resolve("字节").canonical_name == "字节跳动"
    assert service.resolve("虾皮Shopee").company_id == "shopee"
    assert service.resolve("moka").company_id == "moka"
    assert service.resolve("Moka").company_id == "moka"
    assert service.resolve("柠檬微趣  面试").company_id == "ningmeng"
    assert service.resolve("浩鲸7.29").company_id == "haojing"
    assert service.resolve("深势 一").company_id == "shenshi"
    assert service.resolve("同花顺安卓").company_id == "ths"


def test_annotation_keeps_department_and_does_not_rewrite_raw_name():
    service = _service()
    raw = "字节跳动（中国交易与广告）"
    match = service.resolve(raw)
    assert match.company_id == "bytedance"
    assert match.department_annotation == "中国交易与广告"
    experience = InterviewExperience(owner_id="o", title="面经", company=raw)
    service.resolve(experience.company)
    assert experience.company == raw


def test_subsidiary_and_recruiting_entity_are_not_merged_unconditionally():
    service = _service()
    yonyou = service.resolve("用友")
    finance = service.resolve("用友金融")
    assert yonyou.company_id == "yonyou"
    assert finance.company_id == "yonyou-finance"
    assert finance.merge_policy == "separate_entity"
    finance_entity = service.get_entity("yonyou-finance")
    assert finance_entity.parent_company_id == "yonyou"

    tiktok = service.resolve("TikTok")
    assert tiktok.company_id == "tiktok"
    assert tiktok.merge_policy == "separate_entity"
    assert service.get_entity("tiktok").parent_company_id == "bytedance"
    assert service.resolve("字节").company_id == "bytedance"


def test_unknown_names_become_pending_and_anonymized_names_stay_separate():
    service = _service()
    first = service.resolve("北京某小厂")
    second = service.resolve("北京小厂")
    assert first.status == "pending" and "company_alias_pending" in first.warnings
    assert second.status == "pending"
    assert first.company_id != second.company_id
    assert first.company_id.startswith("pending-")
    # A trailing numeral without a separator must not be stripped into a merge.
    assert service.resolve("美团三").company_id != "meituan"


def test_manual_alias_add_review_and_merge():
    service = _service()
    service.add_alias("bytedance", "抖音", alias_type="brand", status="confirmed")
    assert service.resolve("抖音").company_id == "bytedance"

    match = service.resolve("华为科技")
    assert match.company_id == "huawei"
    assert "company_alias_pending" in match.warnings
    service.review_alias("huawei", "华为科技", "confirmed")
    assert "company_alias_pending" not in service.resolve("华为科技").warnings
    assert any(row["alias"] == "华为科技" for row in service.list_pending_aliases()) is False

    service.review_alias("huawei", "华为科技", "rejected")
    rejected = service.resolve("华为科技")
    assert rejected.company_id != "huawei"
    assert rejected.status == "pending"

    service.create_entity("测试临时公司", company_id="test-temp")
    service.merge_entities("test-temp", "bytedance")
    assert service.resolve("测试临时公司").company_id == "bytedance"
    assert service.get_entity("test-temp").status == "archived"


def test_pending_alias_listing_is_auditable():
    service = _service()
    pending = service.list_pending_aliases()
    assert any(row["alias"] in {"腾讯控股", "百度在线", "华为科技"} for row in pending)
    assert all({"company_id", "canonical_name", "alias", "status"} <= set(row)
               for row in pending)


def test_alias_revision_changes_after_manual_review():
    service = _service()
    before = service.revision()
    service.review_alias("huawei", "华为科技", "confirmed")
    assert service.revision() != before


def test_registry_ttl_picks_up_external_manual_changes():
    mapper = MemoryCompanyProfileMapper()
    service = CompanyNormalizationService(mapper, cache_ttl_seconds=0)
    service.ensure_seeded()
    mapper.save_entity(CompanyEntity(
        company_id="external-test", canonical_name="外部测试公司",
        aliases=[CompanyAlias(
            value="外部测试公司", normalized=normalize_company_key("外部测试公司"),
            alias_type="full_name", status="confirmed", source="manual")],
    ))
    assert service.resolve("外部测试公司").company_id == "external-test"
