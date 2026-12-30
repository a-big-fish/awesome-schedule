# Android 开发日志

记录 Android 端每次功能、修复和验收所解决的问题、采用的方法和验证方式。按时间倒序维护，新记录追加在最上方。

主线整合前的发布记录：Android 1.4.0 原生客户端；最近安装验收版本 `1.4.0-alpha7.1330`。构建/测试：`assembleDebug`、`lintDebug` 通过，服务端全量测试 588 passed / 1 skipped。

## 2026-12-30 · 周视图默认三日并支持双指缩放

- 源码提交 `59f92d0`（main，基线 `cdd71ba`），未发布、未改版本号。
- 模式名称保持「周视图」，不再显示「三日视图」；进入周视图默认显示以选中日期为第一天的 3 天。
- `CalendarWindow` 增加 3/7 天窗口：7 天保持原来的周日首列周视图；`NativeDashboard` 增加 `weekSpan` 与双指手势（`ScaleGestureDetector` + 手动双指距离检测），两指缩小切回 7 天，两指放大回到 3 天；双指期间不触发日期翻页或卡片长按。`changeMode` 进入周视图时重置为 3 天。
- 验证：`CalendarLayoutTest` 通过（新增 7 天窗口/翻页/包含判断）；`assembleDebug -PusbFixture=true` 通过；Android 15 模拟器用 `sendevent` 注入真实双指序列：默认 3 天 → 两指缩小 → 7 天（周日 27 至周六 2）→ 两指放大 → 3 天，模式文案始终为「周视图」。证据见 [Android 验收](../app/acceptance/2026-12-30/android-week-pinch/README.md)。
- 未验证：真机 Xiaomi `23124RN87C` 本轮安装确认被用户取消；其它厂商设备双指阈值；横屏/深色模式。

## 2026-12-30 · 三日视图与日视图拖拽选区新建

- 源码提交 `42f4bad`（main，基线 `6e2c3fb`），未发布、未改版本号。
- 周视图：`CalendarWindow` 定义以选中日期为第一天的 3 天窗口与按 3 天翻页；`NativeDashboard.renderWeek` 从 7 列改为 3 列，保留全天行、当前时间线、日程卡片、长按拖动/改优先级与日期箭头；模式文案保持「周视图」，`android/README.md` 同步；后续提交 `59f92d0` 增加双指缩小切回 7 天。
- 日视图拖拽选区：`CalendarDraft` 定义 15 分钟吸附、默认 1 小时、最小 30 分钟、上下手柄移动与范围钳制；`NativeDashboard` 第一次点按空白时间线显示蓝色描边选区框（居中「添加日程」、上下圆形手柄），拖动手柄调整起止，第二次点按框内打开新建表单并带入起止时间；选区框宽度限制在可见区域，触摸时禁止父滚动拦截。`Actions.createAt` 与 `NativeEventScreen.showNewAt` 扩展为同时接收开始/结束分钟。
- 验证：`CalendarLayoutTest`、`NativeOutboxTest`、`ReminderPolicyTest`、`RepeatDeleteTest` 通过；`assembleDebug -PusbFixture=true` 与 `lintDebug -PusbFixture=true` 通过；Android 15 模拟器实测三日视图三列正常，日视图点按空白出现选区框，拖上边缘 14:30→15:00 后框体变为 15:00–15:30，点按框内打开表单并带入 15:00–15:30。证据见 [Android 验收](../app/acceptance/2026-12-30/android-three-day-drag-create/README.md)。
- 未验证：真机 Xiaomi `23124RN87C` 本轮安装确认被用户取消；真实账号/服务端保存；横屏/深色模式。

## 2026-12-30 · 提醒渠道开关、星期开关与竖屏日视图多任务

- 源码提交 `972d733`（main，基线 `a8318cb`），未发布、未改版本号。
- 提醒：`NativeEventScreen` 新增「手机提醒」「WinApp 提醒」滑动开关（默认开启，保存时写入 `reminder_phone_enabled`/`reminder_windows_enabled`），并提示 Android 13 通知权限与精确闹钟权限；周一…周日由 CheckBox 改为滑动开关，`NativeEventScreen` 不再有 CheckBox。`ReminderPolicy` 统一默认值与渠道判断，`ReminderScheduler` 仅在手机渠道开启时安排本机提醒，`NativeOutbox.editBase` 保留两个字段。
- 日视图：`NativeDashboard` 在日视图时间线横向溢出时，时间线区域内的横向滑动交给 `HorizontalScrollView`，不再被日期翻页手势拦截；显示横向滚动条与「左右滑动查看全部任务」提示。非溢出日视图与日期箭头翻页保持原行为。
- 验证：主机测试 `NativeOutboxTest`、`ReminderPolicyTest`、`RepeatDeleteTest` 通过；`assembleDebug lintDebug -PusbFixture=true` 通过（lint 0 errors / 53 warnings / 1 hint）；Android 15 模拟器（1080×2400，420dpi）用 `ui_refresh_fixture.py --many` 追加 12 条 09:00–10:00 任务，实测横向滑动可查看全部任务且日期不变，提醒渠道与星期开关可见。证据见 [Android 验收](../app/acceptance/2026-12-30/android-reminder-switches-day-view/README.md)。
- 未验证：真机 Xiaomi `23124RN87C` 本轮安装确认被用户取消，未绕过；关闭手机提醒后真实闹钟不响的端到端验证；真实账号/服务端。

## 2026-12-29 · 发布 1.4.10

- 源码提交 `546d0ee`（main），Tag `android-v1.4.10-20261229-01`，版本 `1.4.10`、`versionCode 1340`。包含新建日程时间重叠自动保存并提示、旧失败项重试不再二次确认。
- 验证：`assembleRelease`（`-PserverOrigin=https://schedule.hunaochufang.xyz`、`-PversionCode=1340`、`-PversionName=1.4.10`）成功；zipalign + apksigner（渠道 debug 证书 `f31fe672…50e9`）；R2 上传 APK 与 `latest-arm64-v8a.json`，公网清单显示 1.4.10 / 1340，APK SHA-256 `dbd98b76…68180` 与签名指纹核对通过；真机 Xiaomi `23124RN87C` 已验收新建冲突自动保存与 Toast。
- 清理：R2/本地移除 1338 APK，保留 1339/1340。

## 2026-12-29 · 新建日程时间重叠改为自动保存并提示

- 问题：首次创建日程遇到时间重叠时，Android 仍把 409 留作失败项并弹出「确认重叠并保存」二次确认；用户要求三端统一去掉该确认，直接保存后用弹窗/Toast 告知重叠。
- 方法：
  - `NativeOutbox.retryOverlappingEdit` 改为 `retryOverlappingSave`，对 `create` 与 `edit` 的 409 冲突都只自动补一次 `confirm_overlap=true`；非事件、非创建/编辑、空冲突标题或已确认过的情况不重试。
  - `MainActivity` 的 409 处理对新建也自动重试并持久化，继续同步循环；Toast 按动作区分「新建的日程与…有所重叠」/「修改后的日程与…有所重叠」，最多列 3 个标题，超过加「等」。
  - `managePending` 的冲突失败项按钮统一为「重试」，重试时自动确认重叠；`showCalendarSaveFailure` 移除「确认重叠并保存」按钮，冲突分支只保留「稍后 / 修改草稿」的告知与草稿入口。
  - 服务端契约不变：仍以 `confirm_overlap=false` 返回 409 与冲突标题，客户端用同一操作 ID 自动重放 `confirm_overlap=true`。
- 验证：主机测试 `NativeOutboxTest`、`RepeatDeleteTest` 通过（JDK 21 + android-json）；`gradlew.bat --offline assembleDebug lintDebug` BUILD SUCCESSFUL，lint 0 errors / 54 warnings / 1 hint（既有告警）。真机 Xiaomi `23124RN87C`（Android 13，720×1600）安装 `-PusbFixture=true` 验收包（versionCode 1610，SHA-256 `6f255297…`），配合 `ui_refresh_fixture.py --port 8878 --overlap` 与 `adb reverse` 实测：新建 `OverlapTest` 09:15–10:15 与合成「合成晨会」重叠，保存后无二次确认对话框，事件直接出现在日历，Toast 显示「新建的日程与合成晨会有所重叠」；夹具日志确认同一操作先 409、再以 `confirm_overlap=true` 200，事件只保存一次；`adb logcat -b crash -d` 为空。证据见 [真机验收](../app/acceptance/2026-12-29/android-overlap-auto-save/README.md)。未在真机复验编辑冲突 Toast 与旧失败项重试对话框；未发布、未改版本号。

## 2026-12-28 · 统计看板平滑曲线与置顶

