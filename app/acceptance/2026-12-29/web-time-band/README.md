# Web 可拖动时间带选择器验收

日期：2026-12-29（北京时间），2026-12-30 复验。基线：`main` `a8318cbc4d2881d4e032473165b7e85bc83f05a9`。工作区包含本次未提交的 Web 跟进改动，未提交、未推送，未改动无关文件。

## 环境

- 本地隔离服务：`uv run python docs/tasks/20261221-web-responsive/serve_synthetic.py --dataset responsive --port 8913`。`APP_MODE=local`、`STORAGE_BACKEND=memory`，数据只存在于内存 mapper，服务退出即消失。
- 浏览器：本机 Edge headless CDP（`C:/Program Files (x86)/Microsoft/Edge/Application/msedge.exe`），由 Node 22 内置 WebSocket 驱动；`deviceScaleFactor=1`。
- 验收页面：`/my-schedule/events/synthetic-responsive-02/edit`（合成日程“周二 项目周会”，2026-12-29 10:00–11:00）。
- 视口：桌面 `1440x1080`，移动端 `480x900`。未访问生产 8291、远程 PostgreSQL、真实账号、真实日程或对象存储。

## 合成数据

`serve_synthetic.py` 的 `responsive` 数据集在 2026-12-29 当天投影出 6 项日程：跨天 项目冲刺、临期 今晚截止、重复 每日背单词、已废除 旧计划、周二 项目周会、周二 算法练习。标题、时间、优先级均为合成数据。其中“跨天 项目冲刺”覆盖当天全天，因此时间线范围为 `00:00–24:00`（1152px），与既有时间线范围规则一致。

## 截图

| 文件 | 视口 | 展示内容 |
| --- | --- | --- |
| `calendar-step-1440x1080.png` | 1440x1080 | 日期步骤：保留原有日历、只选日期/指定时间切换和“下一步：选择时间”。 |
| `timeline-1440x1080.png` | 1440x1080 | 时间线步骤：左侧日期与时段摘要、时间线/精确输入切换；右侧当天日程块、蓝色选中时段（10:00–11:00）及上下拖动手柄。时间带右上角显示开始 `10:00`，右下角显示结束 `11:00`。 |
| `timeline-dragged-1440x1080.png` | 1440x1080 | 用真实浏览器鼠标事件拖动上边缘到 10:30：开始时间变为 10:30，结束仍为 11:00；右上/右下标签同步为 `10:30` / `11:00`，摘要、时长、冲突提示和手柄 `aria-valuenow` 同步更新。 |
| `timeline-moved-1440x1080.png` | 1440x1080 | 用真实浏览器鼠标事件拖动时间带本体下移 30 分钟：10:30–11:00 整体变为 11:00–11:30，时长保持 30 分钟；标签同步为 `11:00` / `11:30`。 |
| `clock-1440x1080.png` | 1440x1080 | 精确输入模式：保留 24 小时和 60 分钟网格，可切换“开始 11:00 / 结束 11:30”调整目标。 |
| `timeline-mobile-top-480x900.png` | 480x900 | 移动端：日期摘要、时段摘要、模式切换与时间线纵向堆叠，无横向溢出。 |
| `timeline-mobile-band-480x900.png` | 480x900 | 移动端滚动到时间线：蓝色时段、上下手柄、当天日程块和右上/右下实时标签仍完整可用。 |
| `timeline-mobile-moved-480x900.png` | 480x900 | 移动端拖动时间带本体下移 1 小时：10:00–11:00 整体变为 11:00–12:00，时长保持 1 小时，标签同步。 |
| `clock-mobile-480x900.png` | 480x900 | 移动端精确输入：小时/分钟网格与确认按钮可用。 |

`manifest.json` 保存了每张截图的视口、对话框/时间带/手柄/日程块/轨道几何、时间带本体 `pointer-events`/`cursor`/`touch-action`、右上/右下标签文本、字号与位置、z-index、ARIA 属性、摘要文本、卡片显隐状态、横向溢出和 24 项浏览器检查结果。

## 浏览器检查结果

