# iOS 开发日志

## 2026-12-18 · 提交 iOS 首版工程

- 主 Agent 将 2026-12-15 的 iOS 首版工程（`ios/` 源码、测试、工程配置、脚本与验收清单）提交并推送。`AwesomeScheduleCore` 在 Windows 上 54 项测试通过；App 层仍需 macOS + Xcode 构建与真机验收，未验证项见下条记录。

## 2026-12-14 · 建立开发入口

基线 `5e392a8`。建立[本端规范](../ios/AGENTS.md)、[目录和 PRD 校准清单](../ios/README.md)与[验收约定](../ios/acceptance/README.md)。当前仅准备工程目录，未选定技术栈、创建工程、构建或发布。

## 2026-12-15 · iOS 首版开发：解析器移植、核心测试、App 层、工程资源

基线 `4309882`。按 PRD §4 工程基线建立 iOS 17+ SwiftUI 客户端、本地 SwiftPM 包 `AwesomeScheduleCore` 与 XcodeGen 工程配置；本轮在 Windows 上完成，未构建、未运行测试、未提交 Git。

### 变更

- **核心包 `AwesomeScheduleCore`**（`ios/Sources/AwesomeScheduleCore/`）：解析器（`Parser/ParserModels.swift`、`Regex.swift`、`Normalization.swift`、`Lexicon.swift`、`Temporal.swift`、`Places.swift`、`PlacesScoring.swift`、`ScheduleParser.swift`）、模型（`Models/Event.swift`、`EventDraft.swift`、`Snapshot.swift`）、日历投影（`Calendar/`）、同步队列与错误映射（`Sync/`）、通知规划（`Notifications/`）、语音路由（`Speech/`）与支持类型（`Support/`）。
- **核心测试**（`ios/Tests/AwesomeScheduleCoreTests/`）：`ScheduleParserTests`、`CalendarProjectionTests`、`SyncTests`、`NotificationPlannerTests`、`SpeechRoutingTests`，夹具位于 `Fixtures/`。
- **App 层**（`ios/Sources/AwesomeSchedule/`）：`App/`（入口、AppModel、依赖、同步、路由、通知代理）、`DesignSystem/`、`Networking/`、`Persistence/`、`NotificationsKit/`、`SpeechKit/`、`Features/Schedule/`、`Features/Voice/`、`Features/Settings/`。
- **工程与资源**：`ios/project.yml`（XcodeGen：App Target `AwesomeSchedule`、UI 测试 Target `AwesomeScheduleUITests`、Scheme `AwesomeSchedule`、本地包 `AwesomeScheduleCore`）；`Resources/Info.plist`、`PrivacyInfo.xcprivacy`、`Assets.xcassets`（`AppIcon` 1024×1024 RGB、`AccentColor`、`LaunchBackground`、`LaunchLogo`）；`ios/scripts/verify_fixtures.py`（夹具与 PRD §8.2.1 静态核对）、`ios/scripts/build_and_test.sh`（macOS 构建/测试入口）、`ios/acceptance/device-checklist.md`（真机验收清单）；`ios/README.md` 更新；`ios/acceptance/2026-12-15/` 记录。

### 检查

- `python ios/scripts/check_swift_syntax.py`：`checked 100 Swift files, 0 syntax problem(s)`（2026-12-15 最终快照）。
- `python ios/scripts/verify_fixtures.py`：夹具与 `tests/fixtures` 一致、benchmark 40 条、投影夹具结构、PRD §8.2.1 六个请求体与 UUID5 向量均通过。
- 集成修正：`Temporal.swift` 的 `clockPattern` 捕获组（原实现误用非捕获组，`clock(_:)` 读取 group 1–7 会全为 nil）；`APIClient` 增加 `calendarSync(operationID:body:)` 重载以按原始 `JSONValue` 重放 outbox；`project.yml` 的资源改用 `sources` + `buildPhase: resources`（XcodeGen 不支持 target 级 `resources` 键）；`AppModel.applySpeechSettings` 将 `cloudASREnabled` 与 `hasAcceptedCloudASR` 绑定（首次外发前必须同意）；`AppModel.bootstrap` 在恢复会话前调用 `accountStore.installID()` 执行重装残留清理。
- `Info.plist`、`PrivacyInfo.xcprivacy` 经 Python `plistlib.load` 解析通过；`Assets.xcassets` 全部 `Contents.json` 经 `json.load` 解析通过；`AppIcon.png` 为 1024×1024 RGB。
- 夹具 `calendar_projection_v1.json`、`android_calendar_layout.json`、`schedule_nlp_benchmark.jsonl` 已随测试目标复制；未运行测试，未验证投影一致性。

### Windows 核心包构建与测试

- 本机已安装 Swift 6.4.3（Windows x86_64）工具链、Windows 10 SDK 10.0.22621 与 VS Build Tools 2022（MSVC 14.44）。在 VS 开发者环境下执行 `swift build --package-path ios` 与 `swift test --package-path ios`。
- 首次编译发现并修复两处真实问题：`Regex.swift` 的 `groups.first ?? ""` 类型错误（`[String?]` 的 `first` 是 `String??`，改为 `flatMap`）；`ISO8601.isAmbiguousWallTime` 的 DST 重叠判断错误（原实现用已解析时刻平移，改为按候选偏移反推并校验）。
- 最终结果：`swift test --package-path ios` 在 Windows x86_64 / Swift 6.4.3 上 **54 项测试全部通过，0 失败**（含 40 条解析 benchmark、投影夹具、同步请求体、通知规划、语音路由）。
- 复现脚本：`pwsh ios/scripts/swift_windows_test.ps1`（`-BuildOnly` 只构建）。
- 该结果只覆盖 `AwesomeScheduleCore`；App 层依赖 Apple 框架，仍需 macOS + Xcode 构建与真机验收。

### 未验证

- 无 Xcode/Swift 编译器：未执行 `xcodegen generate`、未构建、未运行 `swift test`。
- 无模拟器/真机：未验证启动屏、图标、权限、深链接与 UI 流程。
- 未接入 sherpa-onnx 运行时与模型文件（`encoder.onnx`、`decoder.onnx`、`joiner.onnx`、`tokens.txt`）。
- 服务端 §8.6 缺口未处理：iOS 渠道识别、trace 白名单、草稿修正率、trace 关联、语音指标节点、`GET /api/mobile/v1/app/version`、APNs 推送注册。
- 未实现 APNs、WidgetKit、EventKit。
- 未提交 Git。