- 解决的问题：用户反馈统计看板折线角度太尖锐，要求用平滑曲线连接；统计看板位于设置靠后位置，要求移到「我的」页顶部。
- 方法：
  - `NativeStats` 新增 `smoothSegments`：把每日数据点按 Catmull-Rom 样条转成三次贝塞尔分段（每段 `{x0,y0,c1x,c1y,c2x,c2y,x1,y1}`），曲线经过每个数据点；控制点 y 限制在绘图区 `[top,bottom]`、x 限制在段内，避免曲线越界；少于 2 点返回空分段（1 点只画圆点）。
  - `NativeStatsChart` 改用 `Path.cubicTo` 绘制平滑曲线，保留数据点圆点、图例（含各序列合计）、y 轴整数刻度与网格线、x 轴日期标签、图下合计与区间；`xs`/`ys` 在 `setData` 预分配，避免 `onDraw` 分配（lint 无新增告警）。
  - 新增纯 Java `NativeAccountSections` 定义「我的」页分组顺序；`NativeAccountScreen.show()` 按该顺序渲染：登录后「统计看板」在「个人资料」之前，未登录时「账号」登录提示仍在顶部、「统计看板」紧随其后；加载中/失败/重试/刷新/离线/未登录提示与 generation 逻辑保持不变。
  - `NativeStatsTest` 扩充到 92 项，新增平滑曲线分段（贝塞尔端点、控制点、经过每个数据点、1 点/2 点/空/全 0、控制点限制在绘图区）与分组顺序（统计看板在个人资料之前；未登录登录提示在前、统计看板第二）断言。
- 验证：
  - `gradlew.bat --offline assembleDebug lintDebug` 与 `-PemulatorFixture=true` 均 BUILD SUCCESSFUL；lint 0 errors / 54 warnings / 1 hint（与基线一致）。
  - 主机测试 `NativeStatsTest` 92 项通过（JDK 21 + android-json 0.0.20131108.vaadin1）。
  - Android 15（API 35）x86_64 模拟器（AVD `stats-acceptance`，1080×2400 @ 420dpi 覆盖值）装 `.acceptance` 包（versionCode 1605，`1.4.0-alpha4.605-efb58f3.20261228134731`，SHA-256 `0cf2d5c4…`），配合 `ui_refresh_fixture.py --port 8878` 合成数据重拍 12 张截图：正常/滚动/全 0/空/503 失败/重试成功/加载中/断网/360dp+1.3 倍字体/窄屏滚动/未登录/既有分组；夹具日志确认 `GET /api/mobile/v1/stats/daily?days=30` 200（首次加载与点「刷新统计」后各一次）；`adb logcat -b crash -d` 为空；uiautomator 读到图表无障碍描述。验收后卸载 `.acceptance` 包、停止夹具与模拟器、清理 `/sdcard/Download`。
  - 证据见 [验收记录](../app/acceptance/2026-12-24/android-stats-dashboard/README.md)。
- 未验证/边界：未接真实服务端统计接口（Web 线实现中），仅按契约用合成 JSON；未用真实账号/日程/时区边界；`days` 固定 30，未验证 1–90 其他取值；未在真机/平板/横屏/深色模式复验；1 点/2 点曲线仅主机测试覆盖，未做设备截图；未验证大数值坐标轴与真实断网/401 会话过期面板。
- 关联提交：`2ef341b`（基线 `efb58f3`）。

## 2026-12-28 · 我的页统计看板（每日完成趋势折线图）

- 解决的问题：用户要求三端在个人设置/我的里新增统计看板，以折线图展示每日完成的任务、未完成的任务等；Android 端在「我的」页新增「统计看板」分组。
- 方法：
  - 新增纯 Java helper `NativeStats`：解析 `GET /api/mobile/v1/stats/daily?days=30` 契约（`timezone`/`range`/`days`/`totals`），缺省、负值、空日期兜底；提供 `niceStep`/`niceMax`、`xAt`/`yAt`、日期短格式、合计/区间/无障碍文案。
  - 新增自绘 `NativeStatsChart`（不引入外部图表库）：4 条不同颜色折线（完成绿、未完成橙、过期未完成灰、新建蓝），图例含各序列合计并随宽度换行，y 轴 0–5 整数刻度与网格线，x 轴日期标签，空数据/全 0 提示；`onMeasure` 按宽度计算高度，适配 ScrollView 与 1.3 倍字体。
  - `NativeAccountScreen` 新增「统计看板」分组（登录后位于「个人资料」之后；未登录显示登录提示），`Actions` 新增 `dailyStats(Consumer<JSONObject>, Consumer<String>)`；加载中/失败/重试/刷新/离线提示；用 generation 与 loading 标志避免旧回调覆盖新页面。
  - `MainActivity` 的 `NativeAccountScreen.Actions` 实现 `dailyStats`，复用 `workspaceRequest("GET", NativeWorkspace.API + "/stats/daily?days=30", null, loaded, failed)`；未登录或 `workspaceBusy` 时直接回调失败，避免加载态悬挂。新增仅调试包可用的 `account-stats` 验收入口（合成快照 + 合成会话 Cookie，走真实请求路径）。
  - `android/tests/ui_refresh_fixture.py` 新增 `/api/mobile/v1/stats/daily` 合成数据（`--stats normal|zero|empty|error`、`--stats-delay`、`/__control?stats=...`）；新增主机测试 `android/tests/NativeStatsTest.java`（59 项）。
- 验证：
  - `gradlew.bat --offline assembleDebug lintDebug` 与 `-PemulatorFixture=true` 均 BUILD SUCCESSFUL；lint 0 errors / 54 warnings / 1 hint（与基线一致，无新增告警类型）。
  - 主机测试 `NativeStatsTest` 59 项通过（JDK 21 + android-json 0.0.20131108.vaadin1）。
  - Android 15（API 35）x86_64 模拟器（AVD `stats-acceptance`，1080×2400 @ 420dpi）装 `.acceptance` 包（versionCode 1603，`1.4.0-alpha4.603-f48820e.20261228112204`，SHA-256 `d650d134…`），配合 `ui_refresh_fixture.py --port 8878` 合成数据完成 12 张截图：正常/全 0/空/503 失败/重试成功/加载中/断网/未登录/360dp+1.3 倍字体/既有分组；夹具日志确认 `GET /api/mobile/v1/stats/daily?days=30` 200；`adb logcat -b crash -d` 为空；uiautomator 读到图表无障碍描述。验收后卸载 `.acceptance` 包、停止夹具与模拟器、清理 `/sdcard/Download`。
  - 证据见 [验收记录](../app/acceptance/2026-12-24/android-stats-dashboard/README.md)。
- 未验证/边界：未接真实服务端统计接口（Web 线实现中），仅按契约用合成 JSON；未用真实账号/日程/时区边界；`days` 固定 30，未验证 1–90 其他取值；未在真机/平板/横屏/深色模式复验；未验证大数值坐标轴与真实断网/恢复、401 会话过期面板；「刷新统计」行与「重试」共用 `loadStats`，重试已实测。
- 关联提交：`558f935`。

## 2026-12-23 · SSE 401/403 停止重连

- `NativeCalendarEvents` 在 `/api/mobile/v1/sync/events` 返回 401/403 时标记 `authFailed`，不再按 1–60s 退避重连，并清空 `active`；等待重新登录后 `start(cookie)` 重新建立订阅。网络错误/5xx 仍按原退避重连。
- 验证：`gradlew.bat --offline assembleDebug lintDebug` 成功（0 errors，54 warnings 与基线一致）；未新增主机测试（`NativeCalendarEvents` 依赖 Android Handler/HttpURLConnection）。
- 未验证：真机/模拟器 401 会话过期流程、真实服务端联调。
- 关联提交：`16793e6`。

## 2026-12-23 · 重复任务时间选择与软删除适配

- 解决的问题：设为重复任务后开始/结束时间选择器仍能选日期，与“重复任务起止同日”冲突；删除重复任务会连带丢失之前已完成的重复记录。
- 方法：
  - `NativeDateTimePicker` 新增 `showTimeOnly`：只显示小时/分钟轮，不显示日期轮和「跳至日期」，预览只显示 `HH:mm`，日期固定为传入值；非重复任务继续使用原有日期+时间/仅日期模式。
  - `NativeEventScreen` 增加重复模式：重复开关切换时动态更新选择器模式；重复时开始/结束日期固定为系列开始日（结束同日），时间字段只显示 `HH:mm` 并提示日期固定，点击只打开时间选择器；开始时间变化时自动保证结束晚于开始且同日，结束时间不晚于开始时提示并保留原值；重复时禁用并取消「起止时间使用工作时段」，避免与仅选时间冲突；全天与重复的互斥逻辑保持。非重复任务保留日期+时间选择。
  - 软删除：`CalendarProjection` 增加 `isDeleted`/`isCompleted`/`isRepeating`/`visibleInCalendar`；`NativeOutbox` 删除重复系列时本地投影写入 `deleted_at` 并保留 `repeat_completions`/`repeat_completion_notes`，同步回执为 `deleted_id` 时对重复系列同样软删除，回执带 `event` 时直接替换；非重复事件仍按原逻辑移除。`NativeDashboard` 日/周/月/议程过滤 `deleted_at`，开启「显示已完成」时保留已完成 occurrence；「今日已完成」保留已完成 occurrence（含重复系列）；`AgendaWidget`、`ReminderScheduler`、`CalendarPriority` 忽略已删除事件；详情页显示「已删除」并隐藏编辑/删除等操作；删除确认文案区分重复系列。
  - 服务端契约依赖：`PersonalEvent.deleted_at`、重复事件删除写 `deleted_at` 而非删行、snapshot 仍返回带 `deleted_at` 的事件由另一条线实现；Android 按该契约适配，本任务未做真实服务端联调。
