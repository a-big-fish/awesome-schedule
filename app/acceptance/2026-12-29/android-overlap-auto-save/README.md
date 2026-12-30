# Android 真机验收：新建日程时间重叠自动保存并提示

2026-12-29，USB 真机 Xiaomi `23124RN87C`（Android 13，720×1600，320 dpi，约 360dp 宽），安装独立验收包 `xyz.hunaochufang.awesomeinterview.acceptance`。账号、日程、冲突标题均为合成数据；服务端通过 `adb reverse tcp:8878 tcp:8878` 连接本机 `android/tests/ui_refresh_fixture.py --port 8878 --overlap`，未连接真实服务或真实账号。

## 构建与安装

- 构建：`gradlew.bat --offline assembleDebug -PusbFixture=true --no-daemon`（JDK 21，`ANDROID_HOME=%LOCALAPPDATA%\Android\Sdk`）→ BUILD SUCCESSFUL。
- APK：`android/app/build/outputs/apk/debug/app-debug.apk`，versionCode `1610`，versionName `1.4.0-alpha4.610-157c007.20261229190131`，SHA-256 `6f255297f081a48739e972b2bfb80c03bce6ebcfa85d488fbb57da5820c2a871`。
- 安装：`adb -s HIKVYTYLX84PBMIV install -r ...`；验收前 `pm clear` 清空验收包数据。

## 夹具

`android/tests/ui_refresh_fixture.py` 新增 `--overlap` 与 `/__control?overlap=1|0`：首次 `create`/`edit` 且 `confirm_overlap` 不为 true 时返回 409 与合成冲突标题「合成晨会」；客户端自动带 `confirm_overlap=true` 重放同一操作后正常保存。夹具日志见 [fixture.log](fixture.log)。

## 真机步骤与结果

1. 启动验收包，进入登录页，使用合成账号 `fixture@example.com` 登录；日历加载出合成日程（含 09:00–09:30「合成晨会」）。
2. 进入「添加」，填写标题 `OverlapTest`，开始时间设为 `2026-12-29 09:15`，结束时间保持 `10:15`（与「合成晨会」重叠）。
3. 点击「保存日程」。**没有出现**「确认重叠并保存」或任何二次确认对话框；页面直接回到日历，新增 `OverlapTest 09:15–10:15` 卡片。
4. 保存后先出现「已保存到本机，等待同步」提示；服务端 409 后客户端自动重放，随后出现 Toast：**「新建的日程与合成晨会有所重叠」**。
5. 夹具日志确认同一操作 `27db4278-db91-4255-85d3-06e2851b7ef2` 先返回 409，再以 `confirm_overlap=true` 返回 200；事件 ID `d60d0af9-029d-5561-84ad-cf0e45db6c68` 只保存一次。
6. `adb logcat -b crash -d` 无输出。

## 截图

| 截图 | 内容 |
| --- | --- |
| [01-launch.png](01-launch.png) | 清空数据后首次启动，未登录示例态 |
| [02-login.png](02-login.png) | 合成账号登录页 |
| [03-logged-in.png](03-logged-in.png) | 登录后加载合成日历 |
| [04-add.png](04-add.png) | 添加日程表单 |
| [05-start-picker.png](05-start-picker.png) | 开始时间滚轮 |
| [06-filled-form.png](06-filled-form.png) | 已填 `OverlapTest`，09:15–10:15 |
| [07-toast-a.png](07-toast-a.png) | 保存后先显示「已保存到本机，等待同步」 |
| [07-toast-c.png](07-toast-c.png) | 自动确认后显示「新建的日程与合成晨会有所重叠」，事件已保存 |

## 自动检查

- 主机测试 `NativeOutboxTest`、`RepeatDeleteTest` 通过（JDK 21 + android-json）。
- `gradlew.bat --offline assembleDebug lintDebug` BUILD SUCCESSFUL；lint 0 errors / 54 warnings / 1 hint（既有告警）。
- 真机验收包构建 `assembleDebug -PusbFixture=true` 通过。

## 未验证

- 真机上的编辑已有日程冲突 Toast（主机测试覆盖 `edit` 自动确认与文案）。
- 真机上的旧失败项「重试」与 `showCalendarSaveFailure` 告知对话框（主机测试覆盖 outbox 自动确认；旧失败项路径未在真机复现）。
- 其它 Android 版本/厂商设备、横屏、深色模式、真实账号与真实服务端。
