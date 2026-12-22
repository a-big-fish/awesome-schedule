# Web 日视图日期块：日期在上、星期几在下（三行顺序对调）验收

日期：2026-12-22（北京时间，周二）。基线：`main` `c0673e0`，工作区包含本次未提交的 Web 实现。验收只读取当前实现，不提交、不推送。

## 需求

日视图日期块原来三行是「星期几 / 日期 / 条目数」，用户要求**把日期和星期几调换位置**，改为：

1. 日期（如 `2026-12-22`，16px / 700）
2. 星期几（如 `星期二`，16px / 700）
3. 条目数（如 `8 项安排`，12px / 700）

字号、字重、居中、浅蓝圆角块、箭头间距都保持不变，只交换日期与星期几的上下顺序。周/月视图保持现有语义，不加星期几。

## 设计与实现

- **SSR 模板** `app/templates/_personal_calendar_toolbar.html`：日视图 `<strong>` 改为日期 `selected_date.strftime('%Y-%m-%d')`，`[data-calendar-period-date]` 改为 `selected_weekday`；周/月 `<strong>` 仍是 `YYYY 年 MM 月`，`[data-calendar-period-date]` 仍是 `period_date`（周范围或空字符串）。`_dashboard_context` 的 `period_date` / `period_meta` / `period_title` 未改。
- **客户端导航** `app/static/js/personal_calendar_data.js` 的 `render()`：日视图 `<strong>` 写日期 `day`，`[data-calendar-period-date]` 写 `model.weekdayName(day)`；周/月 `<strong>` 写 `YYYY 年 MM 月`，`[data-calendar-period-date]` 仍写 `model.periodDate(ctx)`。`personal_calendar_model.js` 的 `weekdayName` / `periodDate` / `periodMeta` 保持不变。
- **样式** `app/static/css/personal_calendar_workspace.css`：字号、字重、行高、居中、`min-width: 196px; padding: 6px 18px; border-radius: 14px; background: #f5f8ff` 与箭头间距全部未动；只把日期块注释改为新顺序，并加一条仅日视图生效的规则 `.personal-calendar[data-selected-view="day"] .calendar-date-block strong { font-variant-numeric: tabular-nums; }`，让移入 `<strong>` 的日期保留原来的等宽数字（周/月第一行的月份标题不受影响，仍为 `normal`）。
- **未改动的行为**：浅蓝圆角块、翻页箭头间距、顶部折叠/吸顶控制条、期限图例、快速日历、周视图 5 行折叠、自动优先级 21–30、期限色、优先级边线、过滤与计数口径均未改逻辑；未改 Android/Windows 文件。

## 环境

- 本地隔离服务：`APP_MODE=local`、`STORAGE_BACKEND=memory`，独立 `PERFORMANCE_DB_PATH=data/test-runtime/web-date-weekday-swap-performance.sqlite3`、`LOG_DIR=data/test-runtime/web-date-weekday-swap-logs`，`AI_PROVIDER=static`、`EVENT_TEXT_PARSER_ENGINE=rules`、`SPEECH_MODE=0`、`CALENDAR_SYNC_NOTIFICATIONS=false`、`PERFORMANCE_ENABLED=false`。
- 单端口 `127.0.0.1:8918`，内存 mapper 中的合成数据在服务退出后消失。未访问生产、远程 PostgreSQL、真实账号、真实日程或对象存储。
- 浏览器：本机 Edge headless CDP（`C:/Program Files (x86)/Microsoft/Edge/Application/msedge.exe`），由 Node 22 内置 WebSocket 驱动；浅色背景、`deviceScaleFactor=1`。
- 临时脚本在 `docs/tasks/20261222-web-date-weekday-swap/`（`serve_synthetic.py`、`capture.mjs`、`manifest.mjs`），运行数据在 `data/test-runtime/`，均未提交。

## 合成数据

`serve_synthetic.py` 以运行当天（2026-12-22，周二）为基准生成与 `web-top-collapse` 相同的 34 条合成日程，全部标题为合成文本：

- 当天 2026-12-22 日视图计数 8 项：`临期 电话沟通`、`项目周会`、`模拟面试`、`简历优化`、`重复 每日背单词`、`跨天 项目冲刺`、`跨天 面试准备`、`已废除 旧计划`（默认过滤隐藏）。计数沿用现有口径，本次只改显示顺序。
- 本周 2026-12-21 至 12-27 共 26 项，2026 年 12 月共 34 项。
- 五档期限色、自动优先级 21–30、手动优先级边线、重复、已完成、已废除和跨天任务均保留。

## 截图

`manifest.json` 保存每张截图的物理窗口、缩放、CSS 视口、页面宽高、横向溢出、折叠状态、日期块三行的文本/字号/字重/颜色/矩形、`font-variant-numeric`、控件重叠、顶部折叠状态和客户端翻页结果。

