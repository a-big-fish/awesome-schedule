# 期限自动优先级 21–30 的 WPF 控件验收

环境为当前 Windows 主机（2026-12-21，北京时间）、Release 构建、基线 `b0c66cf` 加本轮未提交的 Windows 自动优先级实现。独立 fixture 进程直接编译 `windows/AwesomeInterview.NativeDemo/**/*.cs` 与 `App.xaml`，创建真实 `MainWindow` 后通过反射取得 `SchedulePages`，调用 `CalendarEntry`、`BuildDeadlineLegend`、`CalendarTimelineLayout.Arrange` 和 `ShowEditor`。WPF `RenderTargetBitmap` 离屏绘制真实控件，四张图均为合成数据，不是用户桌面的屏幕截图。

fixture 工程位于 `data/test-runtime/auto-priority-fixture/`（`data/` 已被 Git 忽略，不随提交入库）。运行命令：

```powershell
windows/.tools/dotnet/dotnet.exe run --project data/test-runtime/auto-priority-fixture/Fixture.csproj -c Release -- "E:\Practice\awesome interview\windows\acceptance\2026-12-21\auto-priority"
```

结果：`WROTE ... auto-priority-cards.png 1180x1241`、`auto-priority-timeline.png 1200x1115`、`auto-priority-legend.png 1120x171`、`auto-priority-editor.png 1280x850`，最后输出 `OK`。

## 合成数据与隔离

- 所有日程均为 fixture 内构造的合成事件，标题为“剩余 80h”“剩余 72h”等场景名，不含真实日程、账号、邮箱、简历或聊天内容。
- 数据根目录通过反射重定向到临时目录，并写入合成的 `desktop-settings.json`；真实 `%LocalAppData%\AwesomeInterviewNative` 指针文件未改动。
- 未登录、未启动同步、未请求网络；`MainWindow` 未显示，`Loaded` 中的 `RestoreAsync` 与更新检查未运行。fixture 创建后立即隐藏并释放了 `MainWindow` 构造时创建的托盘图标。
- 剩余时间按 fixture 运行时的主机时钟计算；卡片上的生效优先级、期限底色和边线颜色均由当前实现实时计算。

## 截图

| 文件 | 尺寸 | 内容 |
| --- | --- | --- |
| [auto-priority-cards.png](auto-priority-cards.png) | 1180×1241 | 15 张真实 `CalendarEntry` 卡片：剩余 80h（回退手动 20）、72h（手动 19→21）、48h（18→22）、36h（17→23）、24h（16→24）、18h（15→25）、12h（14→26）、6h（13→27）、3h（12→28）、2h（11→29）、1h（10→30）、逾期 2h（9→30），以及重复（手动 8→8）、已完成（手动 7→7）、已废除（手动 1→1）。卡片显示生效优先级与期限底色；活动卡片的左侧边线为手动优先级色阶。重复/完成/废除即使剩余 1h 也不参与自动优先级。 |
| [auto-priority-timeline.png](auto-priority-timeline.png) | 1200×1115 | 合成日 2026-12-21 的 24 小时时间轴，10:00–13:00 片段内两张重叠卡片：临期自动优先级 30（手动优先级 5，底色为 1 小时内期限色）在左，手动优先级 20（剩余 80h，常态底色）在右。位置由 `CalendarTimelineLayout.Arrange` 计算，卡片为真实 `CalendarEntry`。 |
| [auto-priority-legend.png](auto-priority-legend.png) | 1120×171 | `BuildDeadlineLegend` 真实图例：标题“期限紧迫度（临期自动优先级 21–30，边线为手动优先级）”和五档色标（超过72小时·常态、72小时内、24小时内、6小时内、1小时内/逾期）。 |
| [auto-priority-editor.png](auto-priority-editor.png) | 1280×850 | `ShowEditor(null)` 打开的新建日程页：手动优先级滑块“优先级 10 / 20”（范围 1–20），系统提醒默认仅勾选“开始时”，其余提醒未选中。 |

## 验证结论

- 卡片生效优先级与阈值一致：80h 回退手动 20；72/48/36/24/18/12/6/3/2/1h 分别为 21/22/23/24/25/26/27/28/29/30；逾期为 30；重复、已完成、已废除保持手动 8/7/1。
- 期限底色与 `CalendarDeadlinePalette` 四档一致：72h 内为 `#FFF7E7`，24h 内为 `#FFF0D5`，6h 内为 `#FCE4DC`，1h 内/逾期为 `#FBE1E5`；超过 72h、重复为常态 `#F1F4F8`；已完成/已废除沿用既有 `#EFF2F5`/`#F9E9E9`。
- 活动卡片的左侧边线仍为手动优先级色阶（1–20），自动优先级不改变边线；已完成/已废除沿用既有固定边线样式（`#8492A6`/`#BA7B80`），这是当前实现。
- 时间轴重叠时，生效优先级 30 的临期卡片排在左列，手动优先级 20 的卡片排在右列，符合 `CalendarTimelineLayout.Arrange` 的排序与分列规则。
- 图例标题与五档色标来自真实 `BuildDeadlineLegend`，文案与当前实现一致。
- 编辑器显示手动优先级滑块 1–20 与提醒默认值，未出现自动优先级 21–30 的输入项。

## 未验证项

- 未验证真实桌面窗口交互（鼠标拖动、键盘操作、点击卡片打开详情、保存日程）。
- 未验证真实通知投递、托盘驻留、多显示器、混合 DPI 与窗口缩放。
- 未验证真实账号登录、同步、离线缓存与账号切换；本 fixture 不访问真实日程/账号/网络。
- 编辑器截图为离屏渲染的页面，不是真实桌面窗口截图；侧栏显示“尚未登录”是因为 fixture 通过反射设置快照后未触发仓库变更事件，与上一轮 `deadline-reminder` 验收一致。
- 时间轴卡片的位置使用固定合成日片段，生效优先级与期限底色按当前主机时钟计算；未验证跨天、重复系列在时间轴上的实际排布。