- 验证：
  - `gradlew.bat --offline assembleDebug lintDebug`（JDK 21，`ANDROID_HOME=C:\Users\people\AppData\Local\Android\Sdk`）成功；lint 0 errors / 54 warnings / 1 hint（与基线 54 warnings / 1 hint 一致，无新增告警类型）。
  - `gradlew.bat --offline assembleDebug -PusbFixture=true` 成功。
  - 主机测试（JDK 21 + android-json 0.0.20131108.vaadin1）：`CalendarLayoutTest`、`NativeOutboxTest`、新增 `RepeatDeleteTest`、`WorkdayWindowTest`、`LocalEventParserTest` 全部通过。
- 未验证/边界：未在真机或模拟器安装运行 APK 复验重复任务时间选择器交互、软删除后的日历/今日已完成/桌面组件显示；未做真实服务端联调；旧服务端硬删除回执的端到端行为未验证（客户端按 `deleted_id` 软删除重复系列，下一次 snapshot 以服务端为准）。未提交、未推送。
- 关联提交：`0ffc744`。

## 2026-12-23 · 发布 1.4.9

- 源码提交 `ef7ce48`，Tag `android-v1.4.9-20261223-01`，版本 `1.4.9`、`versionCode 1339`。包含重复系列编辑直达/工作时段显示/圆角拖拽手柄、期限颜色与默认开始提醒、期限紧迫度图例、统一期限配色/重复任务右置、自动优先级 21–30 与桌面组件同步。
- 验证：`assembleRelease`（`-PserverOrigin=https://schedule.hunaochufang.xyz`、`-PversionCode=1339`、`-PversionName=1.4.9`）成功；zipalign + apksigner（渠道 debug 证书 `f31fe672…50e9`）；R2 上传 APK 与 `latest-arm64-v8a.json`，公网清单显示 1.4.9 / 1339，APK SHA-256 `997AA7B9…F08F` 与签名指纹核对通过。
- 清理：R2/本地移除 1337 APK，保留 1338/1339。

## 2026-12-21 · 日程期限强调色与默认提醒

- 日程卡片使用 72 / 24 / 6 / 1 小时四级低饱和暖色背景，最后一级延续到逾期，保持原优先级、位置和边线。完成、废除与重复系列使用正常配色。日历、清单、跨天选项与桌面组件复用共用规则。日历按下一阈值调度，无逐帧计算，现有分钟时间线不触发重建；回到前台或恢复、延期后重新判断。
- 新建日程默认开始时提醒，本机文本规则保留明确提前值、不提醒等指令，已有日程空提醒值保留。
- 验证：JDK17 CalendarLayoutTest、LocalEventParserTest 通过，`assembleDebug lintDebug -PusbFixture=true --offline` 成功，Redmi 独立包实测不操作情况下由 #FFF0D5 进入 #FCE4DC、默认开始提醒勾选成功。[合成数据真机验收](../app/acceptance/2026-12-21/android-deadline-reminder/README.md)。
- 本次没有触发真实通知或正式发版，桌面组件修改经过编译检查。

## 2026-12-18 · 性能监控节点映射补齐

- 解决的问题：Android 客户端请求节点与服务端 `NODE_LABELS` 不一致，`/api/mobile/v1/sync/version`、`bagu/*`、`todo-sync/*`、`snapshot`、`session`、`events/parse`、`speech/transcribe`、`workspace/*` 等请求被归入 `mobile` 或错误节点，影响性能分组与长尾定位。
- 方法：`NativePerformance.workspaceNode` 按服务端契约补齐 `/api/mobile/v1/*` 与 `/my-schedule/*` 映射；`/todo-sync/` 从 `calendar` 拆为 `todo_sync`；`/workspace/experiences/*` 区分 `draft`/`pdf`/`experience_write`；`/bagu/*` 区分列表/详情/收藏/笔记/复习；`/sync/events` 映射 `mobile_stream`，`/sync/version` 映射 `mobile_version`。
- 验证：`assembleDebug`、`lintDebug` 通过（JDK 17，Android SDK `C:\Users\people\AppData\Local\Android\Sdk`）。未做真机运行验证。
- 关联提交：`2bb5044`。

## 2026-12-18 · 联动系统闹钟

- 解决的问题：Android 端只能用自己的通知提醒，无法把日程设为手机自带时钟 App 的闹钟。
- 方法：`AndroidManifest.xml` 增加 `com.android.alarm.permission.SET_ALARM`；`NativeEventScreen` 详情页新增「设为系统闹钟」按钮（「⋯」更多菜单同步加入），调用 `AlarmClock.ACTION_SET_ALARM`，传入开始时间、标题、`EXTRA_SKIP_UI=true`，重复日程按 `repeat_weekdays` 映射 `EXTRA_DAYS`；找不到时钟 App 时回退为不跳过 UI，仍失败则提示。
- 验证：`assembleDebug -PusbFixture=true --no-daemon` 通过。真机装 `versionCode 1505` 验收包，配合合成夹具打开「合成面试 · 后端二面」，点击后系统提示「闹钟 23小时 13分钟后响铃」，系统时钟 App 出现「11:00 上午 | 合成面试 · 后端二面」且开关开启。 [验收记录](../app/acceptance/2026-12-18/android-system-alarm/README.md)
- 已知限制：重复日程的 `EXTRA_DAYS` 映射只经代码审查；未验证无时钟 App 的 ROM 回退提示。首次点击因缺少 `SET_ALARM` 权限崩溃，已补权限并复测通过。

## 2026-12-18 · 重复系列编辑与日程手柄

- 单次实例点「编辑系列」直接进入母系列表单。更多菜单保留系列详情。将「仅上班时段显示」移至主表单并与详情同名，区分起止时间预设，保留自定义时间。
- 日视图和周视图使用内缩圆角弧线。按 OKLCH 优先级配色设置手柄明度，保留触摸范围。
- 独立包 assembleDebug、lintDebug 通过（0 错误、51 警告、1 提示）。主机 CalendarLayoutTest 覆盖选中底色上各档、紧急及灰态对比度至少 4.5，WorkdayWindowTest 30 项和共享日历投影契约通过。[Redmi 真机验收](../app/acceptance/2026-12-18/android-series/README.md) 使用合成数据，未测真实上传。

## 2026-12-15 · GitHub #15 B3 登录后跨账号保存竞态（fail-closed）

- 基线 `1a60368` 经主线 rebase 到 `9351fb2`；#13–#16 初轮提交 `7dd6f91`、`13c943d`；本修复提交 `60d2da3`（`fix(android/issues): 关闭登录后跨账号保存竞态`）。
- 问题：登录成功后先 `syncSnapshot(true)`、后 `verifyPendingSave`，单线程 executor 会先用新账号快照替换 `currentSnapshot`，窗口内再点保存会按新账号快照把旧草稿入队；`verified=false` 时 `sameOwner = !verified || ...` 还是 fail-open；校验期间 cookie 被替换也仅清 pending、表单仍在，后续仍可保存进新账号。
- 方法：
  - `submitNativeAuth` 登录成功且存在 `PendingSave` 时改为先置 `pendingSaveChecking=true` 并清空内存快照，再异步校验 `/session`；校验完成前不启动 `syncSnapshot`。`writeEventRequest` 通过 `OfflineSavePolicy.saveDecision` 在 checking 时拒绝保存并提示「正在确认登录账号，请稍候再保存」；`enqueueNative` 在提交与持锁两处同样拒绝入队，覆盖优先级/待办等旁路。
  - `onPendingSaveLogin` 改为 fail-closed：`ownerConfirmed(verified, draftOwner, loginOwner)` 要求已校验且归属一致；`verified=false`、账号不匹配、校验期间 cookie 被替换/会话变更时，一律清除 `pendingSave` 与 checking、清空 `currentSnapshot`、切回 `CALENDAR_TAB`、`showNative(true)` 丢弃表单/操作，并提示无法确认账号/已放弃草稿/登录状态已变更；仅同账号校验通过才保留表单并提示再次确认保存，随后 `finishLoginSync()` 启动同步。
  - 新增 `clearPendingSave()` 统一清除 pending 与 checking；`showNative`/`showEventScreen`/`selectTab`/`showAccountScreen`/`showExperienceList`/`showExperienceHub`/`hideAuthScreen`/`clearAccountDisplay`/`requireLoginForUnsavedChange` 均走该入口；取消登录保留表单时单独将 checking 置 false，避免永久阻塞保存。
  - `OfflineSavePolicyTest` 扩充到 35 条，覆盖 checking 优先于已登录会话、`verified=false` 不匹配同账号/空草稿、未验证文案、中途会话变更文案与非表单不匹配文案。
