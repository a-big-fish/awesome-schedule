# Web 日视图日期块三行 + 副工具栏直接展开期限图例验收

日期：2026-12-22（北京时间，周二）。基线：`main` `e32794c`，工作区包含本次未提交的 Web 实现。验收只读取当前实现，不提交、不推送。

## 环境

- 本地隔离服务：`APP_MODE=local`、`STORAGE_BACKEND=memory`，独立 `PERFORMANCE_DB_PATH=data/test-runtime/web-date-legend-performance.sqlite3`、`LOG_DIR=data/test-runtime/web-date-legend-logs`，`AI_PROVIDER=static`、`EVENT_TEXT_PARSER_ENGINE=rules`、`SPEECH_MODE=0`、`CALENDAR_SYNC_NOTIFICATIONS=false`、`PERFORMANCE_ENABLED=false`。
- 单端口 `127.0.0.1:8915`，内存 mapper 中的合成数据在服务退出后消失。未访问生产、远程 PostgreSQL、真实账号、真实日程或对象存储。
- 浏览器：本机 Edge headless CDP（`C:/Program Files (x86)/Microsoft/Edge/Application/msedge.exe`），由 Node 22 内置 WebSocket 驱动；浅色背景、`deviceScaleFactor=1`。
- 浏览器缩放用 CDP `Emulation.setDeviceMetricsOverride` 模拟：CSS 视口 = 物理窗口 ÷ 缩放，例如 480×540 在 90% 缩放下按 533×600 的 CSS 视口布局，截图仍保存为 533×600 的 CSS 像素图。每张截图的物理窗口、缩放和 CSS 视口都记录在 `manifest.json` 中。
- 临时脚本在 `docs/tasks/20261222-web-date-legend/`（`serve_synthetic.py`、`capture.mjs`、`manifest.mjs`），运行数据在 `data/test-runtime/`，均未提交。

## 合成数据

`serve_synthetic.py` 以运行当天（2026-12-22，周二）为基准生成与 `web-date-weekday` 相同的 34 条合成日程，全部标题为合成文本，便于两次验收对比：

- 当天 2026-12-22 的日视图计数为 8 项：`临期 电话沟通`（10:45–11:15）、`项目周会`（11:30–12:30）、`模拟面试`（13:00–14:30）、`简历优化`（16:30–17:30）、`重复 每日背单词`（18:30–19:30，周一至周五重复）、`跨天 项目冲刺`（22:00 至 12-24 09:00）、`跨天 面试准备`（12-21 20:00 至 12-23 12:00）、`已废除 旧计划`（已废除，默认过滤隐藏）。计数沿用现有 `len(views)` 口径，包含已废除项，因此显示 `8 项安排`；用户截图里的 `7 项安排` 是真实数据，合成数据不追求同样的数字。
- 本周 2026-12-21 至 12-27 共 26 项（含重复任务在周一至周五的展开），包含 3 个跨天任务、1 个已完成、1 个已废除，覆盖面试、会议、笔试、个人事项。
- 2026 年 12 月共 34 项（含重复任务在月内的展开），用于月视图。
- 五档期限色均有样本：常态（12-29 `年末整理` 等超过 72 小时）、72 小时内、24 小时内、6 小时内、1 小时内；另有重复、已完成、已废除和跨天任务。

## 设计与实现

