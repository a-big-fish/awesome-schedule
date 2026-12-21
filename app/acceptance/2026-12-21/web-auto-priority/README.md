# Web 期限自动优先级 21–30 与常态底色视觉验收

日期：2026-12-21（北京时间）。基线：`main` `b0c66cf`，工作区包含本次未提交的 Web 自动优先级实现。验收只读取当前实现，不修改业务源码，不提交、不推送。

## 环境

- 本地隔离服务：`APP_MODE=local`、`STORAGE_BACKEND=memory`，独立 `PERFORMANCE_DB_PATH=data/test-runtime/auto-priority-performance.sqlite3`、`LOG_DIR=data/test-runtime/auto-priority-logs`，`AI_PROVIDER=static`、`EVENT_TEXT_PARSER_ENGINE=rules`、`SPEECH_MODE=0`、`CALENDAR_SYNC_NOTIFICATIONS=false`、`PERFORMANCE_ENABLED=false`。
- 两个独立端口：`127.0.0.1:8899`（周视图全量合成数据）和 `127.0.0.1:8900`（日视图重叠对）。未访问生产 8291、远程 PostgreSQL、真实账号、真实日程或对象存储。
- 浏览器：本机未安装 Playwright，使用 Edge 159 headless CDP（`C:/Program Files (x86)/Microsoft/Edge/Application/msedge.exe`），由 Node 22 内置 WebSocket 驱动；视口 1440px 宽，浅色背景。
- 合成数据只存在于内存 mapper，服务退出即消失；临时脚本在 `docs/tasks/20261221-auto-priority/`，运行数据在 `data/test-runtime/`，均未提交。

## 合成数据

周视图数据集（`--dataset week`，服务启动时 `now=2026-12-21 18:05` 左右）：

| 卡片 | 手动优先级 | 剩余时间 | 期望生效优先级 | 期限档 | 期望底色 |
| --- | --- | --- | --- | --- | --- |
| 80h 回退手动 | 20 | 80h | 20（回退手动） | 常态 | `#EAF2FF` |
| 72h 自动21 | 19 | 72h | 21 | 72h 内 | `#FFF7E7` |
| 48h 自动22 | 18 | 48h | 22 | 72h 内 | `#FFF7E7` |
| 36h 自动23 | 17 | 36h | 23 | 72h 内 | `#FFF7E7` |
| 24h 自动24 | 16 | 24h | 24 | 24h 内 | `#FFF0D5` |
| 18h 自动25 | 15 | 18h | 25 | 24h 内 | `#FFF0D5` |
| 12h 自动26 | 14 | 12h | 26 | 24h 内 | `#FFF0D5` |
| 6h 自动27 | 13 | 6h | 27 | 6h 内 | `#FCE4DC` |
| 3h 自动28 | 12 | 3h | 28 | 6h 内 | `#FCE4DC` |
| 2h 自动29 | 11 | 2h | 29 | 6h 内 | `#FCE4DC` |
| 1h 自动30 | 10 | 1h | 30 | 1h 内 | `#FBE1E5` |
| 逾期 自动30 | 9 | 已逾期 1h | 30 | 1h 内 / 逾期 | `#FBE1E5` |
| 常态 手动8…1 | 8…1 | 100h | 8…1 | 常态 | `#EAF2FF` |
| 重复 手动18 | 18 | 当日重复 | 18 | 不参与期限变色 | `#EAF2FF` |
| 已完成 手动17 | 17 | 2h（已完成） | 17 | 不参与期限变色 | 既有完成态样式 |
| 已废除 手动16 | 16 | 3h（已废除） | 16 | 不参与期限变色 | 既有废除态样式 |

日视图重叠数据集（`--dataset overlap`，服务启动时 `now=2026-12-21 18:10` 左右）：

- `临期自动30`：手动优先级 10，17:10–19:10，剩余 1h，生效优先级 30。
- `手动20`：手动优先级 20，17:10–24:00（跨天到 12-25），剩余 80h，回退手动优先级 20。
- 两张卡片同一时段重叠，用于验证生效优先级降序时自动优先级卡片在左。

## 实际命令

```powershell
# 1. 启动隔离服务（后台）
uv run python docs/tasks/20261221-auto-priority/serve_synthetic.py --dataset week --port 8899
uv run python docs/tasks/20261221-auto-priority/serve_synthetic.py --dataset overlap --port 8900

# 2. 周视图主截图（1440x1200）
node docs/tasks/20261221-auto-priority/capture.mjs --url "http://127.0.0.1:8899/my-schedule?view=week&date_value=2026-12-21" --out "data/test-runtime/auto-priority-week-full.png" --report "data/test-runtime/auto-priority-week-report.json" --click-toggle --width 1440 --height 1200 --wait-ms 3000

# 3. 周视图全部行（1440x3000）
node docs/tasks/20261221-auto-priority/capture.mjs --url "http://127.0.0.1:8899/my-schedule?view=week&date_value=2026-12-21" --out "data/test-runtime/auto-priority-week-tall.png" --report "data/test-runtime/auto-priority-week-tall-report.json" --click-toggle --width 1440 --height 3000 --wait-ms 3000

# 4. 周视图滚动到 2h 卡片（1440x1200，仅视口）
node docs/tasks/20261221-auto-priority/capture.mjs --url "http://127.0.0.1:8899/my-schedule?view=week&date_value=2026-12-21" --out "data/test-runtime/auto-priority-week-compact3.png" --report "data/test-runtime/auto-priority-week-compact3-report.json" --click-toggle --scroll-selector '.calendar-board-event[href="/my-schedule/events/synthetic-auto-09"]' --viewport-only --width 1440 --height 1200 --wait-ms 3000

# 5. 日视图重叠对（1440x1200）
node docs/tasks/20261221-auto-priority/capture.mjs --url "http://127.0.0.1:8900/my-schedule?view=day&date_value=2026-12-21" --out "data/test-runtime/auto-priority-overlap.png" --report "data/test-runtime/auto-priority-overlap-report.json" --scroll-selector '.event-card[href="/my-schedule/events/synthetic-overlap-auto"]' --width 1440 --height 1200 --wait-ms 3000

# 6. 校验浏览器计算样式与位置
uv run python docs/tasks/20261221-auto-priority/verify_reports.py
```

