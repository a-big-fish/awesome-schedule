"""Resume review module: contracts, matching, validation and streaming."""

import asyncio
import json

from fastapi.testclient import TestClient

from app.controller.schema.review_dto import ReviewInput
from app.core.dependencies import get_interview_experience_mapper
from app.mapper.memory_interview_experience_mapper import MemoryInterviewExperienceMapper
from app.mapper.memory_my_resume_mapper import MemoryMyResumeMapper
from app.mapper.memory_personal_event_mapper import MemoryPersonalEventMapper
from app.model.auth import AuthUser
from app.model.interview_experience import InterviewExperience, InterviewQuestion
from app.service.ai_providers.base import AIInterviewProvider
from app.service.auth_service import hash_password
from app.service.interview_experience_service import InterviewExperienceService
from app.service.personal_schedule_service import PersonalScheduleService
from app.service.resume_assistant_service import ResumeContext
from app.service.review.matcher import ExperienceMatcher
from app.service.review.orchestrator import stream_review
from app.service.review.validator import validate_report
from app.service.skills.registry import SkillRegistry
from tests.test_public_multiuser import _login, _public_fixture

CONTEXT = ResumeContext(page_count=2, pages={
    1: "负责订单系统重构，QPS 从 800 提升到 2400，延迟 p99 从 1.2s 降到 320ms。",
    2: "技能：Python、Go、PostgreSQL、Redis。",
})


def test_validator_anchors_dedupes_and_orders_suggestions():
    data = {
        "summary": {"verdict": "整体可用", "highlights": ["技术栈匹配"], "risks": ["缺少量化"]},
        "suggestions": [
            {"category": "project", "page": 2, "original": "QPS 从 800 提升到 2400",
             "issue": "缺少基线口径", "advice": "补改造前数据", "severity": "high", "source": "jd"},
            {"category": "project", "page": 1, "original": "QPS 从 800 提升到 2400",
             "issue": "缺少基线口径", "advice": "补改造前数据", "severity": "low", "source": "jd"},
            {"category": "wording", "original": "我是一名优秀的工程师", "issue": "空话",
             "advice": "删掉", "severity": "medium", "source": "skill"},
        ],
    }
    report = validate_report(data, CONTEXT)
    assert report.summary.verdict == "整体可用"
    assert len(report.suggestions) == 1
    suggestion = report.suggestions[0]
    assert suggestion.page == 1  # corrected from the model's wrong page
    assert suggestion.severity == "high"
    assert suggestion.advice == "补改造前数据"


def test_validator_keeps_demo_improvement_only_for_project_findings():
    data = {
        "summary": {"verdict": "整体可用"},
        "suggestions": [
            {"category": "project", "original": "QPS 从 800 提升到 2400",
             "issue": "缺少业务场景和数据口径", "advice": "补充场景与验证方式",
             "severity": "high", "source": "jd",
             "sample_improvement": "[示范改进（仅作参考）] 在某中型电商订单场景中，将支付链路拆成幂等受理与异步对账..."},
            {"category": "wording", "original": "QPS 从 800 提升到 2400",
             "issue": "措辞空泛", "advice": "改为具体动作",
             "severity": "low", "source": "review",
             "sample_improvement": "不应保留"},
        ],
    }
    report = validate_report(data, CONTEXT)
    project = next(item for item in report.suggestions if item.category == "project")
    wording = next(item for item in report.suggestions if item.category == "wording")
    assert project.sample_improvement.startswith("在某中型电商订单场景中")
    assert "示范改进（仅作参考）" not in project.sample_improvement
    assert wording.sample_improvement == ""


def test_review_prompt_requests_grounded_demo_improvement():
    from app.service.review.context import review_messages

    payload = ReviewInput(version="v1", jd="Java 后端", company="字节跳动",
                          role="Java 后端", requirements="重点看项目结果")
    messages = review_messages(CONTEXT, payload, [], [])
    system = messages[0].content
    assert "sample_improvement" in system
    assert "[示范改进（仅作参考）]" in system or "示范改进（仅作参考）" in system
    assert "不得使用真实公司名" in system
    assert "不得把 sample_improvement 的内容写入" in system


