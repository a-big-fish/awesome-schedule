"""Stable technology/topic labels and depth heuristics for 八股 cards."""

import re

SECTION_TAGS: dict[str, tuple[str, str]] = {
    "MySQL篇": ("database", "mysql"),
    "Redis篇": ("database", "redis"),
    "Reids篇": ("database", "redis"),
    "JVM篇": ("java", "jvm"),
    "JUC篇": ("java", "java_concurrency"),
    "Java篇": ("java", "java"),
    "Spring篇": ("java", "spring"),
    "Mybatis篇": ("java", "mybatis"),
    "消息队列篇": ("middleware", "message_queue"),
    "计算机网络篇": ("network", "network"),
    "操作系统篇": ("os", "os"),
    "agent篇": ("ai", "agent"),
    "RAG篇": ("ai", "rag"),
    "LLM篇": ("ai", "llm"),
    "计网": ("network", "network"),
    "八股": ("general", "general"),
}

TECHNOLOGY_ALIASES: dict[str, str] = {
    "mysql": "mysql", "redis": "redis", "reids": "redis", "jvm": "jvm",
    "juc": "java_concurrency", "java": "java", "spring": "spring",
    "mybatis": "mybatis", "kafka": "message_queue", "rabbitmq": "message_queue",
    "rocketmq": "message_queue", "mq": "message_queue", "tcp": "network",
    "udp": "network", "http": "network", "https": "network", "dns": "network",
    "linux": "linux", "操作系统": "os", "agent": "agent", "rag": "rag", "llm": "llm",
    "c++": "cpp", "cpp": "cpp", "golang": "golang", "go语言": "golang",
    "go": "golang",
    "git": "git", "分布式": "distributed", "系统设计": "system_design",
    "数据结构": "algorithm", "软件测试": "testing", "测试开发": "testing",
}

_SECTION_ALIASES: dict[str, tuple[str, str]] = {
    "mysql": ("database", "mysql"),
    "redis": ("database", "redis"),
    "java基础": ("java", "java"),
    "java集合": ("java", "java"),
    "java并发编程": ("java", "java_concurrency"),
    "java虚拟机": ("java", "jvm"),
    "spring": ("java", "spring"),
    "mybatis": ("java", "mybatis"),
    "c++": ("language", "cpp"),
    "golang": ("language", "golang"),
    "go": ("language", "golang"),
    "消息队列": ("middleware", "message_queue"),
    "计算机网络": ("network", "network"),
    "操作系统": ("os", "os"),
    "数据结构与算法": ("algorithm", "algorithm"),
    "linux命令": ("tools", "linux"),
    "linux": ("tools", "linux"),
    "git": ("tools", "git"),
    "分布式": ("architecture", "distributed"),
    "系统设计": ("architecture", "system_design"),
    "业务测试": ("testing", "testing"),
    "python自动化测试": ("testing", "testing"),
    "java自动化测试": ("testing", "testing"),
    "性能测试": ("testing", "testing"),
    "测试开发": ("testing", "testing"),
}

TECH_KEYWORDS: list[tuple[re.Pattern[str], str]] = [
    (re.compile(r"redis|rdb|aof|哨兵|cluster|缓存击穿|缓存穿透|缓存雪崩|redisson|zset|跳表|大\s*key", re.I), "redis"),
    (re.compile(r"jvm|垃圾回收|\bgc\b|类加载|双亲委派|cms|g1|内存模型|堆内存|栈内存", re.I), "jvm"),
    (re.compile(r"线程池|synchronized|volatile|\bcas\b|\baqs\b|threadlocal|concurrenthashmap|"
                r"阻塞队列|reentrantlock|countdownlatch|semaphore|wait\s*\(\s*\)|sleep\s*\(", re.I), "java_concurrency"),
    (re.compile(r"spring|aop|ioc|bean|循环依赖", re.I), "spring"),
    (re.compile(r"mybatis|mybatis\s*plus", re.I), "mybatis"),
    (re.compile(r"消息队列|kafka|rabbitmq|rocketmq|\bmq\b|消息积压|消息丢失|消息顺序|幂等", re.I), "message_queue"),
    (re.compile(r"tcp|udp|http|https|dns|握手|挥手|滑动窗口|拥塞控制|cookie|session|token|websocket", re.I), "network"),
    (re.compile(r"进程|线程|死锁|虚拟内存|分页|分段|页面置换|进程调度|ipc", re.I), "os"),
    (re.compile(r"\bmysql\b|innodb|索引|b\+|回表|mvcc|事务隔离|redo\s*log|undo\s*log|binlog|"
                r"分库分表|最左前缀", re.I), "mysql"),
    (re.compile(r"hashmap|arraylist|linkedlist|equals|hashcode|stringbuilder|"
                r"面向对象|反射|泛型|异常", re.I), "java"),
    (re.compile(r"\bagent\b|mcp|function\s*calling|react|workflow|记忆压缩|工具调用", re.I), "agent"),
    (re.compile(r"\brag\b|检索增强|召回|重排|chunk|向量检索", re.I), "rag"),
    (re.compile(r"\bllm\b|大模型|transformer|token|温度|上下文窗口", re.I), "llm"),
]