- 验证：
  - `assembleDebug`、`assembleDebug -PusbFixture=true`、`lintDebug` 均通过；`lintDebug` 为 0 error / 51 warning / 1 hint（全部既有类型，无新增告警类型）。
  - 主机测试：`PersonalAsrPolicyTest` 48、`VoiceNoteTest` 21、`SyncStatusTest` 45、`OfflineSavePolicyTest` 35、既有 `NativeOutboxTest` 全部通过。
  - 干净工作树 `60d2da3` 构建验收包（`-PusbFixture=true -PmockPersonalAsr=true -PmockPersonalGlm=true`）：versionCode 1501、versionName `1.4.0-alpha4.501-60d2da3.20261215231755`、SHA-256 `A8608E10C65DDF0F153472F2688FE584ABFD0F37A2F70052F35C73F84AC52EDD`。夹具新增 `session=slow|fail` 模式。设备实测（Redmi 23124RN87C，合成账号 A/B）：`session=slow` 登录 B 后立即保存被拦截（log `save blocked: pending owner check in progress, queued=false`，`calendar_sync=0`）；校验返回 B 后 `post-login owner mismatch: draft dropped, not queued`，表单丢弃回日历、`calendar_sync=0`；`session=fail` 时弹「无法确认登录账号…当前草稿已放弃…」、`post-login owner unverified`、`calendar_sync=0`；同账号 `session=slow` 校验期间保存被拦截，校验通过后保留表单、`calendar_sync=0`，再次保存才 200。新增截图 42–48，并重拍 24 显示构建 D 版本。
  - 文档一致性更正：早先 README/manifest 把全部截图记为 `1.4.0-alpha4.493-…224729 / B504…`，实际 01–41 来自 22:21/22:34:51/22:47:29 三个基于未提交工作树 `1a60368` 的 1493 构建（24 曾显示 `…223451`）。已更新 README/manifest 的 `builds`/`screenshots_by_build`，24 与 42–48 来自干净构建 D；旧构建 APK 未保留，不再声称统一 SHA。验收后卸载 `.acceptance`、移除 `adb reverse`、清理 `/sdcard` 与 `/data/local/tmp` 临时文件。
- 未验证/边界：校验期间 cookie 被替换与非表单 fail-closed 分支未在设备精确注入，由纯策略测试与代码路径覆盖；表单场景与同账号/跨账号/校验失败已在设备验证。旧截图（01–41）为修复前构建，画面不显示版本号（旧 24 已重拍）；B3 行为以构建 D 的 42–48 为准。详见 [验收记录](../app/acceptance/2026-12-15/android-issues-13-16/README.md)。

## 2026-12-15 · GitHub #13–#16 语音冷却、同步面板、会话过期与语音备注

- 基线 `1a60368`；初轮修复/验收记录提交 `7dd6f91`、`13c943d`（rebase 后 SHA）；B3 竞态修复与文档一致性更正见顶部 `60d2da3` 记录。
- 解决的问题与做法：
  - **#13 个人直连 ASR 冷却**：`NativeGlmVoice.transcribe` 改为返回 `PersonalAsrPolicy.Outcome`，区分成功/失败/取消/无效输入；HTTP 非 200、超时、空结果触发 `markPersonalAsrFailure`（30 分钟），取消、无效/超长 PCM、无 Key/无效 Key 不触发。`MainActivity` 抽出 `voicePlan` 与 `handleCapturedPcm` 供真实录音与验收夹具共用；设置页说明改为「HTTP 错误、超时或空结果」触发冷却、取消/无效/超长不触发、更新或移除 Key 可立即重试；账号页个人 Key 状态显示「冷却中」。
  - **#14 同步状态**：新增纯逻辑 `SyncStatus` 与 `OfflineStore` 同步标记；账号页同步区分「日程与待办」和「八股收藏」，状态覆盖无快照/无待提交/待同步/失败/已确认；`showPendingChanges` 合并收藏队列并按 `NativeBaguStore.BATCH` 给出 50 条分页提示；后台调度文案改为尽力而为、可能延迟或合并、打开应用/立即同步可补传；同步完成后原地刷新面板。退出/清缓存/跨账号时一并清理收藏队列与同步标记。
  - **#15 离线与过期**：`displayOffline` 区分有会话（可入队）与会话过期（只读缓存），新增只读横幅与账号页只读说明；保存入口在无会话时弹出「登录已过期，当前修改尚未保存」并记录 `PendingSave`（表单/操作、按钮标签、原属账号），不自动入队；取消登录保留表单；同账号登录后提示再次确认保存且不自动入队；跨账号登录丢弃旧草稿并切回日历，不写入新账号；`displayOffline` 与缓存态同步失败日志/提示均使用准确文案，不再出现过期却承诺「联网后同步」。
  - **#16 语音备注**：新增纯逻辑 `VoiceNote`；快速记录增加默认不勾选的「将语音原文附到备注并同步」及说明，`setTranscript` 时显示；预览卡明确提示原文是否已附到备注；本机规则与云端解析均用 `VoiceNote.compose` 保留解析备注、仅勾选时追加 `[语音识别结果]：`；手动填写改为带入校对后的输入文本（可再附带原文）；取消/返回不写入。
  - 新增纯 Java helper：`PersonalKey`、`PersonalAsrPolicy`、`VoiceNote`、`SyncStatus`、`OfflineSavePolicy`；主机测试 `PersonalAsrPolicyTest` 48、`VoiceNoteTest` 21、`SyncStatusTest` 45、`OfflineSavePolicyTest` 21→35 条（B3 扩充）及既有 `NativeOutboxTest` 通过（JDK 21 + android-json 0.0.20131108.vaadin1）。
- 验证：
  - `gradlew.bat --offline assembleDebug`、`assembleDebug -PusbFixture=true`、`lintDebug` 均通过；`lintDebug` 与 `lintDebug -PusbFixture=true` 均为 0 error / 51 warning / 1 hint（52 项，全部既有类型；新增 6 个纯 Java 文件无 lint 项；与基线记录的 0 error / 52 warning / 1 note 相比无新增告警类型）。
  - 初轮验收使用基于未提交工作树 `1a60368` 的 1493 构建（22:21 / 22:34:51 / 22:47:29 三次；旧构建 APK 未保留，24 曾显示 `…223451`，39–41 对应 SHA `B504E4EE…`），配合 `android/tests/issues_13_16_fixture.py`（合成 API `8878` + 合成 ASR/GLM `8879`）。Redmi 23124RN87C（设备序列号已脱敏，Android 13）完成 46 条断言 / 40 张截图：`#13` 503/空结果/超时均写入冷却并拦截下一句、取消不冷却、更新 Key 后恢复直连；`#14` 仅收藏待同步、收藏失败/已确认、日程失败/重试、无快照、51 条溢出与 50 条分页；`#15` 断网入队自动补传、过期只读、保存拦截、取消登录保留表单、同账号登录不自动入队且再次确认保存、跨账号丢弃草稿、手建入口文案；`#16` 默认不附带、勾选附带、备注中删除、手填带入校对文本（可附带原文）、本机与云端解析保留解析备注、取消不写入。B3 修复后以干净提交 `60d2da3` 构建 1501（`1.4.0-alpha4.501-60d2da3.20261215231755`，SHA-256 `A8608E10…`）补充 42–48、重拍 24，合计 52 条断言 / 47 张截图；构建与截图归属见 README/manifest 的 `builds`。证据见 [验收记录](../app/acceptance/2026-12-15/android-issues-13-16/README.md)。
  - 验收使用合成账号/会话/Key/文本/1 秒合成 PCM，所有个人 ASR 与个人 GLM 请求均指向本机模拟服务；未使用真实账号、真人录音或付费服务。验收后卸载 `.acceptance` 包、移除 `adb reverse`、恢复设备状态，正式包未改动。
- 未验证/已知边界：30 分钟自然到期未在设备等待（主机测试覆盖边界）；超长/无效 Key 预检仅主机测试；系统 JobScheduler 调度延迟/重启/Doze 补偿未等待验证，设备验证了前台重试与手动立即同步；设置对话框因 `FLAG_SECURE` 无法截图，说明文字以 uiautomator 文本断言为准；#14 无快照状态由调试夹具暂停后台同步后渲染（否则后台同步会先恢复缓存快照）；未验证真实服务端最终保存语义。

## 2026-12-15 · 工作时间外选择时间自动取消仅工作时间显示

