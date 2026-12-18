# Windows 托盘圆角菜单与原生消息提醒验收

本轮处理两条反馈：托盘右键菜单改为圆角样式；提醒改用 Windows 原生 Toast 通知，并支持延后操作。

## 环境

- Windows 11、1920×1080 主屏（100% 缩放）、Release 构建。
- 构建：`dotnet build windows/AwesomeInterview.NativeDemo/AwesomeInterview.NativeDemo.csproj -c Release` 通过。
- 检查：`dotnet run --project windows/AwesomeInterview.NativeChecks/... -c Release` 391 项通过。

## 改动

### 托盘右键菜单圆角

- 移除 WinForms `ContextMenuStrip`，新增 `Desktop/TrayMenu.cs`：WPF 无边框透明窗口，`Border` 圆角 12、白底、1px 边框、阴影；菜单项圆角 8、悬停高亮、禁用态半透明；按光标位置弹出并限制在屏幕工作区内，失焦或 Esc 关闭。
- `DesktopIntegration` 改为在 `NotifyIcon.MouseUp` 右键时调用 `ShowTrayMenu`，菜单项与原来一致（打开主窗口 / 开启或关闭随身日程 / 恢复随身日程交互 / 设置 / 退出应用）。
- 截图：[tray-menu.png](tray-menu.png)。

### 原生消息提醒

- 新增 `Desktop/WindowsToast.cs`：使用 WinRT `ToastNotificationManager` 发送 `ToastGeneric` 通知，带「延后 1 分钟 / 5 分钟 / 15 分钟」操作按钮；`App.Main` 启动时设置进程 AUMID `velopack.AwesomeInterviewWindows`（与 Velopack 安装快捷方式一致）。
- `DesktopReminders` 优先走原生 Toast；Toast 不可用（例如未通过安装快捷方式启动的开发构建）时回退到托盘气泡。点击 Toast 打开对应日程；点击延后按钮把提醒加入延后队列，由每分钟的提醒检查再次弹出。
- 「设置与版本 → 桌面行为」新增「发送测试提醒」按钮，便于确认系统通知是否可用。
- 截图：[toast-test.png](toast-test.png)（原生 Toast，含三个延后按钮）。

## 验证说明

- 原生 Toast 需要进程通过带 AUMID 的安装快捷方式启动；开发构建直接从 `bin/` 启动时系统返回 `0x80070490`，此时自动回退到托盘气泡。正式安装版通过快捷方式启动，Toast 正常显示。
- 托盘菜单通过设置页临时测试按钮截图验证，验证后已移除该按钮；托盘图标右键走同一 `ShowTrayMenu` 路径。
- 未验证：多显示器下的菜单定位、Toast 延后按钮的完整计时链路（只验证了按钮显示与通知弹出）。