TOPIC_RULES: dict[str, list[tuple[re.Pattern[str], str]]] = {
    "mysql": [
        (re.compile(r"索引|B\+|回表|覆盖索引|最左|explain|慢查询", re.I), "index"),
        (re.compile(r"事务|隔离级别|mvcc|redo|undo|binlog", re.I), "transaction"),
        (re.compile(r"锁|悲观|乐观", re.I), "lock"),
        (re.compile(r"日志", re.I), "log"),
        (re.compile(r"优化|分库|分表", re.I), "optimization"),
    ],
    "redis": [
        (re.compile(r"持久化|rdb|aof", re.I), "persistence"),
        (re.compile(r"过期", re.I), "expiration"),
        (re.compile(r"淘汰", re.I), "eviction"),
        (re.compile(r"主从|哨兵|cluster|高可用", re.I), "replication"),
        (re.compile(r"分布式锁|redisson|看门狗", re.I), "distributed_lock"),
        (re.compile(r"数据类型|zset|大 key|大key", re.I), "data_types"),
        (re.compile(r"缓存|击穿|穿透|雪崩|一致性", re.I), "cache"),
        (re.compile(r"多路复用|单线程", re.I), "io_model"),
    ],
    "jvm": [
        (re.compile(r"垃圾回收|gc|收集器|cms|g1", re.I), "gc"),
        (re.compile(r"内存模型|内存区域", re.I), "memory_model"),
        (re.compile(r"类加载|双亲委派", re.I), "classloader"),
    ],
    "java_concurrency": [
        (re.compile(r"线程池|拒绝策略|阻塞队列", re.I), "thread_pool"),
        (re.compile(r"锁|synchronized|lock|volatile", re.I), "lock"),
        (re.compile(r"cas|aqs", re.I), "synchronization"),
        (re.compile(r"threadlocal", re.I), "thread_local"),
        (re.compile(r"集合|concurrenthashmap", re.I), "collections"),
        (re.compile(r"wait|sleep|线程状态", re.I), "thread_lifecycle"),
    ],
    "java": [
        (re.compile(r"面向对象|封装|继承|多态", re.I), "oop"),
        (re.compile(r"arraylist|linkedlist|hashmap|集合", re.I), "collections"),
        (re.compile(r"string|stringbuilder|stringbuffer", re.I), "string"),
        (re.compile(r"异常|exception", re.I), "exception"),
        (re.compile(r"泛型", re.I), "generics"),
        (re.compile(r"反射", re.I), "reflection"),
        (re.compile(r"equals|hashcode|重载|重写|final|装箱", re.I), "language_basics"),
    ],
    "spring": [
        (re.compile(r"aop", re.I), "aop"),
        (re.compile(r"ioc", re.I), "ioc"),
        (re.compile(r"bean|循环依赖", re.I), "bean"),
        (re.compile(r"设计模式", re.I), "patterns"),
    ],
    "mybatis": [
        (re.compile(r"\$|#|缓存", re.I), "sql_mapping"),
    ],
    "message_queue": [
        (re.compile(r"可靠|丢失", re.I), "reliability"),
        (re.compile(r"幂等", re.I), "idempotency"),
        (re.compile(r"积压", re.I), "backlog"),
        (re.compile(r"顺序", re.I), "ordering"),
        (re.compile(r"事务", re.I), "transaction"),
        (re.compile(r"组件|对比|选型", re.I), "components"),
    ],
    "network": [
        (re.compile(r"tcp|udp", re.I), "tcp_udp"),
        (re.compile(r"握手|挥手", re.I), "handshake"),
        (re.compile(r"滑动窗口|拥塞", re.I), "flow_control"),
        (re.compile(r"http|https", re.I), "http"),
        (re.compile(r"dns", re.I), "dns"),
        (re.compile(r"cookie|session|token", re.I), "session"),
    ],
    "os": [
        (re.compile(r"进程|线程", re.I), "process_thread"),
        (re.compile(r"调度", re.I), "scheduling"),
        (re.compile(r"死锁", re.I), "deadlock"),
        (re.compile(r"虚拟内存|分页|分段|页面置换", re.I), "memory"),
        (re.compile(r"ipc|通信", re.I), "ipc"),
    ],
    "agent": [(re.compile(r".*", re.S), "agent")],
    "rag": [(re.compile(r".*", re.S), "rag")],
    "llm": [(re.compile(r".*", re.S), "llm")],
}
VERSION_RE = re.compile(
    r"\b(MySQL|Redis|JDK|Java|Spring(?:\s*Boot)?|Kafka|RocketMQ|HTTP)\s*([0-9]+(?:\.[0-9]+)*)\b",
    re.I,
)


