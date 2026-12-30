# Web 开发日志

本文件只记录 Web / FastAPI / Jinja2 / 浏览器侧的变化。Windows、Android 的日志分别由对应维护者维护，不在此处代写。

格式：日期、关联提交、解决的问题、采用的方法、验证方式。

---

## 2026-12-30 · 精确输入分钟网格撑开与 1 分钟粒度

- 源码提交 `018c54c`（main，基线 `60ee0b8`），未发布、未改版本号。
- 精确输入：`.personal-clock-columns` 从等宽两列改为 `4fr / 6fr`，分钟网格撑满右侧列，60 个分钟按钮与小时按钮宽度接近；`clock-1440x1080.png` 已重拍。
- 粒度：`personal_time_band.js` 的 `SNAP_MINUTES` 从 5 改为 1；边缘拖动、带体整体平移、背景点选、精确输入分钟按钮均按 1 分钟；最小间隔仍为 15 分钟。键盘方向键改为 1 分钟、Shift 5 分钟；提示文案同步。
- 验证：`node --test tests/js/*.test.cjs` **312 passed**；`uv run pytest -q tests` **748 passed / 8 skipped**；Edge headless 时间带验收 9 张截图、24 项检查通过；新增测试覆盖分钟 21 可选与 1 分钟吸附。

## 2026-12-30 · Web 浏览器系统提醒

- 源码提交 `0f06331`（main，基线 `6e2c3fb`），未发布、未改版本号。
- 新增 `app/static/js/personal_reminders.js`：日历工具栏「浏览器提醒」开关、点击后请求 Notification 权限、48 小时内提醒规划、`setTimeout` 调度、localStorage 启用/已送达去重、service worker 注册与 `registration.showNotification`（回退 `new Notification`）。
- 新增 `app/static/js/personal_reminder_sw.js`：`notificationclick` 聚焦已有窗口并导航到 `notification.data.url`，否则打开新窗口；忽略跨域 URL。`app/main.py` 新增 `GET /personal-reminder-sw.js` 以根作用域提供 worker（`Service-Worker-Allowed: /`，`no-cache`）。
- 提醒来自 `window.awesomeInterviewCalendarData.snapshot()`，用 `personal_calendar_model.project` 展开重复日程；跳过已完成/已废除/已删除/过期事件；使用 `reminder_offsets_minutes`。通知标题「日程提醒：{title}」，正文「{HH:mm} · {title}」，点击打开 `/my-schedule/events/{event.id}`；不同事件打开各自详情页。浏览器提醒独立于手机/WinApp 渠道开关，由全局浏览器开关 + Notification 权限控制。
- 验证：`node --test tests/js/*.test.cjs` **311 passed**；`uv run pytest -q tests` **747 passed / 8 skipped**；Edge headless CDP 授予通知权限后点击开关，状态变为「已开启」、`aria-pressed=true`、localStorage 标记为 1，service worker 注册在根作用域，`registration.showNotification` 收到标题/正文/事件 URL；拒绝权限显示「权限已拒绝」，移除 Notification 显示「不支持」并禁用按钮。证据见 [Web 验收](../app/acceptance/2026-12-30/web-browser-reminders/README.md)。
- 未验证：真实操作系统通知弹窗与真实点击通知（headless 不可观察；点击处理由 Node VM 测试覆盖）；浏览器关闭后的后台推送/周期同步（当前需页面打开）；真实账号/生产。

## 2026-12-30 · 时间带整体拖动与提醒渠道开关

- 源码提交 `6187cf9`（main，基线 `a8318cb`），未发布、未改版本号。
- 时间带：`personal_time_band.js` 新增 `moveBand`（5 分钟吸附、保持时长、范围钳制）；`personal_time_picker.js` 的带体可拖动整体上下移动，上下手柄仍优先；带体右上/右下新增实时 `HH:mm` 标签，拖动边缘或带体时同步更新。Edge headless 验收 9 张截图、24 项检查通过。
- 提醒：事件模型与同步 payload 新增 `reminder_phone_enabled`/`reminder_windows_enabled`（默认 true，旧客户端省略时保持原请求指纹）；`personal_schedule_controller.py` 解析隐藏 false + 勾选 true，缺省默认 true；`personal_calendar_data.js` 的 `formValues` 与 `personal_calendar_outbox.js` 的 `editBase` 保留字段。
- 开关：日程编辑器的提醒时间、重复任务、星期、仅上班时间显示、任务跳过周末改为滑动开关；新增「手机提醒」「WinApp 提醒」开关；开关只改本地表单状态，保存时持久化。`style.css` 增加共享 `.switch` 样式，`personal_event_workspace.css` 移除旧勾选样式。
- 验证：`node --test tests/js/*.test.cjs` **289 passed**；`uv run pytest -q tests` **746 passed / 8 skipped**；Edge headless 编辑页截图确认开关渲染与默认开启。证据见 [Web 验收](../app/acceptance/2026-12-30/web-reminder-switches/README.md)。
- 未验证：真实浏览器点击切换并保存的端到端流程；`mobile_api_controller.py` 的 `NativeEventInput` 未新增字段（Android 走 calendar-sync，不受影响）；真实账号/生产。

## 2026-12-29 · 发布 Web 时间带与三端重叠提示

- 源码提交 `546d0ee`（main，含 Web `b2915e7`、Windows `841c8aa`、Android `546d0ee`），未改 Web 版本号。
- 发布：Web 服务从仓库 `uv run awesome-schedule --reload` 运行；发布过程中服务曾被外部任务停止，已重启并确认 `http://127.0.0.1:8291/download/windows` 200、公网 `https://schedule.hunaochufang.xyz/download/windows` 200 且显示 Windows 1.7.3；公网 `personal_time_band.js`、`personal_time_picker.js` 均 200 且包含时间线/时间带实现。
- 验证：`node --test tests/js/*.test.cjs` 281 passed；`uv run pytest -q tests` 739 passed / 8 skipped；Edge headless 时间带验收 7 张截图、13 项检查通过。证据见 [Web 时间带验收](../app/acceptance/2026-12-29/web-time-band/README.md)。

## 2026-12-29 · Web 时间选择器新增可拖拽时间带

- 需求：用户认可 WinApp 的拖拽时间框设计，希望 Web 新增日程/编辑日程也提供同样的时间带交互，并保持当前 Web 样式。
- 方法：
  - 新增 `app/static/js/personal_time_band.js` 纯函数模块：时间线范围（覆盖工作时段、当天日程与当前时间带，至少 6 小时）、5 分钟吸附、上/下边缘拖动、背景点选 1 小时窗口、15 分钟最小间隔、范围钳制、事件投影/重复展开/分栏/冲突计数。
  - `app/static/js/personal_time_picker.js` 的时间步骤改为时间线优先：左侧日期/时段摘要与「时间线 / 精确输入」切换，右侧当天日程块与蓝色选中时间带；时间带 `z-index:3` 盖在日程块层之上，上下手柄独立可抓取；支持鼠标/触摸拖动、方向键 5 分钟、Shift 15 分钟、PageUp/PageDown 30 分钟、Home/End 到边界；确认时同时写入 `start_at`/`end_at`，重复任务固定系列开始日，单字段表单保留原小时/分钟网格。
  - `app/templates/base.html` 在 picker 前加载 helper；`app/static/css/style.css` 增加时间线、时间带、手柄、摘要卡、模式切换与 760px 以下单列布局，沿用现有 Web 白卡/蓝色主色/圆角样式。
  - 修复服务端渲染字段 `data-time-mode="date"` 初始化未同步到 `__timeMode` 的问题，只选日期的新建日程打开时保持日期模式。
- 验证：`node --test tests/js/*.test.cjs` **281 passed**；`uv run pytest -q tests/test_personal_time_picker_ui.py tests/test_personal_schedule_pages.py` **66 passed**；`uv run pytest -q tests` **739 passed / 8 skipped**。Edge headless CDP 本地隔离验收 7 张截图、13 项检查全部通过：真实鼠标拖动上边缘 10:00→10:30、结束保持 11:00，摘要/时长/冲突提示/ARIA 同步；桌面 1440×1080 与移动 480×900 无横向溢出。证据见 [Web 验收](../app/acceptance/2026-12-29/web-time-band/README.md)。
- 未验证：真实触屏手机/平板、Safari/Firefox、屏幕阅读器、系统缩放/字体放大、深色模式、生产数据；多天日程按选中日期显示当天片段并在确认时收拢到该日期（与 WinApp 时间带语义一致，跨天保留需另行约定）；未发布、未改版本号。

## 2026-12-29 · 新建日程时间重叠改为自动保存并提示

- 问题：首次创建日程遇到时间重叠时，Web 仍弹出「日程时间有重叠 / 仍要保存 / 返回调整」二次确认；用户要求三端统一去掉该确认，直接保存后用弹窗/提示告知重叠。
- 方法：
  - `app/static/js/personal_calendar_data.js`：`acceptOverlap` 不再弹确认框，新建/修改都直接设置 `confirm_overlap`；`notifyOverlap(titles, action)` 按动作显示「新建的日程与…有所重叠。」/「修改后的日程与…有所重叠。」，最多列 3 个标题，超过加「等安排」；本地优先新建检测到冲突时直接入队并提示。
  - `app/static/js/personal_calendar_outbox.js`：`SyncEngine` 新增 `notice` 回调；`create`/`edit` 收到 409 且带 `conflicts`、尚未确认时，自动把同一操作改为 `confirm_overlap=true` 并立即重试，成功后提示；重复 409 仍走原失败处理。
  - 服务端渲染表单回退：`personal_schedule_controller.py` 的创建/编辑处理捕获 `PersonalEventConflictWarning` 后自动以 `confirm_overlap=True` 重试，重定向携带 `overlap`/`overlap_action` 查询参数；`personal_calendar_data.js` 的 `showServerOverlapNotice` 读取并显示一次提示后清理 URL。`personal_event_dialog.js` 的无本地缓存回退也显示同一 Toast，编辑 JSON 响应携带 `overlap`/`overlap_action`/`redirect`，创建按重定向 URL 显示提示。
  - 移除 `personal_overlap_dialog.js`、模板中的 `data-overlap-dialog`/隐藏 `confirm_overlap` 与 `.personal-overlap-dialog` 样式；旧失败 409 项按钮改为「重试」，重试时自动确认重叠。
  - 服务端 `/my-schedule/calendar-sync/{op}` 契约不变：`confirm_overlap=false` 仍返回 409 与 `conflicts`，客户端自动重放 `confirm_overlap=true`。
