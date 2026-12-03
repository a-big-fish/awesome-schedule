# Android 百度 ASR 与 Zipformer 回退验收

2026-12-03，Android 13 小米真机通过 USB 安装隔离验收包 9031。手机扬声器播放合成语音「明天下午三点到四点开会」。第一次使用实际百度 ASR，第二次由隔离服务器返回 422，再由手机识别。两次使用相同的合成句子。

| 截图 | 验收内容 |
| --- | --- |
| `01-recording-disclosure.png` | 录音时说明松手后会通过应用服务器使用百度云转写。 |
| `02-baidu-transcript.png` | 百度正确识别原句，App 显示结果并等待手动确认。 |
| `03-zipformer-fallback.png` | 模拟百度失败后显示本机转写。该次 Zipformer 将「明天」听成「今天」。 |
| `04-separate-schedule-preview.png` | 点击「解析并预览」后发起独立的日程解析请求，根据实际提交文本生成草稿。 |
| `05-cloud-timings.png` | 百度服务调用 1,098.1 ms，松手到文字显示 1,720 ms。 |
| `06-fallback-timings.png` | 模拟百度失败后，冷启动的 Zipformer 回退 3,639 ms，松手到文字显示 3,889 ms。 |

这些值是单次验收样本。服务端全量测试 441 项通过，1 项跳过，覆盖旧客户端路径、显式请求百度、鉴权、百度错误和超时返回。
