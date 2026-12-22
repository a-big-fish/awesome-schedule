# Web 日视图日期块：星期几在上、日期 + 条目数在下（两行加粗）验收

日期：2026-12-22（北京时间，周二）。基线：`main` `0f1c91e`，工作区包含本次未提交的 Web 实现。验收只读取当前实现，不提交、不推送。

## 环境

- 本地隔离服务：`APP_MODE=local`、`STORAGE_BACKEND=memory`，独立 `PERFORMANCE_DB_PATH=data/test-runtime/web-date-weekday-performance.sqlite3`、`LOG_DIR=data/test-runtime/web-date-weekday-logs`，`AI_PROVIDER=static`、`EVENT_TEXT_PARSER_ENGINE=rules`、`SPEECH_MODE=0`、`CALENDAR_SYNC_NOTIFICATIONS=false`、`PERFORMANCE_ENABLED=false`。
- 单端口 `127.0.0.1:8914`，内存 mapper 中的合成数据在服务退出后消失。未访问生产、远程 PostgreSQL、真实账号、真实日程或对象存储。
- 浏览器：本机 Edge headless CDP（`C:/Program Files (x86)/Microsoft/Edge/Application/msedge.exe`），由 Node 22 内置 WebSocket 驱动；浅色背景、`deviceScaleFactor=1`。
- 浏览器缩放用 CDP `Emulation.setDeviceMetricsOverride` 模拟：CSS 视口 = 物理窗口 ÷ 缩放，例如 480×540 在 90% 缩放下按 533×600 的 CSS 视口布局，截图仍保存为 533×600 的 CSS 像素图（真实浏览器在 90% 缩放下会把它显示为 480×540 物理像素）。每张截图的物理窗口、缩放和 CSS 视口都记录在 `manifest.json` 中。
- 临时脚本在 `docs/tasks/20261222-web-date-weekday/`（`serve_synthetic.py`、`capture.mjs`、`manifest.mjs`），运行数据在 `data/test-runtime/`，均未提交。

## 合成数据

`serve_synthetic.py` 以运行当天（2026-12-22，周二）为基准生成 34 条合成日程，全部标题为合成文本：

- 当天 2026-12-22 的日视图计数为 8 项：`临期 电话沟通`（10:45–11:15，1 小时内，自动优先级 30）、`项目周会`（11:30–12:30，6 小时内，29）、`模拟面试`（13:00–14:30，6 小时内，28）、`简历优化`（16:30–17:30，24 小时内，26）、`重复 每日背单词`（18:30–19:30，周一至周五重复，不参与期限变色）、`跨天 项目冲刺`（22:00 至 12-24 09:00，72 小时内，22）、`跨天 面试准备`（12-21 20:00 至 12-23 12:00，23）、`已废除 旧计划`（已废除，默认过滤隐藏）。计数沿用现有 `len(views)` / 当日分段数语义，本次只改显示格式，未改计数口径。
- 本周 2026-12-21 至 12-27 共 26 项（含重复任务在周一至周五的展开），包含 3 个跨天任务、1 个已完成、1 个已废除，覆盖面试、会议、笔试、个人事项。
- 2026 年 12 月共 34 项（含重复任务在月内的展开），用于月视图。
- 五档期限色均有样本：常态（12-30 `年末整理` 等超过 72 小时）、72 小时内、24 小时内、6 小时内、1 小时内；另有重复、已完成、已废除和跨天任务。

## 设计与实现

