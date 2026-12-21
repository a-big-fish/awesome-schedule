# Android 日程期限色与默认提醒真机验收

2026-12-21，Redmi 23124RN87C，独立 acceptance 包，使用合成日程。APK 版本和摘要见 [manifest](manifest.json)。

- 启动 `calendar-deadline` 合成夹具，剩余时间初始为 6 小时 20 秒。在不操作屏幕的情况下观察 6 小时阈值变化。两次截图取相同坐标 (200,550)，分别为 #FFF0D5 与 #FCE4DC，标题、优先级边线及位置不变。
- 启动 `event-reminders` 夹具，新建提醒弹窗默认开启「开始时」，其他选项关闭。
- JVM 检查覆盖其余阈值、重复排除、完成/恢复与延期后重新计算、前景/选中对比度和本机规则的提醒默认值。未触发实际系统通知或修改真实日程。
- `assembleDebug lintDebug -PusbFixture=true --offline` 成功。未发布。
