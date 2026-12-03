# Awesome Schedule Android

Android 测试版。登录、日历、待安排、待办、面经、面试、简历和账号设置使用原生界面。日程、待安排和待办写入设备加密缓存后立即显示，联网后由应用发送待同步操作。面经导入和写入、简历上传需要在线。

日历底部提供「按住说话，新建日程」。上滑取消，松手后通过已登录的应用服务器将录音交给百度 ASR。服务器限制百度识别尝试最多 4 秒，断网、超时、服务错误或没有文字时，App 用内存中的同一段录音调用随 APK 安装的 Zipformer。可以在快速记录框核对转写，点「解析并预览」后再把文字提交给日程解析。管理员能用同一个随机调用链编号查看这些阶段的耗时。

登录后默认打开课程表。周视图下拉或点击箭头可展开月概览，再下拉可进入带日程卡片的全屏月历。日历中的「今」可以拖动，点击会回到当天。点击时间轴卡片会弹出详情，可从弹窗继续打开完整详情。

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

顶部应用名称可进入面经广场、我的面试和「我的」。底部「我的」是独立原生页，包含昵称、上下班时间、同步状态、模型配置、版本和退出登录；登录后启动 JobScheduler 后台同步，约每 1 分钟一次，没有常驻通知，系统可能合并或延迟任务。登录态过期会直接清除本机缓存并回到「我的」登录态，不保留“未同步”状态。日历提供日、周、月视图，顶部日期可快速跳转。顶栏「待同步修改」可查看待推送及失败操作。面经可在原生界面编辑、导入和导出，PDF 预览可保存当前页 PNG 或整份 PDF。

调试构建可以加 `-PemulatorFixture=true`，以独立应用 ID 连接 Android 模拟器宿主机的 `127.0.0.1:8878`。此模式用于合成数据验收。发布构建要求 HTTPS。

构建默认打包 `arm64-v8a`，模拟器验收模式默认打包 `x86_64`。可用 `-PasrAbi=armeabi-v7a` 等参数构建指定架构。准备脚本校验官方 AAR 和模型归档的 SHA-256，只提取一套权重及词表。已有归档可通过 `--archives-dir` 指向本地目录。生成文件位于被 Git 忽略的 `app/asr/`。

语音引擎使用 [sherpa-onnx 2.0.3](https://github.com/k2-fsa/sherpa-onnx/releases/tag/v2.0.3)，识别使用 [中英混合流式 Zipformer small](https://k2-fsa.github.io/sherpa/onnx/pretrained_models/online-transducer/zipformer-transducer-models.html#sherpa-onnx-streaming-zipformer-small-bilingual-zh-en-2023-02-16-bilingual-chinese-english)。引擎和[原始模型](https://huggingface.co/csukuangfj/k2fsa-zipformer-bilingual-zh-en-t)采用 Apache-2.0 许可。ONNX Runtime 采用 MIT 许可。

每轮 Android 开发的页面截图保存在仓库根目录的 `app/acceptance/YYYY-MM-DD/`；采集方式与截图范围见 [验收说明](../app/acceptance/README.md)。

## 应用内更新

每次打开 App 时会在后台检查。「我的」导航和「关于」的版本行会用红点提示有可安装的新版本。也可在「我的 → 关于」手动检查，选择「下载并安装」后在 Android 安装页确认。首次从 App 内安装时，系统会要求单独授权。

Android 复用 Windows 分发的 Cloudflare R2 域名，APK 和清单放在 [Android 更新目录](https://cfr2.hunaochufang.xyz/android/)。每种 ABI 使用自己的 `latest-<abi>.json`，以 APK 中的 `versionCode` 判断新版。只有包名和签名证书与已安装版本一致的签名 APK 才能覆盖安装并保留数据。首次安装支持更新的版本后，后续才能从 App 内升级。

发布时先用同一把 Android 签名密钥生成下一版 APK，并提高 `versionCode`。下面命令从仓库根目录运行，读取 APK 的实际版本、ABI、SHA-256 和签名证书，生成本地 APK 与清单。

```powershell
uv run python scripts/publish_android_r2.py --apk <已签名的APK> --build-tools "$env:ANDROID_HOME\build-tools\36.0.0"
```

检查 `dist/android-release/` 后，发布时在同一命令加 `--publish`。脚本读取 Windows 发布已用的 `R2_*` 配置，先上传并校验 APK，再更新渠道清单。更新渠道发布后的版本号必须递增，签名必须一致。测试包和正式包应使用各自匹配的证书；不要把临时调试证书的包发到已使用其他证书的渠道。

## Web 服务

Android 客户端连接自建 Web 服务，沿用同一账号。Web 简历助手可在站点「我的面试」使用，其模型设置和运行说明见 [Web 使用与运维](../app/README.md)。