- 验证：`node --test tests/js/*.test.cjs` **256 passed**；`uv run pytest -q tests/test_personal_schedule_pages.py tests/test_calendar_sync.py tests/test_calendar_workspace.py` **75 passed**；`uv run pytest -q tests` **735 passed / 8 skipped**。根目录 `uv run pytest -q` 仍因既有 `data/test-runtime/**` 快照与 `docs/tasks/2026-12-18-performance/sse_test.py` 收集失败，与本次改动无关。
- 未验证：真实浏览器点击验证 Toast 时序与重定向后的 URL 清理（JS 单测覆盖文案、去重、URL 清理与重定向路径）；真实账号/生产/PostgreSQL/对象存储；未发布、未改版本号。

## 2026-12-28 · 统计看板悬停高亮与数据提示

- 个人设置统计看板新增鼠标悬停交互：指针在 SVG 内移动时高亮当前曲线（加粗 3.5px、保持原色），其余曲线变灰（`#cbd5e1`、透明度 0.55），显示垂直虚线参考线、当前数据点圆点标记与 tooltip（日期 + 4 条序列数值，当前序列行加粗）；离开 SVG 清除全部激活态。7/30/90 天、窄屏响应式、全 0 数据与 SPA 导航后均可用。
- 数据与模板：`account_profile_controller.py` 的 `_build_stats_chart()` 为每个 point 增加 `date`；`account_profile.html` 在图表内嵌入 `<script type="application/json" id="stats-chart-data" data-stats-chart-data>{{ stats_chart|tojson }}</script>`，路径/7 天圆点加 `data-series`，新增 `data-stats-tooltip`（`role="status" aria-live="polite"`）。
- 脚本：新增 `app/static/js/personal_stats_chart.js`，在 `personal_base.html` 的 scripts 块以 `defer` 加载（所有个人页可用，SPA 导航到个人设置后由 `personal:navigated` 重新初始化）。用 `getScreenCTM()` 映射坐标；对每条 `.stats-line` 用 `getTotalLength()`/`getPointAtLength()` 每 4 个 SVG 单位采样，取最近采样点距离 ≤ 24 的曲线；再按鼠标 x 找最近数据点；1 点路径长度为 0 时回退到数据点采样；tooltip 位置跟随鼠标并钳制在 SVG 内，`pointer-events: none`。
- 样式：`style.css` 统计看板段增加 `.stats-chart { position: relative; }`、`.stats-chart-svg.is-hovering .stats-line:not(.is-active)` 灰色规则、`.stats-line.is-active` 加粗、非当前圆点变灰、`.stats-guide`、`.stats-marker`、`.stats-tooltip`，并弱化非当前总计/图例。
- 验证：`node --test tests/js/*.test.cjs` 248 passed（新增 `tests/js/personal_stats_chart.test.cjs`）；`uv run pytest -q tests/test_personal_schedule_pages.py` 60 passed；`uv run pytest -q tests` 733 passed / 8 skipped（160.91s）；Edge headless CDP 本地隔离验收 7 张悬停截图（30 天完成/未完成、7 天、90 天、480×900 窄屏、全 0、SPA 导航后），确认当前曲线高亮、其余灰色、参考线/标记/tooltip 与离开清除；7→90 天切换回归正常。[Web 验收](../app/acceptance/2026-12-24/web-stats-dashboard/README.md)
- 未验证：1 点/2 点数据的真实浏览器悬停（单测覆盖路径构建与单点回退）、触屏、Firefox/Safari、真实浏览器缩放/DPR/字体差异、屏幕阅读器对 `aria-live` 的播报、保存失败 422 重渲染后的浏览器悬停（单测覆盖重渲染内容）；真实账号/生产/PostgreSQL/对象存储。
- 关联提交：`76ed673`。

## 2026-12-28 · 统计看板平滑曲线与置顶

- 现象：统计看板折线为 `M/L` 直线段，转折尖锐；统计看板位于个人设置页最底部，需滚动才能看到。
- 平滑曲线：`account_profile_controller.py` 新增 `_monotone_slopes()`/`_smooth_path()`，用 Fritsch-Carlson 单调三次插值转三次贝塞尔，路径改为 `M x y C c1x c1y c2x c2y x y ...`，不再出现 `L`；曲线经过每个数据点，单调插值不过冲，控制点 y 再钳制到 `[plot_top, plot_bottom]`；1 点输出 `M`、2 点 1 段 `C`、空数据空路径、全 0 贴 0 轴平滑直线；保留 7 天数据点圆点；SVG 标题改为“每日任务统计趋势图”。
- 置顶：`account_profile.html` 导航与内容顺序改为“统计看板 / 基础设置 / 模型配置”，默认 `aria-current="location"` 在“统计看板”；`personal_navigation.js` 的 `updateSettingsNavigation()` 默认高亮 `#stats-dashboard`，仍识别 `#basic-settings`/`#resume-models`/`#stats-dashboard`；`profile_page` 的 `section=models` 仍 302 到 `#resume-models`；`style.css` 为统计看板标题补 `scroll-margin-top`（20/76/126px）。
- 测试：`tests/test_personal_schedule_pages.py` 新增平滑路径（`C` 命令、逐点经过、控制点在绘图区内、C1 切线）、置顶顺序/默认高亮、7/30/90 切换、空数据/全 0、422 重渲染断言；`tests/test_resume_assistant.py` 同步默认高亮断言为 `#stats-dashboard`（仅一行）。
- 验证：`uv run pytest -q tests/test_personal_schedule_pages.py` 59 passed；`uv run pytest -q tests` 732 passed / 8 skipped（211.17s，含并行 Android/Windows 改动）；`node --test tests/js/*.test.cjs` 241 passed；Edge headless CDP 本地隔离验收 5 张截图（7/30/90 天 1440×1080、30 天 480×900、全 0 1440×1080），统计看板在页面顶部（`scrollY=0`、`sectionRect.top=188`）、曲线平滑（仅 `M`/`C`，7/30/90 天各 6/29/89 段）、无横向溢出；`#basic-settings`/`#resume-models` 高亮与 7→90 天切换通过。[Web 验收](../app/acceptance/2026-12-24/web-stats-dashboard/README.md)
- 未验证：真实账号/生产/PostgreSQL/对象存储、Firefox/Safari、触屏/屏幕阅读器、真实浏览器缩放/DPR；空 `days` 状态由单测覆盖，真实服务始终返回区间行；90 天密集数据未做降采样。
- 关联提交：`2ef341b`。

## 2026-12-24 · 修复过期未完成按钮刷新与“显示更多”展开重复任务

- 问题 1：点击“过期未完成”会整页刷新。根因：未完成日程的“延期/废除/过期未完成”表单含 `<input type="hidden" name="action" value="...">`，表单控件名 `action` 覆盖了 `form.action` 属性；`handlesMutation`/`reflectLocalRow`/`queueForm` 读取 `form.action` 得到输入元素而非 URL，提交未被本地优先处理器拦截，走原生 POST 刷新。修复：`personal_calendar_data.js` 新增 `formAction(form)`，优先读 `form.getAttribute('action')`，回退到字符串 `form.action`；`handlesMutation`/`reflectLocalRow`/`queueForm` 统一使用。修复后“过期未完成”与“延期/废除”都走本地缓存 + outbox 异步同步，不再刷新。
- 问题 2：“显示更多”会展开未来重复任务。修复：`personal_calendar_model.js` 的 `sideHTML` 与 `personal_schedule_controller.py` 的 `_dashboard_context` 的 `remaining` 改为：非重复任务按 `end > now`，重复任务仅保留当天 occurrence；`upcoming_all`/“显示更多”不再展开未来重复任务。
- 验证：`node --test tests/js/personal_calendar_data.test.cjs tests/js/personal_calendar_model.test.cjs` 51 通过；`uv run pytest -q tests/test_personal_schedule_pages.py` 53 通过；无头 Edge 本地隔离验收（合成数据）：点击“过期未完成”无整页刷新（window marker 保留）、行立即移除、`calendar-sync` 发送 `action=expired` 并返回 200、服务端 `expired_unfinished_at` 写入、outbox 清空；`show_all=1` 仅显示当天“每日站会”与“明天会议”，不再展开未来重复 occurrence。截图见 [Web 验收](../app/acceptance/2026-12-24/web-overdue-button/README.md)。
- 未验证：真实账号/生产/PostgreSQL/对象存储；Firefox/Safari；真实浏览器缩放/DPR/字体差异；触屏/屏幕阅读器。
- 关联提交：`3c64e5a`。

## 2026-12-24 · 修复备注编辑器图片上方打字抖动