- **日视图日期块三行**：第一行星期几（如 `星期二`，16px / 700 / `var(--text)`），第二行日期（如 `2026-12-22`，16px / 700 / `var(--text)`，与星期几同字号同字重，`tabular-nums`），第三行条目数（如 `8 项安排`，12px / 700 / `#33456e`）。三行各自独立成行，行间距 1px，整体仍居中夹在翻页箭头之间。
- **周/月视图保持同一节奏**：周视图第一行 `2026 年 12 月`（16px / 700）、第二行周范围 `12-21 — 12-27`（16px / 700）、第三行 `26 项安排`（12px / 700）；月视图第一行 `2026 年 12 月`、第二行 `34 项安排`（没有日期行，空日期行用 `:empty` 隐藏）。这样日/周/月都是“标题 + 日期（或范围）+ 计数”的三行结构，月视图只有两行。
- **SSR 首屏**：`_personal_calendar_toolbar.html` 的日期块新增 `<span class="calendar-date-value" data-calendar-period-date>`；`_dashboard_context` 新增 `period_date`（日 `YYYY-MM-DD`、周 `MM-DD — MM-DD`、月空字符串），`period_meta` 改为只表示计数（`N 项安排`）。
- **客户端导航**：`personal_calendar_model.js` 新增并导出 `periodDate(ctx)`；`periodMeta(ctx)` 改为只返回计数；`personal_calendar_data.js` 的 `render()` 同时更新 `.calendar-date-navigation strong`（星期/月）、`[data-calendar-period-date]`（日期/范围）和 `[data-calendar-period-meta]`（计数）。
- **期限图例直接展开**：删除日期旁的紧凑 `期限` 按钮和 Popover（`calendar-deadline-legend-toggle` / `calendar-deadline-legend-panel` 不再出现在页面中），把五档色标与文案直接放进副工具栏：`期限紧迫度（临期自动优先级 21–30，边线为手动优先级）` 作为标题独占一行，下面依次是 `超过72小时 · 常态`、`72小时内`、`24小时内`、`6小时内`、`1小时内 / 逾期`，每项带对应色标（12×10）。图例是 `role="group" aria-label="期限紧迫度对照表"`，色标 `aria-hidden`，含义由文字承担。
- **副工具栏布局**：副工具栏改为可换行的 flex，顺序为提示文字、图例、`切换全部日程` / `收起顶部`。图例 `flex: 1 1 320px` 可在剩余空间内换行，标题独占一行、五档条目在窄屏折成多行；操作按钮 `flex: none; margin-left: auto`，始终右对齐且不与图例重叠。`≤640px` 隐藏左侧 `北京时间 · 跨天安排连续展示`（用户允许缩短/隐藏），图例字号降为 10px；`≤420px` 日期块 15px / 15px / 11px。
- **顶部折叠**：图例在副工具栏内，副工具栏本身不会因折叠而隐藏，所以折叠后图例仍然可见；折叠只隐藏页头、跨天条和提示文字（沿用既有行为）。`收起顶部` / `展开顶部` 按钮位置与语义不变。
- **341×384 展开时的浮动气泡**：顶部展开后副工具栏下移到右下角，浮动 `新点子` 气泡会盖住 `收起顶部` 按钮。为此在 `personal_idea_bubble.css` 增加一条极短窗口规则：`@media (max-height: 480px)` 且顶部展开（`body.personal-dashboard-page:not(.calendar-top-collapsed)`）时隐藏浮动气泡；工具栏里的 `新点子` 按钮仍在，功能不丢失。折叠状态和 480×540 及更高的窗口保持原样。
- **未改动的行为**：顶部折叠逻辑、快速日历抽屉、周视图 5 行折叠与“展开全部 N 行”、自动优先级 21–30、五档期限色、手动优先级边线、拖拽限制、完成/废除过滤、计数口径均未改逻辑。

## 截图

`manifest.json` 保存每张截图的物理窗口、缩放、CSS 视口、页面宽高、横向溢出、控件重叠、图例与操作按钮的重叠、浮动气泡重叠、工具栏高度、副工具栏高度、日期块三行的文本/字号/字重/颜色/矩形、图例标题与五个条目的文本/矩形/是否在视口内、顶部折叠状态和客户端翻页结果。

