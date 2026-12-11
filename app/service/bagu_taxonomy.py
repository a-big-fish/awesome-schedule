"""Stable technology/topic labels and depth heuristics for 八股 cards."""

from __future__ import annotations

import re
import unicodedata
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from app.model.bagu_card import BaguCard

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
    "java": ("java", "java"),
    "java基础": ("java", "java"),
    "java集合": ("java", "java"),
    "java并发编程": ("java", "java_concurrency"),
    "java虚拟机": ("java", "jvm"),
    "spring": ("java", "spring"),
    "mybatis": ("java", "mybatis"),
    "c++": ("language", "cpp"),
    "cpp": ("language", "cpp"),
    "golang": ("language", "golang"),
    "go": ("language", "golang"),
    "消息队列": ("middleware", "message_queue"),
    "计算机网络": ("network", "network"),
    "操作系统": ("os", "os"),
    "数据结构": ("algorithm", "algorithm"),
    "算法": ("algorithm", "algorithm"),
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

DATA_STRUCTURE_TOPIC = "data_structure"
# Earlier importers assigned these topics to broad categories.
LEGACY_TAXONOMY_TOPICS = frozenset({
    "general", "algorithm", "language_basics", "index", "collections", "data_types",
})

_DATA_STRUCTURE = re.compile(
    r"红黑树|\bred[- ]?black\s+tree\b|\brbtree\b|(?<![a-z0-9_])avl(?![a-z0-9_])|"
    r"(?<![a-z0-9_])b\+?\s*(?:树|[- ]?tree(?![a-z0-9_]))|二叉(?:搜索|查找|排序|平衡)?树|平衡二叉树|"
    r"字典树|前缀树|\btrie\b|树状数组|线段树|并查集|哈希表|散列表|"
    r"跳表|\bskip\s+list\b|链表|\blinked\s+list\b|小顶堆|大顶堆|"
    r"优先队列|(?:栈|队列)的(?:实现|数据结构)|栈和队列|\bdata\s+structures?\b|数据结构",
    re.I,
)
_CPP_SUBJECT = re.compile(
    r"(?<![a-z0-9_])c\s*\+\s*\+(?![a-z0-9_])|(?<![a-z0-9_])(?:cpp|stl)(?![a-z0-9_])|(?<![a-z0-9_])std\s*::|"
    r"(?<![a-z0-9_])(?:shared_ptr|unique_ptr|weak_ptr|string_view|nullptr|constexpr|decltype|noexcept|"
    r"reinterpret_cast|static_cast|dynamic_cast|unordered_map|unordered_set|raii)(?![a-z0-9_])|"
    r"引用折叠|右值引用|移动语义|有序关联容器|虚析构|虚函数表|拷贝构造",
    re.I,
)
_JAVA_CONCURRENCY_SUBJECT = re.compile(
    r"(?<![a-z0-9_])(?:synchronized|reentrantlock|threadlocal|concurrenthashmap|threadpoolexecutor|"
    r"completablefuture|countdownlatch|juc|jmm|aqs)(?![a-z0-9_])|"
    r"java[^。？?]{0,18}(?:线程|并发|内存模型)|虚拟线程",
    re.I,
)
_JAVA_SUBJECT = re.compile(
    r"(?<![a-z0-9_])(?:hashmap|linkedhashmap|treemap|hashset|treeset|arraylist|linkedlist|stringbuilder|"
    r"stringbuffer|serializable|servlet|jdk)(?![a-z0-9_])|"
    r"(?<![a-z0-9_])java(?![a-z0-9_])|自动装箱|类型擦除",
    re.I,
)
_STORAGE_STRUCTURE_CONTEXT = re.compile(r"innodb|mysql|索引|回表|叶子节点.*存(?:数据|记录)", re.I)
_TECHNOLOGY_DOMAIN = {
    "mysql": "database", "redis": "database",
    "jvm": "java", "java_concurrency": "java", "java": "java",
    "spring": "java", "mybatis": "java", "cpp": "language", "golang": "language",
    "go": "language", "message_queue": "middleware", "network": "network",
    "os": "os", "agent": "ai", "rag": "ai", "llm": "ai",
    "linux": "tools", "git": "tools", "distributed": "architecture",
    "system_design": "architecture", "algorithm": "algorithm", "testing": "testing",
}


