# Windows 时间选择器：弹窗置顶、双屏归属与拖拽时间带上下边缘验收

基线 `48b5003`（`main`；实际工作树在 `157c007` 上，含无关的随身日程改动，未触碰）。2026-12-29 实测，仅涉及 Windows 原生客户端。账号、日程均为合成；mock `HttpMessageHandler` 不连接真实服务；临时缓存目录在结束后删除。

## 问题与根因

1. **「开始时间」弹窗顶部超出屏幕/被裁切**。`ScheduleTimePickerView` 的窗口使用 `WindowStartupLocation = CenterOwner`，弹窗高度 920 时按所有者中心定位，顶部可能落到工作区上方或被标题栏/屏幕边缘裁切。
2. **蓝色选中时间带只能看，不能拖**。时间带是 `IsHitTestVisible = false` 的 `Border`，上下边缘没有可抓取的手柄；用户只能通过左侧时间下拉框或点击时间线空白来改时间，无法直接拖拽调整日程的起止时间。
3. **选择器只返回一个时间**。`ScheduleTimeChoice` 只有 `Value`/`DateOnly`，`ScheduleEditor` 的 `TimeInput` 每次只写开始或结束一个字段，无法把拖拽得到的起止范围一次写回编辑器。
4. **双屏时弹窗跑到主屏**。选择器由主窗口创建，但实际是给编辑日程弹窗使用的；原实现只按主屏 `SystemParameters.WorkArea` 定位，编辑弹窗在副屏时选择器仍会出现在主屏。

## 本轮改动

- **弹窗置顶与双屏归属**：`ScheduleTimePickerView` 改为 `WindowStartupLocation = Manual`，按实际 `dialogOwner`（编辑弹窗，缺省为主窗口）所在显示器的物理工作区定位：`Top = workArea.Top + 8`，水平居中；`SourceInitialized` 时用 `SetWindowPos` 按物理像素落到该显示器，避免混合 DPI 下 WPF `Left/Top` 的坐标歧义。保留现有默认宽高（1320×920，按工作区裁剪）、最小尺寸（900×600，重复任务 780×600）、`ResizeMode = CanResizeWithGrip`、最大化/还原与 `ShowDialog`/`Pick` 行为。主屏 1920×1080 时实测窗口位于 `(300, 8)`、`1320×920`；副屏 2560×1440 @150% 时实测窗口完整落在副屏工作区内、顶部锚定并水平居中。
- **时间带置顶与上下手柄**：在时间线网格上新增独立的 `bandHandles` 画布，位于事件块与透明命中面之上；蓝色时间带先加入该画布，上下手柄后加入，因此时间带始终盖在重叠日程块之上，手柄又位于时间带之上。蓝色时间带上下边缘各有一个 8px 高的透明手柄（中间 36×4 蓝色握把），`Cursor = Cursors.SizeNS`、`IsHitTestVisible = true`、`AutomationProperties.Name` 与 tooltip 分别为「拖动调整开始时间」「拖动调整结束时间」。手柄在 `RefreshTimeline` 重建时只重新定位、不重建元素，因此拖拽中的鼠标捕获不会丢失。
- **拖拽逻辑**：`ScheduleAvailability` 新增 `MinBandMinutes = 15`、`SnapTime` 与 `DragBand`。上边缘只改开始、下边缘只改结束；指针按 5 分钟吸附；两条边至少间隔 15 分钟；被拖动的边限制在当天与当前时间线范围内；另一条边保持不变。`TimelineTime` 复用 `SnapTime`，点击选时与拖拽使用同一套吸附。
- **实时刷新**：拖拽时 `ApplyBand` 更新 `bandStart`/`bandEnd` 与 `windowStart`/`windowEnd`，主时间框跟随当前选择器对应的边（开始选择器跟开始、结束选择器跟结束），并调用 `RefreshAvailability` 实时更新蓝色带、选中摘要（改为显示 `HH:mm–HH:mm` 范围）、冲突/空闲胶囊、冲突筛选计数与日程列表。`RefreshAvailability`/`RefreshTimeline` 重建时优先使用 `bandStart`/`bandEnd`，拖拽后的范围不会丢失；改时间框、改日期、切模式、点时间线/日程块、点「当前时间」会清空拖拽范围，让时间带重新跟随新的选择。
- **返回起止范围**：`ScheduleTimeChoice` 扩展为 `(DateTime Value, bool DateOnly, DateTime? RangeStart = null, DateTime? RangeEnd = null)`，旧构造与 `Value`/`DateOnly` 用法保持兼容。`Confirm` 在时间模式返回当前时间带的起止，只选日期模式返回空范围。`ScheduleTime.Range` 提供纯投影：普通日程保留时间带自身日期，重复任务把两条边映射到系列开始日。
- **编辑器写回**：`ScheduleEditor` 新增 `ApplyTimeRange`，`TimeInput` 在 `picked.RangeStart/RangeEnd` 存在时同时写入 `start.Text`/`end.Text`（`yyyy-MM-dd HH:mm`），覆盖 `existing == null` 的自动结束时间；重复任务仍走 `SyncRepeatDates` 的同日约束；`SyncWeekend`、`UncheckOutsideWorkday`、`MarkDirty` 继续执行。`NoteEditor`/`AgendaPage` 忽略范围、继续使用 `Value`，行为不变。
- **兼容**：透明表面点击/拖动选时、事件块点击、冲突筛选、日期切换、只选日期模式、重复任务 `timeOnly`/`fixedDate` 均保留；只选日期模式隐藏手柄且不返回范围。