| 文件 | 物理窗口 / 缩放（CSS 视口） | 展示内容 |
| --- | --- | --- |
| `home-day-1440x1080.png` | 1440×1080 / 100%（1440×1080） | 桌面日视图：三行日期块 `星期二`（16px/700）、`2026-12-22`（16px/700）、`8 项安排`（12px/700）；副工具栏直接展开五档图例（标题一行、五档一行）与 `切换全部日程` / `收起顶部`；工具栏高 93px、副工具栏高 55px，无横向溢出、无控件/图例重叠。 |
| `home-day-next-1440x1080.png` | 1440×1080 / 100%（1440×1080） | 点击“下一个日”箭头后的客户端导航（无整页刷新）：URL 变为 `date_value=2026-12-23`，三行同步为 `星期三` / `2026-12-23` / `6 项安排`；`window.__dshNoReload` 保留。 |
| `home-week-1440x1080.png` | 1440×1080 / 100%（1440×1080） | 周视图：`2026 年 12 月` / `12-21 — 12-27` / `26 项安排` 三行；看板 5 行折叠与“展开全部 21 行”保持。 |
| `home-month-1440x1080.png` | 1440×1080 / 100%（1440×1080） | 月视图：`2026 年 12 月` / `34 项安排` 两行（无空日期行）；月网格完整显示。 |
| `half-960x1080-day.png` | 960×1080 / 100%（960×1080） | 1/2 屏日视图（默认折叠顶部）：三行日期块完整，图例标题一行 + 五档一行，提示文字按折叠规则隐藏；工具栏高 153px、副工具栏高 43px，无溢出/重叠。 |
| `half-960x1080-day-zoom90.png` | 960×1080 / 90%（1067×1200） | 同上，90% 缩放 CSS 视口；三行日期块与图例完整。 |
| `half-960x1080-day-expanded.png` | 960×1080 / 100%（960×1080） | 手动展开顶部：提示文字回归，图例与按钮仍在同一行；副工具栏高 55px。 |
| `half-960x1080-week.png` | 960×1080 / 100%（960×1080） | 1/2 屏周视图：三行周日期块，看板 5 行折叠保持。 |
| `quarter-480x540-day.png` | 480×540 / 100%（480×540） | 1/4 屏日视图：三行日期块；图例标题一行、五档一行（10px），按钮换到下一行右对齐；提示文字在 ≤640px 隐藏；工具栏高 141px、副工具栏高 91px，无溢出/重叠。 |
| `quarter-480x540-day-zoom90.png` | 480×540 / 90%（533×600） | 同上，90% 缩放 CSS 视口。 |
| `quarter-480x540-week.png` | 480×540 / 100%（480×540） | 1/4 屏周视图：三行周日期块、图例与按钮；看板内部横向滚动，页面无横向溢出。 |
| `quarter-480x540-day-quick-calendar.png` | 480×540 / 100%（480×540） | 打开快速跳转日历抽屉：抽屉覆盖左侧并带遮罩，图例与副工具栏仍在原位，日期块三行不变；无溢出/重叠。 |
| `quarter-341x384-day.png` | 341×384 / 100%（341×384） | 1/4 屏极短窗口日视图（默认折叠顶部）：三行日期块 15px/15px/11px；图例标题一行 + 五档折成两行（10px），按钮在下一行；工具栏高 185px、副工具栏高 93px，无溢出/重叠。 |
| `quarter-341x384-day-zoom90.png` | 341×384 / 90%（379×427） | 同上，90% 缩放 CSS 视口。 |
| `quarter-341x384-day-expanded.png` | 341×384 / 100%（341×384） | 手动展开顶部：页头回归，副工具栏高 107px；浮动 `新点子` 气泡在展开态隐藏，`收起顶部` 按钮不再被盖住；无控件/图例/气泡重叠。 |
| `quarter-341x384-week.png` | 341×384 / 100%（341×384） | 1/4 屏极短窗口周视图：三行周日期块与图例完整，看板内部横向滚动。 |
| `quarter-341x384-month.png` | 341×384 / 100%（341×384） | 1/4 屏极短窗口月视图：`2026 年 12 月` / `34 项安排` 两行，工具栏与月网格滚动区保持。 |