- 9 张截图，24 项检查全部通过，0 失败。
- 时间带 `z-index: 3`，日程块层 `z-index: 1`，时间带渲染在日程块之上；时间带本体 `pointer-events: auto`、`cursor: move`、`touch-action: none`，可整体拖动；上下手柄仍为 `pointer-events: auto`、`cursor: ns-resize`，并在时间带本体之前处理指针事件，保持优先。
- 上/下手柄均为 `role="slider"`，`aria-orientation="vertical"`，`aria-label` 为“开始时间/结束时间”，带 `aria-valuemin/max/now/valuetext` 和中文 `title` 提示。
- 时间带右上角显示开始时间、右下角显示结束时间（`11px` 白色圆角标签，`tabular-nums`，`aria-hidden`，指针事件穿透）；时间带本体、上边缘、下边缘任一拖动时标签实时更新。
- 真实鼠标拖动上边缘：`start` 600→630，`end` 保持 660；摘要 `10:00 – 11:00`→`10:30 – 11:00`，时长 `1 小时`→`30 分钟`；标签 `10:00/11:00`→`10:30/11:00`。
- 真实鼠标拖动时间带本体：`10:30–11:00`→`11:00–11:30`，时长保持 30 分钟，摘要与标签同步；继续拖到时间线底部时停在 `23:29–23:59`（时间带结束最多 23:59，与既有 `clampBand` 的 `MAX_MINUTE` 约束一致），时长仍为 30 分钟；拖到顶部时停在 `00:00–00:30`，时长仍为 30 分钟。
- 精确输入模式：时间线卡片隐藏、时钟卡片显示，24 个小时按钮和 60 分钟按钮均存在。
- 桌面和移动端均无横向溢出；移动端时间带与 6 个日程块仍可见，时间带本体拖动同样保持时长。

## 实际命令与结果（2026-12-30 复验）

```powershell
# 1. 启动隔离服务（后台）
uv run python docs/tasks/20261221-web-responsive/serve_synthetic.py --dataset responsive --port 8913

# 2. 浏览器验收与截图
node docs/tasks/20261229-web-time-band/capture.mjs
# 9 captures, 24 checks, 24 passed, 0 failed
Copy-Item data/test-runtime/web-time-band-report.json app/acceptance/2026-12-29/web-time-band/manifest.json

# 3. Node 测试
node --test tests/js/*.test.cjs
# 287 tests, 287 pass, 0 fail

# 4. 相关 pytest
uv run pytest -q tests/test_personal_time_picker_ui.py tests/test_personal_schedule_pages.py
# 67 passed, 1 warning (Starlette TestClient 的 anyio 弃用警告)
```

首次实现时（2026-12-29）还跑过全量 `uv run pytest -q tests`：739 passed, 8 skipped；本次跟进按任务范围只重跑了相关 pytest，未重跑全量。

## 实现与设计决定