## 自动回归

- `dotnet build windows/AwesomeInterview.NativeDemo/AwesomeInterview.NativeDemo.csproj -c Release`：0 错误，3 个既有警告。
- `dotnet run --project windows/AwesomeInterview.NativeChecks/AwesomeInterview.NativeChecks.csproj -c Release`：**759 项通过**（基线 734，新增 25 项 `ScheduleBandDragChecks`）。

新增检查覆盖：`ScheduleTimeChoice` 旧契约与范围字段、`ScheduleTime.Range` 无范围/普通/重复/跨午夜、5 分钟吸附与当天边界、时间线指针映射与吸附一致、上/下边缘只改对应边、吸附、15 分钟最小间隔、拖过另一端与拖到另一端之前、时间线上下界、全天时间线边界、非法/越界/折叠时间线防御。

## 真实 WPF 控件合成验收

`Program.cs` 加载真实 `App.xaml` 资源，使用真实 `Window`、`ScheduleTimePickerView`、`Border`、`Canvas`、`ComboBox`、`TextBox`、`SchedulePages` 等控件，通过命中测试、生产方法和真实 `ShowDialog` 驱动；账号 `fixture`、8 条合成日程、合成 profile。共 **68 项通过**。

| 截图 | 内容 |
| --- | --- |
| [01-picker-top.png](01-picker-top.png) | 默认 1320×920 开始时间选择器：窗口位于工作区顶部 `(300, 8)`，蓝色带 14:00–15:00，上下手柄可见，摘要显示 `14:00–15:00` |
| [02-picker-band-handles.png](02-picker-band-handles.png) | 时间线 2× 放大：蓝色时间带盖在重叠日程块之上，上下边缘有蓝色握把与 8px 透明手柄 |
| [03-picker-drag-top.png](03-picker-drag-top.png) | 拖拽上边缘到 13:00：时间带 13:00–15:00，时间框 13:00，摘要 `13:00–15:00`，冲突计数 3 |
| [04-picker-drag-bottom.png](04-picker-drag-bottom.png) | 拖拽下边缘到 16:00：时间带 13:00–16:00，开始选择器时间框仍为 13:00，摘要 `13:00–16:00` |
| [05-picker-min-band.png](05-picker-min-band.png) | 上边缘拖过结束时间：钳制为 15:45–16:00（15 分钟最小间隔），时间框 15:45，空闲胶囊刷新 |
| [06-picker-end-drag.png](06-picker-end-drag.png) | 结束时间选择器：上边缘拖到 12:00、下边缘拖到 16:00，时间带 12:00–16:00，时间框 16:00，摘要 `12:00–16:00` |
| [07-editor-range.png](07-editor-range.png) | 日程编辑器：`ApplyTimeRange` 把拖拽范围写入开始 `2026-12-23 13:00` 与结束 `2026-12-23 15:00` |

