# Web 1/4 与 1/2 屏布局修复、顶部折叠与图例日期整理验收

日期：2026-12-22（北京时间）。基线：`main` `e30abae`，工作区包含本次未提交的 Web 实现。验收只读取当前实现，不提交、不推送。

## 环境

- 本地隔离服务：`APP_MODE=local`、`STORAGE_BACKEND=memory`，独立 `PERFORMANCE_DB_PATH=data/test-runtime/web-layout-performance.sqlite3`、`LOG_DIR=data/test-runtime/web-layout-logs`，`AI_PROVIDER=static`、`EVENT_TEXT_PARSER_ENGINE=rules`、`SPEECH_MODE=0`、`CALENDAR_SYNC_NOTIFICATIONS=false`、`PERFORMANCE_ENABLED=false`。
- 单端口 `127.0.0.1:8913`，内存 mapper 中的合成数据在服务退出后消失。未访问生产、远程 PostgreSQL、真实账号、真实日程或对象存储。
- 浏览器：本机 Edge headless CDP（`C:/Program Files (x86)/Microsoft/Edge/Application/msedge.exe` 159），由 Node 22 内置 WebSocket 驱动；浅色背景、`deviceScaleFactor=1`。
- 浏览器缩放用 CDP `Emulation.setDeviceMetricsOverride` 模拟：CSS 视口 = 物理窗口 ÷ 缩放，例如 480×540 在 90% 缩放下按 533×600 的 CSS 视口布局，截图仍保存为 533×600 的 CSS 像素图（真实浏览器在 90% 缩放下会把它显示为 480×540 物理像素）。每张截图的物理窗口、缩放和 CSS 视口都记录在 `manifest.json` 中。
- 临时脚本在 `docs/tasks/20261222-web-layout-fix/`（`serve_synthetic.py`、`capture.mjs`、`interact.mjs`、`manifest.mjs`），运行数据在 `data/test-runtime/`，均未提交。

## 合成数据

`serve_synthetic.py` 以运行当天（2026-12-22，周二）为基准生成 34 条合成日程，全部标题为合成文本：

- 当天 2026-12-22 共 8 项：`临期 电话沟通`（10:45–11:15，1 小时内，自动优先级 30）、`项目周会`（11:30–12:30，6 小时内，29）、`模拟面试`（13:00–14:30，6 小时内，27）、`简历优化`（16:30–17:30，24 小时内，26）、`重复 每日背单词`（18:30–19:30，周一至周五重复，不参与期限变色）、`跨天 项目冲刺`（22:00 至 12-24 09:00，72 小时内，22）、`跨天 面试准备`（12-21 20:00 至 12-23 12:00，23）、`已废除 旧计划`（已废除，默认过滤隐藏）。
- 本周 2026-12-21 至 12-27 共 26 项（含重复任务在周一至周五的展开），包含 3 个跨天任务、1 个已完成、1 个已废除，覆盖面试、会议、笔试、个人事项。
- 2026 年 12 月共 34 项（含重复任务在月内的展开），用于月视图。
- 五档期限色均有样本：常态（12-30 `年末整理` 等超过 72 小时）、72 小时内、24 小时内、6 小时内、1 小时内；另有重复、已完成、已废除和跨天任务。

## 复现的问题（修复前）

用同一隔离服务和合成数据在 `data/test-runtime/web-layout-before/` 采集了修复前截图与报告：

- 1/4 屏 480×540 与 341×384：顶部页头、工具栏、副工具栏、整行期限图例、重复的日期标题和跨天条把首屏占满；480×540 首屏只露出第一张日程卡，341×384 首屏完全没有日程。日程卡标题在 ≤700px 被一条回归样式误设为视觉隐藏（`ae141344` 把 `.personal-event-card strong` 留在了 `.visually-hidden` 规则里），手机宽度的卡片只剩类型、时间和优先级。
- 1/2 屏 960×1080：时间表从 y=427 才开始（页头 62 + 工具栏 131 + 副工具栏 55 + 图例 60 + 标题 72 + 跨天条 71），时间表被压缩；683×768 的日程列表从 y=465 才开始。
- 月视图：≤1000px 时月网格没有自己的滚动区，`focusCalendarDate` 会把整页滚动到今天，960×1080 下 `window.scrollY=648`、工具栏顶部到 -647，480×540 下 `scrollY=416`、工具栏顶部到 -353，看起来像页面被裁切，日期导航和视图切换都不在首屏。
- 日期重复：工具栏翻页处已有 `2026 / 12 / 22`，下面 `.calendar-day-heading` 又显示 `2026-12-22 星期二 · 8 项安排`；周视图重复 `2026-12-21 — 12-27 · 26 项安排`，月视图重复 `2026 年 12 月 · 34 项安排`。

