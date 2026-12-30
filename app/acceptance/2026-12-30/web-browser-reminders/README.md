# Web 验收：浏览器系统提醒

2026-12-30，Edge headless CDP（1440×1080），本地隔离服务 `docs/tasks/20261221-web-responsive/serve_synthetic.py --dataset responsive --port 8913`，合成日程数据。未访问生产、真实账号或真实数据。

## 截图

| 截图 | 内容 |
| --- | --- |
| [01-calendar-reminder-control.png](01-calendar-reminder-control.png) | 日历工具栏新增「浏览器提醒」按钮与「未开启」状态；点击后才请求 Notification 权限 |

## 实现要点

- 新增 `app/static/js/personal_reminders.js`：工具栏开关、Notification 权限请求、48 小时内提醒规划、`setTimeout` 调度、localStorage 启用/已送达去重、service worker 注册与 `registration.showNotification`（回退 `new Notification`）。
- 新增 `app/static/js/personal_reminder_sw.js`：`notificationclick` 聚焦已有窗口并导航到 `notification.data.url`，否则打开新窗口；忽略跨域 URL。
- `app/main.py` 新增 `GET /personal-reminder-sw.js`，以根作用域提供 worker（`Service-Worker-Allowed: /`，`Cache-Control: no-cache`）。
- 提醒来自 `window.awesomeInterviewCalendarData.snapshot()`，用 `personal_calendar_model.project` 展开重复日程；跳过已完成/已废除/已删除/过期事件；使用 `reminder_offsets_minutes`。
- 通知标题「日程提醒：{title}」，正文「{HH:mm} · {title}」，点击打开 `/my-schedule/events/{event.id}`；不同事件打开各自详情页。
- 浏览器提醒独立于手机/WinApp 渠道开关，由全局浏览器开关 + Notification 权限控制。

## 验证

- `node --test tests/js/personal_reminders.test.cjs`：22 passed；`node --test tests/js/*.test.cjs`：**311 passed**。
- `uv run pytest -q tests/test_personal_schedule_pages.py`：**65 passed**；`uv run pytest -q tests`：**747 passed / 8 skipped**。
- Edge headless CDP：授予通知权限后点击开关，状态变为「已开启」、`aria-pressed=true`、localStorage 标记为 1；service worker 注册在根作用域；`registration.showNotification` 收到标题/正文/事件 URL；再次点击关闭；拒绝权限显示「权限已拒绝」；移除 Notification 显示「不支持」并禁用按钮；无页面运行时异常。

## 未验证

- 真实操作系统通知弹窗与真实点击通知（headless 不可观察；点击处理由 Node VM 测试覆盖）。
- 浏览器关闭后的后台推送/周期同步（当前需页面打开；页面隐藏时仍可调度）。
- 真实账号、生产部署、Safari/Firefox、触屏、屏幕阅读器。
