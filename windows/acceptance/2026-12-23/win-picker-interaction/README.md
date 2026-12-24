# Windows 时间选择器：右侧交互、可缩放窗口与默认尺寸验收

基线 `7c0f4b5`（`main`）。2026-12-23 实测，仅涉及 Windows 原生客户端。账号、日程均为合成；mock `HttpMessageHandler` 不连接真实服务；临时缓存目录在结束后删除。

## 问题与根因

1. **右侧「日程与空闲」点不动**。右侧控件本身挂了点击事件，命中测试也正常（`InputHitTest` 落在按钮上），但有两个真实原因让用户看不到效果：
   - 新建日程时选择器默认进入「只选日期」模式（`preciseInitially = existing != null`）。此时时间卡片隐藏、确认按钮是「确认日期」，点击时间线或日程块只改了隐藏的时间下拉框，确认时又按工作时段默认时刻返回，等于没反应。
   - 时间线只有已有日程块可点，空白区域没有任何点击/拖动处理；「仅显示冲突日程」在只选日期模式下窗口是整天工作时段，所有日程都算冲突，勾选后列表不变，看起来就是坏掉的复选框。
2. **窗口不能缩放、右侧被挤窄**。原窗口 `ResizeMode=NoResize`、`SizeToContent=Height`、宽度固定 786（重复任务 690），右侧卡片固定 320，时间线块只有 17px 高、文字溢出，列表 `MaxHeight=128` 只能看到两行半。

## 本轮改动

- **时间线**：`ScheduleTimePickerView` 在时间线块下方加一层透明命中面，点击或按住拖动按 5 分钟吸附选择时间；悬停显示细线和时间气泡；已有日程块仍是普通 `Button`（Tab/Enter/Space 可用），点击取该日程开始（结束选择器取结束时间），并自动切到「指定时间」。块内容超出时裁剪，短块改为单行，长块两行。
- **日程列表**：行改为可滚动并占满右侧剩余高度；点击某行把时间设为该日程开始/结束；行悬停有底色和描边，键盘焦点沿用全局按钮模板。
- **冲突筛选**：精确时间模式下按所选时段过滤时间线和列表并即时刷新；只选日期模式下禁用并说明「选择具体时间后可按冲突筛选」，不再留下勾了没反应的复选框；只选日期模式不标冲突、不画时间窗。
- **只选日期模式的联动**：状态胶囊显示「选择具体时间查看空闲」，点击时间线/日程块会切到「指定时间」、显示时间卡片、更新确认按钮文案和副标题，确认返回点中的时间而不是工作时段默认值。
- **窗口**：`ResizeMode=CanResizeWithGrip`，`MinWidth=900`（重复任务 780）、`MinHeight=600`，默认 `1320×920` 并按工作区裁剪（工作区 1920×1080 时实测 1320×920），支持最大化/还原；去掉 `SizeToContent` 和固定 `MaxHeight`。
- **自适应布局**：左侧卡片按比例分配（`0.36*`，最小 360、最大 460；重复任务固定 320）并独立滚动，右侧卡片占剩余宽度；右侧时间线与列表按 `0.58*` / `0.42*` 分配剩余高度并各自滚动；时间线每小时至少 34px，超过可用高度就滚动，不再压扁日程块；左侧底部固定显示「已选 … / 确认后写入「结束时间」」。
- **纯投影**：`ScheduleAvailability` 新增 `Visible`（冲突过滤、只选日期不过滤）、`TimelineRange`（工作时段 + 当天日程，至少 6 小时）、`TimelineTime` / `TimelineOffset`（时间线像素与时钟时间互转，5 分钟吸附）。视图与 NativeChecks 共用同一套计算。
- **保持**：重复任务只选时间（无日历、无页签、固定系列日期）、非重复任务日期+时间/只选日期、当前时间、取消/确认、键盘焦点、无障碍名称、已删除系列隐藏。

## 自动回归

- `dotnet build windows/AwesomeInterview.NativeDemo/AwesomeInterview.NativeDemo.csproj -c Release`：0 错误，3 个既有警告。
- `dotnet run --project windows/AwesomeInterview.NativeChecks/AwesomeInterview.NativeChecks.csproj -c Release`：**644 项通过**（基线 626，新增 18 项 `SchedulePickerChecks`）。

