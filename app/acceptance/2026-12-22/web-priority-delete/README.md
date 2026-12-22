# Web 临期优先级锁定、长按提示与详情删除验收

日期：2026-12-22（北京时间）。基线：`main` `e30abae`，工作区包含本次未提交的 Web 改动，以及并行任务 `web-layout-fix` 的未提交改动（1/4、1/2 屏布局、图例移到日期旁、移除重复日期标题）。验收只读取当前实现，不修改业务源码，不提交、不推送。

## 环境

- 本地隔离服务：`APP_MODE=local`、`STORAGE_BACKEND=memory`，独立 `PERFORMANCE_DB_PATH=data/test-runtime/priority-delete-performance.sqlite3`、`LOG_DIR=data/test-runtime/priority-delete-logs`，`AI_PROVIDER=static`、`EVENT_TEXT_PARSER_ENGINE=rules`、`SPEECH_MODE=0`、`CALENDAR_SYNC_NOTIFICATIONS=false`、`PERFORMANCE_ENABLED=false`。
- 端口：`127.0.0.1:8912`。未访问生产 8291、远程 PostgreSQL、真实账号、真实日程或对象存储。
- 浏览器：本机 Edge 159 headless CDP（`C:/Program Files (x86)/Microsoft/Edge/Application/msedge.exe`），Node 22 内置 WebSocket 驱动；视口 1440×1080。脚本使用调试端口 `9231`，避免与并行 `web-layout-fix` 验收的 `9225/9226` 冲突；每次运行使用独立 `edge-priority-delete-profile-<pid>` 配置目录。
- 合成数据只存在于内存 mapper，服务退出即消失；临时脚本在 `docs/tasks/20261222-web-priority-delete/`，运行数据在 `data/test-runtime/`，均未提交。

## 合成数据

| 事件 ID | 标题 | 手动优先级 | 时间（相对启动时刻 `now`） | 期望生效优先级 | 用途 |
| --- | --- | --- | --- | --- | --- |
| `11111111-1111-4111-8111-111111111111` | 临期 今晚截止 | 9 | `now-1h` — `now+5h` | 27（自动） | 长按提示、详情/编辑锁定、删除 |
| `22222222-2222-4222-8222-222222222222` | 普通 本周计划 | 12 | `now-1h` — `now+4d` | 12（手动） | 回归：手动优先级仍显示滑块/保存按钮 |
| `33333333-3333-4333-8333-333333333333` | 重复 每日复盘 | 10 | 当日 08:00—09:00，按周重复 | 10（手动） | 回归：重复任务不参与自动优先级 |
| `44444444-4444-4444-8444-444444444444` | 已完成 投递 | 11 | `now-3h` — `now-2h`，已完成 | 11（手动） | 回归：已完成不参与自动优先级 |

事件 ID 使用合法 UUID，确保本地队列的删除操作能通过 `/my-schedule/calendar-sync/{operation_id}` 的 `event_id: UUID` 校验。验收日期为 2026-12-22，`now` 约 11:15（北京时间）。

## 实际命令

```powershell
# 1. 启动隔离服务（后台）
uv run python docs/tasks/20261222-web-priority-delete/serve_synthetic.py --port 8912

# 2. 无头 Edge 交互验收与截图
node docs/tasks/20261222-web-priority-delete/interact.mjs --url http://127.0.0.1:8912 --out-dir app/acceptance/2026-12-22/web-priority-delete --report data/test-runtime/priority-delete-interact-report.json

# 3. Node 测试
node --test tests/js/*.test.cjs

# 4. 日程页 pytest
uv run pytest -q tests/test_personal_schedule_pages.py

# 5. 全量 pytest
uv run pytest -q tests
```

`interact.mjs` 通过 CDP `Input.dispatchMouseEvent` 发送真实鼠标按下/抬起，长按 1000ms 后读取 DOM 与计算样式，并用 `Page.captureScreenshot` 保存截图。最终报告已复制为 `manifest.json`。

## 验证结果

最终交互验收：`passed=24`、`failed=0`、`console=[]`。逐项：

