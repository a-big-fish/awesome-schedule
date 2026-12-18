# Android 联动系统闹钟验收

本轮在日程详情新增「设为系统闹钟」，调用手机自带时钟 App 的 `AlarmClock.ACTION_SET_ALARM`，把日程开始时间、标题和重复星期带入系统闹钟。

## 设备与构建

- 设备：Redmi 13C 5G（`HIKVYTYLX84PBMIV`），Android 13，USB。
- 包名：`xyz.hunaochufang.awesomeinterview.acceptance`（`-PusbFixture=true`）。
- 版本：`versionCode 1505`，`versionName 1.4.0-alpha4.505-d1a820c.20261218114343`。
- 服务端：`http://127.0.0.1:8878` 合成夹具，账号 `fixture@example.com`，数据为合成数据。
- 构建：`assembleDebug -PusbFixture=true --no-daemon` 通过。

## 改动

- `AndroidManifest.xml` 增加 `com.android.alarm.permission.SET_ALARM` 权限（缺少时系统抛 `SecurityException`，首次验证时已复现并修复）。
- `NativeEventScreen.renderDetail()` 在提醒行下方新增「设为系统闹钟」按钮；「⋯」更多菜单也加入同一入口。
- `setSystemAlarm()` 解析日程 `start_at`，传入 `EXTRA_HOUR`、`EXTRA_MINUTES`、`EXTRA_MESSAGE`（日程标题）、`EXTRA_SKIP_UI=true`；重复日程按 `repeat_weekdays` 映射为 `EXTRA_DAYS`；找不到时钟 App 时回退为不跳过 UI，仍失败则提示「未找到系统时钟应用」。

## 验证

1. 打开日程「合成面试 · 后端二面」（11:00–12:00），详情页显示「设为系统闹钟」按钮。 [01-event-detail-alarm-button.png](01-event-detail-alarm-button.png)
2. 点击后系统提示「闹钟 23小时 13分钟后响铃」，App 保持在前台。 [02-alarm-set-toast.png](02-alarm-set-toast.png)
3. 打开系统时钟 App，闹钟列表出现「11:00 上午 | 合成面试 · 后端二面」，开关为开启状态。 [03-clock-app-alarm.png](03-clock-app-alarm.png)

## 未验证

- 重复日程的 `EXTRA_DAYS` 映射只经代码审查，未在真机逐项验证。
- 未验证没有时钟 App 的 ROM 上的回退提示。
- 首次点击时因缺少 `SET_ALARM` 权限崩溃，已补权限并复测通过；崩溃日志已从设备删除。