- **日视图日期块两行**：第一行星期几（如 `星期二`），第二行 `YYYY-MM-DD · N 项安排`（如 `2026-12-22 · 8 项安排`）。两行都加粗：第一行 16px / 700 / `var(--text)`，第二行 12px / 700 / `#33456e`，行高 1.35，行间距 1px，日期数字用 `tabular-nums`。区块仍居中夹在翻页箭头之间，右侧紧凑期限图例、翻页按钮、今天/日/周/月/同步等操作位置不变。
- **周/月视图保持原语义**：周视图第一行 `2026 年 12 月`、第二行 `12-21 — 12-27 · 26 项安排`；月视图第一行 `2026 年 12 月`、第二行 `34 项安排`。只把第二行从 11px 灰色改为 12px 加粗深色，与日视图形成统一的两行日期块。
- **SSR 首屏**：`_personal_calendar_toolbar.html` 的日视图第一行改为 `selected_weekday`（服务端 `_dashboard_context` 已有），周/月仍用 `selected_date.strftime('%Y 年 %m 月')`；`_dashboard_context` 的日视图 `period_meta` 改为 `f"{selected_date:%Y-%m-%d} · {len(views)} 项安排"`，周/月 `period_meta` 不变。
- **客户端导航**：`personal_calendar_model.js` 新增并导出 `weekdayName(day)`（`weekday` 0=周一 → `星期一`…`星期日`）；`periodMeta(ctx)` 的日视图返回 `${ctx.selected} · N 项安排`，周/月不变；`personal_calendar_data.js` 的 `render()` 把 `.calendar-date-navigation strong` 在日视图设为 `model.weekdayName(day)`、周/月设为 `YYYY 年 MM 月`，并用 `model.periodMeta(ctx)` 更新 `[data-calendar-period-meta]`。
- **窄屏响应**：`≤420px` 第一行 15px、第二行 11px（仍加粗），图例只保留色标；341×384 下两行仍完整可读，日期导航不换行、不溢出。`480px` 及以上保持 16px / 12px。工具栏高度与改动前基本一致（1440：77px；960：132px，原 131px；480：120px，原 119px；341：171px）。
- **未改动的行为**：紧凑期限图例（Popover 五档色标与说明）、顶部折叠、快速日历抽屉、周视图 5 行折叠与“展开全部 N 行”、自动优先级 21–30、五档期限色、手动优先级边线、拖拽限制、完成/废除过滤、计数口径均未改逻辑。

## 截图

`manifest.json` 保存每张截图的物理窗口、缩放、CSS 视口、页面宽高、横向溢出、控件重叠、工具栏高度、日期块两行的文本/字号/字重/颜色/矩形、日期导航子项、图例状态、顶部折叠状态和客户端翻页结果。