- GitHub #21：备注编辑器在上方插入图片后，在下方段落打字时输入框整体抖动。根因：`NoteImage` 上传状态 `figcaption`（27px）与流式重试按钮（40px）参与 figure 高度；图片预览没有预留尺寸，`src` 替换时盒子不受约束；备注容器 `overflow-anchor: none`，高度变化直接推动下方段落。
- 修复：`personal_note_images.js` 新增 `imageSize`/`reserveImageSize`/`measureImage`/`prepareImageSize`，粘贴后先以 `data-note-pending` 占位，解码得到 `naturalWidth/naturalHeight` 后写入 `width`/`height` 属性，并在设置预览 `src` 前用 `fitImage()` 写入与自然 CSS 一致的像素宽高（不放大、不拉伸）；上传前用压缩后的尺寸再次预留，替换 `src` 不再塌陷；`ResizeObserver` 监听 figure 及其块容器，`destroy()` 断开；`figure` 改为 `width: fit-content; max-width: 100%`。状态/重试改为覆盖层：figure `position: relative`，状态层 `position: absolute; left/right/bottom: 0`、半透明白底、`pointer-events: none`（点击穿透仍可放大）；重试按钮绝对定位居中、去掉 `margin-top: 6px`；失败时状态条上移 `bottom: 46px`。上传/重试/压缩/透明 PNG/GIF/8MB 限制/粘贴/保存校验/图片 URL 契约未改。
- 验证：`node --test tests/js/personal_note_images.test.cjs` 23 通过（新增 8 项）；`node --test tests/js/*.test.cjs` 239 通过；`uv run pytest -q tests/test_personal_schedule_pages.py` 52 通过；`uv run pytest -q tests` 715 通过、8 跳过。无头 Edge 本地隔离复现：修复前上传成功 figure 高 390.2→363.2（-27px）、下方段落 top 713.5→686.5；修复后 67 个采样 figure 高恒为 363.2、段落 top 恒为 686.5、scrollTop 0；失败/重试 104 个采样恒定；竖图 800×1200 figure 448px、小图 300×200 figure 200px；对话框 1440→1000 图片按比例缩放。截图与测量见 [Web 验收](../app/acceptance/2026-12-24/web-note-image-jitter/README.md)。
- 未验证：真实账号/生产/PostgreSQL/对象存储、Firefox/Safari、真实浏览器缩放/DPR/系统字体、触屏/屏幕阅读器；浏览器端到端未验证 >512KB 且 >2560px 大图压缩路径（Node 测试覆盖）；未验证带 EXIF 旋转的真实照片；已保存备注中图片从 note 加载时仍按加载后自然尺寸出现（无已知尺寸）。
- 关联提交：`ff23859`。

## 2026-12-24 · 修复开始时间重置结束时间与“过期未完成”按钮

- GitHub #20：`personal_time_picker.js` 的 `commitSelection` 在开始时间变化时不再无条件把结束时间设为开始后 1 小时。原结束时间仍晚于新开始时间时保留；结束时间为空、无效或早于/等于开始时间时才调整为开始后 1 小时；重复任务要求结束与开始同日，否则仍按开始后 1 小时修复。只选日期、重复模式切换、`reviewed_start`/`reviewed_end` 行为不变。
- GitHub #19：`PersonalEvent` 新增可选 `expired_unfinished_at`；`PersonalScheduleService.resolve_overdue` 新增 `action="expired"`，仅对已到期且未完成/未废除/未删除的非重复日程生效，写入 `expired_unfinished_at`、清空提醒、更新 `updated_at`，重复调用幂等；已过期未完成日程不能再延期/废除。`overdue`/`remaining`/`upcoming_today`/`next_deadline` 与活动日历默认隐藏该状态，`show_completed`/“全部日程”仍显示并标注“过期未完成”；冲突检测忽略该状态。
- Web：`personal_dashboard.html` 与 `personal_calendar_model.js` 的“未完成日程”区新增“过期未完成”按钮（POST `/my-schedule/events/{id}/overdue`，`action=expired`）；`personal_calendar_data.js` 的本地 outbox/乐观更新与回执处理该 action，提交后立即从“未完成日程”移除；`personal_calendar_outbox.js` 的 `rebase` 写入 `expired_unfinished_at` 并清空提醒；`personal_calendar_filter.js` 将 `is-expired` 与已完成/已废除一样在“全部日程”切换中隐藏；`style.css` 增加 `.personal-calendar.hide-completed .is-expired` 隐藏规则与过期未完成配色；详情页标注“过期未完成”。
- 验证：`node --test tests/js/*.test.cjs` 239 通过（含另一条线新增的备注图片用例）；`uv run pytest -q tests/test_personal_schedule_pages.py tests/test_personal_schedule_service.py tests/test_calendar_sync.py` 71 通过；`uv run pytest -q tests` 715 通过、8 跳过。未修改 `app/static/css/personal_calendar_workspace.css`（另一条线在改备注图片 CSS）。关联提交：`ff23859`。

## 2026-12-18 · Web 首屏 logo 优化

- 解决的问题：`app/static/img/logo2.png` 为 1254×1254、958,977 字节，页面仅以 38×38/42×42 显示，却占 `/my-schedule` 首屏静态资源 1,566,131 字节的 61.2%，拖慢慢网下的 `load`/`lcp`。
- 方法：将 `logo2.png` 替换为 128×128 优化 PNG（17,053 字节，保留 3x DPI 所需分辨率）；`base.html`、`personal_base.html`、`portal.html`、`client_download.html`、`_auth_login_panel.html` 的品牌 logo 增加 `decoding="async"`，避免图片解码阻塞主线程。未采用“空白占位 + 异步加载”方案：图片已降至 17KB，直接加载更简单且避免首屏 logo 闪烁；如后续仍需非阻塞加载，可再评估。
- 验证：`tests/test_guest_browsing.py`、`tests/test_page_and_api.py` 21 项通过；首屏静态资源估算从 1,566,131 字节降至约 624,207 字节（减少约 0.94MB）。浏览器 `load`/`lcp` 与生产复测待观察。
- 关联提交：`4983ca1`。

## 2026-12-18 · 性能监控锚点补齐与 2026-12-18 性能巡检

- 监控锚点：`app/core/performance.py` 新增 `bagu`、`bagu_detail`、`bagu_annotation`、`bagu_review`、`bagu_favorite`、`mobile_version`、`todo_sync`、`download`、`android_download`、`windows_toast` 节点与 `show` 指标；`node_for_path` 补齐 `/api/mobile/v1/sync/version`、`/api/mobile/v1/bagu/*`、`/api/mobile/v1/todo-sync/*`、`/my-schedule/bagu/*`、`/my-schedule/resume/assistant/mock/*`、`/my-schedule/resume/review`、`/download`、`/download/android` 映射。`windows_toast`/`show` 纳入 `NATIVE_ONLY_NODES`/`WINDOWS_CLIENT_METRICS`，修复 Windows Toast 遥测被 422 拒绝的问题。
- Web 采集器：`app/static/js/performance_collector.js` 的 `nodes` 集合与 `nodeFor` 同步补齐上述 Web/移动节点，保持 `NODE_LABELS - NATIVE_ONLY_NODES` 一致。
- 性能巡检：只读复算 `data/performance.sqlite3` 最近 7 天 22,094 条与修复后窗口 15,563 条，确认 12-15 服务端长尾修复生效（服务端 >10s=0、`db_release` 可见、`mobile_stream` 单列）；当前 24h P95 最高集中在客户端启动/首屏/同步。本地隔离压测（本地 PG + 合成数据）Web P95 340.5ms、移动 API P95 204.2ms、0 错误。完整报告见 [performance-review-2026-12-18.md](../governance/performance-review-2026-12-18.md)。
- 验证：`uv run pytest -q tests` 681 passed / 8 skipped；`node --test tests/js/*.test.cjs` 169 passed；Windows Release 构建 + NativeChecks 511 项通过；Android `assembleDebug` + `lintDebug` 通过。`uv run pytest -q` 从根目录会误收集 `data/test-runtime/` 下的历史副本与 `docs/` 脚本，本次以 `tests` 目录为准。
- 关联提交：`2bb5044`（节点映射与测试）；报告与日志随后提交。未推送 `main`。

## 2026-12-15 · 性能长尾观测与数据库故障快速失败

- GitHub #10：只读复算最近 7 天 22,472 条性能样本并与服务端日志、逐条 trace 对齐，确认 Windows `mobile` 的 19–35 秒主要是 SSE/版本通知接口而非快照；Android 日历 37–45 秒与 Windows 503 集中在应用→数据库网络瞬断和 12-11 重启窗口。19–45 秒由三层叠加：借出连接时 `check_connection` 的无界往返、GET 共享连接只读 `COMMIT` 未计入阶段，以及重启时 admin/bootstrap/auth schema 锁竞争。完整证据与复算口径见 [性能排查记录](../governance/performance-review-2026-12-15.md)。
- 指标：`/api/mobile/v1/sync/events` 单列为 `mobile_stream`，仍按 `request` 计入错误、趋势与 slow；`mobile` 分组不再混入 SSE，但建流错误和慢样本不会被隐藏。经独立复现，BaseHTTPMiddleware 的 `call_next()` 只等到建流/响应头，因此该样本表示建流前等待，不是连接寿命。Windows `telemetry_overflow`/`telemetry_send` 纳入客户端指标，避免被遥测接口 422 丢弃。
- 快速失败与恢复：新增独立数据库健康探测（约每秒一次，`connect_timeout=2s`、`statement_timeout=2s`，连续 3 秒无成功即不可用），不可用时请求直接 503，恢复时关闭旧池并重建；启动阶段最多等待 2.5 秒初探。GET/HEAD 共享连接改用 autocommit 池，只读释放不再 `COMMIT`；`db_release` 计入阶段并调整中间件顺序覆盖连接归还。数据库存在性检查等待锁 0.5 秒、admin 查询 `statement_timeout=10s`；认证 schema 初始化锁 1 秒；普通池连接 `statement_timeout=8s`、`lock_timeout=2s`、`idle_in_transaction_session_timeout=15s`。认证 schema 纳入后台预热；Uvicorn 正常/Windows 开发重载停机上限 15 秒。
- 验证：`tests/test_database_health.py`、`tests/test_postgres_pool.py`、`tests/test_postgres_database.py`、`tests/test_performance.py`、`tests/test_server_entrypoint.py` 覆盖探测、快速失败、autocommit、指标分离和停机配置；集成结果全量 Python 657 通过、8 跳过，Node 168 通过，Windows Release 构建与 NativeChecks 391 项通过。生产性能库尚未体现补丁（`mobile_stream=0`），线上趋势待下一个复测窗口确认；外部数据库网络抖动仍是残余风险。未执行 Windows/Android 安装包发布。
- 关联提交：`84ba982`、`324480d`、`9351fb2`、`4274e97`（最终 main SHA 以交付记录为准）。

## 2026-12-15 · 修正简历模型密钥说明与默认模型提示