def test_validator_drops_coverage_evidence_that_is_not_in_the_resume():
    data = {
        "summary": {
            "verdict": "整体可用",
            "coverage": [
                {"requirement": "消息队列", "status": "covered", "source": "jd",
                 "evidence": "项目二使用 Kafka 削峰"},
                {"requirement": "高并发", "status": "covered", "source": "jd",
                 "evidence": "QPS 从 800 提升到 2400"},
            ],
        },
        "suggestions": [],
    }
    report = validate_report(data, CONTEXT)
    assert report.summary.coverage[0].evidence == ""
    assert report.summary.coverage[1].evidence == "QPS 从 800 提升到 2400"


def test_matcher_prefers_own_experiences_then_public_ones():
    mapper = MemoryInterviewExperienceMapper()
    schedule = PersonalScheduleService(MemoryPersonalEventMapper(), MemoryMyResumeMapper())
    owner = "owner-1"
    own = mapper.save_experience(InterviewExperience(
        owner_id=owner, title="字节一面", company="字节跳动", position="Java后端", feeling="概述"))
    mapper.save_question(InterviewQuestion(experience_id=own.id, category="project", asked_order=1,
                                           question_text="讲讲你的项目"), owner)
    other = mapper.save_experience(InterviewExperience(
        owner_id="owner-2", title="字节二面", company="字节跳动", position="Java后端", feeling="概述"))
    mapper.save_question(InterviewQuestion(experience_id=other.id, category="project", asked_order=1,
                                           question_text="为什么用消息队列"), "owner-2")
    unrelated = mapper.save_experience(InterviewExperience(
        owner_id="owner-2", title="美团", company="美团", position="产品", feeling="概述"))
    mapper.save_question(InterviewQuestion(experience_id=unrelated.id, category="project", asked_order=1,
                                           question_text="聊聊产品"), "owner-2")

    service = InterviewExperienceService(mapper, schedule, owner)
    matches = ExperienceMatcher(service).match(company="字节跳动", role="Java")
    assert [match.source for match in matches] == ["own", "plaza"]
    assert [match.company for match in matches] == ["字节跳动", "字节跳动"]
    assert matches[0].questions == ("讲讲你的项目",)


def test_skill_registry_lists_local_review_packages(tmp_path):
    package = tmp_path / "resume-engineering"
    package.mkdir()
    (package / "SKILL.md").write_text("只按 STAR 结构审阅。", encoding="utf-8")
    (package / "skill.json").write_text(json.dumps({
        "id": "offerhunter.resume-engineering", "name": "OfferHunter", "version": "1.0.0",
        "license": "MIT", "entry": "SKILL.md", "capabilities": ["resume.review"],
        "conformance": {"status": "passed"},
    }), encoding="utf-8")
    pending = tmp_path / "pending"
    pending.mkdir()
    (pending / "SKILL.md").write_text("待准入", encoding="utf-8")
    (pending / "skill.json").write_text(json.dumps({
        "id": "pending.review", "name": "Pending", "version": "0.1", "license": "MIT",
        "entry": "SKILL.md", "capabilities": ["resume.review"],
        "conformance": {"status": "pending"},
    }), encoding="utf-8")
    disabled = tmp_path / "disabled"
    disabled.mkdir()
    (disabled / "SKILL.md").write_text("不该出现", encoding="utf-8")
    (disabled / "skill.json").write_text(json.dumps({
        "id": "x", "enabled": False, "entry": "SKILL.md"}), encoding="utf-8")

    registry = SkillRegistry(root=tmp_path)
    assert [skill.id for skill in registry.for_review(use_skill=False)] == ["builtin.review"]
    enabled = registry.for_review(use_skill=True)
    assert [skill.id for skill in enabled] == ["builtin.review", "offerhunter.resume-engineering"]
    assert enabled[1].license == "MIT"
    assert "pending.review" not in [skill.id for skill in enabled]


class FakeProvider(AIInterviewProvider):
    name = "fake"

    def __init__(self, payload: dict) -> None:
        self.payload = payload

    async def stream(self, messages, config=None, **kwargs):
        text = json.dumps(self.payload, ensure_ascii=False)
        yield text[:20]
        yield text[20:]


