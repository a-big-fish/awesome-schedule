# Awesome Schedule for iOS

iOS 17+ 原生客户端，SwiftUI 为主，Swift 6。核心业务逻辑放在本地 SwiftPM 包 `AwesomeScheduleCore`，App 层在 `Sources/AwesomeSchedule`。工程由 XcodeGen 从 [project.yml](project.yml) 生成，产物为 `AwesomeSchedule.xcodeproj`（生成物，不提交）。开发前阅读 [iOS 规范](AGENTS.md)。

| 目录 | 用途 |
| --- | --- |
| [Sources/AwesomeSchedule](Sources/AwesomeSchedule/) | App 层：入口、路由、设计系统、网络、持久化、语音、通知与功能页面 |
| [Sources/AwesomeScheduleCore](Sources/AwesomeScheduleCore/) | 本地 SwiftPM 包：解析器、模型、同步队列、投影与通知规划 |
| [Sources/AwesomeSchedule/Resources](Sources/AwesomeSchedule/Resources/) | Info.plist、隐私清单、图标与启动资源 |
| [Tests/AwesomeScheduleCoreTests](Tests/AwesomeScheduleCoreTests/) | 核心包单元测试与合成夹具 |
| [UITests](UITests/) | 用户操作流程测试 |
| [Resources](Resources/) | 预留目录；当前随包资源位于 `Sources/AwesomeSchedule/Resources` |
| [acceptance](acceptance/README.md) | 模拟器、真机和跨端验收证据 |
| [scripts](scripts/) | Windows 静态检查脚本 |

## 工程与命令

工程文件由 XcodeGen 生成，需要 macOS 与 Xcode 26（Swift 6 工具链）。`AwesomeSchedule.xcodeproj` 是生成产物，不提交。

```bash
cd ios && xcodegen generate
xcodebuild -project AwesomeSchedule.xcodeproj -scheme AwesomeSchedule -destination 'platform=iOS Simulator,name=iPhone 16' build
swift test --package-path ios
xcodebuild -project AwesomeSchedule.xcodeproj -scheme AwesomeSchedule -destination 'platform=iOS Simulator,name=iPhone 16' test
python ios/scripts/check_swift_syntax.py
python ios/scripts/verify_fixtures.py
bash ios/scripts/build_and_test.sh
```

- `xcodegen generate`：从 `project.yml` 生成 `AwesomeSchedule.xcodeproj`。
- `xcodebuild ... build`：构建 App Target `AwesomeSchedule`。
- `swift test --package-path ios`：运行核心包 `AwesomeScheduleCore` 的单元测试（需要 macOS/Xcode）。
- `xcodebuild ... test`：运行 UI 测试 Target `AwesomeScheduleUITests`。
- `python ios/scripts/check_swift_syntax.py`：Windows 上的 tree-sitter 静态语法检查，只检查语法，不做类型检查或构建。
- `python ios/scripts/verify_fixtures.py`：核对 iOS 夹具与 `tests/fixtures` 一致、benchmark 40 条、投影夹具结构、PRD §8.2.1 六个请求体与 UUID5 向量。
- `bash ios/scripts/build_and_test.sh`：macOS 一键入口（`xcodegen generate` → `swift test` → 模拟器构建 → UI 测试；设置 `DEVICE_ID` 时追加真机构建）。
- 真机验收清单见 [acceptance/device-checklist.md](acceptance/device-checklist.md)。

Scheme `AwesomeSchedule` 构建 App Target；本地包产品 `AwesomeScheduleCore` 作为 App 的依赖一起构建，核心包测试用 `swift test --package-path ios` 运行。

## Windows 本地核心包测试

`AwesomeScheduleCore` 只依赖 Foundation，可在 Windows 上用 Swift 6.4.3 工具链编译和测试；App 层（SwiftUI/UIKit/SwiftData/AVFoundation/UserNotifications）仍需 macOS + Xcode。

前置：Swift for Windows 工具链、Visual Studio Build Tools（MSVC C++ 工具集）、Windows 10 SDK。

```powershell
pwsh ios/scripts/swift_windows_test.ps1
pwsh ios/scripts/swift_windows_test.ps1 -BuildOnly
```

2026-12-15 实测：`swift test --package-path ios` 在 Windows x86_64 / Swift 6.4.3 上执行 54 项测试，0 失败。该结果只覆盖核心包，不代表 iOS App 构建或真机验收通过。

## 配置

- `AWESOME_SCHEDULE_SERVER_ORIGIN`：工程级 Build Setting，默认 `https://example.invalid`。构建前改为真实 HTTPS 服务地址。
- `AwesomeScheduleServerOrigin`：Info.plist 键，值为 `$(AWESOME_SCHEDULE_SERVER_ORIGIN)`，运行时读取。
- Bundle ID：`xyz.hunaochufang.awesomeschedule`；UI 测试：`xyz.hunaochufang.awesomeschedule.uitests`。
- 最低系统 iOS 17.0，仅 iPhone（`TARGETED_DEVICE_FAMILY = 1`），竖屏。
- 深链接：`awesome-schedule://`。
- 启动屏：`UILaunchScreen` 字典，纯色 `LaunchBackground` + 居中 `LaunchLogo`，不用 storyboard。
- 图标：`AppIcon` 单尺寸 1024×1024，由 `icon/logo1.png` 的日历图标派生，无 alpha。

## 本地语音模型

随包离线转写需要 sherpa-onnx iOS 运行时和以下模型文件，本轮尚未打包：

- `encoder.onnx`
- `decoder.onnx`
- `joiner.onnx`
- `tokens.txt`

模型来自 `android/scripts/prepare_asr.py` 下载的官方资产（源文件名 `encoder-epoch-99-avg-1.int8.onnx`、`decoder-epoch-99-avg-1.onnx`、`joiner-epoch-99-avg-1.int8.onnx`、`tokens.txt`），打包到 App Bundle 时按上述名称重命名，并链接 sherpa-onnx iOS 运行时。模型文件不进入仓库。

## 未验证项

当前在 Windows 上完成，没有 Xcode 或 Swift 编译器：

- 未执行 `xcodegen generate`，未构建，未运行 `swift test`。
- 未在模拟器或真机运行。
- 未接入 sherpa-onnx 运行时与模型文件。
- 服务端缺少 `GET /api/mobile/v1/app/version`（PRD §8.6 缺口）。
- 未实现 APNs 推送、WidgetKit 小组件与 EventKit 日历权限。

进展记录在 [iOS 日志](../logs/ios.md)，验收记录见 [acceptance](acceptance/README.md)。
