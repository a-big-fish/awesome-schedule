"""Anonymous performance nodes and request-scoped database timings."""

from contextlib import contextmanager
from contextvars import ContextVar
from dataclasses import dataclass, field
from functools import wraps
import re
from threading import Lock
from time import perf_counter
from typing import Any

import psycopg

NODE_LABELS = {
    "calendar": "日程表", "schedule_new": "添加日程", "event": "日程详情", "event_write": "日程保存/完成",
    "event_parse": "邀请解析", "plaza": "面经广场", "plaza_detail": "广场文章",
    "experiences": "我的面经",
    "editor": "面经编辑页", "draft": "面经草稿保存", "experience_write": "面经修改",
    "parse": "面经文本/文件解析", "pdf": "PDF 导出", "markdown": "Markdown 导出",
    "export": "导出预览", "interviews": "我的面试", "interview_detail": "面试详情",
    "profile": "个人设置",
    "login": "登录", "register": "注册", "logout": "退出登录", "mobile": "客户端同步/API",
    "resume_state": "当前简历状态", "resume_file": "简历文件",
    "resume_upload": "简历上传/解析",
    "reference_titles": "参考资料标题状态",
    "ideas": "待安排事项",
    "home": "首页",
    "account": "账号验证/找回",
    "speech": "手机语音识别", "event_interpret": "自然语言日程解析", "voice_interpret": "语音转写生成日程",
    "note_image": "日程备注图片", "plaza_search": "面经广场搜索",
    "resume_assistant": "简历助手", "resume_models": "简历模型配置",
    "resume_reviews": "简历分析记录",
    "windows_download": "Windows 下载", "windows_update": "Windows 更新",
    "mobile_session": "客户端会话校验", "mobile_snapshot": "客户端工作区快照",
    "mobile_stream": "客户端实时同步流",
    "windows_startup": "Windows 启动", "windows_sync": "Windows 工作区同步",
    "windows_outbox": "Windows 离线队列", "windows_cache": "Windows 本地缓存",
    "windows_portable": "Windows 随身日程", "windows_telemetry": "Windows 监控上报",
    "windows_toast": "Windows 通知",
    "bagu": "八股广场", "bagu_detail": "八股卡片详情", "bagu_annotation": "八股收藏/笔记",
    "bagu_review": "八股复习", "bagu_favorite": "八股收藏同步",
    "mobile_version": "客户端同步版本检查", "todo_sync": "客户端待办同步",
    "download": "客户端下载页", "android_download": "Android 下载",
}
NATIVE_ONLY_NODES = {
    "windows_startup", "windows_sync", "windows_outbox", "windows_cache",
    "windows_portable", "windows_telemetry", "windows_toast", "mobile_stream",
}
METRIC_LABELS = {
    "request": "请求", "auth": "会话鉴权",
    "db_pool_wait": "数据库连接池借用等待",
    "db_query": "数据库执行/提交", "db_release": "数据库连接归还",
    "ttfb": "首字节 TTFB", "load": "页面加载",
    "lcp": "最大内容绘制 LCP", "longtask": "主线程长任务", "cache_render": "缓存页面呈现",
    "parse_text": "文本规则解析", "parse_markdown": "Markdown 结构解析",
    "resume_storage": "简历文件存储读取",
    "resume_storage_write": "简历文件存储写入",
    "upload_receive": "上传文件接收",
    "pdf_open": "PDF 打开",
    "pdf_text": "PDF 文本提取",
    "pdf_images": "PDF 图片提取",
    "photo_select": "简历照筛选",
    "metadata_save": "简历元数据保存",
    "experience_summaries": "面经列表摘要查询",
    "interview_options": "关联面试选项查询",
    "speech_audio_read": "接收语音录音", "speech_token": "百度语音授权请求",
    "speech_asr": "百度 ASR 音频转文字", "speech_result": "松手到识别文字显示",
    "speech_local_total": "SenseVoice 本地调用总耗时", "speech_local_prepare": "SenseVoice 音频准备",
    "speech_local_decode": "SenseVoice 模型推理", "speech_cloud_total": "百度云端调用总耗时",
    "speech_fallback_total": "本地失败后回退百度（两段合计）",
    "asr_audio_capture": "手机录音",
    "asr_baidu_http": "手机客户端百度转写请求",
    "asr_baidu_upload": "连接应用服务器并上传录音",
    "asr_baidu_response": "等待并读取转写响应",
    "asr_glm_direct": "手机客户端直连智谱语音转写",
    "asr_glm_upload": "连接智谱并上传录音",
    "asr_glm_response": "等待并读取智谱转写响应",
    "asr_zipformer_fallback": "回退至端侧 Zipformer",
    "asr_model_init": "端侧 Zipformer 模型初始化",
    "asr_stream_decode": "端侧流式解码累计耗时",
    "asr_final_decode": "端侧尾帧解码与取结果",
    "event_personal_glm": "手机直连个人 GLM",
    "event_server_http": "手机请求日程解析",
    "event_personal_merge": "合并个人 GLM 结果",
    "event_rules": "日程规则解析", "event_llm": "LLM 文本转日程草稿",
    "event_glm_slot": "共享 GLM 并发槽检查",
    "event_llm_fallback": "LLM 失败后回退到规则", "draft_result": "提交文字到草稿显示",
    "note_image_validate": "备注图片校验", "note_image_storage": "备注图片存储读写",
    "resume_context": "简历助手准备 PDF 上下文", "resume_review_first": "简历优化首条建议",
    "resume_review_total": "简历优化单模型整体耗时", "resume_practice_total": "简历练习完整回复",
    "startup_render": "首次窗口呈现", "login_flow": "登录完成并建立会话",
    "response_decode": "读取并解析 API 响应", "image_decode": "备注图片解码",
    "image_render": "备注图片读取到呈现", "dialog_render": "日程窗口呈现",
    "portable_open": "随身日程首次呈现", "portable_render": "随身日程内容渲染",
    "contrast_sample": "随身日程背景采样",
    "local_read": "读取本机数据", "local_write": "本机数据写盘",
    "sync_background": "后台同步与本地投影", "sync_manual": "手动同步与本地投影",
    "sync_calendar": "日历同步与本地投影", "sync_outbox": "提交离线队列与应用回执",
    "update_check": "检查更新", "update_download": "下载与校验更新",
    "update_prepare": "更新前保存本机数据", "update_apply": "交接更新安装",
    "telemetry_overflow": "监控样本丢弃", "telemetry_send": "监控上报",
    "pdf_extract": "PDF 文本提取", "pdf_render": "PDF 排版生成", "markdown_render": "Markdown 导出生成",
    "show": "通知显示",
}
DRAFT_CORRECTION = "draft_correction"
DRAFT_CORRECTION_FIELDS = {"start_at": 1, "end_at": 2, "event_type": 4}
CLIENT_METRICS = {"request", "ttfb", "load", "lcp", "longtask", "cache_render",
                  "speech_result", "draft_result", DRAFT_CORRECTION,
                  "asr_audio_capture", "asr_baidu_http", "asr_baidu_upload", "asr_baidu_response",
                  "asr_glm_direct", "asr_glm_upload", "asr_glm_response",
                  "asr_zipformer_fallback", "asr_model_init", "asr_stream_decode",
                  "asr_final_decode", "event_personal_glm",
                  "event_server_http", "event_personal_merge"}

