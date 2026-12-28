# Android 统计看板验收（我的页 · 每日完成趋势平滑曲线图）

2026-12-28 在 Android 15（API 35）x86_64 模拟器上完成，使用合成统计 JSON 与合成账号；不包含真实账号、真实日程或真实服务端数据。目录按任务约定使用 `2026-12-24`。

本轮按用户反馈调整两处：折线改为经过每个数据点的平滑曲线；统计看板从「个人资料」之后移到「我的」页最上方。

## 环境与构建

- 基线：`main` `efb58f3`（未提交、未推送）。
- 构建：JDK 21，Android SDK Platform 36 / Build Tools 36。
- 验收包：`xyz.hunaochufang.awesomeinterview.acceptance`，`versionCode 1605`，`versionName 1.4.0-alpha4.605-efb58f3.20261228134731`，APK SHA-256 `0cf2d5c4be7fd391f4bf205b36bde3702b490bd53da2bffec4215cab1e72ce4b`。
- 构建命令：
  - `gradlew.bat --offline assembleDebug lintDebug` → BUILD SUCCESSFUL，lint 0 errors / 54 warnings / 1 hint（与基线一致）。
  - `gradlew.bat --offline assembleDebug lintDebug -PemulatorFixture=true` → BUILD SUCCESSFUL，lint 0 errors / 54 warnings / 1 hint。
- 主机测试：`NativeStatsTest` 92 项通过（JDK 21 + android-json 0.0.20131108.vaadin1），覆盖契约解析、缺省/负值/空日期、空数据与全 0、坐标轴取整、x/y 映射、平滑曲线分段（Catmull-Rom 转三次贝塞尔、经过每个数据点、控制点限制在绘图区、1 点/2 点/空/全 0）、我的页分组顺序（统计看板在个人资料之前；未登录时登录提示在前、统计看板紧随其后）、日期与文案格式。复现：`javac -encoding UTF-8 -cp <android-json.jar> -d <out> android/app/src/main/java/xyz/hunaochufang/awesomeinterview/NativeStats.java android/app/src/main/java/xyz/hunaochufang/awesomeinterview/NativeAccountSections.java android/tests/NativeStatsTest.java`，再运行 `java -cp "<out>;<android-json.jar>" xyz.hunaochufang.awesomeinterview.NativeStatsTest`。
- 模拟器：AVD `stats-acceptance`（Android 15 / API 35 / x86_64，1080×2400 @ 420dpi 覆盖值；物理 1080×2340 @ 440dpi；窄屏用例切 480dpi + 系统字体 1.3 倍）。
- 夹具：`android/tests/ui_refresh_fixture.py --port 8878 --stats normal|zero|empty|error`，`--stats-delay 15` 用于加载中状态，`/__control?stats=...` 用于切换模式；模拟器通过 `10.0.2.2:8878` 访问本机夹具。
- 调试入口：`am start -n xyz.hunaochufang.awesomeinterview.acceptance/xyz.hunaochufang.awesomeinterview.MainActivity --es acceptance_screen account-stats`。该入口只设置合成快照与合成会话 Cookie，统计请求仍走真实 `workspaceRequest` 路径。

## 合成数据

- 账号：`demo@example.com` / `演示用户`，合成会话 `schedule_session=synthetic-ui-refresh-session`。
- 统计：30 天（2026-11-29 至 2026-12-28，Asia/Shanghai），`completed` 105、`unfinished` 30、`expired` 5、`created` 45；每日数值由固定公式生成，仅用于界面验收。
- 边界：`zero` 全 0、`empty` 空 `days`、`error` 返回 503、停止夹具模拟断网、未登录状态。

## 截图