| 文件 | 物理窗口 / 缩放（CSS 视口） | 展示内容 |
| --- | --- | --- |
| `home-day-1440x1080.png` | 1440×1080 / 100%（1440×1080） | 桌面日视图默认展开：第一行 `2026-12-22`（16px/700），第二行 `星期二`（16px/700），第三行 `8 项安排`（12px/700）；三行居中在浅蓝圆角块内，两侧翻页箭头与间距不变。 |
| `home-day-next-1440x1080.png` | 1440×1080 / 100%（1440×1080） | 点击“下一个日”后的客户端导航（无整页刷新）：第一行变为 `2026-12-23`，第二行 `星期三`，第三行 `6 项安排`；`window.__dshNoReload=true`。 |
| `home-week-1440x1080.png` | 1440×1080 / 100%（1440×1080） | 周视图：第一行 `2026 年 12 月`、第二行 `12-21 — 12-27`、第三行 `26 项安排`，未加星期几；看板 5 行折叠保持。 |
| `home-month-1440x1080.png` | 1440×1080 / 100%（1440×1080） | 月视图：第一行 `2026 年 12 月`、第二行空、第三行 `34 项安排`（两行可见），未加星期几。 |
| `half-960x1080-day-collapsed.png` | 960×1080 / 100%（960×1080） | 1/2 屏日视图默认收起：单行紧凑工具栏里的日期块仍为 `2026-12-22 / 星期二 / 8 项安排`，三行完整。 |
| `half-960x1080-day-collapsed-next.png` | 960×1080 / 100%（960×1080） | 收起态点击“下一个日”：客户端导航后日期块变为 `2026-12-23 / 星期三 / 6 项安排`，折叠状态保持，`window.__dshNoReload=true`。 |
| `half-960x1080-day-expanded.png` | 960×1080 / 100%（960×1080） | 1/2 屏手动展开：日期块顺序不变，页头、副工具栏、期限图例、跨天条恢复。 |
| `quarter-480x540-day-collapsed.png` | 480×540 / 100%（480×540） | 1/4 屏日视图默认收起：工具栏与日期块隐藏，只剩吸顶控制条；日程列表从 y=52 开始。 |
| `quarter-480x540-day-expanded.png` | 480×540 / 100%（480×540） | 1/4 屏手动展开：日期块 160×68，第一行 `2026-12-22`、第二行 `星期二`、第三行 `8 项安排`，两侧 16px 箭头间距；工具栏高 149px。 |
| `quarter-480x540-day-expanded-next.png` | 480×540 / 100%（480×540） | 展开态点击“下一个日”：日期块变为 `2026-12-23 / 星期三 / 6 项安排`，展开状态保持。 |
| `quarter-341x384-day-collapsed.png` | 341×384 / 100%（341×384） | 1/4 屏极短窗口默认收起：日期块隐藏，吸顶控制条保留。 |
| `quarter-341x384-day-expanded.png` | 341×384 / 100%（341×384） | 1/4 屏极短窗口手动展开：日期块 140×58，第一行 `2026-12-22`（15px/700）、第二行 `星期二`（15px/700）、第三行 `8 项安排`（11px/700），三行完整可读。 |

## 验证结论

- 12 张截图全部 `horizontalOverflow=false`、`overflowers=0`、`controlOverlaps=0`、`legendOverlaps=0`、`bubbleOverlaps=0`（`manifest.json` 逐张记录）。
- 日视图日期块顺序：所有可见日视图截图均为 `<strong>` 日期在上、`[data-calendar-period-date]` 星期几在下、`[data-calendar-period-meta]` 条目数在第三行；`visibleLines=3`、`distinctLines=3`。
- 字号/字重：日视图第一行 16px/700，第二行 16px/700，第三行 12px/700（≤420px 为 15px / 15px / 11px），与改动前一致；颜色第一/二行 `rgb(23, 32, 51)`，第三行 `rgb(51, 69, 110)`，与改动前一致。
- 日期块容器：1440/960 下仍为 196×74，480 下 160×68，341 下 140×58；`background: rgb(245, 248, 255)`、`border-radius: 14px` 未变；两侧箭头间距 24px / 16px / 10px 未变。
- 等宽数字：日视图 `<strong>` 的 `font-variant-numeric=tabular-nums`（日期保留原样），周/月 `<strong>` 仍为 `normal`（月份标题不受影响）。
- 周/月视图：周视图 `2026 年 12 月 / 12-21 — 12-27 / 26 项安排`，月视图 `2026 年 12 月 / 34 项安排`，均未出现星期几。
- 客户端导航：1440、960（收起）、480（展开）三次点击“下一个日”均无整页刷新（`window.__dshNoReload=true`），日期块同步为 `2026-12-23 / 星期三 / 6 项安排`，折叠/展开状态保持。
- SSR 与客户端一致：`/my-schedule?view=day&date_value=2026-12-22` 的 SSR 输出为 `<strong>2026-12-22</strong>…>星期二</span>…>8 项安排</span>`；周视图 `12-21 — 12-27`、月视图日期行为空，与客户端 `render()` 结果一致。

