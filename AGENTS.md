# AGENTS.md

## 项目概述

本仓库是个人日程工作台 Awesome Schedule。Web 提供免安装的查阅和编辑入口，Windows 原生客户端侧重低干扰的桌面随身日程，Android 原生客户端侧重语音快记、日程草稿与本地优先。对外产品介绍见 [三端愿景](README.md#三端愿景)。

FastAPI 部署提供个人「我的日程」和本地企业「会议日程」，两者共享会议邀请解析核心，各自使用独立路由、业务模型和日程存储。企业应用支持密集面试排期和每周工作/休息时段配置，旧会议详情保留简历与 AI 面试辅助。

当前范围：

- FastAPI + Jinja2 提供 SSR 页面和 JSON API。
- PyMuPDF 负责 PDF 文本、元数据和图片提取。
- Pydantic v2 负责模型和请求校验。
- 存储后端由 `.env` 的 `STORAGE_BACKEND` 选择 Memory、PostgreSQL、RustFS 或 MinIO；Memory 后端重启后元数据丢失。AI 模型 Provider 也通过 `.env` 配置。
- 上传简历包含个人信息，严禁提交到 Git 或复制进测试。

## 常用命令

使用 uv 管理 Python 环境和依赖：

```bash
# 同步依赖
uv sync

# 启动本地开发服务
uv run uvicorn app.main:app --reload --host 127.0.0.1 --port 8291

# 运行完整测试
uv run pytest -q
```

Python 版本要求见 `pyproject.toml`；当前项目至少支持 Python 3.10。修改依赖时必须同时更新 `pyproject.toml` 和 `uv.lock`。

## 目录结构

```text
app/
├─ main.py                         # FastAPI 应用入口和页面路由注册
├─ controller/                     # HTTP 页面和 API 控制器
│  └─ schema/                      # DTO（请求）与 VO（响应）
├─ service/                        # 业务规则、会议/简历解析、照片筛选、AI 辅助入口
├─ mapper/                         # 元数据 Mapper 与简历文件存储抽象/实现
├─ model/                          # 领域模型和枚举
├─ core/                           # 依赖注入、异常、配置
├─ templates/                      # Jinja2 页面
└─ static/                         # CSS / JS
interviewschedule/
└─ utils/                          # 跨层通用工具（时间转换等）
tests/                             # 自动化测试
test/                              # PyMuPDF 探索脚本和素材，不要作为生产代码入口
docs/                              # 本地 PRD、规划、启动与架构文档；Git 忽略
data/                              # 运行期简历、图片和本地数据；已忽略，不提交
mockups/                           # 原型 HTML/CSS/JS 与截图
```

## 分层规则

- Controller 只处理 HTTP 输入输出、校验和响应结构，不写业务规则。
- Service 承担业务编排和领域规则，不直接依赖 FastAPI 的 `Request` 对象。
- Mapper 与 `ResumeFileStorage` 封装存储边界；新增存储实现时不要让 Service 直接操作数据库或对象存储细节。
- `controller/schema/*_dto.py` 用于外部请求进入应用；`*_vo.py` 用于页面或客户端响应。
- 领域模型位于 `app/model/`，必要时使用 Pydantic 校验时间区间和状态。
- 时间处理必须保留时区信息，默认使用 `Asia/Shanghai`。
- 通用时间工具放在 `interviewschedule/utils/`；`app/core/time_utils.py` 仅作为兼容导出。

## 编码风格

- 使用 4 空格缩进，遵循 PEP 8。
- 模块、函数、变量使用 `snake_case`；类使用 `PascalCase`；常量使用 `UPPER_SNAKE_CASE`。
- 文件名使用英文；测试文件命名为 `test_<module>.py`。
- 公共接口添加类型注解和简短 docstring。
- 新页面路由放在 `page_controller.py`；JSON API 按 `schedule_controller.py` 或 `resume_controller.py`、`ai_interview_controller.py` 的既有分组放置。
- 前端资源放在 `app/static/`；不要把生产交互逻辑放在 `mockups/` 中。

## 测试要求

- 修改代码后运行 `uv run pytest -q`。
- 自动化测试产生的简历文件写入 `data/test-runtime/`（已被 `.gitignore` 覆盖），不要写进配置的对象存储（`rustfs`/`minio`）或 `data/resumes`；性能样本同样写入独立的 `.performance-tests.sqlite3`。两处隔离都由 `tests/conftest.py` 统一提供。
- 会议邀请解析必须覆盖腾讯会议等平台、时间格式、时区、缺失会议号或链接的错误分支。
- 简历解析测试使用临时目录或 fixture 生成的小型 PDF，不要提交真实候选人简历。
- API 测试使用 FastAPI `TestClient`，需要时用依赖注入替换 Service、Mapper 或文件存储，避免污染全局状态。
- 涉及时间表 UI、上传简历、详情页、PDF 预览或 AI 对话时，先运行服务手动验证主流程。
- AI Provider 测试使用 mock transport 或静态 Provider，不能在测试中请求真实远程模型。
- 每轮 Android 开发结束后，用设备或模拟器运行 APK，在 `app/acceptance/YYYY-MM-DD/` 保存本轮页面的真实截图、`manifest.json` 和验收说明；合成示例数据须明确标注，不得以示意图冒充运行截图，也不得包含真实用户资料。
- 不要提交 `.env`；新增配置时同步更新 `.env.example`。
- `docs/` 是本地文档目录，已加入 `.gitignore`；更新文档时保留在本地，不用 `git add -f` 强制提交。

## 重要规则：三端开发日志

三端分别维护一份可提交的开发日志，路径固定为：

- `logs/android.md`
- `logs/web.md`
- `logs/windows.md`

每完成一个功能点、修复或重要验收，负责该端的维护者必须在对应日志中补一条记录，至少包含：

- 日期与关联提交/版本；
- 解决的功能点或用户问题；
- 采用的方法、关键实现或解析规则；
- 验证方式（自动化测试、真机/模拟器验收、截图目录等）。

日志必须放在 `logs/` 并随代码提交，不能放进被 Git 忽略的 `docs/`。各端只维护自己的日志，不要替其他端补写或改写。Android 端文档、验收记录和 `logs/android.md` 由 Android 维护者负责。Web 维护者只负责 Web 文档、Web 验收和 `logs/web.md`；Windows、Android 的文档和日志分别由对应维护者负责。

## 版本管理

- 每个独立功能或修复单独提交，提交信息使用简洁祈使句，例如：
  - `feat: add meeting parser`
  - `fix: normalize naive meeting time`
  - `test: cover resume parser errors`
- 提交前检查 `git status` 和 `git diff --stat`，不要提交 `.venv/`、`__pycache__/`、`data/`、真实简历或可识别个人身份的数据。
- 依赖变更需包含 `pyproject.toml` 和 `uv.lock`，并在提交说明中说明原因。
- PR 应说明目的、测试方式、关联需求或 issue；UI 变更附截图，解析规则变更附输入/输出示例。

### Windows 版本发布

Windows 客户端按三层分发：Cloudflare R2（主）、本站直连（兜底）、GitHub Release（EXE 默认、ZIP 兼容；镜像，页面标注需代理）。每次版本更新都必须使用仓库内的脚本，不手工拼接上传步骤：

1. `windows/scripts/Package-Velopack.ps1` 打包并签名，显式传入 `-FeedUrl 'https://cfr2.hunaochufang.xyz/win/'` 与 `-PublicDownloadUrl 'https://cfr2.hunaochufang.xyz/win/<exe>'`；
2. `python scripts/publish_r2.py --release-dir <staging>/release --dry-run` 预演校验；
3. `python scripts/publish_r2.py --release-dir <staging>/release` 上传 R2、写入 `data/windows-release/release.json` 的 `url`/`size`、校验公开地址；
4. `python scripts/publish_github.py --release-dir <staging>/release --notes <release-notes.md>`：自动创建或复用 `windows-v<version>` Release，上传 EXE 和 ZIP，把两个 SHA-256 写进发布说明，并把 `github_file` 写入 `release.json`；先加 `--dry-run` 预演。GitHub 上传不再需要手工操作。

GitHub 凭据优先取 `.env` 的 `GITHUB_TOKEN`；没有时使用本机 Git Credential Manager 为 github.com 保存的凭据。token 不提交、不打印；`--force` 用于覆盖同名但大小不同的旧资产。

约束：

- `R2_*` 只写在本机 `.env`；安装包、`*.nupkg`、`.sig` 和 `release.json` 不提交。
- 发布前必须跑 `--dry-run`，发布后核对 `/download/windows`、`/installer` 302、公开 HEAD/Range 与 SHA-256。
- 更换更新源时，把新版本的 `releases.win.json`、`.sig`、`*-full.nupkg` 同时放进旧发布目录和 R2，保证旧客户端能先升级。
- 未签名版本必须在 `release.json` 写 `signing.status=pending`（`Package-Velopack.ps1` 默认），下载页会显示签名说明；签名完成后传 `-SigningStatus signed` 或改为 `signed`，说明自动隐藏，应用「关于与版本」显示实际签名状态。
- 完整流程见 `windows/WINDOWS-RELEASE.md`；部分上传失败可用 `--force` 覆盖重传。

### Android 版本发布

- Android 的小修复和小功能继续逐轮本地构建与安装验收。自上次发布起累计三个验收通过的小改动再提升公开版本号，并将 ARM64 APK 与更新清单发布到与 Windows 相同的 Cloudflare R2。用户明确要求当次发布时，验收后直接发布。独立包名的模拟器验收 APK 仅用于本地测试。
- 使用 `uv run python scripts/publish_android_r2.py --apk <APK> --build-tools <SDK版本目录>` 先本地暂存，再加 `--publish` 上传。保持续发包的签名证书一致并提升版本号。
- 发布完成后读取公网 `/android/latest-arm64-v8a.json`，核对版本号、文件名与 APK 的 SHA-256。APK、发布清单及签名密钥保留在发布目录，按仓库规则不提交。
