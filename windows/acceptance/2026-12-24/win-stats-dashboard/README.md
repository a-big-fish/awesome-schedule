# Windows 统计看板：平滑曲线与置顶

基线 `efb58f3`（`main`），2026-12-28 复验，仅涉及 Windows 原生客户端。统计 JSON 由验收程序合成，仓库使用 mock transport 与临时缓存目录（结束后删除）；不读取真实账号、桌面或图片。

## 需求与契约

在「账号 / 我的」页和「设置与版本 → 账号」分类展示「统计看板」，用四条不同颜色的平滑曲线展示最近 30 天每日完成、未完成、过期未完成与新建任务。

- 接口：`GET /api/mobile/v1/stats/daily?days=30`（移动 API，`days` 1–90，默认 30）。
- 响应字段：`timezone`、`range { days, start, end }`、`days [{ date, completed, unfinished, expired, created }]`、`totals { completed, unfinished, expired, created }`；`days` 从旧到新，日期按 `Asia/Shanghai`。
- Windows 通过现有 `Repository.Api.GetAsync<DailyStats>("api/mobile/v1/stats/daily?days=30")` 加载，沿用 `NativeApi` 的会话 Cookie（与其他移动 API 调用一致），不额外发送 Bearer 头。

## 实现

- `Services/DailyStats.cs`：`DailyStats` / `DailyStatsRange` / `DailyStatsDay` / `DailyStatsTotals` 数据模型，`System.Text.Json` 按 `Wire.Json` 的 snake_case 规则反序列化；字段缺失时回退为空列表 / 0，不抛异常。
- `Services/StatsChartGeometry.cs`：纯投影，供 WPF 控件与 NativeChecks 共用。固定四条序列（完成绿 `#16A34A`、未完成橙 `#EA580C`、过期未完成灰 `#94A3B8`、新建蓝 `#2563EB`），每天一个点；最大值缩放取四条序列的全局最大值，全 0 时保持 1；日期轴最多 6 个等距标签（含首尾，格式 `MM-dd`）；Y 轴刻度为 0 到最大值的整数；空响应 `HasData=false`。
  - 平滑曲线：`Curve` 用单调三次 Hermite 插值（Fritsch-Carlson 切线限制）计算每个数据点的切线，再转成三次贝塞尔控制点；`CurveGeometry` 用 `StreamGeometry.BezierTo` 生成路径。曲线经过每个数据点，单调切线避免过冲，控制点再按绘图区上下界钳制，保证曲线 y 值不越出绘图区。1 个点不生成曲线段（只画数据点），2 个点生成一条直线型平滑段，空数据不生成曲线，全 0 数据为基线上的水平曲线。不引入外部图表库。
- `Controls/StatsChart.cs`：`StatsChart`（`Grid`）由真实 WPF 控件组成：图例 `WrapPanel`（色条 + 标签）、`StatsPlot`（`FrameworkElement.OnRender` 绘制网格、Y 轴刻度、日期标签、四条平滑曲线与数据点）、合计文本、范围/时区文本、空数据提示。宽度随容器伸缩，高度固定 220；`AutomationProperties.Name` 暴露汇总信息。
- `Pages/StatsDashboard.cs`：账号页与设置页复用的「统计看板」区块。先显示「正在加载统计…」，异步请求不阻塞页面；成功显示图表并隐藏状态；失败显示「统计加载失败：…」与「重新加载统计」按钮；离线显示「当前离线，统计看板需要联网后加载。」并可重试；未登录显示「登录后可查看最近 30 天的统计看板。」；会话过期显示「登录已过期，重新登录后可查看统计看板。」。加载完成后校验当前页面/账号未切换，避免旧响应覆盖新页面。`Add` 返回区块 `StackPanel`，便于调用方设置间距。
- `Pages/SettingsPage.cs`：「账号」分类把统计看板移到最上方（标题之后、账号资料/登录表单之前）；未登录/会话过期、资料加载中、已登录三条路径都先显示统计看板，再显示原有内容。
- `Pages/AccountPage.cs`：已登录视图把统计卡片移到账号信息之前；登录表单视图把统计卡片移到登录表单之前；未登录、会话过期提示与重试逻辑不变。
- 未改现有账号、登录、退出、设置逻辑；未改 Web/Android 文件。

## 自动回归

- `dotnet build windows/AwesomeInterview.NativeDemo/AwesomeInterview.NativeDemo.csproj -c Release`：0 错误，3 个既有警告。
- `dotnet run --project windows/AwesomeInterview.NativeChecks/AwesomeInterview.NativeChecks.csproj -c Release`：**734 项通过**（基线 722，新增 12 项 `StatsDashboardChecks`）。
- 新增检查覆盖：平滑曲线每个间隔一个三次段、经过每个数据点、控制点不越出绘图区、曲线在点间弯曲而非直线、`StreamGeometry` 路径含 `M`/`C` 贝塞尔命令、曲线几何边界在绘图区内、全 0 水平曲线、空数据/单点无曲线段、两点一条平滑段、尖峰不越界；原有契约反序列化、四条序列、最大值缩放、日期标签、Y 轴刻度、空响应与单日检查保留。

## 真实 WPF 控件合成验收