WINDOWS_CLIENT_METRICS = {
    "startup_render", "dialog_render", "response_decode", "login_flow",
    "sync_manual", "sync_background", "sync_calendar", "sync_outbox",
    "local_read", "local_write", "image_decode", "image_render",
    "portable_open", "portable_render", "contrast_sample",
    "update_check", "update_download", "update_prepare", "update_apply",
    "telemetry_overflow", "telemetry_send", "show",
}
CLIENT_METRICS |= WINDOWS_CLIENT_METRICS

CHANNEL_LABELS = {"web": "Web 网页", "windows": "Windows 应用", "android": "Android App", "unknown": "历史未分类"}
TRACE_ID_PATTERN = r"^[0-9a-f]{32}$"
_TRACE_ID = re.compile(TRACE_ID_PATTERN)


def request_trace_id(request, channel: str) -> str | None:
    trace = request.headers.get("x-awesome-trace-id", "")
    return trace if channel in {"android", "windows"} and _TRACE_ID.fullmatch(trace) else None


def channel_for_request(request) -> str:
    """Classify explicit product markers without retaining user-agent or identity."""
    marker = request.headers.get("x-awesome-client", "").lower()
    if marker in {"web", "windows", "android"}:
        return marker
    agent = request.headers.get("user-agent", "")
    if "AwesomeInterview/Android" in agent:
        return "android"
    if "AwesomeInterview/Windows" in agent:
        return "windows"
    return "web"


