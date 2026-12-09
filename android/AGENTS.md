# Android 开发规范

先读 [根治理](../AGENTS.md)。Java/Kotlin Android 工程入口为 `app/`，服务端契约见 [模块索引](../governance/architecture.md) 与 [FastAPI 规范](../app/AGENTS.md)。Android 维护者负责本端文档、[验收记录](../app/acceptance/README.md) 和 [Android 日志](../logs/android.md)。

- 开发依赖、ASR 准备、ABI、服务地址和 Gradle 参数见 [本地构建](README.md#本地构建)。按任务运行 `assembleDebug`、`lintDebug`，同步或日历逻辑改动一并验证 [服务端和跨端契约](../tests/AGENTS.md)。
- 重点检查登录态过期、不同账号间缓存隔离、离线写入和恢复联网上传；按需求覆盖会话、日历、语音转写和文本解析。保留工作队列重试语义，变更服务端契约先与主 Agent 协调。
- 每轮 Android 开发结束后必须运行 APK，在真实设备或模拟器复验主流程。北京时间 `app/acceptance/YYYY-MM-DD/` 保留真实截图、`manifest.json` 和说明，标注设备、APK 版本及测试步骤；明确标注合成数据。界面夹具与登录、真实同步、文件选择、系统提醒等场景分别核验。
- 发布使用 [Android 应用内更新手册](README.md#应用内更新)。每个已验收的具体改动完成后即构建、安装并发布，不再累计多个改动；同一次改动中的重复构建不重复发版。版本号、Tag 与安装包保留按 [根治理](../AGENTS.md#迭代发布与产物保留) 执行。以日志和上次实际发布 SHA 核算。
