# Windows 开发日志

记录 Windows 原生客户端每次功能、修复和验收所解决的问题、采用的方法与验证方式。按时间倒序维护，新记录追加在最上方；只维护本端，不替 Web/Android 补写。

## 2026-12-30 · 时间带整体拖动、实时时间标签与提醒渠道开关

- 源码提交 `2febc01`（main，基线 `a8318cb`），未发布、未改版本号。
- 时间带：`ScheduleTimePickerView` 的蓝色时间带改为持久元素，拖动带体可整体上下移动并保持时长；`ScheduleAvailability.MoveBand` 负责 5 分钟吸附、范围钳制与抓取偏移；带体上方/下方右侧新增实时 `HH:mm` 标签，拖动边缘或带体时同步更新。上下边缘手柄仍优先于带体。
- 提醒：`EventData`/`CalendarEventPayload` 新增 `ReminderPhoneEnabled`/`ReminderWindowsEnabled`（默认 true）；`ReminderPlanner.Due` 跳过 Windows 渠道关闭的事件；`ScheduleEditor` 新增「手机提醒」「WinApp 提醒」开关并随保存写入 payload；`IdeasPage` 草稿保留字段。
- 开关：`App.xaml` 的 `ScheduleChoice` 由勾选芯片改为滑动开关（轨道+滑块+标签），并应用到跳过周末、仅工作时段、重复星期、提醒时间与提醒渠道；开关只改本地表单状态，保存时持久化。
- 验证：Release 构建 0 错误（3 个既有警告）；NativeChecks **786 项通过**；WPF 合成验收 **88 项通过**（含带体拖动、实时标签、未保存确认）。未做真实鼠标带体拖动与真实 WPF 开关截图；未做真实服务端联调。

## 2026-12-29 · 发布 Windows 1.7.3

- 源码提交 `546d0ee`（main），Tag `windows-v1.7.3-20261229-01`，版本 `1.7.3`。包含时间选择器按编辑所在显示器置顶、蓝色时间带置顶与上下边缘拖拽、新建日程时间重叠自动保存并提示。
- 验证：Release 构建 0 错误（3 个既有警告）；NativeChecks **763 项通过**；WPF 合成验收 **68 项通过**；Velopack 1.7.3 打包成功，更新清单 RSA 验签通过，完整包 SHA-256 与清单一致；R2 上传 EXE/MSI/完整包/清单/签名并校验；GitHub Release `windows-v1.7.3-20261229-01` 上传 EXE/ZIP；下载页显示 1.7.3，`/download/windows/installer` 302 指向 R2；安装程序未做 Authenticode 签名（`signing.status=pending`）。
- 清理：R2/GitHub/本地移除 1.7.0、1.7.1 安装资产，保留 1.7.2/1.7.3；Tag 与版本记录保留。
- 校验值：EXE `8A25B7CC…A1B5D`、MSI `8A6EAC2A…32B68`、完整包 `E056754D…52E1C`。

## 2026-12-29 · 新建日程时间重叠改为自动保存并提示

- 基线 `157c007`（工作树含时间选择器与随身日程的未提交改动，未触碰无关文件），未提交、未推送。
- 问题：首次创建日程遇到时间重叠时，`ScheduleEditor` 仍弹出「时间冲突 / 仍然保存 / 返回修改」二次确认；用户要求三端统一去掉该确认，直接保存后用弹窗/提示告知重叠。
- 方法：
  - `Pages/Schedule/ScheduleEditor.cs` 保存流程在 `Repository.CanConfirmOverlap(rejected)` 时不再调用 `Confirm`，直接 `await Repository.ConfirmOverlapAsync(rejected)` 并重新读取 `FailedSyncItem(entity)`；确认成功继续关闭编辑器，失败仍保留错误提示。
  - `Services/WorkspaceRepository.cs` 的 `EditOverlapSaved` 通知扩展到 `create` 与 `edit`：新建文案「新建的日程与「…」有所重叠。」，修改文案保持「修改后的日程与「…」有所重叠。」；失败状态文案去掉「确认重叠」。后台 `FlushSyncAsync` 的 409 自动确认分支也从仅 `edit` 扩展到 `create`/`edit`，离线或排队的新建日程在同步时自动用同一操作 ID 重放 `confirm_overlap=true`，成功后发通知，不再留下需手动确认的失败项。
  - `Pages/Schedule/IdeasPage.cs` 移除单独的「确认重叠并重试」按钮，统一为「重试」；遇到可确认重叠的失败项时自动调用 `ConfirmOverlapAsync`，不再二次确认。
  - 服务端契约不变：仍以 `confirm_overlap=false` 返回 409 与冲突标题，客户端用同一操作 ID 自动重放 `confirm_overlap=true`。
- 验证：Release 构建 0 错误（3 个既有警告）；NativeChecks **763 项通过**（新增检查覆盖：后台 flush 自动确认新建重叠、同一操作 ID 重放、事件只保存一次、新建/修改通知文案、持续 409 停止重试、旧失败项仍可手动重试）；时间选择器真实 WPF 合成验收 **68 项通过**。未做真实桌面点击验证 Toast 时序；未发布、未改版本号。

## 2026-12-29 · 时间选择器弹窗置顶与拖拽时间带上下边缘

- 基线 `48b5003`（实际工作树在 `157c007` 上，含无关的随身日程改动，未触碰），未提交、未推送。
- 问题：添加日程的「开始时间」弹窗用 `CenterOwner` 定位，顶部可能超出屏幕或被裁切；双屏时选择器按主屏工作区定位，编辑弹窗在副屏时会跑到主屏；右侧蓝色选中时间带被重叠日程块盖住、不可拖拽，无法直接调整日程起止；选择器只返回单个时间，编辑器每次只能写开始或结束一个字段。
- 方法：
  - `Controls/ScheduleTimePickerView.cs` 窗口改为 `WindowStartupLocation = Manual`，按实际 `dialogOwner`（编辑弹窗，缺省为主窗口）所在显示器的物理工作区定位：`Top = workArea.Top + 8`、水平居中；`SourceInitialized` 时用 `SetWindowPos` 按物理像素落到该显示器，避免混合 DPI 下 WPF `Left/Top` 的坐标歧义。`Desktop/NativeWindowPlacement.cs` 新增 `WorkAreaForWindow`、`DpiScaleForWindow`、`PlaceWindow`，`Desktop/DesktopWindowBounds.cs` 新增 `TopCentered`。保留默认 1320×920（按工作区裁剪）、最小 900×600（重复任务 780×600）、`CanResizeWithGrip`、最大化/还原与 `ShowDialog`/`Pick` 行为。
  - 时间线新增独立 `bandHandles` 画布，位于事件块与透明命中面之上；蓝色时间带先加入该画布，上下手柄后加入，因此时间带始终盖在重叠日程块之上，手柄又位于时间带之上。蓝色时间带上下边缘各加 8px 透明手柄（36×4 蓝色握把），`Cursor = Cursors.SizeNS`、`IsHitTestVisible = true`、`AutomationProperties.Name` 与 tooltip 为「拖动调整开始时间」「拖动调整结束时间」。手柄在 `RefreshTimeline` 重建时只重新定位、不重建元素，拖拽中的鼠标捕获不丢失。
  - `Services/ScheduleAvailability.cs` 新增 `MinBandMinutes = 15`、`SnapTime` 与 `DragBand`：上边缘只改开始、下边缘只改结束，5 分钟吸附，两条边至少间隔 15 分钟，被拖动的边限制在当天与当前时间线范围内，另一条边不变；`TimelineTime` 复用 `SnapTime`。
  - 拖拽时 `ApplyBand` 更新 `bandStart`/`bandEnd` 与 `windowStart`/`windowEnd`，主时间框跟随当前选择器对应的边（开始选择器跟开始、结束选择器跟结束），并实时刷新蓝色带、选中摘要（改为 `HH:mm–HH:mm` 范围）、冲突/空闲胶囊、冲突筛选计数与日程列表；`RefreshAvailability`/`RefreshTimeline` 重建时优先使用 `bandStart`/`bandEnd`，改时间框、改日期、切模式、点时间线/日程块、点「当前时间」会清空拖拽范围。
  - `Services/ScheduleTime.cs` 扩展 `ScheduleTimeChoice(DateTime Value, bool DateOnly, DateTime? RangeStart = null, DateTime? RangeEnd = null)`，旧构造与 `Value`/`DateOnly` 兼容；新增 `ScheduleTime.Range` 纯投影（普通日程保留时间带日期，重复任务映射到系列开始日）。`Confirm` 在时间模式返回当前时间带起止，只选日期模式返回空范围。
  - `Pages/Schedule/ScheduleEditor.cs` 新增 `ApplyTimeRange`，`TimeInput` 在范围存在时同时写入 `start.Text`/`end.Text`（`yyyy-MM-dd HH:mm`），覆盖 `existing == null` 的自动结束时间；重复任务仍走 `SyncRepeatDates` 同日约束，`SyncWeekend`/`UncheckOutsideWorkday`/`MarkDirty` 继续执行；`NoteEditor`/`AgendaPage` 忽略范围、继续使用 `Value`。
  - `AwesomeInterview.NativeChecks/ScheduleBandDragChecks.cs` 新增 25 项纯逻辑检查（`ScheduleTimeChoice` 范围、`ScheduleTime.Range`、5 分钟吸附、15 分钟最小间隔、时间线/当天边界、非法/越界/折叠防御），`Program.cs` 注册。
  - `windows/acceptance/2026-12-24/win-timepicker-top-drag/` 新增真实 WPF 控件离屏合成验收与 7 张截图，README 记录环境、合成数据、截图、验证结论与未验证项。
- 验证：Release 构建 0 错误（3 个既有警告）；NativeChecks **759 项通过**（基线 734，新增 25 项）；真实 WPF 控件离屏合成验收 **68 项通过**，覆盖窗口位于主屏工作区顶部 `(300, 8)`、双屏时选择器按副屏编辑弹窗 owner 完整落在副屏工作区（2560×1440 @150%）顶部并水平居中、蓝色时间带位于事件块之上且在手柄之下、上下手柄存在/命中/位于透明表面之上、拖拽上/下边缘后 `windowStart`/`windowEnd`/时间框/摘要/空闲胶囊/蓝色带同步、重建后范围保留、5 分钟吸附、15 分钟最小间隔、时间线边界、开始/结束选择器 `Confirm` 范围、只选日期隐藏手柄且无范围、重复任务固定系列日期、真实模态 `ShowDialog` 返回拖拽范围、`ApplyTimeRange` 写回编辑器起止字段（含编辑已有日程）、关闭脏编辑器时真实「未保存的日程」确认由验收点击「放弃修改」后关闭。截图与复现命令见 [验收记录](../windows/acceptance/2026-12-24/win-timepicker-top-drag/README.md)。
- 未验证：真实桌面抓屏与真实鼠标按下/移动/松开（用命中测试 + 直接调用生产 `UpdateBandFromPointer` 验证目标与逻辑，`ShowDialog` 用真实模态循环验证）、真实键盘 Tab 顺序/焦点环、窗口拖拽边框与真实最大化任务栏行为、真实账号与服务端保存链路；双屏只在当前 1920×1080 @100% + 2560×1440 @150% 布局上实测，未覆盖副屏在右侧/上方、三屏或其它缩放组合；工作区小于最小窗口尺寸时最小尺寸优先，可能超出工作区；未发布、未改版本号。
- 已知行为：时间模式下 `Confirm` 总是返回当前时间带，因此编辑已有日程时通过选择器选新的开始/结束时间也会按时间带同时写入另一条边（时间带默认围绕所选时间 1 小时）；拖拽上下边缘可显式调整两条边。若需保留非拖拽选时的另一条边，需后续单独调整。

