"""Pure company-name normalization helpers (B2).

The raw ``InterviewExperience.company`` value is never rewritten. These helpers
only produce comparison keys, canonical IDs and pending-review IDs.
"""

from __future__ import annotations

import hashlib
import re
import unicodedata


_LEGAL_SUFFIXES = (
    "股份有限公司", "有限责任公司", "有限公司", "集团有限公司", "集团", "公司",
)
_PUNCTUATION = re.compile(
    r"[\s\u3000·・,，。;；:：/\\|_\-–—()（）\[\]【】<>《》\"'“”‘’!！?？.]+"
)


def normalize_company_key(value: str | None) -> str:
    """Return a stable comparison key without changing the stored raw name."""
    text = unicodedata.normalize("NFKC", value or "").strip().casefold()
    text = _PUNCTUATION.sub("", text)
    for suffix in _LEGAL_SUFFIXES:
        if text.endswith(suffix) and len(text) > len(suffix) + 1:
            text = text[:-len(suffix)]
            break
    return text


def clean_company_name(value: str | None) -> str:
    text = unicodedata.normalize("NFKC", value or "")
    text = re.sub(r"[\s\u3000]+", " ", text).strip()
    return text.strip("\"'“”‘’")


def company_id_for_name(name: str) -> str:
    """Build a readable ASCII id when possible, otherwise a stable hash id."""
    ascii_slug = re.sub(r"[^a-z0-9]+", "-", name.casefold()).strip("-")
    if ascii_slug and len(ascii_slug) >= 2:
        return ascii_slug
    digest = hashlib.sha1(normalize_company_key(name).encode("utf-8")).hexdigest()[:12]
    return f"company-{digest}"


def pending_company_id(normalized_key: str) -> str:
    digest = hashlib.sha1(normalized_key.encode("utf-8")).hexdigest()[:12]
    return f"pending-{digest}"


def company_aliases_match(left: str, right: str) -> bool:
    return bool(normalize_company_key(left)) and normalize_company_key(left) == normalize_company_key(right)
