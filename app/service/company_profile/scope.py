"""Role, round and department normalization for profile scoping (B2)."""

from __future__ import annotations

import re
import unicodedata

from app.service.company_profile.names import normalize_company_key


def _text(value: str | None) -> str:
    return unicodedata.normalize("NFKC", value or "").strip().casefold()


_ROLE_RULES: tuple[tuple[str, tuple[str, ...]], ...] = (
    ("fullstack", ("全栈", "fullstack", "full-stack")),
    ("algorithm", ("算法", "机器学习", "深度学习", "大模型", "推荐", "搜索", "nlp", "cv",
                   "计算机视觉", "数据挖掘", "模型训练")),
    ("data", ("数据开发", "大数据", "数仓", "数据仓库", "etl", "数据分析", "数据工程",
              "数据平台")),
    ("test", ("测试", "测开", "qa", "quality assurance", "自动化测试")),
    ("frontend", ("前端", "web前端", "react", "vue", "javascript", "typescript")),
    ("client", ("客户端", "安卓", "android", "ios", "移动端", "鸿蒙", "flutter")),
    ("devops", ("运维", "sre", "devops", "云原生", "kubernetes", "k8s")),
    ("security", ("安全", "渗透", "攻防", "风控")),
    ("product", ("产品经理", "产品", "运营")),
    ("embedded", ("嵌入式", "驱动", "硬件", "固件", "单片机")),
    ("infrastructure", ("gpu", "算力", "基础设施", "平台研发", "云平台", "存储研发")),
    ("ai_application", ("ai应用", "ai开发", "ai工程", "ai研发", "ai agent", "agent",
                        "llm应用", "大模型应用", "智能体")),
    ("backend", ("后端", "后台", "服务端", "java", "golang", "go开发", "python开发",
                 "c++", "c#", "node", "php", "backend", "server")),
)

_ROLE_LABELS = {
    "fullstack": "全栈",
    "algorithm": "算法",
    "data": "数据",
    "test": "测试",
    "frontend": "前端",
    "client": "客户端",
    "devops": "运维",
    "security": "安全",
    "product": "产品",
    "embedded": "嵌入式",
    "infrastructure": "基础设施",
    "ai_application": "AI 应用",
    "backend": "后端",
    "other": "其他",
    "all": "全部岗位",
    "unknown": "未知岗位",
}

_ROUND_RULES: tuple[tuple[str, tuple[str, ...]], ...] = (
    ("written", ("笔试", "written")),
    ("ai", ("ai面试", "ai面", "机器面")),
    ("group", ("群面", "group")),
    ("hr", ("hr面", "hr", "人力")),
    ("manager", ("主管面", "经理面", "leader面", "总监面", "boss面")),
    ("multi", ("一二三面", "三轮", "多轮", "all")),
    ("first", ("一面", "1面", "初面", "第一轮", "first")),
    ("second", ("二面", "2面", "复面", "second")),
    ("third", ("三面", "3面", "终面", "new三面", "third")),
    ("fourth", ("四面", "4面", "fourth")),
)

_ROUND_LABELS = {
    "written": "笔试",
    "ai": "AI 面",
    "group": "群面",
    "hr": "HR 面",
    "manager": "主管面",
    "multi": "多轮",
    "first": "一面",
    "second": "二面",
    "third": "三面",
    "fourth": "四面",
    "other": "其他轮次",
    "all": "全部轮次",
    "unknown": "未知轮次",
}

_DEPARTMENT_TOKENS = (
    "中国交易与广告", "国际电商", "金融科技", "生活服务", "企业服务", "基础架构",
    "技术架构", "广告中台", "智能客服", "智能驾驶", "本地生活", "到店", "到家",
    "优选", "飞书", "微信支付", "微信读书", "微信", "腾讯云", "云智", "酷狗",
    "TME", "WXG", "CSIG", "PCG", "TEG", "IEG", "AMS", "CDG", "FI", "抖音", "电商",
)

_RECRUITMENT_RULES: tuple[tuple[str, tuple[str, ...]], ...] = (
    ("internship", ("实习", "intern", "日常实习", "暑期实习", "转正实习", "转正")),
    ("campus", ("校招", "校园招聘", "秋招", "春招", "应届", "毕业生", "校招生")),
    ("experienced", ("社招", "社会招聘", "experienced", "跳槽")),
)

_RECRUITMENT_LABELS = {
    "internship": "实习",
    "campus": "校招",
    "experienced": "社招",
    "other": "其他",
    "all": "全部招聘类型",
    "unknown": "未知招聘类型",
}


def normalize_role_family(value: str | None) -> str:
    text = _text(value)
    if not text:
        return "all"
    compact = re.sub(r"[\s·•:：,，。.！!？?/\\|（）()\[\]【】\"'“”‘’\-_]+", "", text)
    for family, tokens in _ROLE_RULES:
        if any(token in compact for token in tokens):
            return family
    return "other"


def normalize_round_family(value: str | None) -> str:
    text = _text(value)
    if not text:
        return "all"
    compact = re.sub(r"[\s·•:：,，。.！!？?/\\|（）()\[\]【】\"'“”‘’\-_]+", "", text)
    for family, tokens in _ROUND_RULES:
        if any(token in compact for token in tokens):
            return family
    return "unknown"


def normalize_recruitment_type(value: str | None) -> str:
    text = _text(value)
    if not text:
        return "all"
    compact = re.sub(r"[\s·•:：,，。.！!？?/\\|（）()\[\]【】\"'“”‘’\-_]+", "", text)
    if re.search(r"\d{2}届", compact):
        return "campus"
    for family, tokens in _RECRUITMENT_RULES:
        if any(token in compact for token in tokens):
            return family
    return "unknown"


def recruitment_label(family: str) -> str:
    return _RECRUITMENT_LABELS.get(family, family)


def role_label(family: str) -> str:
    return _ROLE_LABELS.get(family, family)


def round_label(family: str) -> str:
    return _ROUND_LABELS.get(family, family)


def extract_department(company_department: str | None, position: str | None) -> str | None:
    """Use an explicit company annotation first, then recognisable position tokens.

    Multiple tokens are joined so a later filter can match any of them (for
    example ``微信支付 / WXG``), while the profile still displays a readable value.
    """
    tokens: list[str] = []
    if company_department and company_department.strip():
        tokens.append(company_department.strip())
    text = unicodedata.normalize("NFKC", position or "")
    compact = text.casefold()
    for token in _DEPARTMENT_TOKENS:
        if token.casefold() in compact and token not in tokens:
            if any(token in existing for existing in tokens):
                continue
            tokens.append(token)
    return " / ".join(tokens) or None


def department_matches(requested: str | None, actual: str | None) -> bool:
    if not requested:
        return True
    if not actual:
        return False
    return normalize_company_key(requested) in normalize_company_key(actual) or \
        normalize_company_key(actual) in normalize_company_key(requested)