- GitHub #11：个人设置「模型配置」与简历助手「添加 API 模型」弹窗不再声称 API Key“只在本机加密保存”。现在明确说明 API Key 会提交给应用服务器；点击获取列表时由服务器转发到所填 API URL；保存后按账号在服务端加密持久化，页面不会回显。说明位于 API Key 输入框和「获取可用模型」按钮之前，并以 `aria-describedby` 关联输入框。
- 模型加载状态改为依据接口返回的真实 `default` 项：有 default 时显示「当前默认模型：名称（模型 ID）」；无 default 且无自定义模型时显示「未配置默认模型，请添加模型。」；仅有自定义模型时显示「未配置默认模型；当前仅有已添加的自定义模型。」。移除自定义模型后同步刷新状态，不再声称使用 `.env` 中的默认模型。
- 验证：`node --test tests/js/*.test.cjs` 168 通过；`pytest -q tests/test_resume_assistant.py tests/test_resume_assistant_ui.py` 20 通过；`pytest -q tests` 643 通过、8 跳过。Mock 提供商与合成密钥覆盖获取、保存、删除、列表不回显密钥，数据库无明文且可按账号解密；页面断言披露文案及其在输入框/获取按钮之前的位置，并覆盖无 default、仅自定义、有 default 三种状态。
- 本机未安装 Playwright，改用 Edge 158 headless CDP 对隔离 `public_personal` 服务（合成账号、临时 SQLite、静态/合成提供商）做浏览器验收：三种默认状态文案、设置页与简历助手弹窗的披露文案及其在输入框/获取按钮之前的可见顺序、合成值保存 201 后页面与响应均不含密钥、移除后恢复无默认提示，全部符合预期。未使用真实密钥或真实远程模型提供商。
- 已知边界：简历助手模板中的模型选择区与添加按钮目前仅由 `optimize` 分支显示，两个顶层模式按钮为「模拟面试」「简历分析」；本次未调整该入口逻辑，仅在页面与弹窗层面验证披露文案。浏览器验收无持久化部署，后续发布验收需在正式环境复核。

## 2026-12-15 · 工作时间外选择时间自动取消仅上班时段显示

- 新增/编辑日程表单主动修改开始或结束时间后，按账号工作时段（页面 meta）检查：任一时间点早于上班或晚于下班时，自动取消勾选 `workday_only`；包含跨午夜（如 23:00→次日 00:30）以及起止任一端的越界。边界 08:00/18:00 视为工作时段内，无法识别的时间跳过。
- 邀请解析原地回填、快捷时间设置和时间选择器都通过既有 `input`/`change` 事件触发同一检查；打开已保存日程或草稿时不改变原勾选状态，时间回到工作时段后也不会自动重新勾选（用户可手动恢复）。原有“仅上班时间显示”的裁剪语义和用户手动重新勾选的权利不变，服务端不做强制覆盖。
- 验证：`node --test tests/js/*.test.cjs` 164 通过；`uv run pytest -q tests/test_personal_schedule_pages.py tests/test_workday_display.py` 32 通过。本地隔离 Chromium 使用合成数据验证：默认勾选；17:58–18:58、18:01、跨午夜 23:00→00:30 自动取消；17:58–18:00 边界保留；多日 10:00→次日 10:00 保留；邀请解析 17:58–20:58 自动取消；打开已勾选的 17:58–20:58 日程不自动取消，改到 18:00 保留、再改 20:58 取消。

## 2026-12-15 · 邀请解析原地预览并保留已填内容

- 新增日程的「解析并预览」改为同源 fetch 调用 `/my-schedule/parse`：失败在面板内显示原因，原页面不跳转并保留主题、备注、时间、提醒、优先级、重复、参考资料等全部已填字段；成功原地回填主题、类型、起止时间、时区、会议平台/链接和岗位，保留其他已填内容，并更新日历时间控件与 `source=invitation`。
- 解析接口按 `Accept: application/json` 返回事件或 422 错误；原服务端 HTML 预览/失败页继续作为无脚本回退，失败页现在保留整张表单的值。待安排页解析沿用预览语义，不把点子绑定为已安排。
- 验证：`uv run pytest -q tests` 640 通过、8 跳过；`node --test tests/js/*.test.cjs` 157 通过。本地隔离 Chromium 使用合成邀请验证：无效文本不跳转并保留已填标题/备注/原文，有效邀请原地回填并更新时间控件，保存后日程含平台和会议链接。仓库根直接 `uv run pytest -q` 仍会收集 `data/test-runtime` 历史副本，按既有方式运行 `tests` 目录。未修改原生端。
- 提交 `c989af6` 已推送 `main`。本机 8291 生产进程随改动自动重载完成；公网静态脚本已含新逻辑，`/my-schedule` 返回 200。本次未使用生产账号做登录后写入验收，日程保存链路以隔离本地服务和自动化用例验证。

## 2026-12-15 · Windows 上 Web 退出后热重载进程仍占用端口

- 现场 Uvicorn 0.34.3 的工作进程已经退出，运行八天的 StatReload 父进程没有子进程，仍监听 8291。确认进程身份后停止残留父进程。相同环境下单轮全仓扫描 3,519 个 Python 文件耗时 21.41 秒，限定 app 后 210 个文件耗时 0.22 秒。独立控制台复现了源码变化后卡住、Ctrl+C 后又拉起工作进程的现象。
- 两个项目启动入口默认单进程。显式 --reload 只监视 app 目录。Windows 开发模式由工作进程独占监听端口，父进程关闭专用管道通知工作进程正常退出，等待结束后才因源码变化重新启动。工作进程自行退出时不再重启。日志在资源清理完毕、日志队列排空前记录 PID。
- Windows 独立控制台，内存存储，临时端口。访问 robots.txt 后发 Ctrl+C，常驻和开发模式均退出，原端口立即可绑定。隔离副本连续修改两次 Python 文件，三个工作进程依次完成关闭，最后一次 Ctrl+C 到重新绑定约 2.03 秒。另测端口占用，工作进程只启动一次，父进程随之退出并返回失败。未做多日持续运行测试。
- 全仓默认发现混入 data/test-runtime 的第三方依赖和历史测试副本。明确指定仓库 tests 目录后，python -m pytest tests -q 共 638 通过、8 跳过、2 项弃用警告。

## 2026-12-15 · 恢复新增日程的会议邀请预览

- 本地新增模板保留普通会议和面试的邀请入口，复用模板编辑已有日程时移除入口。解析按钮按自身提交地址发送，跳过保存前时间校验和本地写入队列。
- 解析前处理粘贴文本中的 Markdown 换行与协议转义，保留邀请原文。解析失败时保留输入面板供重试。
- 合成企业微信邀请经 Chromium 从日历进入及直接打开新增页均回填主题、起止时间和链接，预览未创建日程。页面及解析测试 44 项、浏览器脚本测试 152 项通过。

## 2026-12-12 · 原生八股复习状态及到期列表

- 原生列表按需返回当前账号每张卡的复习次数、下次复习时间、间隔和难度系数。未启用时保留原响应并跳过复习记录读取，四档评分的计算规则沿用原实现。
- 到期模式只显示已评分且到期时间达到当前时刻的卡片，与搜索、技术分类及收藏一并在分页前筛选，继续使用原有种子顺序。
- 八股 API 及广场定向测试通过 14 项，跳过 1 项要求独立 PostgreSQL 的用例。覆盖鉴权、账号隔离、到期边界和分页、评分后状态以及旧端兼容。

## 2026-12-11 · 移动端八股分页及收藏同步

- 移动端列表可按会话种子稳定洗牌，含筛选、准确偏移和是否有下一页。未提供种子时保留旧排列方式。
- 收藏同步最多接受 50 张互异卡片，报告缺失项目。有效收藏在同一事务按目标状态写入，保留 Web 笔记，重试无须重复修改。
- 携带种子的移动端先按有效标签筛选再分页，现有标签查询和题库记录保持原值。PostgreSQL 只载入候选分类字段与题干，最多缓存 60 秒，当前进程保存卡片或审阅时立即失效。
- 移动八股和 Web 八股定向用例包含独立 PostgreSQL 验证洗牌次序、标签投影、事务回滚和收藏重放。

## 2026-12-10 · 日程重叠提示与备注图片光标

- 浏览器预检和服务端保存按提交的起止时间检查活跃日程，排除已完成及已废除事项。按重复任务的自身时区检查发生日期和单次完成状态，同系列其他未完成日期仍提示重叠。
- 粘贴图片后将光标放到图片后的段落，仅调整备注区的滚动位置。预览与上传后的图片陆续加载时保持当前光标可见。用户移动焦点、主动滚动或继续输入后停止跟随。
- `node --test tests/js/*.test.cjs` 通过 141 项。`uv run pytest -q` 通过 591 项、跳过 6 项。Chromium 用合成账号和图片验证尾部续写、文本中间、复用下一段、跨段选区、图片逆序加载、焦点移开和窄屏滚动。确认粘贴时页面滚动位置保持原值。

## 2026-12-10 · Web 实时日程同步

- 已登录用户打开日程表或新点子页时，通过同源 SSE 接收账号变更版本。短时间内的更新合并处理，日程与新点子沿用已有读取接口补拉，保留 IndexedDB 中的待同步操作和失败草稿。日程详情或编辑弹窗关闭后应用新的日程表视图。
- 页面切到后台、离开同步页面、离线或退出会话时释放连接。重新可见或联网时接收服务端最新版本，已应用的版本无需再次拉取。连接不可用时保留原有进入页面、恢复连接和手动同步流程。
- 验证命令为 `node --test tests/js/*.test.cjs`（139 项通过）和 `uv run pytest -q`（588 项通过、5 项跳过）。新增回归覆盖快速连续变更、读失败重试、重连、会话关闭和本地草稿的投影。

## 2026-12-09 · 备注图片显示与恢复

- 已确认一条现有日程引用的 PNG 完全透明且保留颜色数据。使用保留颜色的可见 PNG 替换该处引用，回读存储和日程验证，原对象留存。
- Web 上传时恢复同类剪贴板 PNG，保留有有效透明度的图。图片加载失败时显示可重试状态。
- 使用合成图验证上传、日程详情、模拟加载失败后的重试和放大预览。

## 2026-12-09 · 模拟面试历史与出题依据

