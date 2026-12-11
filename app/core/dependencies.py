from __future__ import annotations

from functools import lru_cache
from pathlib import Path
from typing import TYPE_CHECKING

from fastapi import Depends, Request

from app.core.config import Settings, get_settings
from app.mapper.base_my_resume_mapper import BaseMyResumeMapper
from app.mapper.base_interview_experience_mapper import BaseInterviewExperienceMapper
from app.mapper.base_company_profile_mapper import BaseCompanyProfileMapper
from app.mapper.base_interview_session_mapper import BaseInterviewSessionMapper
from app.mapper.base_bagu_card_mapper import BaseBaguCardMapper
from app.mapper.base_bagu_annotation_mapper import BaseBaguAnnotationMapper
from app.mapper.base_bagu_review_mapper import BaseBaguReviewMapper
from app.mapper.base_enterprise_calendar_mapper import BaseEnterpriseCalendarMapper
from app.mapper.base_personal_event_mapper import BasePersonalEventMapper
from app.mapper.base_personal_todo_mapper import BasePersonalTodoMapper
from app.mapper.base_resume_file_storage import ResumeFileStorage
from app.mapper.base_resume_mapper import BaseResumeMapper
from app.mapper.base_schedule_mapper import BaseScheduleMapper
from app.mapper.local_resume_file_storage import LocalResumeFileStorage
from app.mapper.memory_my_resume_mapper import MemoryMyResumeMapper
from app.mapper.memory_interview_experience_mapper import MemoryInterviewExperienceMapper
from app.mapper.memory_company_profile_mapper import MemoryCompanyProfileMapper
from app.mapper.memory_enterprise_calendar_mapper import MemoryEnterpriseCalendarMapper
from app.mapper.memory_personal_event_mapper import MemoryPersonalEventMapper
from app.mapper.memory_personal_todo_mapper import MemoryPersonalTodoMapper
from app.mapper.memory_resume_mapper import MemoryResumeMapper
from app.mapper.memory_schedule_mapper import MemoryScheduleMapper
from app.mapper.postgres_my_resume_mapper import PostgresMyResumeMapper
from app.mapper.postgres_interview_experience_mapper import PostgresInterviewExperienceMapper
from app.mapper.postgres_company_profile_mapper import PostgresCompanyProfileMapper
from app.mapper.postgres_enterprise_calendar_mapper import PostgresEnterpriseCalendarMapper
from app.mapper.postgres_personal_event_mapper import PostgresPersonalEventMapper
from app.mapper.postgres_personal_todo_mapper import PostgresPersonalTodoMapper
from app.mapper.postgres_resume_mapper import PostgresResumeMapper
from app.mapper.postgres_schedule_mapper import PostgresScheduleMapper
from app.mapper.storage_factory import build_resume_file_storage
from app.service.ai_interview_service import AIInterviewService
from app.service.ai_providers.base import AIInterviewProvider
from app.service.ai_providers.openai_compatible import OpenAICompatibleProvider
from app.service.ai_providers.static import StaticAIInterviewProvider
from app.service.event_text_parser import EventInterpretService
from app.service.my_interview_service import MyInterviewService
from app.service.resume_parser_service import ResumeParserService
from app.service.schedule_service import ScheduleService
from app.service.enterprise_calendar_service import EnterpriseCalendarService
from app.service.personal_schedule_service import PersonalScheduleService
from app.service.personal_todo_service import PersonalTodoService
from app.service.interview_experience_service import InterviewExperienceService
from app.service.personal_resume_service import PersonalResumeStateService

if TYPE_CHECKING:
    from app.mapper.experience_analysis_reader import B1ExperienceAnalysisReader
    from app.service.company_profile import CompanyNormalizationService, CompanyProfileService


@lru_cache
def get_settings() -> Settings:
    return Settings()


def get_event_interpret_service(request: Request) -> EventInterpretService:
    """Configure natural-language schedule parsing for this app instance."""
    return EventInterpretService(request.app.state.settings)