新增检查覆盖：预览列出当天全部有效日程；时间线范围覆盖工作时段外日程、空日程仍显示工作时段、短工作时段至少 6 小时；时间线顶部/底部/中点/四分之一处与 5 分钟吸附；折叠时间线不产生非法时间；日程块与指针使用同一映射并夹在范围内；冲突过滤只保留重叠日程、重叠日程都算冲突、未过滤保留全部、只选日期忽略过滤、空闲时段没有冲突日程、窗口外日程不算冲突。

## 真实 WPF 控件合成验收

`Program.cs` 加载真实 `App.xaml` 资源，使用真实 `Window`、`ScheduleTimePickerView`、`Button`、`CheckBox`、`ComboBox`、`ScrollViewer` 等控件，通过命中测试和事件驱动生产代码；账号 `fixture`、10 条合成日程（8 条当天、1 条次日、1 条已删除重复系列）、合成 profile。共 **57 项通过**。

| 截图 | 内容 |
| --- | --- |
| [01-picker-default.png](01-picker-default.png) | 默认 1320×920：左侧日历/时间/已选摘要，右侧 711px 时间线 + 可滚动日程列表 |
| [02-picker-maximized.png](02-picker-maximized.png) | 最大化：时间线和列表随窗口放大 |
| [03-picker-min-size.png](03-picker-min-size.png) | 最小 900×600：左侧日历、时间线、列表各自滚动，底部操作栏完整 |
| [04-picker-large.png](04-picker-large.png) | 放大到 1500×1000：时间线列变宽、列表显示更多行 |
| [05-picker-conflict-filter.png](05-picker-conflict-filter.png) | 勾选「仅显示冲突日程」且所选时段空闲：列表显示「所选时段没有冲突日程」 |
| [06-picker-date-only.png](06-picker-date-only.png) | 只选日期模式：时间卡片隐藏、筛选禁用、胶囊提示选择具体时间 |
| [07-picker-date-only-after-click.png](07-picker-date-only-after-click.png) | 只选日期模式点击「合成晨会」块：切到指定时间、时间卡片显示 10:00、确认返回该时间 |
| [08-picker-repeat.png](08-picker-repeat.png) | 重复任务只选时间：无日历/页签、固定系列日期、点击块取开始时间 |

复现命令（从仓库根运行，使用仓库内便携 SDK）：

~~~powershell
$root = (Resolve-Path windows/.tools/dotnet).Path
$env:DOTNET_ROOT = $root
$env:DOTNET_MULTILEVEL_LOOKUP = '0'
& "$root/dotnet.exe" run --project windows/acceptance/2026-12-23/win-picker-interaction/VisualAcceptance.csproj -c Release -p:NuGetAudit=false -- windows/acceptance/2026-12-23/win-picker-interaction
~~~

## 验收检查摘要

- 窗口：可缩放、非 `SizeToContent`、最小尺寸、默认宽高大于旧 786×701、最大化/还原。
- 默认布局：时间线列 ≥ 420、时间线高 ≥ 170、列表高 ≥ 120、日程行高 ≥ 40、时间线与列表不重叠。
- 最小布局：时间线列 ≥ 300、时间线高 ≥ 170、列表高 ≥ 100、行高 ≥ 40、不重叠、确认按钮在窗口内。
- 放大布局：时间线列随窗口变宽。
- 交互：时间线块/列表行/筛选复选框的命中目标就是控件本身；点击块取结束时间；点击行取结束时间；点击时间线空白取 12:00、拖到 12:30；悬停显示 12:00 气泡；筛选切换后列表行数变化并可恢复。
- 只选日期：时间卡片隐藏、筛选禁用且无冲突计数、点击块切模式并应用 10:00、确认返回 10:00。
- 重复任务：无日历/页签、提示可见、确认时间、点击块取 14:00、确认返回固定日期 + 14:00。
- 键盘：时间线块、列表行、操作按钮都是 Tab 停靠点并有可访问名称；筛选是 Tab 停靠点。

## 未验证项

- 未在真实桌面会话抓屏；本验收是离屏 `RenderTargetBitmap` 真实控件渲染，不是真实屏幕截图。未用真实鼠标执行拖动和悬停（命中测试 + 直接调用生产方法验证了目标与逻辑）。
- 未验证真实键盘 Tab 顺序/焦点环观感、DPI/多显示器、窗口拖拽边框、真实最大化时的任务栏行为。
- 未验证真实账号与服务端数据、新建/编辑日程后写回编辑器字段的完整链路（只验证了 `Confirm()` 返回值）。
- 未发布安装包，未改版本号，未提交/推送。
