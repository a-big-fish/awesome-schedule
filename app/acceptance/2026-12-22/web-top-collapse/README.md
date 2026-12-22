# Web 顶部折叠范围扩大、吸顶展开顶部与日期块间距验收

日期：2026-12-22（北京时间，周二）。基线：`main` `c61e363`，工作区包含本次未提交的 Web 实现。验收只读取当前实现，不提交、不推送。

## 环境

- 本地隔离服务：`APP_MODE=local`、`STORAGE_BACKEND=memory`，独立 `PERFORMANCE_DB_PATH=data/test-runtime/web-top-collapse-performance.sqlite3`、`LOG_DIR=data/test-runtime/web-top-collapse-logs`，`AI_PROVIDER=static`、`EVENT_TEXT_PARSER_ENGINE=rules`、`SPEECH_MODE=0`、`CALENDAR_SYNC_NOTIFICATIONS=false`、`PERFORMANCE_ENABLED=false`。
- 单端口 `127.0.0.1:8917`，内存 mapper 中的合成数据在服务退出后消失。未访问生产、远程 PostgreSQL、真实账号、真实日程或对象存储。
- 浏览器：本机 Edge headless CDP（`C:/Program Files (x86)/Microsoft/Edge/Application/msedge.exe`），由 Node 22 内置 WebSocket 驱动；浅色背景、`deviceScaleFactor=1`。
- 浏览器缩放用 CDP `Emulation.setDeviceMetricsOverride` 模拟：CSS 视口 = 物理窗口 ÷ 缩放。例如 480×540 在 90% 缩放下按 533×600 的 CSS 视口布局，截图保存为 533×600 的 CSS 像素图。每张截图的物理窗口、缩放和 CSS 视口都记录在 `manifest.json` 中。
- 临时脚本在 `docs/tasks/20261222-web-top-collapse/`（`serve_synthetic.py`、`capture.mjs`、`interact.mjs`、`manifest.mjs`），运行数据在 `data/test-runtime/`，均未提交。

## 合成数据

`serve_synthetic.py` 以运行当天（2026-12-22，周二）为基准生成与 `web-date-legend` 相同的 34 条合成日程，全部标题为合成文本：

- 当天 2026-12-22 日视图计数 8 项：`临期 电话沟通`、`项目周会`、`模拟面试`、`简历优化`、`重复 每日背单词`、`跨天 项目冲刺`、`跨天 面试准备`、`已废除 旧计划`（默认过滤隐藏）。计数沿用现有 `len(views)` 口径，包含已废除项。
- 本周 2026-12-21 至 12-27 共 26 项，包含 3 个跨天任务、1 个已完成、1 个已废除。
- 2026 年 12 月共 34 项，用于月视图。
- 五档期限色均有样本；自动优先级 21–30、手动优先级边线、重复、已完成、已废除和跨天任务均保留。

## 用户反馈与修复目标

1. 日视图翻页箭头 `‹ / ›` 紧贴日期块，视觉上被夹住。
2. 日期块是“星期二 / 2026-12-22 / 8 项安排”三行，却放在中间且没有留白，整体拥挤。
3. 1/4 屏（480×540、341×384）顶部折叠不彻底：日期块和工具栏按钮行仍然占满首屏，日程表占比太小。
4. `展开顶部` 埋在副工具栏 `切换全部日程` 旁边，位置奇怪；应改为吸顶/固定，始终可见。
5. 补充反馈：宽屏（1440×1080）手动收起后不能变成“红框内容全消失、只剩一个突兀按钮”的奇怪状态；窄屏/1/4 屏仍按“收起红框内容、把空间让给日程表”处理。

## 设计与实现

### 吸顶控制条

- 在日历卡片顶部新增 `.calendar-top-rail`（`data-calendar-top-rail`），固定放两个控件：左侧 `切换全部日程`（`data-calendar-toggle`），右侧 `收起顶部 / 展开顶部`（`data-top-toggle`，`aria-controls="calendar-top-region"`）。
- 控制条 `position: sticky; top: 0; z-index: 20`。在 ≤1000px 且顶部展开时，页面头部是 62px 固定导航，控制条改为 `top: 62px`，滚动时贴在导航下方；顶部收起后页头隐藏，控制条回到 `top: 0`。
- `切换全部日程` 从副工具栏移入控制条，不再和 `展开顶部` 一起埋在信息行里；副工具栏只保留 `北京时间 · 跨天安排连续展示` 和期限图例。
- 控制条始终可见，收起态也能直接展开顶部或切换完成/未完成过滤。