def _build_schedule_mapper(settings: Settings) -> BaseScheduleMapper:
    if settings.storage_backend in {"postgres", "rustfs", "minio"}:
        return PostgresScheduleMapper(settings=settings)
    return MemoryScheduleMapper()


def _build_resume_mapper(settings: Settings) -> BaseResumeMapper:
    if settings.storage_backend in {"postgres", "rustfs", "minio"}:
        return PostgresResumeMapper(settings=settings)
    return MemoryResumeMapper()


def _build_resume_file_storage(settings: Settings) -> ResumeFileStorage:
    if settings.storage_backend in {"rustfs", "minio", "postgres"}:
        return build_resume_file_storage(settings)
    return LocalResumeFileStorage(Path("data"))


@lru_cache
def get_schedule_mapper() -> BaseScheduleMapper:
    return _build_schedule_mapper(get_settings())


@lru_cache
def get_resume_mapper() -> BaseResumeMapper:
    return _build_resume_mapper(get_settings())


@lru_cache
def get_schedule_service() -> ScheduleService:
    return ScheduleService(
        schedule_mapper=get_schedule_mapper(),
        calendar_service=get_enterprise_calendar_service(),
    )


@lru_cache
def get_resume_file_storage() -> ResumeFileStorage:
    return _build_resume_file_storage(get_settings())


@lru_cache
def get_resume_parser_service() -> ResumeParserService:
    return ResumeParserService(
        resume_mapper=get_resume_mapper(),
        file_storage=get_resume_file_storage(),
    )


@lru_cache
def get_ai_interview_provider() -> AIInterviewProvider:
    settings = get_settings()
    if settings.ai_provider == "openai_compatible":
        return OpenAICompatibleProvider(settings)
    return StaticAIInterviewProvider()


@lru_cache
def get_ai_interview_service() -> AIInterviewService:
    return AIInterviewService(
        schedule_mapper=get_schedule_mapper(),
        resume_mapper=get_resume_mapper(),
        file_storage=get_resume_file_storage(),
        provider=get_ai_interview_provider(),
        settings=get_settings(),
    )

def _build_my_resume_mapper(settings: Settings) -> BaseMyResumeMapper:
    if settings.storage_backend in {"postgres", "rustfs", "minio"}:
        return PostgresMyResumeMapper(settings=settings)
    return MemoryMyResumeMapper()


@lru_cache
def get_my_resume_mapper() -> BaseMyResumeMapper:
    return _build_my_resume_mapper(get_settings())


@lru_cache
def get_my_interview_service() -> MyInterviewService:
    return MyInterviewService(
        schedule_mapper=get_schedule_mapper(),
        resume_mapper=get_resume_mapper(),
        profile_mapper=get_my_resume_mapper(),
    )


@lru_cache
def get_enterprise_calendar_mapper() -> BaseEnterpriseCalendarMapper:
    settings = get_settings()
    if settings.storage_backend in {"postgres", "rustfs", "minio"}:
        return PostgresEnterpriseCalendarMapper(settings=settings)
    return MemoryEnterpriseCalendarMapper()


@lru_cache
def get_enterprise_calendar_service() -> EnterpriseCalendarService:
    return EnterpriseCalendarService(get_enterprise_calendar_mapper())


@lru_cache
def get_personal_event_mapper() -> BasePersonalEventMapper:
    settings = get_settings()
    if settings.storage_backend in {"postgres", "rustfs", "minio"}:
        return PostgresPersonalEventMapper(settings=settings)
    return MemoryPersonalEventMapper()


@lru_cache
def get_personal_idea_mapper():
    from app.mapper.memory_personal_idea_mapper import MemoryPersonalIdeaMapper
    from app.mapper.postgres_personal_idea_mapper import PostgresPersonalIdeaMapper
    settings = get_settings()
    return (PostgresPersonalIdeaMapper(settings=settings)
            if settings.storage_backend in {"postgres", "rustfs", "minio"} else MemoryPersonalIdeaMapper())