## 2026-12-28 · 统计看板平滑曲线与置顶

- 基线 `efb58f3`，关联提交：`2ef341b`。
- 问题：统计看板折线角度尖锐；统计看板位于设置「账号」分类最底部、账号页账号信息之后，用户要求移到顶部。
- 方法：
  - `Services/StatsChartGeometry.cs` 新增 `StatsCurveSegment`、`Curve` 与 `CurveGeometry`：单调三次 Hermite（Fritsch-Carlson 切线限制）转三次贝塞尔，曲线经过每个数据点；控制点按绘图区上下界钳制，保证曲线 y 值不越出绘图区；1 点不生成曲线段、2 点一条直线型平滑段、空数据无曲线、全 0 为基线水平曲线。
  - `Controls/StatsChart.cs` 的 `StatsPlot.OnRender` 改用 `CurveGeometry` + `DrawGeometry` 绘制平滑曲线，保留数据点、图例、坐标轴、日期标签、合计与范围；不引入外部图表库。
  - `Pages/StatsDashboard.cs` 的 `Add` 返回区块 `StackPanel`；加载中/失败/离线/未登录/会话过期提示与重试逻辑不变。
  - `Pages/SettingsPage.cs`「账号」分类把统计看板移到标题之后、账号资料/登录表单之前（未登录/会话过期、资料加载中、已登录三条路径）；`Pages/AccountPage.cs` 已登录视图与登录表单视图都把统计卡片移到账号信息/登录表单之前。
  - `AwesomeInterview.NativeChecks/StatsDashboardChecks.cs` 新增 12 项平滑曲线检查（段数、经过数据点、控制点范围、点间弯曲、贝塞尔命令、几何边界、全 0、空/单点、两点、尖峰）。
  - `windows/acceptance/2026-12-24/win-stats-dashboard/Program.cs` 新增真实 `SettingsPage`/`AccountPage` 置顶检查与 9 张页面截图，重新生成原有图表/区块截图；README 更新。
- 验证：Release 构建 0 错误（3 个既有警告）；NativeChecks **734 项通过**（基线 722，新增 12 项）；真实 WPF 控件离屏合成验收 **49 项通过**（基线 39，新增 10 项页面置顶检查），覆盖平滑曲线、640/420px、空/全 0/单日、加载中/失败/离线/未登录/会话过期，以及设置「账号」与账号页（已登录/登录表单/会话过期）统计看板位于顶部。截图与复现命令见 [验收记录](../windows/acceptance/2026-12-24/win-stats-dashboard/README.md)。
- 未验证：服务端统计路由本机仍无，未做真实 HTTP 联调；未真实桌面抓屏/鼠标键盘/DPI/多显示器/真实账号；页面置顶检查使用合成 `MainWindow` 外壳，未渲染完整主窗口侧栏与页面标题；未发布、未改版本号。

## 2026-12-24 · 统计看板（每日完成/未完成/过期未完成/新建折线图）

- 基线 `f48820e`，关联提交：`558f935`。
- 需求：三端在「个人设置/我的」新增统计看板；Windows 在账号页与设置「账号」分类展示最近 30 天每日完成、未完成、过期未完成、新建四条折线。
- 方法：
  - 新增 `Services/DailyStats.cs`（`DailyStats`/`DailyStatsRange`/`DailyStatsDay`/`DailyStatsTotals`，`Wire.Json` snake_case 反序列化，字段缺失回退空/0）与 `Services/StatsChartGeometry.cs`（四条固定序列、每天一点、全局最大值缩放、全 0 保持 1、最多 6 个 `MM-dd` 日期标签、整数 Y 轴刻度、空响应 `HasData=false`）。
  - 新增 `Controls/StatsChart.cs`：`StatsChart`（图例 `WrapPanel`、`StatsPlot` 自绘网格/坐标轴/日期标签/四条折线与数据点、合计、范围/时区、空数据提示、`AutomationProperties.Name` 汇总），宽度随容器伸缩、高度 220，不引入外部图表库。
  - 新增 `Pages/StatsDashboard.cs`：账号页与设置页复用的「统计看板」区块；`Repository.Api.GetAsync<DailyStats>("api/mobile/v1/stats/daily?days=30")` 异步加载，先显示「正在加载统计…」，失败/离线/未登录/会话过期分别给出提示与重试，加载后校验页面与账号未切换。
  - `Pages/AccountPage.cs` 已登录视图与登录表单视图、`Pages/SettingsPage.cs`「账号」分类三条路径均加入同一区块；未改现有账号/登录/退出/设置逻辑。
- 验证：Release 构建 0 错误（3 个既有警告）；NativeChecks **722 项通过**（基线 683，新增 39 项 `StatsDashboardChecks`）；真实 WPF 控件离屏合成验收 **39 项通过**，覆盖四条折线/图例/合计/日期标签/最大值缩放、640/420px 响应式、空数据/全 0/单日、加载中不阻塞、请求路径 `GET /api/mobile/v1/stats/daily?days=30`、失败/离线/未登录/会话过期提示。截图与复现命令见 [验收记录](../windows/acceptance/2026-12-24/win-stats-dashboard/README.md)。
- 未验证：服务端统计路由由同批 Web 线实现，本机当前服务端尚无该路由，未做真实 HTTP 联调；Windows 沿用 `NativeApi` 会话 Cookie，未单独验证 Bearer；未真实桌面抓屏/鼠标键盘/DPI/多显示器/真实账号；未渲染完整账号页与设置页外壳；未发布、未改版本号。

## 2026-12-24 · 发布 1.7.1

- 源码提交 `d1da09c`，Tag `windows-v1.7.1-20261224-02`，版本 `1.7.1`。包含液态玻璃“玻璃色调”横排三按钮、液态玻璃保持默认关闭文字自适应（回退 `fd02e8e`）、日视图重叠日程按优先级排列列。
- 验证：Release 构建 0 错误（3 个既有警告）；NativeChecks **683 项通过**；Velopack 1.7.1 构建成功；R2 上传 EXE/MSI/完整包/清单/签名并校验；GitHub Release 上传 EXE/ZIP；下载页显示 1.7.1，`/download/windows/installer` 302 指向 R2；更新清单 RSA 验签通过，安装程序未做 Authenticode 签名（`signing.status=pending`）。
- 清理：R2/GitHub/本地移除 1.6.13 安装资产，保留 1.7.0/1.7.1。
- 校验值：EXE `3EFED03C…5B3B`、MSI `9E033A8D…5DCE`、完整包 `ABC101CA…3015`。

## 2026-12-24 · 回退液态玻璃默认开启文字自适应

- 用户确认：液态玻璃默认不开启文字自适应；上一提交 `fd02e8e` 把液态玻璃默认改为开启是理解错误，已回退。
- 回退：`liquid-glass.json` 恢复 `AdaptiveText: false`；`PortableStyle.UsesAdaptiveText` 恢复 `AdaptiveText ?? !IsLiquidGlass`（液态玻璃默认关闭，其他风格默认开启）；移除 1.7.0 液态玻璃预设到开启的迁移；恢复 `PortableAppearancePresetChecks` 与验收记录。
- 验证：Release 构建 0 错误（3 个既有警告）；NativeChecks **683 项通过**。
- 未验证：真实桌面复杂文字背景截图/鼠标交互；未发布、未改版本号。
- 关联提交：`d1da09c`。

## 2026-12-24 · 液态玻璃「玻璃色调」改为横排三个按钮

- 基线 `67775d3`，未提交、未推送。
- 问题：随身日程「外观」面板与「设置与版本 → 桌面行为 → 随身日程外观」里的「玻璃色调」是下拉框（默认显示「柔光浅色」）。三个色调是并列单选，下拉框多一次点击、看不出有几个选项，用户反馈太丑。
- 方法：`Desktop/PortableAppearanceEditor.cs` 的 `AddPortableLiquidToneControl` 把 `ComboBox` 换成横排三个 `RadioButton`（值仍为 `light` / `dark` / `natural`）。行改为 `Grid`：标签占 `Auto` 列，三个按钮各占一列 `*`，等宽横排、不换行；选中为蓝色主按钮（`#285DDD` 底、白字），未选中为白底 `#DCE3ED` 边框次要按钮；按钮模板补齐悬停、按下、键盘焦点（选中时深蓝边框）与禁用态。点击写入 `SurfaceTone`、保存偏好并 `ApplyPortableAppearance()`，保存失败回滚，重复点击已选中色调保持选中；非液态玻璃样式仍隐藏整行。无障碍：同一父级单选组、Tab 停靠、方向键切换，`AutomationProperties.Name` 为「玻璃色调：柔光浅色 / 深色 / 自然透色」，选中项 `ItemStatus` 为「当前色调」。未改液态玻璃其他光学参数、文字自适应开关、预设切换与保存/读取逻辑。
- 验证：Release 构建 0 错误（3 个既有警告）；NativeChecks **683 项通过**（与基线相同）；真实 WPF 控件离屏合成验收 **60 项通过**，覆盖三个按钮/无下拉框、默认与切换选中态、偏好与磁盘 JSON 同步、`ApplyPortableAppearance` 触发、其他光学参数与文字自适应不变、无障碍名称与 Tab 停靠、620px 默认面板 / 420px 最窄随身日程窗口 / 640px 设置页下等宽横排不溢出、非液态玻璃隐藏整行。截图与复现命令见 [验收记录](../windows/acceptance/2026-12-24/win-liquid-tone-buttons/README.md)。
- 未验证：真实桌面抓屏与真实鼠标点击/键盘 Tab 与方向键焦点环（用生产 `OnClick` 路径、命中布局与 `Focusable`/`IsTabStop` 验证）、DPI/多显示器、真实透明液态玻璃窗口上的面板观感、真实账号与本地设置目录；本次为离屏真实控件渲染，不是真实屏幕截图。未发布、未改版本号。
- 关联提交：`02ad30f`。
## 2026-12-24 · 高优先级日程在重叠时保持左侧

- 问题：日视图时间线中，较晚开始的高优先级日程（如 14:00 优先级 29）被排到较早开始的低优先级日程（08:00 优先级 18）右侧。
- 方法：`CalendarTimelineLayout.Pack` 保留按开始时间的贪心列复用，随后按每列最高 effective priority 降序、最早开始时间升序重排列；高优先级列排到左侧，非重叠日程仍复用列。新增 NativeChecks 用例 `a later high-priority event stays left of an overlapping lower-priority event`。
- 验证：Release 构建 0 错误（3 个既有警告）；NativeChecks **683 项通过**（基线 682，新增 1 项）。
- 未验证：真实桌面截图/鼠标交互；未发布、未改版本号。
- 关联提交：`09251ec`。

## 2026-12-24 · 发布 1.7.0