- 问题：日程编辑器主动选择账号工作时段外的开始或结束时间（含跨午夜）时，“仅工作时间显示”仍保持勾选，保存后事件会被裁剪或隐藏；快速记录/邀请解析的新草稿也可能带着 `workday_only=true` 进入表单。
- 方法：新增纯静态规则 `WorkdayWindow.shouldClear`，把起止换算到 `CalendarProjection.DISPLAY_ZONE` 后比较工作时段，任一端严格越界即取消；边界保留，全天/仅日期/未勾选不触发。`NativeEventScreen` 在日期时间选择（含新日程自动补结束时间）、切换使用工作时段/全天/重复日期导致时间变化后评估；`showInterpreted`/`applyParsed` 的新表单打开时评估，既有日程编辑、离线草稿、普通新建/待安排保持原状态；不自动重新勾选。`applyParsed` 同时重置 `dateOnly`，避免先切仅日期再解析时跳过判断。
- 验证：`gradlew.bat --offline assembleDebug`、`assembleDebug -PusbFixture=true`、`lintDebug` 均通过（lint 0 error / 52 warning / 1 note）；JDK 17 + android-json 主机测试 `WorkdayWindowTest` 30 条通过；Redmi 23124RN87C 上仅安装 `.acceptance` 调试包，用合成夹具完成 32 条 uiautomator 断言与 21 张截图，见 [验收记录](../app/acceptance/2026-12-15/android-workday-only/README.md)。未登录、未点保存、未写业务数据；未用真实账号验证云端 `events/parse`/`events/interpret`。
- 已知边界：日历时间轴拖动改期与「延期」（`rescheduleEvent` / `chooseDeadline`）不经过编辑表单，未改动其 `workday_only` 保持逻辑。

## 2026-12-12 · 偶发闪退风险修复（线程池、后台弹窗、PDF 预览）

- 解决的问题：`onDestroy` 关闭 `executor`/`localWrites`/`voiceNetwork` 后，排队中的任务仍会再次 `execute`，抛 `RejectedExecutionException` 崩主线程；后台线程 `runOnUiThread` 弹窗没有销毁判断，Activity 已销毁时 `AlertDialog.show()` 抛 `BadTokenException`；PDF 翻页按 2400px 宽分配 ARGB_8888 位图，长页或低内存设备直接 OOM；`difficultyLabel(null)` 的 `switch` 在 Java 17 下 NPE；`OffsetDateTime.parse` 遇到异常 `start_at` 抛 `DateTimeParseException` 崩主线程；日历拖动中后台刷新重建视图，`draggingToday`/`drag` 状态残留导致手势永久失效或误提交；保存资料失败后按钮永久禁用；`requestPinAppWidget` 与 `JobScheduler.schedule` 只捕获了过窄的异常类型。
- 方法：
  - `MainActivity` 新增 `submit(Executor, Runnable)` 统一包装，捕获 `RejectedExecutionException`；`enqueueNative`、`pushNativeChanges`、`changePending`、`clearLocalData`、`saveBaguFavorite` 及两处「清除旧缓存」按钮改用 `submit`。`NativeExperienceHub` 新增同名私有 `submit(Runnable)` 包装传入的 `writer`（即 `localWrites`），草稿读取、保存、删除三处改用它。
  - `flushNative`（账号已切换）、`syncSnapshot`（上一个账号仍有未同步修改）、`syncSnapshot`（提醒可能延迟）三处 `runOnUiThread` 的 runnable 首行加 `if (isFinishing() || isDestroyed()) return;`。
  - `NativeExportScreen.renderPage` 增加 `catch (OutOfMemoryError)`，提示「导出文件过大，无法预览」并保留 `finally { page.close(); }`；位图宽度上限 2400 → 1600。
  - `NativeBaguPlaza.difficultyLabel` 首行加 `if (value == null) return "";`；`MainActivity.sendCalendarCommand` 的 `OffsetDateTime.parse` 包 `DateTimeParseException`，失败只跳过定位。
  - `NativeDashboard.renderContents` 开头 `if (drag != null) finishDrag(false);` 并 `draggingToday = false;`，后台刷新取消进行中的拖动而不是提交。
  - `NativeAccountScreen.Actions.saveProfile` 增加 `Consumer<String> failed` 参数，失败时恢复 `save.setEnabled(true)` 并 toast；`MainActivity` 的实现在未登录或 `workspaceBusy` 时直接回调失败，避免回调不触发导致按钮一直禁用。
  - `LauncherEntries.pinAgenda` 的 `catch (IllegalStateException)` 放宽为 `RuntimeException`；`SyncJobService.schedule` 改为返回 `boolean`，整体 `try/catch (RuntimeException)` 并 `Log.w`。
- 验证：`assembleDebug -PemulatorFixture=true`、`lintDebug -PemulatorFixture=true` 通过（lint 53 条，均为既有类型，无新增告警类型）。模拟器 `emulator-5580` 装 `app-debug.apk`（包名 `xyz.hunaochufang.awesomeinterview.acceptance`）后启动、返回、再启动两轮，`logcat -b crash -d` 为空，进程存活；日历页、我的页、面经页、八股广场均正常渲染；我的页点「保存设置」后按钮先禁用、请求失败后恢复可点（失败回调生效）。
- 已知限制：真机（设备序列号已脱敏）本轮开始时未连接（安装时已重新出现，但按任务要求只在模拟器验证）；PDF 导出预览的 OOM 分支、日历拖动中刷新、账号切换弹窗、`JobScheduler` 失败分支均只经代码审查，未构造对应场景实测；`MainActivity` 其余 `executor.execute` 调用点（如 `syncSnapshot`、`workspaceRequest`、`baguRequest`）本轮未纳入统一包装，销毁后仍存在同类风险。

## 2026-12-11 · 八股随机浏览及离线收藏

- 每次打开八股广场生成本轮随机种子，搜索与分页沿用该种子。先显示已缓存的题卡，联网后刷新。下一批加载中禁用翻页按钮，服务端确认结束时显示最后一张。
- 「我的收藏」单独查询并合入本机收藏变化。按账号持久化收藏目标，批量提交与重试；只移除已确认且期间未再修改的操作。题卡缓存有大小上限，可通过本机缓存清理入口清除。
- 题卡优先展示具体技术和主题，难度独立显示。独立包名 Debug APK 已构建。

## 2026-12-11 · 原生八股广场（记忆卡片）

- 解决的问题：服务端 `c45a1a5` 已经提供八股广场移动 API 与复习调度，但 Android 只有面经广场，八股内容在手机上无处可看；用户要的是一问一答的记忆卡片，并要为后续艾宾浩斯遗忘曲线留出复习字段。
- 方法：
  - 新增 `NativeBaguPlaza`：正面分类/难度/技术栈标签、收藏按钮、进度和问题，轻点用 90° 旋转动画翻到反面；反面按答案要点（必答/补充）、参考答案、常见错误、追问方向、笔记分区展示，内容可滚动，顶部固定标题栏 + 底栏「‹ 回到问题」。
  - 底部「上一张 / 下一张」翻卡（首尾禁用，满 20 张后按 `offset` 追加下一页）；「收藏」调 `POST /api/mobile/v1/bagu/{card_id}/annotation`，「记住了 / 没记住」调 `.../review`（`good` / `again`），成功后翻回正面并显示 `review_count`、`next_review_at`、`interval_days`，作为艾宾浩斯排期预留。
  - 筛选行：关键词输入框 + 「搜索」按钮（键盘搜索键同样生效）+ 技术栈胶囊（全部 + 已加载卡片出现过的技术栈），分别对应接口的 `q` 与 `technology`。
  - `NativeExperienceHub` 顶部导航扩到 4 项（逛面经广场 / 逛八股广场 / 新建面经 / 草稿箱）。4 项在 360dp、1.3 倍字体下放不下一行，导航改为可横向滚动，只有当前项被挤出可视区时才滚动；`goBack` 在卡片反面先翻回正面、再回面经广场；八股广场占满底部操作区，浮动语音按钮在这一页隐藏（新增 `Actions.screenChanged` 通知 Activity 刷新）。
  - `MainActivity` 新增 `loadBaguPage`（GET，复用 `readNativeJson` 的 Cookie/过期处理）与 `baguRequest`（POST，复用 `workspaceRequest` 的 CSRF、错误映射和会话过期分支，但不占用面经的 `workspaceBusy` 闸门，收藏和复习可以连续点）。
  - 空状态、失败重试、已保留当前卡片的 toast；接口返回空列表且无筛选时，debug 验收包用打包进 assets 的 `tests/fixtures/bagu_cards_v1.json` 第一张卡兜底并标注「本机合成卡片 · 仅用于界面验收」，正式包直接空状态。
  - `android/tests/ui_refresh_fixture.py` 新增八股接口与 `--bagu cards|empty|error` 开关，用合成卡片验证列表、空列表兜底和 503 失败重试。
