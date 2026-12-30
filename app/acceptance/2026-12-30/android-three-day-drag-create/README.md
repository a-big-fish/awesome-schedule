# Android 验收：三日视图与日视图拖拽选区新建

2026-12-30，Android 15 x86_64 模拟器（AVD `stats-acceptance`，1080×2400 覆盖分辨率，420 dpi），安装 `-PusbFixture=true` 验收包 `xyz.hunaochufang.awesomeinterview.acceptance`。账号、日程均为合成数据；服务端通过 `adb reverse tcp:8878 tcp:8878` 连接本机 `android/tests/ui_refresh_fixture.py --port 8878 --many`。

## 1. 三日视图

- 原周视图 7 列在竖屏过于拥挤；改为以选中日期为第一天的 3 列（截图：2026-12-30、12-31、2027-01-01），标题显示日期范围，模式切换文案改为「三日视图」。
- 保留全天行、当前时间线、日程卡片、长按拖动/改优先级、日期箭头翻页；翻页按 3 天移动。
- 截图：[01-three-day-week.png](01-three-day-week.png)

## 2. 日视图拖拽选区新建

- 第一次点按空白时间线：出现蓝色描边选区框，居中「添加日程」，上下各一个圆形手柄；默认 1 小时，15 分钟吸附，最小 30 分钟。
- 拖动上/下手柄可调整起止时间；选区框宽度限制在可见区域，不再随横向长列无限延伸。
- 第二次点按选区框内部：打开「添加日程」表单，开始/结束时间带入选区值（实测 15:00–15:30）。
- 截图：[02-draft-box.png](02-draft-box.png)、[03-draft-resized.png](03-draft-resized.png)、[04-draft-create-form.png](04-draft-create-form.png)

## 验证

- 主机测试 `CalendarLayoutTest` 通过（含三日窗口、翻页、选区吸附/最小间隔/手柄移动）。
- `gradlew.bat --offline assembleDebug -PusbFixture=true` 与 `lintDebug -PusbFixture=true` 通过。
- 模拟器实测：三日视图三列正常；日视图点按空白出现选区框，拖上边缘 14:30→15:00 后框体变为 15:00–15:30，点按框内打开表单并带入 15:00–15:30。

## 未验证

- 真机 Xiaomi `23124RN87C` 本轮未复验（安装确认被手机当前使用状态取消）。
- 三日视图在真实账号/大量跨天日程/横屏/深色模式下的表现；真实服务端保存。
