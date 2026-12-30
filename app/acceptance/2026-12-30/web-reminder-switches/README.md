# Web 验收：提醒渠道开关与日程编辑器滑动开关

2026-12-30，Edge headless CDP（1440×1080，deviceScaleFactor=1），本地隔离服务 `docs/tasks/20261221-web-responsive/serve_synthetic.py --dataset responsive --port 8913`，合成日程 `synthetic-responsive-02`（周二 项目周会）。未访问生产、真实账号或真实数据。

## 截图

| 截图 | 内容 |
| --- | --- |
| [01-editor-switches.png](01-editor-switches.png) | 编辑日程页：仅上班时间显示、任务跳过周末、添加为重复任务、提醒时间、手机提醒、WinApp 提醒均为滑动开关；手机提醒 / WinApp 提醒默认开启 |

## 实现要点

- 事件模型与同步 payload 新增 `reminder_phone_enabled` / `reminder_windows_enabled`，默认 `true`；旧客户端省略字段时保持原请求指纹与默认开启。
- 日程编辑器新增「手机提醒」「WinApp 提醒」开关；隐藏 `false` + 勾选 `true` 区分未勾选与旧表单缺省。
- 提醒时间、重复任务、星期、仅上班时间显示、任务跳过周末均改为滑动开关；开关只改本地表单状态，保存时统一持久化。
- 服务端渲染表单、本地优先 JS、outbox 编辑基线均保留两个渠道字段。

## 验证

- `node --test tests/js/*.test.cjs`：**289 passed**。
- `uv run pytest -q tests/test_personal_schedule_service.py tests/test_calendar_sync.py tests/test_personal_schedule_pages.py`：**93 passed**。
- `uv run pytest -q tests`：**746 passed / 8 skipped**。
- Edge headless 截图确认编辑页开关样式与默认开启状态；无横向溢出。

## 未验证

- 真实浏览器点击切换并保存的端到端流程（JS 单测覆盖表单值、outbox 基线与服务端持久化；截图只验证渲染）。
- 真实账号、生产部署、PostgreSQL、对象存储；Safari/Firefox、触屏、屏幕阅读器、深色模式。
