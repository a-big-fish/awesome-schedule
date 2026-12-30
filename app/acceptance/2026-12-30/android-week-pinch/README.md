# Android 验收：周视图默认三日、双指缩小切回七日

2026-12-30，Android 15 x86_64 模拟器（AVD `stats-acceptance`，1080×2400 覆盖分辨率，420 dpi），安装 `-PusbFixture=true` 验收包 `xyz.hunaochufang.awesomeinterview.acceptance`。账号、日程均为合成数据；服务端通过 `adb reverse tcp:8878 tcp:8878` 连接本机 `android/tests/ui_refresh_fixture.py --port 8878 --many`。

## 行为

- 模式名称保持「周视图」，不再叫「三日视图」。
- 进入周视图默认显示以选中日期为第一天的 3 天（截图 2026-12-30、12-31、2027-01-01）。
- 两指缩小（pinch-in）切回原来的 7 天周视图（周日为首列，截图 2026-12-27 至 2027-01-02）；两指放大（pinch-out）回到默认 3 天。
- 7 天视图保留原来的周日首列、日期表头、全天行、当前时间线、日程卡片与翻页效果；3 天视图保留选中日期首列。
- 双指手势期间不会触发日期翻页或卡片长按。

## 截图

| 截图 | 内容 |
| --- | --- |
| [01-week-default-three-days.png](01-week-default-three-days.png) | 周视图默认 3 天：周三 30、周四 31、周五 1 |
| [02-week-pinch-in-seven-days.png](02-week-pinch-in-seven-days.png) | 两指缩小后：7 天周视图，周日 27 至周六 2 |
| [03-week-pinch-out-three-days.png](03-week-pinch-out-three-days.png) | 两指放大后：回到默认 3 天 |

## 验证

- `CalendarLayoutTest` 通过（新增 7 天窗口、翻页、包含判断断言）。
- `assembleDebug -PusbFixture=true` 通过。
- 模拟器用 `sendevent` 注入真实双指触摸序列：默认 3 天 → 两指缩小 → 7 天 → 两指放大 → 3 天；模式文案始终为「周视图」。

## 未验证

- 真机 Xiaomi `23124RN87C` 本轮未复验（安装确认被手机当前使用状态取消）。
- 真实手指在其它厂商设备上的双指手势阈值；横屏/深色模式。