## 设计与实现

- **日期只保留在翻页处**：删除 `.calendar-day-heading`（SSR 模板与 `personal_calendar_model.js` 的日/周/月客户端标记都删除），条目数量改为翻页日期下方的紧凑计数 `calendar-period-meta`：日视图 `8 项安排`；周视图 `12-21 — 12-27 · 26 项安排`；月视图 `34 项安排`。服务端在 `_dashboard_context` 新增 `period_meta`，客户端 `personal_calendar_data.js` 用 `model.periodMeta(ctx)` 同步更新。
- **期限图例移到日期旁**：删除整行 `.calendar-deadline-legend`，在翻页日期右侧放一个紧凑按钮（五个 10px 色标 + “期限”），点击打开原生 Popover 面板（`popover` 属性，居中于视口、可 Esc/点外部关闭），面板保留五档颜色、`超过72小时 · 常态`、`72小时内`、`24小时内`、`6小时内`、`1小时内 / 逾期` 和“期限紧迫度（临期自动优先级 21–30，边线为手动优先级）”。≤420px 只显示色标，说明仍在 `aria-label`、`title` 和弹出面板里。
- **1/2 屏顶部折叠**：副工具栏新增“收起顶部/展开顶部”按钮（`data-top-toggle`，`aria-expanded`、`aria-controls="calendar-top-region"`）。折叠后隐藏页头、跨天条和副工具栏提示文字，保留翻页日期/计数/图例、添加日程、新点子、快速日历、今天、日/周/月、同步、切换全部日程和展开按钮。默认折叠条件为 `(min-width: 600px) and (max-width: 1350px)` 或 `(max-height: 480px)`，覆盖 960×1080、683×768 及 90% 缩放后的 1067×1200、759×853，也覆盖 341×384 这类极短窗口；480×540 和 1440×1080 默认展开。默认状态由页面内联脚本在首屏绘制前设置，手动选择由 `personal_calendar_top.js` 保存，在客户端导航和 resize 后保持；刷新页面回到当前视口的默认状态。
- **1/4 屏修复**：恢复 ≤700px 日程卡标题（`strong` 重新可见并 `overflow-wrap: anywhere`），让 1/4 屏的日程卡能看清标题；月视图在 ≤1000px 给月网格自己的滚动区（`max-height: calc(100dvh - 230px)`），聚焦今天时只滚动月网格，不再把工具栏滚出页面；页面本身保持无横向溢出。
- **保留的现有行为**：自动优先级 21–30、五档期限色、手动优先级边线、拖拽限制、完成/废除过滤、周视图 5 行折叠、快速日历抽屉、移动导航默认收起均未改动逻辑；周视图看板在窄宽度下仍使用看板内部横向滚动（`--board-min-width: 640px`），页面本身不横向滚动。

## 截图

`manifest.json` 保存每张截图的物理窗口、缩放、CSS 视口、页面宽高、横向溢出、控件重叠、折叠状态、页头显示、工具栏/副工具栏高度、时间表与日程列表起点、翻页日期与计数、图例状态和 24 项浏览器交互检查结果。

