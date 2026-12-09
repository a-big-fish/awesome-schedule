# Windows 发布流程

线上入口是 [下载 Windows 版](https://schedule.hunaochufang.xyz/download/windows)。站点从 `WINDOWS_RELEASE_DIR` 读取文件，默认为 `data/windows-release`。Web、Windows 和 Android 共用源码仓库。Windows 的版本号、`win` 更新渠道和安装产物独立管理。日常使用和桌面随身日程见 [Windows README](README.md)。

## 三级分发

下载页按以下顺序提供入口，`release.json` 决定哪些可见：

1. **CDN（R2）**：`url` 为 EXE 的 HTTPS 直链，主按钮；`/download/windows/installer` 会 302 到它。
2. **本站直连**：`windows_release_dir` 里仍有同名 EXE 时显示，链接 `/download/windows/local`，仅作备用。
3. **GitHub 镜像**：`github_file`（EXE 或 ZIP）存在时显示，页面默认给 EXE 一键下载，ZIP 仍可从 Release 页面手动选；旧的 `github_zip` 键仍兼容；只存元数据，文件不在本站。

示例（只保留元数据，不保留本机 EXE）：

```json
{
  "version": "1.6.0-preview.36",
  "filename": "AwesomeSchedule-Windows-1.6.0-preview.36-x64-Setup.exe",
  "sha256": "<EXE SHA-256>",
  "size": 87381051,
  "url": "https://cfr2.hunaochufang.xyz/win/AwesomeSchedule-Windows-1.6.0-preview.36-x64-Setup.exe",
  "notes": ["Windows Preview 36"],
  "signing": {
    "status": "pending"
  },
  "github_file": {
    "tag": "windows-v1.6.0-preview.36",
    "filename": "AwesomeSchedule-Windows-1.6.0-preview.36-x64.exe",
    "sha256": "<EXE SHA-256>"
  }
}
```

`url` 只接受纯 HTTPS；格式不对时会被忽略并回退到本机文件，不会让整份清单失效。`size` 在没有本机文件时用于显示大小。`github_file` 的 `filename` 接受 `.exe` 或 `.zip`，页面按扩展名显示「从 GitHub 下载 EXE/ZIP」；EXE 资产通常就是 Setup.exe 改名，因此 `sha256` 与安装包一致。

`signing.status` 为 `pending` / `unsigned` 时，下载页会显示签名说明（含 SHA-256、源码链接和计划完成时间）；`signed` 时自动隐藏。`Package-Velopack.ps1` 默认写入 `pending`，可用 `-SigningStatus` 和 `-SigningNote` 覆盖。应用内「设置与版本 → 关于与版本」会实时检查程序是否带 Authenticode 签名并显示发布者。

### R2 侧的约定

- bucket 绑定自定义域名（例如 `cfr2.hunaochufang.xyz`），对象放在 `win/`；
- 当前部署：bucket `awesome-schedule`，公开域名 `cfr2.hunaochufang.xyz`，对象前缀 `win/`；凭据只写在本机 `.env` 的 `R2_*` 变量里，不提交；
- 客户端更新源：`https://cfr2.hunaochufang.xyz/win/`（打包时 `-FeedUrl`）；
- 同一目录需要 `releases.win.json`、`releases.win.json.sig`、`*-full.nupkg`，文件名与清单逐字一致；
- 缓存规则：`/win/*.nupkg`、`/win/*.exe` 长缓存；`releases.win.json` 与 `.sig` 短缓存或不缓存；
- 打包时用 `-PublicDownloadUrl` 写入 `url`：

```powershell
./windows/scripts/Package-Velopack.ps1 -Version '1.6.0-preview.36' `
    -ReleaseNotes './release-notes.md' -OutputDir "./windows/artifacts/velopack-1.6.0-preview.36" `
    -UpdateSigningKeyFile $key `
    -FeedUrl 'https://cfr2.hunaochufang.xyz/win/' `
    -PublicDownloadUrl 'https://cfr2.hunaochufang.xyz/win/AwesomeSchedule-Windows-1.6.0-preview.36-x64-Setup.exe'
```

### 把已安装客户端迁到新更新源

客户端的 `WindowsUpdateFeed` 是打包时写死的，旧安装版仍指向旧地址。发一版过渡版本：用 `-FeedUrl` 指向 R2 打包，并把该版的 `releases.win.json`、`.sig`、`*-full.nupkg` **同时**放进旧发布目录和 R2。旧客户端先通过旧目录升到这一版，之后自动走 R2。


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

使用 RSA 更新密钥打包时，额外生成一个可选择安装目录的 MSI。向导在确认页提供 **Change install folder…**，默认使用当前用户目录。`publish_r2.py` 会校验并上传 MSI，在 `release.json` 中生成 `directory_installer` 的下载地址。已安装用户仍可按原路径更新。用已有 EXE 安装的用户要切换目录时，应先从托盘退出并卸载旧版，再用 MSI 安装，避免产生两个安装实例。

如果将来需要 Windows 可验证的发布者身份，可使用 `-CertificateThumbprint` 模式。此模式需要 Windows SDK 的 SignTool 以及 `Cert:\CurrentUser\My` 中可用的 RSA 代码签名证书和私钥，目前仅生成签名 EXE。若要同时分发 MSI，需在修改安装向导后为 MSI 签名。准备切换签名密钥时，应一并考虑已安装客户端的迁移。

## 发布最新版完整包

1. 打包时省略 `-PreviousReleaseDir`，脚本会关闭差异包。在暂存目录的 `release` 下检查 `releases.win.json`，应当只有本次版本的 `Full` 项。用发布公钥验证 `.sig`，按清单核对 `.nupkg` 的大小和 SHA-256，按 `release.json` 核对 EXE 的 SHA-256。
2. 在仓库根先用 `scripts/publish_r2.py` 预演，核对目标和产物后执行上传。脚本发布 EXE、完整包、清单和签名，校验公开地址，更新 `data/windows-release/release.json` 的 `url`、`size` 等字段。部署使用自定义 `WINDOWS_RELEASE_DIR` 时，核对站点实际生效的目录。保留本站同名 EXE 时提供直连兜底。
3. 按下节先预演后发布 GitHub EXE 和兼容 ZIP。上传部分失败时，按脚本提示核对同一版本的原始产物后，可加 `--force` 重传错误资产。
4. 匿名打开 `/download/windows` 核对版本、签名状态和备用入口，确认 `/download/windows/installer` 302 指向 R2。核对公开 HEAD/Range，再验证更新清单签名、完整包和 EXE 的 SHA-256。已有 Velopack 安装版可以越过中间版本更新；可在隔离测试安装上验证「下载并重启」和已有本地数据。

```powershell
# $stagingRelease 指向本次打包生成的 release 目录
uv run python scripts/publish_r2.py --release-dir $stagingRelease --dry-run
uv run python scripts/publish_r2.py --release-dir $stagingRelease
```

安装包、`*.nupkg`、`.sig`、生成的 `release.json` 和签名私钥均保留在本地暂存或部署目录。更新清单的 RSA 签名与安装 EXE 的 Authenticode 状态分别检查；未完成 Authenticode 签名时，清单使用 `signing.status=pending`，完成并验证后用 `-SigningStatus signed` 写入状态。

## 发布 GitHub 资产（EXE + ZIP）

用 `scripts/publish_github.py` 自动完成，不再手工上传：

```powershell
# 预演：打印 tag、两个资产的计划和新 release.json
uv run python scripts/publish_github.py --release-dir windows/artifacts/velopack-1.6.0-preview.36/release --notes ./release-notes.md --dry-run

# 正式：创建/复用 Release、上传 EXE + ZIP、写发布说明、更新 release.json 的 github_file
uv run python scripts/publish_github.py --release-dir windows/artifacts/velopack-1.6.0-preview.36/release --notes ./release-notes.md
```

- Tag 按[根治理](../AGENTS.md#迭代发布与产物保留)的 `<端>-v<版本>-<YYYYMMDD>-<NN>` 创建，正式命令显式加 `--tag`（例如 `--tag windows-v1.6.1-20261209-01`），不要使用脚本按版本号生成的默认值。
- 凭据：优先 `.env` 的 `GITHUB_TOKEN`，否则使用本机 Git Credential Manager 保存的 github.com 凭据；不提交、不打印。
- EXE 资产名为 `AwesomeSchedule-Windows-<版本>-x64.exe`（Setup.exe 改名），ZIP 由脚本现场打包（`--zip` 可指定已有 ZIP，`--skip-zip` 可跳过）。
- 脚本会核对安装包 SHA-256 和同名资产大小；大小不同要覆盖时加 `--force`。
- 页面只保留一个 GitHub 按钮，默认指向 EXE；ZIP 仍可从 Release 页面手动下载。
- 旧的 `github_zip` 键仍兼容，但新清单统一写 `github_file`。

仅本地验包时可使用 `-UnsignedTest`。该模式会生成 EXE 和 Velopack 包，应用内更新保持禁用，输出目录也没有签名文件或网页安装包清单。

[Velopack 分发文档](https://docs.velopack.io/distributing/overview) · [签名文档](https://docs.velopack.io/packaging/signing) · [差异包](https://docs.velopack.io/packaging/deltas)
