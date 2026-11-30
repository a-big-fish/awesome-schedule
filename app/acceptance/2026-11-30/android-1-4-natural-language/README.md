# Android 1.4 自然语言快速记录验收

2026-11-30，Android 15 API 35 模拟器 `emulator-5554`，1080×1920 / 420 dpi（411×731 dp）。全部为合成账号、合成指令与合成日程，不含真实用户资料。

## 截图

| 文件 | 检查内容 |
| --- | --- |
| 01-home.png | 顶部新增快速记录麦克风入口；首页显示已保存的合成日程 |
| 02-quick-record.png | 底部快速记录面板：输入框、横向长按语音条、解析按钮 |
| 03-filled.png | 合成中文指令预填；长按/点按说明与关闭入口 |
| 04-confirmation.png | 解析后的确认页：原文、可信度、面试类型、起止、假设与提醒警告；标题可直接修改 |
| 05-confirmation-missing.png | 缺时间指令：红色「需补充 时间」、工作时段推断、必须勾选「我已核对并补充解析结果」才能保存 |
| 06-saved-calendar.png | 确认保存后，12 月 1 日 15:00–16:00 的「字节面试」出现在日历 |
| 07-listening.png | 麦克风权限已授予时进入系统语音识别状态；顶部出现系统隐私指示 |
| 08-speech-unavailable.png | 模拟器没有可用语音服务时，保留输入并提示改用键盘 |
| 09-mic-permission.png | 首次使用请求 `RECORD_AUDIO`；系统语言为英文但应用文案保持中文 |

## 已核对

- `POST /api/mobile/v1/events/interpret` 为登录 + CSRF 保护的只读解析接口；返回 Pydantic 约束的 `EventDraft`，不写数据库。
- 文本「明天下午三点和字节面试，地点望京，提前半小时提醒」解析为面试、次日 15:00–16:00、地点望京、提前 1 小时；原文中「提前半小时」因模型只支持 10 分钟/1 小时/1 天而给出黄色警告。
- 解析结果始终进入原生「添加日程」确认页；用户可修改所有字段，点「确认并保存」才通过 `calendar-sync` 写入。
- 缺时间时解析为账号工作时段并标记 `missing_fields=["time"]`，保存按钮在勾选核对前不可用。
- 语音只调用系统 `SpeechRecognizer`；不保存/上传音频，不自建 ASR。模拟器无语音服务，因此只验证了权限、监听状态和错误降级，真实语音识别结果仍需真机验收。
- APK 为调试构建 `1.0.0-alpha3`；正式签名、升版、离线待解析队列和 Android 13+ 真机提醒未完成。

## 复现

1. 启动 `data/prd31-fixture-server.py`（监听 127.0.0.1:8878）。
2. 构建 `.\gradlew.bat assembleDebug -PemulatorFixture=true` 并安装 `app-debug.apk`。
3. 用 `fixture@example.com / fixture-password` 登录。
4. 点顶部麦克风，或使用 `--es acceptance_screen quick-record` / `quick-record-missing` 打开预填夹具。
5. 点「解析并预览」，核对确认页；修改后保存。