- 源码提交 `0614938`，Tag `windows-v1.7.0-20261224-01`，版本 `1.7.0`。包含液态玻璃外观、文字自适应拆分、我的面试默认页/列表整理、时间选择器交互/缩放、重复任务只选时间/软删除、设置页分类切换/圆形滑块/快捷详情图片等。
- 验证：Release 构建 0 错误（3 个既有警告）；NativeChecks **682 项通过**；Velopack 1.7.0 构建成功；R2 上传 EXE/MSI/完整包/清单/签名并校验；GitHub Release 上传 EXE/ZIP；下载页显示 1.7.0，`/download/windows/installer` 302 指向 R2；更新清单 RSA 验签通过，安装程序未做 Authenticode 签名（`signing.status=pending`）。
- 清理：R2/GitHub/本地移除 1.6.12 安装资产，保留 1.6.13/1.7.0。
- 校验值：EXE `C23F0167…3668`、MSI `6C15A6BF…0A77`、完整包 `D2D1BFEB…B6E2`。

## 2026-12-24 · 液态玻璃外观与文字自适应拆分

- 关联提交：`3f375da`、`4297963`、`3059123`、`b2ec325`、`6ecc2f3`、`e100a2a`、`0614938`（基线 `bbc3923`）。
- 新增独立 `liquid-glass` 外观预设与整窗液态玻璃光学材质：背景柔化、折射、方向高光、浅色/深色/自然色调；高密度背景采样与有界反解；静止缓存与整窗玻璃柔化/透明度校准。
- 文字自适应变色拆分：`Style.AdaptiveText` 可空布尔，省略时旧风格继续启用，液态玻璃默认关闭；外观面板/随身日程偏好可独立开关；关闭后使用固定前景色并停止后台读屏采样；旧内置液态玻璃样式与缓存精确迁移。
- 验证：Release 构建 0 错误（3 个既有警告）；NativeChecks **682 项通过**；真实桌面液态玻璃验收（暖色/蓝天/白底文字/深色代码/花卉缩放/第二显示器/鼠标穿透/静止纹理/旧风格切换）与文字模块组合验收（固定文字/自适应开关/深色色调/外观面板/局部磨砂/实色）通过；截图见 [液态玻璃验收](../windows/acceptance/2026-12-24/portable-liquid-glass/README.md) 与 [文字模块验收](../windows/acceptance/2026-12-24/portable-composable-text/README.md)。
- 未验证：高速视频/真实自然照片/跨显示器边界单窗/数小时长期资源变化、GPU 功耗/显存、高对比度系统模式；透明 WPF 窗口仍有少量未模糊底层透射。

## 2026-12-23 · 时间选择器右侧交互、可缩放窗口与默认尺寸

- 基线 `7c0f4b5`，未提交、未推送。
- 问题：
  - 时间选择器右侧「日程与空闲」点不动。新建日程默认进入「只选日期」模式，点击时间线/日程块只改隐藏的时间下拉框，确认仍按工作时段默认时刻返回；时间线空白区域没有任何点击/拖动处理；只选日期模式下整个工作时段都算冲突，「仅显示冲突日程」勾选后列表不变，看起来就是坏掉的复选框。
  - 窗口 `ResizeMode=NoResize`、`SizeToContent=Height`、宽度固定 786（重复任务 690），右侧卡片固定 320，时间线块只有 17px 高、文字溢出，列表 `MaxHeight=128` 只能看到两行半，无法最大化或拖拽缩放。
- 方法：
  - `Controls/ScheduleTimePickerView.cs` 重做布局与交互：窗口改为 `ResizeMode=CanResizeWithGrip`，`MinWidth=900`（重复任务 780）、`MinHeight=600`，默认 `1320×920` 并按工作区裁剪，去掉 `SizeToContent` 与固定 `MaxHeight`，支持最大化/还原；左侧卡片按比例分配（`0.36*`，最小 360、最大 460；重复任务固定 320）并独立滚动，右侧占剩余宽度；右侧时间线与列表按 `0.58*`/`0.42*` 分配剩余高度并各自滚动，时间线每小时至少 34px，超出可用高度就滚动；左侧底部固定显示「已选 … / 确认后写入「…」」。
  - 时间线加透明命中面：点击或按住拖动按 5 分钟吸附选时间，悬停显示细线与时间气泡；已有日程块仍是 `Button`（Tab/Enter/Space），点击取该日程开始（结束选择器取结束时间）并自动切到「指定时间」；块内容裁剪，短块单行、长块两行。列表行可滚动、点击取开始/结束时间、悬停有底色与描边；冲突筛选在精确时间模式下过滤时间线和列表并即时刷新，只选日期模式下禁用并提示「选择具体时间后可按冲突筛选」，不再留下勾了没反应的复选框。
  - 只选日期模式胶囊显示「选择具体时间查看空闲」，不标冲突、不画时间窗；点击时间线/日程块切到「指定时间」、显示时间卡片、更新确认按钮与副标题，确认返回点中的时间。
  - `Services/ScheduleAvailability.cs` 新增纯投影 `Visible`（冲突过滤、只选日期不过滤）、`TimelineRange`（工作时段 + 当天日程，至少 6 小时）、`TimelineTime`/`TimelineOffset`（像素与时钟时间互转、5 分钟吸附），视图与 NativeChecks 共用。
  - 保留重复任务只选时间（无日历/页签、固定系列日期）、非重复任务日期+时间/只选日期、当前时间、取消/确认、键盘焦点、无障碍名称与已删除系列隐藏。
- 验证：Release 构建 0 错误（3 个既有警告）；NativeChecks **644 项通过**（基线 626，新增 18 项 `SchedulePickerChecks`）；真实 WPF 控件离屏合成验收 **57 项通过**，覆盖窗口可缩放/最大化/最小与放大布局、时间线块/列表行/筛选命中与点击、时间线空白点击与拖动、悬停气泡、只选日期模式点击块切模式并确认、重复任务只选时间；截图与复现命令见 [验收记录](../windows/acceptance/2026-12-23/win-picker-interaction/README.md)。
- 未验证：真实桌面抓屏与真实鼠标拖动/悬停（用命中测试与直接调用生产方法验证）、真实键盘 Tab 顺序与焦点环、DPI/多显示器、拖拽边框与真实最大化任务栏行为、真实账号与服务端数据、写回日程编辑器的完整链路；本次为离屏真实控件渲染，不是真实屏幕截图。未发布、未改版本号。
- 关联提交：`b8c034f`。

## 2026-12-23 · 「我的面试」默认页、面试分组与按钮尺寸

- 基线 `c7c5c59`，未提交、未推送。
- 问题：
  - 左侧「我的面试」默认进入面试列表（标题「我的面试」、我的简历/＋添加面试、搜索筛选、面试卡片），还要再点「我的简历」才看到简历 PDF + 日程时间线 + 面试计划。
  - 列表只按 `Type=="interview" && DeletedAt==null` 过滤，不区分待进行/已结束；全天事件「开题ppt / 2026-12-11 00:00 — 00:00」混在正常面试里。
  - 面试卡片操作按钮与工具栏按钮高度/内边距/字号不一致。
- 方法：
  - `MainWindow` 的「我的面试」导航改为 `interviews.ShowInterviewHome`，默认打开 `ShowResumeAsync` 的简历/日程/面试计划页；页面标题改为「我的面试」，副标题说明简历、日程与面试计划。面试列表保留为次级入口：简历页工具栏加「面试列表」，列表页「我的简历」改为「返回简历」；两页导航高亮仍为「我的面试」。
  - 新增 `Services/InterviewListProjection.cs` 纯投影：`IsAllDayOrZeroDuration` 识别 `all_day`、本地 00:00–00:00 跨日与零时长；`IsFinished` 用 `CompletedAt`/`CancelledAt`/`EndAt <= now`；`Select` 输出待进行/已结束/全天三组，保留标题/岗位/备注搜索、待进行/已结束筛选、已删除隐藏，待进行升序、已结束降序；`WhenText` 统一时间文案。`EventData` 增加只读可选 `AllDay`（对应服务端已有 `all_day`，不改服务端契约与用户数据；Windows 编辑仍不发送 `all_day`，避免把非全天时间误标为全天）。
  - 列表显示汇总计数、分组标题与数量、「已完成」「已取消」标记；全天/零时长记录不删除，放入默认折叠的「全天 / 其他 · N」区并说明通常不是真正的面试；「开题ppt」显示「2026-12-11 · 全天」。时间线把全天事件改为顶部紧凑条，不再画成占满全天的卡片；面试计划把全天事件放入「全天 / 其他」折叠区，并隐藏已删除记录。
  - 新增 `InterviewButton`：列表卡片操作、列表/简历页工具栏、搜索与分页按钮统一高 38、内边距 14/0、字号 13，保留「＋ 添加面试」「＋ 记录面经」蓝色主按钮；面经长标题省略并保留完整提示；筛选框/下拉框同高 38；`DocumentPageViewer` 的上一页/下一页/缩小/放大/适应宽度同步为同尺寸。
  - 保留 `ShowResumeAsync` 的 generation/账号/缓存校验、上传/取消/上一版本/分页预览、离线提示、软删除隐藏与面经关联逻辑。
- 验证：Release 构建 0 错误（3 个既有警告）；NativeChecks **626 项通过**（基线 609，新增 17 项 `InterviewListChecks`）；真实 WPF 控件离屏合成验收 **48 项通过**，覆盖默认入口、简历预览/上一版本、时间线全天条、计划分组、列表待进行/已结束分组、全天/其他展开、筛选/搜索、按钮尺寸；截图与复现命令见 [验收记录](../windows/acceptance/2026-12-23/win-interview-default/README.md)。
- 未验证：真实桌面抓屏/鼠标/键盘焦点、完整主窗口侧栏与真实侧栏点击、DPI/多显示器、托盘/锁屏恢复、真实账号与服务端快照/简历接口、真实 PDF 上传文件对话框、账号切换/会话过期/纯离线、超过 20 条的分页点击；本次为离屏真实控件渲染，不是真实屏幕截图。未发布、未改版本号。
- 关联提交：`42f83ac`。

## 2026-12-23 · 发布 1.6.13

- 源码提交 `1212b53`，Tag `windows-v1.6.13-20261223-03`，版本 `1.6.13`。包含重复任务只选时间、时间选择器重做（右侧日程与空闲预览/冲突筛选）、编辑器底部操作栏、设置页恢复左侧分类切换、圆形滑块、重复任务软删除保留完成记录。
- 验证：Release 构建 0 错误（3 个既有警告）；NativeChecks **609 项通过**；真实 WPF 控件离屏合成验收 29 项通过；Velopack 1.6.13 构建成功；R2 上传 EXE/MSI/完整包/清单/签名并校验；GitHub Release 上传 EXE/ZIP；下载页显示 1.6.13，`/download/windows/installer` 302 指向 R2；更新清单 RSA 验签通过，安装程序未做 Authenticode 签名（`signing.status=pending`）。
- 清理：R2/GitHub/本地移除 1.6.11 安装资产，保留 1.6.12/1.6.13。
- 校验值：EXE `840E9BB1…4793`、MSI `433AD2A9…5F27`、完整包 `87312B2E…BF5D`。

## 2026-12-23 · 时间选择器重做、编辑器操作栏、重复删除保留记录与设置页回退