- 服务端详情页（`/my-schedule/events/{id}`）对临期事件：无 `[data-priority-control]`、无 `input[name="priority"]`、无“保存优先级”；显示“优先级 27 日程逼近结束日期，暂不允许调整优先级。”；标题右侧有灰色“删除日程”，计算背景 `rgb(244, 246, 250)`、文字 `rgb(102, 112, 133)`、边框 `rgb(216, 222, 232)`，且按钮位于 `h1` 右侧。
- 服务端详情页对手动事件：仍显示优先级滑块与“保存优先级”，无锁定说明。
- 日视图长按临期卡片 1000ms：出现 `.calendar-priority-notice`，`role="status"`、`aria-live="polite"`、无按钮，文案严格为“日程逼近结束日期，暂不允许调整优先级。”；没有 `.calendar-priority-drag-ghost`，`.time-grid` 没有 `data-priority-gesture`；长按后抬起不打开详情弹窗，提示仍显示。
- 周视图、月视图长按同一临期卡片：同样出现该提示，无拖动幽灵。
- 普通点击临期卡片：仍打开详情弹窗。
- 详情弹窗（本地 `eventPage` 构建）：无滑块、无“保存优先级”，显示“优先级 27”与锁定说明；标题右侧灰色“删除日程”，按钮在 `h1` 右侧。
- 编辑表单（弹窗内）：无滑块、无“保存优先级”，显示锁定说明；底部“删除日程”可见且为灰色。
- 删除二次确认：点击“删除日程”后出现 `.personal-confirm-dialog[open]`，标题“删除日程”，正文“确定删除这项日程吗？此操作不可撤销。”，按钮“取消”“删除日程”，确认按钮背景 `rgb(244, 246, 250)`；事件详情弹窗保持打开。
- 取消确认：确认框关闭，事件仍在本地快照中。
- 确认删除：详情弹窗关闭，日历卡片消失，本地快照无该事件，`outbox` 清空；服务端 `/my-schedule/calendar-data` 也不再返回该事件；同步请求 `/my-schedule/calendar-sync/{operation_id}` 返回 200，响应 `deleted_id` 为该事件。
- 回归：手动事件详情页仍显示滑块/保存按钮；重复、已完成事件未参与自动优先级（pytest 覆盖）。

测试命令结果：

- `node --test tests/js/*.test.cjs`：`# tests 193`、`# pass 193`、`# fail 0`。
- `uv run pytest -q tests/test_personal_schedule_pages.py`：`46 passed`。
- `uv run pytest -q tests`：`699 passed, 8 skipped`（2 条 warning：Starlette `BlockingPortal` 弃用、Pillow `getdata` 弃用）。

过程中的修正（如实记录）：

- 首次全量 pytest 有 1 项失败：`tests/test_calendar_sync.py::test_priority_sync_defaults_to_normal_and_legacy_edits_preserve_existing_priority` 使用固定过去日期 2026-11-13，触发了新的“临期隐藏优先级滑块”行为。已把该用例的合成事件改到 `now + 4 天`，保留其“编辑页显示手动优先级 8”的原意，随后全量通过。
- 首次浏览器验收时，调试端口 9225 与并行 `web-layout-fix` 的 Edge 进程冲突，脚本连到了对方浏览器，读到了旧的失败队列。已改用独立端口 9231 和独立配置目录；最终报告为干净结果。
- 合成事件最初使用非 UUID 字符串 ID，删除同步被 `CalendarSyncInput.event_id: UUID` 校验拒绝（422）。已改为合法 UUID，最终删除同步 200。

## 截图

所有截图位于 `app/acceptance/2026-12-22/web-priority-delete/`，1440×1080，浅色背景，只含合成标题。

- `01-long-press-deadline-notice.png`：日视图长按“临期 今晚截止”后，底部出现“日程逼近结束日期，暂不允许调整优先级。”提示；顶部提示条说明临期自动优先级 21–30 不可调整、长按可查看原因；无拖动幽灵。
- `02-server-detail-locked-priority.png`：服务端详情页；标题“临期 今晚截止”右侧灰色“删除日程”；优先级行显示“优先级 27”与锁定说明，无滑块/保存按钮。
- `03-long-press-week-view.png`：周视图长按同一临期卡片，底部出现相同提示。
- `04-long-press-month-view.png`：月视图长按同一临期卡片，底部出现相同提示。
- `05-detail-dialog-locked-priority.png`：详情弹窗；标题右侧灰色“删除日程”；优先级行显示“优先级 27”与锁定说明，无滑块/保存按钮。
- `06-edit-form-locked-priority.png`：编辑表单；原优先级滑块位置改为“优先级 27 日程逼近结束日期，暂不允许调整优先级。”；底部“删除日程”为灰色。
- `07-detail-delete-confirm.png`：点击标题右侧“删除日程”后的自定义二次确认框；标题“删除日程”、正文“确定删除这项日程吗？此操作不可撤销。”、按钮“取消”“删除日程”（灰色）；详情弹窗仍在后方。
- `08-calendar-after-delete.png`：确认删除后的日历；临期卡片已消失，本地队列已清空，无失败提示。

