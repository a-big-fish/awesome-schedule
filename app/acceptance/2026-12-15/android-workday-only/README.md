# Android 工作时间外自动取消「仅工作时间显示」· 2026-12-15

原生日程编辑器中，只要工作日外的开始或结束时间被选中（含跨天范围），自动取消「仅工作时间显示」；解析/快速记录新草稿若带 `workday_only=true` 且时间在工时外，打开表单时同样取消。既有日程与离线草稿恢复、全天/仅日期模式保持原行为。

## 设备与构建

- 设备：Redmi 23124RN87C（`HIKVYTYLX84PBMIV`），Android 13（API 33），720×1600 / 320dpi。
- 包名：`xyz.hunaochufang.awesomeinterview.acceptance`（`-PusbFixture=true` 调试验收包；未安装/改动正式包 `xyz.hunaochufang.awesomeinterview`）。
- 截图对应版本：`versionCode 1489`，`versionName 1.4.0-alpha4.489-9e66cc7.20261215185641`，APK SHA-256 `c8345d5b390beb1112e239558e0b0417a9ac9ad03ff92e25fb1edc025673bd21`。
- 数据：全部合成。调试夹具账号工作时段为 09:00–17:00；无登录、无真实账号/邀请/简历数据；未点击保存，未发起业务写入。
- 构建与检查：
  - `gradlew.bat --offline assembleDebug`：BUILD SUCCESSFUL。
  - `gradlew.bat --offline assembleDebug -PusbFixture=true`：BUILD SUCCESSFUL。
  - `gradlew.bat --offline lintDebug`：BUILD SUCCESSFUL，0 error / 52 warning / 1 note（与 2026-12-15 本机解析基线一致；`WorkdayWindow.java` 无 lint 项）。
  - 主机测试 `android/tests/WorkdayWindowTest.java`（JDK 17 + android-json 0.0.20131108.vaadin1）：`PASS: 30 workday-only boundary, cross-midnight and display-zone checks`。

## 实现摘要

- 新增纯静态规则 `WorkdayWindow.shouldClear(...)` / `outside(...)`：把开始、结束分别换算到 `CalendarProjection.DISPLAY_ZONE`（Asia/Shanghai）后取本地时刻；任一端严格早于工作开始或严格晚于工作结束即判定为工时外。边界相等（09:00、17:00）保留；23:00 → 次日 00:30、10:00 → 次日 10:00 等跨天范围按两端各自的墙钟时间判断。全天、仅日期、`workday_only` 未勾选时不触发。
- `NativeEventScreen`：
  - `acceptDateTime` 在设置起止（含新日程自动补 `picked.plusHours(1)` 的结束时间）后调用 `clearWorkdayIfOutside()`。
  - 切换「使用工作时段」「全天日程」导致时间实际变化后同样评估一次；不会自动重新勾选。
  - `showForm(initial, clearWorkdayOnOpen)` 仅在 `showInterpreted`、`applyParsed` 新表单且 `eventId == null` 时于打开后评估；既有日程编辑、`showDraft` 离线草稿、普通新建/待安排传入 `false`。
  - `applyParsed` 重置 `dateOnly`，避免用户先切到仅日期模式再解析邀请时保留旧模式并跳过工时判断。
- 调试夹具（`BuildConfig.DEBUG` 的 `acceptance_screen`）：`event-workday-new`、`event-workday-interpreted`、`event-workday-inside`、`event-workday-parsed`、`event-workday-existing`。不读取/写入账号、邀请或网络数据。

## 设备验收步骤

1. 安装验收包（仅 `.acceptance`）：`adb -s HIKVYTYLX84PBMIV install -r android/app/build/outputs/apk/debug/app-debug.apk`。
2. 用 `am start -n xyz.hunaochufang.awesomeinterview.acceptance/xyz.hunaochufang.awesomeinterview.MainActivity --es acceptance_screen <fixture>` 依次打开合成夹具；`uiautomator dump` 读取文本、开关 `checked` 状态与时间标签，作为断言依据。
3. `event-workday-new`（新日程 10:00–11:00，工作时段 09:00–17:00）：
   - 展开「更多设置」，确认「仅工作时间显示」初始为关，手动打开（[02](02-new-workday-checked.png)）。
   - 用开始时间滚轮选 16:00，结束自动补为 17:00（边界），开关保持开（[03](03-boundary-times-16-17.png)、[04](04-boundary-switch-still-checked.png)）。
   - 开始改 17:00，结束自动补为 18:00（晚于 17:00），开关自动关（[05](05-end-outside-times-17-18.png)、[06](06-end-outside-switch-unchecked.png)）。
   - 手动重新打开开关，等待 1.5 秒后仍为开（[07](07-manual-recheck-stays-checked.png)）。
   - 开始改 07:00，结束自动补为 08:00（早于 09:00），开关自动关（[08](08-picker-start-07-00.png)、[09](09-start-early-times-07-08.png)、[10](10-start-early-switch-unchecked.png)）。
   - 开始改回 10:00（结束 11:00，回到工时内），开关保持关、不自动回勾（[11](11-inside-times-10-11.png)、[12](12-inside-switch-stays-unchecked.png)）；手动打开后保持开（[13](13-manual-recheck-inside.png)）。
