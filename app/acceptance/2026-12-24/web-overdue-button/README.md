# Web 过期未完成按钮与“显示更多”验收（2026-12-24）

## 环境

- 本地隔离服务：`APP_MODE=local`、`STORAGE_BACKEND=memory`，端口 `8942`，合成数据（无真实账号/生产库/对象存储）。
- 无头 Edge CDP，1440×1080，独立临时 profile。
- 合成数据：昨天 18:00–18:30 的未完成“下班”（UUID 事件）、明天 10:00–11:00 的“明天会议”、今天 09:00–10:00 每天重复的“每日站会”。

## 复现与修复

### 1. “过期未完成”点击后整页刷新

- 复现：点击“过期未完成”后 `window.__noReloadMarker` 丢失（整页刷新），`handlesMutation` 返回 `false`，`form.action` 是隐藏输入元素而不是 URL。
- 根因：未完成日程的“延期/废除/过期未完成”表单含 `<input type="hidden" name="action" value="...">`，表单控件名 `action` 覆盖了 `form.action` 属性；`handlesMutation`/`reflectLocalRow`/`queueForm` 读取 `form.action` 得到输入元素，提交未被本地优先处理器拦截，走原生 POST 刷新。
- 修复：`personal_calendar_data.js` 新增 `formAction(form)`，优先读 `form.getAttribute('action')`，回退到字符串 `form.action`；`handlesMutation`/`reflectLocalRow`/`queueForm` 统一使用。
- 修复后：点击“过期未完成”无整页刷新（marker 保留）、行立即移除、`calendar-sync` 发送 `{"action":"expired","event_id":"..."}` 并返回 200、服务端写入 `expired_unfinished_at`、outbox 清空。

### 2. “显示更多”展开未来重复任务

- 复现：`/my-schedule?show_all=1` 的“接下来的安排”出现 15 行，其中 14 行是“每日站会”的未来 occurrence。
- 修复：`personal_calendar_model.js` 的 `sideHTML` 与 `personal_schedule_controller.py` 的 `_dashboard_context` 的 `remaining` 改为：非重复任务按 `end > now`，重复任务仅保留当天 occurrence；`upcoming_all`/“显示更多”不再展开未来重复任务。
- 修复后：`show_all=1` 仅显示当天“每日站会”与“明天会议”两行。

## 截图

- `before-expired.png`：修复前未完成日程区（含“过期未完成”按钮）。
- `after-expired.png`：修复后点击“过期未完成”，行移除且无整页刷新。
- `show-more.png`：修复后“显示更多”仅显示当天重复任务与未来非重复任务。

## 验证

- `node --test tests/js/personal_calendar_data.test.cjs tests/js/personal_calendar_model.test.cjs`：51 passed。
- `uv run pytest -q tests/test_personal_schedule_pages.py`：53 passed。
- 无头 Edge 本地隔离验收：`noReload=true`、`rowRemoved=true`、`syncQueued=true`、`serverExpired=true`、`showMoreNoFutureRepeat=true`。

## 未验证

- 真实账号、生产部署、PostgreSQL、对象存储。
- Firefox/Safari、真实浏览器缩放/DPR/系统字体、触屏/屏幕阅读器。
