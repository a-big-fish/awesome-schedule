# Android 语音记录 UI 验收

2026-12-01，Android 15 API 35 模拟器 `emulator-5554`，1080×1920 / 420 dpi。使用 `dashboard-home` 合成首页；语音层通过 adb 注入的按住/上滑手势触发，不含真实用户数据。

## 截图

| 文件 | 检查内容 |
| --- | --- |
| 01-home-voice.png | 首页底部白色圆角「按住说话」语音条；不遮挡导航 |
| 02-hold.png | 长按后全屏蓝色渐变、原生波形、麦克风图标与「松手发送，上滑取消」；导航隐藏 |
| 03-cancel.png | 上滑超过阈值转红色渐变、显示「松手取消」「已进入取消区」 |
| 04-release-sheet.png | 正常松手打开快速记录框；转写未接入时显示「语音转写接入中」，可直接编辑并解析 |

## 已核对

- 语音层为原生 View + GradientDrawable + ValueAnimator 波形，无第三方库、无 WebView。
- 按住时导航隐藏、松手/取消恢复；上滑约 68dp 进入取消区。
- 松手（非取消）打开 `NativeQuickRecord`；当前不预填文字，因为百度 ASR 尚未接入。
- 快速记录框已去掉系统 `SpeechRecognizer` 语音条，避免国内手机无服务时的误导；文本输入、解析、确认页保持可用。

## 未验收

- 真实录音、PCM 16k 采集、上传与百度一句话识别；需要服务端 `.env` 中的百度 API Key 或 Access Token。
- sherpa-onnx 自建识别。
- 真机长按触感、权限、弱网/取消时序。

## 下一步接入

服务端代理 `POST /api/mobile/v1/speech/transcribe`，Android 上传 16k/16-bit/单声道 PCM；服务端 Base64 后调用百度一句话识别大模型，返回 `{text}`。Key 不进入 APK。
