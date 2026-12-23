# Web 顶部折叠第二轮：切换全部日程移入日历、薄灰展开顶部条、1/4 大屏断点与当前时间自动滚动验收

日期：2026-12-23（北京时间，周三）。基线：`main` `0e31076`，工作区包含本次未提交的 Web 实现。验收只读取当前实现，不提交、不推送。

## 环境

- 本地隔离服务：`APP_MODE=local`、`STORAGE_BACKEND=memory`，独立 `PERFORMANCE_DB_PATH=data/test-runtime/web-top-collapse-2-performance.sqlite3`、`LOG_DIR=data/test-runtime/web-top-collapse-2-logs`，`AI_PROVIDER=static`、`EVENT_TEXT_PARSER_ENGINE=rules`、`SPEECH_MODE=0`、`CALENDAR_SYNC_NOTIFICATIONS=false`、`PERFORMANCE_ENABLED=false`。
- 单端口 `127.0.0.1:8923`，内存 mapper 中的合成数据在服务退出后消失。未访问生产、远程 PostgreSQL、真实账号、真实日程或对象存储。
- 浏览器：本机 Edge headless CDP（`C:/Program Files (x86)/Microsoft/Edge/Application/msedge.exe`），由 Node 22 内置 WebSocket 驱动；浅色背景、`deviceScaleFactor=1`。
- 截图均为 100% 缩放，CSS 视口 = 物理窗口。浏览器缩放用 CDP `Emulation.setDeviceMetricsOverride` 模拟：CSS 视口 = 物理窗口 ÷ 缩放；每张截图的物理窗口、缩放和 CSS 视口都记录在 `manifest.json` 中。
- 临时脚本在 `docs/tasks/20261223-web-top-collapse-2/`（`serve_synthetic.py`、`capture.mjs`、`capture-all.mjs`、`interact.mjs`、`manifest.mjs`），运行数据在 `data/test-runtime/`，均未提交。

## 合成数据

`serve_synthetic.py` 以运行当天（2026-12-23，周三）为基准生成 34 条合成日程，全部标题为合成文本：

- 当天 2026-12-23 共 11 项：`临期 电话沟通`（10:45–11:15，1 小时内，自动优先级 30）、`项目周会`（11:30–12:30，6 小时内，29）、`模拟面试`（13:00–14:30，6 小时内，27）、`简历优化`（16:30–17:30，24 小时内，28）、`重复 每日背单词`（18:30–19:30，周一至周五重复，不参与期限变色）、`跨天 项目冲刺`（22:00 至 12-25 09:00，72 小时内，22）、`跨天 面试准备`（12-21 20:00 至 12-23 12:00，23）、`周三 模拟面试`（09:00–10:00，30）、`周三 项目沟通`（11:00–12:00，30）、`周三 简历优化`（15:00–16:00，30）、`已废除 旧计划`（08:00–08:30，已废除，默认过滤隐藏）。
- 本周 2026-12-21 至 12-27 共 25 项，包含 3 个跨天任务、1 个已完成、1 个已废除，覆盖面试、会议、笔试、个人事项。
- 2026 年 12 月共 33 项，用于月视图。
- 五档期限色均有样本：常态（12-30 `年末整理` 等超过 72 小时）、72 小时内、24 小时内、6 小时内、1 小时内；另有重复、已完成、已废除和跨天任务。

## 用户反馈与修复目标

1. `切换全部日程` 在左上角吸顶条里，用户箭头指向日历右侧的日程卡片区域；应移到日历/日程本身上，不遮挡卡片或时间轴，窄屏也要可用。
2. 1/4 比例默认收起；收起后在顶部显示薄薄一层灰色 `展开顶部` 条，且只在收起后显示；展开态隐藏这条薄灰条，`收起顶部` 仍要在展开态可访问。
3. 自动滚动到当前时间的检测间隔太长，应缩短到 15–30s，且不干扰手动滚动。
4. 大屏 1/4（2736×1532 的 1/4 约为 684×383）没有进入 1/4 紧凑布局；684×383、600×400 应与 480×540 一致：默认收起、薄灰 `展开顶部` 条、紧凑日期块/工具栏、日程表可见。
5. 保持日期块三行、副工具栏直接展开的五档期限图例、顶部折叠、快速日历、周视图 5 行折叠、自动优先级 21–30、期限色、优先级边线、拖拽限制、完成/废除过滤、客户端导航状态保持。

## 设计与实现

### 切换全部日程移入日历

