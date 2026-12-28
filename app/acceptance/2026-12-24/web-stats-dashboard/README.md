# Web 个人设置统计看板验收（2026-12-24 任务）

日期：2026-12-24（任务日，北京时间）；本次采集时间 2026-12-28 13:44–13:52（北京时间）。基线：`main` `efb58f3`，工作区包含本次未提交的 Web 实现。验收只读取当前实现，不提交、不推送。

本次为统计看板的第二轮验收：折线改为平滑曲线，统计看板从设置页底部移到顶部。

> 2026-12-28 追加第三轮验收：鼠标悬停高亮当前曲线、其他曲线变灰、显示当前日期数据。见文末“第三轮：悬停高亮与数据提示”。

## 环境

- 本地隔离服务：`APP_MODE=public_personal`、`STORAGE_BACKEND=postgres`（仅用于通过公开模式启动校验，实际数据全部由内存 mapper 覆盖），`PERFORMANCE_DB_PATH=data/test-runtime/web-stats-dashboard/performance.sqlite3`、`LOG_DIR=data/test-runtime/web-stats-dashboard/logs`、`AI_PROVIDER=static`、`EVENT_TEXT_PARSER_ENGINE=rules`、`SPEECH_MODE=0`、`CALENDAR_SYNC_NOTIFICATIONS=false`、`PERFORMANCE_ENABLED=false`。
- 单端口 `127.0.0.1:8951`，内存 mapper 中的合成数据在服务退出后消失。未访问生产、远程 PostgreSQL、真实账号、真实日程或对象存储。
- 公开模式要求 `PUBLIC_BASE_URL` 以 `https://` 开头，因此脚本设置 `PUBLIC_BASE_URL=https://127.0.0.1:8951`，同时 `AUTH_COOKIE_SECURE=false` 以便本机 HTTP 验收；浏览器实际访问 `http://127.0.0.1:8951`。
- 浏览器：本机 Edge headless CDP（`C:/Program Files (x86)/Microsoft/Edge/Application/msedge.exe`），由 Node 22 内置 WebSocket 驱动；`deviceScaleFactor=1`。
- 临时脚本在 `docs/tasks/20261224-web-stats-dashboard/`（`serve_synthetic.py`、`capture.mjs`），运行数据在 `data/test-runtime/web-stats-dashboard/`，均未提交。

## 合成数据

`serve_synthetic.py` 创建两个合成账号，均使用 `@example.com` 占位邮箱：

- `stats-demo@example.com`：按 2026-12-28（北京时间）向前 90 天生成确定性日程。每天 `completed = 2 + index % 4 + (index % 7 in (0,1) ? 1 : 0)`、`unfinished = 1 + index % 3`、`expired = index % 9 == 0 ? 1 : 0`、额外 `created = index % 5 == 0 ? 1 : 0`（额外新建事件带 `cancelled_at`，只计入 `created`）。事件标题均为“完成/未完成/过期/新建 + 日期 + 序号”的合成文本。
- `stats-empty@example.com`：不创建任何日程，用于验证全 0 数据。

服务端 `PersonalScheduleService.daily_stats(days)` 按 `Asia/Shanghai` 聚合，`days` 从旧到新；本次采集时服务端“今天”为 2026-12-28。

## 实现要点

- 平滑曲线：`account_profile_controller.py` 新增 `_monotone_slopes()` 与 `_smooth_path()`，用 Fritsch-Carlson 单调三次插值（Hermite 转三次贝塞尔）连接相邻数据点，路径为 `M x y C c1x c1y c2x c2y x y ...`，不再出现 `L` 直线段。曲线经过每个数据点；单调插值不产生过冲，控制点 y 再按 `[plot_top, plot_bottom]` 钳制，曲线始终在绘图区内。1 个点输出 `M x y`（无 `C`），2 个点输出 1 段 `C`，空数据输出空路径，全 0 输出贴 0 轴的平滑直线。
- 置顶：`account_profile.html` 导航与内容顺序改为“统计看板 / 基础设置 / 模型配置”，默认 `aria-current="location"` 在“统计看板”；`personal_navigation.js` 的 `updateSettingsNavigation()` 默认高亮 `#stats-dashboard`，仍识别 `#basic-settings`、`#resume-models`、`#stats-dashboard`；`profile_page` 的 `section=models` 仍 302 到 `#resume-models`。
- 样式：`style.css` 为 `.account-profile-stats-head > h2` 补充 `scroll-margin-top`（20/76/126px），锚点跳转不被吸顶导航遮挡。

