# Web 与 FastAPI 开发规范

先读 [根治理](../AGENTS.md) 和 [模块索引](../governance/architecture.md)。Web 和 FastAPI 由 `feat/Web` 维护，涉及原生 API 或 Android 项下的验收材料时联系对应端。Web 文档与验收由 Web 维护者更新，任务记录追加到 [Web 开发日志](../logs/web.md)。

## 环境与检查

从仓库根运行。Python 兼容范围由 [pyproject.toml](../pyproject.toml) 定义，最低 3.10。使用 uv 管理环境和依赖，修改依赖同时更新 `pyproject.toml` 和 `uv.lock`。

~~~sh
uv sync
uv run uvicorn app.main:app --reload --host 127.0.0.1 --port 8291
uv run pytest -q
node --test tests/js/*.test.cjs
~~~

代码改动跑完整 pytest，改浏览器脚本时运行 Node 测试。时间表、上传简历、详情、PDF 预览或 AI 对话的改动需在本地服务验证主流程。验收使用合成样例，公共接口的改动联验客户端。隔离与 fixture 见 [测试规范](../tests/AGENTS.md)。

## 实现约定

- [main.py](main.py) 注册路由和 ASGI 生命周期。新门户或企业页面路由放 `controller/page_controller.py`，已有个人页面放其对应控制器。JSON API 分入相应的 `schedule_controller.py`、`resume_controller.py`、`ai_interview_controller.py`、`personal_schedule_controller.py` 或 `mobile_api_controller.py`。模板和生产 CSS/JS 放 `templates/`、`static/`；`mockups/` 仅放原型。
- Controller 负责 HTTP 输入输出、校验和响应。外部请求 DTO 放 `controller/schema/*_dto.py`，页面或客户端响应 VO 放 `*_vo.py`，延续现有契约。Service 负责编排和领域规则，保持独立于 FastAPI `Request`。
- `model/` 放领域模型和枚举，使用 Pydantic v2 校验状态和时间区间。`mapper/` 及 `ResumeFileStorage` 封装数据库和文件读写，Service 通过抽象访问。PyMuPDF 负责 PDF 文本、元数据与图片提取。
- 使用 PEP 8、4 空格缩进和英文文件名。模块、函数、变量采用 `snake_case`，类用 `PascalCase`，常量用 `UPPER_SNAKE_CASE`；公共接口提供类型注解和短 docstring。
- 保留时区，默认 `Asia/Shanghai`。公共时间约定见 [共享工具规范](../interviewschedule/AGENTS.md)。邀请解析与文本解析先核对个人、企业和客户端消费者。
- 认证、日程同步、会话、上传下载规则或数据模型变更须检查 Web、Windows 和 Android 的读写。保留客户端已用字段及同步回执语义，明确旧客户端兼容窗口与回退边界。

## 交付

由已验收的 Web 线确定 SHA 部署。Web 的自建配置、HTTPS、持久存储和日志见 [自建说明](../README.md#自建-web) 与 [Web 运维](README.md)。使用现有部署服务和监督器，部署前核对源版本、配置、数据库备份和回退版本；有迁移时查阅 [脚本约束](../scripts/AGENTS.md)。开发模式的 `--reload` 供本地调试。需要 ASR 时按 [sidecar 手册](../speech-node/README.md) 检查依赖。部署后验证入口、登录、日程保存及受影响的客户端 API，并记录实际运行版本与公网结果。