def section_tags(section: str | None) -> tuple[str, str]:
    raw = (section or "").strip()
    if raw in SECTION_TAGS:
        return SECTION_TAGS[raw]
    normalized = re.sub(r"[\s\u3000·•:：,，。.！!？?/\\|（）()\[\]【】\"'“”‘’\-_]+",
                        "", raw.casefold())
    for suffix in ("面试题", "试题", "篇", "命令"):
        if normalized.endswith(suffix):
            normalized = normalized[:-len(suffix)]
    return _SECTION_ALIASES.get(normalized, ("general", "general"))


def detect_technology(question: str, section: str | None) -> tuple[str, str]:
    domain, section_technology = section_tags(section)
    technology = section_technology
    text = question.casefold()
    for alias, canonical in TECHNOLOGY_ALIASES.items():
        if re.search(rf"(?<![a-z]){re.escape(alias)}(?![a-z])", text):
            technology = canonical
            break
    if technology == "general":
        for pattern, canonical in TECH_KEYWORDS:
            if pattern.search(text):
                technology = canonical
                break
    domain = {
        "mysql": "database", "redis": "database",
        "jvm": "java", "java_concurrency": "java", "java": "java",
        "spring": "java", "mybatis": "java", "cpp": "language", "golang": "language",
        "go": "language",
        "message_queue": "middleware", "network": "network",
        "os": "os", "agent": "ai", "rag": "ai", "llm": "ai",
        "linux": "tools", "git": "tools", "distributed": "architecture",
        "system_design": "architecture", "algorithm": "algorithm",
        "testing": "testing",
    }.get(technology, domain)
    return domain, technology


def detect_topic(question: str, technology: str) -> tuple[str, str | None]:
    for pattern, topic in TOPIC_RULES.get(technology, []):
        if pattern.search(question):
            return topic, None
    return "general", None


def estimate_depth(question: str) -> int:
    text = question.casefold()
    if re.search(r"设计|权衡|选型|架构|高并发|分布式|容灾|方案", text):
        return 5
    if re.search(r"排查|异常|边界|优化|失效|死锁|调优|故障|问题", text):
        return 4
    if re.search(r"原理|底层|机制|源码|如何实现|内部|实现", text):
        return 3
    if re.search(r"区别|使用|场景|怎么用|参数|配置|流程|对比", text):
        return 2
    return 1 if re.search(r"是什么|概念|定义|有哪些", text) else 2


def difficulty_for_depth(depth: int) -> str:
    return "easy" if depth <= 2 else "medium" if depth <= 3 else "hard"


def detect_version(text: str) -> str | None:
    match = VERSION_RE.search(text)
    return f"{match.group(1)} {match.group(2)}" if match else None


def standardize_question(question: str) -> str:
    text = re.sub(r"^\s*问\s*\d+\s*[：:]\s*", "", question)
    text = re.sub(r"^(?:说一下|讲一下|讲一讲|说说|介绍一下)\s*", "", text)
    text = re.sub(r"\s+", " ", text).strip()
    return text or question.strip()
