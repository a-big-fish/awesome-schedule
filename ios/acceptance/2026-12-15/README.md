# 2026-12-15 · iOS 首版工程与资源（仅 Windows 静态检查）

> **仅 Windows 静态检查，未构建/未真机。** 本记录不构成 iOS 构建、模拟器或真机验收通过。

## 基本信息

| 项 | 值 |
| --- | --- |
| 日期 | 2026-12-15 |
| 基线 | `4309882` |
| 平台 | Windows（无 Xcode / Swift 编译器） |
| Xcode / 系统版本 | 未安装，未验证 |
| 设备 / 模拟器 | 无，未验证 |
| 提交 | 未提交（工作区改动） |
| 范围 | 解析器移植、核心测试、App 层、XcodeGen 工程与资源 |

## 覆盖的 PRD 条目

| PRD 条目 | 内容 | 本轮状态 |
| --- | --- | --- |
| §4 工程基线 | iOS 17.0、Swift 6、SwiftUI、仅 iPhone、XcodeGen 工程 | 已写工程配置，未生成/未构建 |
| §5.2.5 图标 | 1024×1024 无 alpha，由 `icon/logo1.png` 派生 | 已生成 PNG，未在 Xcode 中验证 |
| §5.2.8 启动与隐私 | `UILaunchScreen` 纯色 + 居中图标；启动不请求权限 | 已写 Info.plist，未运行 |
| §6 分发与更新 | TestFlight → App Store；版本端点 | 未实现版本端点（§8.6 缺口） |
| §7.1 隐私与权限 | `NSMicrophoneUsageDescription`、`PrivacyInfo.xcprivacy` | 已写，未归档验证 |
| §7.6 图标/启动/深链接/语言 | `awesome-schedule://`、`zh-Hans`、启动屏 | 已写，未运行 |
| §8.6 服务端缺口 | iOS 渠道、trace、版本端点等 | 未改动服务端 |

## 本轮交付模块

| 模块 | 内容 | 状态 |
| --- | --- | --- |
| 解析器 | `AwesomeScheduleCore/Parser`（`Normalization`、`Lexicon`、`Temporal`、`Places`、`PlacesScoring`、`ScheduleParser`） | 已写入，未编译/未测试 |
| 核心测试 | `Tests/AwesomeScheduleCoreTests`（解析、投影、同步、通知、语音路由） | 已写入，未运行 |
| App 层 | `Sources/AwesomeSchedule`（DesignSystem、Networking、Persistence、SpeechKit、NotificationsKit、App、Features） | 已写入，未编译 |
| 工程与资源 | `project.yml`、Info.plist、PrivacyInfo.xcprivacy、Assets.xcassets | 已写入，未生成/未构建 |

## 前置条件

- Windows 工作区，Python 3.11（`tree_sitter`、`tree_sitter_swift`、Pillow、PyYAML）。
- 无 macOS、Xcode、Swift 编译器、iOS 模拟器或真机。
- 未配置签名、未连接设备。

## 操作与结果

| 操作 | 命令 | 预期 | 实测 |
| --- | --- | --- | --- |
| Swift 语法检查 | `python ios/scripts/check_swift_syntax.py` | 0 个语法问题 | 见下方结果 |
| Info.plist 解析 | `plistlib.load` | 合法 XML plist | 通过 |
| PrivacyInfo.xcprivacy 解析 | `plistlib.load` | 合法 XML plist | 通过 |
| 资源目录 JSON 解析 | `json.load` | 全部合法 | 通过 |
| AppIcon 校验 | Pillow | 1024×1024 RGB | 通过 |
| XcodeGen 生成 | `cd ios && xcodegen generate` | 生成 `AwesomeSchedule.xcodeproj` | **跳过**：无 XcodeGen/macOS |
| 构建 | `xcodebuild ... build` | 构建成功 | **跳过**：无 Xcode |
| 核心包测试 | `swift test --package-path ios` | 测试通过 | **通过**：Windows Swift 6.4.3，54 tests / 0 failures（仅核心包） |
| UI 测试 | `xcodebuild ... test` | 测试通过 | **跳过**：无 Xcode/模拟器 |
| 模拟器/真机运行 | — | 启动、权限、深链接 | **跳过**：无设备 |

### 语法检查结果

`python ios/scripts/check_swift_syntax.py`：`checked 100 Swift files, 0 syntax problem(s)`（2026-12-15 最终快照）。

集成时修正：`Temporal.swift` 的 `clockPattern` 捕获组（原实现误用非捕获组，`clock(_:)` 读取 group 1–7 会全为 nil）；`APIClient` 增加 `calendarSync(operationID:body:)` 重载以按原始 `JSONValue` 重放 outbox；`project.yml` 的资源改用 `sources` + `buildPhase: resources`（XcodeGen 不支持 target 级 `resources` 键）；`AppModel.applySpeechSettings` 将 `cloudASREnabled` 与 `hasAcceptedCloudASR` 绑定（首次外发前必须同意）；`AppModel.bootstrap` 在恢复会话前调用 `accountStore.installID()` 执行重装残留清理。

### Windows 核心包测试结果

- 环境：Windows x86_64，Swift 6.4.3，VS Build Tools 2022（MSVC 14.44），Windows 10 SDK 10.0.22621。
- 命令：`pwsh ios/scripts/swift_windows_test.ps1`（内部 `swift test --package-path ios`）。
- 结果：`Executed 54 tests, with 0 failures`（含 40 条解析 benchmark、投影夹具、同步请求体、通知规划、语音路由）。
- 修复：`Regex.swift` 的 `groups.first ?? ""` 类型错误；`ISO8601.isAmbiguousWallTime` 的 DST 重叠判断错误。
- 范围：仅 `AwesomeScheduleCore`；App 层依赖 SwiftUI/UIKit/SwiftData/AVFoundation/UserNotifications，未在 Windows 编译。

### 夹具检查

- `ios/Tests/AwesomeScheduleCoreTests/Fixtures/calendar_projection_v1.json`、`android_calendar_layout.json`、`schedule_nlp_benchmark.jsonl` 已随测试目标复制；本轮未运行测试，未验证投影一致性。

## 跳过项与影响

| 跳过项 | 原因 | 影响 |
| --- | --- | --- |
| `xcodegen generate` | Windows 无 XcodeGen | 工程文件未实际生成，`project.yml` 仅做 YAML 解析 |
| 构建 | 无 Xcode/Swift 编译器 | 未验证编译、链接、资源打包 |
| `swift test`（iOS 目标） | 需 macOS/Xcode | Windows Swift 6.4.3 已跑核心包 54 项测试；iOS 目标未跑 |
| UI 测试 | 无 Xcode/模拟器 | 未验证 UI 流程 |
| 模拟器/真机 | 无设备 | 未验证启动屏、图标、权限、深链接 |
| sherpa-onnx 运行时/模型 | 未打包 | 离线转写未验证 |
| 服务端 §8.6 | 未改动服务端 | iOS 渠道识别、版本端点、推送注册未验证 |

## 未验证项

- 无 Xcode/Swift 编译器（iOS 目标），未构建 iOS App、未在 macOS/Xcode 上运行 `swift test`；Windows Swift 6.4.3 已运行核心包 54 项测试。
- 无模拟器/真机，未验证启动、权限、深链接、图标与启动屏。
- 未接入 sherpa-onnx 运行时与模型文件。
- 服务端缺少 `GET /api/mobile/v1/app/version`（PRD §8.6 缺口）。
- 未实现 APNs、WidgetKit、EventKit。
- 未提交 Git。