`Program.cs` 加载真实 `App.xaml` 资源，直接实例化生产 `StatsChart`、`StatsDashboard`、`SettingsPage` 与 `AccountPage`，在离屏 `Window` 中布局、加载并渲染。共 **49 项通过**（基线 39，新增 10 项页面置顶检查）。

覆盖：

- 四条平滑曲线、图例、合计、范围/时区、6 个日期标签、最大值缩放、图表无障碍汇总名称。
- 640px 与 420px 宽度下图表随窗口收缩且不溢出。
- 空响应显示「暂无统计数据」并隐藏图例/绘图/合计；全 0 数据仍显示图表且缩放为 1；单日数据保留一个日期标签。
- 共享区块：加载中不阻塞页面（请求挂起时 `Add` 已返回、图表隐藏）、成功后显示图表、请求路径与查询为 `GET /api/mobile/v1/stats/daily?days=30`、失败提示与重试按钮、离线提示且不发请求、未登录提示且不发请求、会话过期提示且不发请求。
- 页面置顶：真实 `SettingsPage`「账号」分类（已登录、未登录、会话过期）与真实 `AccountPage`（已登录、登录表单、会话过期）中，统计看板标题位于账号资料/登录表单之前；未登录与会话过期提示保留。页面检查使用合成 `MainWindow` 外壳（仅注入页面所需字段），不启动托盘、更新或真实网络。

| 截图 | 内容 |
| --- | --- |
| [01-stats-chart-640.png](01-stats-chart-640.png) | 640px 合成 30 天数据：四条平滑曲线、图例、日期轴、合计与范围 |
| [02-stats-chart-420.png](02-stats-chart-420.png) | 420px 窄宽度：平滑曲线随宽度收缩、不溢出 |
| [03-stats-empty.png](03-stats-empty.png) | 空响应：显示「暂无统计数据」 |
| [04-stats-all-zero.png](04-stats-all-zero.png) | 30 天全 0：仍显示图表，缩放为 1，曲线贴合基线 |
| [05-stats-single-day.png](05-stats-single-day.png) | 单日数据：一个日期标签与居中数据点 |
| [06-stats-loading.png](06-stats-loading.png) | 共享区块加载中：「正在加载统计…」 |
| [07-stats-dashboard-640.png](07-stats-dashboard-640.png) | 共享区块加载成功：640px 卡片 |
| [08-stats-dashboard-420.png](08-stats-dashboard-420.png) | 共享区块加载成功：420px 窄宽度 |
| [09-stats-failure.png](09-stats-failure.png) | 请求失败：失败提示与「重新加载统计」 |
| [10-stats-offline.png](10-stats-offline.png) | 离线：离线提示与重试按钮 |
| [11-stats-signed-out.png](11-stats-signed-out.png) | 未登录：登录提示 |
| [12-stats-expired.png](12-stats-expired.png) | 会话过期：重新登录提示 |
| [13-settings-account-1100.png](13-settings-account-1100.png) | 设置「账号」分类（已登录）：统计看板在账号资料之前 |
| [14-settings-account-640.png](14-settings-account-640.png) | 设置「账号」分类（已登录）640px：统计看板在顶部 |
| [15-settings-signed-out-1100.png](15-settings-signed-out-1100.png) | 设置「账号」分类（未登录）：统计看板在登录表单之前 |
| [16-settings-expired-1100.png](16-settings-expired-1100.png) | 设置「账号」分类（会话过期）：统计看板在登录表单之前 |
| [17-account-page-1100.png](17-account-page-1100.png) | 账号页（已登录）：统计看板在账号信息之前 |
| [18-account-page-640.png](18-account-page-640.png) | 账号页（已登录）640px：统计看板在顶部 |
| [19-account-login-1100.png](19-account-login-1100.png) | 账号页（未登录）：统计看板在登录表单之前 |
| [20-account-login-640.png](20-account-login-640.png) | 账号页（未登录）640px：统计看板在顶部 |
| [21-account-expired-1100.png](21-account-expired-1100.png) | 账号页（会话过期）：统计看板在登录表单之前 |

复现命令（从仓库根运行，使用仓库内便携 SDK）：

~~~powershell
$root = (Resolve-Path windows/.tools/dotnet).Path
$env:DOTNET_ROOT = $root
$env:DOTNET_MULTILEVEL_LOOKUP = '0'
& "$root/dotnet.exe" run --project windows/acceptance/2026-12-24/win-stats-dashboard/VisualAcceptance.csproj -c Release -p:NuGetAudit=false -- windows/acceptance/2026-12-24/win-stats-dashboard
~~~

## 未验证项

- 服务端 `GET /api/mobile/v1/stats/daily` 由同批 Web 线实现；本机当前服务端代码尚无该路由，未做真实 HTTP 联调。接口就绪后按同一契约接入，Windows 端无需改字段。
- Windows 使用现有 `NativeApi` 会话 Cookie，未单独验证 Bearer 头；若服务端只接受 Bearer，需要服务端同时接受 Windows 会话 Cookie（与其他移动 API 一致）。
- 未在真实桌面会话抓屏；本验收是离屏 `RenderTargetBitmap` 真实控件渲染，不是真实屏幕截图。
- 页面置顶检查使用合成 `MainWindow` 外壳，未渲染完整主窗口侧栏、页面标题与滚动容器；未用真实鼠标/键盘走查、未验证 DPI/多显示器、真实账号与本地设置目录。
- 未发布安装包，未改版本号，未提交/推送。
