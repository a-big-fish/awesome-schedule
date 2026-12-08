"""Real-model mock interview acceptance run (synthetic resumes only).

No resume, API key, or prompt is written to the repository. Run with a staging
model configuration; results go to data/real-model-eval.json (gitignored).
"""

from __future__ import annotations

import argparse
import asyncio
import json
import re
from collections import Counter
from datetime import datetime
from pathlib import Path
from time import perf_counter
from zoneinfo import ZoneInfo

from app.controller.schema.resume_assistant_dto import MockInterviewConfig
from app.core.config import Settings
from app.mapper.memory_interview_session_mapper import MemoryInterviewSessionMapper
from app.mapper.postgres_bagu_card_mapper import PostgresBaguCardMapper
from app.service.ai_providers.openai_compatible import OpenAICompatibleProvider
from app.service.mock_interview_service import MockInterviewService
from app.service.resume_assistant_service import ResumeContext

SCENARIOS = [
    {
        "name": "project",
        "company": "字节跳动",
        "role": "Java 后端",
        "round": "一面",
        "ratio": 0.3,
        "resume": "项目：订单履约平台（2024.03-2025.01）\n"
                  "技术栈：Spring Boot、MySQL、Redis、RocketMQ\n"
                  "负责订单创建、库存预占和超时取消。\n"
                  "结果：峰值 QPS 约 1.2k，支付超时率从 1.8% 降到 0.4%。",
        "answers": [
            "我负责订单创建和库存预占，用 Redis 做幂等键，MySQL 唯一索引兜底。",
            "库存预占用 Lua 脚本保证原子性，预占超时 15 分钟，后台任务补偿释放。",
            "峰值 QPS 约 1200，压测用固定商品池和 20% 热点 key 模拟。",
            "超时率从 1.8% 降到 0.4%，统计窗口是连续 7 天，按支付回调时间计算。",
            "RocketMQ 用于异步通知库存中心和风控，消息失败进入重试队列。",
            "消息重试三次后进人工队列，超过 30 分钟未处理会告警。",
            "订单状态机是待支付、已支付、已取消、已履约，状态变更带版本号。",
            "并发扣减用乐观锁版本号，冲突返回重试，最多重试两次。",
            "压测时数据库连接池 40，Redis 集群 6 主 6 从，机器 4C8G。",
            "如果重做，我会把库存预占和订单创建拆成更清晰的补偿事务。",
        ],
    },
    {
        "name": "mixed",
        "company": "美团",
        "role": "Java 后端",
        "round": "二面",
        "ratio": 0.5,
        "resume": "项目：商家结算系统（2023.06-2024.08）\n"
                  "技术栈：Java、Spring Boot、MySQL、Redis、Kafka\n"
                  "负责账单生成、差异核对和结算状态同步。",
        "answers": [
            "结算系统按 T+1 生成账单，使用 MySQL 分表，Kafka 驱动异步状态。",
            "账单和流水对账以订单号加日期为幂等键，差异会进入人工处理池。",
            "MySQL 分表按商家 ID 哈希，单表约 500 万行，查询走覆盖索引。",
            "Redis 缓存商家结算配置，过期时间 10 分钟，更新时先删缓存再更新数据库。",
            "Kafka 消费者使用手动提交，重复消息通过唯一键去重。",
            "对账差异率从 0.6% 降到 0.15%，按日统计，连续观察 14 天。",
            "JVM 堆 4G，主要压力来自对账批任务，使用 G1，暂停时间约 150ms。",
            "线程池核心 8、最大 16、队列 200，拒绝策略是调用方降级。",
            "如果流量翻倍，我会先做分片扩容，再考虑异步化账单生成。",
            "我主要负责结算状态机，但账单规则由产品和财务共同确认。",
        ],
    },
    {
        "name": "unknown-tech",
        "company": "小红书",
        "role": "数据平台后端",
        "round": "一面",
        "ratio": 0.3,
        "resume": "项目：数据同步工具（2024.01-2024.10）\n"
                  "技术栈：Python、Kafka、ClickHouse\n"
                  "负责将业务库变更同步到分析库，处理重复和乱序。",
        "answers": [
            "我用 Python 消费 Kafka，把 MySQL binlog 同步到 ClickHouse。",
            "同步链路按主键和版本号去重，乱序数据保留最新版本。",
            "每个批次 500 条，失败会重试三次并写死信队列。",
            "延迟 P95 约 3 秒，延迟从生产库提交时间到分析库可查询时间计算。",
            "ClickHouse 使用 ReplacingMergeTree，按主键和版本合并。",
            "数据量每天约 8000 万条，峰值吞吐约 3000 条每秒。",
            "监控看消费延迟、死信数量和批次失败率，超过阈值告警。",
            "我对 ClickHouse 的底层 Merge 机制了解不深，主要按官方文档配置。",
            "如果数据量再涨，我会先做分区和批量写入优化。",
            "这个工具目前只支持 MySQL 到 ClickHouse，不支持反向同步。",
        ],
    },
]