## 验证结论

- 17 张截图全部 `horizontalOverflow=false`、`overflowers=0`、`controlOverlaps=0`、`legendOverlaps=0`、`bubbleOverlaps=0`（`manifest.json` 逐张记录）。
- 图例：17 张全部 `legend.visible=true`、`legend.inViewport=true`、`legend.overflow=false`，五个条目全部在视口内；页面中 `calendar-deadline-legend-toggle` 与 `#calendar-deadline-legend-panel` 均不存在（`legendTogglePresent=false`、`legendPanelPresent=false`）；标题文案与五档文案完整。
- 日期块：日视图与周视图实测 3 个可见行、3 个不同纵坐标；月视图 2 个可见行。日视图 `星期二` / `2026-12-22` 均为 16px / 700（≤420px 为 15px / 700），`8 项安排` 为 12px / 700（≤420px 为 11px / 700）；周视图 `2026 年 12 月` / `12-21 — 12-27` 同为 16px / 700，`26 项安排` 为 12px / 700。
- SSR 首屏：`<div class="calendar-date-block"><strong>星期二</strong><span class="calendar-date-value" data-calendar-period-date>2026-12-22</span><span class="calendar-period-meta" data-calendar-period-meta>8 项安排</span></div>`；页面不再包含 `popover` 属性、图例按钮或图例面板。
- 客户端翻页：点击“下一个日”后 URL 变为 `2026-12-23`，`strong` / `[data-calendar-period-date]` / `[data-calendar-period-meta]` 同步为 `星期三` / `2026-12-23` / `6 项安排`，且 `window.__dshNoReload === true`（未整页刷新）。
- 响应式：1440×1080、960×1080（100%/90%）、480×540（100%/90%）、341×384（100%/90%）均无横向溢出、无控件重叠、无图例溢出；工具栏高度 93 / 153 / 141 / 185px，副工具栏高度 55 / 43 / 91 / 93px（月视图 1440 工具栏 77px、341 工具栏 171px，与改动前一致）。
- 现有行为：顶部折叠、快速日历（`quarter-480x540-day-quick-calendar.png` 验证抽屉仍可打开）、周视图 5 行折叠、自动优先级 21–30、期限色、优先级边线、拖拽限制、完成/废除过滤由现有 Node/pytest 用例覆盖；本次未改这些逻辑。

## 实际命令

```powershell
# 1. 启动隔离服务（后台）
uv run python docs/tasks/20261222-web-date-legend/serve_synthetic.py --port 8915

# 2. 截图（示例：桌面日视图）
node docs/tasks/20261222-web-date-legend/capture.mjs --url "http://127.0.0.1:8915/my-schedule?view=day&date_value=2026-12-22" --out "app/acceptance/2026-12-22/web-date-legend/home-day-1440x1080.png" --screen 1440x1080 --zoom 1 --report "data/test-runtime/web-date-legend/home-day-1440x1080.json" --wait-ms 1200

# 3. 客户端翻页截图
node docs/tasks/20261222-web-date-legend/capture.mjs --url "http://127.0.0.1:8915/my-schedule?view=day&date_value=2026-12-22" --out "app/acceptance/2026-12-22/web-date-legend/home-day-next-1440x1080.png" --screen 1440x1080 --zoom 1 --report "data/test-runtime/web-date-legend/home-day-next-1440x1080.json" --wait-ms 1200 --next-day

# 4. 汇总 manifest
node docs/tasks/20261222-web-date-legend/manifest.mjs

# 5. 测试
node --test tests/js/*.test.cjs
uv run pytest -q tests/test_personal_schedule_pages.py
uv run pytest -q tests
```

