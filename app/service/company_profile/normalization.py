"""Company name resolution and alias maintenance (B2).

Resolution is conservative:
* exact curated aliases first;
* annotation/suffix stripping only when the resulting base already resolves;
* unknown raw names become ``pending`` entities, never silently merged.
"""

from __future__ import annotations

import hashlib
import json
import re
import time
from datetime import datetime
from threading import RLock
from typing import Iterable
from zoneinfo import ZoneInfo

from app.mapper.base_company_profile_mapper import BaseCompanyProfileMapper
from app.model.company_profile import (
    CompanyAlias, CompanyAliasStatus, CompanyAliasType, CompanyEntity, CompanyMatch,
)
from app.service.company_profile.names import (
    clean_company_name, company_id_for_name, normalize_company_key, pending_company_id,
)
from app.service.company_profile.seed import seed_entities


def _now() -> datetime:
    return datetime.now(ZoneInfo("Asia/Shanghai"))


_PARENTHETICAL = re.compile(r"^(?P<base>.+?)[（(](?P<annotation>[^）)]+)[）)]\s*$")
_SPLIT_ANNOTATION = re.compile(r"^(?P<base>[^，,/]+)[，,/]\s*(?P<annotation>.+)$")
_TRAILING = re.compile(
    r"^(?P<base>.+?)(?:\s*[-–—·]?\s*)(?P<annotation>"
    r"c\+\+|java|golang|go|python|安卓|android|ios|前端|后端|测试|面试|笔试|"
    r"一面|二面|三面|四面|第[一二三四]轮|秋招|春招|实习|社招|校招|"
    r"\d{1,2}[./-]\d{1,2}(?:[./-]\d{1,2})?|\d{1,4}"
    r")\s*$",
    re.IGNORECASE,
)
# A standalone Chinese numeral is only an annotation when separated by whitespace;
# otherwise a legitimate company name such as "美团三" would be silently merged.
_TRAILING_NUMERAL = re.compile(r"^(?P<base>.+?)\s+(?P<annotation>[一二三四])\s*$")
_DEPARTMENT_WORDS = (
    "应用软件", "交易与广告", "事业群", "事业部", "部门", "团队", "中心", "实验室",
    "金融科技", "国际电商", "生活服务", "企业服务", "基础架构", "技术架构",
)


def _is_department(annotation: str) -> bool:
    return any(word in annotation for word in _DEPARTMENT_WORDS)


