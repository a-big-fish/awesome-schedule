# 测试与契约验收

先读 [根治理](../AGENTS.md) 和相关模块规范。Python 文件命名 `test_<module>.py`；从根目录运行 `uv run pytest -q` 和 `node --test tests/js/*.test.cjs`。保存实际执行命令、结果、跳过项及影响范围。

- 用 `tests/conftest.py` 的本地模式与独立简历存储。样本只写 `data/test-runtime/`、临时目录或 fixture，使用生成的小 PDF。性能采样写独立 `.performance-tests.sqlite3` 或每任务专用的测试路径。测试前确认 `PERFORMANCE_DB_PATH` 未继承部署值。严禁使用真实简历、生产数据库或落到已配置的 RustFS/MinIO 及 `data/resumes`。
- PostgreSQL 集成测试通过 `AWESOME_SCHEDULE_TEST_POSTGRES_DSN` 指定本地或专用实例中的测试库，使用 `postgresql://user:password@127.0.0.1:5432/schedule_test` 形式。未配置则明确跳过需真实数据库的用例。测试不会从部署配置继承数据库凭据。
- HTTP 测试使用 FastAPI `TestClient`，按需用依赖覆盖替换 Service、Mapper 或文件存储，清理覆盖以保护其他用例。AI 使用 mock transport 或静态 Provider。
- 邀请解析覆盖腾讯会议等平台、时间格式、时区、缺失会议号或链接的错误分支。同步覆盖不同账号、旧字段/版本、操作去重、断线重试和失败回滚。按改动验证 `tests/fixtures/calendar_projection_v1.json` 与 `tests/fixtures/android_calendar_layout.json` 的消费者，相关端用同一份合成样例。
- 界面、上传、文件预览或模型交互更新时加验本地应用的受影响主流程。Android 运行证据按 [验收说明](../app/acceptance/README.md) 归档，Windows 检查按 [Windows 规范](../windows/AGENTS.md) 执行。