- 基线 `a6b4965`，未提交、未推送。
- 问题：
  - 重复任务仍能在开始/结束时间选择器里改日期，与「重复系列固定在开始日」冲突。
  - 删除重复任务会连已完成打卡记录一起消失；服务端与 Web/Android 同批改为 `deleted_at` 软删除。
  - 时间选择器只有日历/时间下拉，样式简陋，选时间时看不到当天已有日程与冲突。
  - 日程编辑器在页面模式和弹窗里都把「取消 / 保存日程」固定在右上角，宽屏下离表单很远。
  - 设置页改版后把账号、工作时段、离线、桌面行为、随身日程外观全部堆在右侧单页滚动，信息过密。
  - 透明度滑块使用默认 WPF 方形滑块，与设置页风格不协调。
- 方法：
  - `Controls/ScheduleTimePicker.cs` 拆为入口与 `Controls/ScheduleTimePickerView.cs`；`Pick` 增加可选 `timeOnly` / `fixedDate`，旧调用方参数不变。重复任务时隐藏日历与「只选日期 / 指定时间」页签，只保留时间输入，日期固定为系列开始日。`ScheduleEditor` 在重复开关切换时更新按钮文案、无障碍名称与提示，并把结束日期归一到开始日、保证结束晚于开始；非重复任务仍可选日期+时间或只选日期。
  - 新选择器改为左侧日期/时间卡片 + 右侧「日程与空闲」卡片：日历、时间下拉、分段页签；右侧显示所选日期已有日程的时间线、空闲/冲突状态、当天日程列表和「仅显示冲突日程」筛选，点击时间线或列表中的日程可把时间设为该日程开始（结束选择器取结束时间）。`Services/ScheduleAvailability.cs` 提供隐藏已删除系列、冲突判断与空闲分钟数的纯投影。
  - `EventData` 增加可选 `DeletedAt`（`deleted_at`）。重复系列删除在 `ProjectEventCommand` 与 `ApplyEventAck` 中改为本地软删除并保留 `RepeatCompletions` / `RepeatCompletionNotes`；普通日程仍立即移除。`ReceiptValidation` 同时接受 `deleted_id` 与带 `deleted_at` 的事件回执，回执不完整时保留队列。日/周/月/议程/随身日程、提醒、面试列表、点子关联与 `CalendarProjection.EventsForDay` 默认隐藏已删除事件；`AgendaPage` 的「今日已完成」用 `includeDeleted` 保留已完成 occurrence 并标注「系列已删除」；`ScheduleDetail` 对已删除系列禁用编辑/完成/删除并提示历史保留；随身日程打卡与详情菜单同步处理。
  - `ScheduleEditor` 的取消/保存改为表单底部操作栏：页面模式随表单滚动，弹窗模式固定在弹窗底部；保存校验、快捷键与焦点逻辑不变。
  - `SettingsPage` 恢复「左侧点击分类，右侧只显示该分类」的上一版交互，保留账号只读/编辑、退出登录、离线与同步、存储行为、关于与版本与随身日程外观等新功能；移除单页滚动与滚动高亮代码。
  - `App.xaml` 增加全局 `Slider` 模板：6px 圆角轨道、蓝色已选段、18px 圆形滑块（白底蓝色描边 + 中心圆点）、悬停/拖动/键盘焦点/禁用态；透明度滑块行间距与字号同步调整，数值与保存逻辑不变。
- 验证：使用仓库内便携 SDK 10.0.403 构建 NativeDemo Release 0 错误（3 个既有警告）；`dotnet run --project windows/AwesomeInterview.NativeChecks/AwesomeInterview.NativeChecks.csproj -c Release` **609 项通过**（基线 592，新增 17 项 `ScheduleSoftDeleteChecks`）。真实 WPF 控件离屏合成验收 29 项通过：重复任务无日历/无只选日期、固定系列日期、右侧 3 项日程与 1 项冲突、空闲状态与冲突筛选、非重复日期+时间与只选日期、切换日期预览联动、1140/700px 弹窗底部操作栏、全屏编辑器首屏无右上角按钮与滚动到底部操作栏、已删除重复系列只在「今日已完成」保留并标注、设置页账号/桌面行为分类切换、滑块圆形 thumb。截图与复现命令见 [验收记录](../windows/acceptance/2026-12-23/win-picker-editor/README.md)。
- 服务端契约依赖：`deleted_at` 与重复删除软删除由同批 Web/Server 改动提供（`PersonalEvent.deleted_at`、`delete_event` 对重复系列写 `deleted_at`、snapshot 仍返回该行）。Windows 端同时兼容旧 `deleted_id` 回执与新 `event.deleted_at` 回执；若服务端仍是旧版本（重复删除直接删行），本地先软删除保留历史，但下一次快照会因服务端不再返回该行而丢失历史，需服务端契约一起上线。
- 未验证：真实桌面会话抓屏、真实鼠标拖动滑块/点击时间线/键盘焦点顺序、DPI/多显示器、托盘/锁屏恢复、真实账号与服务端删除/快照/账号切换/会话过期；本次为离屏真实控件渲染，不是真实屏幕截图。未发布、未改版本号。
- 关联提交：`1212b53`。

## 2026-12-23 · 快捷详情备注图片加载

- 基线 `0e31076`（Windows 1.6.12），未提交、未推送。
- 问题：主窗口右侧快捷详情面板的备注图片一直停在「正在加载图片…」，「完整备注」窗口正常。根因：`ScheduleNoteView.AddNoteContent` 只订阅 `dialog.Loaded`；完整备注窗口在内容构建后才显示，`Loaded` 会触发；快捷详情传入的是已加载的主窗口，`Loaded` 不会再触发，图片请求从未开始。
- 方法：新增 `Controls/NoteImageLoadTrigger.cs`，`WhenLoaded(Window, Func<Task>)` 在 `dialog.IsLoaded` 为 true 时立即启动，否则订阅一次 `Loaded` 并退订，保证每个图片只启动一次；`ScheduleNoteView.AddNoteContent` 改用该辅助方法，保留账号/Repository 校验、取消、错误文案、点击放大、`note_image/image_render` 测量与 `Complete()/Fail()`。完整备注窗口行为不变。
- 验证：Release 构建 0 错误（3 个既有警告）；NativeChecks **592 项通过**（基线 587，新增 5 项 `NoteImageLoadTriggerChecks`：未加载窗口等待 `Loaded`、只启动一次、已加载窗口立即启动）。真实 WPF 控件合成验收 8 项通过：快捷详情宿主窗口先 `Show()` 再调用生产 `AddNoteContent`，请求挂起时显示「正在加载图片…」，放行后显示 320×180 合成图片；完整备注窗口 `Show()` 前不发起请求，`Show()` 后正常显示。同一验收在基线行为上复现快捷详情 5 秒未发起请求并超时失败。截图与复现命令见 [验收记录](../windows/acceptance/2026-12-23/quick-detail-note-image/README.md)。
- 未验证：真实桌面会话/真实账号抓屏、真实鼠标点击放大、DPI/多显示器、托盘/锁屏恢复、真实服务端图片下载与账号切换；未发布、未改版本号。

## 2026-12-23 · 发布 1.6.12

- 源码提交 `949e090`，Tag `windows-v1.6.12-20261223-02`，版本 `1.6.12`。包含随身日程自适应前景色（背景色谱/字形采样、主题/互补/中性/黑白/历史色候选、低对比度立即切换、安全亮度包络动画）、无底片风格时间网格与当前时间线避让文字墨迹、当前时间等文本接入自适应前景色。
- 验证：Release 构建 0 错误（3 个既有警告）；NativeChecks **587 项通过**；Velopack 1.6.12 构建成功；R2 上传 EXE/MSI/完整包/清单/签名并校验；GitHub Release 上传 EXE/ZIP；下载页显示 1.6.12，`/download/windows/installer` 302 指向 R2；更新清单 RSA 验签通过，安装程序未做 Authenticode 签名（`signing.status=pending`）。
- 清理：R2/GitHub/本地移除 1.6.10 安装资产，保留 1.6.11/1.6.12。
- 校验值：EXE `A8EB5C52…ECA3`、MSI `FB4AC186…0B3E`、完整包 `17565771…5C34`。

## 2026-12-23 · 随身日程自适应前景色与网格避让

- 基线 be276d4。新增 PortableColorAnalysis 背景色谱，独立计算实际相对亮度、OKLCH 色相色度、复杂度与置信度。多候选综合评分以 4.5 为硬阈值，主题语义、低彩度互补、中性、黑白及历史色参与，严格沿用每字形既有采样点。缓存有界。
- 历史状态对称参考上一帧相邻字形，高低极性过渡仅在全样本亮度包络安全时动画。已存在低对比度且有合格替代色时立即切换。原 450ms、1→2 秒退避、revision、采样轮次和玻璃材质保持。
- 无底片模式按字形真实墨迹边界外扩 1.25 DIP 避让网格及时间线。时钟文字接入自适应前景色并保留强调色语义。
- Release 构建通过，587 项 NativeChecks 通过。引擎 15 组合成背景最低值平均 5.191→6.604、4.5 达标 10→11、7.0 达标 3→7、描边 5→4、单字形决策中位 4.452→8.230μs、预热分配 0B→0B。实际两块显示器 96/144 DPI 隐藏 WPF 控件字形采样坐标有效。真实 WPF 前后效果、复现命令、参数及验收边界见 [验收报告](../windows/acceptance/2026-12-23/portable-adaptive-foreground/README.md)。未执行真实桌面视频、系统高对比度切换或跨屏拖拽，未正式发版。

## 2026-12-23 · 发布 1.6.11

- 源码提交 `ef7ce48`，Tag `windows-v1.6.11-20261223-01`，版本 `1.6.11`。包含 12-18 离线模式/待办离线队列、随身日程清单/打卡场景与设置页改版，以及 12-21/22 期限颜色、默认开始提醒、期限紧迫度图例、统一期限配色/重复任务右置、自动优先级 21–30。
- 验证：Velopack 1.6.11 构建成功；R2 上传 EXE/MSI/完整包/清单/签名并校验；GitHub Release 上传 EXE/ZIP；下载页显示 1.6.11，`/download/windows/installer` 302 指向 R2；更新清单 RSA 验签通过，安装程序未做 Authenticode 签名（`signing.status=pending`）。
- 清理：R2/GitHub/本地移除 1.6.9 安装资产，保留 1.6.10/1.6.11。
- 校验值：EXE `B87B07A7…EF35`、MSI `D23E98F2…FD77`、完整包 `152B2E3B…F532`。

## 2026-12-18 · 性能监控节点映射补齐

- 解决的问题：Windows 客户端 `NativeApi.Node` 未覆盖 `sync/version`、`sync/events`、`bagu/*`、`todo-sync/*`、`speech/transcribe`、`workspace/experiences/*` 等路径，相关请求落入 `mobile`，与服务端节点分组不一致。
- 方法：`NativeApi.Node` 补齐上述映射；`todo-sync` 从 `calendar` 拆为 `todo_sync`；`workspace/experiences/*` 区分 `draft`/`pdf`/`experience_write`；`bagu/*` 区分列表/详情/收藏/笔记/复习；`sync/events` 映射 `mobile_stream`，`sync/version` 映射 `mobile_version`。
- 验证：Release 构建 0 错误（3 个既有警告）；NativeChecks 511 项通过。未做真实桌面运行验证。
- 关联提交：`2bb5044`。

## 2026-12-18 · 随身日程清单/打卡场景、纯离线模式与设置页改版

