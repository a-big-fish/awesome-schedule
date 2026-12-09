# Android 主线整合验收

使用 Android 10 x86_64 模拟器及独立包名的 debug APK，应用源码基线为 e38b223。构建版号、包名和截图文件见 [manifest.json](manifest.json)。所有界面均使用本地合成样例。

- 验证截图脚本选择实际的 APK 应用 ID，并记录 APK 版号。
- 截图覆盖 [日程编辑](01-native-event-top.png)、[提醒设置](02-native-event-reminders.png)、[PDF 第一页](03-native-export-page-1.png)、[第二页](04-native-export-page-2.png) 和 [导出设置](05-native-export-settings.png)。
- 另行启动 calendar-contract，设备日志报告共享日历样例通过。主机的优先级、重叠分列和颜色测试通过。
- 验收范围为调试样例和日历契约。真实账号、后台系统提醒、ARM64 正式包及签名升级留在发版验收。