### 折叠范围

- **窄屏（≤700px，覆盖 1/4 屏 480×540、341×384）**：收起时隐藏页头、整个 `.calendar-workspace-toolbar`（日期块 + 快速日历/新点子/添加日程/今天/日周月/同步）、副工具栏（提示 + 期限图例）和跨天条。只保留吸顶控制条，日程列表/日程表直接顶到控制条下方。
- **宽屏（>700px，覆盖 1/2 屏 960×1080 与 1440×1080）**：收起时隐藏页头、副工具栏（提示 + 期限图例）和跨天条，但保留一条紧凑工具栏：快速日历、`＋ 添加日程`、日期块与翻页箭头、`今天`、日/周/月。`新点子` 和 `同步` 在收起态隐藏（`新点子` 仍可通过右下角浮动气泡使用，`同步` 在展开后恢复；自动同步不受影响）。
- **期限图例**：收起态隐藏，展开后恢复；期限色、自动优先级 21–30、手动优先级边线不变。
- **1/4 屏默认收起**：默认折叠条件从 `(min-width: 600px) and (max-width: 1350px), (max-height: 480px)` 扩大为 `(max-width: 1350px), (max-height: 480px)`。因此 1440×1080 默认展开，960×1080、480×540、341×384 默认收起；内联脚本在首屏绘制前设置 `calendar-top-collapsed`。
- **状态保持**：手动选择由 `personal_calendar_top.js` 保存，在客户端导航（`personal:navigated`）和 resize 后保持；刷新页面回到当前视口的默认状态。没有手动选择时，resize 跨过断点会跟随视口默认。

### 日期块与箭头

- 日期块改为浅蓝底圆角块：`min-width: 196px; padding: 6px 18px; border-radius: 14px; background: #f5f8ff; gap: 2px`。三行仍为星期/日期/计数，字号 16px / 16px / 12px，行高与字重不变。
- 翻页箭头与日期块的列间距从 12px 增加到 24px；箭头从 36×38 增加到 38×40。实测 1440×1080 两侧间距均为 24px，日期块 196×74。
- 响应式：≤640px 日期块 `min-width: 160px; padding: 4px 12px`，箭头间距 16px，箭头 36×38；≤420px 日期块 `min-width: 140px; padding: 3px 8px`，箭头间距 10px，箭头 34×36；≤420px 三行字号 15px / 15px / 11px。
- 日期块仍居中夹在箭头之间，但有了固定最小宽度和内边距，箭头不再贴住文字；周视图/月视图共用同一日期块，周范围 `12-21 — 12-27` 与月标题都能放下。

### 工具栏与响应式列

- 工具栏仍是三列网格（左操作 / 中间日期 / 右操作）。`>1350px` 三列；`≤1100px` 两列（日期行 + 操作行）；`1101–1350px` 两列。
- 收起态在 780–1000px 和 1100–1350px 使用单行紧凑工具栏（日期/视图/添加一行放下）；920–1000px 展开态也使用单行；1001–1099px 因右侧栏占宽仍用两行。
- 480px 展开态仍为两列：日期行 + 操作行；≤420px 为三行：日期、左操作、右操作。实测 480×540 展开态工具栏高 149px、副工具栏高 43px，无控件重叠、无横向溢出。

### 客户端导航与窄屏日程列表

- 本地渲染 `personal_calendar_model.js` 的 `dayHTML` 原先只输出时间表，没有服务端模板里的 `.personal-event-list`；在 ≤700px 时间表隐藏时，客户端翻页后日程列表会消失。本次把日程列表补进本地 `dayHTML`（含标题、类型、时间、重复统计、完成/废除标记、优先级、期限属性和空状态），并新增 Node 用例覆盖。
- 跨天任务在日程列表中使用原始起止时间（如 `20:00–12:00`），与时间表使用当天裁剪后的 `startMin/endMin` 区分；`workday_only` 仍使用裁剪后的时间，与服务端 `_week_day_segments` 口径一致。
- `render()` 仍更新 `.calendar-date-navigation strong`、`[data-calendar-period-date]`、`[data-calendar-period-meta]`、今天链接和视图切换；顶部折叠状态由 `personal_calendar_top.js` 在 `personal:navigated` 后重新应用（页面缓存会先重置 body class）。