## 截图

`data/test-runtime/web-stats-dashboard/report-*.json` 保存每张截图的视口、滚动位置、SVG 尺寸、折线路径、图例/总计/切换链接、坐标轴标签、导航高亮、横向溢出与溢出元素数量。本次截图均在页面顶部（`scrollY=0`）采集，直接展示统计看板位于设置页顶部。

| 文件 | 视口 | 展示内容 |
| --- | --- | --- |
| `profile-stats-7d-1440x1080.png` | 1440×1080 | 7 天范围（2026-12-22 至 2026-12-28）：统计看板位于“个人设置”标题下方、基础设置之前；4 条平滑曲线（完成绿、未完成橙、过期未完成灰、新建蓝）各 6 段 `C`、7 个数据点圆点、7 个日期标签、y 轴 0–8、总计 完成 26 / 未完成 15 / 过期未完成 0 / 新建 42、图例、范围/时区、7 天高亮；左侧导航“统计看板”高亮。 |
| `profile-stats-30d-1440x1080.png` | 1440×1080 | 30 天范围（2026-11-29 至 2026-12-28）：x 轴均匀抽 7 个日期标签（11-29、12-04、12-09、12-13、12-18、12-23、12-28），y 轴 0–10，总计 完成 111 / 未完成 60 / 过期未完成 3 / 新建 180，每条曲线 29 段 `C`，30 天高亮。 |
| `profile-stats-90d-1440x1080.png` | 1440×1080 | 90 天范围（2026-09-30 至 2026-12-28）：x 轴 7 个日期标签（09-30、10-15、10-30、11-13、11-28、12-13、12-28），y 轴 0–10，总计 完成 339 / 未完成 180 / 过期未完成 10 / 新建 547，每条曲线 89 段 `C`，90 天高亮。 |
| `profile-stats-30d-480x900.png` | 480×900 | 窄屏 30 天：统计看板在顶部、导航 3 列、总计 2×2 网格、SVG 412×149 响应式缩放、图例换行；无横向溢出。 |
| `profile-stats-zero-1440x1080.png` | 1440×1080 | 无日程账号（全 0）：总计 0/0/0/0，y 轴 0–1，4 条曲线为贴 0 轴的平滑直线（各 6 段 `C`，控制点 y 均为 226），图例与切换链接正常。 |

## 验证结论

- 平滑曲线：5 张截图的 4 条曲线路径均只含 `M`/`C`，无 `L`；7 天每条 6 段 `C`、30 天 29 段、90 天 89 段，段数等于数据点数减一；路径端点与 7 天圆点坐标一致（单测逐点断言），控制点 y 均在 `[16, 226]` 绘图区内。
- 置顶：`report-*.json` 中 `sectionRect.top=188`（1440×1080，`scrollY=0`），统计看板在“个人设置”标题下方、基础设置之前；`navLinks` 顺序为 统计看板 / 基础设置 / 模型配置，默认 `统计看板` 为 `location`。
- 导航高亮：`#basic-settings` 时高亮“基础设置”（`check-basic.json`），`#resume-models` 时高亮“模型配置”（`check-models.json`），无 hash 时高亮“统计看板”。
- 7/30/90 天切换：浏览器内从 7 天页点击“90 天”，URL 变为 `/my-schedule/profile?stats_days=90#stats-dashboard`，范围/时区更新为 90 天，90 天链接高亮，导航仍高亮“统计看板”，页面滚动到统计看板（`check-switch.json`，`scrollY=200`）。
- 空 `days` 显示“暂无统计数据”且不渲染 SVG；全 0 数据仍渲染 0–1 轴与平滑平线（见 `profile-stats-zero-1440x1080.png`）。
- 5 张截图均无横向溢出（`horizontalOverflow=false`、`overflowers=0`）；1440×1080 下 SVG 750×271，480×900 下 SVG 412×149。
- 保存失败（工作时间结束早于开始）的 422 重渲染保留统计看板、置顶顺序、默认导航高亮与所选 `stats_days`，由 `tests/test_personal_schedule_pages.py` 覆盖。

