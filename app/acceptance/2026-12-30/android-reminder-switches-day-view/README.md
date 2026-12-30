# Android 验收：提醒渠道开关、星期开关与竖屏日视图多任务

2026-12-30，Android 15 x86_64 模拟器（AVD `stats-acceptance`，1080×2400 覆盖分辨率，420 dpi），安装 `-PusbFixture=true` 验收包 `xyz.hunaochufang.awesomeinterview.acceptance`（versionCode 1614，versionName `1.4.0-alpha4.614-a8318cb.20261230120926`）。账号、日程均为合成数据；服务端通过 `adb reverse tcp:8878 tcp:8878` 连接本机 `android/tests/ui_refresh_fixture.py --port 8878 --many`，未连接真实服务或真实账号。

## 1. 竖屏日视图多任务

- 夹具 `--many` 在当天 09:00–10:00 追加 12 条合成任务，加上原有日程共 17 条。
- 修复前：日视图横向滑动被日期翻页手势拦截，只能看到前 4 条 09:00 任务，无法查看其余任务。
- 修复：`NativeDashboard` 在日视图时间线横向溢出时，时间线区域内的横向滑动交给 `HorizontalScrollView`，不再触发日期翻页；时间线显示横向滚动条，并在日期条下方显示「左右滑动查看全部任务」提示。非溢出日视图和日期箭头翻页保持原行为。
- 实测：初始显示前 4 条 09:00 任务与提示；连续左滑后日期仍为 2026-12-30，依次看到其余 09:00 任务、合成晨会、全天培训等，全部任务可达。

## 2. 提醒渠道与星期开关

- 新增「手机提醒」「WinApp 提醒」两个滑动开关，默认开启；关闭后保存到事件字段 `reminder_phone_enabled` / `reminder_windows_enabled`，Android 仅按 `reminder_phone_enabled` 安排本机提醒。
- 星期选项（周一…周日）由 CheckBox 改为滑动开关；`NativeEventScreen` 中不再有 CheckBox。
- 提醒区提示：Android 13 及以上需允许通知权限，精确提醒可能还需开启闹钟/提醒权限；可在「我的 → 提醒」查看通知权限状态。
- 实测：添加日程页可见「手机提醒」「WinApp 提醒」开关与提示；展开「更多设置」并打开「添加为重复任务」后，周一…周日均为滑动开关。

## 截图

| 截图 | 内容 |
| --- | --- |
| [01-day-many-initial.png](01-day-many-initial.png) | 竖屏日视图初始：提示「左右滑动查看全部任务」，可见前 4 条 09:00 任务 |
| [02-day-many-scrolled.png](02-day-many-scrolled.png) | 横向滑动到右侧：日期仍为 30 日，可见其余任务、合成晨会与全天培训 |
| [03-reminder-switches.png](03-reminder-switches.png) | 添加日程：手机提醒 / WinApp 提醒开关与权限提示 |
| [04-weekday-switches.png](04-weekday-switches.png) | 重复任务：周一…周日均为滑动开关 |

## 验证

- 主机测试：`NativeOutboxTest`、`ReminderPolicyTest`、`RepeatDeleteTest` 通过（JDK 21 + android-json）。
- `gradlew.bat --offline assembleDebug lintDebug` 与 `-PusbFixture=true` 构建通过；lint 0 errors / 53 warnings / 1 hint（既有告警）。
- 模拟器实测：12 条重叠任务可横向滚动全部查看，日期不误翻页；提醒渠道与星期开关可见。
- 真机 Xiaomi `23124RN87C` 本轮未复验：安装时手机正在使用，系统安装确认被取消；未绕过用户确认。

## 未验证

- 真机上的新开关视觉与横向滚动（模拟器已验证；真机安装被用户取消）。
- 关闭「手机提醒」后真实闹钟不响的端到端验证（主机测试覆盖 `ReminderPolicy` 与调度过滤）。
- 真实账号、真实服务端、生产数据；其它 Android 版本/厂商设备、横屏、深色模式。