### 未改动的行为

- 快速日历抽屉、周视图 5 行折叠与“展开全部 N 行”、自动优先级 21–30、五档期限色、手动优先级边线、拖拽限制、完成/废除过滤、日期三行/图例直接展开、计数口径均未改逻辑。
- 未改 Android/Windows 文件；未改详情/编辑路由、优先级控件或拖拽逻辑。

## 截图

`manifest.json` 保存每张截图的物理窗口、缩放、CSS 视口、页面宽高、横向溢出、折叠状态、控制条/工具栏/副工具栏/日期块/图例/日程列表/时间表矩形、控件重叠、图例/气泡重叠、顶部按钮状态和客户端翻页结果。`data/test-runtime/web-top-collapse/interact.json` 保存 28 项浏览器交互检查。

| 文件 | 物理窗口 / 缩放（CSS 视口） | 展示内容 |
| --- | --- | --- |
| `home-day-1440x1080.png` | 1440×1080 / 100%（1440×1080） | 桌面日视图默认展开：吸顶控制条（左 `切换全部日程`、右 `收起顶部`）、日期块 196×74 与两侧 24px 箭头间距、完整工具栏、期限图例、跨天条；时间表从 y=321 开始（基线 290，新增吸顶控制条 +31px），无溢出/重叠。 |
| `home-day-1440x1080-collapsed.png` | 1440×1080 / 100%（1440×1080） | 桌面手动收起：页头、副工具栏、跨天条隐藏；吸顶控制条保留 `展开顶部`；紧凑工具栏保留快速日历、`＋ 添加日程`、日期块/箭头、`今天`、日/周/月，`新点子`/`同步` 隐藏；时间表从 y=141 开始（收起前 321），不是“只剩一个突兀按钮”。 |
| `home-day-1440x1080-zoom90.png` | 1440×1080 / 90%（1600×1200） | 桌面 90% 缩放：默认展开，日期块/箭头间距与 100% 一致，无溢出/重叠。 |
| `half-960x1080-day-collapsed.png` | 960×1080 / 100%（960×1080） | 1/2 屏日视图默认收起：吸顶控制条 + 单行紧凑工具栏（日期块 196×74、两侧 24px），副工具栏/页头/跨天条隐藏；时间表从 y=129 开始（基线 197）。 |
| `half-960x1080-day-collapsed-zoom90.png` | 960×1080 / 90%（1067×1200） | 1/2 屏 90% 缩放默认收起：CSS 视口进入带右侧栏的布局，紧凑工具栏为两行，时间表从 y=201 开始；无溢出/重叠。 |
| `half-960x1080-day-expanded.png` | 960×1080 / 100%（960×1080） | 1/2 屏手动展开：页头、吸顶控制条、完整工具栏、期限图例、跨天条回归；时间表从 y=313 开始（基线 342）。 |
| `half-960x1080-day-collapsed-next.png` | 960×1080 / 100%（960×1080） | 收起态点击“下一个日”箭头：客户端导航无整页刷新，日期块同步为 `星期三 / 2026-12-23 / 6 项安排`，折叠状态保持收起。 |
| `half-960x1080-week-collapsed.png` | 960×1080 / 100%（960×1080） | 1/2 屏周视图默认收起：周日期块 `2026 年 12 月 / 12-21 — 12-27 / 26 项安排`，看板 5 行折叠与“展开全部 21 行”保持。 |
| `quarter-480x540-day-collapsed.png` | 480×540 / 100%（480×540） | 1/4 屏日视图默认收起：红框内容（日期块 + 工具栏按钮行）全部隐藏，只剩吸顶控制条；日程列表从 y=52 开始，首屏可见 7 张卡片。 |
| `quarter-480x540-day-collapsed-zoom90.png` | 480×540 / 90%（533×600） | 1/4 屏 90% 缩放默认收起：日程列表从 y=52 开始，无溢出/重叠。 |
| `quarter-480x540-day-expanded.png` | 480×540 / 100%（480×540） | 1/4 屏手动展开：页头、吸顶控制条（`收起顶部`）、日期块 160×68 与两侧 16px 间距、工具栏、期限图例、跨天条恢复；日程列表从 y=377 开始。 |
| `quarter-480x540-day-expanded-next.png` | 480×540 / 100%（480×540） | 展开态点击“下一个日”：客户端导航无整页刷新，日期块更新为 `星期三 / 2026-12-23 / 6 项安排`，展开状态保持，日程列表 6 张卡片仍在。 |
| `quarter-480x540-day-expanded-quick-calendar.png` | 480×540 / 100%（480×540） | 展开态打开快速跳转日历抽屉：抽屉覆盖左侧并带遮罩，吸顶控制条仍在原位，日期块/工具栏不变。 |
| `quarter-480x540-week-collapsed.png` | 480×540 / 100%（480×540） | 1/4 屏周视图默认收起：吸顶控制条 + 周看板，看板内部横向滚动，页面无横向溢出。 |
| `quarter-480x540-month-collapsed.png` | 480×540 / 100%（480×540） | 1/4 屏月视图默认收起：吸顶控制条 + 月网格滚动区，工具栏不再占首屏。 |
| `quarter-341x384-day-collapsed.png` | 341×384 / 100%（341×384） | 1/4 屏极短窗口默认收起：红框内容全部隐藏，只剩吸顶控制条；日程列表从 y=52 开始，首屏可见 3 张卡片。 |
| `quarter-341x384-day-collapsed-zoom90.png` | 341×384 / 90%（379×427） | 1/4 屏极短窗口 90% 缩放默认收起：日程列表从 y=52 开始，无溢出/重叠。 |
| `quarter-341x384-day-expanded.png` | 341×384 / 100%（341×384） | 1/4 屏极短窗口手动展开：页头、吸顶控制条（`收起顶部`）、日期块 140×58 与两侧 10px 间距、工具栏三行、期限图例恢复；日程列表从 y=435 开始，需要纵向滚动（展开是手动选择）。 |