## 实际命令与结果

- `uv run pytest -q tests/test_personal_schedule_pages.py`：59 passed。
- `uv run pytest -q tests`：732 passed / 8 skipped（211.17s；含并行 Android/Windows 改动）。
- `node --test tests/js/*.test.cjs`：241 passed（本次改了 `personal_navigation.js`，已运行确认无回归）。
- 本地隔离服务：`uv run python docs/tasks/20261224-web-stats-dashboard/serve_synthetic.py --port 8951`。
- 截图：`node docs/tasks/20261224-web-stats-dashboard/capture.mjs --url "http://127.0.0.1:8951/my-schedule/profile?stats_days=7" --out "app/acceptance/2026-12-24/web-stats-dashboard/profile-stats-7d-1440x1080.png" --session-file "data/test-runtime/web-stats-dashboard/session-demo.txt" --report "data/test-runtime/web-stats-dashboard/report-7d.json"`（30/90 天、窄屏、全 0 账号同理；窄屏加 `--width 480 --height 900`，全 0 账号用 `session-empty.txt`）。
- 导航与切换检查：`capture.mjs --url "...?stats_days=7#basic-settings"`、`--url "...?stats_days=7#resume-models"`、`--url "...?stats_days=7" --click-text "90 天"`，报告写入 `check-basic.json`、`check-models.json`、`check-switch.json`。

## 未验证与已知问题

- 真实账号、生产部署、PostgreSQL、对象存储、真实日程数据。
- Firefox/Safari、真实浏览器缩放/DPR/系统字体差异、触屏、屏幕阅读器。
- 空 `days` 状态由单测用桩服务覆盖；真实 `daily_stats` 始终返回区间内每天一行，因此截图中的“空数据”表现为全 0 而非无行。
- 90 天数据点密集，平滑曲线在相邻点间仍有小幅起伏；这是逐点经过的单调三次插值的预期表现，未做降采样。
- 未提交、未推送。

## 第三轮：悬停高亮与数据提示（2026-12-28）

采集时间 2026-12-28 14:10–14:30（北京时间）。基线：`main` `95042ff`，工作区包含本次未提交的 Web 实现。验收只读取当前实现，不提交、不推送。

### 实现要点