def test_review_stream_returns_report_and_saves_it():
    payload = {
        "schema": "ReviewReport.v1",
        "summary": {"verdict": "整体可用", "highlights": [], "risks": []},
        "suggestions": [{"category": "project", "original": "QPS 从 800 提升到 2400",
                         "issue": "缺少口径", "advice": "补基线", "severity": "high", "source": "jd"}],
    }
    saved: dict = {}
    sources = {"skills": [{"id": "builtin.review", "name": "内置审阅规则", "version": "1", "license": "internal"}],
               "experiences": [{"id": "e1", "company": "字节", "position": "Java", "round": "一面",
                                "source": "own", "questions": 2}]}

    def save(report):
        saved.update(report)
        return {"review_id": "review-1"}

    async def collect():
        stream = stream_review(provider=FakeProvider(payload), config=None, messages=[],
                               context=CONTEXT, request_id="r1", model_id=None, save=save,
                               sources=sources)
        return [json.loads(frame.removeprefix("data: ")) async for frame in stream]

    events = asyncio.run(collect())
    kinds = [event["type"] for event in events]
    assert kinds[0] == "stage" and kinds[-1] == "done"
    report = next(event for event in events if event["type"] == "report")["report"]
    assert report["summary"]["verdict"] == "整体可用"
    assert report["suggestions"][0]["page"] == 1
    assert saved["suggestions"][0]["advice"] == "补基线"
    assert any(event["type"] == "saved" and event["review_id"] == "review-1" for event in events)
    source_event = next(event for event in events if event["type"] == "sources")
    assert source_event["skills"][0]["id"] == "builtin.review"
    assert source_event["experiences"][0]["source"] == "own"


def test_review_store_persists_review_documents_and_kind(tmp_path):
    from app.mapper.local_resume_file_storage import LocalResumeFileStorage
    from app.service.resume_review_store import ResumeReviewStore

    storage = LocalResumeFileStorage(tmp_path)
    pdf_key = storage.save_pdf(b"%PDF-1.4", "cv.pdf", "resume-1")
    store = ResumeReviewStore(storage)
    document = store.save_report(
        owner_id="owner-1", resume_id="resume-1", pdf_path=pdf_key,
        inputs={"jd": "Java 后端", "use_skill": False, "use_experiences": True},
        sources={"skills": [{"id": "builtin.review", "name": "内置审阅规则", "version": "1",
                              "license": "internal"}], "experiences": []},
        report={"schema": "ReviewReport.v1", "summary": {"verdict": "整体可用"},
                "suggestions": [{"issue": "缺少口径"}]})
    summaries = store.list(pdf_path=pdf_key, owner_id="owner-1")
    assert summaries[0]["kind"] == "review"
    assert summaries[0]["suggestion_count"] == 1
    loaded = store.read(pdf_path=pdf_key, owner_id="owner-1", review_id=document["review_id"])
    assert loaded["report"]["summary"]["verdict"] == "整体可用"
    assert loaded["inputs"]["jd"] == "Java 后端"
    assert loaded["sources"]["skills"][0]["name"] == "内置审阅规则"
    assert store.list(pdf_path=pdf_key, owner_id="someone-else") == []


def test_review_pane_is_rendered_on_the_assistant_page(tmp_path):
    app, users, *_ = _public_fixture(tmp_path)
    user = AuthUser(email="review-pane@example.com", password_hash=hash_password("review-password"),
                    email_verified=True)
    users.create_user(user)
    with TestClient(app, base_url="https://testserver") as client:
        _login(client, user.email, "review-password")
        page = client.get("/my-schedule/interviews").text
        for marker in ('data-assistant-mode="audit"', ">简历分析<", "data-audit-form", "开始分析",
                       "只出分析意见", "启用简历 Skill", "name=\"use_skill\" checked",
                       "参考面经", "data-audit-info", "data-audit-info-tooltip",
                       "data-audit-history"):
            assert marker in page


def test_review_route_requires_a_resume(tmp_path):
    app, users, *_ = _public_fixture(tmp_path)
    user = AuthUser(email="review@example.com", password_hash=hash_password("review-password"),
                    email_verified=True)
    users.create_user(user)
    with TestClient(app, base_url="https://testserver") as client:
        csrf = _login(client, user.email, "review-password")
        response = client.post("/my-schedule/resume/review", json={
            "version": "missing", "jd": "Java 后端", "role": "Java",
            "requirements": "按简约风格审", "use_skill": True, "use_experiences": True,
        }, headers={"X-CSRF-Token": csrf})
        assert response.status_code == 404
