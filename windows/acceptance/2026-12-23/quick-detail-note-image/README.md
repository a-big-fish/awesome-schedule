# 快捷详情备注图片验收

基线 `0e31076`（Windows 1.6.12）。2026-12-23 实测。仅涉及 Windows 日程详情备注图片。

## 问题与根因

主窗口右侧的快捷详情面板无法显示备注图片，一直停在「正在加载图片…」；「完整备注」窗口正常。

`ScheduleNoteView.AddNoteContent` 原来对每个图片 part 只订阅 `dialog.Loaded`。完整备注窗口在内容构建后才 `ShowDialog`，`Loaded` 会触发；快捷详情面板传入的 `dialog` 是已经加载的主窗口，`Loaded` 早已触发且不会再次触发，因此图片请求从未开始。

## 修复

- 新增 `Controls/NoteImageLoadTrigger.cs`：`WhenLoaded(Window, Func<Task>)` 在 `dialog.IsLoaded` 已为 true 时立即启动加载，否则订阅一次 `Loaded` 并在触发时退订，保证每个图片只启动一次。
- `Pages/Schedule/ScheduleNoteView.cs` 改用 `NoteImageLoadTrigger.WhenLoaded`，保留原有账号/Repository 校验、取消、错误文案、点击放大、`WindowsDiagnostics.Measure("note_image", "image_render", api)` 与 `load.Complete()/Fail()` 逻辑。
- 完整备注窗口仍在 `ShowDialog` 前构建内容，`IsLoaded` 为 false，行为不变。

## 自动回归

`AwesomeInterview.NativeChecks/NoteImageLoadTriggerChecks.cs` 使用真实 WPF `Window` 验证：

- 未加载窗口：`Loaded` 前不启动，`Loaded` 后启动一次，重复 `Loaded` 不重复启动。
- 已加载窗口（离屏 `Show()`）：无需新的 `Loaded` 立即启动。

## 真实控件合成验收

`Program.cs` 通过反射调用生产代码 `SchedulePages.AddNoteContent`，使用真实 WPF `Window`、`StackPanel`、`Border`、`Button`、`Image` 控件；账号 `fixture`、快照、备注文本和图片均为合成数据，mock `HttpMessageHandler` 不连接真实服务，临时缓存目录在结束后删除。

- 快捷详情：宿主窗口先 `Show()` 并确认 `IsLoaded`，再调用 `AddNoteContent`。请求被 mock 挂起时截图 [quick-detail-loading.png](quick-detail-loading.png) 显示「正在加载图片…」；放行后 [quick-detail-loaded.png](quick-detail-loaded.png) 显示 320×180 合成图片。
- 完整备注：窗口未加载时调用 `AddNoteContent`，确认未发起图片请求；`Show()` 后加载并截图 [full-note-loaded.png](full-note-loaded.png)。
- 在基线行为（仅订阅 `dialog.Loaded`）上运行同一验收，快捷详情在 5 秒内未发起图片请求并超时失败，复现用户反馈；恢复修复后全部通过。

复现命令（从仓库根运行，使用仓库内便携 SDK）：

~~~powershell
$root = (Resolve-Path windows/.tools/dotnet).Path
$env:DOTNET_ROOT = $root
$env:DOTNET_MULTILEVEL_LOOKUP = '0'
& "$root/dotnet.exe" run --project windows/acceptance/2026-12-23/quick-detail-note-image/VisualAcceptance.csproj -c Release -p:NuGetAudit=false -- windows/acceptance/2026-12-23/quick-detail-note-image
~~~

## 验证结果

- `dotnet build windows/AwesomeInterview.NativeDemo/AwesomeInterview.NativeDemo.csproj -c Release`：0 错误，3 个既有警告。
- `dotnet run --project windows/AwesomeInterview.NativeChecks/AwesomeInterview.NativeChecks.csproj -c Release`：592 项通过（基线 587 项，新增 5 项）。
- 合成验收：8 项通过，截图见上。

## 未验证项

- 未在真实桌面会话中打开真实账号的日程详情面板抓屏；本次为离屏真实控件渲染，未验证真实鼠标点击放大、DPI/多显示器、托盘/锁屏恢复。
- 未验证真实服务端备注图片下载与账号切换；mock transport 仅覆盖合成图片。
- 未发布安装包，未改版本号。