- 数据：`account_profile_controller.py` 的 `_build_stats_chart()` 为每个 `point` 增加 `date`（`YYYY-MM-DD`，来自 `days[index].date`）；`account_profile.html` 在图表 `<figure>` 内嵌入 `<script type="application/json" id="stats-chart-data" data-stats-chart-data>{{ stats_chart|tojson }}</script>`，路径与 7 天圆点增加 `data-series`，并加入 `data-stats-tooltip` 的 `role="status" aria-live="polite"` 提示层。
- 脚本：新增 `app/static/js/personal_stats_chart.js`，在 `personal_base.html` 的 scripts 块以 `defer` 加载（所有个人页可用，SPA 导航到个人设置后由 `personal:navigated` 重新初始化）。鼠标/指针在 SVG 内移动时用 `getScreenCTM()` 把客户端坐标映射到 SVG 坐标；对每条 `.stats-line` 用 `getTotalLength()`/`getPointAtLength()` 每 4 个 SVG 单位采样，取最近采样点距离 ≤ 24 的曲线为当前曲线（超出阈值或离开绘图区不激活）；再按鼠标 x 找该曲线最近数据点，得到日期与索引。激活时给 SVG 与统计区块加 `is-hovering`、当前曲线/圆点/总计/图例加 `is-active`，显示垂直虚线参考线、当前数据点圆点标记与 tooltip（日期 + 4 条序列数值，当前序列行加粗）；tooltip 位置跟随鼠标并钳制在 SVG 内，`pointer-events: none`。`pointerleave`/`pointercancel`/非鼠标 `pointerup` 清除全部激活态；窗口缩放时清除。1 点路径长度为 0 时回退到数据点采样。
- 样式：`style.css` 统计看板段增加 `.stats-chart { position: relative; }`、`.stats-chart-svg.is-hovering .stats-line:not(.is-active)` 灰色 `#cbd5e1` + 透明度 0.55、`.stats-line.is-active` 3.5px 加粗、非当前圆点变灰、`.stats-guide`、`.stats-marker`、`.stats-tooltip` 及非当前总计/图例弱化。
- 测试：新增 `tests/js/personal_stats_chart.test.cjs`（最近曲线/阈值、最近点索引、tooltip 行、tooltip 钳制、单点路径回退、脚本钩子）；`tests/test_personal_schedule_pages.py` 增加图表 JSON、`data-series`、tooltip、脚本加载与 point `date` 断言。

### 截图

报告写入 `data/test-runtime/web-stats-dashboard/hover-*.json`，记录 SVG 类名、4 条曲线的 `stroke`/`opacity`/`stroke-width`、参考线、标记、tooltip 文本与矩形、激活的总计/图例/圆点数量。

| 文件 | 视口 | 展示内容 |
| --- | --- | --- |
| `hover-completed-30d.png` | 1440×1080 | 30 天图悬停“完成”曲线第 20 个数据点（2026-12-19）：完成曲线保持绿色并加粗到 3.5px，未完成/过期未完成/新建曲线变灰 `rgb(203, 213, 225)`、透明度 0.55；垂直虚线参考线 x=499.17，绿色标记在 (499.17, 184)；tooltip 显示 `2026-12-19` 与 完成 2 / 未完成 3 / 过期未完成 0 / 新建 6，当前行“完成”加粗；总计与图例仅“完成”保持高亮。 |
| `hover-unfinished-30d.png` | 1440×1080 | 30 天图悬停“未完成”曲线第 20 个数据点：未完成曲线保持橙色并加粗，其余 3 条变灰；标记在 (499.17, 163)；tooltip 同一日期，当前行“未完成 3”加粗；总计与图例仅“未完成”高亮。 |
| `hover-7d.png` | 1440×1080 | 7 天图悬停“完成”曲线第 3 个数据点（2026-12-25）：完成曲线加粗、其余变灰，7 个完成圆点保持原色（`activePoints=7`）；tooltip 显示 完成 4 / 未完成 3 / 过期未完成 0 / 新建 7。 |
| `hover-90d.png` | 1440×1080 | 90 天图悬停“完成”曲线第 45 个数据点（2026-11-14）：完成曲线加粗、其余变灰；tooltip 显示 完成 3 / 未完成 1 / 过期未完成 1 / 新建 6。 |
| `hover-30d-480x900.png` | 480×900 | 窄屏 30 天图（SVG 412×149）悬停“完成”第 20 个数据点：坐标映射与 tooltip 钳制正常，tooltip 矩形 (156, 500, 150×113) 完全落在 SVG (34, 500, 412×149) 内；无横向溢出。 |
| `hover-zero-7d.png` | 1440×1080 | 无日程账号全 0 的 7 天图：4 条曲线重叠在 y=226，悬停后第一条“完成”激活（绿色加粗），其余变灰；tooltip 显示 2026-12-25 与 4 项均为 0。 |
| `hover-spa-navigated-30d.png` | 1440×1080 | 从 `/my-schedule` 点击导航“个人设置”经 SPA 导航到 `/my-schedule/profile` 后再悬停“完成”第 20 个数据点：`personal:navigated` 重新初始化成功，激活态、参考线、标记与 tooltip 与直接加载一致。 |