| 文件 | 物理窗口 / 缩放（CSS 视口） | 展示内容 |
| --- | --- | --- |
| `quarter-480x540-zoom100.png` | 480×540 / 100%（480×540） | 1/4 屏默认展开：页头、工具栏日期 `2026 / 12 / 22` 与 `8 项安排`、日期旁紧凑图例、添加日程/快速日历/新点子、今天/日周月/同步、副工具栏“切换全部日程/收起顶部”、跨天条、带标题的日程卡；无横向溢出。 |
| `quarter-480x540-zoom90.png` | 480×540 / 90%（533×600） | 同上，90% 缩放的 CSS 视口；日程卡标题、图例、跨天条完整可见。 |
| `quarter-341x384-zoom100.png` | 341×384 / 100%（341×384） | 1/4 屏极短窗口默认折叠：页头与跨天条收起，日期/计数/色标图例、添加日程、今天/日周月/同步、“切换全部日程/展开顶部”和日程卡标题都在首屏。 |
| `quarter-341x384-zoom90.png` | 341×384 / 90%（379×427） | 同上，90% 缩放；无横向溢出。 |
| `quarter-480x540-zoom100-full.png` | 480×540 / 100%（整页） | 整页：8 张日程卡（含重复任务统计、跨天任务）、右侧“接下来的安排”、未完成日程、今日已完成、页脚。 |
| `quarter-341x384-zoom100-full.png` | 341×384 / 100%（整页） | 整页：折叠顶部后的日程卡列表与堆叠的右侧栏。 |
| `quarter-341x384-zoom100-expanded.png` | 341×384 / 100%（341×384） | 手动展开顶部：页头、跨天条回归，副工具栏折成两行；无控件重叠，内容可纵向滚动。 |
| `quarter-341x384-legend-open.png` | 341×384 / 100%（341×384） | 341px 宽度下打开图例 Popover：面板宽 317px、五档色标与说明完整可读，不超出视口。 |
| `half-960x1080-zoom100-collapsed.png` | 960×1080 / 100%（960×1080） | 1/2 屏默认折叠：页头、跨天条、提示文字收起，时间表从 y=173 开始（修复前 427），首屏可见 07:00–14:00。 |
| `half-960x1080-zoom100-expanded.png` | 960×1080 / 100%（960×1080） | 点击“展开顶部”：页头、跨天条、提示文字回归，时间表从 y=320 开始，按钮文案变“收起顶部”。 |
| `half-960x1080-zoom90-collapsed.png` | 960×1080 / 90%（1067×1200） | 90% 缩放进入桌面双栏布局，默认折叠；时间表从 y=185 开始、高 950px（修复前 y=459、高 676px）。 |
| `half-960x1080-zoom90-expanded.png` | 960×1080 / 90%（1067×1200） | 展开态：页头 `display:flex`、跨天条回归，时间表从 y=328 开始。 |
| `half-683x768-zoom100-collapsed.png` | 683×768 / 100%（683×768） | 1/2 屏默认折叠：日程卡列表从 y=187 开始（修复前 465），首屏可见 5 张带标题的卡片。 |
| `half-683x768-zoom100-expanded.png` | 683×768 / 100%（683×768） | 展开态：页头、跨天条回归，日程卡列表从 y=334 开始。 |
| `half-683x768-zoom90-collapsed.png` | 683×768 / 90%（759×853） | 90% 缩放下显示时间表且默认折叠：时间表从 y=173 开始、高 563px，完整落在 853px 视口内。 |
| `half-683x768-zoom90-expanded.png` | 683×768 / 90%（759×853） | 展开态：时间表从 y=320 开始。 |
| `home-day-1440x1080.png` | 1440×1080 / 100%（1440×1080） | 桌面日视图：翻页日期 `2026 / 12 / 22` 下方 `8 项安排`，日期旁紧凑图例，无重复日期标题；时间表从 y=274 开始（桌面宽度未单独采集修复前基线；同宽度 1067 的修复前基线为 459）。 |
| `home-day-legend-open-1440x1080.png` | 1440×1080 / 100%（1440×1080） | 桌面打开图例 Popover：五档色标、说明文字、遮罩与居中面板。 |
| `home-week-1440x1080.png` | 1440×1080 / 100%（1440×1080） | 周视图：工具栏 `2026 年 12 月` + `12-21 — 12-27 · 26 项安排`，重复的周标题已移除；看板 5 行折叠与“展开全部 21 行”。 |
| `home-month-1440x1080.png` | 1440×1080 / 100%（1440×1080） | 月视图：工具栏 `2026 年 12 月` + `34 项安排`，重复的月标题已移除；月网格完整显示。 |
| `home-week-960x1080-collapsed.png` | 960×1080 / 100%（960×1080） | 1/2 屏周视图默认折叠：看板从 y=173 开始，5 行折叠与跨天条/箭头保持。 |
| `home-month-960x1080-collapsed.png` | 960×1080 / 100%（960×1080） | 1/2 屏月视图默认折叠：工具栏保持在顶部，月网格在自己的滚动区内滚动到今天（`scrollY=0`，修复前 648）。 |
| `home-week-480x540.png` | 480×540 / 100%（480×540） | 1/4 屏周视图：工具栏周范围/计数、看板表头与卡片；看板内部横向滚动，页面无横向溢出。 |
| `home-month-480x540.png` | 480×540 / 100%（480×540） | 1/4 屏月视图：工具栏保持在顶部，月网格内部滚动到今天（`scrollY=0`，修复前 416）。 |
| `home-week-341x384.png` | 341×384 / 100%（341×384） | 1/4 屏极短窗口周视图默认折叠：周范围/计数、看板表头与卡片。 |
| `home-month-341x384.png` | 341×384 / 100%（341×384） | 1/4 屏极短窗口月视图默认折叠：工具栏与月网格滚动区。 |