- 关联提交：`a1e6e79`、`14386af`、`7b1df4a`、`a085af5`、`d300dc3`（基线 `ebc439e`，Windows 1.6.10）。
- 解决：悬浮日程只有时间表和「当日任务」两种视图，缺少小红书式极简清单/周打卡；没有纯离线模式开关，独立待办不能离线保存；设置页「空闲后自动鼠标穿透」下拉显示 `{ Seconds = 10, Label = 10 秒 }` 记录字符串；用户名默认可直接编辑、缺少退出登录；设置页左侧分类切换整个右侧页面而不是平滑滚动。
- 方法：
  - 随身日程增加「时间表 / 今日清单 / 本周打卡」场景：今日清单合并当日日程与当日到期独立待办，勾选事件走 `CompleteEventQueuedAsync`，待办走 `CompleteTodoAsync`，支持内联新增今日待办；本周打卡按周一至周日展开活跃重复日程的 occurrence，按 `RepeatCompletions` 显示完成点，仅过去和今天可切换，未来禁用；场景写入 `DesktopPreferences.PortableScene`，`PortableFocus` 只对时间表执行 2.5 秒返回，`PortablePresentation` 缓存键纳入场景与待办/周数据。
  - 新增 `minimal-dark.json`（极简深色）内置预设；`PortableFillColor`/`PortableInkColor`、工具与解锁按钮、窗口外框按深色语义映射；设置页和浮窗外观面板在深色预设下不显示会清空 `SectionColor` 的浅色配色。新增 `PortableSceneProjection` 纯投影与 NativeChecks 场景用例。
  - 纯离线模式：`OfflineNetwork` 进程级门禁 + `WorkspaceRepository.OfflineMode/ConfigureOfflineMode/SetOfflineModeAsync`；离线启动只读 connection/snapshot/outbox，不验证会话、不拉快照、不补传；`NativeApi`、SSE、遥测、更新检查/下载、独立待办等门禁；关闭离线后重新校验会话、全量同步、重置退避并补传。独立待办接入 `POST /api/mobile/v1/todo-sync/{operation_id}`，新增 `ConfirmedTodos`、确定性 ID 与回执校验，旧 outbox 兼容；备注图片冷启动允许读已缓存文件，未命中离线 503 不发网。设置页新增「离线与同步」分区与开关，开启前需登录缓存，提示多端同步/面经/解析/上传/更新需关闭离线并联网；侧栏与状态栏显示「纯离线模式 · 本机缓存」。
  - 设置页改为左侧固定导航 + 右侧单页滚动，点击平滑滚动并同步高亮；「账号」用户名默认只读，右侧「编辑」进入编辑态并显示保存/取消；补「退出登录」（有未同步草稿时确认，离线时也可退出）；修复空闲穿透下拉只显示「关闭 / 10 秒」等描述；在线态「离线与同步」说明改为多端同步可用、开启离线后不发请求（修正原文案倒置）。
  - 隐私清理：移除 5 张含真实桌面/聊天/SSH 主机/邮箱/终端目录的已跟踪验收截图并更新对应验收说明；`.gitignore` 忽略本地 `images/` 与根目录截图。Git 历史中的旧图仍需单独授权后清理。
- 验证：Release 构建 0 错误（3 个既有警告）；NativeChecks **511 项通过**（含离线 0 请求、待办队列/回执/重放/失败、旧队列兼容、备注图片冷启动、更新/遥测门禁、三场景投影与深色预设）。当前会话锁屏，截图采用临时 harness 对真实 WPF 控件 `RenderTargetBitmap` 离屏渲染并合成自绘背景，数据均为合成；覆盖设置账号只读/编辑态、退出登录按钮、左侧导航平滑滚动（点击「桌面行为」后偏移 0→477.74→1028，约 535ms 停稳）、空闲下拉「10 秒」、离线开关开/关、三种场景、外观面板与 420×339 窄布局。[验收记录](../windows/acceptance/2026-12-18/win-scenes-settings/README.md) · [截图隐私规则](../windows/acceptance/README.md)
- 已知限制：未在真实桌面会话抓屏，透明/磨砂观感、多显示器/DPI 未复核；真实账号关闭离线与退出登录点击链路未走查；`todo-sync` 未连真实服务端；2026-12-11 其余真实账号验收截图未逐张复核。本分支未发布安装包。

## 2026-12-18 · 托盘关闭重入、登录密码框与日程侧栏

- Windows 应用日志 1026 记录了 TrayMenu 关闭中失焦再次 Close 的异常。关闭前注销失焦处理，若取消再恢复。
- 两个登录入口共用等宽密码框。使用合成数据在独立 WPF 窗口测试密文、明文编辑和切回密文，输入区宽度保持 466 DIP。见[密文](../windows/acceptance/2026-12-18/detail-preview/password.png)与[明文](../windows/acceptance/2026-12-18/detail-preview/plain.png)。
- 在隔离测试进程向日程卡片发送鼠标按下、释放事件，确认打开侧栏，触发编辑按钮打开弹窗。连续 3 次激活菜单项、3 次失焦关闭，回调次数正确，进程正常。未用真实账号提交。

## 2026-12-18 · 日程详情与提醒本地预览

- 主窗口右侧查看日程，可用宽度不足 1000 DIP 时覆盖右侧。编辑沿用原弹窗，随身日程保留独立详情窗口。
- 重复任务、系统提醒改用带状态的折叠区和多选按钮，保留原偏移量与提交逻辑。
- Release NativeChecks 409 项通过。独立 WPF 合成数据预览触发编辑按钮，检查[宽屏](../windows/acceptance/2026-12-18/detail-preview/details.png)、[窄屏](../windows/acceptance/2026-12-18/detail-preview/narrow.png)和[编辑窗口](../windows/acceptance/2026-12-18/detail-preview/editor.png)。预览禁用保存，未验证实际提交，未发布。

## 2026-12-18 · 日历长按编辑、标题宽度和重复日程同步

- 日视图按标题测宽，每行最多 11 个字符，右侧预留一字，时间行保留最小宽度。[WPF 合成日程渲染](../windows/acceptance/2026-12-18/calendar/day.png)
- 日历长按 400 毫秒进入编辑，右上和左下分别调整开始与结束，移动按 5 分钟对齐，横拖调优先级，Esc 取消。日视图点击空白预选，再点创建。
- 本机日志 10:49:48 和 11:02:04 出现同步 422，未记录具体字段。FastAPI 合成重复系列测试中，提交带日期的实例编号返回 422（event_id），改用系列 UUID 返回 200。未读取或重试用户草稿，无法确认原请求的字段。
- 系列编辑还原原始日期并保留冲突基线，旧实例草稿需主动选择「按整个系列重试」。补充 422 字段及 412 冲突提示。
- 合入最新托盘和随身日程改动后 Release NativeChecks 409 项通过。离屏渲染仅验证布局，未执行真实鼠标全流程。

## 2026-12-18 · 随身日程重叠日程自适应缩放

- 解决的问题：随身日程窗口缩小时，重叠日程按固定 100px 列宽计算，超出可用宽度的列被直接隐藏，只显示「另有 N 项重叠」。
- 方法：新增 `PortableTimelineLayout.Lanes`，先按可用宽度等分所有列；列宽 ≥48px 时全部显示，<48px 时才按最小宽度计算可显示列数并折叠其余列。`PortableSchedule.Fit()` 使用该策略，并按列宽比例缩放标题字号（最小 8）、时间字号（最小 7）和卡片内边距（最小 0.5 倍）；列宽上限仍为 180。
- 验证：Release 构建 0 错误；NativeChecks 395 项通过（新增 4 项列宽策略检查）。实机截图：420×339 下 5 条重叠日程全部显示（列宽约 57px），620×540 下列宽约 84px。 [验收记录](../windows/acceptance/2026-12-18/README.md)
- 已知限制：超过 6 条重叠、缩到最小宽度仍放不下的折叠提示未在真机截图验证；多显示器/混合 DPI 未验证。

## 2026-12-18 · 托盘圆角菜单与原生消息提醒

- 解决的问题：托盘右键菜单是 WinForms 原生直角菜单，与圆角浮窗风格不一致；提醒使用 `NotifyIcon.ShowBalloonTip`，不是带操作按钮的原生 Toast。
- 方法：
  - 新增 `Desktop/TrayMenu.cs`（WPF 无边框透明窗口，圆角 12、白底、阴影、圆角菜单项与悬停高亮），`DesktopIntegration` 改为 `NotifyIcon.MouseUp` 右键时弹出，菜单项与原来一致。
  - 新增 `Desktop/WindowsToast.cs`，用 WinRT `ToastNotificationManager` 发送 `ToastGeneric` 通知，带「延后 1/5/15 分钟」按钮；`App.Main` 启动时设置进程 AUMID `velopack.AwesomeInterviewWindows`；`DesktopReminders` 优先 Toast，不可用时回退托盘气泡；延后按钮进入延后队列，由每分钟检查再次弹出。
  - 「设置与版本 → 桌面行为」新增「发送测试提醒」按钮。
- 验证：Release 构建 0 错误；NativeChecks 391 项通过。实机截图：原生 Toast 显示标题、正文与三个延后按钮；圆角托盘菜单显示全部菜单项。 [验收记录](../windows/acceptance/2026-12-15/README.md)
- 已知限制：原生 Toast 需要进程通过带 AUMID 的安装快捷方式启动，开发构建直接运行会回退托盘气泡；多显示器菜单定位与延后按钮完整计时链路未验证。

## 2026-12-15 · 修复会话过期保存提示与离线 401 竞态

- 问题（GitHub #12）：会话过期（`RequiresSignIn`）后保存日程、优先级、完成状态、点子等队列操作仍提示“已保存到本机，联网后自动同步”，覆盖过期提示；401 后恢复网络也不会补传。待办 `MutateAsync` 把 `RequireOnline` 的本地离线 401 误判为会话失效，离线操作可能被置为过期；真正服务端 401/403 才应要求重新登录。
- 方法：
  - `WorkspaceRepository` 统一队列保存提示：会话有效但断网为“已保存到本机，联网后自动同步。”；`RequiresSignIn` 为“登录已过期，已保存到本机；请用同一账号重新登录后自动同步。”。日程新建与改期、优先级、完成、点子新建与放弃等入口，以及后续放弃、同步失败等提示均保留过期语义，不再被“联网后自动同步”覆盖。
  - `LoginAsync` / `LoginRememberedAsync` 成功后立即自动补传队列；登录时清除非失败项的退避等待，同账号重登后每个 operation id 只提交一次。`SynchronizeInBackgroundAsync`、`SyncNowAsync` 在 `RequiresSignIn` 时仍跳过队列，恢复网络但未重登不会误发。
  - `MutateAsync` 仅在确认服务端返回 401/403 时置 `RequiresSignIn` 并写入同账号重登提示；`RequireOnline` 本地抛出的 401 只报离线，不改变会话，已过期时仍保留过期提示；503 等其他服务端失败不置过期。`RequireOnline` 在过期时也提示用同一账号重新登录。