def _tokens(text: str) -> set[str]:
    return set(re.findall(r"[A-Za-z0-9_]{2,}|[\u4e00-\u9fff]{2,}", (text or "").casefold()))


def _overlap(left: str, right: str) -> float:
    a, b = _tokens(left), _tokens(right)
    return len(a & b) / max(1, len(a))


def _number(text: str) -> bool:
    return bool(re.search(r"\d", text or ""))


async def run_scenario(scenario: dict, turns: int, provider) -> dict:
    service = MockInterviewService(
        MemoryInterviewSessionMapper(), PostgresBaguCardMapper(Settings()), None, provider)
    setup = MockInterviewConfig(
        company=scenario["company"], role=scenario["role"], round=scenario["round"],
        question_budget=12, knowledge_ratio=scenario["ratio"],
        max_followups=2, max_clarifications=2, reference_experiences=False,
    )
    resume = ResumeContext(1, {1: scenario["resume"]})
    started = perf_counter()
    session = await asyncio.wait_for(service.start("synthetic-eval", resume, setup), timeout=120)
    records = []
    latencies = []
    duplicate_hashes = []
    previous_question = session.current_question.question_text if session.current_question else ""
    for index in range(turns):
        if session.phase != "INTERVIEWING":
            break
        answer = scenario["answers"][index % len(scenario["answers"])]
        before = session.current_question.question_text if session.current_question else ""
        turn_started = perf_counter()
        try:
            session = await asyncio.wait_for(
                service.answer("synthetic-eval", session.session_id, answer,
                               request_id=f"{scenario['name']}-{index}"),
                timeout=150)
        except Exception as error:
            records.append({"turn": index + 1, "error": type(error).__name__, "message": str(error)[:180]})
            break
        latency = (perf_counter() - turn_started) * 1000
        latencies.append(latency)
        record = session.turn_records[-1]
        analysis = record.answer_analysis
        next_question = session.current_question.question_text if session.current_question else ""
        previous_question = before
        if next_question:
            duplicate_hashes.append(session.current_question.question_text)
        records.append({
            "turn": index + 1,
            "latency_ms": round(latency, 1),
            "question": before,
            "answer": answer,
            "relevance_overlap": round(_overlap(answer, next_question), 3),
            "has_number_in_next": _number(next_question),
            "missing_points": analysis.missing_points,
            "follow_up_opportunities": analysis.follow_up_opportunities,
            "candidate_claims": [claim.quote for claim in analysis.candidate_claims[:4]],
            "decision": record.interview_decision.action,
            "decision_reason": record.interview_decision.reason,
            "next_question": next_question,
        })
    report = None
    if session.phase != "FINISHED":
        try:
            session = await asyncio.wait_for(
                service.review("synthetic-eval", session.session_id), timeout=90)
        except Exception:
            pass
    if session.report:
        report = {
            "actual_question_count": session.report.get("actual_question_count"),
            "technical": session.report.get("technical"),
            "category_ratio": session.report.get("category_ratio"),
        }
    duplicates = len(duplicate_hashes) - len(set(duplicate_hashes))
    return {
        "scenario": scenario["name"],
        "elapsed_ms": round((perf_counter() - started) * 1000, 1),
        "turn_latencies_ms": latencies,
        "average_turn_ms": round(sum(latencies) / len(latencies), 1) if latencies else None,
        "turns": records,
        "duplicate_questions": duplicates,
        "report": report,
        "phase": session.phase,
        "final_turn": session.current_turn,
    }


async def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--turns", type=int, default=10)
    parser.add_argument("--scenarios", default="project,mixed,unknown-tech")
    parser.add_argument("--output", default="data/real-model-eval.json")
    parser.add_argument("--allow-paid", action="store_true",
                        help="required for a real provider run")
    args = parser.parse_args()
    if not args.allow_paid:
        raise SystemExit("真实模型测试会产生费用；确认后加 --allow-paid")
    settings = Settings()
    if settings.ai_provider == "static" or not settings.ai_api_key:
        raise SystemExit("真实模型未配置：请使用 staging .env，不要提交 Key")
    provider = OpenAICompatibleProvider(settings)
    selected = set(args.scenarios.split(","))
    results = []
    for scenario in SCENARIOS:
        if scenario["name"] not in selected:
            continue
        print("RUN", scenario["name"], flush=True)
        result = await run_scenario(scenario, args.turns, provider)
        results.append(result)
        print(json.dumps({key: result[key] for key in
                          ("scenario", "average_turn_ms", "duplicate_questions", "phase")},
                         ensure_ascii=False), flush=True)
    payload = {
        "kind": "real_model_synthetic_resume",
        "generated_at": datetime.now(ZoneInfo("Asia/Shanghai")).isoformat(),
        "provider": provider.name,
        "model": settings.ai_model,
        "turns_requested": args.turns,
        "results": results,
    }
    Path(args.output).parent.mkdir(parents=True, exist_ok=True)
    Path(args.output).write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
    print("saved", args.output)


if __name__ == "__main__":
    asyncio.run(main())