- 删除 `.calendar-top-rail` 吸顶控制条及其中的 `切换全部日程`、`收起顶部` 两个按钮。
- 在 `_personal_calendar_toolbar.html` 末尾新增 `.calendar-filter-bar`，位于 `.calendar-top-region` 之外、日程内容之上，右对齐放置 `切换全部日程` 胶囊按钮（`.calendar-filter-toggle`，`data-calendar-toggle`）。服务端页面和本地缓存模板共用该 include，所以客户端导航后按钮仍在。
- 胶囊带状态圆点：`aria-pressed="true"`（仅未完成）时圆点填充，`false` 时空心；文字仍是 `切换全部日程` / `切换未完成日程`，过滤逻辑与 `personal_calendar_filter.js` 未改（仍只绑定一个 `[data-calendar-toggle]`）。
- 按钮在收起、展开、宽屏、窄屏都可见；几何检查确认它不与任何日程卡、时间表卡片、月/周事件或跨天条重叠（`filterOverlaps=0`、`expandOverlaps=0`）。它不吸顶，随日程内容滚动；吸顶的是收起态的薄灰条。

### 薄灰 `展开顶部` 条与 `收起顶部`

- `.calendar-top-expand`（`data-top-toggle`，`aria-controls="calendar-top-region"`）是收起态顶部唯一的控件：`position: sticky; top: 0`，22px 高，浅灰渐变底 + 细下边线，居中 `展开顶部` + `▾`。展开态 `display: none`。
- `收起顶部`（`.calendar-top-collapse`，`data-top-toggle`）移到副工具栏右端（提示/图例同一行）。副工具栏在收起态隐藏，CSS 也在收起态隐藏该按钮，所以它只在展开态出现；展开态薄灰条同时隐藏。
- `personal_calendar_top.js` 的 `apply()` 改为遍历所有 `[data-top-toggle]`，同时更新 `aria-expanded` 与 `aria-label`；点击任一按钮都切换手动状态。默认折叠条件仍为 `(max-width: 1350px), (max-height: 480px)`，手动选择在客户端导航和 resize 后保持，刷新回到当前视口默认。
- 收起态仍隐藏页头、副工具栏、跨天条；宽屏保留紧凑翻页/视图/添加行，窄屏或极短窗口连整行工具栏一起隐藏。

### 1/4 大屏断点

- 收起态隐藏整行工具栏：`@media (max-width: 700px), (max-height: 480px)`。因此 684×383、600×400 以及大屏 1/4 在浏览器缩放后得到的 855×479 等「宽度大于 700、高度不超过 480」的视口也会收起整行工具栏。
- 紧凑日期块/工具栏/隐藏左侧提示/图例字号/按钮字号：`@media(max-width:640px), (max-height:480px)`。日期块 160px（≤420 仍为 140px），工具栏 2 列，`收起顶部` 也缩小。
- 极短窗口即使展开也隐藏跨天条（`@media (max-height: 480px)`），卡片仍用「从前一天延续 / 延续到次日」标记。684×383 展开时日程从 y=299 开始（隐藏前为 370），480×540 展开时跨天条保留（高度 540 > 480）。
- 683×768 这类 1/2 屏：收起态沿用 ≤700px 隐藏工具栏，但展开态高度 768 > 480、宽度 683 > 640，仍使用 196px 日期块，不按 1/4 处理。

### 当前时间自动滚动

- `app.js` 新增 `NOW_RESCROLL_IDLE_MS = 20000`，`calendarActivity()` 从 `Date.now() + 60000` 改为 `+ 20000`。`pointerdown` / `wheel` / `keydown` / `touchmove` 仍会重置空闲计时；`resumeWhenIdle()` 在空闲结束后重新居中当前时间线；对话框、输入框聚焦时延后 5s，页面隐藏时不滚动。
- 当前时间线标签仍按分钟边界更新（`scheduleNowLineUpdate`），期限色每小时刷新，数据同步节流不变。本仓库没有 `personal_calendar_scroll.js`，自动滚动逻辑只在 `app.js`。
- 浏览器实测（1440×1080）：手动滚到顶部后 9s 仍在顶部；约 21s 后回到当前时间（与初始居中位置相差 ≤6px）；12s 时再滚一次会重新计时，第二个 20s 窗口结束前不滚动，结束后再居中。`tests/js/calendar_now_scroll.test.cjs` 同步改为 20s 并断言定时器延迟为 20000。

### 保持的现有行为