## 实际命令

```powershell
# 1. 启动隔离服务（后台）
uv run python docs/tasks/20261222-web-date-weekday-swap/serve_synthetic.py --port 8918

# 2. 截图（示例：桌面日视图）
node docs/tasks/20261222-web-date-weekday-swap/capture.mjs --url "http://127.0.0.1:8918/my-schedule?view=day&date_value=2026-12-22" --out "app/acceptance/2026-12-22/web-date-weekday-swap/home-day-1440x1080.png" --screen 1440x1080 --zoom 1 --report "data/test-runtime/web-date-weekday-swap/home-day-1440x1080.json" --wait-ms 1500

# 3. 客户端翻页截图
node docs/tasks/20261222-web-date-weekday-swap/capture.mjs --url "http://127.0.0.1:8918/my-schedule?view=day&date_value=2026-12-22" --out "app/acceptance/2026-12-22/web-date-weekday-swap/home-day-next-1440x1080.png" --screen 1440x1080 --zoom 1 --report "data/test-runtime/web-date-weekday-swap/home-day-next-1440x1080.json" --wait-ms 1500 --next-day

# 4. 汇总 manifest
node docs/tasks/20261222-web-date-weekday-swap/manifest.mjs

# 5. 测试
node --test tests/js/*.test.cjs
uv run pytest -q tests/test_personal_schedule_pages.py
```

`capture.mjs` 通过 CDP 读取 `getComputedStyle`、`dataset` 和 `getBoundingClientRect`，并调用 `Page.captureScreenshot` 保存真实页面截图；`--screen`/`--zoom` 按物理窗口 ÷ 缩放设置 CSS 视口；`--next-day` 点击真实翻页箭头并等待本地 render 完成，同时用 `window.__dshNoReload` 判断是否整页刷新。

## 测试结果

- `node --test tests/js/*.test.cjs`：196 tests，196 pass，0 fail（更新 `personal_calendar_data.test.cjs` 的 `render()` 源码断言为“`<strong>` 写日期、`[data-calendar-period-date]` 写星期几”；`personal_calendar_model.test.cjs` 新增 `weekdayName('2026-12-22') === '星期二'`）。
- `uv run pytest -q tests/test_personal_schedule_pages.py`：47 passed，1 warning（Starlette `BlockingPortal` 弃用警告；更新 `test_dashboard_drops_the_redundant_grey_header_band` 与 `test_pager_date_block_shows_date_weekday_and_count_on_separate_lines` 的日视图顺序断言，并加严周/月日期块整块断言）。
- 未运行完整 `uv run pytest -q tests`：本次任务只指派了上述两个命令，完整测试留给主 Agent 集成时执行。

## 未验证项与说明

- 浏览器缩放未用真实 Edge/Chrome 缩放菜单验证，未验证 Firefox、Safari、触屏手势和屏幕阅读器实际朗读。
- 未验证生产部署、真实账号、真实日程、远程 PostgreSQL、对象存储；本次严格使用本地内存合成数据。
- 未逐一验证所有中间宽度（如 600–1100px 的每个像素），只覆盖任务要求的 1440×1080、960×1080、480×540 及补充的 341×384。
- 日视图计数沿用现有口径（含跨天延续分段与已废除项，已废除项在卡片上被过滤隐藏），本次只改显示顺序，未改计数口径；合成数据下 2026-12-22 显示 `8 项安排`。
- 1/4 屏收起态隐藏了工具栏与日期块，用户需先点吸顶 `展开顶部` 才能看到日期块；这是既有折叠行为，本次未改。
- 本次在共享文件中的改动限制在：`app/templates/_personal_calendar_toolbar.html` 的日期块一行、`app/static/js/personal_calendar_data.js` 的 `render()` 两行、`app/static/css/personal_calendar_workspace.css` 的日期块注释与一条仅日视图生效的 `tabular-nums` 规则、`tests/test_personal_schedule_pages.py`、`tests/js/personal_calendar_data.test.cjs`、`tests/js/personal_calendar_model.test.cjs`。未改 Android/Windows 文件，未改详情/编辑路由、优先级控件、拖拽或过滤逻辑。
- `logs/web.md` 未在本次修改（留给主 Agent 集成时统一追加，避免与并行任务重叠）。