- 验证：便携 SDK 10.0.405（`E:\Practice\awesome-sync-validation-tools\windows-bagu-sdk\dotnet.exe`）构建 NativeDemo Release 0 错误（3 个既有警告）、NativeChecks Release 0 警告 0 错误；从仓库根运行 `dotnet run --project windows/AwesomeInterview.NativeChecks/AwesomeInterview.NativeChecks.csproj -c Release` 共 391 项通过（基线 311 项），新增 80 项 `SessionExpiryChecks`。全部使用隔离缓存、合成账号 `fixture` 与 mock `HttpMessageHandler`，不连接真实服务：覆盖断网/HTTP 401 的保存消息与队列、恢复网络未重登不发送、同账号重登（手动与已保存密码）自动补传且每个 operation id 只提交一次、写入 401、待办离线本地 401 与真实 401/403/503 的状态和提示。新增用例在 `1a60368` 基线代码上失败（离线队列失败后的提示断言），修复后通过。
- 未验证：真实 WPF 窗口/桌面交互（按钮禁用、状态栏、账号页过期横幅）与真实账号服务；未发布、未改版本号。基线 `1a60368`，分支 `codex/issue-12-windows`。

## 2026-12-15 · 工作时间外选择时间自动取消仅上班时段显示

- 问题：日程编辑器主动把开始或结束时间改到账号工作时段外（例如 17:58–18:58，或跨午夜 23:00→次日 00:30）时，“仅在默认工作时段显示”仍保持勾选，保存后事件会被裁剪或隐藏。
- 方法：`ScheduleTime.OutsideWorkday` 比较事件本地起止时分与账号工作时段；任一端早于上班或晚于下班即取消勾选，边界 08:00/18:00 保留，跨午夜两端分别比较。编辑器在起止文本框输入、时间选择器确认、开始时间失焦自动推断结束时间、邀请解析回填后调用；仅当前已勾选时取消，不自动重新勾选；打开已有日程/草稿不触发；跳过周末逻辑不变。
- 验证：使用便携 SDK 10.0.405（`E:\Practice\awesome-sync-validation-tools\windows-bagu-sdk\dotnet.exe`；本机默认 `C:\Program Files\dotnet` 无 SDK）构建 NativeDemo 与 NativeChecks Release，0 错误；`dotnet run --project windows/AwesomeInterview.NativeChecks -c Release` 共 311 项通过，新增 8 项覆盖边界、起止越界、跨午夜和跨天都在时段内的用例。未做真实 WPF 窗口交互（输入/选择器/解析按钮）与 DPI/多显示器/托盘验收。
- 已知边界：日历时间轴拖动改期不经过编辑表单，沿用原 `WorkdayOnly` 值；延期动作在当前 Windows UI 未接入。

## 2026-12-14 · 复验 1.6.7 公网包

- 基线 5e392a8，发布提交 dbb7700。Release 构建 0 错误、3 个警告。运行 dotnet run -c Release --project windows/AwesomeInterview.NativeChecks -p:NuGetAudit=false，303 项通过。
- 使用本机 1.6.3 的更新目录与公钥，调用当前 SignedWindowsUpdateSource 验签并下载 1.6.7 完整包。85,934,069 字节，SHA-256 为 5C685E3B4461B903F3BBBE5E9B798217D6052DAF75C97BA7A516967F852B5DF3。
- 在隔离数据目录载入公开包内的 WPF 程序集，合成跨天任务点击标记完成和恢复未完成，两次均核对本地状态。未安装到用户环境，未实测真实账号写回或断流切换。

## 2026-12-14 · 更新下载支持续传与镜像回退

- 问题：用户多次尝试应用内更新都失败。诊断日志 `windows_update/update_download` 连续记录 `TaskCanceledException`，耗时正好 600000ms——`UpdateCoordinator.DownloadAsync` 用固定 10 分钟总超时，85MB 安装包在慢速网络下必然被取消。
- 方法：
  - 去掉固定总超时，改用 `UpdateCoordinator` 的生命周期 token；下载源按「45 秒无数据」判定停滞，慢但持续传输的链路可以完成。
  - `SignedWindowsUpdateSource.DownloadReleaseEntry` 支持 HTTP Range 续传：中断后从已收字节继续；连续失败时回退到本站镜像 `https://schedule.hunaochufang.xyz/download/windows/updates/`（同一份签名清单）；代理忽略 Range 时自动从头重下；最终按清单 SHA-256 校验。
  - 日程详情把「完成」改为更醒目的「标记完成 / 恢复未完成」绿色按钮，并移到「编辑日程」之前。
- 验证：Release 构建 0 错误；NativeChecks 303 项通过，新增「中断后续传」「镜像回退」「Range 被忽略时重下」三项。公网清单签名、nupkg SHA-256 与大小均核对一致。真实慢速网络下的完整下载待用户复验。
- 说明：用户所装 1.6.3 没有「标记完成」按钮（1.6.5 起才有）；本次发版后更新即可看到。

## 2026-12-12 · 原生八股广场及间隔复习

- 侧栏进入原生 WPF 题卡，显示题意、标签、答案与个人笔记。随机种子固定于一轮分页，追加时按卡 ID 去重。按账号和服务地址加密缓存题卡，后台更新，显式退出后清除。
- 到期复习与 Android 和 Web 共用账号级复习状态。翻看答案后可选忘记了、吃力、记住了和很熟悉。服务端确认后显示下次复习时间。收藏与评级联网提交，断网可浏览已下载题卡。
- Windows Release、284 项 NativeChecks、真实 WPF 合成数据联验通过。 [验收记录](../windows/acceptance/2026-12-12/windows-bagu-and-calendar/README.md)

## 2026-12-12 · 日视图单卡宽度与随身日程新增入口

- 日视图独占一列的日程卡最宽 360 DIP，卡片在窄窗口随视口收缩。重叠组继续共享可用宽度，所有卡片的开始位置和高度由时间区间决定。
- 随身日程日期旁新增「＋ 新增日程」。完全解锁后显示，鼠标穿透和临时悬停时隐藏。点击恢复主窗口并打开原生编辑器，沿用表单保护，按随身日程的日期和账号工作时间填入初始时间。
- .NET 10 Release 构建通过，NativeChecks 279 项通过。隔离 WPF 窗口用合成数据验证半屏宽度、穿透与临时悬停、隐藏和最小化主窗口恢复、未保存表单提示、日期预填。

## 2026-12-11 · 发布 1.6.3

- 关联提交 `543b55f`，Tag `windows-v1.6.3-20261211-01`。版本 `1.6.3`，Velopack 完整包 + Setup EXE + MSI，沿用本机 RSA 更新密钥。
- 公网 `releases.win.json` 已更新为 1.6.3，下载页与 GitHub Release 已更新；EXE 匿名 HEAD 200。
- 内容：时间红线加粗并置顶、详情居中、按住拖动改时间/优先级（含重复/跨天）、账号合并进设置与版本并去掉服务地址。

## 2026-12-11 · 时间线层级、拖动、账号页与详情居中

- 解决的问题：当前时间红线被日程卡片盖住且太细；长按拖动改时间/优先级在真实鼠标下几乎必然取消，重复/跨天日程被静默禁用；账号页暴露服务地址、无邮箱/密码校验、无密码可见切换；账号是独立入口；日程详情卡片固定在窗口上方。
- 方法：
  - 红线加 `Panel.SetZIndex(..., 5)`，线宽 1→2、透明度 .75→.9。
  - 拖动改为移动超过 3px 即进入拖动，卡片抬起跟随，纵向改时间、横向改优先级；时间按拖动增量平移，重复与跨天日程也可拖动（payload 保留 `RepeatWeekdays` 与时长）；已完成/已废除给出提示；周视图支持纵向拖动。
  - 账号页移除服务地址输入框，补邮箱格式与密码 6–20 校验、密码显示/隐藏按钮；保留 DPAPI 记住密码。
  - 去掉侧栏独立「账号」入口，账号合并进「设置与版本」第一个分类；未登录时该分类直接渲染登录表单；底部头像跳转该分类。
  - `ScheduleDialogLayout` 的 Viewbox 改为上下左右居中，详情卡片在固定高度窗口中居中。
- 验证：Release 构建 0 错误；NativeChecks 278 项通过。截图见 [windows/acceptance/2026-12-11/account-merge](../windows/acceptance/2026-12-11/account-merge/README.md)：红线在卡片之上且加粗、详情卡片居中、拖动预览与提交。
- 已知限制：混合 DPI/多显示器、真实鼠标拖动未逐一复验；账号合并后的 Tab 走查与读屏未验证。

## 2026-12-11 · 发布 1.6.2

- 关联提交 `df40aa4`，Tag `windows-v1.6.2-20261211-01`。版本 `1.6.2`，Velopack 完整包 + Setup EXE + MSI，沿用本机 RSA 更新密钥，`signing.status=pending`。
- 公网 `https://cfr2.hunaochufang.xyz/win/releases.win.json` 已更新为 1.6.2，EXE 匿名 HEAD 200、大小 93507897；下载页已显示 1.6.2；GitHub Release 已上传 EXE + ZIP。
- 上一版 1.6.1（`68d685b`）已修好分列、侧栏收起、移除同步入口和浮层定位；本版补齐卡片文字排版与「新点子」面板定位。

## 2026-12-11 · 日历卡片排版与「新点子」面板实机验收

- 问题：用户仍装 1.6.0-preview.54，截图里日视图日程被压成窄列、标题截断；侧栏不能收；底部有「同步」、顶部有「刷新日历」；最大化和还原后右下角「新点子」入口消失。需要先在当前代码上实跑，再判断哪些已修、哪些还不够。
- 方法：
  - 用 Release 构建启动原生客户端，通过 UI Automation 点导航、`SetWindowPos`/`ShowWindow` 改窗口、`PrintWindow` 截图，逐项复现四条反馈；确认 `68d685b` 已修好分列、侧栏、同步入口和浮层定位。
  - 日视图卡片改为从开始时间处自上而下排版：标题 14 号半粗、时间与优先级 11 号次要色，左对齐，内边距 12×5；`UpdateVisibleLabels` 的贴顶偏移加 8 DIP，长于视口的卡片滚动时标题仍可见且不贴边。
  - 「新点子」面板从屏幕边界定位改为按主窗口客户区自定义定位，默认右下角时不再挂到窗口外；面板打开时清空悬停提示，避免提示压住面板底部按钮。
- 验证：.NET 10 Release 构建成功（保留既有 WinForms 高 DPI 清单告警）；NativeChecks 278 项通过。实机截图 7 张存于 [windows/acceptance/2026-12-11](../windows/acceptance/2026-12-11/README.md)：1280×850 与 1500×940 日视图、24 小时概览、最大化、还原、侧栏收起、单条日程占满整行、面板展开。浮层在最大化（1936×1096）后位于右下角客户区内，还原后回到同一相对位置；拖动后仍留在窗口内。
- 已知限制：账号内没有「同一天两条不重叠日程」的真实数据，不重叠只拍到单条日程占满整行，分列算法由 NativeChecks 合成用例覆盖；只验证单屏 100% 缩放，混合 DPI/多显示器、真实鼠标拖动改时间、Tab 走查和读屏朗读未验证；验收期间停掉了已安装的托盘实例以取得单实例互斥。未改版本号、未发布。

## 2026-12-11 · 日历时间轴、可折叠侧栏和新点子浮层

