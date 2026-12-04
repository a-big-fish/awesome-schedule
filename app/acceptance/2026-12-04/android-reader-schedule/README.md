# Android 面经详情、日程与语音验收

2026 年 12 月 4 日在小米 23124RN87C（Android 13，USB）运行独立验收包 9036。使用合成账号、面经、日程、API Key 和音频。

| 验收项 | 真机结果 | 截图 |
| --- | --- | --- |
| 面经详情 | 从广场打开独立详情页。线条层级显示三级追问，列表按提问顺序展示，返回保留广场。我的面经也可打开详情再编辑。 | [线条层级](01-experience-tree.png) · [列表](02-experience-list.png) |
| 周视图 | 选中日期直接显示首条日程标题，可打开当天全部日程。重叠卡片点开后，按标题和时段选择具体安排。 | [周视图](03-week-day-agenda.png) · [重叠日程](04-overlap-choices.png) |
| 日程详情 | 底部预览和详情页突出时段。详情页可编辑、标记完成，少用操作放至更多菜单。 | [预览](05-schedule-preview.png) · [详情](06-schedule-detail.png) · [编辑](07-schedule-edit.png) |
| Key 设置 | 指引展示智谱注册、实名、资源包与标准 API Key。账号可单独开启个人 Key 转写。安全输入弹窗不参与截图。 | [账号设置](08-glm-direct-setting.png) |
| 语音转写 | 真机向模拟智谱接口直传 WAV。接口返回 429 时使用本机 Zipformer。解析预览的备注保留「[语音识别结果]：」和转写全文。 | [模拟直连](09-glm-direct-transcript.png) · [备注](10-asr-note-prefix.png) · [本机回退](11-glm-unavailable-zipformer.png) |

应用服务器在个人 Key 路径上收到文本解析请求和耗时指标，没有收到录音。模拟接口验证了 Bearer 鉴权和 multipart WAV，真实智谱账号的语音额度与现场网络表现尚未验证。智谱公开 ASR 文档提供标准 API Key 鉴权，共享短期凭证未接入。

Android Debug 构建成功，完整项目测试 442 项通过、1 项跳过。
