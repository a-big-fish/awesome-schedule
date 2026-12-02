# Android 个人 GLM Key 与解析回退验收

2026-12-02，USB 真机 Xiaomi `23124RN87C`（Android 13，720×1600），安装独立验收包 `xyz.hunaochufang.awesomeinterview.acceptance`。服务端通过 `adb reverse tcp:8878 tcp:8878` 连接本机合成 fixture；个人 GLM 使用本机 mock 端点（`-PmockPersonalGlm=true`，8879），未使用、未记录任何真实 Key。

## 截图

| 文件 | 检查内容 |
| --- | --- |
| 01-rules-fallback-notice.png | 共享 GLM 回退到规则解析后，底部短时提示「可在『我的 → 日程解析』配置个人 Key」 |
| 02-schedule-glm-settings.png | 「我的 → 日程解析」卡片：说明服务端并发优先、个人 Key 可提高质量、Key 仅加密保存在本机 |
| 03-personal-glm-configured.png | 配置个人 Key 后，卡片显示「已在本机配置 · 优先使用个人 GLM」 |
| 04-personal-glm-preview.png | 个人 GLM 补充类型后的确认页（mock 数据，非真实模型结果） |
| 05-personal-provider-unavailable.png | 个人 GLM 不可用时回退规则，并提示检查 Key |

个人 Key 输入弹窗开启了 `FLAG_SECURE`，系统截图会得到空白，因此不提供弹窗截图；Key 值也不会出现在任何验收材料中。

## 已实现

- 「我的」新增「日程解析」卡片；教程按钮打开 `https://bigmodel.cn/apikey/platform`。
- Key 加密保存到账号隔离的 `noBackupFilesDir`，不上传服务端、不写日志；可替换或移除。
- 有个人 Key 时，手机直接把待解析文字发给智谱 GLM（`GLM-4.7-Flash`，关闭 thinking，JSON 输出），只合并经原文校验的 `event_type/position/note`；随后仍由服务端规则给出时间边界。
- 服务端返回 `fallback_reason` 时，确认页底部显示 6.5 秒短提示，并提供「去配置 / 检查 Key」。
- 服务端新增 `use_shared_glm` 开关；个人解析成功时不消耗共享 GLM 并发。

## 未验收 / 注意

- 没有真实智谱 Key，未能验证真实个人模型的网络时延与输出；mock 覆盖了成功和不可用分支。
- 个人 Key 保存在手机上，Key 本身不上传；文字仍会发给智谱用于解析，同时服务端规则解析会收到同一段文字。
- 共享 GLM 并发、余额和限流属于服务端配置，不在 APK 内。
