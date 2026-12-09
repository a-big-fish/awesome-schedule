# Awesome Schedule for Windows

Windows 的重点是「零打扰」的桌面随身日程。可以把当天的时间表悬浮在桌面一角，工作时看一眼就知道下一项安排。悬浮组件支持置顶和透明度调节，空闲时可让鼠标点击穿透，操作日程前可以临时解锁。应用可在托盘运行。

当前原生版以 WPF／.NET 10 构建，也提供日历、面经、面试和简历工作区。可用同一账号在其他端继续查阅和编辑。 [三端愿景](../README.md#三端愿景) · [随身日程样式](AwesomeInterview.NativeDemo/PortableStyles/README.md) · [历史版本记录](NativeDemo-HISTORY.md)

## 下载与更新

[下载 Windows 版](https://schedule.hunaochufang.xyz/download/windows)提供 EXE 快速安装和 MSI 自选目录，具体入口随发布版本显示。GitHub 镜像提供 EXE 和 ZIP。下载页同时提供签名说明与 SHA-256 校验值。

从 ZIP 预览版迁移前，通过系统托盘菜单退出旧应用，再使用同一 Windows 账号运行 EXE。新版沿用原有的账号缓存、面经草稿、离线同步队列和随身日程外观目录。打开新版的「设置与版本 → 关于与版本」后，可查看当前版本、检查更新和阅读更新说明。选择「下载并重启」后，程序会在后台下载，保存本机数据后安装并重开。需要继续编辑时，可以先保存内容，再回到设置完成重启。

主窗口加载后会立即在后台检查更新。检查成功后每 30 分钟复查，失败后 2 分钟重试。发现新版本时，侧栏「设置与版本」和设置分类「关于与版本」会在文字右侧显示红点。切换页面后仍可回到「关于与版本」查看下载进度或重启安装。

## 存储行为

「设置与版本 → 存储行为」集中管理安装位置和本机数据：

- **安装目录**：显示当前 Velopack 安装根目录；选择「重新安装到其他目录…」会下载当前版本 MSI，退出后重装到新目录并自动重启。安装程序未识别目标目录时回退原目录。已安装用户不要在未卸载旧版的情况下手工复制安装目录。
- **数据目录**：账号缓存、同步队列、日志、桌面设置和备注图片缓存都位于可配置数据根。更换时应用先保存本机数据，再复制到新目录、写入固定 bootstrap 指针并自动重启；旧目录保留，可手动删除。
- 新安装可用下载页主按钮的 **MSI 自选安装位置**，在安装确认页点击 **Change install folder…**；EXE 快速安装使用默认目录。

## 备注图片与新点子

- 日程备注只支持 `Ctrl+V` 粘贴截图，不再提供文件选择按钮；粘贴后立即上传并显示缩略图。
- 图片地址随日程同步；本端上传会立即写入数据目录的 `note-images-cache`，其他端图片首次下载后缓存，之后详情优先读本地，可点击放大。
- 「新点子」浮窗可拖动到主窗口任意位置；点击展开最近 3 条未安排点子，可安排时间、修改，或进入全部/新增；拖动结束不会误跳转。

Windows 与 Web、Android 共用源码仓库，Windows 独立编号和打包。 [Windows 发布流程](WINDOWS-RELEASE.md) · [Windows 开发日志](../logs/windows.md) · [逐版本说明](NativeDemo-HISTORY.md)

## 历史版本 · WebView2 1.0-W

Windows 10/11 x64 测试版。运行 `AwesomeInterview.exe` 前，先设置自己的 HTTPS 服务地址。首次在线登录后，应用会同步个人日程与面经；服务器暂时不可用时可查看最近一次同步的只读副本。

### 使用

- 在 PowerShell 中设置 `$env:AWESOME_INTERVIEW_SERVER_URL = 'https://your-domain.example'`，再从同一个终端启动程序。不设置或地址不合法时，客户端使用不可用的 `https://example.invalid`，不会连接作者的服务。需要安装 WebView2 Runtime。
- 在网页版为单条日程勾选提醒。Windows 客户端同步后尝试登记系统计划通知；若系统不支持，则窗口关闭后保持托盘运行以发送运行时提醒。点击托盘图标可重新打开窗口，通过托盘菜单“退出程序”可完全退出。
- 点击“立即同步”可马上刷新本地快照；应用运行中也会定期同步。离线内容可能落后于其他设备，请看左下角最近同步时间。
- “退出登录”会清除本机快照、会话及待触发提醒。解压目录可直接删除；个人缓存位于当前 Windows 用户的 `%LOCALAPPDATA%\AwesomeInterview`。

### 构建

安装 .NET 10 SDK 后，在仓库根目录运行：

```powershell
dotnet publish windows/AwesomeInterview.Desktop/AwesomeInterview.Desktop.csproj -c Release -r win-x64 --self-contained true -o windows/publish/AwesomeInterview-1.0-W-win-x64
```

工程版本号 `1.0-W` 独立于 Web 与 Android 版本。

### 当前验收范围

已完成 x64 构建和本机启动烟测。真实账号登录、文件导入/导出、十条提醒送达、系统关机跨时区、完全退出后的计划通知与跨账号清理仍需手动走查；在这些测试完成前不视作正式发行版。
