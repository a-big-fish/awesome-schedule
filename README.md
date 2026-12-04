# Awesome Schedule

**一个开源的个人日程工作台。** 把工作、学习和求职安排放进同一张日历，记下还没定时间的想法，按优先级处理今天的事。遇到面试，还可以在这里读简历、记录追问和复盘。

[在线日程表](https://schedule.hunaochufang.xyz/my-schedule) · [面经广场](https://schedule.hunaochufang.xyz/my-schedule/experiences/plaza) · [下载客户端](https://schedule.hunaochufang.xyz/download) · [提交记录](https://github.com/a-big-fish/awesome-schedule/commits/main/)

Awesome Schedule is an open-source personal calendar. Use the Web app to read and edit without installing a client, leave the Windows calendar visible while you work, and capture new plans by voice on Android.

可从 `main` 分支获取源码。游客可先试用示例日程或浏览面经广场列表，登录后进入自己的日程表。

## 三端愿景

同一个账号可以在 Web、Windows 和 Android 上接着处理自己的日程。出门时用手机记下一件事，回到电脑用网页补齐细节，工作时用桌面的随身日程留意接下来的安排。

### Web · 打开浏览器就能查阅和编辑

无需下载安装客户端。临时换一台设备也能打开日历，查看和编辑日程、整理待安排事项、阅读面经。需要调整时间、填写备注或在 PDF 旁修改简历时，网页版提供完整的工作区。 [在线日程表](https://schedule.hunaochufang.xyz/my-schedule) · [Web 使用与运维](app/README.md)

### Windows · 零打扰的桌面随身日程

工作时把当天的安排留在桌面一角，抬眼就能看到当前时间和接下来的任务。悬浮日程支持置顶、透明度调节和空闲时鼠标穿透，点击下层窗口可以照常工作。要操作日程时，再临时解锁。 [下载 Windows 版](https://schedule.hunaochufang.xyz/download/windows) · [Windows 使用说明](windows/README.md)

### Android · 随手说一句，核对后排进日历

手机端优先做好现场记录。按住说出时间和事项，松手后核对转写，再预览并确认日程。断网或云端识别失败时，手机上的 Zipformer 可以接手音频转文字。已缓存的日程可以查看，支持的修改先保存在本机，恢复联网后同步。中文口语时间、原生日历和系统提醒也按手机场景优化。 [下载 Android 版](https://schedule.hunaochufang.xyz/download/android) · [Android 使用与构建](android/README.md)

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

## 面试、面经与简历

- **我的面试**　集中查看面试安排、入会链接和当前 PDF 简历，给一场面试关联对应的面经。
- **面经整理**　可逐题记录、粘贴全文或导入 Markdown、文字层 PDF。保留多级追问、现场回答和复盘答案，支持预览及导出 Markdown 或 PDF。选择公开的记录可在面经广场按公司浏览。
- **Web 简历助手**　「练一练」围绕上传的简历提问，可参考个人面经里的相关题目。「简历优化」在原文旁给改写建议并定位 PDF 页码，支持自定义模型、最多双模型流式对照和查看分析历史。日程和面经的常用功能无需配置模型。 [模型与运维说明](app/README.md)

## 下载与更新

Windows 和 Android 在同一仓库维护，各自构建和发布。下载页显示当前版本、签名说明和 SHA-256 校验值。

- **Windows** 支持 EXE 快速安装和 MSI 自选目录。应用内通过 Velopack 检查更新。 [下载 Windows 版](https://schedule.hunaochufang.xyz/download/windows) · [Windows 发布流程](windows/WINDOWS-RELEASE.md)
- **Android** 提供 ARM64 APK。已安装版本可从「我的 → 关于」检查更新。 [下载 Android 版](https://schedule.hunaochufang.xyz/download/android) · [Android 构建与发布](android/README.md#应用内更新)

## 开发进展

### 已完成

- **日历与日程编辑**　日、周、月视图支持跨天展示、重叠并排和快速跳日。已接入邀请解析、参考资料、个人工作时段、跳过周末、重复任务，以及完成、恢复和逾期处理。
- **优先级与待安排**　日程可设置 1–20 级优先级，日视图支持长按调整优先级和同级顺序。待安排浮窗可拖动并记住位置，idea 可直接排入日历。
- **本地读取与后台同步**　Web 日历和待安排从 IndexedDB 读取已有数据，修改先显示，再由队列提交。增加幂等回执、失败退回和断线恢复。数据库暂时不可用时，网页可打开并继续使用已有缓存。Web、服务端和原生客户端用共享样例检查日视图行为。
- **面试与面经**　面试列表支持搜索、筛选和分页。面经支持多级追问、全文解析、文件导入和 Markdown／PDF 导出，公开面经可按公司浏览。
- **简历助手**　基于上传的简历练习和改写，建议可定位到原文页。支持添加自定义模型、两个模型并排流式输出，以及回看分析历史。流式回答中途截断时保留已经验证的建议。
- **Windows 桌面随身日程**　原生悬浮时间表可置顶、调透明度、空闲穿透和临时解锁，支持托盘运行与应用内更新。
- **Android 快速记录**　支持语音转写、核对文本、预览日程和确认保存。端侧语音识别、加密待同步队列和系统提醒已有验收记录。 [语音验收](app/acceptance/2026-12-03/android-baidu-asr/README.md) · [提醒验收](app/acceptance/2026-12-02/android-reminders-usb/README.md)
- **性能排查**　增加按页面和客户端区分的请求监测，记录简历助手首条建议的耗时。面经列表在一次查询中读取摘要、题目数和总数。

### 待完成

- **跨设备日程同步**　评估独立资源的增量拉取与删除同步，明确多设备同时修改的处理方式，再逐步移除旧接口。
- **网页多端适配**　用 Tailwind 整理现有样式，保持视觉一致，并验证桌面、平板和手机布局。
- **游客日程与面经复习**　允许游客先保存自己的日程，登录后合并；补充逐题 AI 复习和记忆卡片。
- **模拟面试与复盘**　按企业、岗位和轮次归纳面经中的考察重点和追问方式，附来源和样本；用于简历优化及模拟面试，并补齐会后复盘与评分。
- **原生客户端验收**　Android 已验证后台熄屏与断网后的系统提醒，继续覆盖进程终止、设备重启及省电场景。Windows 继续核对旧版迁移、不同显示器和缩放比例下的随身日程，以及正式安装包签名。

## 自建 Web

服务端需要 Python 3.10+ 和 [uv](https://docs.astral.sh/uv/)。在仓库根目录运行。

```bash
cp .env.example .env
uv sync
uv run uvicorn app.main:app --reload --host 127.0.0.1 --port 8291
```

PowerShell 使用 `Copy-Item .env.example .env`。打开 [本机日程表](http://127.0.0.1:8291/my-schedule)。示例配置使用 `APP_MODE=local` 与 `STORAGE_BACKEND=memory`，重启会清除内存记录。需要持久化时使用 PostgreSQL，也可以配合 RustFS 或 MinIO 保存简历等文件。

要部署多用户个人站点，设置 `APP_MODE=public_personal`、持久化存储和 HTTPS `PUBLIC_BASE_URL`。通过 `REGISTRATION_MODE` 配置注册方式，按需启用邀请码、邮箱验证与 SMTP。开发服务器仅用于本地调试。

## 开发

`app/` 是 Web 服务、页面和 API，`android/` 与 `windows/` 分别是原生客户端工程。`tests/` 包含 Web、接口和跨端契约测试。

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