def get_personal_idea_service(request: Request, mapper=Depends(get_personal_idea_mapper)):
    from app.service.personal_idea_service import PersonalIdeaService
    owner = request.state.user.id if request.app.state.settings.app_mode == "public_personal" else "local"
    return PersonalIdeaService(mapper, owner)


def get_personal_schedule_service(
    request: Request,
    mapper: BasePersonalEventMapper = Depends(get_personal_event_mapper),
    profile_mapper: BaseMyResumeMapper = Depends(get_my_resume_mapper),
) -> PersonalScheduleService:
    if getattr(request.state, "is_guest", False):
        from app.service.guest_calendar_service import build_guest_schedule
        return build_guest_schedule()
    owner_id = request.state.user.id if request.app.state.settings.app_mode == "public_personal" else "local"
    return PersonalScheduleService(mapper=mapper, profile_mapper=profile_mapper, owner_id=owner_id)


@lru_cache
def get_personal_todo_mapper() -> BasePersonalTodoMapper:
    settings = get_settings()
    if settings.storage_backend in {"postgres", "rustfs", "minio"}:
        return PostgresPersonalTodoMapper(settings=settings)
    return MemoryPersonalTodoMapper()


def get_personal_todo_service(
    request: Request,
    mapper: BasePersonalTodoMapper = Depends(get_personal_todo_mapper),
) -> PersonalTodoService:
    owner_id = request.state.user.id if request.app.state.settings.app_mode == "public_personal" else "local"
    return PersonalTodoService(mapper, owner_id)


@lru_cache
def get_interview_experience_mapper() -> BaseInterviewExperienceMapper:
    settings = get_settings()
    if settings.storage_backend in {"postgres", "rustfs", "minio"}:
        return PostgresInterviewExperienceMapper(settings=settings)
    return MemoryInterviewExperienceMapper()


def get_interview_experience_service(
    request: Request,
    mapper: BaseInterviewExperienceMapper = Depends(get_interview_experience_mapper),
    schedule_service: PersonalScheduleService = Depends(get_personal_schedule_service),
) -> InterviewExperienceService:
    owner_id = "__guest__" if getattr(request.state, "is_guest", False) else (
        request.state.user.id if request.app.state.settings.app_mode == "public_personal" else "local")
    return InterviewExperienceService(mapper, schedule_service, owner_id)


def get_personal_resume_state_service(
    request: Request,
    profiles: BaseMyResumeMapper = Depends(get_my_resume_mapper),
    resumes: BaseResumeMapper = Depends(get_resume_mapper),
) -> PersonalResumeStateService:
    owner_id = request.state.user.id if request.app.state.settings.app_mode == "public_personal" else "local"
    return PersonalResumeStateService(profiles, resumes, owner_id)


@lru_cache
def get_company_profile_mapper() -> BaseCompanyProfileMapper:
    settings = get_settings()
    if settings.storage_backend in {"postgres", "rustfs", "minio"}:
        return PostgresCompanyProfileMapper(settings=settings)
    return MemoryCompanyProfileMapper()


@lru_cache
def get_company_normalization_service() -> CompanyNormalizationService:
    from app.service.company_profile import CompanyNormalizationService
    return CompanyNormalizationService(get_company_profile_mapper())


@lru_cache
def get_company_profile_analysis_reader() -> B1ExperienceAnalysisReader:
    """Read persisted B1 analysis when present; B1's analyzer fills gaps offline."""
    from app.mapper.experience_analysis_reader import B1ExperienceAnalysisReader
    settings = get_settings()
    if settings.storage_backend in {"postgres", "rustfs", "minio"}:
        from app.mapper.postgres_interview_analysis_mapper import PostgresInterviewAnalysisMapper
        analysis_mapper = PostgresInterviewAnalysisMapper(settings=settings)
    else:
        from app.mapper.memory_interview_analysis_mapper import MemoryInterviewAnalysisMapper
        analysis_mapper = MemoryInterviewAnalysisMapper()
    return B1ExperienceAnalysisReader(analysis_mapper)