| 文件 | 场景 |
| --- | --- |
| `01-account-stats-normal.png` | 正常 30 天数据，我的页顶部：统计看板在「个人资料」之前；平滑曲线、图例、坐标轴、日期标签、合计与区间 |
| `02-account-stats-normal-scrolled.png` | 向下滚动后「刷新统计」行、个人资料、面试与提醒分组 |
| `03-account-stats-zero.png` | 全 0 数据，图例合计 0，坐标轴 0–5，曲线贴底，显示「区间内暂无记录」 |
| `04-account-stats-empty.png` | 空 `days`，显示「暂无统计数据」 |
| `05-account-stats-error.png` | 503 失败，显示「统计加载失败：合成错误：用于验收统计失败重试」与「重试」 |
| `06-account-stats-retry-success.png` | 夹具切回 normal 后点「重试」，图表恢复 |
| `07-account-stats-loading.png` | `--stats-delay 15` 下显示「正在加载统计…」 |
| `08-account-stats-offline.png` | 停止夹具后显示「统计加载失败：暂时无法连接，请重试」 |
| `09-account-stats-narrow-font-1.3.png` | 360dp 宽 + 1.3 倍字体，统计看板仍在顶部，图例换行、说明换行 |
| `10-account-stats-narrow-font-1.3-scrolled.png` | 窄屏滚动后个人资料与面试分组，文字不裁切 |
| `11-account-stats-logged-out.png` | 未登录时「账号」登录提示在顶部，统计看板紧随其后显示「登录后查看最近 30 天的完成与未完成趋势。」 |
| `12-account-stats-lower-groups.png` | 登录后向下滚动，同步、关于、退出登录等既有分组保持不变 |

## 验证结论

- 置顶：登录后统计看板是「我的」页第一个分组，位于「个人资料」之前；未登录时登录提示仍在顶部，统计看板紧随其后。账号、面试、提醒、模型与解析、日历与入口、同步、关于、退出登录等既有分组顺序与内容保持不变。
- 平滑曲线：4 条曲线（完成绿、未完成橙、过期未完成灰、新建蓝）用 Catmull-Rom 转三次贝塞尔连接，经过每个每日数据点；数据点圆点、图例含各序列合计、y 轴 0–5 整数刻度与网格线、x 轴日期标签、图下合计与区间/时区均保留；控制点限制在绘图区内，1 点只画圆点、2 点一段曲线、空数据显示「暂无统计数据」、全 0 贴底。
- 正常、全 0、空数据、加载中、503 失败、断网、未登录均有明确界面；失败状态可点「重试」恢复；「刷新统计」行点击后夹具日志出现第二次 `GET /api/mobile/v1/stats/daily?days=30` 200。
- 响应式：411dp 宽图例单行；360dp 宽 + 1.3 倍字体图例自动换行，图表与文字不裁切。
- 无障碍：uiautomator 读到图表 contentDescription「统计折线图：完成 105，未完成 30，过期未完成 5，新建 45；2026-11-29 至 2026-12-28（Asia/Shanghai）」。
- 夹具日志确认客户端请求 `GET /api/mobile/v1/stats/daily?days=30` 返回 200；`adb logcat -b crash -d` 为空。
- 验收后卸载 `.acceptance` 包、停止夹具与模拟器、清理 `/sdcard/Download` 临时文件。

## 未验证项

- 未接真实服务端统计接口（Web 线实现中）；仅按契约用合成 JSON 验证。
- 未用真实账号、真实日程或真实时区边界数据验证；`days` 固定 30，未验证 1–90 其他取值。
- 未在真机、平板、横屏或深色模式下复验；未验证系统字体 2.0 倍等极端缩放。
- 未验证大数值（如单日 >100）的坐标轴与曲线密度；`NativeStatsTest` 覆盖了取整、映射与曲线控制点，但未做设备截图。
- 1 点与 2 点曲线仅由主机测试覆盖，未做设备截图（夹具固定返回 30 天）。
- 未验证真实断网/恢复联网切换（用停止夹具模拟连接失败）；未验证 401 会话过期时的统计面板行为（代码路径复用 `workspaceRequest` 的失败回调）。
