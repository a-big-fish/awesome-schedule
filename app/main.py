from pathlib import Path

import argparse
import asyncio
import logging
import os
import sys
from contextlib import asynccontextmanager
from time import perf_counter
from uuid import uuid4
from psycopg import OperationalError
from psycopg.errors import ConnectionTimeout, LockNotAvailable, QueryCanceled
from psycopg_pool import PoolTimeout

from fastapi import Depends, FastAPI, Request
from fastapi.concurrency import run_in_threadpool
from fastapi.responses import FileResponse, JSONResponse, RedirectResponse, Response
from fastapi.staticfiles import StaticFiles
from starlette.requests import ClientDisconnect

from app.controller import (
    admin_dashboard_controller,
    performance_controller,
    account_profile_controller,
    ai_interview_controller,
    auth_controller,
    bagu_plaza_controller,
    client_download_controller,
    page_controller,
    personal_resume_controller,
    interview_experience_controller,
    mobile_api_controller,
    resume_controller,
    schedule_controller,
    personal_schedule_controller,
    public_page_controller,
    windows_download_controller,
)
from app.core.auth_guard import AuthRequired, InvalidCsrf, browser_session_key, require_current_user
from app.core.config import Settings, get_settings
from app.core.compression import NegotiatingGZipMiddleware
from app.core.database_health import DatabaseHealthMonitor
from app.core.dependencies import (
    get_bagu_review_mapper,
    get_interview_experience_mapper,
    get_my_resume_mapper,
    get_personal_event_mapper,
    get_personal_idea_mapper,
)
from app.core.performance import RequestTimings, node_for_path, request_timings, channel_for_request, request_trace_id
from app.core.postgres_pool import SharedScope, close_pools, set_database_health, shared_connection
from app.core.logging_setup import ApplicationLogs
from app.mapper.postgres_auth_mapper import PostgresAuthMapper
from app.service.android_release_service import AndroidReleaseFeed
from app.service.auth_service import AuthService
from app.service.baidu_speech_service import BaiduSpeechService
from app.service.calendar_change_service import CalendarChangeService
from app.service.sensevoice_speech_service import SenseVoiceSpeechService, SpeechRecognitionService
from app.service.performance_service import PerformanceService
from app.service.reference_title_service import ReferenceTitleService

BASE_DIR = Path(__file__).resolve().parent
logger = logging.getLogger(__name__)
PERSISTENT_STORAGE = {"postgres", "rustfs", "minio"}
# Keep long-lived streams (calendar SSE) from delaying a deploy/reload for minutes.
GRACEFUL_SHUTDOWN_SECONDS = 15


def _warm_metadata_schema(auth_mapper=None) -> None:
    """Create missing metadata tables before the first visitor, not inside their request."""
    for factory in (get_personal_event_mapper, get_personal_idea_mapper,
                    get_my_resume_mapper, get_interview_experience_mapper,
                    get_bagu_review_mapper):
        factory()
    if auth_mapper is not None and hasattr(auth_mapper, "prepare_schema"):
        auth_mapper.prepare_schema()


async def _warm_metadata_in_background(auth_mapper=None, on_done=None) -> None:
    try:
        await run_in_threadpool(_warm_metadata_schema, auth_mapper)
    except Exception as exc:  # Optional warm-up; real requests can retry.
        logger.warning("Metadata schema warm-up failed: %s", type(exc).__name__)
    finally:
        if on_done is not None:
            on_done()


