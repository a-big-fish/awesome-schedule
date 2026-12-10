# Android 日历实时同步验收

Android 10 x86_64 模拟器 `emulator-5580` 安装独立包名的 Debug APK。使用回环合成服务和合成账号，登录后访问正常日历页。构建版本、源码和 APK 校验值见 [manifest.json](manifest.json)。

- App 留在日历页，由合成服务添加 `MockLive`、发布日历版本。约 102 毫秒内观察到日历请求，日历中出现新增事件。 [前台更新](01-foreground-update.png)
- 服务端主动断开连接，新连接重放相同版本，日历请求次数保持 2。连接健康时，通过 `adb shell cmd jobscheduler run -f` 运行 Job，日历请求次数仍为 2。
- 新版本触发的首次读取返回 503，约 3.2 秒后重新读取成功。
- 在日历页面保存 `MockReject`，服务端收到上行并返回 409。关闭冲突提示后，从另一个来源新增 `MockAfterFailure`，约 188 毫秒内观察到日历读取且新事件显示。「待同步修改」仍保留原失败操作。 [失败队列](02-failed-queue-preserved.png)
- 切到系统设置，合成服务记录活动连接数降至 0。期间创建的 `MockReturn` 在返回 App 后自动出现在日历，可打开预览。 [回前台补齐](03-return-update.png)

语音确认的保存回调和队列入口已对照源码核验。此轮模拟器使用表单提交验证上行，没有录制真实语音。