### 验证结论

- 悬停激活：`hover-completed-30d.json` 中 `svgClass="stats-chart-svg is-hovering"`、`sectionClass` 含 `is-hovering`；完成曲线 `is-active`、`stroke=rgb(18, 161, 80)`、`opacity=1`、`stroke-width=3.5px`；其余 3 条 `stroke=rgb(203, 213, 225)`、`opacity=0.55`、`stroke-width=2.5px`；参考线 `x1=x2=499.17, y1=16, y2=226` 可见；标记 `cx=499.17, cy=184` 可见；tooltip `hidden=false`、`role=status`、`aria-live=polite`、`pointer-events=none`，文本 `2026-12-19完成2未完成3过期未完成0新建6`；激活总计/图例均为“完成”。
- 切换曲线：`hover-unfinished-30d.json` 中未完成曲线 `is-active`、橙色 `rgb(224, 122, 47)`、3.5px，其余 3 条灰色；激活总计/图例为“未完成”。
- 离开清除：`hover-leave-30d.json` 中鼠标移出 SVG 后 `svgClass="stats-chart-svg"`、参考线与标记 `visible=false`、tooltip `hidden=true` 且文本为空、4 条曲线恢复原色与 2.5px 线宽、无激活总计/图例。
- 范围与响应式：7/30/90 天、480×900 窄屏与全 0 账号均能激活并显示正确日期与数值；窄屏 tooltip 被钳制在 SVG 内。
- SPA 重新初始化：`hover-spa-navigated-30d.json` 的 URL 为 `/my-schedule/profile`，悬停状态与直接加载一致。
- 回归：7 天页点击“90 天”后 URL 为 `/my-schedule/profile?stats_days=90#stats-dashboard`，90 天高亮，导航“统计看板”为 `location`（`check-switch-hover.json`）；置顶顺序与 422 重渲染由 `tests/test_personal_schedule_pages.py` 覆盖。

### 实际命令与结果

- `node --test tests/js/*.test.cjs`：248 passed。
- `uv run pytest -q tests/test_personal_schedule_pages.py`：60 passed。
- `uv run pytest -q tests`：733 passed / 8 skipped（160.91s）。
- 本地隔离服务：`uv run python docs/tasks/20261224-web-stats-dashboard/serve_synthetic.py --port 8952`。
- 截图：`node docs/tasks/20261224-web-stats-dashboard/capture.mjs --url "http://127.0.0.1:8952/my-schedule/profile?stats_days=30" --out "app/acceptance/2026-12-24/web-stats-dashboard/hover-completed-30d.png" --session-file "data/test-runtime/web-stats-dashboard/session-demo.txt" --report "data/test-runtime/web-stats-dashboard/hover-completed-30d.json" --hover-series completed --hover-index 20`（其余截图同理，分别替换 `stats_days`、`--hover-series`、`--hover-index`、`--width/--height`、`--session-file`；SPA 截图加 `--url ".../my-schedule" --click-text "个人设置"`；离开检查加 `--hover-leave true`）。

### 未验证与已知问题

- 1 点/2 点数据的真实浏览器悬停：真实 `daily_stats` 始终返回区间内每天一行，浏览器只验证了 7/30/90 天与全 0；1 点路径回退由 `tests/js/personal_stats_chart.test.cjs` 的 `seriesSamples` 用例覆盖，2 点路径由 `_build_stats_chart` 单测覆盖。
- 触屏、Firefox/Safari、真实浏览器缩放/DPR/系统字体差异、屏幕阅读器对 `aria-live` 的实际播报。
- 保存失败 422 重渲染后的浏览器悬停：由 `tests/test_personal_schedule_pages.py` 覆盖重渲染内容，未在浏览器提交非法表单验证。
- 真实账号、生产部署、PostgreSQL、对象存储、真实日程数据。
- 未提交、未推送。