| 文件 | 物理窗口 / 缩放（CSS 视口） | 展示内容 |
| --- | --- | --- |
| `home-day-1440x1080.png` | 1440×1080 / 100%（1440×1080） | 桌面日视图：第一行 `星期二`（16px/700）、第二行 `2026-12-22 · 8 项安排`（12px/700），两侧翻页箭头与右侧紧凑期限图例；工具栏高 77px，无横向溢出、无控件重叠。 |
| `home-day-next-1440x1080.png` | 1440×1080 / 100%（1440×1080） | 点击“下一个日”箭头后的客户端导航（无整页刷新）：URL 变为 `date_value=2026-12-23`，第一行 `星期三`、第二行 `2026-12-23 · 6 项安排`；`window.__dshNoReload` 标记保留，证明是本地 render 同步更新。 |
| `home-day-legend-open-1440x1080.png` | 1440×1080 / 100%（1440×1080） | 桌面打开期限图例 Popover：五档色标、`超过72小时 · 常态` 至 `1小时内 / 逾期` 与“临期自动优先级 21–30，边线为手动优先级”说明完整可读。 |
| `home-week-1440x1080.png` | 1440×1080 / 100%（1440×1080） | 周视图：第一行 `2026 年 12 月`、第二行 `12-21 — 12-27 · 26 项安排`；看板 5 行折叠与“展开全部 21 行”保持。 |
| `home-month-1440x1080.png` | 1440×1080 / 100%（1440×1080） | 月视图：第一行 `2026 年 12 月`、第二行 `34 项安排`；月网格完整显示。 |
| `half-960x1080-day.png` | 960×1080 / 100%（960×1080） | 1/2 屏日视图（默认折叠顶部）：日期块两行加粗、图例完整；工具栏高 132px，无溢出/重叠。 |
| `half-960x1080-day-zoom90.png` | 960×1080 / 90%（1067×1200） | 同上，90% 缩放 CSS 视口；日期块两行完整。 |
| `half-960x1080-week.png` | 960×1080 / 100%（960×1080） | 1/2 屏周视图：周范围/计数两行加粗；看板 5 行折叠保持。 |
| `quarter-480x540-day.png` | 480×540 / 100%（480×540） | 1/4 屏日视图：第一行 `星期二`、第二行 `2026-12-22 · 8 项安排`，图例带“期限”文字；工具栏高 120px，无溢出/重叠。 |
| `quarter-480x540-day-zoom90.png` | 480×540 / 90%（533×600） | 同上，90% 缩放 CSS 视口。 |
| `quarter-480x540-week.png` | 480×540 / 100%（480×540） | 1/4 屏周视图：`2026 年 12 月` + `12-21 — 12-27 · 26 项安排` 两行加粗，看板内部横向滚动，页面无横向溢出。 |
| `quarter-341x384-day.png` | 341×384 / 100%（341×384） | 1/4 屏极短窗口日视图（默认折叠顶部）：第一行 15px、第二行 11px 仍加粗；图例只显示色标；两行完整可读，无溢出/重叠。 |
| `quarter-341x384-day-zoom90.png` | 341×384 / 90%（379×427） | 同上，90% 缩放 CSS 视口。 |
| `quarter-341x384-week.png` | 341×384 / 100%（341×384） | 1/4 屏极短窗口周视图：`2026 年 12 月` + `12-21 — 12-27 · 26 项安排`（11px 加粗）不换行、不溢出。 |
| `quarter-341x384-month.png` | 341×384 / 100%（341×384） | 1/4 屏极短窗口月视图：`2026 年 12 月` + `34 项安排`，工具栏与月网格滚动区保持。 |

## 验证结论

- 15 张截图全部 `horizontalOverflow=false`、`overflowers=0`、`controlOverlaps=0`（`manifest.json` 逐张记录）。
- 日视图日期块：SSR 首屏与客户端翻页都显示“星期几在上、`YYYY-MM-DD · N 项安排`在下”，两行实测 `font-weight: 700`；日视图第一行 16px（≤420px 为 15px），第二行 12px（≤420px 为 11px）。
- SSR 日期与星期对应正确：2026-12-21 `星期一`、2026-12-22 `星期二`、2026-12-23 `星期三`、2026-12-27 `星期日`、2027-01-01 `星期五`（跨年）。
- 客户端翻页：点击“下一个日”后 URL 变为 `2026-12-23`，日期块同步为 `星期三` / `2026-12-23 · 6 项安排`，且 `window.__dshNoReload === true`（未整页刷新）。
- 周/月视图：`2026 年 12 月` + 周范围/月计数语义与改动前一致，仅第二行加粗；周视图 5 行折叠、月视图滚动区保持。
- 响应式：1440×1080、960×1080（100%/90%）、480×540（100%/90%）、341×384（100%/90%）均无横向溢出、无控件重叠；工具栏高度与改动前基本一致（见上）。
- 现有行为：紧凑期限图例（打开/五档说明）、顶部折叠、快速日历、周视图 5 行折叠、自动优先级 21–30、期限色、优先级边线、拖拽限制、完成/废除过滤由现有 Node/pytest 用例覆盖；本次未改这些逻辑。

## 实际命令

