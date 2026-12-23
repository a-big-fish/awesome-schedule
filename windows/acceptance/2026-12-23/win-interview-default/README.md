# Windows「我的面试」默认页、面试分组与按钮尺寸验收

基线 `c7c5c59`（`main`）。2026-12-23 实测，仅涉及 Windows 原生客户端。账号、日程、面经、简历页与图片均为合成；mock `HttpMessageHandler` 不连接真实服务；临时缓存目录在结束后删除。

## 本轮改动

1. **默认入口改为简历 + 日程 + 面试计划**：左侧「我的面试」改为 `InterviewWorkspace.ShowInterviewHome`，默认打开 `ShowResumeAsync` 的简历/日程/面试计划工作区；页面标题为「我的面试」，副标题说明简历、日程与面试计划。面试列表保留为次级入口：简历页工具栏新增「面试列表」，列表页工具栏的「我的简历」改为「返回简历」；两页导航高亮仍为「我的面试」。
2. **面试列表按待进行 / 已结束分组**：新增纯投影 `InterviewListProjection`（`Services/InterviewListProjection.cs`），按 `CompletedAt`、`CancelledAt` 与 `EndAt <= now` 区分已结束，其余为待进行；待进行按开始时间升序、已结束按开始时间降序；保留标题/岗位/备注搜索、全部/待进行/已结束筛选、20 条分页与已删除隐藏。列表显示汇总计数与分组标题（「待进行面试 · 共 N 场」「已结束面试 · 共 N 场」），卡片补充「已完成」「已取消」标记。
3. **全天/零时长事件单独处理**：`EventData` 增加只读可选 `AllDay`（对应服务端已有的 `all_day`，不新增服务端字段、不改用户数据）。`InterviewListProjection.IsAllDayOrZeroDuration` 同时识别 `all_day`、本地 00:00–00:00 跨日与零时长。列表不删除这些记录，而是放入默认折叠的「全天 / 其他 · N」区，并说明它们通常不是真正的面试；「开题ppt」显示为「2026-12-11 · 全天」而不是「00:00 — 00:00」。日程时间线把全天事件显示为时间线顶部的紧凑条，不再画成占满全天的卡片；面试计划把全天事件放入「全天 / 其他」折叠区，并隐藏已删除记录。
4. **操作按钮尺寸统一**：新增 `InterviewButton`，列表卡片操作（查看日程、点击入会、简历、面经 · …、＋ 记录面经）、列表/简历页工具栏、搜索与分页按钮统一为高 38、内边距 14/0、字号 13；「＋ 添加面试」「＋ 记录面经」保留蓝色主按钮样式；面经长标题用省略号并保留完整提示。筛选框与下拉框同高 38。简历 PDF 预览的上一页/下一页/缩小/放大/适应宽度按钮同步为同一尺寸。
5. **保持现有行为**：简历缓存读取、服务端版本比较、上传/替换、取消上传、上一版本、分页预览、日程时间线、面试计划、面经关联、离线提示、账号校验、软删除隐藏均保留；`ShowResumeAsync` 的 generation/账号/缓存校验与上传逻辑未改。

## 自动回归

- `dotnet build windows/AwesomeInterview.NativeDemo/AwesomeInterview.NativeDemo.csproj -c Release`：0 错误，3 个既有警告。
- `dotnet run --project windows/AwesomeInterview.NativeChecks/AwesomeInterview.NativeChecks.csproj -c Release`：**626 项通过**（基线 609 项，新增 17 项 `InterviewListChecks`）。

新增检查覆盖：`all_day` 反序列化；`all_day`、00:00–00:00 跨日与零时长识别；00:00–01:00 与 23:00–00:00 仍视为定时；过去日期、已完成、已取消的结束判定；待进行/已结束分组与排序；全天/零时长不进入定时分组；已删除与非面试类型隐藏；标题/岗位/备注搜索；待进行/已结束筛选；全天日期文案、多日全天、跨午夜结束日期、非午夜零时长文案。

## 真实 WPF 控件合成验收