## 验证结论

- 26 张截图全部 `horizontalOverflow=false`、`overflowers=0`、`controlOverlaps=0`（`manifest.json` 逐张记录）。
- 浏览器交互检查 24 项全部通过：1/2 屏默认折叠、展开/收起、客户端导航保持折叠状态、翻页更新日期与计数、图例 Popover 打开与 Esc 关闭、快速日历抽屉打开与 Esc 关闭、完成/废除过滤切换、周视图折叠 5 行与展开、月视图工具栏保持在顶部、resize 保持手动选择、刷新回到当前视口默认、1/4 屏默认展开/极短窗口默认折叠。
- 1/2 屏顶部折叠收益（修复前 → 折叠后）：960×1080 时间表 y=427 → 173；960×1080@90% y=459 → 185；683×768 日程列表 y=465 → 187；683×768@90% y=451 → 173。展开态仍比修复前少一行重复标题和整行图例（960×1080 y=427 → 320）。
- 1/4 屏：480×540 日程列表 y=453 → 322，341×384 y=529 → 227（默认折叠）；日程卡标题恢复可见；月视图不再把工具栏滚出页面；页面无横向溢出。
- 现有行为：自动优先级 21–30、期限色、优先级边线、拖拽限制、完成/废除过滤、周视图 5 行折叠、快速日历抽屉由现有 Node/pytest 用例与本次交互检查覆盖并通过；本次未改拖拽与优先级计算逻辑。

## 实际命令

```powershell
# 1. 启动隔离服务（后台）
uv run python docs/tasks/20261222-web-layout-fix/serve_synthetic.py --port 8913

# 2. 截图（示例：1/2 屏默认折叠）
node docs/tasks/20261222-web-layout-fix/capture.mjs --url "http://127.0.0.1:8913/my-schedule?view=day&date_value=2026-12-22" --out "app/acceptance/2026-12-22/web-layout-fix/half-960x1080-zoom100-collapsed.png" --screen 960x1080 --zoom 1 --report "data/test-runtime/web-layout-final/half-960x1080-zoom100-collapsed.json" --wait-ms 1500

# 3. 交互检查
node docs/tasks/20261222-web-layout-fix/interact.mjs --url "http://127.0.0.1:8913/my-schedule?view=day&date_value=2026-12-22" --report "data/test-runtime/web-layout-interact.json"

# 4. 汇总 manifest
node docs/tasks/20261222-web-layout-fix/manifest.mjs

# 5. 测试
node --test tests/js/*.test.cjs
uv run pytest -q tests/test_personal_schedule_pages.py
uv run pytest -q tests
```