TOPIC_RULES: dict[str, list[tuple[re.Pattern[str], str]]] = {
    "cpp": [
        (re.compile(r"智能指针|shared_ptr|unique_ptr|weak_ptr|引用计数|资源管理|内存管理|"
                    r"内存泄漏|悬空指针|\bnew\b|\bdelete\b|\braii\b|malloc|\bfree\b", re.I), "memory_management"),
        (re.compile(r"模板|template|特化|\bsfinae\b", re.I), "templates"),
        (re.compile(r"线程|并发|互斥|锁|atomic|mutex|semaphore|condition_variable", re.I), "concurrency"),
        (re.compile(r"\bstl\b|容器|迭代器|\b(?:vector|set|map|list|deque|queue|array|"
                    r"unordered_map|unordered_set)\b|\bstd\s*::", re.I), "standard_library"),
        (re.compile(r"面向对象|虚函数|虚析构|多态|封装|继承|重载|构造函数|析构函数", re.I), "oop"),
        (re.compile(r"引用|对象|语言|\b(?:const|constexpr|decltype|auto|nullptr|noexcept|pointer)\b|"
                    r"拷贝|移动语义|指针|作用域|数据类型|宏|预处理|运算符", re.I), "language_basics"),
    ],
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
        (re.compile(r"面向对象|封装|继承|多态|抽象类|接口(?:与|和|的)默认方法", re.I), "oop"),
        (re.compile(r"arraylist|linkedlist|hashmap|treemap|hashset|treeset|集合|迭代器", re.I), "collections"),
        (re.compile(r"string|stringbuilder|stringbuffer", re.I), "string"),
        (re.compile(r"异常|exception", re.I), "exception"),
        (re.compile(r"泛型|类型擦除", re.I), "generics"),
        (re.compile(r"反射", re.I), "reflection"),
        (re.compile(r"equals|hashcode|重载|重写|final|装箱|基本(?:数据)?类型|引用类型|"
                    r"深拷贝|浅拷贝|lambda|注解|序列化|作用域", re.I), "language_basics"),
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
    raw = unicodedata.normalize("NFKC", section or "").strip()
    if raw in SECTION_TAGS:
        return SECTION_TAGS[raw]
    normalized = re.sub(r"[\s\u3000·•:：,，。.！!？?/\\|（）()\[\]【】\"'“”‘’\-_]+",
                        "", raw.casefold())
    for suffix in ("面试题", "试题", "篇", "命令"):
        if normalized.endswith(suffix):
            normalized = normalized[:-len(suffix)]
    return _SECTION_ALIASES.get(normalized, ("general", "general"))


def detect_technology(question: str, section: str | None) -> tuple[str, str]:
    """Identify a technology from explicit names and source context."""
    domain, section_technology = section_tags(section)
    text = unicodedata.normalize("NFKC", question).casefold()
    technology = _named_technology(text)

    if not technology and _DATA_STRUCTURE.search(text):
        if section_technology in {"mysql", "redis"}:
            technology = section_technology
        elif section_technology not in {"algorithm", "cpp", "java"} and _STORAGE_STRUCTURE_CONTEXT.search(text):
            technology = "mysql"
        else:
            technology = "algorithm"

    if not technology:
        technology = section_technology
    if technology == "general":
        technology = next((canonical for pattern, canonical in TECH_KEYWORDS if pattern.search(text)), "general")
    return _TECHNOLOGY_DOMAIN.get(technology, domain), technology


def _named_technology(text: str) -> str | None:
    if _CPP_SUBJECT.search(text):
        return "cpp"
    # Framework and VM names are more specific than a mention of Java.
    for alias in ("mysql", "redis", "reids", "jvm", "spring", "mybatis"):
        if re.search(rf"(?<![a-z0-9_]){alias}(?![a-z0-9_])", text):
            return TECHNOLOGY_ALIASES[alias]
    if _JAVA_CONCURRENCY_SUBJECT.search(text):
        return "java_concurrency"
    if _JAVA_SUBJECT.search(text):
        return "java"
    for alias, canonical in TECHNOLOGY_ALIASES.items():
        if alias != "数据结构" and re.search(rf"(?<![a-z0-9_]){re.escape(alias)}(?![a-z0-9_])", text):
            return canonical
    return None


def detect_topic(question: str, technology: str) -> tuple[str, str | None]:
    """Choose a knowledge topic independently of the technology label."""
    question = unicodedata.normalize("NFKC", question)
    if technology in {"algorithm", "cpp", "java", "java_concurrency"} and _DATA_STRUCTURE.search(question):
        return DATA_STRUCTURE_TOPIC, None
    for pattern, topic in TOPIC_RULES.get(technology, []):
        if pattern.search(question):
            return topic, None
    return "general", None


def repair_legacy_taxonomy(
    question: str, domain: str, technology: str, topic: str, subtopic: str | None,
    *, section: str | None = None, manual_edited: bool = False, source_review_only: bool = False,
) -> tuple[str, str, str, str | None]:
    """Project old automatic tags without rewriting the card or its reviews."""
    original = domain, technology, topic, subtopic
    if topic not in LEGACY_TAXONOMY_TOPICS or subtopic or (manual_edited and not source_review_only):
        return original

    inferred_domain, inferred_technology = detect_technology(question, section)
    inferred_topic, _ = detect_topic(question, inferred_technology)
    if inferred_topic == DATA_STRUCTURE_TOPIC and technology in {
        "general", "algorithm", "cpp", "java", "java_concurrency", "mysql", "redis",
    }:
        # Avoid losing a specific language attribution when legacy source
        # metadata is missing and the stem has only a structure name.
        if inferred_technology == "algorithm" and technology in {"cpp", "java", "java_concurrency"} and not section:
            return domain, technology, DATA_STRUCTURE_TOPIC, subtopic
        return (domain if technology == inferred_technology else inferred_domain,
                inferred_technology, inferred_topic, subtopic)

    if technology in {"general", "os", "cpp", "java", "java_concurrency"} and inferred_technology in {
        "cpp", "java", "java_concurrency",
    }:
        if inferred_technology != technology and not _named_technology(unicodedata.normalize("NFKC", question).casefold()):
            return original
        if inferred_topic != "general" or technology == "general":
            return (domain if technology == inferred_technology else inferred_domain,
                    inferred_technology, inferred_topic, subtopic)
    return original


def repair_card_taxonomy(card: BaguCard, *, source_review_only: bool = False) -> BaguCard:
    """Project repaired taxonomy onto a card with its identity and answer unchanged."""
    section = next((ref.section for ref in card.source_refs
                    if section_tags(ref.section)[1] != "general"), None)
    domain, technology, topic, subtopic = repair_legacy_taxonomy(
        card.question, card.domain, card.technology, card.topic, card.subtopic,
        section=section, manual_edited=card.manual_edited, source_review_only=source_review_only,
    )
    if (domain, technology, topic, subtopic) == (card.domain, card.technology, card.topic, card.subtopic):
        return card
    return card.model_copy(update={
        "domain": domain, "technology": technology, "topic": topic, "subtopic": subtopic,
    })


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
