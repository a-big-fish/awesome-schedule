# 模块索引与跨端契约

入口以目标分支实际源码为准。检查接口变更时从本索引定位消费者，再对照目标分支与当前发布版本。

| 逻辑归属 | 物理路径和入口 | 维护边界、关键依赖及影响 | 局部规范 |
| --- | --- | --- | --- |
| Web | [app/templates](../app/templates)、[app/static](../app/static)、[个人日程控制器](../app/controller/personal_schedule_controller.py) | Jinja2 页面、浏览器数据与交互。HTML 和浏览器 API 随 Server 部署。改日历同步和备注资源时联查原生端。 | [app](../app/AGENTS.md) |
| Server | [app/main.py](../app/main.py)、[controller](../app/controller)、[service](../app/service)、[mapper](../app/mapper)、[model](../app/model)、[core](../app/core) | FastAPI 生命周期与路由、Pydantic 请求/领域模型、PyMuPDF 简历处理。维护 Web/原生 API、认证、持久化与下载页；鉴权、持久协议、下载清单影响三端。 | [app](../app/AGENTS.md) |
| Windows | [windows/AwesomeInterview.NativeDemo](../windows/AwesomeInterview.NativeDemo)、[NativeChecks](../windows/AwesomeInterview.NativeChecks)、历史 [Desktop](../windows/AwesomeInterview.Desktop) | WPF/.NET 10 原生 UI、随身日程、账号缓存及 Velopack 更新。使用 FastAPI、共享日历契约和签名更新源；本端 UI 独立交付。 | [Windows](../windows/AGENTS.md) |
| Android | [android/app](../android/app)、[android/scripts](../android/scripts)、[app/acceptance](../app/acceptance/README.md) | Android 原生日历、语音、桌面组件、系统提醒和 APK 更新。依赖 Gradle、SDK 36、sherpa-onnx、FastAPI 及 R2 清单；本端 UI 独立交付。 | [Android](../android/AGENTS.md)，改 Server 时加读 [app](../app/AGENTS.md) |
| iOS（筹备） | [ios](../ios/README.md) | 目录与 PRD 校准入口。移动接口和同步契约供核对，尚未接入运行时。 | [iOS](../ios/AGENTS.md) |
| Shared · 邀请、时间与自然语言 | [invitation_parser.py](../app/shared/invitation_parser.py)、[time_utils.py](../interviewschedule/utils/time_utils.py)、[event_text_parser](../app/service/event_text_parser)、[schedule_nlp](../app/service/schedule_nlp/README.md) | 邀请提取用于企业会议解析与个人日程；公共时间帮助模块通过直接或兼容导入供后端使用。文本解析提供规则与可选 GLM 增强，经 Web/原生 API 让客户端消费。原生端各自有本地行为，保持协议和结果兼容。 | [app](../app/AGENTS.md)、[时间工具](../interviewschedule/AGENTS.md) |
| Shared · 语音 | [speech-node](../speech-node)、[SenseVoice 适配器](../app/service/sensevoice_speech_service.py)、[百度 ASR](../app/service/baidu_speech_service.py) | Node/SenseVoice 与 FastAPI 的音频协议；客户端默认经 Server 调用，Android 另有百度/个人 Key 及端侧 Zipformer 路径。修改编码、回退或超时需联验客户端。 | [sidecar](../speech-node/AGENTS.md)、[app](../app/AGENTS.md)、[Android](../android/AGENTS.md) |
| Shared · 八股广场 | [Web 广场控制器](../app/controller/bagu_plaza_controller.py)、[移动 JSON API](../app/controller/mobile_api_controller.py)、[广场服务](../app/service/bagu_plaza_service.py)、[复习调度](../app/service/bagu_review_service.py) | 卡片内容全局共享，标注与艾宾浩斯复习状态按账号隔离。Web 用 `/my-schedule/bagu/*` HTML，Android 用 `/api/mobile/v1/bagu/*` JSON；改卡片字段、`schema_version` 或调度规则需联验 Android 卡片。 | [app](../app/AGENTS.md) |
| Infrastructure | [scripts](../scripts)、[windows/scripts](../windows/scripts)、[pyproject.toml](../pyproject.toml)、[uv.lock](../uv.lock)、[.github](../.github) | 项目依赖、数据迁移、初始化、独立打包与 R2/GitHub 分发；当前 `.github/` 为 issue 模板。版本、签名、元数据和上传目标牵涉多个发布渠道。 | [脚本](../scripts/AGENTS.md) 及平台手册 |
| Testing | [tests](../tests)、[Android 本地测试](../android/tests)、[Windows NativeChecks](../windows/AwesomeInterview.NativeChecks)、[test](../test) | pytest、Node 测试、跨端合成 fixture 与原生验收；旧 `test/` 为 PyMuPDF 探索，生产流程从应用入口运行。 | [tests](../tests/AGENTS.md) 及平台规范 |
| Governance | [AGENTS.md](../AGENTS.md)、[governance](orchestration.md)、[logs](../logs)；本地 `docs/` | 指令、架构决策、验收及恢复记录；全局治理通过独立提交同步。 | [根治理](../AGENTS.md) |

`mockups/` 存放原型，`assets/`、`icon/` 承载仓库展示和应用资源。Git 文件清单决定实际检出范围。