`capture.mjs` 通过 CDP 读取 `getComputedStyle`、`dataset` 和 `getBoundingClientRect`，并调用 `Page.captureScreenshot` 保存真实页面截图；`--screen`/`--zoom` 按物理窗口 ÷ 缩放设置 CSS 视口；`--next-day` 点击真实翻页箭头并等待本地 render 完成，同时用 `window.__dshNoReload` 判断是否整页刷新。

## 测试结果

- `node --test tests/js/*.test.cjs`：194 tests，194 pass，0 fail（`personal_calendar_model.test.cjs` 的 `periodMeta` 用例改为断言计数，并新增 `periodDate` 的日/周/月断言；`personal_calendar_data.test.cjs` 新增客户端更新日期行与计数行的源码断言）。
- `uv run pytest -q tests/test_personal_schedule_pages.py`：46 passed，1 warning（Starlette `BlockingPortal` 弃用警告）。
- `uv run pytest -q tests`：700 passed，8 skipped，2 warnings（156.49s；警告为 Starlette `BlockingPortal` 与 Pillow `getdata` 弃用提示）。

## 未验证项与说明

- 浏览器缩放是用 CDP 设置 CSS 视口模拟的，未在真实 Edge/Chrome 的缩放菜单下验证设备像素比、字体渲染和滚动条宽度差异；未验证 Firefox、Safari、触屏手势和屏幕阅读器实际朗读。
- 未验证生产部署、真实账号、真实日程、远程 PostgreSQL、对象存储；本次严格使用本地内存合成数据。
- 日视图计数仍沿用现有口径（含跨天延续分段与已废除项，已废除项在卡片上被过滤隐藏），本次只改显示格式，未改计数口径；因此合成数据下 2026-12-22 显示 `8 项安排`。
- 未逐一验证所有中间宽度（如 600–1100px 的每个像素），只覆盖任务要求的 1440×1080、960×1080、480×540、341×384 及其 90% 缩放；周视图在 ≤700px 仍使用看板内部横向滚动，页面本身不横向滚动。
- 未验证客户端从其他日期翻回今天、跨月翻页的每个组合；SSR 与客户端翻页的星期/日期/计数映射已用 HTTP 请求与 CDP 点击核对。
- 341×384 默认折叠；手动展开后副工具栏高 107px、日程卡列表从更靠下的位置开始，需要纵向滚动才能看到卡片（展开是手动选择，默认折叠状态首屏可见卡片）。顶部展开时浮动 `新点子` 气泡被隐藏（`max-height: 480px` 规则），折叠状态和 ≥481px 高度的窗口保持原样；工具栏 `新点子` 按钮始终可用。
- 图例在 ≤640px 使用 10px 字号、标题独占一行、五档条目在 341px 宽下折成两行；截图目视可读，但未用无障碍工具或强制高对比模式验证。
- 1/2 屏折叠后页头（含移动导航按钮）被隐藏，需要先点“展开顶部”才能使用顶部导航链接；这是既有行为，本次未改。
- 最终截图与测试是在 `main` `e32794c` 上采集的；本次在共享文件中的改动限制在：`_personal_calendar_toolbar.html`（日期块三行、图例移入副工具栏、删除图例按钮/Popover）、`personal_calendar_workspace.css`（日期块/图例/副工具栏/≤640 与 ≤420 规则）、`personal_idea_bubble.css`（极短窗口展开态隐藏气泡）、`personal_calendar_model.js`（`periodDate`、`periodMeta`）、`personal_calendar_data.js`（`render()` 更新日期行）、`personal_schedule_controller.py`（`period_date` 与 `period_meta`）、`tests/test_personal_schedule_pages.py`、`tests/js/personal_calendar_model.test.cjs`、`tests/js/personal_calendar_data.test.cjs`。未改 Android/Windows 文件，未改详情/编辑路由、优先级控件、拖拽或过滤逻辑。
- `logs/web.md` 未在本次修改（留给主 Agent 集成时统一追加，避免与并行任务重叠）。
