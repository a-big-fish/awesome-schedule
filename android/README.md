# Awesome Schedule Android

Android 测试版。登录、日历、待安排、待办、面经、面试、简历和账号设置使用原生界面。日程、待安排和待办写入设备加密缓存后立即显示，联网后由应用发送待同步操作。面经导入和写入、简历上传需要在线。首页与日历底部提供「按住说话，新建日程」。长按进入全屏语音层，上滑取消，松手打开可编辑的快速记录框；语音识别默认走本地 SenseVoice sidecar，失败回退百度，音频不落盘、Key 与模型只在服务端。

版本号由构建自动生成：`versionName=1.4.0-alpha4.<提交数>-<短SHA>.<构建时间>`，`versionCode=1000+提交数`；「更多选项 → 关于版本」可查看。正式发布可用 `-PversionCode` / `-PversionName` 固定。

## 本地构建

需要 JDK 17、Android SDK Platform 36、Build Tools 36 和可访问 Google Maven 的网络。

```powershell
$env:JAVA_HOME = 'C:\Program Files\Java\jdk-17.0.13'
$env:ANDROID_HOME = Join-Path $env:LOCALAPPDATA 'Android\Sdk'
.\gradlew.bat assembleDebug -PserverOrigin=https://your-domain.example
```

将 `your-domain.example` 换成自己的 HTTPS 服务域名，默认值为 `https://example.invalid`。调试 APK 位于 `app/build/outputs/apk/debug/`。首次登录需要服务器运行，断网重启时可通过设备锁屏验证恢复本人缓存与待同步操作。系统提醒仍需真机验收。

顶部应用名称可进入面经广场、我的面试和「我的」。底部「我的」是独立原生页，包含昵称、上下班时间、同步状态、模型配置、版本和退出登录；登录后启动前台同步服务，每 1 分钟同步一次，退到后台不停止。登录态过期会直接清除本机缓存并回到「我的」登录态，不保留“未同步”状态。日历提供日、周、月视图，顶部日期可快速跳转。顶栏「待同步修改」可查看待推送及失败操作。面经可在原生界面编辑、导入和导出，PDF 预览可保存当前页 PNG 或整份 PDF。

调试构建可以加 `-PemulatorFixture=true`，以独立应用 ID 连接 Android 模拟器宿主机的 `127.0.0.1:8878`。此模式用于合成数据验收。发布构建要求 HTTPS。

每轮 Android 开发的页面截图保存在仓库根目录的 `app/acceptance/YYYY-MM-DD/`；采集方式与截图范围见 [验收说明](../app/acceptance/README.md)。

## Web 服务

Android 客户端连接自建 Web 服务，沿用同一账号。Web 简历助手可在站点「我的面试」使用，其模型设置和运行说明见 [Web 使用与运维](../app/README.md)。