```powershell
# 1. 启动隔离服务（后台）
uv run python docs/tasks/20261222-web-date-weekday/serve_synthetic.py --port 8914

# 2. 截图（示例：桌面日视图）
node docs/tasks/20261222-web-date-weekday/capture.mjs --url "http://127.0.0.1:8914/my-schedule?view=day&date_value=2026-12-22" --out "app/acceptance/2026-12-22/web-date-weekday/home-day-1440x1080.png" --screen 1440x1080 --zoom 1 --report "data/test-runtime/web-date-weekday/home-day-1440x1080.json" --wait-ms 1200

# 3. 客户端翻页截图
node docs/tasks/20261222-web-date-weekday/capture.mjs --url "http://127.0.0.1:8914/my-schedule?view=day&date_value=2026-12-22" --out "app/acceptance/2026-12-22/web-date-weekday/home-day-next-1440x1080.png" --screen 1440x1080 --zoom 1 --report "data/test-runtime/web-date-weekday/home-day-next-1440x1080.json" --wait-ms 1200 --next-day

# 4. 汇总 manifest
node docs/tasks/20261222-web-date-weekday/manifest.mjs

# 5. 测试
node --test tests/js/*.test.cjs
uv run pytest -q tests/test_personal_schedule_pages.py
uv run pytest -q tests
```

`capture.mjs` 通过 CDP 读取 `getComputedStyle`、`dataset` 和 `getBoundingClientRect`，并调用 `Page.captureScreenshot` 保存真实页面截图；`--screen`/`--zoom` 按物理窗口 ÷ 缩放设置 CSS 视口；`--next-day` 点击真实翻页箭头并等待本地 render 完成，同时用 `window.__dshNoReload` 判断是否整页刷新。

## 测试结果

- `node --test tests/js/*.test.cjs`：193 tests，193 pass，0 fail（`personal_calendar_model.test.cjs` 中 `period meta` 用例改为断言日视图 `2026-11-13 · 2 项安排`，并新增 `weekdayName` 的星期五/星期日/星期一断言）。
- `uv run pytest -q tests/test_personal_schedule_pages.py`：46 passed，1 warning（Starlette `BlockingPortal` 弃用警告）。
- `uv run pytest -q tests`：700 passed，8 skipped，2 warnings（157.17s；警告为 Starlette `BlockingPortal` 与 Pillow `getdata` 弃用提示）。

## 未验证项与说明

- 浏览器缩放是用 CDP 设置 CSS 视口模拟的，未在真实 Edge/Chrome 的缩放菜单下验证设备像素比、字体渲染和滚动条宽度差异；未验证 Firefox、Safari、触屏手势和屏幕阅读器实际朗读。
- 未验证生产部署、真实账号、真实日程、远程 PostgreSQL、对象存储；本次严格使用本地内存合成数据。
- 日视图计数仍沿用现有口径（含跨天延续分段与已废除项，已废除项在卡片上被过滤隐藏），本次只改显示格式，未改计数口径；因此合成数据下 2026-12-22 显示 `8 项安排`，与改动前截图一致。
- 未逐一验证所有中间宽度（如 600–1100px 的每个像素），只覆盖任务要求的 1440×1080、960×1080、480×540、341×384 及其 90% 缩放；周视图在 ≤700px 仍使用看板内部横向滚动，页面本身不横向滚动。
- 未验证客户端从其他日期翻回今天、跨月翻页的每个组合；SSR 跨年日期（2027-01-01）与 2026-12-21/23/27 的星期映射已用 HTTP 请求核对。
- 1/2 屏折叠后页头（含移动导航按钮）被隐藏，需要先点“展开顶部”才能使用顶部导航链接；这是既有行为，本次未改。
- 最终截图与测试是在并行任务已提交的 `main` `0f1c91e` 上采集的；本次在共享文件中的改动限制在：`_personal_calendar_toolbar.html` 的日期块一行、`personal_calendar_workspace.css` 的日期块/周期计数样式与 ≤420px 规则、`personal_calendar_model.js` 的 `weekdayName`/`periodMeta`、`personal_calendar_data.js` 的 `render()` 一行、`personal_schedule_controller.py` 的日视图 `period_meta` 一行、`tests/test_personal_schedule_pages.py` 与 `tests/js/personal_calendar_model.test.cjs` 的对应断言。未改 Android/Windows 文件，未改详情/编辑路由、优先级控件、拖拽或过滤逻辑。
- `logs/web.md` 未在本次修改（留给主 Agent 集成时统一追加，避免与并行任务重叠）。