## 验证结论

- 18 张截图全部 `horizontalOverflow=false`、`overflowers=0`、`controlOverlaps=0`、`legendOverlaps=0`、`bubbleOverlaps=0`（`manifest.json` 逐张记录）。
- 吸顶控制条：18 张全部 `rail.visible=true`、`rail.style.position=sticky`；`[data-top-toggle]` 全部 `inRail=true`、`inSubtoolbar=false`；`[data-calendar-toggle]` 全部在控制条内。收起态按钮文案 `展开顶部` / `aria-expanded=false`，展开态 `收起顶部` / `aria-expanded=true`。
- 1/4 屏收起：480×540 与 341×384 的 `toolbar.visible=false`、`subtoolbar.visible=false`、`dateBlock.visible=false`、`header.visible=false`、`cross.visible=false`；日程列表从 y=52 开始（基线 `c61e363` 中 480×540 默认展开为 y=380、341×384 默认收起为 y=293），首屏可见 7 / 3 张卡片。
- 1/4 屏展开：480×540 日期块 160×68、两侧 16px；341×384 日期块 140×58、两侧 10px；日期块三行均可见（`visibleLines=3`、`distinctLines=3`）。展开态日程列表 y=377 / 435，与基线 380 / 440 基本一致（吸顶控制条增加的高度被副工具栏移除操作行抵消）。
- 1/2 屏：960×1080 收起时时间表 y=129（基线 197），展开时 y=313（基线 342）；90% 缩放收起时 y=201。
- 桌面：1440×1080 默认展开，日期块 196×74、两侧 24px；手动收起后时间表 y=141（展开 321），紧凑工具栏保留日期/视图/添加，`新点子`/`同步` 隐藏；不是“红框内容全消失”。默认展开因新增吸顶控制条，时间表从基线 y=290 下移到 y=321（+31px）；手动收起后比展开少 180px，也比基线手动收起更紧凑。
- 客户端导航：960×1080 收起态点击下一个日，日期块更新为 12-23 且保持收起；480×540 展开态点击下一个日，日期块更新为 12-23 且保持展开，日程列表 6 张卡片仍在；480×540 收起态通过 `awesomeInterviewNavigate` 导航，日期块更新且保持收起。三次均 `window.__dshNoReload=true`。
- 浏览器交互检查 28 项全部通过：1/2 屏默认收起、1/4 屏默认收起、展开/收起、客户端导航保持、过滤切换、快速日历抽屉打开/Esc 关闭、周视图 5 行折叠与展开、月视图工具栏保持、手动选择在 resize 后保持、刷新回到视口默认、无手动选择时 resize 跟随默认。
- 现有行为：自动优先级 21–30、期限色、优先级边线、拖拽限制、完成/废除过滤由现有 Node/pytest 用例覆盖；本次未改这些逻辑。快速日历抽屉、周视图 5 行折叠、期限图例直接展开由本次交互检查与截图覆盖。