## 边界与兼容性

| 面向的消费者 | API、认证和本地状态 |
| --- | --- |
| Web | 使用 `/my-schedule/*`，其中 `calendar-data` / `calendar-sync/{id}`、`ideas-data` / `idea-sync/{id}` 承载专用同步。浏览器凭同源会话访问，日历和待安排存 IndexedDB，通过待同步队列、幂等回执与重试恢复。查 [浏览器日历数据模块](../app/static/js/personal_calendar_data.js)。 |
| Windows | [NativeApi](../windows/AwesomeInterview.NativeDemo/Services/NativeApi.cs) 用 CookieContainer 与 `/auth/login` 建立会话，以 CSRF 接口数据执行写入，消费 `/api/mobile/v1` 的快照、会话、事件、面经等资源并复用部分 `/my-schedule` 路由。[AccountCache](../windows/AwesomeInterview.NativeDemo/Services/AccountCache.cs) 用 DPAPI 保护本机账号状态，使用 [SyncQueue](../windows/AwesomeInterview.NativeDemo/Services/SyncQueue.cs) 记录待同步操作。 |
| Android | [MainActivity](../android/app/src/main/java/xyz/hunaochufang/awesomeinterview/MainActivity.java) 使用 CookieManager 和 `/auth/form-config` 等认证路由，消费 `/api/mobile/v1/{session,snapshot,calendar,events,ideas,todos,plaza,experiences}`，复用 `/my-schedule` 的部分资源与同步操作；音频转写、草稿生成是分开的接口。[OfflineStore](../android/app/src/main/java/xyz/hunaochufang/awesomeinterview/OfflineStore.java) 保存加密账号数据和队列，[SyncJobService](../android/app/src/main/java/xyz/hunaochufang/awesomeinterview/SyncJobService.java) 提供后台同步。 |

- Server 的 `public_personal` 模式通过 [auth_controller.py](../app/controller/auth_controller.py)、[auth_guard.py](../app/core/auth_guard.py) 与认证 Service 发放和校验 `schedule_session`，写入核对 CSRF。账号范围取服务端验证的身份。企业本地流程、个人流程的路由与持久模型不同；会话 Cookie、CSRF 和账号切换属于跨端契约。
- [移动 API](../app/controller/mobile_api_controller.py) 和 [DTO/VO](../app/controller/schema) 维护 JSON 字段、`schema_version`、操作 ID、回执和错误语义。 [calendar_sync_service.py](../app/service/calendar_sync_service.py) 及各资源 Mapper 处理同步持久化。改变字段、错误/重试语义、缓存隔离、时间或周期规则时，覆盖旧版客户端和已落盘数据，并用同一 [日历投影样例](../tests/fixtures/calendar_projection_v1.json) 验证端间结果。
- [配置](../app/core/config.py) 使用 `.env` 选择存储和 AI Provider。Memory 模式的元数据随进程重启丢失；持久化可用 PostgreSQL，RustFS/MinIO 配合 PostgreSQL 保存简历等文件。业务层通过 Mapper/文件存储进行访问，运行资料不进入 Git。
- 个人和企业用 [邀请抽取](../app/shared/invitation_parser.py) 共享事实提取，再按各自模型存储。文本日程从 [解析入口](../app/service/event_text_parser/__init__.py) 选择规则或配置的 GLM 能力，共享 `schedule_nlp` 契约。端侧实现按各自工程更新，改服务端规则需核对客户端预览、保存、时区和重复规则。
- [语音接口](../app/controller/mobile_api_controller.py) 从音频得到文本，默认适配 [Node 入口](../speech-node/server.js) 或按配置回退，Android 自带端侧识别。更改语音编码、字节上限、超时或 Provider 模式时同时验证服务端集成与移动端实际流程。
- 原生下载页由 [Windows 控制器](../app/controller/windows_download_controller.py) 和 [客户端下载控制器](../app/controller/client_download_controller.py) 及对应 Release Service 读取清单。更新域名、清单格式、签名和校验值变更须兼顾旧版安装。

## 独立交付依赖

| 平台 | 构建、运行与分发条件 |
| --- | --- |
| Web / Server | Python 3.10+、uv 锁定依赖、FastAPI/Jinja2。公开部署需持久化存储、HTTPS 和现有部署运行环境；按需配置 ASR/AI、SMTP。核对入口和原生 API。 |
| Windows | Windows x64、.NET 10 SDK、Velopack、可用的签名材料、发布暂存目录。按 [Windows 手册](../windows/WINDOWS-RELEASE.md) 使用 R2、站点兜底和 GitHub Release。 |
| Android | JDK 17 或 21、SDK/Build Tools 36、Gradle Wrapper 和 ASR 资源；真机或模拟器验收。正式 ARM64 APK 保持包名和签名证书，更新清单与制品发布到 R2。 [Android 手册](../android/README.md#应用内更新) |
| iOS（筹备） | 原生构建与设备验收需 macOS、Xcode 和对应运行环境。工程配置与分发流程待确认。 |
| 语音 sidecar | Node 18+、兼容的 sherpa-onnx 原生依赖、校验过的 SenseVoice 模型。与 FastAPI 在同一运行环境联通，可单独重启或更新。 [sidecar 手册](../speech-node/README.md) |
