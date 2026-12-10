# Android 离线优先验收

本轮把 Android 改成离线优先：登录态过期不再删除本机日程，离线内容不再要求锁屏验证，冷启动在没有会话时直接读取本机缓存。同一批改动加固了闪退路径。

## 设备与构建

- 设备：Redmi 13C 5G（`HIKVYTYLX84PBMIV`），Android 13，USB 连接。
- 包名：`xyz.hunaochufang.awesomeinterview.acceptance`（`-PusbFixture=true` 调试验收包）。
- 版本：`versionCode 1432`，`versionName 1.4.0-alpha4.432-fd807f4.20261210123304`。
- APK SHA-256：`5f6e2f9642ad17bce94f89e5a5aab9f5e88f8db4772c904c6ecb2de17c2ed95f`。
- 服务端：`http://127.0.0.1:8878` 的合成夹具（`adb reverse tcp:8878 tcp:8878`），账号 `offline-a@example.test`，日历数据为合成数据。

## 步骤与结果

1. 未登录、无本机缓存时冷启动，显示示例日历（改动前的基线）。 [00-cold-start-no-cache.png](00-cold-start-no-cache.png)
2. 在「我的」登录夹具账号，日历显示夹具日程 `Cached A offline event`，`files/private_snapshot.bin` 生成。 [01-logged-in-calendar.png](01-logged-in-calendar.png)
3. 把夹具切到 `expired`（所有接口返回 401）后重启 App：仍显示离线日历，Toast「登录已过期，正在离线查看；重新登录后可同步」，`files/private_snapshot.bin` 仍在，没有锁屏提示。 [02-expired-session-offline.png](02-expired-session-offline.png) [03-expired-session-cached-event.png](03-expired-session-cached-event.png)
4. 会话被清掉后再次冷启动（无 Cookie、有缓存）：直接显示离线日历，Toast「已打开本机缓存，修改将在联网后同步」，不再回落到示例日历或登录页。 [04-cold-start-no-cookie-offline.png](04-cold-start-no-cookie-offline.png)
5. 旋转屏幕 3 次（`user_rotation` 1→0→1→0）：横竖屏均正常渲染，进程未重启，`adb logcat -b crash -d` 无 FATAL。 [05-rotation-landscape.png](05-rotation-landscape.png) [06-rotation-portrait.png](06-rotation-portrait.png)
6. 重新登录后从「我的 → 退出登录」退出：确认对话框提示会清除本机缓存，退出后 `private_snapshot.bin` 被删除并回到示例日历，无闪退。 [07-logged-out.png](07-logged-out.png)
7. 用 `adb shell am crash` 主动触发一次崩溃，验证 `CrashLog` 写入 `files/crash-20261210-124350.txt`（时间、线程名、完整堆栈），同时原处理器仍输出 `FATAL EXCEPTION`。验证后删除该文件并清空 crash 缓冲区。

夹具在验证后已写回 `live`；设备的自动旋转和自动填充服务设置已恢复。

## 结论

- 401/会话过期只清会话状态，保留 `OfflineStore` 快照；用户主动退出登录仍清缓存。
- 离线查看不再依赖 `KeyguardManager.isDeviceSecure()`，未设锁屏的设备也能直接看本机日程。
- 冷启动与「重试连接」在没有会话时优先读本机缓存。
- 旋转、退出登录、主动崩溃均未出现未捕获异常；崩溃日志落盘可用。

## 正式版 1.4.1 安装与更新检测

- 发布 `1.4.1`（`versionCode 1331`，Tag `android-v1.4.1-20261210-01`）后，在真机安装正式包 `xyz.hunaochufang.awesomeinterview`。
- 「我的 → 关于」显示版本 `1.4.1`、版本号 `1331`、服务端 `https://schedule.hunaochufang.xyz`，并显示「当前已是最新版本」，说明更新清单可读且 `versionCode` 比较生效。 [08-release-1.4.1-about.png](08-release-1.4.1-about.png)
- 生产服务在发布时短暂处于 503 维护，恢复后 `/auth/login` 返回 200，登录弹窗可正常打开；真实账号登录与同步待用户自行完成。

## 未覆盖

- 未验证真实服务端（仅合成夹具）与真实账号数据。
- 未验证 PDF 导出 OOM 上限、提醒广播兜底、语音识别重复关闭等加固项的实际触发路径，仅通过编译与代码审查确认。
- 未验证多账号切换、待同步队列上行等既有流程的回归。