class CompanyNormalizationService:
    def __init__(self, mapper: BaseCompanyProfileMapper,
                 *, cache_ttl_seconds: float = 60.0) -> None:
        self.mapper = mapper
        self.cache_ttl_seconds = max(0.0, float(cache_ttl_seconds))
        self._entities: dict[str, CompanyEntity] = {}
        self._alias_index: dict[str, list[tuple[str, CompanyAlias]]] = {}
        self._loaded = False
        self._loaded_at = 0.0
        self._lock = RLock()

    # ------------------------------------------------------------------ registry
    def _load(self, *, force: bool = False) -> None:
        with self._lock:
            fresh = (self._loaded
                     and time.monotonic() - self._loaded_at < self.cache_ttl_seconds)
            if fresh and not force:
                return
            self._entities = {entity.company_id: entity for entity in self.mapper.list_entities()}
            self._rebuild_index()
            self._loaded = True
            self._loaded_at = time.monotonic()

    def reload(self) -> None:
        with self._lock:
            self._loaded = False
            self._entities = {}
            self._alias_index = {}
        self._load(force=True)

    def revision(self) -> str:
        """Hash the alias registry so caches invalidate after manual corrections."""
        self._load()
        payload = [
            (entity.company_id, entity.canonical_name, entity.status,
             entity.merge_policy, entity.parent_company_id,
             sorted((alias.value, alias.status, alias.merge_policy,
                     alias.updated_at.isoformat()) for alias in entity.aliases))
            for entity in sorted(self._entities.values(), key=lambda item: item.company_id)
        ]
        return hashlib.sha256(
            json.dumps(payload, ensure_ascii=False, sort_keys=True).encode("utf-8")
        ).hexdigest()

    def _rebuild_index(self) -> None:
        index: dict[str, list[tuple[str, CompanyAlias]]] = {}
        for entity in self._entities.values():
            if entity.status == "archived":
                continue
            for alias in entity.aliases:
                key = alias.normalized or normalize_company_key(alias.value)
                index.setdefault(key, []).append((entity.company_id, alias))
        self._alias_index = index

    def _put(self, entity: CompanyEntity) -> CompanyEntity:
        unique: dict[str, CompanyAlias] = {}
        for alias in entity.aliases:
            key = alias.normalized or normalize_company_key(alias.value)
            alias.normalized = key
            unique.setdefault(key, alias)
        entity.aliases = list(unique.values())
        saved = self.mapper.save_entity(entity)
        self._entities[saved.company_id] = saved
        self._rebuild_index()
        return saved

    def ensure_seeded(self, raw_names: Iterable[str] = ()) -> None:
        """Persist curated entities and pending entities for observed raw names.

        Existing entities and aliases are not overwritten, so human edits survive
        repeated seed runs. New curated aliases are added only when absent.
        """
        self._load()
        for seed in seed_entities():
            current = self._entities.get(seed.company_id)
            if current is None:
                self._put(seed)
                continue
            known = {alias.normalized for alias in current.aliases}
            missing = [alias for alias in seed.aliases if alias.normalized not in known]
            if missing:
                current.aliases.extend(alias.model_copy(deep=True) for alias in missing)
                current.updated_at = max(current.updated_at,
                                         max(alias.updated_at for alias in missing))
                self._put(current)
        for raw in raw_names:
            if (raw or "").strip():
                self.resolve(raw, register_pending=True)

    def list_entities(self) -> list[CompanyEntity]:
        self._load()
        return [entity.model_copy(deep=True) for entity in
                sorted(self._entities.values(), key=lambda item: (item.canonical_name.casefold(),
                                                                   item.company_id))]

    def get_entity(self, company_id: str) -> CompanyEntity | None:
        self._load()
        entity = self._entities.get(company_id)
        return entity.model_copy(deep=True) if entity else None

    def list_pending_aliases(self) -> list[dict]:
        self._load()
        rows = []
        for entity in self._entities.values():
            for alias in entity.aliases:
                if alias.status == "pending":
                    rows.append({
                        "company_id": entity.company_id,
                        "canonical_name": entity.canonical_name,
                        "alias": alias.value,
                        "normalized": alias.normalized,
                        "alias_type": alias.alias_type,
                        "status": alias.status,
                        "merge_policy": entity.merge_policy,
                        "source": alias.source,
                        "note": alias.note or "",
                        "updated_at": alias.updated_at,
                    })
        return sorted(rows, key=lambda row: (row["canonical_name"].casefold(), row["alias"].casefold()))

    # ------------------------------------------------------------------ resolve
    def _lookup(self, key: str) -> tuple[CompanyEntity, CompanyAlias] | None:
        if not key:
            return None
        candidates = [(company_id, alias)
                      for company_id, alias in self._alias_index.get(key, [])
                      if alias.status != "rejected"]
        if not candidates:
            return None

        def rank(item: tuple[str, CompanyAlias]) -> tuple[int, int, int]:
            entity = self._entities[item[0]]
            alias = item[1]
            return (
                0 if alias.status == "confirmed" else 1,
                0 if entity.status == "confirmed" else 1,
                0 if entity.merge_policy == "same_company" else 1,
            )

        company_id, alias = min(candidates, key=rank)
        return self._entities[company_id], alias

    def _match(self, raw: str, entity: CompanyEntity, alias: CompanyAlias | None, *,
               match_type: str, department: str | None = None) -> CompanyMatch:
        warnings: list[str] = []
        if entity.status == "pending":
            warnings.append("company_entity_pending")
        if alias and alias.status == "pending":
            warnings.append("company_alias_pending")
        if entity.merge_policy == "separate_entity":
            warnings.append("separate_recruiting_entity")
        merge_policy = entity.merge_policy
        if alias and alias.merge_policy == "separate_entity":
            merge_policy = "separate_entity"
        return CompanyMatch(
            raw_name=raw,
            normalized_name=normalize_company_key(raw),
            company_id=entity.company_id,
            canonical_name=entity.canonical_name,
            matched_alias=alias.value if alias else None,
            match_type=match_type,  # type: ignore[arg-type]
            status=entity.status,
            merge_policy=merge_policy,
            alias_type=alias.alias_type if alias else None,
            department_annotation=department,
            warnings=warnings,
        )

    def resolve(self, raw_name: str, *, register_pending: bool = True) -> CompanyMatch:
        self._load()
        raw = (raw_name or "").strip()
        key = normalize_company_key(raw)
        if not key:
            return CompanyMatch(
                raw_name=raw_name or "", normalized_name="", company_id="unresolved-empty",
                canonical_name="未知公司", match_type="unresolved", status="pending",
                merge_policy="same_company", warnings=["empty_company_name"],
            )

        found = self._lookup(key)
        if found:
            entity, alias = found
            exact = raw == alias.value or raw.casefold() == alias.value.casefold()
            department = None
            if alias.alias_type in {"annotation", "brand"}:
                department = next((annotation for _, annotation, is_department
                                   in self._annotation_candidates(raw) if is_department), None)
            return self._match(raw, entity, alias,
                               match_type="exact" if exact else "normalized",
                               department=department)

        for base, annotation, department in self._annotation_candidates(raw):
            base_key = normalize_company_key(base)
            found = self._lookup(base_key)
            if not found:
                continue
            entity, alias = found
            # Do not merge a distinct recruiting entity through an annotation.
            if entity.status == "archived":
                continue
            return self._match(raw, entity, alias, match_type="annotation",
                               department=annotation if department else None)

        if not register_pending:
            digest = pending_company_id(key)
            return CompanyMatch(
                raw_name=raw, normalized_name=key, company_id=digest,
                canonical_name=clean_company_name(raw) or raw, match_type="pending",
                status="pending", merge_policy="same_company",
                warnings=["company_alias_pending"],
            )

        canonical = clean_company_name(raw) or raw
        company_id = pending_company_id(key)
        existing = self._entities.get(company_id)
        if existing:
            alias = next((item for item in existing.aliases
                          if item.normalized == key), None)
            return self._match(raw, existing, alias, match_type="pending")
        entity = CompanyEntity(
            company_id=company_id, canonical_name=canonical, status="pending",
            merge_policy="same_company",
            aliases=[CompanyAlias(
                value=raw, normalized=key, alias_type="observed", status="pending",
                merge_policy="same_company", source="observed",
                note="自动发现的原始公司名，等待人工确认。",
            )],
        )
        self._put(entity)
        return self._match(raw, entity, entity.aliases[0], match_type="pending")

    @staticmethod
    def _annotation_candidates(raw: str) -> list[tuple[str, str, bool]]:
        candidates: list[tuple[str, str, bool]] = []
        parenthetical = _PARENTHETICAL.match(raw)
        if parenthetical:
            base = parenthetical.group("base").strip()
            annotation = parenthetical.group("annotation").strip()
            if base and annotation:
                candidates.append((base, annotation, True))
        split = _SPLIT_ANNOTATION.match(raw)
        if split:
            base = split.group("base").strip()
            annotation = split.group("annotation").strip()
            if base and annotation:
                candidates.append((base, annotation, _is_department(annotation)))
        trailing = _TRAILING.match(raw)
        if trailing:
            base = trailing.group("base").strip()
            annotation = trailing.group("annotation").strip()
            if base and annotation and base != raw:
                candidates.append((base, annotation, _is_department(annotation)))
        numeral = _TRAILING_NUMERAL.match(raw)
        if numeral:
            base = numeral.group("base").strip()
            annotation = numeral.group("annotation").strip()
            if base and annotation and base != raw:
                candidates.append((base, annotation, False))
        return candidates

    # ------------------------------------------------------------------ maintenance
    def add_alias(self, company_id: str, value: str, *,
                  alias_type: CompanyAliasType = "abbreviation",
                  status: CompanyAliasStatus = "confirmed",
                  note: str | None = None, source: str = "manual") -> CompanyAlias:
        self._load()
        entity = self._entities.get(company_id)
        if not entity:
            raise LookupError("公司不存在")
        key = normalize_company_key(value)
        if not key:
            raise ValueError("别名不能为空")
        existing = next((alias for alias in entity.aliases if alias.normalized == key), None)
        if existing:
            existing.value = value.strip()
            existing.alias_type = alias_type
            existing.status = status
            existing.note = note
            existing.source = source
            existing.updated_at = _now()
            entity.updated_at = existing.updated_at
            self._put(entity)
            return existing.model_copy(deep=True)
        alias = CompanyAlias(
            value=value.strip(), normalized=key, alias_type=alias_type, status=status,
            merge_policy="same_company", source=source, note=note,
        )
        entity.aliases.append(alias)
        entity.updated_at = alias.updated_at
        self._put(entity)
        return alias.model_copy(deep=True)

    def review_alias(self, company_id: str, alias_value: str,
                     status: CompanyAliasStatus = "confirmed") -> CompanyAlias:
        self._load()
        entity = self._entities.get(company_id)
        if not entity:
            raise LookupError("公司不存在")
        key = normalize_company_key(alias_value)
        alias = next((item for item in entity.aliases if item.normalized == key), None)
        if not alias:
            raise LookupError("别名不存在")
        alias.status = status
        alias.updated_at = _now()
        entity.updated_at = alias.updated_at
        self._put(entity)
        return alias.model_copy(deep=True)

    def merge_entities(self, source_id: str, target_id: str) -> CompanyEntity:
        """Manually fold a pending/duplicate entity into a canonical one.

        The source is archived rather than deleted so old profile snapshots and audit
        records keep a resolvable company id. Its aliases become aliases of the target.
        """
        self._load()
        source = self._entities.get(source_id)
        target = self._entities.get(target_id)
        if not source or not target:
            raise LookupError("公司不存在")
        if source_id == target_id:
            raise ValueError("不能合并到自身")
        known = {alias.normalized for alias in target.aliases}
        for alias in source.aliases:
            if alias.normalized not in known:
                alias.merge_policy = "same_company"
                alias.status = "confirmed" if alias.status != "rejected" else "rejected"
                target.aliases.append(alias)
                known.add(alias.normalized)
        target.updated_at = _now()
        source.status = "archived"
        source.updated_at = target.updated_at
        self._put(target)
        self._put(source)
        return target.model_copy(deep=True)

    def create_entity(self, canonical_name: str, company_id: str | None = None,
                      *, status: CompanyAliasStatus = "confirmed",
                      merge_policy: str = "same_company",
                      parent_company_id: str | None = None) -> CompanyEntity:
        self._load()
        name = clean_company_name(canonical_name)
        if not name:
            raise ValueError("公司名不能为空")
        identifier = company_id or company_id_for_name(name)
        if identifier in self._entities:
            raise ValueError("公司 ID 已存在")
        entity = CompanyEntity(
            company_id=identifier, canonical_name=name,
            status="confirmed" if status == "confirmed" else "pending",
            merge_policy=merge_policy,  # type: ignore[arg-type]
            parent_company_id=parent_company_id,
            aliases=[CompanyAlias(
                value=name, normalized=normalize_company_key(name), alias_type="full_name",
                status="confirmed", source="manual",
            )],
        )
        return self._put(entity)