`capture.mjs` 通过 CDP 读取 `getComputedStyle`、`dataset` 和 `getBoundingClientRect`，并调用 `Page.captureScreenshot` 保存真实页面截图；`--screen`/`--zoom` 按物理窗口 ÷ 缩放设置 CSS 视口；`--expand-top`/`--collapse-top`/`--open-legend`/`--expand-board`/`--full-page` 用于切换状态。`interact.mjs` 通过真实 DOM 点击、CDP `Input.dispatchKeyEvent`（Esc）和 `Emulation.setDeviceMetricsOverride` 验证折叠、Popover、抽屉、焦点、断点和状态保持。

## 测试结果

- `node --test tests/js/*.test.cjs`：193 tests，193 pass，0 fail（本次新增 `personal_calendar_top.test.cjs` 2 项、`personal_calendar_model.test.cjs` 2 项；其余新增用例来自并行任务 `web-priority-delete`）。
- `uv run pytest -q tests/test_personal_schedule_pages.py`：46 passed，1 warning（Starlette `BlockingPortal` 弃用警告；并行任务 `web-priority-delete` 同时在该文件新增了 1 项优先级锁定用例）。
- `uv run pytest -q tests`：1 failed，698 passed，8 skipped，2 warnings（153.21s）。唯一失败为 `tests/test_calendar_sync.py::test_priority_sync_defaults_to_normal_and_legacy_edits_preserve_existing_priority`：并行任务 `web-priority-delete` 让临期日程的编辑页不再渲染优先级滑块（改为“日程逼近结束日期，暂不允许调整优先级。”），该用例仍断言编辑页存在 `<input type="range" name="priority" ...>`。该失败与本次布局/图例/日期改动无关（本次未改编辑页优先级控件），需要并行任务更新该用例或调整行为后复跑。
- 浏览器交互检查：24 passed，0 failed。
- 截图报告：26 张全部无横向溢出、无控件重叠、无页面级溢出元素。

## 未验证项与说明

- 浏览器缩放是用 CDP 设置 CSS 视口模拟的，未在真实 Edge/Chrome 的缩放菜单下验证设备像素比、字体渲染和滚动条宽度差异；未验证 Firefox、Safari、触屏手势和屏幕阅读器实际朗读。
- 未验证生产部署、真实账号、真实日程、远程 PostgreSQL、对象存储；本次严格使用本地内存合成数据。
- 周视图在 ≤700px 仍使用看板内部横向滚动（最小宽度 640px），页面本身不横向滚动；未改为纵向堆叠卡片，也未在所有中间宽度逐一验证。
- 浮动“新点子”气泡在 ≤640px 仍固定在右下角（≤420px 为图标），可能覆盖卡片右下角空白区域；它可拖动，工具栏也始终有“新点子”按钮。本次未隐藏它。
- 341×384 默认折叠；手动展开后副工具栏折成两行、日程卡列表从 y=404 开始，需要纵向滚动才能看到卡片（展开是手动选择，默认折叠状态首屏可见卡片）。
- 月视图在 ≤1000px 使用自己的滚动区，选中日可能在很短的月网格窗口里只显示部分单元格（例如 341×384 月网格窗口高 154px）；工具栏与日期导航保持可见。
- 1/2 屏折叠后页头（含移动导航按钮）被隐藏，需要先点“展开顶部”才能使用顶部导航链接；添加日程、今天、日/周/月、同步、快速日历、新点子和全部/未完成过滤仍在折叠态可用。
- 最终截图与交互检查是在并行任务 `web-priority-delete` 的改动（详情弹窗删除按钮、临期长按提示、隐藏优先级滑块）进入工作区后重新采集的；这些改动不涉及首页日程表布局，26 张截图的布局指标与之前一致。本次在共享文件中的改动分别限制在：`personal_calendar_workspace.css` 的工具栏/图例/顶部折叠/窄屏月视图区段；`personal_calendar_data.js` 的 `render()` 中 `periodMeta` 一行；`personal_schedule_controller.py` 的 `_dashboard_context` 中 `period_meta` 字段。未改详情/编辑路由、优先级控件或删除样式。
- `logs/web.md` 未在本次修改（留给主 Agent 集成时统一追加，避免与并行任务重叠）。