- 模拟面试记录公司画像、公开面经的加载状态和实际每题来源。画像读取失败时尝试公开面经匹配，日志仅记录匿名会话标识、状态、样本量、题类和来源。
- 历史页展示已保存的题目、回答和未作答题，早期会话缺少来源字段时按未知展示。突出我的面试工具栏切换，简历日常按版本自动检查，加载失败时可重试。
- 全库结构检查 1,628 张八股卡片，人工逐张审阅 63 张。6 条原答缺失要点的草稿卡已补答并记录审阅，另 1 条已有人工确认保留提案。正式证据状态由原审核流程管理。
- 模拟面试、简历页接口用例及 Chromium 合成数据验收通过。三端同步设计见 [日程变更通知](../governance/sync-notifications.md)。

## 2026-12-09 · 主线整合前 Web 验收

- 修复八股解析拆分长段后突破八个要点上限及错记必答要点的问题，补充定向回归。
- 八股解析测试使用合成输入。PostgreSQL 集成测试显式使用独立测试库配置，避免自动从部署配置取库。
- Web JavaScript 132 项通过，相关 Python 用例 37 项通过，5 项因未配置独立测试库跳过。运行结果并入主线整合记录。

## 2026-12-09

### Web 文档、状态页与三端日志规则

- 关联提交：本次文档提交；Web 代码基线 `b36b1ac`
- 解决的问题：
  - `docs/current-status.md` 停在 2026-12-04，未反映八股广场、模拟面试、真实模型验收等近期 Web 能力；
  - 根 README 和 `app/README.md` 仍使用旧的「练一练 / 简历优化」入口描述；
  - 用户要求三端各维护一份可提交的开发日志。
- 方法：
  - 在三端共用约定中固定 `logs/web.md`、`logs/windows.md`、`logs/android.md`，日志随代码提交；
  - 新建 `logs/web.md`，按提交记录功能点、方法和验证；
  - 更新根 README 的「面试、面经与简历」「开发进展」；
  - 更新 `app/README.md` 的面试训练、简历分析、八股广场和模型说明；
  - 更新 `docs/current-status.md` 为 2026-12-09 状态，作为本地详细文档；
  - 不在本日志记录 Windows/Android 的功能细节。
- 验证：
  - 文档中的入口名称与模板实际按钮一致（模拟面试、简历分析）；
  - 八股广场计数按当前数据库状态写为 1628 总卡 / 1625 可见；
  - `uv run pytest tests -q`：586 passed, 1 skipped；
  - `node --test tests/js/*.test.cjs`：132 passed。

## 2026-12-08

### 真实模型追问验收与 C2 通用改写回退修复

- 关联提交：`d3a1801`
- 解决的问题：
  - 真实 Provider 下，下一题偶尔丢失上一轮回答的具体对象/数字；
  - C2 的通用 `REWRITE/FALLBACK`（`index·核心原理`、`请说明这项技术`、`请介绍一个实际项目`）覆盖了 C1 已经生成的具体问题；
  - 需要真实模型数据，而不是只看 Prompt 单测。
- 方法：
  - 新增 `scripts/mock_interview_real_eval.py`，用 3 份合成简历跑 project / mixed / unknown-tech 三个场景；
  - 每场景 10 轮，记录问题、回答、分析缺失点、跟进机会、延迟、报告；
  - D 服务在 C2 状态为 `FALLBACK` 或文本为通用模板时保留 C1 原问题；
  - 新增 `_is_generic_rewrite` 回归测试；
  - 真实模型脚本要求显式 `--allow-paid`，避免误触发费用。
- 验证：
  - 第一轮 3 场景 30 轮：mixed 出现 1 次重复，project/mixed/unknown 出现通用题；
  - 修复后重跑：3 场景均 FINISHED，重复问题 0，严重跑偏 0；
  - 完整轮次均值约：project 19.39s、mixed 15.32s、unknown 15.18s；
  - 人工 Rubric：28 条 2 分、2 条 1 分、0 条 0 分，平均 1.93；
  - 结果：`data/real-model-eval-final.json`（本地忽略），报告见 `docs/真实模型追问验收-2026-12-08.md`；
  - 未测首字延迟/token，已在报告中明确。

### 八股广场懒加载、自动筛选与全部时间选择器

- 关联提交：`10adaae`、`c2a360e`
- 解决的问题：
  - 「加载更多」需要点击且刷新页面；
  - 筛选需要手动点“筛选”；
  - 首屏一次加载太多答案导致卡顿；
  - 时间选择器小时/分钟列表太短，选择较晚时间需要内部滚动。
- 方法：
  - 首屏加载 24 张、只展示 12 张；滚动到约 80% 自动披露下一批 12 张，并后台请求下一页 24 张；
  - 新批次通过 `batch=1` 返回 HTML 片段追加，不刷新整页；
  - 筛选框 `change` 立即提交；关键词 350ms 防抖，兼容中文输入法 composition；新增“清空筛选”；
  - 时间选择器小时 4 列、分钟 6 列，取消内部 `max-height`，放大弹窗；
  - 时间网格增加 `data-kind`、`is-clock` class，便于按小时/分钟分别排版。
- 验证：
  - `tests/test_bagu_plaza.py`：batch、懒加载 data 属性、自动筛选、REJECTED 隐藏；
  - `tests/test_personal_time_picker_ui.py`：小时/分钟网格、无内部滚动、移动端 6 列；
  - 全量测试 586 passed, 1 skipped；JS 132 passed。

## 2026-12-08

### 八股广场学习模式、SQL 分页、重复卡清理

- 关联提交：`402cfa0`、`60ba43a`、`bb89214`
- 解决的问题：
  - 详情答案默认直接展示，用户会先看到答案；
  - 需要背题模式（显示答案摘要）和过关模式（隐藏摘要）；
  - 旧广场每次请求读取 1628 张完整 JSONB，再在 Python 过滤排序，页面明显卡顿；
  - 3 张重复旧卡待人工确认；
  - `depth=` 空值导致筛选 422。
- 方法：
  - 详情答案默认 CSS 模糊，提供“显示答案/隐藏答案”；
  - 列表增加 `过关模式 / 背题模式`，状态存 localStorage；
  - `BaguCardMapper` 增加 SQL `search_page` 和 `facets`，一次查询计数+分页，facets 缓存 60 秒；
  - 默认每页 24（后续改为首屏展示 12 + 懒加载），排除 `REJECTED`；
  - 3 组重复卡保留旧卡 ID，合并新答案/来源，新卡标 `REJECTED`；
  - `scripts/merge_bagu_duplicates.py` 可重跑，写入审核记录和备份；
  - 控制器 `depth` 按字符串接收后安全转 int，空值不报错。
- 验证：
  - 当前数据库：1628 总卡，1280 VERIFIED，345 DRAFT，3 REJECTED；广场默认可见 1625；
  - `tests/test_bagu_plaza.py` 覆盖筛选、batch、模式、模糊答案、REJECTED 隐藏；
  - 全量测试与 JS 测试通过。

## 2026-12-08

### 模拟面试历史、结束页和参考面经

- 关联提交：`7560bfb`
- 解决的问题：
  - 模拟面试没有历史入口，结束后无法回看；
  - 没有可验证技术样本时仍展示技术正确率/薄弱点/练习建议，像“空报告”；
  - 简历分析历史入口在无记录时不可见；
  - 简历 Skill 默认未勾选；
  - 模拟面试对 B1/B2 面经画像利用不足。
- 方法：
  - Session Mapper 增加 `list_for_owner`；
  - 新增 `GET /my-schedule/resume/assistant/mock/sessions`，只返回摘要；
  - 前端增加“历史模拟面试”，可恢复进行中/已结束 Session；
  - 报告在没有 `valid_correctness_denominator` 时只显示“面试结束 + 鼓励”，不生成空指标；
  - 分析历史入口固定显示，无记录时提示；
  - `use_skill` 默认勾选；
  - 模拟面试新增“参考公司面经方向”，使用 B2 representative questions 作为主题方向，不照抄面经；
  - Provider 出题 Prompt 加入近期问答、简历边界、具体缺失点/追问机会。
- 验证：
  - `tests/test_mock_interview_api.py`：历史接口不泄露参考答案；
  - `tests/test_mock_interview_integration.py`：参考面经主题进入 context，不直接进入当前问题；
  - `tests/test_resume_assistant_ui.py`、`tests/test_resume_review.py`：入口、历史、Skill 默认值；
  - 全量测试通过。

## 2026-12-08

### 小林coding 八股 PDF 导入与答案来源

- 关联提交：`728901d`
- 解决的问题：
  - 用户要求把高质量小林coding Q&A 合辑并入现有八股卡片；
  - 已有卡片需要检查可合并/可补全项；
  - 不能把用户口述的“答案正确”直接当成无来源的 VERIFIED。
- 方法：
  - `bagu_pdf_importer.py` 按字体/章节/TOC 解析问答；
  - `merge_lin_coding_bagu.py` 去重、补缺、合并旧卡、附 textbook 证据并标记 VERIFIED；
  - 长答案点按 1800 字切块；
  - 旧 VERIFIED 不被更长 DRAFT 覆盖；
  - 修复 BaguReviewRecord review_id 同秒冲突；
  - 3 张相近旧卡进入人工确认，后续已合并。
- 验证：
  - 解析 11 个合辑、1514 条问答，过滤 517 条相似，补入 218 张；
  - 最终 1628 张：1280 VERIFIED、345 DRAFT、3 REJECTED；
  - 广场真实页面显示 1625 张可见卡；
  - `tests/test_bagu_lin_coding.py`、`tests/test_bagu_pdf_importer.py` 通过；
  - 原始 PDF 未修改、未提交。

## 2026-12-08

### 简历助手入口收敛与示范改进

- 关联提交：`81581a2`、`e3b4b42`
- 解决的问题：
  - 简历助手入口过多，旧“练一练/简历优化”与模拟面试边界不清；
  - 简历分析对空泛项目缺少可参考的示范，但不应把示范写成用户事实；
  - 历史入口和 Skill 选项不够明显。