- 日视图使用窗口可用宽高。交叠日程按同时发生的最大数量分列，单独的时段可占满宽度，长标题依卡片实际尺寸换行或省略。
- 侧栏可收起为带键盘焦点和读屏名称的图标栏，保存展开状态。常规手动同步入口移除，账号、连接状态、过期重登和逐项冲突重试仍可用。
- 「新点子」入口用相对位置在窗口内布局，最大化和还原后仍保持在客户区内。
- .NET 10 Release 构建成功，NativeChecks 278 项通过。通过隔离 WPF 窗口和合成数据回放正常、最大化、还原、折叠和全天概览；截图及尺寸另行归档。

主线整合前的发布记录：Windows 1.6.0-preview.54。构建：`.NET 10 Release`；自动检查：`AwesomeInterview.NativeChecks` 257 项通过。详细安装、功能和限制见 [NativeDemo-README](../windows/NativeDemo-README.md)，发布流程见 [WINDOWS-RELEASE](../windows/WINDOWS-RELEASE.md)。

## 2026-12-10 · 随身日程实时同步

- 登录、恢复缓存或驻留托盘时订阅账号下的日程变更。收到新版本后合并短时间内的通知，通过日历接口拉取日程、想法和待办。随身日程和主窗口共用本机投影，离线修改继续由持久队列管理。
- 中断时退避重连。窗口可见时约每 30 秒检查轻量版本，旧服务降级为定向读取日历。全量同步继续每 5 分钟检查包括面经在内的其他资源。
- .NET 10 Release 构建成功，NativeChecks 272 项通过。覆盖重复版本、同步繁忙、恢复缓存时校验账号、托盘降级、旧服务及退出后废弃通知。实机联调另行记录。

## 2026-12-09 · 备注图片剪贴板透明度修复

- 修复 RGB 有内容但透明度全为零的剪贴板位图，保留有效透明度。上传缓存只写与服务器图片地址摘要一致的本地字节。
- .NET x64 Release 构建成功，NativeChecks 262 项通过，包含缺失透明度和部分透明度的回归。

## 2026-12-09 · 主线整合前 Windows 验收

- 备注图片磁盘缓存按服务器及账号隔离，用 Windows DPAPI 加密。旧缓存由后续获准访问的下载重新生成。下载期间切换账号时丢弃未完成的结果。
- Windows R2 预演测试使用临时清单，与本机发布目录隔离。开发日志的 Windows 手册链接已修正。
- .NET 10 x64 Release 构建通过，NativeChecks 260 项通过，下载与 R2 测试 20 项通过。未进行真实账号或签名安装包验收。

## 2026-12-09 — Preview 54：日程弹窗始终相对主窗口居中

- 关联提交：`dad9f5d`
- 用户问题：从随身日程打开详情时，弹窗以随身日程小窗为拥有者，位置偏到桌面角落；从详情继续编辑时弹窗继续偏移。
- 方法：
  - `ScheduleDetail.ShowEventDetail` 的 owner 选择改为“主窗口可见就用主窗口，否则才用 fallback provider（随身日程）”；
  - `ScheduleDialog` 保留 `WindowStartupLocation=CenterOwner`，不再用会改写窗口位置的 `NativeWindowPlacement`；
  - 编辑窗口继续用 `SizeToContent=Height`，表单按内容铺满，避免固定 760 高度留下空白。
- 验证：Release 构建通过；NativeChecks 257 项通过；升级后在主窗口和随身日程两处打开详情/编辑人工检查居中与尺寸。

## 2026-12-08 — Preview 53：新点子浮窗改为下拉面板

- 关联提交：`37ef40d`（并含 `975a99a` 的弹窗/图片基线）
- 用户问题：点击新点子直接跳转太突兀；拖动结束后会误触发跳转；希望先看到部分待安排点子。
- 方法：
  - `IdeaBubble` 增加 `Popup`，点击展开最近 3 条未安排点子，每条提供「安排时间」「修改」；
  - 面板底部提供「查看全部新点子」「新增」，通过回调接入 `SchedulePages.ShowIdeas/ShowEditor/EditIdea`；
  - 拖动判断在释放鼠标捕获前保存 `wasDragging`，避免 `LostMouseCapture` 先把拖动标记清零导致误判为点击；
  - 键盘 Enter/Space 与鼠标点击共用展开逻辑。
- 验证：Release 构建；手工测试拖动后不跳转、点击展开、面板按钮进入对应页面/弹窗；NativeChecks 257 项通过。

## 2026-12-08 — Preview 52：恢复原生弹窗、备注图片本地缓存

- 关联提交：`975a99a`
- 用户问题：自绘无边框弹窗标题栏难看且不居中；备注图片重新打开时仍走服务端，偶发加载失败；需要粘贴后立即看到图片。
- 方法：
  - 回退 `ScheduleDialog` 到原生标题栏，保留居中；编辑窗口 `SizeToContent=Height`，内容铺满；
  - 新增 `NoteImageDiskCache`，缓存目录位于可配置数据根目录的 `note-images-cache`；
  - 本端上传成功后立即写缓存；其他端图片首次下载后写入缓存，后续直接读本地；
  - 编辑备注粘贴后增加缩略图；移除「插入图片…」按钮，只保留 Ctrl+V；
  - 检查时通过 `CacheNoteImages` 关闭 NativeChecks 的真实缓存，避免测试污染。
- 验证：Release 构建；NativeChecks 257 项通过；本地粘贴图片、关闭重开详情验证缓存命中。

## 2026-12-08 — Preview 51：移除上下翻屏、加入八股入口、备注插图

- 关联提交：`6757b6f`、`c3960b2`（相关基线）
- 用户问题：
  - 面经广场底部的「上一屏/下一屏」多余；
  - Web 已有八股广场，Windows 侧边栏没有入口；
  - 备注不能插图，图片插入后预览/保存体验差；
  - 日视图底部提示被截断。
- 方法：
  - 删除 `MainWindow.BuildWorkspace` 的 paging StackPanel 及 `ScrollChanged` 可见性逻辑；
  - 侧栏增加「八股广场」，当前打开 Web `/my-schedule/bagu/plaza`；原生页面待服务端补 mobile API 后再做；
  - 备注支持图片文件/剪贴板；后续 Preview 52 改为仅粘贴并本地缓存；
  - 日视图按 `Viewport.ViewportHeight` 和实际 chrome 高度重新计算时间表高度，底部提示纳入布局计算。
- 验证：Release 构建；面经广场不再显示翻屏按钮；日视图一般窗口下无页面级滚动；NativeChecks 257 项通过。

## 2026-12-08 — Preview 50：备注图片上传与日视图自适应

- 关联提交：`c3960b2`
- 用户问题：添加日程的备注无法插图；图片只能在服务端看到；日视图高度固定导致底部文字被遮挡。
- 方法：
  - `NativeApi.UploadNoteImageAsync` 以原始字节 POST `/my-schedule/note-images`，返回相对路径后插入 `![备注图片](...)`；
  - 编辑器用 `PngBitmapEncoder` 编码剪贴板图片，限制 8 MB；
  - 详情页 `ScheduleNoteImages.Parts` 解析 marker，`LoadNoteImageAsync` 显示并可点击放大；
  - 时间表高度由实际可用高度计算，不再使用固定 `ActualHeight-220`。
- 验证：Release 构建；NativeChecks 257 项；真实账号粘贴截图、保存、重开详情核对图片。

## 2026-12-08 — Preview 49：存储行为（数据目录与安装目录）

- 关联提交：`b71b17d`
- 用户问题：希望新安装可选安装目录；已安装用户也能更换安装位置；希望数据可单独存储；设置新增分类名必须为「存储行为」。
- 方法：
  - 新增 `AppPaths`：账号缓存、日志、桌面设置统一走可配置数据根；数据根指针保存在固定 bootstrap 目录的 `data-root.txt`；
  - 设置「存储行为」显示安装目录/数据目录，支持打开数据目录、迁移并自动重启；旧桌面设置从 `AwesomeInterviewNativeDemo` 迁移到新根；
  - 安装目录更换下载当前版本 MSI，退出后以 `INSTALLDIR` 重新安装并由 helper 重启；安装失败回退原目录；
  - 下载页把「自选安装位置（MSI）」作为主入口，EXE 作为快速安装；
  - 数据迁移前 `FlushSyncAsync` + `SavePreferences`，复制后写指针，启动 helper 等待单实例互斥释放再重启。
- 验证：Release 构建；NativeChecks 257 项；数据目录迁移与重启手工验证；安装目录更换依赖 MSI/系统权限，仍需真机完整重装验收。

## 2026-12-08 — Preview 48：新点子浮窗脱离日历区域并恢复点击

- 关联提交：`523301e`、`ee3db7e`
- 用户问题：新点子浮窗只能在日历内容区拖动；点击偶发无反应；详情空地点/空备注仍显示「未填写」。
- 方法：
  - 将 `IdeaBubble` 重新挂到主 shell 的根 Grid，`Grid.ColumnSpan=2`、`ZIndex=30`，拖动坐标相对根布局；
  - 只有移动超过 4px 才捕获鼠标，按下时重置点击抑制；
  - 后续 Preview 53 进一步改为直接处理 `PreviewMouseLeftButtonUp`，不再依赖 Button.Click；
  - `ScheduleDetail` 仅在有地点/会议号/备注时显示对应区块。
- 验证：Release 构建；浮窗跨侧栏/顶部拖动；普通点击与拖动后下一次点击均可打开；NativeChecks 通过。

## 2026-12-07 — Preview 47：双栏详情/编辑与空字段隐藏

- 关联提交：`19e68f1`、`1704e35`、`b439e0a`
- 用户问题：详情/编辑表单单列过长，窗口内需要滚动；空地点、空备注、空会议号仍占位；单实例/托盘恢复不稳定。
- 方法：
  - `ScheduleDialogLayout` 改为摘要 `*`、操作 250 的两栏；编辑窗口 1140×760，字段拆到 `ScheduleEditorColumns`；
  - 空字段不创建对应行；编辑表单动作区固定顶部；
  - `ScheduleDialog` 引入 Viewbox/最小布局宽度，窄窗等比缩放；
  - `App.xaml.cs` 用 `Local\AwesomeSchedule.NativeDemo` Mutex + `RegisterWindowMessage` 广播激活，第二次启动退出并激活已有窗口；
  - 托盘点击恢复主窗口，窗口状态保留。
- 验证：Release 构建；双栏详情/编辑截图检查；空备注不再显示「未填写」；单实例双击启动验证；NativeChecks 通过。

## 2026-12-04 — Preview 44–46：弹窗布局、单实例与同步性能

- 关联提交：`b439e0a`、`3057b6e`、`719c891`、`ef61409`
- 解决：日程详情/编辑双栏、单实例、客户端延迟指标与同步往返过多。
- 方法：
  - `ScheduleDialogLayout` 两栏布局 + `Viewbox` 缩放；
  - `WorkspaceRepository` 合并/压缩同步请求，减少 payload 与重复 revalidation；
  - `WindowsDiagnostics` 记录客户端耗时、失败样本和丢弃计数；性能采样上报前保留失败批次。
- 验证：Release 构建；NativeChecks 覆盖同步/诊断；本地构建预览未作为公开版本发布。

## 2026-12-03 — Preview 39–41：优先级、拖拽与备注图片放大