- 验证：`assembleDebug -PusbFixture=true`、`lintDebug -PusbFixture=true` 通过（lint 49 条，新增 1 条 `ViewConstructor`，与其它自绘 View 同类，无新增告警类型）。Redmi 13C 5G 真机装 `versionCode 1444` 验收包（基线 `27968e3`），配合 `127.0.0.1:8878` 合成夹具验证：4 项导航在 1.0 倍字体下不裁切、1.3 倍字体下滚动并自动露出当前项；卡片正反面翻转、答案要点与常见错误/追问方向滚动；收藏后按钮变「已收藏」且进度显示已收藏 1；「记住了」返回「已复习 1 次 · 下次复习 12月15日 18:00 · 间隔 4 天」；上一张/下一张与首尾禁用；MySQL 技术栈筛选与 `AOF` 关键词筛选；筛选空结果 + 清空筛选；`--bagu empty` 时显示本机兜底卡与提示条；`--bagu error` 时显示「暂时无法加载 + 重试」，恢复后重试成功；返回键先翻回正面再回面经广场。 [验收记录](../app/acceptance/2026-12-11/android-bagu-plaza/README.md)
- 已知限制：只连合成夹具，未接真实服务端八股数据；真实分页（`total > 20`）、超长答案与空 `answer_points` 只经代码审查；加载中状态未单独留截图；平板/横屏未复验；艾宾浩斯排期尚未接入。

## 2026-12-11 · 我的页、详情页、长按拖动与风格统一

- 解决的问题：我的页「日历与入口」混入快速记录、桌面组件点不开也无法配置、日历选项是列表弹窗、面试入口位置不对；圆角与开关样式不统一；退出登录不是红色且暴露服务端地址；日程详情编辑按钮随内容滚动、样式生硬；日历不支持长按拖动改时间/优先级。
- 方法：
  - 我的页删除「快速记录」；「面试」独立分组；「日历选项」改为底部 sheet + 行式 Switch 并持久化；新增 `AgendaWidgetConfig` 应用内组件配置，pin 失败给出指引；行右侧显示组件状态。
  - 圆角收敛为卡片 16 / 按钮 12 / sheet 16；可开关项统一 Switch；退出登录用 `NativeButtons.Role.DANGER` 红色底纹；「关于」去掉 `BuildConfig.SERVER_ORIGIN`。
  - 详情页编辑/更多改为固定 header，标题置顶，时间/状态/备注卡片重排。
  - 日视图长按卡片进入拖动：纵向改时间（5 分钟对齐）、横向改优先级（1–20），松手写入 outbox 并提示「已保存到本机，等待同步」。
- 验证：`assembleDebug -PusbFixture=true`、`lintDebug -PusbFixture=true` 通过。真机装 `versionCode 1441` 验收包，配合合成夹具验证我的页分组与开关、日历选项 sheet、组件配置、详情固定 header、拖动后时间从 14:00–15:00 变为 14:45–15:45 并提示已保存。 [验收记录](../app/acceptance/2026-12-11/android-ui-refresh-2/README.md)
- 已知限制：只连合成夹具；桌面组件在真实 launcher 的 pin/配置跳转未逐一验证；平板/横屏未复验。

## 2026-12-11 · 界面刷新：全屏登录页、去顶栏、浮动语音、行式开关

- 解决的问题：登录是一个只有两个输入框的小弹窗，没有记住账号密码；顶部「Awesome Schedule」横条占掉一整行，配置入口藏在「更多」里；只有日历主屏有语音入口，面经和我的页要记日程得先切回日历；「我的」是一堆按钮，开关类配置和跳转项混在一起。
- 方法：
  - 新增 `NativeAuthScreen`：整页登录（品牌行、30sp 标题与副标题、带可见标签的账号/密码框、大号主按钮、注册与忘记密码、底部协议说明），登录/注册/找回/重置四种模式共用一页，左上角返回箭头，打开时隐藏底部导航与语音入口。
  - 新增 `NativeCredentialStore`：勾选「记住账号密码」后用现有 AndroidKeyStore AES-GCM 加密写入 `noBackupFilesDir/login-<账号 SHA-256>.bin`，`SharedPreferences` 只存账号名；保存时删除其它账号的文件，不勾选登录即清除。`OfflineStore` 增加 `saveEncryptedFile/loadEncryptedFile` 复用同一把 Keystore 密钥。登录仍走原 `authForm("/auth/login", ...)` 表单流程，服务端契约未改。
  - 删除 `onCreate` 里的顶栏（品牌、麦克风、更多菜单），「更多」的入口并入「我的 → 日历与入口」与「同步」两组；状态栏颜色随页面切换；「日程表」标签在日历页再点一次回到今天，替代原品牌按钮。
  - `NativeVoiceButton` 增加 `(area, capture, keyPrefix, defaultX, defaultY)` 构造，面经与我的页新增一个默认左下、可拖动、按 `voice_fab_x/voice_fab_y` 持久化的 52dp 浮动按钮，点击开快速记录、按住走同一套 `NativeVoiceCapture`，录音时隐藏按钮与底部导航。
  - `NativeAccountScreen` 重写为分组卡片：个人资料、提醒、模型与解析、日历与入口、同步、关于、账号；可开关项（日程提醒、云端语音识别、云端 GLM 解析）用右侧 Switch，跳转项用右侧箭头，行间 1dp 内缩分隔线。`ReminderScheduler` 新增全局 `enabled/setEnabled`（独立 `reminder-options` 偏好，清缓存不重置），关闭时 `cancelAll` 且不再排期。
- 验证：`assembleDebug -PusbFixture=true`、`lintDebug -PusbFixture=true` 通过（lint 48 条告警均为既有类型，新增文件无新增告警）。Redmi 13C 5G 真机装 `versionCode 1437` 验收包，配合 `127.0.0.1:8878` 合成夹具：登录后生成 91 字节 `login-*.bin` 且偏好只含账号名；退出后重开登录页自动填入并勾选，取消勾选再登录后文件与记录被删除；日历无顶栏且不被状态栏遮挡；面经与我的页浮动按钮默认左下、拖动后写入 `voice_fab_x=0.846/voice_fab_y=0.615` 并在切页与重启后保持，按住出现录音浮层；「我的」开关切换写入 `reminder-options.xml` 并提示；1.3 倍字体下登录页与「我的」可滚动不裁切。最终源码构建 `versionCode 1438` 已装机复验启动与日历。 [验收记录](../app/acceptance/2026-12-11/android-ui-refresh/README.md)
- 已知限制：只连合成夹具，未验证真实服务端的注册、找回密码与重置密码邮件流程；多账号交替登录时旧密码文件的清理、关闭提醒后系统闹钟全部取消均只经代码审查；未在平板或横屏复验新登录页与「我的」。

## 2026-12-10 · 发布 1.4.1

- 关联提交 `68c91f7`，Tag `android-v1.4.1-20261210-01`。版本 `1.4.1`、`versionCode 1331`，ARM64，沿用渠道 debug 证书。
- 发布前渠道停在 `1.4.0-alpha7.1330`（2026-12-09），手机上的验收包 `1428` 包名带 `.acceptance`，既高于渠道版本又匹配不上清单包名，所以一直检测不到更新。
- 公网清单与 APK 已上传并匿名校验；真机安装 1.4.1 后「关于」显示「当前已是最新版本」。生产服务当前 503 维护中，登录待恢复后复验。

## 2026-12-10 · 离线优先：会话过期保留缓存、离线查看免锁屏

- 解决的问题：服务端返回 401 时 `expireSession()` 走 `signOutLocal()`，把本机日程物理删除并清 Cookie，用户被踢回「我的 → 尚未登录」，离线日程再也看不到；断网时 `offerOffline()` 要求 `KeyguardManager.isDeviceSecure()`，没设锁屏的设备直接显示「本机未设置锁屏，离线内容暂不可查看」；冷启动只有存在 `schedule_session` Cookie 才同步，否则渲染示例日历，从不主动读本机缓存。
- 方法：
  - `signOutLocal()` 拆成 `clearSessionState()`（停同步、清 retry 回调、清内存快照与账号显示、`removeAllCookies` 后 `flush()`）和 `clearLocalData()`（`ReminderScheduler.cancelAll` + `OfflineStore.clear`，整体 try/catch 并 `Log.w`）。用户主动退出登录仍两者都做。
  - `expireSession()` 只调 `clearSessionState()`；`OfflineStore.hasData(this)` 为真时 `displayOffline()` 并提示「登录已过期，正在离线查看；重新登录后可同步」，否则回到登录态。
  - `offerOffline()` 去掉锁屏检查与 `createConfirmDeviceCredentialIntent`，直接 `displayOffline()`；`UNLOCK_REQUEST` 回调保留但不再依赖。
  - `onCreate` 与 `retryConnection()` 在没有会话时优先读本机缓存，其次才回落到示例日历或登录页。
  - `OfflineStore.hasData(Context)` 只判断快照文件与 `user_id`，不抛异常。
  - 闪退加固：新增 `CrashLog`（未捕获异常写 `files/crash-<yyyyMMdd-HHmmss>.txt` 后交回原处理器）与 `AwesomeApplication`；`onDestroy` 补 `removeCallbacksAndMessages(null)` 与 `SyncBridge.clear()`；`syncSnapshot`/`selectTab` 入口加 `isDestroyed()` 判断；`OfflineStore.clear` 调用点全部包 try/catch；`NativeExportScreen` 捕获 `OutOfMemoryError` 并把预览位图高度限制在 4096px；`ReminderReceiver.onReceive` 整体 try/catch；`LocalSpeechRecognizer.close()` 幂等且提交前判断池状态；`NativeCalendarEvents` 加 `closed` 标志，`start/stop/reconnect` 在关闭后直接返回。