复现命令（从仓库根运行，使用仓库内便携 SDK）：

~~~powershell
$root = (Resolve-Path windows/.tools/dotnet).Path
$env:DOTNET_ROOT = $root
$env:DOTNET_MULTILEVEL_LOOKUP = '0'
& "$root/dotnet.exe" run --project windows/acceptance/2026-12-24/win-timepicker-top-drag/VisualAcceptance.csproj -c Release -p:NuGetAudit=false -- windows/acceptance/2026-12-24/win-timepicker-top-drag
~~~

## 验收检查摘要

- **窗口定位**：`WindowStartupLocation = Manual`；`Top = workArea.Top + 8`；水平居中；左右/上下不超出工作区；仍可缩放、最小尺寸与默认宽高不变；模态 `ShowDialog` 也位于工作区顶部。
- **双屏归属**：选择器由主屏主窗口创建、但 `ShowDialog` 的 owner 是副屏编辑弹窗时，用 `GetWindowRect` 实测窗口完整落在副屏工作区内，顶部锚定并水平居中；主屏与副屏 DPI 不同（100% / 150%）时仍成立。
- **时间带层级与手柄**：蓝色时间带位于 `bandHandles` 画布且不在 `timelineBlocks` 中，渲染在事件块之上、两个手柄之下；上下手柄存在、可见、8–10px 高、`Cursors.SizeNS`、可命中、有可访问名称与 tooltip；位于事件块与透明表面之上；命中测试落在手柄本身而不是透明表面；蓝色带本身仍不拦截点击。
- **拖拽**：上边缘改开始、下边缘改结束；5 分钟吸附；15 分钟最小间隔；时间线上下界；拖拽后 `windowStart`/`windowEnd`、时间框、摘要、空闲胶囊、蓝色带与手柄位置同步；`RefreshAvailability` 重建后范围保留。
- **返回范围**：开始/结束选择器 `Confirm` 返回拖拽后的 `RangeStart`/`RangeEnd`，`Value` 仍落在当前选择器对应的边；只选日期模式返回空范围并隐藏手柄；重复任务在固定系列日期上拖拽。
- **模态**：`ShowDialog` 阻塞、确认后返回拖拽范围并关闭。
- **未保存确认**：`ApplyTimeRange` 写入字段后编辑器为脏状态；关闭新建/编辑已有日程弹窗时真实弹出「未保存的日程」确认，由验收定时器点击「放弃修改」后关闭，不绕过该确认。
- **编辑器**：`ApplyTimeRange` 同时写入开始/结束；重复任务映射到系列开始日；无范围时保持字段不变。
- **编辑已有日程**：编辑器从已有日程的当前起止开始，`ApplyTimeRange` 同样把拖拽范围写入开始/结束两个字段。

## 未验证项

- 未在真实桌面会话抓屏；本验收是离屏 `RenderTargetBitmap` 真实控件渲染，不是真实屏幕截图。未用真实鼠标执行按下/移动/松开（命中测试 + 直接调用生产 `UpdateBandFromPointer` 验证了目标与逻辑；`ShowDialog` 用真实模态循环验证）。
- 未验证真实键盘 Tab 顺序/焦点环、窗口拖拽边框、真实最大化时的任务栏行为；双屏只在当前 1920×1080 @100% + 2560×1440 @150% 布局上实测，未覆盖副屏在右侧/上方、三屏或其它缩放组合。
- 未验证真实账号与服务端数据、保存日程的完整提交链路（只验证了 `Confirm` 返回值与编辑器字段写回）。
- 工作区小于最小窗口尺寸（宽 < 980 或高 < 660）时，最小尺寸优先，窗口可能超出工作区；本轮未在真实小屏上验证。
- 未发布安装包，未改版本号，未提交/推送。
