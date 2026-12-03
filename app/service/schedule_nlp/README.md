# 日程文本解析

`parse(text, reference_time, timezone, custom_locations, config)` 返回单条预览数据。参考时间需要包含时区。成功结果包含标题、地点、起止时间和全天标记。其他结果包含 `ambiguous`、`rejected`、`incomplete` 或 `unsupported` 状态，以及可以用于界面提示的错误码和消息。

```python
from datetime import datetime
from app.service.schedule_nlp import parse

result = parse(
    "我今天下午三点到四点需要在天府三街十二楼会议室AB开会",
    reference_time=datetime.fromisoformat("2026-12-02T10:30:00+08:00"),
    timezone="Asia/Shanghai",
    custom_locations=("星图",),
)
assert result.data.title == "开会"
assert result.data.location == "天府三街十二楼会议室AB"
```

## 解析边界

- JioNLP 1.5.33 用于识别时间候选和解析相对日期、星期。业务层独立解析时刻、继承时段、校验夏令时和跨日，并统一使用左闭右开区间。日期范围包含末日全天。
- 缺日期的明确时刻按参考时间的当天处理。没有时段的 1–12 点默认待确认，可通过 `Config(clock_policy="am")` 或 `"pm"` 指定偏好。只给开始时刻时，默认时长由 `Config.default_duration` 提供，结果标记 `end_inferred`。
- 「等会儿」「过会儿」后带口语时刻时，取最近尚未到的对应时刻。上午 9 点说「过会儿一点」得到 13:00，说「过会儿十点」得到 10:00。单说「等会儿」需要补充具体时间。
- 地点候选来自独立的词典、引导词、地址结构、事项边界和邻近组合。评分按特征集合去重，低分、边界不完整或与时间冲突的候选会被排除。标题保留原文片段。所有位置使用原文 Unicode 索引和左闭右开区间。
- `EntityExtractor` 可注入候选提示。候选语义和最终时间仍经过确定性规则验证。核心无需 Web、数据库或网络。

## 接入与验证

现有 `/api/mobile/v1/events/interpret` 只返回预览。安卓端可以改标题、地点和时间，确认后再写入。日期含糊或输入超出单日程范围时，可以修正文案或转为手动填写。

服务端 `EVENT_TEXT_PARSER_ENGINE=glm` 可在本地校验通过后尝试 GLM。共享同一临时目录的工作进程共用一个槽位，忙时直接使用已生成的本地草稿。GLM 的默认等待上限是 1.5 秒，限流、网络失败、超时和结果不一致也使用本地草稿。`rules` 只运行本模块，`legacy` 供原规则的对照测试使用。

```powershell
uv run pytest tests/test_schedule_nlp.py tests/test_event_interpret.py -q
uv run python scripts/evaluate_schedule_nlp.py --output schedule-nlp-report.json
```

评估输入位于 `tests/fixtures/schedule_nlp_benchmark.jsonl`。每条期望值和实体位置源于人工标注，时间基准固定。耗时统计为依赖加载后的本机热运行结果。
