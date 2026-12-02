# Android 语音记录 UI 验收

2026-12-01，Android 15 API 35 模拟器 `emulator-5554`，1080×1920 / 420 dpi。使用 `dashboard-home` 合成首页；语音层通过 adb 注入手势触发，不含真实用户数据。

## 截图

| 文件 | 检查内容 |
| --- | --- |
| 01-home-voice.png | 首页底部「按住说话，新建日程」入口 |
| 02-hold.png | 长按后蓝色渐变；静默时波形保持静止的小基线，检测到声音才闪动；显示「松手发送，上滑取消」 |
| 03-cancel.png | 上滑超过阈值转红色渐变、显示「松手取消」 |
| 05-mic-permission.png | 首次长按请求麦克风权限，提示先授权再按住 |
| 14-my-page.png | 独立「我的」页：昵称、上下班时间、同步状态与模型配置入口 |
| 15-my-page-bottom.png | 模型配置、自动版本、退出登录都从「我的」进入 |
| 16-my-logged-out.png | 未登录时直接进入「我的」，由页面里的「登录」按钮登录；不再弹登录框 |

## 已核对

- 语音层为原生 View + GradientDrawable + ValueAnimator 波形，无第三方库、无 WebView。
- 波形由录音 RMS 驱动：静默时静止低基线，检测到声音才启动动画；松手/取消停止并复位。
- 按住时导航隐藏、松手/取消恢复；上滑约 68dp 进入取消区。
- 首次长按会请求 `RECORD_AUDIO`；授权后 `PcmRecorder` 使用 `AudioRecord` 录 16 kHz/16-bit/单声道 PCM，松手停止并上传。
- 服务端新增 `POST /api/mobile/v1/speech/transcribe`，带登录/CSRF，把 PCM 交给百度一句话识别大模型；真实百度 Key 已用合成中文 WAV/PCM 验证返回「明天下午三点和字节面试。」。
- 快速记录框去掉系统 `SpeechRecognizer` 语音条；文本输入、解析、确认页保持可用。
- 转写结果写回输入框，失败显示可读错误并保留编辑。
- 「我的」是独立页面，不再使用对话框：资料/工作时间保存、后台任务约每 1 分钟同步（无常驻通知）、模型配置、版本、退出登录。
- 未登录启动或退出后落在「我的」页，由页面内「登录」按钮进入登录；昵称/邮箱的 JSON null 显示为空，不再出现字符串 “null”。
- 右上角三点不再放退出登录；登录态过期统一清缓存并回到「我的」登录态。

## 未验收

- 模拟器没有真实麦克风输入，未做真机录音→上传→百度→转写的端到端截图；需在手机上验收。
- 手机通过公网服务器使用 ASR 需要先部署这版服务端；当前手机 APK 连 `schedule.hunaochufang.xyz`。
- sherpa-onnx 自建识别、离线待解析队列未开始。

## 配置

服务端 `.env`：

```env
BAIDU_API_KEY=...
BAIDU_SECRET_KEY=...
BAIDU_ASR_MODEL=qianfan-asr-v1
```

Key 不进 APK、不提交 Git；服务端用短期缓存的 Access Token 调百度。