`capture.mjs` 通过 CDP 读取 `getComputedStyle`、`dataset` 和 `getBoundingClientRect`，并调用 `Page.captureScreenshot` 保存真实页面截图。周视图截图前点击“切换全部日程”以显示已完成/已废除卡片。

## 验证结果

`verify_reports.py` 输出：`week_cards_checked=23`、`week_unique_cards=23`、`failures=[]`；逐卡明细保存在 `data/test-runtime/auto-priority-verification.json`。逐项结果：

- 图例标题：`期限紧迫度（临期自动优先级 21–30，边线为手动优先级）`，包含“临期自动优先级 21–30”。
- 常态底色：`80h 回退手动`、`重复 手动18`、`常态 手动8…1` 的计算背景色均为 `rgb(234, 242, 255)`（`#EAF2FF`）。
- 四档期限色：`72h/48h/36h` 为 `rgb(255, 247, 231)`（`#FFF7E7`）；`24h/18h/12h` 为 `rgb(255, 240, 213)`（`#FFF0D5`）；`6h/3h/2h` 为 `rgb(252, 228, 220)`（`#FCE4DC`）；`1h/逾期` 为 `rgb(251, 225, 229)`（`#FBE1E5`）。
- 生效优先级：`72h…1h` 依次显示 21、22、23、24、25、26、27、28、29、30；逾期显示 30；`80h` 回退显示 20；重复显示 18；已完成显示 17；已废除显示 16；常态手动卡片显示 8…1。卡片内“优先级 N”文本与 `data-priority` 一致。
- 边线颜色：所有参与优先级着色的卡片（含临期自动优先级卡片）的 `border-inline-start-color` 与按手动优先级 1–20 计算的 OKLCH 值一致。例如 `1h 自动30`（手动 10）为 `oklch(0.573158 0.118947 266.474)`，`72h 自动21`（手动 19）为 `oklch(0.516316 0.137895 293.947)`，`80h 回退手动`（手动 20）为 `oklch(0.51 0.14 297)`。已完成/已废除卡片沿用既有完成态/废除态样式（与 Windows 端一致），不套用手动优先级边线。
- 重叠顺序：日视图中 `临期自动30` 的 `left=309px`，`手动20` 的 `left=426px`，自动优先级卡片在左，符合生效优先级降序；两张卡片背景分别为 `rgb(251, 225, 229)` 和 `rgb(234, 242, 255)`。
- 截图内容检查：四张截图均为 1440px 宽、浅色背景，无空白、无乱码；只包含合成标题（如“80h 回退手动”“临期自动30”），无真实账号、真实日程、Cookie 或对象存储地址。周视图看板本身是可滚动区域，`web-auto-priority.png` 显示首屏，`web-auto-priority-all-rows.png` 显示全部 23 行，未出现内容被截断或错位。

## 截图

- `web-auto-priority.png`（1440x1200）：周视图首屏。图例、跨天摘要（80h、72h、48h、36h、24h、18h、12h、6h、常态手动 1–8）和看板顶部（1h 自动30、逾期 自动30）。可直接看到常态浅蓝底色与四档期限色。
- `web-auto-priority-board.png`（1440x1200）：周视图看板滚动到 2h 卡片，显示 1h 自动30、逾期 自动30、2h 自动29、3h 自动28、6h 自动27、12h 自动26 的底色与优先级。
- `web-auto-priority-all-rows.png`（1440x3000）：周视图全部 23 行，包含 2h/3h、重复 手动18、已完成 手动17、已废除 手动16，以及跨天摘要和侧栏。
- `web-auto-priority-overlap.png`（1440x1200）：日视图重叠对，`临期自动30` 在左、`手动20` 在右；同时显示图例、跨天摘要和“临期自动优先级 21–30 不可拖动”提示。

## 未验证项与说明

- 未在浏览器中实际执行横向拖动，只确认了拖动提示文案和卡片 `data-auto-priority` 标记；拖动逻辑由现有 Node 测试覆盖。
- 未截取月视图和窄屏/移动端布局；本次只验证周视图与日视图。
- 未在浏览器中等待跨阈值实时刷新（如 6h→3h）；阈值映射由现有 pytest/Node 测试覆盖。
- 未与旧版灰色底色做同屏对比；本次只记录当前实现的 `#EAF2FF` 计算值。
- 未验证生产部署、真实账号、真实日程、远程 PostgreSQL 或对象存储；本次验收严格使用本地内存合成数据。
- 已完成/已废除卡片不套用手动优先级边线，沿用既有完成态/废除态样式；这与 Windows 端 `CalendarLayouts.cs` 的处理一致。若产品要求这两类也显示手动优先级边线，需要另行确认。
