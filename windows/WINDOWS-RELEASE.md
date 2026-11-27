# Windows 发布流程

线上入口是 [下载 Windows 版](https://schedule.hunaochufang.xyz/download/windows)。站点从 `WINDOWS_RELEASE_DIR` 读取文件，默认为 `data/windows-release`。Windows 项目与 Web 放在同一个仓库中，Windows 版本号、`win` 更新渠道和安装产物独立管理。

## ZIP 预览版迁移

从 Preview 31 等 ZIP 预览版升级时，需要手动安装一次 Preview 34 或更高版本的 EXE。先从托盘退出旧版，再用同一个 Windows 账户运行安装程序。首次打开新版时，应用会读取已有的账号缓存和设置。后续可在「设置与版本 → 关于与版本」中检查更新。

Velopack 的应用 ID 是 `AwesomeInterviewWindows`。安装文件与用户数据使用不同目录，保留现有两处数据位置。

| 内容 | 本机位置 |
| --- | --- |
| 账号缓存、面经草稿、待同步队列 | `%LOCALAPPDATA%\AwesomeInterviewNative\accounts` |
| 桌面设置和随身日程外观 | `%LOCALAPPDATA%\AwesomeInterviewNativeDemo` |
| Preview 30 的程序 | `%LOCALAPPDATA%\Programs\AwesomeInterviewNativeDemo` |
| Velopack 安装的程序 | `%LOCALAPPDATA%\AwesomeInterviewWindows` |

## 使用本机 RSA 密钥打包

准备 .NET 10 SDK、Velopack CLI 1.2.161 和本机 RSA 私钥。私钥使用 .NET 可读取的 PEM 格式，例如 `ssh-keygen -t rsa -b 4096 -m PEM` 生成且未设口令的私钥。私钥应存放在发布目录和 Git 仓库之外。脚本从私钥导出公钥并嵌入客户端，然后用 RSA/SHA-256 签署 `releases.win.json`。客户端验证清单签名，并按清单校验完整包的大小和 SHA-256。此模式生成的 EXE 没有 Windows Authenticode 签名，Windows 可能显示未知发布者提示。

从仓库根目录在 PowerShell 7 执行。设置本次版本号、发布说明和私钥路径，每个版本使用新的暂存目录。

```powershell
$version = '1.6.0-preview.35'
$key = Join-Path ([Environment]::GetFolderPath('UserProfile')) '.ssh/awesome_schedule_update_key'
./windows/scripts/Package-Velopack.ps1 -Version $version `
    -ReleaseNotes './release-notes.md' -OutputDir "./windows/artifacts/velopack-$version" `
    -UpdateSigningKeyFile $key
```

后续版本复用同一密钥，让已安装客户端继续通过公钥验证。更换密钥时需由用户重新安装信任新公钥的 EXE。程序内的更新源默认为本站 `/download/windows/updates/`，其他部署可在打包时用 `-FeedUrl` 指定自己的 HTTPS 更新目录。

如果将来需要 Windows 可验证的发布者身份，可使用 `-CertificateThumbprint` 模式。此模式需要 Windows SDK 的 SignTool 以及 `Cert:\CurrentUser\My` 中可用的 RSA 代码签名证书和私钥。准备切换签名密钥时，应一并考虑已安装客户端的迁移。

## 发布最新版完整包

1. 打包时省略 `-PreviousReleaseDir`，脚本会关闭差异包。在暂存目录的 `release` 下检查 `releases.win.json`，应当只有本次版本的 `Full` 项。用发布公钥验证 `.sig`，按清单核对 `.nupkg` 的大小和 SHA-256，按 `release.json` 核对 EXE 的 SHA-256。
2. 把最新版 EXE、`*-full.nupkg`、`releases.win.json`、`releases.win.json.sig` 和 `release.json` 一起放进新的暂存目录。将现有发布目录移到服务范围之外，再把暂存目录移到原发布路径。当前本机的发布路径是 `data/windows-release`，线上网址保持不变。验证通过后清理旧文件。
3. 匿名打开 `/download/windows` 核对版本和安装入口，从 `/download/windows/updates/` 拉取清单、签名与完整包再校验一次。已有 Velopack 安装版可以直接更新到清单所列的最新版，允许跨过中间版本。下一版发布前可用隔离测试安装验证「下载并重启」，并核对重启后的草稿、待同步记录和随身日程外观。

## 发布 GitHub ZIP

1. 将同一版本的 `*-Setup.exe` 单独压缩为 `AwesomeSchedule-Windows-<版本>-x64.zip`。解压后运行其中的 EXE，安装版沿用现有更新渠道。
2. 在公开的 `a-big-fish/awesome-schedule` 仓库创建 `windows-v<版本>` Release，将 ZIP 上传为发布附件。预览版本选择预发布。用匿名下载地址核对 ZIP 的 SHA-256 和包内 EXE。
3. 在发布目录的 `release.json` 中添加 `github_zip` 对象，字段为 `tag`、`filename` 和 ZIP 的 `sha256`。下载页据此直接链接 GitHub，站点只需要保存这份元数据。每次发布时使用同一版本的 ZIP 和 EXE。

仅本地验包时可使用 `-UnsignedTest`。该模式会生成 EXE 和 Velopack 包，应用内更新保持禁用，输出目录也没有签名文件或网页安装包清单。

[Velopack 分发文档](https://docs.velopack.io/distributing/overview) · [签名文档](https://docs.velopack.io/packaging/signing) · [差异包](https://docs.velopack.io/packaging/deltas)