- 新增纯函数模块 `app/static/js/personal_time_band.js`：时间线范围、1 分钟吸附、边缘拖动数学、时间带整体平移、背景点选窗口、最小 15 分钟、事件投影、重叠分栏和冲突计数。浏览器和 Node 测试共用同一份逻辑。
- 新增 `moveBand({start, end, delta, range})`：按指针位移整体平移时间带，开始时间吸附到 1 分钟，保持时长不变，并在时间线范围内钳制；到达上下边界时停在边界而不是缩短。与 WinApp `ScheduleAvailability.MoveBand` 一致：无效时间带保持原样，离开时间线的有效时间带会被拉回范围，比时间线还高的时间带保持时长并从范围起点开始。
- `app/static/js/personal_time_picker.js` 的时间步骤改为以时间线为主：左侧日期/时段摘要和“时间线/精确输入”切换，右侧时间线卡片；移动端在 760px 以下堆叠为单列。原小时/分钟网格保留为“精确输入”次级模式，并可选择调整开始或结束。
- 精确输入的小时/分钟两列按 4:6 分配宽度，分钟网格撑满右侧列，60 个分钟按钮与小时按钮宽度接近；分钟可选任意值（如 21），不再限制为 5 的倍数。
- 时间线范围覆盖工作时段和当天日程，并包含当前选中时段，避免已有日程或新选时段落在可见范围外。拖动时范围固定，边缘被钳制在范围内。
- 上边缘只改开始、下边缘只改结束，另一边保持不变；1 分钟吸附、至少 15 分钟、范围钳制与 WinApp `ScheduleAvailability.DragBand` 一致。时间带本体拖动复用同一套 1 分钟吸附与范围钳制，但保持时长。
- 时间带本体改为可拖动：`pointer-events: auto`、`cursor: move`、`touch-action: none`；指针按下时记录原始时间带与指针位置，移动时用 `moveBand` 按位移整体平移。上下手柄是时间带的子元素并阻止冒泡，先于本体处理指针事件，所以拖手柄仍只改对应边缘；本体按下但未移动时不改变时间带。
- 时间带右上角显示开始时间、右下角显示结束时间，标签位于时间带上下边缘外侧并右对齐，因此 15 分钟等较短时间带也不会互相遮挡；标签 `pointer-events: none`，不拦截手柄或本体拖动。标签文本在 `paintBand` 中与 `dataset.start/end`、摘要、时长、冲突和手柄 ARIA 一起同步更新。
- 确认时间步骤时同时写入 `start_at` 和 `end_at`（包括从结束时间打开选择器的情况）；重复任务仍固定在系列开始日；日期步骤、只选日期、快速日期、`min`/`max` 校验和表单提交行为保留。
- 只有单个日期时间字段的表单（面试时间、延期结束时间等）没有“开始/结束”两条边，因此保留小时/分钟网格作为主选择方式，隐藏时间线和模式切换，确认时只写入该字段；时间线仍按全天范围初始化但不参与写入。
- 时间线事件来自 `window.awesomeInterviewCalendarData.snapshot()` 的 `events`（回退 `confirmed_events`），按选中日期投影；重复任务在对应星期展开，删除、取消、完成、仅工作时间和跳过周末按现有日历语义处理。
- 服务端渲染字段的 `data-time-mode="date"` 会在初始化时同步到 `__timeMode`，使只选日期的新建日程打开时仍处于只选日期模式；此前该属性只在编辑缓存页被写入，未在初始化时读取。
- 焦点：打开时间步骤时聚焦当前打开字段对应的手柄（结束时间打开则聚焦下边缘）；确认后回到触发按钮；切回日期步骤时聚焦选中日期或下一步按钮。取消/关闭/Escape 仍由原生 `<dialog>` 处理。

## 文件范围

- `app/static/js/personal_time_band.js`（新增 `moveBand`）
- `app/static/js/personal_time_picker.js`（时间带本体拖动与实时开始/结束标签）
- `app/static/css/style.css`（仅时间线/时间带/标签/手柄相关选择器）
- `tests/js/personal_time_band.test.cjs`（`moveBand` 测试）
- `tests/js/personal_time_picker.test.cjs`（标签与时间带本体拖动测试）
- `tests/test_personal_time_picker_ui.py`（静态契约）
- `app/acceptance/2026-12-29/web-time-band/`（本目录，截图、manifest、README）
- `docs/tasks/20261229-web-time-band/capture.mjs`（本地验收脚本，`docs/` 为 Git 忽略目录）

## 未验证项与说明

- 未在真实触屏手机/平板、Safari、Firefox、系统缩放/字体放大、深色模式下验证；本次只覆盖 Edge headless 的鼠标拖动和两个典型视口，触摸拖动未实机验证。
- 未用屏幕阅读器实际朗读；只检查了 `role="slider"`、`aria-label`、`aria-valuemin/max/now/valuetext`、`aria-orientation`、`title` 和焦点移动。时间带上的开始/结束标签标记为 `aria-hidden`，同一信息由摘要 `aria-live` 和手柄 `aria-valuetext` 提供。
- 未验证生产部署、真实账号、真实日程、远程 PostgreSQL、对象存储；本次严格使用本地内存合成数据。
- 时间带本体可拖动后，覆盖在时间带下方的日程块不再响应点击（时间带 `z-index: 3` 且 `pointer-events: auto`）；时间带之外的日程块仍可点击套用时段。这是让时间带本体可拖动的取舍。
- 时间带结束时间最多到 `23:59`（`MAX_MINUTE`），因此全天范围底部拖动停在 `23:29–23:59` 而不是 `23:30–24:00`；与既有 `clampBand` 和表单时间格式一致。
- 多天日程在时间线上按选中日期显示当天片段；确认时两条边都写在选中日期上，这与 WinApp `ScheduleTime.Range` 的“时间带携带开始和结束”行为一致，但会把多天日程收拢到选中日期。若后续希望保留跨天日期，需要另行约定多天编辑语义。
- 24 小时时间线在内部滚动（每小时 48px）；移动端对话框本身也会滚动。已验证 480x900 下滚动到时间线后手柄、时间带本体和日程块仍可用。
- 未验证禁用 JavaScript 的降级；未验证所有中间视口宽度。