def node_for_path(path: str, method: str = "GET", *, search: bool = False, voice: bool = False) -> str | None:
    """Map paths to fixed names; never retain IDs, query strings, or titles."""
    path = path.split("?", 1)[0].rstrip("/") or "/"
    if path == "/":
        return "home"
    if path == "/auth/login":
        return "login"
    if path == "/auth/register":
        return "register"
    if path == "/auth/logout":
        return "logout"
    if path in {"/auth/form-config", "/auth/forgot-password", "/auth/reset-password", "/auth/verify",
                "/auth/resend-verification"}:
        return "account"
    if path == "/download":
        return "download"
    if path == "/download/android":
        return "android_download"
    if path.startswith("/download/windows/updates/"):
        return "windows_update"
    if path in {"/download/windows", "/download/windows/installer", "/download/windows/local"}:
        return "windows_download"
    if path.startswith("/api/mobile/v1/"):
        tail = path[len("/api/mobile/v1"):]
        if tail == "/sync/events":
            return "mobile_stream"
        if tail == "/sync/version":
            return "mobile_version"
        if tail == "/session":
            return "mobile_session"
        if tail == "/snapshot":
            return "mobile_snapshot"
        if tail == "/bagu/plaza":
            return "bagu"
        if tail.startswith("/bagu/plaza/"):
            return "bagu_detail"
        if tail == "/bagu/favorites/sync":
            return "bagu_favorite"
        if tail.startswith("/bagu/") and tail.endswith("/annotation"):
            return "bagu_annotation"
        if tail.startswith("/bagu/") and tail.endswith("/review"):
            return "bagu_review"
        if tail.startswith("/todo-sync/"):
            return "todo_sync"
        if tail == "/workspace/interviews":
            return "interviews"
        if tail == "/workspace/resume":
            return "resume_state" if method == "GET" else "resume_upload"
        if tail == "/workspace/resume/document":
            return "resume_file"
        if tail.startswith("/workspace/experiences/"):
            return "pdf" if tail.endswith("/document") else "draft" if tail.endswith("/draft") else "experience_write"
        if tail == "/profile":
            return "profile"
        if tail == "/calendar" or tail.startswith("/todos"):
            return "calendar"
        if tail.startswith("/ideas"):
            return "ideas"
        if tail == "/experiences":
            return "experiences" if method == "GET" else "experience_write"
        if tail.startswith("/experiences/"):
            return "editor" if method == "GET" else "experience_write"
        if tail == "/resume":
            return "resume_upload"
        if tail.startswith("/resumes"):
            return "resume_file"
        if tail == "/speech/transcribe":
            return "speech"
        if tail == "/events/interpret":
            return "voice_interpret" if voice else "event_interpret"
        if tail == "/plaza":
            return "plaza_search" if search else "plaza"
        if tail.startswith("/plaza/"):
            return "plaza_detail"
        if tail == "/events/parse":
            return "event_parse"
        if tail.startswith("/events"):
            return "event_write" if method != "GET" else "calendar"
        return "mobile"
    if path.startswith("/resumes/") and ("/images/" in path or path.endswith(("/pdf", "/download"))):
        return "resume_file"
    if not path.startswith("/my-schedule"):
        return None
    tail = path[len("/my-schedule"):]
    if tail in {"/ideas", "/ideas-data"} or tail.startswith(("/ideas/", "/idea-sync/")):
        return "ideas"
    if tail == "/note-images" or tail.startswith("/note-images/"):
        return "note_image"
    if tail == "/resume/assistant":
        return "resume_assistant"
    if tail == "/resume/assistant/models" or tail.startswith("/resume/assistant/models/"):
        return "resume_models"
    if tail == "/resume/assistant/reviews" or tail.startswith("/resume/assistant/reviews/"):
        return "resume_reviews"
    if tail == "/resume/assistant/mock/sessions" or tail.startswith("/resume/assistant/mock/"):
        return "resume_assistant"
    if tail == "/resume/review":
        return "resume_assistant"
    if tail == "/resume/current":
        return "resume_state"
    if tail == "/bagu/plaza":
        return "bagu"
    if tail.startswith("/bagu/plaza/"):
        return "bagu_detail"
    if tail.startswith("/bagu/") and tail.endswith("/annotation"):
        return "bagu_annotation"
    if tail.startswith(("/admin", "/telemetry")):
        return None
    if tail == "":
        return "calendar"
    if tail == "/new":
        return "schedule_new"
    if tail == "/parse":
        return "event_parse"
    if tail.startswith("/calendar-sync/"):
        return "event_write"
    if tail == "/calendar-data":
        return "calendar"
    if tail.startswith("/events"):
        if tail.endswith("/reference-titles"):
            return "reference_titles"
        return "event" if method == "GET" else "event_write"
    if tail == "/reference-title":
        return "reference_titles"
    if tail == "/resume":
        return "resume_upload"
    if tail == "/interviews":
        return "interviews"
    if tail.startswith("/interviews/"):
        return "interview_detail"
    if tail.startswith("/profile"):
        return "profile"
    if tail == "/experiences/plaza":
        return "plaza_search" if search else "plaza"
    if tail.startswith("/experiences/plaza/"):
        return "plaza_detail"
    if tail == "/experiences":
        return "experiences"
    if tail.startswith("/experiences/"):
        suffix = tail.rsplit("/", 1)[-1]
        return {"export.pdf": "pdf", "export.md": "markdown", "export": "export",
                "draft": "draft", "parse": "parse", "parse-file": "parse"}.get(
                    suffix, "editor" if method == "GET" else "experience_write")
    return None