- 日期块三行、副工具栏直接展开的五档期限图例、顶部折叠、快速日历抽屉、周视图 5 行折叠与「展开全部 N 行」、自动优先级 21–30、期限色、手动优先级边线、拖拽限制、完成/废除过滤、客户端导航状态保持均未改逻辑；`personal_calendar_model.js`、`personal_calendar_filter.js`、`personal_calendar_data.js` 未改。
- 未改 Android/Windows 文件；未改 `app/controller/personal_schedule_controller.py` 和 `app/main.py`。

## 截图

`manifest.json` 保存每张截图的物理窗口、缩放、CSS 视口、页面宽高、横向溢出、折叠状态、薄灰条、`收起顶部`、过滤按钮、工具栏/副工具栏/日期块/图例/日程列表/时间表矩形、控件/图例/气泡/过滤/薄灰条重叠、顶部按钮状态和客户端翻页结果。`data/test-runtime/web-top-collapse-2/interact.json` 保存 41 项浏览器交互检查。

| 文件 | 物理窗口 / 缩放（CSS 视口） | 展示内容 |
| --- | --- | --- |
| `home-1440x1080-day-expanded.png` | 1440×1080 / 100%（1440×1080） | 桌面日视图默认展开：`切换全部日程` 在日历内容右上方（不在顶部条），`收起顶部` 在副工具栏右端，薄灰条隐藏；日期块 196×74 三行、五档图例直接展开、跨天条、时间表从 y=320 开始；无重叠/溢出。 |
| `home-1440x1080-day-collapsed.png` | 1440×1080 / 100%（1440×1080） | 桌面手动收起：顶部只剩 22px 薄灰 `展开顶部` 条；紧凑工具栏保留快速日历、添加日程、日期块、今天、日/周/月；`新点子`/`同步` 隐藏；过滤胶囊仍在日历右上；时间表从 y=162 开始。 |
| `half-960x1080-day-collapsed.png` | 960×1080 / 100%（960×1080） | 1/2 屏默认收起：薄灰条 + 单行紧凑工具栏（日期块 196×74）+ 日历上的过滤胶囊；时间表从 y=150 开始；页头/副工具栏/跨天条隐藏。 |
| `half-960x1080-day-expanded.png` | 960×1080 / 100%（960×1080） | 1/2 屏手动展开：薄灰条隐藏，`收起顶部` 出现在副工具栏；页头、完整工具栏、期限图例、跨天条回归；时间表从 y=312 开始。 |
| `half-960x1080-week-collapsed.png` | 960×1080 / 100%（960×1080） | 1/2 屏周视图默认收起：薄灰条 + 紧凑工具栏 + 过滤胶囊；周看板 5 行折叠保持。 |
| `quarter-684x383-day-collapsed.png` | 684×383 / 100%（684×383） | 大屏 1/4 日视图默认收起：薄灰 `展开顶部` 条 + 日历上的过滤胶囊；整行工具栏隐藏，日程列表从 y=61 开始，首屏可见 3 张卡片；无横向溢出。 |
| `quarter-684x383-day-expanded.png` | 684×383 / 100%（684×383） | 大屏 1/4 手动展开：日期块 160×68（`min-width:160px`）、工具栏 149px 两列、左侧提示隐藏、图例 10px、`收起顶部` 在副工具栏；极短窗口隐藏跨天条，日程从 y=299 开始。 |
| `quarter-684x383-day-collapsed-full.png` | 684×383 / 100%（整页） | 大屏 1/4 收起态整页：10 张可见日程卡（已废除 1 张被默认过滤）、右侧栏堆叠、页脚；确认收起态日程表完整。 |
| `quarter-684x383-week-collapsed.png` | 684×383 / 100%（684×383） | 大屏 1/4 周视图默认收起：薄灰条 + 过滤胶囊 + 周看板（看板内部横向滚动，页面无横向溢出）。 |
| `quarter-684x383-month-collapsed.png` | 684×383 / 100%（684×383） | 大屏 1/4 月视图默认收起：薄灰条 + 过滤胶囊 + 月网格滚动区。 |
| `quarter-600x400-day-collapsed.png` | 600×400 / 100%（600×400） | 大屏 1/4（600×400）默认收起：薄灰条 + 过滤胶囊 + 日程列表从 y=61 开始，首屏 3 张卡片。 |
| `quarter-600x400-day-expanded.png` | 600×400 / 100%（600×400） | 600×400 手动展开：日期块 160×68、工具栏 149px、副工具栏 43px、`收起顶部` 可见；日程从 y=299 开始。 |
| `quarter-480x540-day-collapsed.png` | 480×540 / 100%（480×540） | 1/4 屏日视图默认收起：薄灰条 + 过滤胶囊 + 日程列表从 y=61 开始，首屏可见 4 张卡片。 |
| `quarter-480x540-day-expanded.png` | 480×540 / 100%（480×540） | 1/4 屏手动展开：日期块 160×68、工具栏 149px、副工具栏 59px（图例换行 + `收起顶部`）、跨天条保留；日程从 y=386 开始。 |
| `quarter-480x540-day-collapsed-full.png` | 480×540 / 100%（整页） | 1/4 屏收起态整页：完整日程列表、右侧栏、页脚。 |
| `quarter-480x540-week-collapsed.png` | 480×540 / 100%（480×540） | 1/4 屏周视图默认收起：薄灰条 + 过滤胶囊 + 周看板。 |
| `quarter-480x540-month-collapsed.png` | 480×540 / 100%（480×540） | 1/4 屏月视图默认收起：薄灰条 + 过滤胶囊 + 月网格滚动区。 |
| `quarter-341x384-day-collapsed.png` | 341×384 / 100%（341×384） | 1/4 屏极短窗口默认收起：薄灰条 + 过滤胶囊 + 日程列表从 y=61 开始，首屏 3 张卡片。 |
| `quarter-341x384-day-expanded.png` | 341×384 / 100%（341×384） | 341×384 手动展开：日期块 140×58、工具栏 191px 三行、副工具栏 93px；极短窗口隐藏跨天条，日程从 y=391 开始，需要纵向滚动（展开是手动选择）。 |

