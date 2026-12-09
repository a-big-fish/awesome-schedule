# Windows 开发规范

先读 [根治理](../AGENTS.md)。Windows 10/11 x64，使用 WPF 和 .NET 10 SDK。日常开发入口为 [AwesomeInterview.NativeDemo](AwesomeInterview.NativeDemo)，`AwesomeInterview.Desktop/` 是历史 WebView2 客户端。API 和同步契约见 [模块索引](../governance/architecture.md)。

从仓库根目录运行。

~~~powershell
dotnet build windows/AwesomeInterview.NativeDemo/AwesomeInterview.NativeDemo.csproj -c Release
dotnet run --project windows/AwesomeInterview.NativeChecks/AwesomeInterview.NativeChecks.csproj -c Release
~~~

变更影响日程、同步或会话时，验证离线缓存读取、待同步重试、账号切换和会话过期。涉及桌面窗体时，按影响验证 Windows 实际运行、DPI/多显示器、托盘、置顶与穿透。涉及安装或更新时，在隔离目录和测试账号校验旧数据、签名和升级路径。

Windows 维护者负责本端文档、`windows/acceptance/` 及 [Windows 日志](../logs/windows.md)。发布用 [Windows 发布手册](WINDOWS-RELEASE.md)，版本、签名、安装与三层分发在该手册集中维护。