- 关联提交：`b358bff`、`cd45bdd`、`0c20bc4`、`af02f36`、`e86575c`
- 解决：日程需要优先级和拖动调整时间；备注图片需要点击放大；安装器需要可选目录。
- 方法：
  - 优先级 1–20，OKLCH 配色与 Web 对齐；日历卡片长按上下拖动改时间、左右拖动调优先级；
  - 备注图片点击打开 `ScheduleNoteImageViewer`，支持加载原始分辨率；
  - 标题/时间/优先级分行，空地点/备注隐藏；
  - `vpk pack --msi` 生成带安装目录选择页的 MSI；下载页提供 MSI 入口；
  - 修复 `Package-Velopack.ps1` 多数组 splat 导致 `vpk` 参数错误。
- 验证：Release 构建；Web/Windows note marker 兼容测试；真实账号详情图片查看；MSI 安装目录页面人工确认；NativeChecks 通过。

## 2026-11-30 — Preview 34–36：Velopack 自动更新与 R2/GitHub 分发

- 关联提交：`911456c`、`5842d24`、`aefddc3`、`7610a78`、`708e577`
- 解决：需要从 ZIP 预览版升级为可自动更新的 Windows 客户端，并让安装包可从 R2/GitHub 下载。
- 方法：
  - 引入 Velopack 1.2.161，打包 Setup.exe、nupkg、releases.win.json 与签名文件；
  - 本地 RSA 密钥签名 full update；启动时后台检查，失败 2 分钟重试，成功后 30 分钟复查；
  - 侧栏/设置红点提示更新，支持后台下载、保存本机数据、重启安装；
  - `publish_r2.py` 上传 R2 并写入 `release.json`；`publish_github.py` 创建/复用 `windows-v<version>` Release 并上传 EXE/ZIP；
  - 嵌入应用图标，修复 Setup 图标缺失。
- 验证：Preview 34–37 本地/公开更新链路；R2 与旧更新目录同时保留 nupkg/sig；`/installer` 302 与 SHA-256 校验；下载页检查。

## 2026-11-27 — Preview 33：五分钟后台上同步与品牌更新

- 关联提交：`c4a7d78`、`d7ca200`、`50ff51e`、`c178a40`
- 解决：托盘运行时数据不更新；品牌从 Awesome Interview 迁移到 Awesome Schedule。
- 方法：
  - 每 5 分钟尝试拉取账号快照，仓库忙时延后，断网继续读缓存；
  - 后台同步保留编辑内容与日历滚动；
  - 品牌、图标、窗口标题和安装包名称统一为 Awesome Schedule。
- 验证：Release 构建；真实账号缓存读取；托盘后台同步；NativeChecks 通过。

## 2026-11-26 — Preview 28–30：随身日程轮廓与解锁玻璃

- 关联提交：`c0a4274`、`c6b19b2`、`718850b`、`b612960`、`7bd8219`
- 解决：磨砂卡片轮廓不完整、解锁按钮与标题栏玻璃不统一；日历过小、空白点击穿透状态不一致。
- 方法：补全四边圆角描边；解锁按钮铺满单层边框玻璃；调整日历可用宽度与 24 小时内部滚动；当前时间居中，手动滚动不被抢回；全轴显示与穿透状态机细化。
- 验证：WPF 测试窗口与截图检查；NativeChecks；真实桌面/多 DPI 组合仍待补充验收。

## 维护要求

- 每个功能点/修复/重要验收完成后在上方追加一条，不要等版本发布才补。
- 关联提交、版本号、问题、方法、验证四类信息必须齐全；实现细节写到后续维护者能复现。
- 运行 `windows/.tools/dotnet/dotnet.exe run --project windows/AwesomeInterview.NativeChecks` 与 Release 构建；真机无法自动化的部分明确标注“待人工验收”。

## 2026-12-12 · #9 跨端编辑与提醒

- 基线 059ceaf。Windows 编辑器与提醒调度共用 0、10、30、60、180、1440 分钟。编辑、拖动和离线重试携带打开时的 base_event，恢复失败草稿时沿用原基线。仅含冲突标题的 409 提供重叠确认，兼容顶层与 detail，412 保留草稿并提示核对。
- .NET 10 Release 构建，dotnet run --project windows/AwesomeInterview.NativeChecks -c Release -p:NuGetAudit=false 通过 289 项。合成 WPF 编辑窗口 1020×820 实测六档可见，原 0、30、180 三档准确勾选。模拟 HTTP 覆盖改标题、重叠重试、主动清空与 412 拒绝。未测试多显示器或真实账号。
- 需支持 base_event 的服务端先上线。旧队列无原始快照，按原协议发送。未改版本或发布。

## 2026-12-14 · 备注完成

- 基线 ae7df1a。今日待办、逾期日程、日程详情增设备注完成弹窗，复用已有 Ctrl+V 图文备注上传和详情图片预览。文本可离线排队，上传新图片需联网。
- completion_note 与日常备注分开，重复实例按日期从 repeat_completion_notes 取值，恢复时仅清除对应日期注释。普通完成和恢复不发送新字段。
- dotnet run --project windows/AwesomeInterview.NativeChecks -c Release 共 291 项通过。独立 WPF 合成窗口核对弹窗输入、无注释隐藏及有注释显示三项通过。未连接真实账号上传图片，未发布安装包。

## 2026-12-14 · 日历交互和重叠提醒

- 编辑遇到有标题的时间冲突时自动确认一次，成功后短暂显示提示。新增仍需确认，保留 412 保护。Release 构建及 295 项 NativeChecks 通过，未连接真实账号。

## 2026-12-21 · 日程期限强调色与默认开始提醒

- 基线 84284fa。非重复、未完成且未废除的日程在距实际 EndAt 72、24、6、1 小时以内逐档使用 #FFF7E7、#FFF0D5、#FCE4DC、#FBE1E5 背景，逾期仍使用最后一档。日、周、月、今日及逾期列表，以及随身时间表和今日清单共用规则。既有优先级边框、布局和排序保持。极简深色使用对应深色底，透明预设继续遵守背景透明度；重复系列和实例、已完成或废除日程不应用期限颜色。
- 载入时、前台激活时及既有分钟计时器的整小时切换刷新已载入卡片，仅档位变化时改背景。编辑、恢复、延期随快照重新生成；随身日程的指纹同时记录真实结束时间，避免跨天任务在裁剪时段相同时沿用旧色。
- 新建编辑器默认勾选开始时提醒，已有日程（包括显式无提醒的草稿）按原设置回填。
- `dotnet build windows/AwesomeInterview.NativeDemo/AwesomeInterview.NativeDemo.csproj -c Release -p:NuGetAudit=false` 成功，3 个既有警告。`dotnet run --project windows/AwesomeInterview.NativeChecks/AwesomeInterview.NativeChecks.csproj -c Release -p:NuGetAudit=false` 528 项通过，含期限边界、过期恢复/延期、完成/废除/重复排除和浅/深色文字对比度。实测真实 WPF 控件离屏渲染 10 项通过，包括四档实际颜色、时钟推进、恢复/延期重建、创建和既有日程提醒框；合成数据、隔离目录、无网络客户端。截图见 [2026-12-21 验收](../windows/acceptance/2026-12-21/deadline-reminder/README.md)。未做真实桌面交互及多显示器验收，未发布安装包。

## 2026-12-21 · 日历紧迫度图例

- 日、周、月视图显示紧凑可换行的对照表，四档直接复用期限调色板常量。Release 构建成功，0 错误，3 项既有警告。

## 2026-12-21 · 优先级与期限配色统一，重复任务右侧独立排列

- 普通卡片统一中性底色，优先级边线降低彩度，期限色不变。日视图分别计算左右两组宽度、镜像重复卡片，窄窗口横向滚动。随身日程同样分组并保留透明度、自定义颜色及溢出入口。修改横向优先级手势方向，与组内排序一致。
- Release 构建通过，529 项原生检查通过，包含颜色及混合任务宽度断言。实际多显示器、随身日程鼠标交互未重新实测。

## 2026-12-21 · 期限自动优先级 21–30 与验收截图

- 契约：手动优先级 1–20 继续持久化/同步；自动优先级 21–30 仅显示排序，不写入 API/数据库；72/48/36/24/18/12/6/3/2/1h → 21–30，逾期 30；>72h/重复/完成/废除沿用手动。
- 新增 `CalendarAutoPriority`（`For`/`Effective`/`Signature`）；`CalendarLayouts`/`CalendarTimelineLayout`/`PortableSchedule` 按 effective 排序与显示，边线/常态背景仍用手动 priority；`CalendarEditing` 临期卡片横向拖动/键盘左右键不改优先级，纵向时间拖动保留；`CalendarPage` 图例/提示更新；`DesktopIntegration` 在小时定时/前台激活时按签名变化重渲染日历与随身时间表（保留滚动位置）。
- 验证：Release 构建 0 错误；NativeChecks **556 项通过**（含自动优先级映射、effective 排序、签名稳定性）；真实 WPF 控件离屏验收 4 张截图（卡片/时间轴/图例/编辑器），合成数据、无网络/真实账号。[验收记录](../windows/acceptance/2026-12-21/auto-priority/README.md)
- 未验证：真实桌面鼠标/键盘交互、多显示器/DPI、真实账号同步；未发布安装包。
- 关联提交：`ebf757b`。

## 2026-12-24 · 随身日程独立液态玻璃

- 新增显式材质类型及第六种内置预设，旧 JSON 与局部磨砂继续兼容。整窗共享纹理，控件使用轻量胶囊，事件按实际矩形着色。文字参考最终玻璃合成色。
- 实测 GDI 读屏包含透明浮窗自身，WDA 排除失败；采用有界 Pbgra32 反解、遮挡剔除及空间重建。保留既有采样节奏，后台纹理计算，静止复用。覆盖不足或快照过大回退至透明轻色底。
- Release 通过，675 项原生检查；背景变化纯光学中位数 12.101 ms，静止 0.132 ms/0 B。实际运行覆盖五种合成背景、三种视图、缩放、144 DPI 副屏、锁定穿透及六预设轮换。60 秒静置未取得有效测试数据。未发布安装包。
- [实现、参数、验收程序与真实运行截图](../windows/acceptance/2026-12-24/portable-liquid-glass/README.md)

## 2026-12-24 · 随身日程文字自适应可组合与液态玻璃色调

- 新增可选 `Style.AdaptiveText` 与外观面板复选框，支持 JSON 导入导出及本地保存；液态玻璃默认关闭，旧预设默认保持原有逻辑。关闭后恢复原生文字，移除逐字形读屏；实色/清透等无需材质采样的风格停止采样定时器，局部磨砂保留材质。
- 液态玻璃参考 Glass-HQ 的前景/背景分层与明暗外观策略，内置柔化 24 DIP、纹理 Alpha 0.82，独立浅色、深色、自然透色设置。自动迁移未修改的旧液态预设。
- Release 构建通过，682 项原生检查通过；真实桌面验证模块开/关、固定文字及深色玻璃、旧磨砂与实色采样停止。记录六张真实截图。未发布安装包。
- [实际验收](../windows/acceptance/2026-12-24/portable-composable-text/README.md)

## 2026-12-28 · 随身日程边界与遮挡采样
- 液态玻璃卡片上下边框 1.5 DIP，描边不透明度下限 58%。遮挡导致无有效材质时保留已有同尺寸帧，避免透明回退切换。偶发闪烁仍待实机复现。
- Release NativeChecks 734 项通过。Android 已有验收包在模拟器启动并进入我的统计看板，在线数据待验。