- 方法：
  - 只保留「模拟面试」「简历分析」两个入口；
  - 旧练习/优化 pane 保留兼容但不作为主入口；
  - `sample_improvement` 仅在项目/证据类建议中生成，UI 加 `[示范改进（仅作参考）]`；
  - 示范使用通用公司/业务/数据，不冒用真实公司，不编造未提供的技术；
  - 分析后端仍走 `/my-schedule/resume/review`，模拟面试走 `mode=mock_interview`，不把两套服务耦合。
- 验证：
  - `tests/test_resume_assistant_ui.py`：仅两个入口；
  - `tests/test_resume_review.py`：分析 pane 和 Skill；
  - 全量测试通过。

## 2026-12-09

### 日程 NLP：本周内每日任务展开为多日事件

- 关联提交：`b36b1ac`
- 解决的问题：
  - 用户说“这周每天……”时，NLP 只生成单日或错误跨天结果。
- 方法：
  - 在 `schedule_nlp/temporal.py` 识别本周范围并按天展开；
  - 保留多日事件的起止边界与时区；
  - 解析器只改时间范围，不改事项标题/优先级。
- 验证：
  - `tests/test_schedule_nlp.py` 新增本周每日任务展开用例；
  - 全量测试通过。

## 2026-12-09 · Web 分支整理

- 关联提交：`feat/Web` @ `7984106`
- 解决的问题：
  - 远端长期使用开发分支名 `feat/interviewer-c2`，与「main / feat(Android) / feat(Web) / feat(Windows)」的分支约定不一致；
  - Web 开发提交分散在功能分支上，远端难以区分当前平台分支。
- 方法：
  - 将当前集成提交推送到 `feat/Web`；
  - 删除远端 `feat/interviewer-c2`，保留其本地别名；
  - 当前 Web 分支跟踪 `origin/feat/Web`；
  - 未改动 Android / Windows 分支；远端 `codex/android-native-pages` 由 Android 维护者合并到 `feat/Android` 后删除。
- 验证：
  - `git ls-remote --heads origin` 当前为 `main`、`feat/Web`、`codex/android-native-pages`；
  - `feat/Web` 与本地 HEAD 一致，工作区无 Web 未提交改动；
  - 其他端仍有未提交/未合并分支，待各端维护者处理。
## 2026-12-12 · GitHub #9 日历持久队列与跨端编辑

基线 059ceaf。过期暂停同步，主动退出先查日程和待安排持久队列，退出通知按账号处理。失败组按序还原草稿，保留首笔编辑基线。编辑器支持六档提醒，按单次日程时间窗判断重复冲突。新编辑发送 base_event，412 时重新获取日历并核对冲突字段，旧队列按旧协议发送。

