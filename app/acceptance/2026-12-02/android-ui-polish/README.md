# Android 日视图与弹窗圆角验收

2026-12-02，USB 真机 Xiaomi `23124RN87C`（Android 13，720×1600），独立验收包 `xyz.hunaochufang.awesomeinterview.acceptance`；合成数据。

## 截图

| 文件 | 检查内容 |
| --- | --- |
| 01-day-current-time.png | 日视图进入后平滑滚动到当前时间（红色当前时间线附近，约 18:30） |
| 02-model-glm-combined.png | 「模型与解析」合并卡片：简历助手模型与个人 GLM 在同一块；已配置时显示状态与删除按钮 |
| 03-key-unconfigured.png | 删除个人 Key 后恢复未配置界面，重新出现「新增 / 粘贴个人 GLM Key」 |
| 04-rounded-dialog.png | 退出确认弹窗为圆角，操作按钮无直角边框 |

## 已实现

- 日视图首次/切换日期后，等布局完成约 260ms，再用 `smoothScrollTo` 滑到当前时间；同页刷新保留用户当前滚动位置。
- 个人 GLM 配置态与未配置态分离：配置后只显示「已配置 + 删除个人 GLM Key」，删除后重新出现新增/粘贴。
- 模型配置与 GLM 配置合并到「模型与解析」一张卡片；文案明确「个人 GLM 关闭思考模式（thinking disabled）」。
- 全局主题：AlertDialog、DatePickerDialog、TimePickerDialog 使用 22dp 圆角窗口背景；默认 Button/对话框按钮使用圆角背景或圆角涟漪，不再出现直角边框。

## 未覆盖

- 系统权限弹窗由 MIUI 绘制，不受应用主题控制。
- 个人 GLM 真实 Key 的网络时延未在真机验证。