## 实际命令

```powershell
# 1. 启动隔离服务（后台）
uv run python docs/tasks/20261222-web-top-collapse/serve_synthetic.py --port 8917

# 2. 截图（示例：桌面日视图）
node docs/tasks/20261222-web-top-collapse/capture.mjs --url "http://127.0.0.1:8917/my-schedule?view=day&date_value=2026-12-22" --out "app/acceptance/2026-12-22/web-top-collapse/home-day-1440x1080.png" --screen 1440x1080 --zoom 1 --report "data/test-runtime/web-top-collapse/home-day-1440x1080.json" --wait-ms 1200

# 3. 桌面手动收起
node docs/tasks/20261222-web-top-collapse/capture.mjs --url "http://127.0.0.1:8917/my-schedule?view=day&date_value=2026-12-22" --out "app/acceptance/2026-12-22/web-top-collapse/home-day-1440x1080-collapsed.png" --screen 1440x1080 --zoom 1 --report "data/test-runtime/web-top-collapse/home-day-1440x1080-collapsed.json" --wait-ms 1200 --collapse-top

# 4. 1/4 屏默认收起 / 展开 / 客户端翻页
node docs/tasks/20261222-web-top-collapse/capture.mjs --url "http://127.0.0.1:8917/my-schedule?view=day&date_value=2026-12-22" --out "app/acceptance/2026-12-22/web-top-collapse/quarter-480x540-day-collapsed.png" --screen 480x540 --zoom 1 --report "data/test-runtime/web-top-collapse/quarter-480x540-day-collapsed.json" --wait-ms 1200
node docs/tasks/20261222-web-top-collapse/capture.mjs --url "http://127.0.0.1:8917/my-schedule?view=day&date_value=2026-12-22" --out "app/acceptance/2026-12-22/web-top-collapse/quarter-480x540-day-expanded.png" --screen 480x540 --zoom 1 --report "data/test-runtime/web-top-collapse/quarter-480x540-day-expanded.json" --wait-ms 1200 --expand-top
node docs/tasks/20261222-web-top-collapse/capture.mjs --url "http://127.0.0.1:8917/my-schedule?view=day&date_value=2026-12-22" --out "app/acceptance/2026-12-22/web-top-collapse/quarter-480x540-day-expanded-next.png" --screen 480x540 --zoom 1 --report "data/test-runtime/web-top-collapse/quarter-480x540-day-expanded-next.json" --wait-ms 1200 --expand-top --next-day

# 5. 交互检查
node docs/tasks/20261222-web-top-collapse/interact.mjs --url "http://127.0.0.1:8917/my-schedule?view=day&date_value=2026-12-22" --report "data/test-runtime/web-top-collapse/interact.json"

# 6. 汇总 manifest
node docs/tasks/20261222-web-top-collapse/manifest.mjs

# 7. 测试
node --test tests/js/*.test.cjs
uv run pytest -q tests/test_personal_schedule_pages.py
uv run pytest -q tests
```