- 验证：`assembleDebug -PusbFixture=true`、`lintDebug -PusbFixture=true` 通过（lint 仅既有告警）。Redmi 13C 5G 真机装 `versionCode 1432` 验收包，配合 `127.0.0.1:8878` 合成夹具验证：登录后生成 `private_snapshot.bin`；夹具切 `expired` 返回 401 后仍显示离线日历、快照文件仍在、无锁屏提示；清掉会话后冷启动直接显示离线日历；旋转 3 次、退出登录均无闪退，`adb logcat -b crash -d` 无 FATAL；`am crash` 主动触发崩溃确认 `CrashLog` 落盘且原处理器仍输出 FATAL。 [验收记录](../app/acceptance/2026-12-10/android-offline-first/README.md)
- 已知限制：仅用合成夹具验证，未接真实服务端与真实账号；PDF 导出 OOM 上限、提醒广播兜底、语音识别重复关闭等加固项只经编译与代码审查，未构造实际触发路径；多账号切换与待同步队列上行未回归。

## 2026-12-10 · USB 真机备注图片

- USB 读取的 Redmi 13C 5G 现装包为 `1.4.0-alpha7.1330`，其中没有备注图片渲染组件。另行安装从 `2aa6d24` 构建、带独立包名的验收版。
- 使用隔离 FastAPI、PostgreSQL 和合成账号上传图片并保存日程。真机和模拟器的预览及详情均显示图片。真机构建 `assembleDebug` 和 `lintDebug` 通过。 [验收记录](../app/acceptance/2026-12-10/android-note-image-real-backend/README.md)

## 2026-12-10 · 前台日历变更通知

- 前台登录后订阅同源日历通知，用现有快照接口补齐变更。成功保存后记下版本，重连时跳过已应用的版本。退出前台时关闭连接，后台继续由 JobScheduler 补偿。连接健康时，Job 跳过重复读取并保留待提交操作的重试。
- 语音确认继续走本机持久化后立即上行的共用流程。失败命令保留在「待同步修改」，同账号可继续接收其他端的日历更新。
- JDK 21 下 `assembleDebug lintDebug -PemulatorFixture=true` 通过。Android 10 模拟器配合合成服务验证了前台变更、重连去重、健康连接下跳过定时补偿读取、503 重试、409 后失败记录保留、切到后台断流及恢复前台自动补齐。构建为验收 APK。

## 2026-12-09 · 显示跨端同步的备注图片

- 日历预览和日程详情显示备注文字间的同源授权图片，加载失败时可重试。编辑继续保留同一图片标记，账号切换和页面退出会丢弃旧请求结果。
- 独立包名 Debug 构建、lint、模拟器登录与失败重试、预览和详情回归通过。 [验收记录](../app/acceptance/2026-12-09/android-note-images/README.md)

## 2026-12-09 · 主线整合前 Android 验收

- 截图脚本按实际 APK 的应用 ID 启动调试页面，按包内元数据记录版本；可选用独立包名的模拟器验收包。
- assembleDebug、lintDebug、主机日历布局检查及模拟器共享日历契约通过。Android 相关服务端用例 104 项通过。已核对五张合成数据截图。 [模拟器验收](../app/acceptance/2026-12-09/android-mainline/README.md)

## 2026-12-09 — 远端分支自查与 Android 分支整理

- 关联提交：`3e093ee` 分支整理
- 解决的问题：远端保留了旧 Android 开发分支 `codex/android-native-pages`，Android 没有固定开发分支。
- 方法：
  - 确认 `codex/android-native-pages` 相对当前 Android 头没有独有提交后，删除远端分支。
  - 创建并推送 `feat/Android` 作为 Android 固定开发分支；旧的本地开发分支只保留在本地。
  - 不动 `feat/Web`、`main` 和 Windows 分支；Windows 分支由 Windows 维护者创建。
- 验证：`git ls-remote --heads origin` 只剩 `main`、`feat/Android`、`feat/Web`；Android 端继续只维护本日志和 Android 文档。

## 2026-12-09 — 拆分 ASR 与文字解析设置

- 关联提交：`fc16755`
- 解决的问题：设置里用「日程解析 GLM」统称语音和文字两步，用户无法判断 ASR 是否走云端，也容易把文字解析的共享 GLM 与 `api.do.top` 简历模型混淆。
- 方法：
  - 「模型与解析」拆成「语音转文字 ASR」和「文字转日程」两个独立区块。
  - 新增 `glm-options/asr-cloud`（默认开启）：关闭后语音直接走本机 Zipformer；开启时才尝试共享百度 ASR 或个人 Key 直连智谱。
  - ASR 失败/冷却仍回退本机；文字解析仍默认本机 JioNLP 规则，云端 GLM 是单独开关。
  - 个人 GLM Key 说明改为“语音和文字解析共用”，不再暗示它只服务日程解析。
- 验证：模拟器截图确认文案与两个开关；Android build/lint。

## 2026-12-09 — Android 文档、开发日志与三端日志规则

- 关联提交：`8247dc2`
- 解决的问题：Android 最近功能散落在提交和验收目录里，缺少可追溯的开发记录；仓库没有三端分治的日志约定。
- 方法：
  - 在 `AGENTS.md` 增加“重要规则：三端开发日志”，固定 `logs/android.md`、`logs/web.md`、`logs/windows.md`，要求每次修改记录功能点、方法、验证。
  - 新建本日志，补齐 12 月 2 日以来的 Android 功能、修复、验收和已知限制。
  - 更新 `android/README.md`：解析模式、个人 GLM Key、语音直连与回退、缓存清理、JobScheduler 同步。
  - 更新 `android/DESIGN.md`：详情页卡片、快速记录、解析模式、圆角弹窗规范。
- 验证：文档链接检查；Android README/DESIGN 与当前源码一致；本次仅提交 Android 文档和共享规则。

## 2026-12-09 — “这周每天”改为普通多日任务

- 关联提交：`b36b1ac`
- 解决的问题：用户说“这周每天都使用 claude 润色开题报告”，旧解析把它当重复日程直接拒绝；实际需求是一个跨本周的长期任务。
- 方法：
  - `app/service/schedule_nlp/parser.py` 增加 `_LONG_RANGE`，只对“这周/本周/这个月每天”放行，不再触发 `recurring_event`。
  - `temporal.py` 直接生成多日区间：本周按周一到下周一，本月按当月 1 日到下月 1 日。
  - 无具体时刻时建全天任务；有“19 点到 20 点”时建“本周一 19:00 → 本周日 20:00”的单条多日任务。
  - 清理标题里的“这周每天都”，写入 `long_task` warning，方便客户端提示这是长期任务。
- 验证：新增 3 条 `schedule_nlp` 用例；解析器测试 54 passed，全量 588 passed。

## 2026-12-09 — 解析模式、详情页与快速记录 UI

- 关联提交：`430c3f4`、`162f5ec`
- 用户问题：
  - 共享 GLM 每次都回退，仍要等云端；
  - 快速记录/详情页视觉生硬，用户不知道当前走哪种解析；
  - 缺少“本机或云端”的选择。
- 方法：
  - `NativeGlmSettings.usesCloudParser()` / `setUsesCloudParser()` 保存 `glm-options/parser-cloud`，默认关闭。
  - `MainActivity.interpretText()` 本机模式跳过个人 GLM，并发送 `X-Awesome-Parser: rules`；只有云端模式才请求共享 GLM、才显示回退提示。
  - 「我的 → 模型与解析」增加开关，明确“共享 Key 可能 10 秒以上”；快速记录显示当前模式。
  - `NativeEventScreen.renderDetail()` 改为时间卡、状态卡、备注/地点卡和小标签，完成按钮改为圆角 Tonal。
  - 日视图翻页动画从 180/240ms 缩到 90/120ms。
- 验证：Android `assembleDebug`、`lintDebug`；真机/模拟器截图；`app/acceptance/2026-12-02/android-ui-polish/`。

## 2026-12-04 — 共享 GLM 恢复与语音直连冷却