def create_app(settings: Settings | None = None, auth_service: AuthService | None = None) -> FastAPI:
    deployment = settings is None
    settings = settings or get_settings()
    public = settings.app_mode == "public_personal"
    if public:
        if settings.storage_backend == "memory":
            raise RuntimeError("公开模式必须使用持久化存储")
        if not settings.public_base_url.startswith("https://"):
            raise RuntimeError("公开模式必须配置 HTTPS PUBLIC_BASE_URL")
        if (settings.registration_mode != "closed" and settings.email_verification_required
                and (not settings.smtp_host or not settings.smtp_from)):
            raise RuntimeError("开放注册前必须配置 SMTP_HOST 和 SMTP_FROM")
        if settings.registration_mode == "invite" and not settings.registration_invite_code:
            raise RuntimeError("邀请码注册必须配置 REGISTRATION_INVITE_CODE")
    performance = PerformanceService(Path(settings.performance_db_path),
                                     enabled=public and settings.performance_enabled)
    reference_titles = ReferenceTitleService()
    baidu_speech = BaiduSpeechService(settings)
    sensevoice_speech = SenseVoiceSpeechService(settings)
    speech = SpeechRecognitionService(settings, baidu_speech, sensevoice_speech)
    application_logs = ApplicationLogs(settings.log_dir, settings.log_max_bytes, settings.log_backup_count)
    calendar_changes = (CalendarChangeService(settings)
                        if deployment and public and settings.calendar_sync_notifications else None)

    @asynccontextmanager
    async def lifespan(_application):
        application_logs.start()
        application.state.startup_ready = True
        database_health = None
        if deployment and settings.storage_backend in PERSISTENT_STORAGE:
            database_health = DatabaseHealthMonitor(settings.postgres_dsn, on_recover=close_pools)
            set_database_health(database_health)
            database_health.start()
            if not await run_in_threadpool(database_health.wait_ready, 2.5):
                logger.warning("Database health probe not ready; requests will fail fast")
        auth_service = getattr(_application.state, "auth_service", None)
        auth_mapper = getattr(auth_service, "mapper", None)
        warmup = None
        if deployment and settings.storage_backend in PERSISTENT_STORAGE:
            application.state.startup_ready = False
            warmup = asyncio.create_task(_warm_metadata_in_background(
                auth_mapper, lambda: setattr(application.state, "startup_ready", True)))
        calendar_listener = asyncio.create_task(calendar_changes.run()) if calendar_changes else None
        performance.start()
        try:
            yield
        finally:
            if calendar_listener is not None:
                calendar_changes.stop()
                await calendar_listener
            if warmup is not None:
                await warmup
            performance.stop()
            reference_titles.close()
            await baidu_speech.close()
            await sensevoice_speech.close()
            if database_health is not None:
                database_health.stop()
                set_database_health(None)
            close_pools()
            logger.info("Application resources closed, flushing logs (pid=%s)", os.getpid())
            application_logs.stop()

    application = FastAPI(
        title="Awesome Schedule" if public else "会议日程规划器",
        version="0.1.0",
        docs_url=None if public else "/docs",
        redoc_url=None if public else "/redoc",
        openapi_url=None if public else "/openapi.json",
        lifespan=lifespan,
    )
    application.state.settings = settings
    application.state.performance = performance
    application.state.calendar_changes = calendar_changes
    application.state.reference_titles = reference_titles
    application.state.android_release_feed = AndroidReleaseFeed()
    application.state.baidu_speech = baidu_speech
    application.state.speech = speech
    @application.exception_handler(OperationalError)
    async def handle_database_unavailable(request: Request, exc: OperationalError):
        logger.error("Database temporarily unavailable request_id=%s node=%s error=%s",
                       getattr(request.state, "request_id", "unknown"),
                       node_for_path(request.url.path, request.method), type(exc).__name__)
        timed_out = isinstance(exc, (ConnectionTimeout, PoolTimeout, QueryCanceled, LockNotAvailable))
        detail = ("数据库连接超时" if timed_out
                  else "数据库连接暂时不可用")
        unavailable = "timeout" if timed_out else "1"
        headers = {"Retry-After": "30", "Cache-Control": "no-store", "X-Database-Unavailable": unavailable}
        path = request.url.path
        if (request.method == "GET" and "text/html" in request.headers.get("accept", "")
                and (path == "/my-schedule" or path.startswith("/my-schedule/"))):
            request.state.database_unavailable = True
            request.state.browser_session_key = browser_session_key(request)
            return page_controller.templates.TemplateResponse(
                request, "personal_database_unavailable.html", {"database_error": detail},
                status_code=503, headers=headers,
            )
        return JSONResponse({"detail": f"{detail}，请稍后重试"}, status_code=503, headers=headers)

    @application.exception_handler(ClientDisconnect)
    async def handle_client_disconnect(request: Request, exc: ClientDisconnect):
        """A browser that aborted its upload is not a server error."""
        logger.info("Client disconnected request_id=%s method=%s path=%s",
                    getattr(request.state, "request_id", "unknown"), request.method, request.url.path)
        return Response(status_code=499)

    application.mount("/static", StaticFiles(directory=BASE_DIR / "static"), name="static")

    @application.middleware("http")
    async def cache_versioned_static(request: Request, call_next):
        """Asset URLs carry ?v=<mtime>; let browsers skip revalidation for them."""
        response = await call_next(request)
        if request.url.path.startswith("/static/"):
            if request.query_params.get("v"):
                response.headers["Cache-Control"] = "public, max-age=31536000, immutable"
            else:
                response.headers.setdefault("Cache-Control", "public, max-age=3600")
        return response
    application.include_router(client_download_controller.router)
    application.include_router(windows_download_controller.router)

    @application.get("/robots.txt", include_in_schema=False)
    def robots_txt():
        """Expose crawler rules without requiring an authenticated session."""
        return FileResponse(BASE_DIR / "static" / "robots.txt", media_type="text/plain")

    @application.get("/favicon.ico", include_in_schema=False)
    def favicon():
        """Answer the browser's implicit favicon request instead of logging a 404."""
        return FileResponse(BASE_DIR / "static" / "img" / "logo2.png", media_type="image/png")

    @application.get("/personal-reminder-sw.js", include_in_schema=False)
    def personal_reminder_service_worker():
        """Serve the reminder worker at the root so it can focus any schedule window."""
        return FileResponse(
            BASE_DIR / "static" / "js" / "personal_reminder_sw.js",
            media_type="application/javascript",
            headers={"Service-Worker-Allowed": "/", "Cache-Control": "no-cache"},
        )

    @application.middleware("http")
    async def log_http_requests(request: Request, call_next):
        request_id = uuid4().hex
        request.state.request_id = request_id
        started = perf_counter()
        status = 500
        failure = None
        try:
            response = await call_next(request)
            status = response.status_code
            response.headers["X-Request-ID"] = request_id
            return response
        except ClientDisconnect:
            status = 499
            return Response(status_code=499, headers={"X-Request-ID": request_id})
        except Exception as exc:
            failure = exc
            raise
        finally:
            route = request.scope.get("route")
            path = getattr(route, "path", "unmatched")
            logger.log(logging.ERROR if status >= 500 else logging.INFO,
                       "HTTP request_id=%s method=%s route=%s status=%s duration_ms=%.1f error=%s",
                       request_id, request.method, path, status,
                       (perf_counter() - started) * 1000,
                       type(failure).__name__ if failure else "none",
                       exc_info=(type(failure), failure, failure.__traceback__) if failure else None,
                       extra={"request_status": status})

    if public:
        application.state.auth_service = auth_service or AuthService(
            PostgresAuthMapper(settings, defer_schema=True), settings)

        @application.middleware("http")
        async def prevent_private_cache(request: Request, call_next):
            response = await call_next(request)
            if not request.url.path.startswith("/static/"):
                response.headers["Cache-Control"] = "no-store"
                response.headers["Referrer-Policy"] = "no-referrer"
            return response

        @application.exception_handler(AuthRequired)
        async def handle_auth_required(request: Request, exc: AuthRequired):
            if request.method == "GET" and request.url.path.startswith("/my-schedule"):
                return RedirectResponse(f"/auth/login?next={request.url.path}", status_code=303)
            return JSONResponse({"detail": "请先登录"}, status_code=401)

        @application.exception_handler(InvalidCsrf)
        async def handle_invalid_csrf(request: Request, exc: InvalidCsrf):
            return JSONResponse({"detail": "表单已过期，请刷新重试"}, status_code=403)

        application.include_router(public_page_controller.router)
        application.include_router(auth_controller.router)
        application.include_router(personal_schedule_controller.router,
                                   dependencies=[Depends(require_current_user)])
        application.include_router(personal_resume_controller.router,
                                   dependencies=[Depends(require_current_user)])
        application.include_router(interview_experience_controller.router,
                                   dependencies=[Depends(require_current_user)])
        application.include_router(bagu_plaza_controller.router,
                                   dependencies=[Depends(require_current_user)])
        application.include_router(account_profile_controller.router,
                                   dependencies=[Depends(require_current_user)])
        application.include_router(mobile_api_controller.router,
                                   dependencies=[Depends(require_current_user)])
        application.include_router(admin_dashboard_controller.router,
                                   dependencies=[Depends(require_current_user)])
        application.include_router(performance_controller.router,
                                   dependencies=[Depends(require_current_user)])
    else:
        application.include_router(page_controller.router)
        application.include_router(schedule_controller.router)
        application.include_router(resume_controller.router)
        application.include_router(ai_interview_controller.router)
        application.include_router(personal_schedule_controller.router)
        application.include_router(interview_experience_controller.router)
        application.include_router(bagu_plaza_controller.router)

    @application.middleware("http")
    async def reuse_one_connection_per_read(request: Request, call_next):
        """Read pages borrow one pooled connection for the whole request instead of one per query."""
        if request.method not in {"GET", "HEAD"}:
            return await call_next(request)
        scope = SharedScope()
        token = shared_connection.set(scope)
        try:
            return await call_next(request)
        finally:
            shared_connection.reset(token)
            scope.close()

    @application.middleware("http")
    async def measure_personal_requests(request: Request, call_next):
        """Outermost application middleware: keep db_release inside the measured request."""
        path = request.url.path
        search = path.rstrip("/") in {"/my-schedule/experiences/plaza", "/api/mobile/v1/plaza"} and any(
            request.query_params.get(key, "").strip() for key in ("q", "title", "company", "technology")
        )
        channel = channel_for_request(request)
        voice = channel == "android" and request.headers.get("x-awesome-capture") == "voice"
        node = node_for_path(path, request.method, search=search, voice=voice)
        if node is None:
            return await call_next(request)
        if (node not in {"download", "android_download", "windows_download", "windows_update"}
                and not getattr(application.state, "startup_ready", True)):
            return JSONResponse({"detail": "服务正在启动，请稍后重试"}, status_code=503,
                                headers={"Retry-After": "1"})
        started = perf_counter()
        trace_id = request_trace_id(request, channel)
        timings = RequestTimings()
        token = request_timings.set(timings)
        status = 500
        try:
            response = await call_next(request)
            status = response.status_code
            elapsed_ms = (perf_counter() - started) * 1000
            legacy_metric = "experience" if request.url.path.startswith("/my-schedule/experiences") else "personal"
            response.headers["Server-Timing"] = ", ".join(
                [f"app;dur={elapsed_ms:.1f}", f"{legacy_metric};dur={elapsed_ms:.1f}"] +
                [f"{name};dur={duration:.1f}" for name, duration in timings.values.items()])
            return response
        except ClientDisconnect:
            status = 499
            return Response(status_code=499)
        finally:
            elapsed_ms = (perf_counter() - started) * 1000
            # The SSE node stays separate from the general mobile API group, but its
            # setup wait and errors still count as normal request samples.
            performance.record(node, "server", "request", elapsed_ms, status, channel=channel, trace_id=trace_id)
            for name, duration in timings.values.items():
                performance.record(node, "server", name, duration, timings.statuses.get(name, status),
                                   channel=channel, trace_id=trace_id)
            request_timings.reset(token)
            if elapsed_ms >= 500:
                logger.warning("Slow request node=%s method=%s status=%s duration_ms=%.1f",
                               node, request.method, status, elapsed_ms)
    # Compress HTML/CSS/JS/JSON for browsers; Starlette skips text/event-stream (SSE).
    application.add_middleware(NegotiatingGZipMiddleware, minimum_size=1024)
    return application


app = create_app()


def main(argv: list[str] | None = None) -> None:
    import uvicorn

    parser = argparse.ArgumentParser(description="Awesome Schedule Web")
    parser.add_argument("--port", type=int, default=8291)
    parser.add_argument("--reload", action="store_true", help="开发调试时监视 app 目录的 Python 文件")
    args = parser.parse_args(argv)
    if args.reload and sys.platform == "win32":
        from app.windows_reload import supervise

        supervise(BASE_DIR, args.port)
        return

    uvicorn.run("app.main:app", host="127.0.0.1", port=args.port,
                reload=args.reload, reload_dirs=[str(BASE_DIR)] if args.reload else None,
                timeout_graceful_shutdown=GRACEFUL_SHUTDOWN_SECONDS)
