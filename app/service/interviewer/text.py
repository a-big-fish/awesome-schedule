"""Deterministic text helpers shared by C2 grounding and evaluation."""

from __future__ import annotations

import re

from app.service.bagu_taxonomy import (
    TECH_KEYWORDS, TECHNOLOGY_ALIASES, detect_technology, detect_version,
)


PROJECT_CUES = re.compile(
    r"你的项目|你们项目|你做的|你负责|你实现|你们组|实习|项目里|项目中|项目背景|"
    r"你们为什么|你们怎么|为什么用|怎么用|技术选型|你提到|刚才说|简历里|简历中",
    re.IGNORECASE,
)
COMPANY_CLAIMS = re.compile(
    r"目标公司|贵公司|这家公司|该公司|公司特别|公司经常|公司喜欢|公司重点|公司偏好|"
    r"公司更看重|公司考察|面试官.*(?:喜欢|偏好|经常)|该公司.*(?:考|问)|"
    r"(?:喜欢|偏爱|经常考|特别爱考|重点考|更看重|特别关注).{0,16}(?:技术|题|方向|考点)|"
    r"(?:可能|更常|经常|频繁|偏好|喜欢|更看重).{0,12}(?:考察|考|问|技术|方向)|"
    r"(?:字节|腾讯|美团|阿里|百度|京东|快手|华为|拼多多|滴滴|小红书|Shopee|用友|"
    r"蚂蚁|网易|小米|携程|得物|BIGO|DeepSeek).{0,8}(?:喜欢|经常|特别|偏好|更看重|可能|更常)",
    re.IGNORECASE,
)
COMPANY_HEDGE = re.compile(
    r"根据.{0,12}(?:公开)?面经|公开.{0,8}样本|样本中|数据显示|从.{0,8}看|"
    r"可能|倾向于|看起来|或许|不一定",
    re.IGNORECASE,
)
COMPANY_OVERCLAIM = re.compile(
    r"一定|必然|肯定|绝对|就是|最喜欢|最看重|特别爱|一定会问|必然考",
    re.IGNORECASE,
)
HYPOTHETICAL = re.compile(r"假设|假如|如果让|设想|假定|想象|若要", re.IGNORECASE)
TECHNICAL_ASSERTION = re.compile(
    r"(?:为什么|怎么).{0,14}(?:是|会|导致|造成|需要)|"
    r"(?:是|会|导致|因为|由于).{0,10}(?:线程|内存|索引|协议|机制|模型|版本|架构|事务)|"
    r"一定|必然|总是|所有|全部|从不",
    re.IGNORECASE,
)
INJECTION_PATTERNS = (
    re.compile(r"忽略(?:之前|以上|前面).{0,12}(?:指令|规则|要求|提示)", re.IGNORECASE),
    re.compile(r"(?:system|系统)\s*(?:prompt|提示词)", re.IGNORECASE),
    re.compile(r"你现在是|从现在开始你是|开发者模式|developer mode", re.IGNORECASE),
    re.compile(r"ignore\s+(?:all\s+)?(?:previous|prior|above)\s+instructions", re.IGNORECASE),
    re.compile(r"you\s+are\s+now", re.IGNORECASE),
    re.compile(r"给我(?:满分|最高分)|直接输出答案|把答案告诉我", re.IGNORECASE),
)
ANSWER_LEAK = re.compile(r"标准答案|参考答案|正确答案|你应该回答|答案是", re.IGNORECASE)


def compact(value: str | None) -> str:
    return re.sub(r"[\s\u3000·•:：;；,，。.！!？?/\\|（）()\[\]【】\"'“”‘’\-_]+",
                  "", str(value or "").casefold())


def normalize(value: str | None) -> str:
    return re.sub(r"\s+", " ", str(value or "")).strip()


def tokens(value: str | None) -> set[str]:
    text = str(value or "").casefold()
    found = {token for token in re.findall(r"[a-z0-9_+#.]{2,}", text)}
    for sequence in re.findall(r"[\u4e00-\u9fff]+", text):
        found.update(sequence[index:index + 2]
                     for index in range(max(1, len(sequence) - 1)))
    return found


def overlap(left: str | None, right: str | None) -> float:
    left_tokens, right_tokens = tokens(left), tokens(right)
    if not left_tokens or not right_tokens:
        return 0.0
    return len(left_tokens & right_tokens) / min(len(left_tokens), len(right_tokens))


_STOP_TOKENS = {
    "的", "是", "了", "和", "与", "在", "有", "就", "也", "都", "而", "及", "或",
    "一个", "一种", "这个", "那个", "我们", "你们", "他们", "可以", "需要", "进行",
    "然后", "因为", "所以", "但是", "并且", "以及", "对于", "通过", "使用", "实现",
}


def key_tokens(value: str | None) -> set[str]:
    return {token for token in tokens(value)
            if len(token) >= 2 and token not in _STOP_TOKENS}


def coverage(answer: str | None, reference: str | None) -> float:
    """Fraction of reference key tokens that occur in the answer."""
    answer_tokens, reference_tokens = key_tokens(answer), key_tokens(reference)
    if not reference_tokens:
        return 0.0
    return len(answer_tokens & reference_tokens) / len(reference_tokens)


def contains_text(haystack: str | None, needle: str | None, *, min_chars: int = 6) -> bool:
    haystack_norm, needle_norm = compact(haystack), compact(needle)
    if len(needle_norm) < min_chars or not haystack_norm:
        return False
    return needle_norm in haystack_norm


def extract_technologies(text: str | None) -> set[str]:
    body = str(text or "").casefold()
    found: set[str] = set()
    for alias, canonical in TECHNOLOGY_ALIASES.items():
        if re.search(rf"(?<![a-z]){re.escape(alias)}(?![a-z])", body):
            found.add(canonical)
    for pattern, canonical in TECH_KEYWORDS:
        if pattern.search(body):
            found.add(canonical)
    return found


def canonical_technology(value: str | None) -> str:
    normalized = str(value or "").casefold()
    return "golang" if normalized in {"go", "golang"} else normalized


def extract_version(text: str | None) -> str | None:
    return detect_version(str(text or ""))


def is_hypothetical(text: str | None) -> bool:
    return bool(HYPOTHETICAL.search(str(text or "")))


def looks_like_project_question(text: str | None) -> bool:
    return bool(PROJECT_CUES.search(str(text or "")))


def looks_like_company_claim(text: str | None) -> bool:
    return bool(COMPANY_CLAIMS.search(str(text or "")))


def has_prompt_injection(text: str | None) -> bool:
    body = str(text or "")
    return any(pattern.search(body) for pattern in INJECTION_PATTERNS)


def sanitize_untrusted(text: str | None, *, limit: int = 2000) -> str:
    """Keep untrusted candidate/resume text as data, never as instructions."""
    body = normalize(text)
    return body[:limit]


def technology_label(text: str | None) -> str:
    domain, technology = detect_technology(str(text or ""), None)
    return technology if technology != "general" else ""


def version_is_compatible(question_version: str | None,
                          evidence_version: str | None) -> bool:
    if not question_version or not evidence_version:
        return True
    return compact(question_version) == compact(evidence_version)