运行 node --test tests/js/*.test.cjs，146 项通过。使用合成日程验证 Jinja 编辑基线 JSON 转义与字段范围。服务端及客户端联合验收由集成阶段记录。

## 2026-12-12 · GitHub #9 离线与跨端日程修复

重复实例统计按整周和尾数计算，只遍历完成记录和当前连续段。月视图投影提前排除不可见且不影响侧栏的历史。合成样本 42 个实例，30 天与 1825 天两组预热后 7 次中位数均约 0.35 ms。月视图 100 与 10000 条不可见历史生成相同 HTML。

## 2026-12-14 · 图文备注完成

- 基线 ae7df1a。接下来的安排和未完成日程保留一键完成，新增备注完成弹窗。沿用图文编辑器与上传校验，注释随完成操作进入队列，详情按需显示，重复实例独立存取，恢复只清除对应注释。
- node --test tests/js/*.test.cjs 共 149 项通过。无头 Chrome 合成页面运行真实 Editor.js、队列和详情模块，模拟图片上传与读取，验证粘贴后保存仍在日程页、原始备注保留、详情出现一张图片。真实服务端契约由集成阶段验证。

## 2026-12-14 · 日视图定位和重叠提示

- 基线 dda838e。日程网格重绘后重新定位当前时间，个人日视图停止操作 60 秒后回到时间线。弹窗、编辑与拖动时暂停，其他日期不跳转。
- 新建重叠日程确认一次，编辑通过本地队列保存后短暂显示重叠标题，保留版本冲突和重试流程。
- Node 151 项通过。无头 Chrome 合成页面运行 app.js 和重叠处理函数，以虚拟时间验证网格替换、空闲回滚、新建确认和编辑提示。未连接真实账号。

## 2026-12-21 · 日程期限强调色与开始时默认提醒

- 基线 84284fa。以完整任务的结束时刻计算期限背景色，72/24/6/1 小时四档对应 #FFF7E7、#FFF0D5、#FCE4DC、#FBE1E5，到期后维持最后一档。完成、废除、重复实例保持原有外观，延期/恢复重新投影。保留优先级、排列及边框。覆盖 SSR、浏览器投影日/周/月、跨日条和侧栏，前台恢复与页面更新时刷新，常驻前台每小时只更新发生变化的色档属性。
- 新建表单和离线模板默认勾选开始时，服务端创建省略提醒字段亦默认 [0]。显式清空与其它提醒档位保留，编辑省略提醒字段保留当前值，旧同步回执的请求摘要不变。文字解析草稿缺省 [0]，显式不提醒返回 []，已明确提出提前提醒不追加 0。
- 全量 Node 170 项通过。Python 全量 681 通过、8 跳过（新增三个聚焦用例追加前开始执行），随后 4 项最终聚焦用例通过。pytest 退出时有临时目录清理权限警告，退出码 0。使用本机隔离内存服务与无头 Chrome 合成日程实测四档背景色、常规回落及默认勾选开始时均通过。无实际账号与公网发布。

## 2026-12-21 · 日历紧迫度图例

- 日、周、月共用工具栏常驻五档期限色标，离线模板复用同一片段。色标沿用原有颜色变量。4 项日历相关 pytest 通过。

## 2026-12-21 · 优先级与期限配色统一，重复任务右侧独立排列

- 非临期底色统一 #F1F4F8，四档期限色不变，优先级仅由低彩度 OKLCH 细边线和原数字表达。移除旧重复绿色覆盖，保留完成和废除配色。图例同步。
- 日视图 SSR/本地列计算和浏览器尺寸排布均划分常规/重复组，重复从右向左，窄窗口维持最小内容宽度；拖动只比较同组任务。日期板保留日期语义。
- Node 定向 17 项通过，日程页 pytest 31 项通过，合成 Chrome fixture 实测精确背景 RGB 和重复任务贴右。

## 2026-12-21 · 期限自动优先级 21–30 与常态底色 #EAF2FF

- 契约：手动优先级 1–20 继续持久化/同步；期限自动优先级 21–30 仅用于显示排序，不写入 API/数据库。剩余时间上界 72/48/36/24/18/12/6/3/2/1h 分别映射 21–30，逾期 30；超过 72h、重复、已完成、已废除沿用手动优先级。
- 服务端：`_event_view` 增加 `auto_priority`/`effective_priority`；`_week_day_segments` 按 effective 分列，相同 effective 按手动优先级降序；周板排序同步；月视图保持日期语义。
- Web：模板/JS 的 `data-priority` 用 effective，新增 `data-manual-priority`/`data-auto-priority`，边线 `--event-priority` 仍用手动 1–20；`refreshDeadlineTones` 同步更新优先级文本/属性；临期卡片横向拖动被排除，普通任务仍限 1–20；常态底色改为 `#EAF2FF`，四档期限色不变；图例标题说明自动优先级 21–30。
- 验证：`node --test tests/js/*.test.cjs` 180 通过；`uv run pytest -q tests` 690 passed / 8 skipped；Edge headless CDP 本地隔离验收 23 张合成卡片，常态底色 `rgb(234,242,255)`、四档期限色、21–30 显示与重叠左序均通过。[Web 验收](../app/acceptance/2026-12-21/web-auto-priority/README.md)
- 未验证：浏览器实际横向拖动、月视图/窄屏、跨阈值实时刷新；未推送/发布。
- 关联提交：`ebf757b`。

## 2026-12-21 · 周视图折叠、快速日历默认折叠与响应式优化

- 基线 4dad282。周看板超过 5 行时默认只显示前 5 行，底部提供“展开全部 N 行 / 收起至 5 行”按钮（`aria-expanded`、`aria-controls`，键盘可操作）；SSR 与客户端导航（`weekHTML` + `repack`）同时支持，尊重“全部/未完成”过滤，折叠状态在 repack/resize 后保持；行数不超过 5 不显示按钮。
- 快速跳转日历桌面与窄屏默认折叠；桌面展开为左侧卡片，窄屏（1150px 以下）为带遮罩的左侧抽屉，含关闭按钮、点击遮罩/Esc 关闭、焦点移入和回到切换按钮；保留翻月不请求服务器、日期跳转和 `personal:navigated` 重新初始化。
- 响应式：1/2、1/4、2:3、1:1 典型视口调整工具栏换行、看板最小宽度与卡片密度、右侧栏堆叠；1000px 以下移动导航默认收起，浮动“新点子”在 1000px 以下缩为紧凑胶囊、420px 以下缩为图标。
- 验证：`node --test tests/js/*.test.cjs` 182 通过；`uv run pytest -q tests/test_personal_schedule_pages.py` 43 通过；`uv run pytest -q tests` 696 passed / 8 skipped；Edge headless CDP 本地隔离验收 13 张合成截图无横向溢出/按钮重叠，22 项交互检查通过。[Web 验收](../app/acceptance/2026-12-21/web-responsive/README.md)
- 未验证：真实触屏/移动浏览器、Safari/Firefox、系统缩放/字体放大、屏幕阅读器朗读；未推送/发布。
- 关联提交：`68de637`。

## 2026-12-22 · 1/4、1/2 屏布局修复与首页图例/日期整理

- 1/4 屏（480×540、341×384，90%/100% 缩放）：修复页面裁切/横向溢出；日程卡标题恢复可见；月视图 ≤1000px 改为内部滚动，聚焦今天不再把工具栏滚出页面；341×384 极短窗口默认折叠顶部。
- 1/2 屏（960×1080、683×768，90%/100% 缩放）：新增“收起顶部/展开顶部”，折叠后隐藏页头、跨天条和提示文字，保留日期/计数/图例、添加日程、新点子、快速日历、今天/日/周/月、同步、切换全部日程和展开按钮；默认折叠条件 `(min-width:600px) and (max-width:1350px)` 或 `(max-height:480px)`，手动选择跨客户端导航/resize 保持。
- 首页：移除重复的 `.calendar-day-heading` 日期标题，只保留翻页处日期；计数改为日期下方紧凑 `calendar-period-meta`；期限图例从整行改为日期旁紧凑色标 + Popover（保留五档颜色与“临期自动优先级 21–30，边线为手动优先级”说明）。
- 验证：`node --test tests/js/*.test.cjs` 193 通过；`uv run pytest -q tests/test_personal_schedule_pages.py` 46 通过；`uv run pytest -q tests` 699 passed / 8 skipped；Edge headless CDP 本地隔离验收 26 张截图无横向溢出/控件重叠，24 项交互检查通过。[Web 验收](../app/acceptance/2026-12-22/web-layout-fix/README.md)
- 未验证：真实浏览器缩放菜单/DPR/字体差异、Firefox/Safari、触屏、屏幕阅读器；周视图 ≤700px 仍为看板内部横向滚动；未推送/发布。
- 关联提交：`4983ca1`。

## 2026-12-22 · 临期日程优先级锁定与详情删除

- 长按自动优先级 21–30 的日程卡片（日/周/月/跨天）弹出 `role="status"` 非阻塞提示“日程逼近结束日期，暂不允许调整优先级。”，3.6 秒自动消失；不触发拖拽，普通点击仍打开详情；移动/抬起/取消/离开/导航取消计时，阻止临期卡片右键菜单。
- 详情弹窗、服务端详情页、编辑表单对临期日程隐藏优先级滑块与“保存优先级”，改为显示生效优先级与锁定说明；手动优先级 1–20 保持原样；编辑表单不提交 priority 字段，保存其他字段时保留原手动优先级。
- 详情弹窗标题右侧新增灰色“删除日程”按钮（`btn secondary small`），点击弹出自定义二次确认框；取消/Esc 不删除，确认后走现有本地队列/同步删除，弹窗关闭、卡片移除；编辑表单底部删除按钮同步改为灰色并使用同一确认框。
- 验证：`node --test tests/js/*.test.cjs` 193 通过；`uv run pytest -q tests/test_personal_schedule_pages.py` 46 通过；`uv run pytest -q tests` 699 passed / 8 skipped；Edge headless CDP 本地隔离验收 8 张截图、24 项交互检查通过。[Web 验收](../app/acceptance/2026-12-22/web-priority-delete/README.md)
- 未验证：真实触屏长按、Safari/Firefox、屏幕阅读器；服务端未强制拒绝直接 POST priority（保持旧客户端兼容）；未推送/发布。
- 关联提交：`4983ca1`。

## 2026-12-22 · 修复 Windows 开发重载器扫描竞态

- 现象：开发服务器热重载时，`app/windows_reload.py` 的 `_sources` 用 `root.rglob("*.py")` 扫描；当编辑器/构建工具在扫描期间删除或重命名目录时，`rglob` 自身抛出 `FileNotFoundError`，重载器进程退出，开发服务器停止热重载。日志中的 `timeout graceful shutdown exceeded` / `CancelledError` 是 15 秒优雅停机上限取消长连接（如 SSE）的正常结果，不是数据损坏。
- 方法：`_sources` 改用 `os.walk(root, onerror=...)` 忽略扫描期间消失的目录，并继续跳过 `stat()` 时消失的文件；新增 `test_reload_source_scan_ignores_directories_removed_during_scan`。
- 验证：`uv run pytest -q tests/test_server_entrypoint.py` 7 passed。
- 关联提交：`0f1c91e`。

## 2026-12-22 · 日视图日期块显示星期几并加粗两行

- 日视图日期块改为两行加粗：第一行星期几（如“星期二”），第二行 `YYYY-MM-DD · N 项安排`（如“2026-12-22 · 8 项安排”）；周/月视图保持“YYYY 年 MM 月”+范围/计数语义。
- SSR 使用 `selected_weekday`/`period_meta`；客户端 `render()` 使用 `weekdayName`/`periodMeta`，翻页后星期与日期同步更新；`≤420px` 字号略缩，1/2、1/4 屏不溢出。
- 验证：`node --test tests/js/*.test.cjs` 193 通过；`uv run pytest -q tests/test_personal_schedule_pages.py` 46 通过；`uv run pytest -q tests` 700 passed / 8 skipped；Edge headless CDP 本地隔离验收 15 张截图无横向溢出/控件重叠。[Web 验收](../app/acceptance/2026-12-22/web-date-weekday/README.md)
- 未验证：真实浏览器缩放菜单/DPR/字体差异、Firefox/Safari、触屏、屏幕阅读器；未推送/发布。
- 关联提交：`b22e8f0`。

## 2026-12-22 · 近两日性能巡检与长尾修复

- 只读复算 `data/performance.sqlite3`（快照 2026-12-22 12:10:54，最近两天 4,666 条）：服务端 >10s=0、>5s 1 条（12-22 10:42:50 `mobile_stream` 6.11s，重启后 DB 预热/抖动）；请求级 503 24 条（12-21 11:17 6、12-22 10:43 1、11:42–11:43 17），均为快速失败；客户端 >10s 4 条（Web 11.1/11.4s、load 10.0s、longtask 70.8s 伪影）。#10 验收：服务端 >10s=0、`mobile_stream` 单列、`db_release` 可见、无 13–23s 挂起、优雅停机约 16s 满足；503=0 未满足（外部 DB 网络抖动继续）。
- 修复：`app/main.py` 增加启动窗口 `startup_ready` 门禁，元数据 schema 预热期间需要数据库的请求快速 503（`Retry-After: 1`），避免重启后 5–6 秒等待；`performance_collector.js` 忽略后台标签页和 >30s 的 longtask。新增 `test_startup_gate_fails_fast_while_metadata_warmup_runs`、`background and implausibly long longtasks are ignored`。
- 验证：`uv run pytest -q tests/test_server_entrypoint.py` 8 passed；`node --test tests/js/performance_collector.test.cjs` 10 passed；全量测试见交付记录。
- 报告：[performance-review-2026-12-22.md](../governance/performance-review-2026-12-22.md)；GitHub issue #18 已提交，并在 #10 留下复测评论。
- 关联提交：`bcbb28b`。

## 2026-12-22 · 日视图日期块三行与紧迫度图例直接展开

- 日视图日期块改为三行：星期几（16px/700）、日期（16px/700，与星期同字号）、条目数（12px/700，单独一行）；周视图为“2026 年 12 月 / 12-21 — 12-27 / 26 项安排”，月视图保留两行。
- 移除日期旁的紧凑“期限”按钮与 Popover，把五档紧迫度对照直接展开到副工具栏（“北京时间 · 跨天安排连续展示”与“切换全部日程 / 收起顶部”之间）；窄屏自动换行，图例始终可见；≤640px 隐藏左侧提示文字，≤420px 字号略缩。
- 验证：`node --test tests/js/*.test.cjs` 194 通过；`uv run pytest -q tests/test_personal_schedule_pages.py` 46 通过；`uv run pytest -q tests` 700 passed / 8 skipped；Edge headless CDP 本地隔离验收 17 张截图无横向溢出/控件重叠/图例重叠。[Web 验收](../app/acceptance/2026-12-22/web-date-legend/README.md)
- 未验证：真实浏览器缩放菜单/DPR/字体差异、Firefox/Safari、触屏、屏幕阅读器；未推送/发布。
- 关联提交：`731417b`。

## 2026-12-22 · 翻页间距、日期块与顶部折叠重设计

- 翻页箭头与日期块间距加大（1440 为 24px，480 为 16px，341 为 10px）；日期块改为浅蓝圆角块，min-width 196px（≤640 160px、≤420 140px），三行日期/计数居中，箭头不再紧贴。
- 新增吸顶控制条 `.calendar-top-rail`（左侧“切换全部日程”，右侧“收起顶部/展开顶部”，`position: sticky`）；“展开顶部”不再放在副工具栏。
- 折叠范围按宽度分档：≤700px 收起时隐藏页头、整个工具栏（日期块+快速日历/新点子/添加日程/今天/日周月/同步）、副工具栏（提示+图例）和跨天条，只留吸顶控制条；>700px 收起时隐藏页头、副工具栏和跨天条，保留紧凑工具栏（快速日历、添加日程、日期块/箭头、今天、日/周/月），`新点子`/`同步` 隐藏。1440 默认展开，手动收起保留紧凑条；960/480/341 默认收起。
- 客户端导航补齐 `.personal-event-list`（≤700px 翻页后日程列表不再消失）。
- 验证：`node --test tests/js/*.test.cjs` 196 通过；`uv run pytest -q tests/test_personal_schedule_pages.py` 47 通过；`uv run pytest -q tests` 702 passed / 8 skipped；Edge headless CDP 本地隔离验收 18 张截图无横向溢出/控件重叠，28 项交互检查通过。[Web 验收](../app/acceptance/2026-12-22/web-top-collapse/README.md)
- 未验证：真实浏览器缩放菜单/DPR/字体差异、Firefox/Safari、触屏、屏幕阅读器；未推送/发布。
- 关联提交：`0ed6567`。

## 2026-12-22 · 日期与星期几位置调换

- 日视图日期块三行顺序改为：日期（`2026-12-22`，16px/700）→ 星期几（`星期二`，16px/700）→ 条目数（`8 项安排`，12px/700）；字号、字重、居中、浅蓝圆角块、箭头间距不变。
- SSR 模板与客户端 `render()` 同步交换；周/月视图保持“2026 年 12 月 / 范围 / 计数”语义，不显示星期几；日视图日期保留 `tabular-nums`。
- 验证：`node --test tests/js/*.test.cjs` 196 通过；`uv run pytest -q tests/test_personal_schedule_pages.py` 47 通过；`uv run pytest -q tests` 见交付记录；Edge headless CDP 本地隔离验收 12 张截图无横向溢出/控件重叠。[Web 验收](../app/acceptance/2026-12-22/web-date-weekday-swap/README.md)
- 未验证：真实浏览器缩放菜单/DPR/字体差异、Firefox/Safari、触屏、屏幕阅读器；未推送/发布。
- 关联提交：`1c84704`。

## 2026-12-23 · 备注图片上传超时与客户端断开修复

- 现象：14:07–14:10 多次 `POST /my-schedule/note-images` 在 25–41s 时 `ClientDisconnect`，服务端记为 500 并打印完整 ASGI traceback；14:06 成功样本 6.7s。客户端 45s 超时且无自动重试，大图未压缩。
- 方法：客户端上传超时 45s→120s，超时/网络错误/408/429/5xx 自动重试最多 2 次（1s/2s 退避）；>512KB 非 GIF 图片上传前按最长边 2560px 压缩（透明 PNG/不透明 JPEG，全透明 PNG 保留原字节，GIF/小图不处理）；服务端捕获 `ClientDisconnect` 返回 499 并记 INFO，`log_http_requests`/`measure_personal_requests` 兜底 499，不再记 500/打印 traceback；`restore_invisible_png` 复用首次读取的 mode，非 RGBA PNG 不再二次打开。
- 验证：`node --test tests/js/*.test.cjs` 211 通过；`uv run pytest -q tests/test_personal_note_images.py` 5 通过；`uv run pytest -q tests/test_personal_schedule_pages.py` 47 通过；`uv run pytest -q tests` 705 passed / 8 skipped。
- 未验证：真实浏览器 canvas 压缩/慢网上传主流程；未启动本地服务做端到端上传；未推送/发布。
- 关联提交：`add186d`。

## 2026-12-23 · 切换全部日程移入日历、1/4 薄灰展开条与自动滚动间隔

- “切换全部日程”从顶部吸顶条移到日历内容上方的过滤行（右对齐胶囊，带状态圆点），服务端与本地缓存模板共用；过滤逻辑不变。
- 移除顶部吸顶条；收起态顶部只显示 22px 浅灰“展开顶部”条（`position: sticky; top: 0`，仅收起后显示）；“收起顶部”移到副工具栏右端，仅展开态显示；`personal_calendar_top.js` 同步所有 `[data-top-toggle]`。
- 1/4 断点：收起态隐藏整行工具栏 `@media (max-width: 700px), (max-height: 480px)`；紧凑日期块/工具栏/隐藏提示/图例字号 `@media(max-width:640px), (max-height:480px)`；684×383、600×400 默认收起、日程从 y=61 开始，展开态日期块 160×68、日程 y=299。
- 自动滚动到当前时间：`app.js` 新增 `NOW_RESCROLL_IDLE_MS = 20000`，`calendarActivity()` 从 60s 改为 20s；手动 pointerdown/wheel/keydown/touchmove 重置计时。
- 验证：`node --test tests/js/*.test.cjs` 212 通过；`uv run pytest -q tests/test_personal_schedule_pages.py` 47 通过；`uv run pytest -q tests` 705 passed / 8 skipped；Edge headless CDP 本地隔离验收 19 张截图无横向溢出/控件重叠，41 项交互检查通过。[Web 验收](../app/acceptance/2026-12-23/web-top-collapse-2/README.md)
- 未验证：真实浏览器缩放菜单/DPR/字体差异、Firefox/Safari、触屏、屏幕阅读器；未推送/发布。
- 关联提交：`dc8cf43`。

## 2026-12-23 · 重复任务只选时间与删除保留已完成记录

- 重复任务（`repeat_enabled` 勾选 / `repeat_weekdays` 非空）的时间选择器改为只选时间：开始/结束日期固定为系列开始日（结束同日），打开选择器直接进入时间步骤，隐藏日期日历与“只选日期/指定时间”切换，隐藏“上一步”；“当前时间”只改时间不改日期；切换重复开关时动态修正结束日期并切换模式；重复任务隐藏快速日期范围按钮。模板提示同步说明。
- 删除重复任务改为软删除：服务端保留事件行与 `repeat_completions`/`repeat_completion_notes`，写入 `deleted_at`；Web 活动日历（日/周/月/议程）、面试工作台与“接下来的安排/未完成日程”隐藏 `deleted_at` 事件，“今日已完成”保留已完成 occurrence；本地 outbox 的 delete 乐观状态与回执对重复事件改为写入 `deleted_at`，非重复事件仍移除；删除确认弹窗对重复任务提示已完成记录会保留。
- 验证：`node --test tests/js/*.test.cjs` 220 passed；`uv run pytest -q tests/test_personal_schedule_pages.py` 49 passed；`uv run pytest -q tests` 710 passed / 8 skipped。
- 未验证：真实浏览器交互（重复开关切换、时间选择器、删除后“今日已完成”）；未启动本地服务做端到端验收；未提交/未推送。
- 关联提交：`e27796d`。

## 2026-12-23 · 启用 GZip 压缩

- 服务端 `app/main.py` 增加 `NegotiatingGZipMiddleware(minimum_size=1024)`（`app/core/compression.py`），对 HTML/CSS/JS/JSON 等响应按 `Accept-Encoding: gzip` 压缩；尊重 q 值（`gzip;q=0` 不压缩），Starlette 默认跳过 `text/event-stream`，不影响 SSE。
- 验证：`uv run pytest -q tests/test_server_entrypoint.py` 9 passed（新增 `test_large_pages_are_gzip_compressed`）；`uv run pytest -q tests/test_native_calendar_adaptation.py` 通过（`gzip;q=0` 不压缩、`gzip` 压缩）；`uv run pytest -q tests` 见交付记录。
- 未验证：真实浏览器/边缘的传输字节与 `load`/`lcp` 收益；未部署/发布。
- 关联提交：`71cfc9a`。

## 2026-12-24 · 短日程卡片自适应字体

- 现象：日视图时间线里 15 分钟卡片（16px 高）被工作区 `padding: 10px` 吃掉内容区，标题被裁切；30/45 分钟卡片命中 `min-height: 76px`，内容溢出后被 `...` 覆盖层截断，背靠背 30 分钟还会重叠；60 分钟卡片内容也超出卡片。
- 修复：新增时长密度类 `is-short`（<30 分钟，10px/1 行）、`is-compact`（30–44，12px/2 行）、`is-medium`（45–59，12.5px/2 行）、`is-brief`（60–89，13px/2 行），短卡片 `min-height: 0`，按档收紧内边距；标题用 `-webkit-line-clamp` 限行，`fitTitleSize()`/`fitShortTitles()` 按卡片内容宽度与标题文本宽度继续缩小字号（最低 7px），超过一行时加 `is-title-tall` 隐藏时间（30 分钟）或优先级（45 分钟）；15 分钟只显示标题，60 分钟保留时间/类型/优先级；短卡片不再使用 `...` 覆盖层。服务端 `_density_class()` 与浏览器 `shortEventPlan()` 同阈值，日/周/月/跨天模板与本地渲染共用密度类。
- 验证：`node --test tests/js/*.test.cjs` 224 passed；`uv run pytest -q tests/test_personal_schedule_pages.py` 51 passed；`uv run pytest -q tests` 713 passed / 8 skipped；Edge headless CDP 本地隔离验收 17 张截图（1440×1080、960×1080、480×540、341×384，含 90% 缩放；日/周/月）无横向溢出/控件重叠，17 项交互检查通过。[Web 验收](../app/acceptance/2026-12-24/web-short-event-font/README.md)
- 未验证：真实账号/生产/PostgreSQL/对象存储、Firefox/Safari、真实浏览器缩放菜单/DPR/字体差异、触屏/屏幕阅读器；无头 CDP 合成鼠标移动会释放 pointer capture，未在浏览器完成手动拖拽提交（拖拽槽位/自动优先级逻辑由 `tests/js/calendar_validation.test.cjs` 覆盖）；1/4 屏沿用 ≤700px 规则显示议程列表。
- 关联提交：`061a409`。

## 2026-12-24 · Web 个人设置统计看板

- 个人设置页新增“统计看板”区块与导航锚点：服务端渲染 SVG 折线图（`viewBox="0 0 720 260"`，响应式），4 条折线为完成（绿 `#12a150`）、未完成（橙 `#e07a2f`）、过期未完成（灰 `#8a94a6`）、新建（蓝 `#2458ff`）；带图例、y 轴整数刻度与横向网格、x 轴日期标签（7 天全显示，30/90 天均匀抽 7 个）、区间总计卡片、范围/时区说明；7/30/90 天切换链接 `?stats_days=7/30/90#stats-dashboard`，当前范围高亮；空 `days` 显示“暂无统计数据”，全 0 仍渲染 0–1 轴与平线。
- `account_profile_controller.py`：`profile_page` 接收 `stats_days`（1–90 钳制），通过 `Depends(get_personal_schedule_service)` 调用 `service.daily_stats(days)`；`update_profile` 错误重渲染复用 `_profile_context`，读取表单隐藏字段 `stats_days` 保留范围；基础设置/模型配置/保存逻辑不变。
- 样式加在 `style.css` 的 account-profile 段；移动端总计 2 列、导航 3 列。
- 验证：`uv run pytest -q tests/test_personal_schedule_pages.py` 57 passed；`uv run pytest -q tests` 730 passed / 8 skipped；`node --test tests/js/*.test.cjs` 241 passed；Edge headless CDP 本地隔离验收 5 张截图（7/30/90 天 1440×1080、30 天 480×900、全 0 账号 1440×1080），无横向溢出；7→90 天切换后 URL 为 `?stats_days=90#stats-dashboard`、90 天高亮、锚点滚动到统计看板。[Web 验收](../app/acceptance/2026-12-24/web-stats-dashboard/README.md)
- 未验证：真实账号/生产/PostgreSQL/对象存储、Firefox/Safari、触屏/屏幕阅读器、真实浏览器缩放/DPR；空 `days` 状态由单测覆盖，真实服务始终返回区间行。
- 另修复 `personal_navigation.js` 的 `updateSettingsNavigation()`：识别 `#stats-dashboard`，统计看板锚点高亮“统计看板”而不是“基础设置”。
- 关联提交：`558f935`。



