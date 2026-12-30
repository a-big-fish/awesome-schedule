# Awesome Schedule Android

Android 是 Awesome Schedule 的随身记录端。外出时可以按住说出一条安排，确认后排进日历。需要长时间查阅或详细编辑时，可以用同一账号在 Web 接着处理。 [下载 Android 版](https://schedule.hunaochufang.xyz/download/android) · [三端愿景](../README.md#三端愿景)

## 从语音到日程

1. 从日历或添加页按住说话，松手提交录音。录音中上滑可取消。
2. 登录且联网时，默认通过应用服务器调用百度 ASR，单次服务端尝试最多 4 秒；也可在「我的 → 模型与解析」关闭云端语音识别，直接用本机 Zipformer。配置个人 GLM Key 并开启语音直连后，录音从手机直接发智谱；直连失败一次后 30 分钟内改用本机 Zipformer，更新 Key 后立即恢复。断网、超时、服务错误或无结果时都回退到端侧 Zipformer。
3. 核对并修改转写文字，再点「解析并预览」。应用根据提交的文字生成日程草稿，确认后保存。语音识别和日程解析是两个阶段，本机文字解析不发起网络请求。若需要全程本机识别与解析，同时关闭云端语音识别和云端 GLM 解析。确认保存仍沿用账号和同步流程。

### 解析策略

- 默认在 Android 设备上用本机规则解析文字，无需登录、联网或请求服务端。支持日期、时段、相对时间、时长、跨天、地点和提醒等常用表达。无法确定的时间、多事项或重复规则请补充文字或手动填写。
- 在「我的 → 模型与解析」开启「使用云端 GLM 解析」后，才会请求服务端解析或个人 GLM。未登录、断网、限流和服务不可用时尝试本机规则。共享 Key 高峰期可能 10 秒以上。
- 配置个人 GLM Key 后，云端模式下由手机直连个人 GLM；个人 GLM 关闭 thinking（`thinking: disabled`），只补充日程类型/岗位/备注，时间仍由规则校验。
- 「这周每天」「这个月每天」按一个多日任务处理，不会创建重复日程。

## 原生日历与本地数据

- 日历支持日、周、月视图。周视图默认以选中日期为第一天显示三列，两指缩小可切回七天周视图；下拉或点击箭头可展开月概览，再下拉可进入带卡片的全屏月历。可拖动「今」按钮并点它回到当天，点击时间轴卡片可查看详情。
- 日程、待安排和待办写入设备加密缓存后立即显示。有网络时立即提交操作，断网后按队列重试。语音确认保存走同一套流程。
- App 在前台打开且已登录时接收服务端变更通知，收到新版本便拉取日历。退到后台时关闭连接，保留 JobScheduler 同步，系统可能合并或延迟后台任务。通知暂不可用、网络恢复或重新打开时，App 会通过正常日历接口补齐。
- 语音转写可以在本机完成，在线解析增强、面经导入和写入、简历上传依赖服务连接。
- 系统提醒已在 Android 13 真机验证后台熄屏和断网后的通知。进程终止、重启与特殊电源管理场景仍待验收。 [真机提醒记录](../app/acceptance/2026-12-02/android-reminders-usb/README.md)

默认构建版本号包含提交信息和构建时间，可在「我的 → 关于」查看。发布时可用 `-PversionCode` 和 `-PversionName` 指定版本。

## 八股广场（记忆卡片）

面经页顶部导航的「逛八股广场」是一问一答的记忆卡片：

- 正面显示分类、难度、技术栈、收藏状态和进度（第 N / 总数）；轻点卡片翻到反面。
- 反面按顺序显示答案要点（区分必答与补充）、参考答案、常见错误、追问方向和个人笔记，内容可滚动，底部「‹ 回到问题」翻回正面。
- 底部「上一张 / 下一张」翻卡；「收藏」写回 `annotation`；「记住了 / 没记住」提交 `good / again` 复习评级，成功后显示「已复习 N 次 · 下次复习 … · 间隔 N 天」。这些字段来自 `POST /api/mobile/v1/bagu/{card_id}/review`，先原样展示，为后续接艾宾浩斯遗忘曲线排期预留。
- 筛选行按技术栈（`technology`）和关键词（`q`）重新加载；空结果、加载失败和重试都有对应界面。

调试验收包在接口返回空列表、且没有筛选条件时，会用打包进 assets 的 `tests/fixtures/bagu_cards_v1.json` 第一张合成卡兜底，并在卡片上方标注「本机合成卡片 · 仅用于界面验收」。这份资源只随 debug 构建打包，正式包遇到空列表直接显示空状态。合成夹具 `android/tests/ui_refresh_fixture.py` 用 `--bagu cards|empty|error` 切换八股数据，分别验证正常列表、空列表兜底和失败重试。

## 桌面快捷方式与日程组件

- 首次打开 App 后，长按桌面图标可直达「今天日程」「新建日程」和「面经广场」。系统启动器决定展示位置和可显示的数量。
- 通过「我的 → 桌面组件」发起添加，或在系统桌面长按空白处，从「小组件」里选「日程一览」。
- 长按组件并拖动边缘可切换三种高度。一行显示今日最高优先级的未完成事项。中档可在日程表和待办清单之间切换。大档同时展示日程表、待办清单和语音记日程入口，列表可滚动。
- 组件读取本机缓存，默认隐藏日程和待办标题。点击组件「设置」可改显示模式和标题可见性，暂无当前账号的缓存时会提示打开 App。

## 本地构建

需要 JDK 17 或 21、Python 3.10+、Android SDK Platform 36、Build Tools 36，以及首次准备依赖所需的 GitHub 和 Google Maven 网络访问。

```powershell
$env:JAVA_HOME = 'C:\Program Files\Java\jdk-17.0.13'
$env:ANDROID_HOME = Join-Path $env:LOCALAPPDATA 'Android\Sdk'
python scripts/prepare_asr.py
.\gradlew.bat assembleDebug -PserverOrigin=https://your-domain.example
```

将 `your-domain.example` 换成自己的 HTTPS 服务域名，默认值为 `https://example.invalid`。调试 APK 位于 `app/build/outputs/apk/debug/`。首次登录需要服务器运行；断网、无会话或登录态过期时直接读取本机缓存，不需要锁屏验证。真机提醒的验收范围见上文。

顶部应用名称可进入面经广场、我的面试和「我的」。底部「我的」是独立原生页：统计看板、个人资料、同步状态、本机缓存清理、模型与解析、桌面组件、版本和退出登录。统计看板位于页面顶部，用四条平滑曲线展示最近 30 天每日完成、未完成、过期未完成与新建数量（按 Asia/Shanghai 统计），需要联网读取；加载中、失败重试、空数据与未登录都有对应提示。模型与个人 GLM Key 合并在同一张「模型与解析」卡片；已配置 Key 时显示删除入口，未配置时显示新增/粘贴。解析默认本机规则，可切换云端 GLM；个人 GLM 关闭 thinking。登录态过期只清会话，保留本机缓存并直接离线查看；主动退出登录才清除本机缓存。日历提供日、周、月视图，顶部日期可快速跳转。顶栏「待同步修改」可查看待推送及失败操作。面经可在原生界面编辑、导入和导出，PDF 预览可保存当前页 PNG 或整份 PDF。

调试构建可以加 `-PemulatorFixture=true`，以独立应用 ID 连接 Android 模拟器宿主机的 `127.0.0.1:8878`。此模式用于合成数据验收。发布构建要求 HTTPS。

构建默认打包 `arm64-v8a`，模拟器验收模式默认打包 `x86_64`。可用 `-PasrAbi=armeabi-v7a` 等参数构建指定架构。准备脚本校验官方 AAR 和模型归档的 SHA-256，只提取一套权重及词表。已有归档可通过 `--archives-dir` 指向本地目录。生成文件位于被 Git 忽略的 `app/asr/`。

语音引擎使用 [sherpa-onnx 2.0.3](https://github.com/k2-fsa/sherpa-onnx/releases/tag/v2.0.3)，识别使用 [中英混合流式 Zipformer small](https://k2-fsa.github.io/sherpa/onnx/pretrained_models/online-transducer/zipformer-transducer-models.html#sherpa-onnx-streaming-zipformer-small-bilingual-zh-en-2023-02-16-bilingual-chinese-english)。引擎和[原始模型](https://huggingface.co/csukuangfj/k2fsa-zipformer-bilingual-zh-en-t)采用 Apache-2.0 许可。ONNX Runtime 采用 MIT 许可。

备注图片与文字按原顺序显示在日历快速预览和日程详情。联网登录后自动读取，失败时可以点击「重试加载图片」。编辑日程时保留备注中的图片标记。可从仓库根运行 `python android/tests/note_image_fixture.py --fail-first`，使用独立验收包和本地合成账号测试图片加载及重试。

每轮 Android 开发的页面截图保存在仓库根目录的 `app/acceptance/YYYY-MM-DD/`；采集方式与截图范围见 [验收说明](../app/acceptance/README.md)。八股广场的记忆卡片验收记录见 [2026-12-11 八股广场](../app/acceptance/2026-12-11/android-bagu-plaza/README.md)。

## 应用内更新

每次打开 App 时会在后台检查。「我的」导航和「关于」的版本行会用红点提示有可安装的新版本。也可在「我的 → 关于」手动检查，选择「下载并安装」后在 Android 安装页确认。首次从 App 内安装时，系统会要求单独授权。

Android 复用 Windows 分发的 Cloudflare R2 域名，APK 和清单放在 [Android 更新目录](https://cfr2.hunaochufang.xyz/android/)。每种 ABI 使用自己的 `latest-<abi>.json`，以 APK 中的 `versionCode` 判断新版。只有包名和签名证书与已安装版本一致的签名 APK 才能覆盖安装并保留数据。首次安装支持更新的版本后，后续才能从 App 内升级。

正式包在 android 目录执行 `./gradlew.bat assembleRelease "-PserverOrigin=https://schedule.hunaochufang.xyz" "-PversionCode=<递增编号>" "-PversionName=<版本>"`，再执行 zipalign 和 apksigner。发布脚本拒绝可调试包和仍使用默认占位地址的包。发布时先用同一把 Android 签名密钥生成下一版 APK，并提高 `versionCode`。下面命令从仓库根目录运行，读取 APK 的实际版本、ABI、SHA-256 和签名证书，生成本地 APK 与清单。

```powershell
uv run python scripts/publish_android_r2.py --apk <已签名的APK> --build-tools "$env:ANDROID_HOME\build-tools\36.0.0"
```

检查 `dist/android-release/` 后，发布时在同一命令加 `--publish`。脚本读取 Windows 发布已用的 `R2_*` 配置，先上传并校验 APK，再更新渠道清单。更新渠道发布后的版本号必须递增，签名必须一致。测试包和正式包应使用各自匹配的证书；不要把临时调试证书的包发到已使用其他证书的渠道。

发布命令可重复传入 `--release-note "本次改动"`，最多六条。客户端发现新版本时会在「我的 → 关于」展示这些说明。暂存与上传使用同一组说明，确保检查过的清单与发布内容一致。

正式渠道发布 ARM64 APK。上传后匿名读取公网 `/android/latest-arm64-v8a.json`，核对版本号、文件名、签名指纹和 SHA-256；取公开 APK 验证文件与哈希。APK、生成的清单和签名材料存放在本地发布环境。独立包名的模拟器验收 APK 仅用于本机测试。发布次数约定见 [Android 规范](AGENTS.md)。

## Web 服务

Android 客户端连接自建 Web 服务，沿用同一账号。Web 简历助手可在站点「我的面试」使用，其模型设置和运行说明见 [Web 使用与运维](../app/README.md)。

## 开发记录

Android 每次功能、修复和验收的详细问题、方法与验证记录见 [logs/android.md](../logs/android.md)。
