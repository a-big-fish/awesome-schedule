# Android · 备注图片验收

用独立包名的 x86_64 Debug APK 在 Android 10 模拟器登录合成账号。两轮构建版本与截图对应关系见 [manifest.json](manifest.json)。

- 验收服务按会话鉴权。初次图片请求返回 503，预览提示失败。 [失败状态](01-preview-error.png)
- 点击重试后，图片出现在两段文字之间。完整日程详情也显示图片。 [重试成功](02-preview-retried.png) · [详情](03-detail.png)
- 编辑页面保留原始图片标记，沿用跨端同步格式。 [编辑](04-edit-retains-marker.png)
- 移除新版字符串 API 依赖后重编 APK、覆盖安装，在模拟器重新打开合成日程，确认详情显示。 [最终回归](05-final-detail.png)