`capture.mjs` 通过 CDP 读取 `getComputedStyle`、`dataset` 和 `getBoundingClientRect`，并调用 `Page.captureScreenshot` 保存真实页面截图；`--screen`/`--zoom` 按物理窗口 ÷ 缩放设置 CSS 视口；`--collapse-top`/`--expand-top`/`--open-quick-calendar`/`--toggle-filter`/`--next-day` 用于切换状态和客户端翻页。`interact.mjs` 通过真实 DOM 点击、CDP `Input.dispatchKeyEvent`（Esc）和 `Emulation.setDeviceMetricsOverride` 验证折叠、导航、过滤、抽屉、看板、resize 和刷新默认。

## 测试结果

- `node --test tests/js/*.test.cjs`：196 tests，196 pass，0 fail（新增 `personal_calendar_model.test.cjs` 的本地日程列表用例，更新 `personal_calendar_top.test.cjs` 的默认折叠条件用例）。
- `uv run pytest -q tests/test_personal_schedule_pages.py`：47 passed，1 warning（Starlette `BlockingPortal` 弃用警告；更新顶部折叠结构断言并新增吸顶控制条/窄屏折叠 CSS 用例）。
- `uv run pytest -q tests`：702 passed，8 skipped，2 warnings（212.65s；警告为 Starlette `BlockingPortal` 与 Pillow `getdata` 弃用提示）。
- 浏览器交互检查：28 passed，0 failed。
- 截图报告：18 张全部无横向溢出、无控件重叠、无图例/气泡重叠、无页面级溢出元素。

## 未验证项与说明

- 浏览器缩放是用 CDP 设置 CSS 视口模拟的，未在真实 Edge/Chrome 的缩放菜单下验证设备像素比、字体渲染和滚动条宽度差异；未验证 Firefox、Safari、触屏手势和屏幕阅读器实际朗读。
- 未验证生产部署、真实账号、真实日程、远程 PostgreSQL、对象存储；本次严格使用本地内存合成数据。
- 未逐一验证所有中间宽度（如 701–779px、1001–1099px 的每个像素），只覆盖任务要求的 1440×1080、960×1080、480×540、341×384 及其 90% 缩放，以及交互检查中的 resize 断点。
- 1/4 屏收起态隐藏了工具栏里的快速日历、新点子、添加日程、今天、日/周/月、同步；这些操作通过吸顶 `展开顶部` 恢复。`切换全部日程` 过滤保留在吸顶控制条。`新点子` 仍可通过右下角浮动气泡使用。
- 宽屏收起态隐藏了 `新点子` 和 `同步` 按钮；`新点子` 仍可通过浮动气泡使用，`同步` 在展开后恢复，自动同步和待同步状态条不受影响。
- 341×384 展开态日程列表从 y=435 开始，需要纵向滚动才能看到卡片（展开是手动选择，默认收起状态首屏可见 3 张卡片）。
- 1/4 屏收起态浮动 `新点子` 气泡仍固定在右下角，可能覆盖日程卡片右下角空白区域；它可拖动，工具栏里的 `新点子` 在展开后可用。本次未改气泡位置。
- 客户端导航在 1/4 屏收起态无法点击翻页箭头（箭头随工具栏隐藏），交互检查通过 `awesomeInterviewNavigate` 验证了导航后折叠状态和日期块更新；用户实际使用时可先展开再翻页，或通过快速日历/今天恢复。
- 最终截图与测试是在 `main` `c61e363` 的工作区改动上采集的；本次在共享文件中的改动限制在：`app/templates/_personal_calendar_toolbar.html`（吸顶控制条、区域包一层、过滤移入控制条、新点子加 class）、`app/templates/personal_dashboard.html`（默认折叠条件）、`app/static/css/personal_calendar_workspace.css`（控制条、日期块、折叠范围、响应式列、overflow: clip）、`app/static/js/personal_calendar_top.js`（默认折叠条件）、`app/static/js/personal_calendar_model.js`（本地日视图补日程列表）、`tests/test_personal_schedule_pages.py`、`tests/js/personal_calendar_top.test.cjs`、`tests/js/personal_calendar_model.test.cjs`。未改 Android/Windows 文件，未改详情/编辑路由、优先级控件、拖拽或过滤逻辑。
- `logs/web.md` 未在本次修改（留给主 Agent 集成时统一追加，避免与并行任务重叠）。