`Program.cs` 加载真实 `App.xaml` 资源，使用真实 `Window`、`InterviewWorkspace`、`SchedulePages`、`ExperienceWorkspace`、`DocumentPageViewer`、`ComboBox`、`TextBox`、`Expander` 等控件，通过反射驱动生产方法；账号 `fixture`、11 条合成日程（含 3 条全天、1 条已取消、1 条已完成、1 条已删除、1 条非面试）、1 篇关联面经、2 个合成简历版本。共 **48 项通过**。

| 截图 | 内容 |
| --- | --- |
| [01-default-interview-home.png](01-default-interview-home.png) | 默认「我的面试」：简历 PDF + 日程时间线（含全天条）+ 面试计划（今日/未来/已结束/全天·其他） |
| [02-interview-list-upcoming.png](02-interview-list-upcoming.png) | 从默认页进入「面试列表」：汇总计数、待进行分组、卡片操作按钮 |
| [03-interview-list-finished.png](03-interview-list-finished.png) | 已结束分组：过去日期、已完成、已取消，以及全天/其他入口 |
| [04-interview-list-allday.png](04-interview-list-allday.png) | 展开「全天 / 其他」：开题ppt 显示「2026-12-11 · 全天」，不混入定时分组 |
| [05-card-actions.png](05-card-actions.png) | 面试卡片操作按钮 2 倍裁切：查看日程/简历/＋ 记录面经 同高同内边距同字号 |
| [06-resume-previous-version.png](06-resume-previous-version.png) | 点击「查看上一版本」：显示上一版本反馈与合成 v1 页面 |
| [07-default-plan-allday.png](07-default-plan-allday.png) | 面试计划展开「全天 / 其他」：开题ppt 等全天事件 |
| [08-list-filter-finished.png](08-list-filter-finished.png) | 状态筛选「已结束」：只显示已结束分组与对应全天事件 |
| [09-list-search.png](09-list-search.png) | 搜索「前端」：只剩匹配面试 |

复现命令（从仓库根运行，使用仓库内便携 SDK）：

~~~powershell
$root = (Resolve-Path windows/.tools/dotnet).Path
$env:DOTNET_ROOT = $root
$env:DOTNET_MULTILEVEL_LOOKUP = '0'
& "$root/dotnet.exe" run --project windows/acceptance/2026-12-23/win-interview-default/VisualAcceptance.csproj -c Release -p:NuGetAudit=false -- windows/acceptance/2026-12-23/win-interview-default
~~~

## 全天/零时长判断说明

- 识别方式：服务端 `all_day` 为 true；或本地开始/结束均为 00:00 且跨日（旧数据与 Android 草稿）；或结束不晚于开始（零时长）。
- 处理方式：不删除、不改写用户数据，也不改服务端契约。面试列表把它们放进默认折叠的「全天 / 其他」区并说明；时间线显示为顶部紧凑条；计划放进「全天 / 其他」折叠区。这样「开题ppt」这类没有具体时段的记录不会和正常面试混在一起，但仍可查看日程、关联面经或记录面经。非午夜的零时长事件显示为「yyyy-MM-dd HH:mm · 无具体时段」。
- `EventData.AllDay` 只用于读取；Windows 编辑日程时仍不发送 `all_day`，避免把非全天时间误标为全天（服务端对已有全天日程会按起止时间重算）。

## 未验证项

- 未在真实桌面会话抓屏；本验收是离屏 `RenderTargetBitmap` 真实控件渲染，不是真实屏幕截图。未验证真实鼠标点击、键盘 Tab/焦点顺序、悬停与按压态。
- 未渲染完整主窗口侧栏，也未模拟真实侧栏点击；默认入口通过调用与侧栏绑定的 `ShowInterviewHome` 验证，侧栏绑定本身是 `MainWindow` 的一行改动。
- 未验证 DPI/多显示器、窗口缩放/最大化、托盘/锁屏恢复、真实窗口居中位置。
- 未验证真实账号、真实服务端快照/简历接口、真实 PDF 解析与上传文件对话框、账号切换、会话过期、纯离线模式下的简历与列表；mock transport 仅覆盖合成数据。
- 未验证超过 20 条时的分页按钮点击与页码显示（合成数据为 6 条定时面试，单页）；分页逻辑保留并按总数计算。
- 未发布安装包，未改版本号，未提交/推送。