## 验证结论

- 19 张截图全部 `horizontalOverflow=false`、`overflowers=0`、`controlOverlaps=0`、`legendOverlaps=0`、`bubbleOverlaps=0`、`filterOverlaps=0`、`expandOverlaps=0`（`manifest.json` 逐张记录）。
- 过滤按钮：19 张全部 `filter.visible=true`、`filter.inFilterBar=true`、`filter.inTopRegion=false`、`filter.inCalendar=true`；收起/展开、宽/窄屏都在日历内容上；`filterAboveContent` 在可见内容时为正值，且与所有事件卡/时间表卡片/月周事件/跨天条无重叠。
- 薄灰条：收起态 12 张全部 `expandBar.visible=true`、`style.position=sticky`、`style.top=0px`、文案 `展开顶部`；展开态 7 张全部 `expandBar.visible=false`。`收起顶部` 只在展开态可见（`collapse.visible=true`），位于副工具栏；收起态隐藏。
- 1/4 屏：684×383、600×400、480×540、341×384 默认收起，整行工具栏隐藏，日程列表从 y=61 开始；684×383 与 600×400 展开态日期块 160×68（`min-width:160px`）、工具栏 149px，与 480×540 展开态一致；341×384 展开态日期块 140×58。
- 1/2 屏：960×1080 收起时工具栏 91px、时间表 y=150；展开时时间表 y=312。
- 桌面：1440×1080 默认展开，时间表 y=320（上一轮 321）；手动收起后 y=162（上一轮 141；吸顶条 37px 换成薄灰条 22px + 过滤行 36px，净增 21px）。
- 客户端导航：341×384 展开态翻下一天、960×1080 收起态翻下一天、1440×1080 收起态翻下一天，均无整页刷新，日期块更新为 2026-12-24 / 星期四，折叠状态保持。
- 浏览器交互检查 41 项全部通过：半屏/1/4/大屏 1/4 默认收起、薄灰条与 `收起顶部` 切换、过滤切换、快速日历抽屉与 Esc、周视图 5 行折叠与展开、月视图计数、手动选择在 resize/客户端导航后保持、刷新回到视口默认、半屏滚动时薄灰条吸顶、当前时间 20s 自动居中与手动滚动不被打断。
- 现有行为：自动优先级 21–30、期限色、优先级边线、拖拽限制、完成/废除过滤、周视图 5 行折叠、快速日历、日期三行与图例直接展开由现有 Node/pytest 用例和本次交互检查覆盖；本次未改这些逻辑。

## 实际命令

