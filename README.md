# Awesome Schedule

## 开发与验收清单

- [x] Web、Windows、Android 统计看板基础功能
- [x] Windows 随身日程液态玻璃与独立文字自适应开关
- [ ] Windows 随身日程边界及闪烁回归验收
- [ ] Android 近期改动模拟器回归验收

### 待完成 PRD

- [ ] PRD 4.0 iOS 原生客户端首版适配（规划，工程准备中）
- [ ] PRD 3.3 简历审阅助手与外源 Skill 接入（规划）
- [ ] PRD 3.1 Web Tailwind 样式迁移与响应式适配（规划）
- [ ] PRD 3.0 日历本地优先架构优化（部分实施）
- [ ] PRD 2.9 面试场次记录与 AI 模拟复盘（规划）
- [ ] PRD 2.8 游客日程本地创建与登录同步（规划）
- [ ] Windows 自然语言入口 Windows 自然语言控制与语音悬浮入口（部分实施）

**开源的个人日程终端，支持三端同步。** Web 方便随地浏览，Windows 方便悬浮日程与电脑提醒，手机端方便语音速记。

[在线日程表](https://schedule.hunaochufang.xyz/my-schedule) · [下载客户端](https://schedule.hunaochufang.xyz/download) · [面经广场](https://schedule.hunaochufang.xyz/my-schedule/experiences/plaza) · [八股广场](https://schedule.hunaochufang.xyz/my-schedule/bagu/plaza) · [提交记录](https://github.com/a-big-fish/awesome-schedule/commits/main/)

Awesome Schedule is an open-source personal scheduling terminal with three-platform sync: use the Web app to browse and edit anywhere, keep a floating schedule and desktop reminders on Windows, and capture plans by voice on Android.

## 这是什么？

Awesome Schedule 是一个开源、可自建的个人日程终端：把工作、学习和生活安排放进同一张日历，在 Web、Windows 和 Android 之间同步。它不要求你一直打开一个网页：工作时可以把当天日程悬浮在桌面一角，到点由电脑提醒；出门时用手机按住说一句，核对转写后直接排进日历；需要完整编辑时再打开 Web 工作区。

- **Web**：打开浏览器就能查看和编辑，支持日/周/月视图、待安排、优先级、邀请解析、本地缓存与后台同步。
- **Windows**：原生悬浮日程，支持时间表、今日清单、本周打卡，置顶、透明度、鼠标穿透、系统通知提醒和纯离线模式。
- **Android**：语音速记，支持端侧/云端转写、核对后解析、系统提醒、离线缓存和待同步队列。
- **服务端**：FastAPI + PostgreSQL，可自建多用户站点；支持对象存储保存简历等文件。

可从 `main` 分支获取源码。游客可先试用示例日程或浏览面经广场列表，登录后进入自己的日程表。

## 适合谁

- 想要一个**桌面悬浮日程 + 到点提醒**、又不想被网页标签页绑住的人；
- 经常在**手机、电脑、网页**之间切换，需要三端同步的人；
- 希望**开源、可自建、数据在自己手里**的人；
- 求职季需要日程管理，并想顺带用**简历优化 / 模拟面试**辅助准备的人（附带模块，见下文）。

## 常见问题（FAQ）

**Awesome Schedule 是什么？**
Awesome Schedule 是一个开源的个人日程终端，支持 Web、Windows 和 Android 三端同步。Web 方便随地浏览，Windows 方便悬浮日程与电脑提醒，手机端方便语音速记。

**三端如何同步？**
使用同一个账号。Web 把日程和待安排保存在 IndexedDB，修改先显示再由待同步队列提交；Windows 支持纯离线模式，关闭并联网后补传；Android 支持离线缓存和待同步队列。联网后三端同步。

**Windows 版有什么特点？**
原生悬浮日程，支持时间表、今日清单、本周打卡三种场景，可置顶、调透明度、空闲时鼠标穿透、临时解锁；到点通过 Windows 系统通知提醒；支持纯离线模式和应用内更新。

**Android 版有什么特点？**
按住说话快速记录，支持端侧 Zipformer 和云端转写；核对文字后在本机按规则解析，也可以切到云端模型；支持系统提醒、离线缓存和待同步队列。

**Web 版需要安装吗？可以自建吗？**
不需要安装，浏览器打开即可。服务端基于 FastAPI，可配合 PostgreSQL 和对象存储自建多用户站点，见「自建 Web」。

**面试和简历功能是重点吗？**
面试与简历是日程之外的附带模块，目前不是项目的主要竞争力。其中「根据简历进行优化」（简历分析）和「根据简历进行问答」（模拟面试）有一些设计，适合求职季辅助；面经整理、八股广场和我的面试作为补充。

**是否开源、免费？**
代码采用 MIT License，可自建；第三方资源保留各自版权与许可证。

**支持 iOS 吗？**
iOS 处于适配准备阶段，暂无可下载版本，见 [iOS 开发目录](ios/README.md)。

## English overview

Awesome Schedule is an open-source personal scheduling terminal with three-platform sync. Use the Web app to browse and edit your calendar anywhere, keep a floating schedule with desktop reminders on Windows, and capture plans by voice on Android. It is self-hostable (FastAPI + PostgreSQL), supports local-first caching and background sync, and includes optional resume analysis and mock-interview tools for job seekers.

Keywords: open-source calendar, personal schedule, self-hosted calendar, Windows floating calendar, Android voice notes, three-platform sync, FastAPI, WPF, Kotlin, resume optimization, mock interview.

## 三端愿景

同一个账号可以在 Web、Windows 和 Android 上接着处理自己的日程。Web 方便随地浏览，Windows 方便悬浮日程与电脑提醒，手机端方便语音速记：出门时用手机记下一件事，回到电脑用网页补齐细节，工作时用桌面的随身日程留意接下来的安排。

### Web · 打开浏览器就能查阅和编辑

无需下载安装客户端。临时换一台设备也能打开日历，查看和编辑日程、整理待安排事项、填写备注；需要完整工作区时，网页版提供日/周/月视图、优先级、邀请解析和本地缓存。 [在线日程表](https://schedule.hunaochufang.xyz/my-schedule) · [Web 使用与运维](app/README.md)

### Windows · 零打扰的桌面随身日程

工作时把当天的安排留在桌面一角，抬眼就能看到当前时间和接下来的任务。悬浮日程可在时间表、今日清单和本周打卡之间切换，支持置顶、透明度调节、极简深色等外观和空闲时鼠标穿透，点击下层窗口可以照常工作。要操作日程时，再临时解锁；到点通过 Windows 系统通知提醒。 [下载 Windows 版](https://schedule.hunaochufang.xyz/download/windows) · [Windows 使用说明](windows/README.md)

<p align="center">
  <img src="assets/readme/windows-floating-calendar.jpg" width="49%" alt="壁纸场景：清透描边的随身日程浮在桌面壁纸上，显示时间表与当前时间">
  <img src="assets/readme/windows-floating-over-work.jpg" width="49%" alt="工作窗口场景：极简深色时间表浮窗叠在合成工作文档上">
</p>
<p align="center">
  <img src="assets/readme/windows-floating-today.jpg" width="49%" alt="今日清单场景：极简深色浮窗列出当天日程与独立待办，可勾选完成或添加待办">
  <img src="assets/readme/windows-floating-week.jpg" width="49%" alt="本周打卡场景：极简深色浮窗用周一到周日点阵展示重复事项和本周完成进度">
</p>

截图中的日程为合成示例数据。可在「设置与版本 → 离线与同步」开启纯离线模式，只使用本机缓存和待同步队列；关闭并联网后再同步多端。

### Android · 随手说一句，核对后排进日历

手机端优先做好现场记录。按住说出时间和事项，松手后核对转写，再预览并确认日程。断网或云端识别失败时，手机上的 Zipformer 可以接手音频转文字；核对后的文字默认在本机按规则解析，也可以切到云端模型。已缓存的日程可以查看，支持的修改先保存在本机，恢复联网后同步。完成日程时可以补充图文备注，日程详情按顺序显示备注图片。中文口语时间、原生日历和系统提醒也按手机场景优化。 [下载 Android 版](https://schedule.hunaochufang.xyz/download/android) · [Android 使用与构建](android/README.md)

<p align="center">
  <img src="assets/readme/android-calendar-day.jpg" width="270" alt="Android 日历日视图：切换日、周、月，时间轴展示跨天事项，底部按住说话新建日程">
  <img src="assets/readme/android-event-detail.jpg" width="270" alt="Android 日程详情：备注图片、提醒设置和备注完成入口，备注示例已模糊处理">
  <img src="assets/readme/android-quick-record.jpg" width="270" alt="Android 快速记录：核对转写文字后解析并预览日程">
</p>

## Web 日程与待安排

- **安排和查看**　在日、周、月间切换，用左侧小日历跳到指定日期。日视图并排显示重叠事项，周、月视图连续展示跨天任务。支持重复日程、工作时段、跳过周末、完成与恢复。可以手动录入，也可以粘贴会议邀请，核对解析结果和时间冲突后保存。
- **长按拖动优先级**　在日视图长按日程卡片约 0.8 秒，再左右拖动。重叠时，高优先级靠近时间栏并使用更醒目的样式。优先级为 1–20，同分的卡片也可以调整左右顺序。编辑卡片中的滑块同样可以设置优先级。
- **拖动「待安排」浮窗**　还没定时间的事项先用「添加 idea」记下来。浮窗有事项时显示数量和首条预览，空时直接提供录入入口。拖动浮窗可换位置，浏览器会记住摆放位置，从浮窗打开事项后也可以选定时间，把它变成日程。
- **先改本机，后台同步**　Web 把日程和待安排保存在 IndexedDB。已有缓存时可以本地翻日历，常用修改先更新界面，再借助待同步队列提交。断线时已缓存的内容仍可使用，恢复连接后继续同步。

![Web 日视图，左侧快速日历，中间是跨天与分优先级的任务，右侧是近期安排。](assets/readme/web-calendar-day.png)

<details>
<summary>查看待安排浮窗的空状态</summary>

![日历右下角显示可拖动的添加 idea 入口。](assets/readme/web-idea-bubble.png)

</details>

## 面试与简历（附带模块）

> 面试与简历是日程之外的附带模块，目前不是项目的主要竞争力。相对有设计的是两块：**根据简历进行优化**（简历分析）和**根据简历进行问答**（模拟面试）。面经整理、八股广场和我的面试作为求职季的补充。

- **简历分析（根据简历进行优化）**　选择「简历分析」逐条检查技术栈、项目职责、量化证据、句式和篇幅，建议可定位到 PDF 页；空泛项目会给出 `[示范改进（仅作参考）]`，不会把示范写成用户真实经历。分析历史按简历和账号隔离。
- **模拟面试（根据简历进行问答）**　在「我的面试 → 简历助手」里选择「模拟面试」。面试官围绕简历项目、八股和追问链提问，回答后自动分析缺失点并生成下一题；可查看历史面试、恢复进行中的场次。没有足够可验证技术样本时只给结束和鼓励，不伪造技术正确率或空泛建议。
- **我的面试**　集中查看面试安排、入会链接和当前 PDF 简历，给一场面试关联对应的面经。
- **面经整理**　可逐题记录、粘贴全文或导入 Markdown、文字层 PDF。保留多级追问、现场回答和复盘答案，支持预览及导出 Markdown 或 PDF。选择公开的记录可在面经广场按公司浏览。
- **八股广场**　按技术方向、知识点和深度筛选标准八股卡片，支持「过关模式」隐藏答案自测和「背题模式」显示答案复习；重要题目可标注重点并写私人笔记。卡片区分已核验/草稿，答案默认模糊，点击后展开。广场支持自动筛选和滚动懒加载，避免一次加载全部题库。
- **自定义模型**　可添加 OpenAI 兼容接口并选择一个或两个模型对照分析；模拟面试和简历分析共用账号模型配置，不把两套业务服务耦合。日程和面经的常用功能无需配置模型。 [模型与运维说明](app/README.md)

## 下载与更新

Windows 和 Android 在同一仓库维护，各自构建和发布。下载页显示当前版本、签名说明和 SHA-256 校验值。

- **Windows** 支持 EXE 快速安装和 MSI 自选目录。应用内通过 Velopack 检查更新。 [下载 Windows 版](https://schedule.hunaochufang.xyz/download/windows) · [Windows 发布流程](windows/WINDOWS-RELEASE.md)
- **Android** 提供 ARM64 APK。已安装版本可从「我的 → 关于」检查更新。 [下载 Android 版](https://schedule.hunaochufang.xyz/download/android) · [Android 构建与发布](android/README.md#应用内更新)

## 开发进展

### 已完成

- **日历与日程编辑**　日、周、月视图支持跨天展示、重叠并排和快速跳日。已接入邀请解析、参考资料、个人工作时段、跳过周末、重复任务，以及完成、恢复和逾期处理。完成时可补充图文备注，重复日程按日期单独记录，恢复时只清除当次备注。
- **优先级与待安排**　日程可设置 1–20 级优先级，日视图支持长按调整优先级和同级顺序。待安排浮窗可拖动并记住位置，idea 可直接排入日历。
- **本地读取与后台同步**　Web 日历和待安排从 IndexedDB 读取已有数据，修改先显示，再由队列提交。增加幂等回执、失败退回和断线恢复。数据库暂时不可用时，网页可打开并继续使用已有缓存。Web、服务端和原生客户端用共享样例检查日视图行为。
- **面试与面经**　面试列表支持搜索、筛选和分页。面经支持多级追问、全文解析、文件导入和 Markdown／PDF 导出，公开面经可按公司浏览。
- **八股与模拟面试**　八股广场已接入 1600+ 标准卡片，支持自动筛选、懒加载、过关/背题模式、答案模糊与重点标注。模拟面试接入简历项目、C1/C2 追问链和历史恢复；无可靠技术样本时不生成空报告。
- **简历分析与示范改进**　简历助手只保留「模拟面试」「简历分析」两个入口。分析建议可定位原文页，空泛项目提供醒目的参考示范，但不冒充用户真实经历；分析历史按简历隔离。
- **真实模型追问验收**　用合成简历跑完 3 场景 ×10 轮真实模型测试，修复 C2 通用改写覆盖具体追问的问题；最终重复问题 0、严重跑偏 0。 [Web 开发日志](logs/web.md)
- **Windows 桌面随身日程**　原生悬浮时间表支持时间表、今日清单、本周打卡三种场景与极简深色外观，可置顶、调透明度、空闲穿透和临时解锁，支持托盘运行与应用内更新。
- **纯离线模式**　Windows 设置中可切换纯离线模式：日程、待办、待安排和打卡先保存在本机，关闭并联网后补传；多端同步、面经广场、模型解析、上传和版本更新需要关闭离线模式并联网。首次开启前需登录一次并生成缓存。
- **Android 快速记录**　支持语音转写、核对文本、本机规则解析、预览日程和确认保存。端侧语音识别、加密待同步队列和系统提醒已有验收记录。 [语音验收](app/acceptance/2026-12-03/android-baidu-asr/README.md) · [提醒验收](app/acceptance/2026-12-02/android-reminders-usb/README.md)
- **性能排查**　增加按页面和客户端区分的请求监测，记录简历助手首条建议的耗时。面经列表在一次查询中读取摘要、题目数和总数。

### 待完成

- **iOS 适配**　已建立[开发目录与 PRD 校准清单](ios/README.md)，尚无可下载版本。
- **跨设备日程同步**　评估独立资源的增量拉取与删除同步，明确多设备同时修改的处理方式，再逐步移除旧接口。
- **网页多端适配**　用 Tailwind 整理现有样式，保持视觉一致，并验证桌面、平板和手机布局。
- **游客日程与面经复习**　允许游客先保存自己的日程，登录后合并；补充逐题 AI 复习和记忆卡片。
- **模拟面试复盘评分**　继续补充按企业/岗位的样本分层、复盘评分和长期训练统计；当前已有实时追问、历史恢复和“无可靠样本不生成指标”的结束页。
- **原生客户端验收**　Android 已验证后台熄屏与断网后的系统提醒，继续覆盖进程终止、设备重启及省电场景。Windows 继续核对旧版迁移、不同显示器和缩放比例下的随身日程，以及正式安装包签名。

## 自建 Web

服务端需要 Python 3.10+ 和 [uv](https://docs.astral.sh/uv/)。在仓库根目录运行。

```bash
cp .env.example .env
uv sync
uv run awesome-schedule
```

常驻运行使用上面的单进程命令，按 Ctrl+C 停止。已有启动脚本若直接调用 Uvicorn，请去掉 `--reload`。本地开发需要热重载时用 `uv run awesome-schedule --reload`，只扫描 `app/`。热重载模式下看到 `Finished server process` 仅说明工作进程已结束，还需等到 `Stopping reloader process` 才释放端口。

PowerShell 使用 `Copy-Item .env.example .env`。打开 [本机日程表](http://127.0.0.1:8291/my-schedule)。示例配置使用 `APP_MODE=local` 与 `STORAGE_BACKEND=memory`，重启会清除内存记录。需要持久化时使用 PostgreSQL，也可以配合 RustFS 或 MinIO 保存简历等文件。

要部署多用户个人站点，设置 `APP_MODE=public_personal`、持久化存储和 HTTPS `PUBLIC_BASE_URL`。通过 `REGISTRATION_MODE` 配置注册方式，按需启用邀请码、邮箱验证与 SMTP。开发服务器仅用于本地调试。

## 开发

`main` 是开发和集成主线。`app/` 是 Web 服务、页面和 API，`android/` 与 `windows/` 分别是原生客户端工程。`tests/` 包含 Web、接口和跨端契约测试。开发任务从主线创建临时分支。 [根治理](AGENTS.md) · [模块索引](governance/architecture.md)

```bash
uv run pytest -q
node --test tests/js/*.test.cjs
```

## 反馈问题

**感谢你愿意花时间反馈！** 提交 issue 时请使用[问题反馈模板](https://github.com/a-big-fish/awesome-schedule/issues/new?template=bug_report.yml)，至少填写：

- **平台**：web / win app / android app
- **问题描述**：发生了什么、怎么复现、期望结果、版本或环境
- **建议**（可选）：你希望我们怎么改进

截图或录屏可以直接拖进描述框。缺少平台或问题描述的 issue，可能会被要求补充信息后再处理。

`.env`、运行数据、日志、签名材料和真实简历留在本机。项目代码采用 [MIT License](LICENSE)，第三方资源保留各自的版权与许可证。

## 关键词

个人日程、开源日历、自建日程、三端同步、Web 日程、Windows 悬浮日程、电脑提醒、Android 语音速记、语音转文字、待安排、优先级、FastAPI、PostgreSQL、WPF、Kotlin、简历优化、简历分析、模拟面试、面经、八股、求职日程。