@dataclass
class RequestTimings:
    values: dict[str, float] = field(default_factory=dict)
    lock: Lock = field(default_factory=Lock)
    statuses: dict[str, int] = field(default_factory=dict)

    def add(self, name: str, duration: float, *, status: int | None = None) -> None:
        with self.lock:
            self.values[name] = self.values.get(name, 0) + duration
            if status is not None:
                self.statuses[name] = status

    def set_status(self, name: str, status: int) -> None:
        with self.lock:
            self.statuses[name] = status


request_timings: ContextVar[RequestTimings | None] = ContextVar("performance_timings", default=None)


@contextmanager
def measure_phase(name: str):
    timings = request_timings.get()
    if timings is None:
        yield
        return
    started = perf_counter()
    try:
        yield
    finally:
        timings.add(name, (perf_counter() - started) * 1000)


def timed_phase(name: str):
    """Time an existing synchronous operation without retaining its arguments."""
    def decorate(function):
        @wraps(function)
        def measured(*args, **kwargs):
            with measure_phase(name):
                return function(*args, **kwargs)
        return measured
    return decorate


class _TimedDatabase:
    """Delegate psycopg's interface while measuring blocking I/O, without SQL logging."""

    def __init__(self, target: Any):
        self._target = target

    def __getattr__(self, name):
        return getattr(self._target, name)

    def __enter__(self):
        self._target.__enter__()
        return self

    def __exit__(self, *args):
        with measure_phase("db_query"):
            return self._target.__exit__(*args)

    def execute(self, *args, **kwargs):
        with measure_phase("db_query"):
            result = self._target.execute(*args, **kwargs)
        return self if result is self._target else result

    def executemany(self, *args, **kwargs):
        with measure_phase("db_query"):
            return self._target.executemany(*args, **kwargs)

    def cursor(self, *args, **kwargs):
        return _TimedDatabase(self._target.cursor(*args, **kwargs))

    def commit(self):
        with measure_phase("db_query"):
            return self._target.commit()

    def rollback(self):
        with measure_phase("db_query"):
            return self._target.rollback()


def timed_postgres_connect(*args, **kwargs):
    from app.core.postgres_pool import connection
    return connection(*args, **kwargs)
