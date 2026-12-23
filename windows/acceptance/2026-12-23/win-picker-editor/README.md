# Windows 时间选择器、日程编辑器、重复删除与设置页验收

基线 `a6b4965`（`main`）。2026-12-23 实测，仅涉及 Windows 原生客户端。数据、账号、日程与图片均为合成；mock `HttpMessageHandler` 不连接真实服务；临时缓存目录在结束后删除。

## 本轮改动

1. **重复任务只选时间**：`ScheduleTimePicker.Pick` 增加可选 `timeOnly` / `fixedDate` 参数（旧调用方参数不变）。重复任务时选择器隐藏日历与「只选日期 / 指定时间」页签，只保留时间输入，日期固定为系列开始日；`ScheduleEditor` 在重复开关切换时更新按钮文案、无障碍名称和提示，并把结束日期归一到开始日、保证结束晚于开始。非重复任务仍可选日期+时间，也可只选日期。
2. **时间选择器样式与右侧日程预览**：`ScheduleTimePickerView` 重做布局：左侧日期/时间卡片（分段页签、日历、时间下拉），右侧「日程与空闲」卡片（所选日期已有日程时间线、空闲/冲突状态、当天日程列表、仅显示冲突筛选）。点击时间线或列表中的日程会把时间设为该日程的开始（结束选择器取结束时间）。右侧面板随日期、时间、模式与筛选联动。`ScheduleAvailability` 提供纯投影（隐藏已删除系列、冲突判断、空闲分钟数）。
3. **删除重复任务保留已完成记录**：`EventData` 增加可选 `DeletedAt`（`deleted_at`）。重复系列删除改为本地软删除并保留 `RepeatCompletions` / `RepeatCompletionNotes`；非重复日程仍立即移除。日/周/月/议程/随身日程、提醒、面试列表与点子关联隐藏已删除事件；「今日已完成」保留其已完成 occurrence，并标注「系列已删除」。详情页对已删除系列禁用编辑/完成/删除并提示历史保留。同步队列兼容旧 `deleted_id` 回执与新的 `event.deleted_at` 回执；回执不完整时保留队列。
4. **编辑器保存/取消位置**：`ScheduleEditor` 的取消/保存从页面右上角和弹窗右上角移到表单底部操作栏。页面模式随表单滚动；弹窗模式固定在弹窗底部。保存逻辑、校验、快捷键与焦点逻辑不变。
5. **设置页回退到分类切换**：`SettingsPage` 恢复「左侧点击分类，右侧只显示该分类」的上一版交互，保留账号只读/编辑、退出登录、离线与同步、存储行为、关于与版本与随身日程外观等新功能。
6. **滑块样式**：`App.xaml` 增加全局 `Slider` 模板：6px 圆角轨道、蓝色已选段、18px 圆形滑块（白底蓝色描边 + 中心圆点）、悬停/拖动/键盘焦点态与禁用态；透明度滑块行间距与字号同步调整，保留原数值与保存逻辑。

## 自动回归

- `dotnet build windows/AwesomeInterview.NativeDemo/AwesomeInterview.NativeDemo.csproj -c Release`：0 错误，3 个既有警告。
- `dotnet run --project windows/AwesomeInterview.NativeChecks/AwesomeInterview.NativeChecks.csproj -c Release`：**609 项通过**（基线 592 项，新增 17 项 `ScheduleSoftDeleteChecks`）。

新增检查覆盖：`deleted_at` 反序列化与保留完成记录、活动日历隐藏已删除系列、已完成历史保留 occurrence、可用性预览隐藏已删除系列、冲突与空闲分钟、结束/只选日期预览窗口、队列软删除投影、软删除回执、旧 `deleted_id` 回执、普通日程删除、回执不完整保留队列。

## 真实 WPF 控件合成验收

`Program.cs` 加载真实 `App.xaml` 资源，使用真实 `Window`、`ScheduleTimePickerView`、`ScheduleEditor`、`SchedulePages`、`SettingsPage`、`Slider` 等控件，通过反射驱动生产方法；账号 `fixture`、5 条合成日程（含 1 条已删除重复系列）与合成 profile。共 **29 项通过**。

| 截图 | 内容 |
| --- | --- |
| [repeat-time-picker.png](repeat-time-picker.png) | 重复任务开始时间：无日历/无「只选日期」，日期固定 2026-12-23，右侧显示 3 项日程、与 1 项冲突、冲突筛选计数 |
| [repeat-time-picker-free.png](repeat-time-picker-free.png) | 重复任务改选 11:00：所选时段空闲，冲突筛选为 0 |
| [date-time-picker.png](date-time-picker.png) | 非重复任务：日历 + 时间输入 + 「只选日期 / 指定时间」页签，右侧预览与 14:15 冲突 |
| [date-time-picker-tomorrow.png](date-time-picker-tomorrow.png) | 非重复任务切到 12-24：右侧显示当天 1 项日程与空闲 9 小时 |
| [editor-wide.png](editor-wide.png) | 1140px 日程编辑弹窗：取消/保存位于表单底部右侧 |
| [editor-narrow.png](editor-narrow.png) | 700px 窄弹窗：表单缩放，底部操作栏保持可读 |
| [editor-page-top.png](editor-page-top.png) | 全屏编辑器首屏：页头不再有右上角保存/取消 |
| [editor-page-bottom.png](editor-page-bottom.png) | 全屏编辑器滚动到底部：出现底部操作栏 |
| [today-completed-history.png](today-completed-history.png) | 已删除重复系列不出现在进行中列表，其已完成 occurrence 保留在「今日已完成」并标注「系列已删除」 |
| [settings-account.png](settings-account.png) | 设置页默认「账号」分类，右侧只显示账号内容 |
| [settings-desktop.png](settings-desktop.png) | 点击左侧「桌面行为」后右侧只显示桌面行为与随身日程外观 |
| [slider-thumb.png](slider-thumb.png) | 透明度滑块 3 倍放大：圆形滑块、圆角轨道 |

复现命令（从仓库根运行，使用仓库内便携 SDK）：

~~~powershell
$root = (Resolve-Path windows/.tools/dotnet).Path
$env:DOTNET_ROOT = $root
$env:DOTNET_MULTILEVEL_LOOKUP = '0'
& "$root/dotnet.exe" run --project windows/acceptance/2026-12-23/win-picker-editor/VisualAcceptance.csproj -c Release -p:NuGetAudit=false -- windows/acceptance/2026-12-23/win-picker-editor
~~~

## 服务端契约依赖

`deleted_at` 与重复删除软删除由同批 Web/Server 改动提供（`PersonalEvent.deleted_at`、`delete_event` 对重复系列写 `deleted_at`、snapshot 仍返回该行）。Windows 端同时兼容旧 `deleted_id` 回执与新 `event.deleted_at` 回执。若服务端仍是旧版本（重复删除直接删行），Windows 端在收到旧 `deleted_id` 回执时会先本地软删除保留历史，但下一次快照会因服务端不再返回该行而丢失历史；因此该功能需要服务端契约一起上线。

## 未验证项

- 未在真实桌面会话抓屏；本验收是离屏 `RenderTargetBitmap` 真实控件渲染，不是真实屏幕截图。未验证真实鼠标拖动滑块、点击时间线/列表、键盘方向键与 Tab 焦点顺序。
- 未验证真实账号、真实服务端删除/快照、账号切换、会话过期与多端同步；mock transport 仅覆盖合成数据。
- 未验证 DPI/多显示器、托盘/锁屏恢复、焦点激活与真实窗口居中位置。
- 未发布安装包，未改版本号。
