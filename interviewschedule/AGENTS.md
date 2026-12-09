# Python 共享时间工具

先读 [根治理](../AGENTS.md) 与 [模块索引](../governance/architecture.md)。公共时区与时间转换放 `utils/time_utils.py`，`app/core/time_utils.py` 保持原有兼容导出。保留时区信息，默认 `Asia/Shanghai`。公共 API 添加类型注解和短 docstring，遵循 Python 最低版本、命名和缩进约定。修改前查找直接与兼容导入方，覆盖时区边界和既有输入，再从仓库根运行 `uv run pytest -q`。跨端表现改变时检查 [共享测试契约](../tests/AGENTS.md) 并记录到 [共享日志](../logs/shared.md)。