```powershell
# 1. 启动隔离服务（后台）
uv run python docs/tasks/20261223-web-top-collapse-2/serve_synthetic.py --port 8923

# 2. 采集全部截图（19 张，输出到 app/acceptance/2026-12-23/web-top-collapse-2/）
node docs/tasks/20261223-web-top-collapse-2/capture-all.mjs

# 3. 浏览器交互检查（含当前时间 20s 自动滚动）
node docs/tasks/20261223-web-top-collapse-2/interact.mjs --url "http://127.0.0.1:8923/my-schedule?view=day&date_value=2026-12-23" --report "data/test-runtime/web-top-collapse-2/interact.json"

# 4. 汇总 manifest
node docs/tasks/20261223-web-top-collapse-2/manifest.mjs

# 5. 测试
node --test tests/js/*.test.cjs
uv run pytest -q tests/test_personal_schedule_pages.py
uv run pytest -q tests
```

`capture.mjs` 通过 CDP 读取 `getComputedStyle`、`dataset` 和 `getBoundingClientRect`，并调用 `Page.captureScreenshot` 保存真实页面截图；`--screen`/`--zoom` 按物理窗口 ÷ 缩放设置 CSS 视口；`--collapse-top`/`--expand-top`/`--toggle-filter`/`--next-day`/`--full-page` 用于切换状态和整页截图。`capture-all.mjs` 逐张调用 `capture.mjs`。`interact.mjs` 通过真实 DOM 点击、CDP `Input.dispatchKeyEvent`（Esc）、`Emulation.setDeviceMetricsOverride` 和真实定时器验证折叠、过滤、抽屉、看板、resize、刷新默认和当前时间自动滚动。

## 测试结果

- `node --test tests/js/*.test.cjs`：212 tests，212 pass，0 fail（`calendar_now_scroll.test.cjs` 断言 20000ms 空闲延迟；`personal_calendar_top.test.cjs` 新增薄灰条与 `收起顶部` 共用状态、不改写按钮文案的用例）。
- `uv run pytest -q tests/test_personal_schedule_pages.py`：47 passed，1 warning（Starlette `BlockingPortal` 弃用警告）。
- `uv run pytest -q tests`：705 passed，8 skipped，2 warnings（192.17s；警告为 Starlette `BlockingPortal` 与 Pillow `getdata` 弃用提示）。
- 浏览器交互检查：41 passed，0 failed（`data/test-runtime/web-top-collapse-2/interact.json`）。
- 截图报告：19 张全部无横向溢出、无控件/图例/气泡/过滤/薄灰条重叠、无页面级溢出元素。

## 未验证项与说明

- 浏览器缩放是用 CDP 设置 CSS 视口模拟的，未在真实 Edge/Chrome 缩放菜单下验证设备像素比、字体渲染和滚动条宽度差异；未验证 Firefox、Safari、触屏手势和屏幕阅读器实际朗读。
- 未验证生产部署、真实账号、真实日程、远程 PostgreSQL、对象存储；本次严格使用本地内存合成数据。
- 1/4 展开态在 684×383、600×400、341×384 仍需要纵向滚动才能看到完整日程（默认收起态从 y=61 开始可见）；展开是手动选择。极短窗口（高度 ≤480）展开时隐藏跨天条，卡片仍标记「从前一天延续 / 延续到次日」。
- 683×768 这类 1/2 屏：收起态沿用 ≤700px 隐藏整行工具栏；展开态高度 768 > 480、宽度 683 > 640，仍用 196px 日期块，不按 1/4 处理。
- 过滤胶囊不吸顶，随日程内容滚动；吸顶的是收起态的薄灰 `展开顶部` 条。过滤胶囊在 341px 宽度下仍完整显示（未截断）。
- 当前时间自动滚动用真实定时器在无头 Edge 中验证；未验证浏览器后台节流、系统睡眠/唤醒、长时间停留后的行为。`personal_calendar_scroll.js` 在本仓库不存在，自动滚动只在 `app.js`。
- 1/4 收起态浮动 `新点子` 气泡仍固定在右下角，可能覆盖日程卡片右下角空白区域；它可拖动，展开后工具栏也有 `新点子`。本次未改气泡位置。
- 最终截图与测试是在 `main` `0e31076` 的工作区改动上采集的；本次在共享文件中的改动限制在：`app/templates/_personal_calendar_toolbar.html`、`app/static/css/personal_calendar_workspace.css`、`app/static/js/personal_calendar_top.js`、`app/static/js/app.js`、`tests/test_personal_schedule_pages.py`、`tests/js/calendar_now_scroll.test.cjs`。未改 Android/Windows 文件，未改 `app/controller/personal_schedule_controller.py` 和 `app/main.py`，未改过滤/模型/数据脚本逻辑。
- `logs/web.md` 未在本次修改（留给主 Agent 集成时统一追加，避免与并行任务重叠）。
