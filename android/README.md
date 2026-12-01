# Awesome Schedule Android

Android 测试版。登录、日历、待安排、待办、面经、面试、简历和账号设置使用原生界面。日程、待安排和待办写入设备加密缓存后立即显示，联网后由应用发送待同步操作。面经导入和写入、简历上传需要在线。

首页与日历底部提供「按住说话，新建日程」。按住时在手机上流式识别，上滑取消，松手后在快速记录框核对和编辑文字。模型随 APK 安装，录音在内存中处理，断网也能转写。点「解析并预览」后，编辑过的文字交给现有服务生成日程草稿。

版本号由构建自动生成：`versionName=1.4.0-alpha4.<提交数>-<短SHA>.<构建时间>`，`versionCode=1000+提交数`；「更多选项 → 关于版本」可查看。正式发布可用 `-PversionCode` / `-PversionName` 固定。

## 本地构建

需要 JDK 17 或 21、Python 3.10+、Android SDK Platform 36、Build Tools 36，以及首次准备依赖所需的 GitHub 和 Google Maven 网络访问。

```powershell
$env:JAVA_HOME = 'C:\Program Files\Java\jdk-17.0.13'
$env:ANDROID_HOME = Join-Path $env:LOCALAPPDATA 'Android\Sdk'
python scripts/prepare_asr.py
.\gradlew.bat assembleDebug -PserverOrigin=https://your-domain.example
```

将 `your-domain.example` 换成自己的 HTTPS 服务域名，默认值为 `https://example.invalid`。调试 APK 位于 `app/build/outputs/apk/debug/`。首次登录需要服务器运行，断网重启时可通过设备锁屏验证恢复本人缓存与待同步操作。系统提醒仍需真机验收。

顶部应用名称可进入面经广场、我的面试和「我的」。底部「我的」是独立原生页，包含昵称、上下班时间、同步状态、模型配置、版本和退出登录；登录后启动前台同步服务，每 1 分钟同步一次，退到后台不停止。登录态过期会直接清除本机缓存并回到「我的」登录态，不保留“未同步”状态。日历提供日、周、月视图，顶部日期可快速跳转。顶栏「待同步修改」可查看待推送及失败操作。面经可在原生界面编辑、导入和导出，PDF 预览可保存当前页 PNG 或整份 PDF。

调试构建可以加 `-PemulatorFixture=true`，以独立应用 ID 连接 Android 模拟器宿主机的 `127.0.0.1:8878`。此模式用于合成数据验收。发布构建要求 HTTPS。

构建默认打包 `arm64-v8a`，模拟器验收模式默认打包 `x86_64`。可用 `-PasrAbi=armeabi-v7a` 等参数构建指定架构。准备脚本校验官方 AAR 和模型归档的 SHA-256，只提取一套权重及词表。已有归档可通过 `--archives-dir` 指向本地目录。生成文件位于被 Git 忽略的 `app/asr/`。

语音引擎使用 [sherpa-onnx 2.0.3](https://github.com/k2-fsa/sherpa-onnx/releases/tag/v2.0.3)，识别使用 [中英混合流式 Zipformer small](https://k2-fsa.github.io/sherpa/onnx/pretrained_models/online-transducer/zipformer-transducer-models.html#sherpa-onnx-streaming-zipformer-small-bilingual-zh-en-2023-02-16-bilingual-chinese-english)。引擎和[原始模型](https://huggingface.co/csukuangfj/k2fsa-zipformer-bilingual-zh-en-t)采用 Apache-2.0 许可。ONNX Runtime 采用 MIT 许可。

每轮 Android 开发的页面截图保存在仓库根目录的 `app/acceptance/YYYY-MM-DD/`；采集方式与截图范围见 [验收说明](../app/acceptance/README.md)。

## Web 服务

Android 客户端连接自建 Web 服务，沿用同一账号。Web 简历助手可在站点「我的面试」使用，其模型设置和运行说明见 [Web 使用与运维](../app/README.md)。