@lru_cache
def get_company_profile_service() -> CompanyProfileService:
    from app.service.company_profile import CompanyProfileConfig, CompanyProfileService
    return CompanyProfileService(
        experience_mapper=get_interview_experience_mapper(),
        profile_mapper=get_company_profile_mapper(),
        normalization=get_company_normalization_service(),
        analysis_reader=get_company_profile_analysis_reader(),
        config=CompanyProfileConfig.from_settings(get_settings()),
    )


@lru_cache
def get_interview_session_mapper() -> BaseInterviewSessionMapper:
    from app.mapper.memory_interview_session_mapper import MemoryInterviewSessionMapper
    from app.mapper.postgres_interview_session_mapper import PostgresInterviewSessionMapper
    settings = get_settings()
    if settings.storage_backend in {"postgres", "rustfs", "minio"}:
        return PostgresInterviewSessionMapper(settings=settings)
    return MemoryInterviewSessionMapper()


@lru_cache
def get_bagu_card_mapper() -> BaseBaguCardMapper:
    from app.mapper.memory_bagu_card_mapper import MemoryBaguCardMapper
    from app.mapper.postgres_bagu_card_mapper import PostgresBaguCardMapper
    settings = get_settings()
    if settings.storage_backend in {"postgres", "rustfs", "minio"}:
        return PostgresBaguCardMapper(settings=settings)
    return MemoryBaguCardMapper()


@lru_cache
def get_bagu_annotation_mapper() -> BaseBaguAnnotationMapper:
    from app.mapper.memory_bagu_annotation_mapper import MemoryBaguAnnotationMapper
    from app.mapper.postgres_bagu_annotation_mapper import PostgresBaguAnnotationMapper
    settings = get_settings()
    if settings.storage_backend in {"postgres", "rustfs", "minio"}:
        return PostgresBaguAnnotationMapper(settings=settings)
    return MemoryBaguAnnotationMapper()


def get_bagu_plaza_service(
    request: Request,
    cards: BaseBaguCardMapper = Depends(get_bagu_card_mapper),
    annotations: BaseBaguAnnotationMapper = Depends(get_bagu_annotation_mapper),
):
    from app.service.bagu_plaza_service import BaguPlazaService
    if request.app.state.settings.app_mode == "public_personal":
        user = getattr(request.state, "user", None)
        owner_id = user.id if user else "__guest__"
    else:
        owner_id = "local"
    return BaguPlazaService(cards, annotations, owner_id)


@lru_cache
def get_bagu_review_mapper() -> BaseBaguReviewMapper:
    from app.mapper.memory_bagu_review_mapper import MemoryBaguReviewMapper
    from app.mapper.postgres_bagu_review_mapper import PostgresBaguReviewMapper
    settings = get_settings()
    if settings.storage_backend in {"postgres", "rustfs", "minio"}:
        return PostgresBaguReviewMapper(settings=settings)
    return MemoryBaguReviewMapper()


def get_bagu_review_service(
    request: Request,
    reviews: BaseBaguReviewMapper = Depends(get_bagu_review_mapper),
):
    from app.service.bagu_review_service import BaguReviewService
    if request.app.state.settings.app_mode == "public_personal":
        user = getattr(request.state, "user", None)
        owner_id = user.id if user else "__guest__"
    else:
        owner_id = "local"
    return BaguReviewService(reviews, owner_id)


def get_mock_interview_service(
    session_mapper: BaseInterviewSessionMapper = Depends(get_interview_session_mapper),
    bagu_mapper: BaseBaguCardMapper = Depends(get_bagu_card_mapper),
    company_profiles: CompanyProfileService = Depends(get_company_profile_service),
    provider: AIInterviewProvider = Depends(get_ai_interview_provider),
) -> "MockInterviewService":
    from app.service.mock_interview_service import MockInterviewService
    return MockInterviewService(session_mapper, bagu_mapper, company_profiles, provider)