4. `event-workday-interpreted`：合成快速记录草稿 07:00–08:00、`workday_only=true`，打开表单后开关自动为关。
5. `event-workday-inside`：合成快速记录草稿 09:00–17:00、`workday_only=true`，两端均在边界上，开关保持开。
6. `event-workday-parsed`：合成邀请解析结果 07:00–08:00、`workday_only=true`，`applyParsed` 后开关自动为关。
7. `event-workday-existing`：既有日程 id、07:00–08:00、`workday_only=true`；详情显示「仅上班时段显示」，点「编辑」进入后开关保持开（不在打开时自动取消）。

采集脚本为本地临时文件，未入库；全部 32 条断言通过，结果记录在下方与 `manifest.json`。

## 截图

| 文件 | 内容 |
| --- | --- |
| `01-new-form-initial.png` | 新日程初始 10:00–11:00 |
| `02-new-workday-checked.png` | 刚手动勾选「仅工作时间显示」 |
| `03-boundary-times-16-17.png` | 开始 16:00，结束自动 17:00（结束边界） |
| `04-boundary-switch-still-checked.png` | 16:00–17:00 边界，开关仍勾选 |
| `05-end-outside-times-17-18.png` | 开始 17:00，结束自动 18:00（结束晚于工时结束） |
| `06-end-outside-switch-unchecked.png` | 上述结果：开关自动取消 |
| `07-manual-recheck-stays-checked.png` | 工时外手动重新勾选，保持勾选 |
| `08-picker-start-07-00.png` | 开始时间滚轮选到 07:00 |
| `09-start-early-times-07-08.png` | 开始 07:00，结束自动 08:00 |
| `10-start-early-switch-unchecked.png` | 开始早于工时开始，开关自动取消 |
| `11-inside-times-10-11.png` | 改回 10:00–11:00（工时内） |
| `12-inside-switch-stays-unchecked.png` | 回到工时内不自动回勾 |
| `13-manual-recheck-inside.png` | 工时内手动勾选后保持勾选 |
| `14-interpreted-times-07-08.png` | 快速记录合成草稿 07:00–08:00 |
| `15-interpreted-switch-unchecked.png` | 解析草稿打开后开关为关 |
| `16-interpreted-boundary-times-09-17.png` | 快速记录合成草稿 09:00–17:00（两端边界） |
| `17-interpreted-boundary-switch-checked.png` | 边界草稿开关保持开 |
| `18-parsed-times-07-08.png` | 解析邀请合成结果 07:00–08:00 |
| `19-parsed-switch-unchecked.png` | 解析结果打开后开关为关 |
| `20-existing-detail.png` | 既有跨工时日程详情（含「仅上班时段显示」） |
| `21-existing-edit-switch-checked.png` | 既有日程点编辑后开关保持开 |

## 未验证 / 注意

- 设备验收未直接覆盖 23:00 → 次日 00:30 等跨天滚轮操作；跨天、两端任一越界、两端均边界、时区换算（UTC/东京→上海）由 `WorkdayWindowTest` 的 30 条主机断言覆盖。
- 未用真实登录验证云端 `events/interpret` 与 `events/parse` 链路；设备夹具分别直接调用 `showInterpreted` 与 `applyParsed`，与服务端返回后的调用路径一致。当前服务端 `from_invitation` 默认 `workday_only=false`；夹具使用 `workday_only=true` 的旧/显式数据验证保护逻辑（例如 legacy `EventDraft` 默认 `true`）。
- 日历时间轴拖动改期、延期（`rescheduleEvent` / `chooseDeadline`）不经过编辑表单，本次未改动其 `workday_only` 保持逻辑。
- 仅日期/全天模式按契约保持原行为（`dateOnly` 下不触发；全天本就禁用并取消开关）。