- 关联提交：`6a11e9e`
- 用户问题：共享 GLM 一直回退；个人语音 Key 失败后仍反复尝试直连。
- 方法：
  - `GLM-4.7-Flash` 在当前账号返回 500/超时，改为 `glm-4.5-flash`。
  - `glm_fast_timeout_seconds` 默认从 1.5 秒提高到 8 秒。
  - 个人语音直连失败一次后写入 30 分钟冷却；冷却期内直接走本机 Zipformer，不请求智谱。更新 Key 清除冷却。
  - 共享 Key 的语音仍经应用服务器转发；只有个人 Key 才从手机直连。
- 验证：本机共享解析从 `fallback=timeout` 变为 `engine=llm`；服务端测试通过；真机验证直连失败回退（模拟接口）。

## 2026-12-04 — 本地缓存清理与更快的日视图翻页

- 关联提交：`c507ebf`
- 用户问题：需要清理本地过期数据；日视图翻页动画卡顿。
- 方法：
  - 「我的 → 同步」新增「清空本机缓存」：确认后取消提醒、清 `OfflineStore`、清 `cacheDir`、清性能样本，保留登录态和个人 GLM Key；有待同步修改时明确提示会丢弃。
  - 清空后重拉快照并回到主页。
  - 翻页整页滑动动画时长减半。
- 验证：Android build/lint；真机/模拟器 UI；缓存清理后自动同步。

## 2026-12-02 — 无通知后台同步

- 关联提交：`3aebdfe`
- 用户问题：状态栏一直显示每分钟更新的前台服务通知。
- 方法：删除 `SyncService` 前台服务，改 `SyncJobService`（`JobScheduler`，约 60 秒最小延迟、无通知）；登录后调度、退出/过期取消。系统可能合并/延迟任务；Activity 退到后台立即同步兜底。
- 验证：真机确认无持续通知；build/lint；文档同步更新。

## 2026-12-02 — 个人 GLM Key 与回退提示

- 关联提交：`ab12974`、`f07b39c`，验收 `app/acceptance/2026-12-02/android-glm-personal-key/`
- 用户问题：共享 GLM 并发有限；希望用自己的 Key 提升解析质量，且 Key 不上传服务端。
- 方法：
  - 「我的」独立页新增个人 GLM Key：教程、加密保存到 `noBackupFilesDir`、按账号隔离、可删除。
  - 服务端回退时短提示，引导配置个人 Key。
  - 个人 GLM 只合并 `event_type/position/note`，时间仍由服务端规则校验；关闭 thinking。
- 验证：真机 Xiaomi 23124RN87C 验收 5 张截图；服务端解析测试。

## 2026-12-04 — 个人 Key 语音直连

- 关联提交：`e6663ce`
- 用户问题：希望语音也走个人 Key，减少共享 Key 排队。
- 方法：新增 `NativeGlmVoice`，手机将录音直接发智谱 ASR；失败回退本机 Zipformer；默认关闭，需在个人 Key 设置中主动开启。
- 验证：真机模拟接口验证直传与回退；未接入服务端短期凭证。

## 2026-12-07–08 — 日历与桌面组件近期改进

- 关联提交：`5bc3763`、`76a0446`、`0cdd092`、`dc32036`、`0cd590c`、`c31c6e7`、`318f342`
- 内容：周视图更紧凑、全天事项移到日期下方、重叠日程显示标题、日视图当前时间线/自动滚动、三种高度的日程组件、应用内更新说明展示。
- 验证：USB/模拟器截图，验收目录 `app/acceptance/2026-12-08/`。

## 维护约定

- 每个 Android 功能/修复/验收完成后，在本文件顶部追加记录。
- 记录至少包含：日期、关联提交或版本、用户问题、关键方法、验证方式和截图/验收目录。
- 只改 Android 相关文档和本日志；Web、Windows 日志由各自维护者负责。
- 构建和验收命令见 [android/README.md](../android/README.md)；页面截图放在 `app/acceptance/YYYY-MM-DD/`。

## 2026-12-12 · #9 Android 离线编辑基线

- 基线 059ceaf。日程表单与拖动改期保留原始可编辑字段，随 edit 发送 base_event，草稿恢复继续沿用原基线。原有六档提醒保持可回写，空备注显式保留。历史队列没有基线时沿用旧请求。412 保留失败草稿并提示冲突，不提供确认重叠选项。
- JDK 21 下 gradlew.bat --offline assembleDebug lintDebug -PemulatorFixture=true 通过，lint 0 错误、51 警告、1 提示。用 android-json 0.0.20131108.vaadin1 编译 NativeOutbox.java 与 tests/NativeOutboxTest.java 后运行通过，覆盖序列化、提醒复制、412 与合并回执。调试包的 native-outbox 夹具增加加密存储回读断言。
- 模拟器缺少 kernel-ranchu，USB 独立验收包安装返回 INSTALL_FAILED_USER_RESTRICTED，未完成设备运行、截图和真实跨端联验。未变更版本、未发布。

## 2026-12-14 · Android 备注完成

- 基线 ae7df1a。日程详情保留普通完成，新增「备注完成」弹窗，支持文字、图片粘贴与预览。图片上传需联网和有效账号，复用私有备注图片接口，已生成的标记与文字通过原加密队列同步。恢复未完成移除对应注释，重复实例按日期独立存储。预览和详情有注释时才展示。
- 快速记录的「本机规则」现有链路使用服务端 events/interpret，无新增 Android 解析层。
- JDK 21 下 gradlew.bat --offline assembleDebug lintDebug -PusbFixture=true 通过，lint 0 错误、51 警告、1 提示。以 android-json 0.0.20131108.vaadin1 编译 NativeOutbox、CalendarProjection、NativeOutboxTest 并运行通过，验证图片标记、本机重放、恢复、重复实例隔离和编辑回执。
- Redmi 独立验收包安装返回 INSTALL_FAILED_USER_RESTRICTED，模拟器无可用系统镜像。未完成设备截图、真实上传及同步联验，未发布安装包。

## 2026-12-14 · 日历交互和重叠提醒

- Redmi 独立包验证长按保留列宽、优先级从 10 到 4、二次点击空白带入时间、默认个人事项、直接查看详情及横屏日周。恢复设备原旋转设置，卸载测试包。修正旋转时旧布局、重复系列起始日及跨天日期。Gradle Debug、lint 与 NativeOutboxTest 通过。未用真实账号验证云端写入、系统菜单图标与全部端点。

## 2026-12-15 · 快速记录本机解析

- 基线 1400f08。关闭云端解析时直接从输入及缓存工作时间生成草稿，不请求 Cookie、CSRF 或远端解析。无会话与部分云端失败也回退设备规则。保存仍遵守原账号策略。多事项、重复规则和歧义时间可手动填写。
- JDK 17 编译并运行 android/tests/LocalEventParserTest.java（Android org.json），40 条共享语料 + 16 条扩展用例通过。成功样例核对起止、标题、地点和全天，非成功样例检查未错误生成草稿。
- gradlew.bat --offline assembleDebug lintDebug -PusbFixture=true 通过，lint 0 错误、52 警告、1 提示。[Redmi 合成输入及预览](../app/acceptance/2026-12-15/android-local-parser/README.md) 未登录通过。未用真实账号保存，未测试音频。其他问题跟踪 GitHub #11–#16。

## 2026-12-21 · 日历紧迫度图例

- 日期栏新增紧迫度按钮，弹窗说明五档并复用实际背景色。Debug 构建、lintDebug、独立验收包真机点击及六项 UI 文本确认通过。[截图](../app/acceptance/2026-12-21/android-deadline-legend/legend.png)。

## 2026-12-21 · 优先级与期限配色统一，重复任务右侧独立排列

- 中性底色与期限色共享，优先级边线低彩度。日视图普通/重复独立区域，宽度不足可横向滚动，周视图对应日期内分开显示，重复横向优先级手势镜像。
- Debug、lintDebug、CalendarLayoutTest 及 Redmi 合成夹具真机验证通过。[截图](../app/acceptance/2026-12-21/android-priority-repeat/layout.png)。

## 2026-12-21 · 期限自动优先级 21–30

- 契约：手动优先级 1–20 继续持久化/同步；自动优先级 21–30 仅显示排序，不写入 API/数据库；72/48/36/24/18/12/6/3/2/1h → 21–30，逾期 30；>72h/重复/完成/废除沿用手动。
- `CalendarPriority` 增加 `AUTO_LIMITS`、`autoPriority`、`nextAutoChange`，`State` 增加 `effective`；`nextChange` 取期限色与自动阈值较早者。`NativeDashboard` 排序先 effective 后手动 level，卡片/拖拽提示显示 effective；临期卡片横向拖动被忽略，纵向时间拖动保留；边线仍用 level、背景仍用 deadlineFill；图例说明补充自动优先级。`AgendaWidget` 的 `AgendaRow` 区分 effective 与 manualPriority，小组件按 effective 排序、边线仍用手动。
- 验证：主机 `CalendarLayoutTest` 通过（含自动优先级映射/排序/边线断言）；`assembleDebug lintDebug` 成功（0 error，54 warnings/1 hint）。未做真机拖拽/小组件截图复验。
- 关联提交：`ebf757b`。