## 未验证项与说明

- 未使用真实触屏/移动浏览器；长按通过 headless Edge 的真实鼠标指针事件（pointerdown/pointerup）验证，未覆盖 iOS/Android 触屏长按、系统手势与浏览器右键菜单的实际弹出。`contextmenu` 阻止逻辑由 Node 测试覆盖。
- 未在 Safari/Firefox 验证；只验证本机 Edge 159。
- 未验证屏幕阅读器对 `role="status"` 提示的实际朗读；只验证了属性与文案。
- 未在浏览器中等待提示 3.6 秒自动消失；自动消失定时器由 Node 测试覆盖，浏览器验收通过导航/刷新离开。
- 未在浏览器中提交编辑表单以验证“无 priority 字段时保留原手动优先级”；该行为由 `tests/test_personal_schedule_pages.py` 的新用例覆盖（POST 编辑后 `priority` 仍为 5）。
- 未在浏览器中点击编辑表单底部的“删除日程”；只验证了它存在且为灰色。服务端详情页标题右侧的删除按钮也只验证了存在与样式，未在浏览器中点击；其提交路径与编辑页删除共用现有本地队列和 `data.js` 提交处理。详情弹窗标题右侧的删除按钮已完成点击、取消、确认的完整流程。
- 未验证确认框的 Escape 键关闭；代码中 `cancel` 事件会关闭并取消删除，但未做浏览器交互断言。
- 未在浏览器中重新执行手动优先级 1–20 的横向拖动；拖动槽位与自动优先级排除由 `tests/js/calendar_validation.test.cjs` 覆盖，浏览器只验证了手动事件仍显示滑块/保存按钮。
- 未做服务端强制拦截：UI 已隐藏临期事件的优先级滑块/保存按钮，拖拽也排除自动优先级卡片；但直接 `POST /my-schedule/events/{id}/priority` 或同步 `priority` 命令仍按现有 API 接受手动优先级，以保持 Windows/Android 旧客户端兼容。若产品要求服务端拒绝，需要另行确认并同步客户端。
- 未验证真实账号、生产部署、PostgreSQL 或对象存储；本次严格使用本地内存合成数据。
- 未修改 Android/Windows 文件；未提交、未推送。`logs/web.md` 未由本任务写入，留给主 Agent 在整合时记录。

## 并行改动与重叠文件

本任务没有修改 `personal_calendar_workspace.css`、`personal_dashboard.html`、`_personal_calendar_toolbar.html`、`_personal_quick_calendar.html`、`personal_calendar_filter.js`、`personal_calendar_model.js`、`personal_navigation.js`、`personal_quick_calendar.js`。新增的提示、删除按钮、锁定优先级和确认框样式放在新文件 `app/static/css/personal_event_actions.css`，避免与并行任务正在编辑的 `personal_calendar_workspace.css` 冲突。

与并行任务共享的已修改文件：

- `app/controller/personal_schedule_controller.py`：本任务只新增 `_event_page_context` 并改详情/编辑路由；`_dashboard_context` 的 `period_meta` 改动来自 `web-layout-fix`。
- `app/static/js/personal_calendar_data.js`：本任务只改 `lockPriority`、`eventPage` 的 detail/edit 构建；`render` 的 `periodMeta` 和 `init` 的同步按钮改动来自 `web-layout-fix`。
- `app/templates/personal_base.html`：本任务只加 `personal_event_actions.css` 链接；脚本区的 `personal_calendar_top.js` 改动来自 `web-layout-fix`。
- `tests/test_personal_schedule_pages.py`：本任务修改了旧详情断言并追加新用例；`web-layout-fix` 的用例保留。
