"""In-memory company profile store for tests and dry runs."""

from __future__ import annotations

from threading import RLock

from app.mapper.base_company_profile_mapper import BaseCompanyProfileMapper
from app.model.company_profile import CompanyEntity, ProfileSnapshot


class MemoryCompanyProfileMapper(BaseCompanyProfileMapper):
    def __init__(self) -> None:
        self._entities: dict[str, CompanyEntity] = {}
        self._profiles: dict[str, ProfileSnapshot] = {}
        self._lock = RLock()

    def ensure_schema(self) -> None:
        return None

    def save_entity(self, entity: CompanyEntity) -> CompanyEntity:
        with self._lock:
            self._entities[entity.company_id] = entity.model_copy(deep=True)
            return entity.model_copy(deep=True)

    def get_entity(self, company_id: str) -> CompanyEntity | None:
        with self._lock:
            item = self._entities.get(company_id)
            return item.model_copy(deep=True) if item else None

    def list_entities(self) -> list[CompanyEntity]:
        with self._lock:
            items = [item.model_copy(deep=True) for item in self._entities.values()]
        return sorted(items, key=lambda item: (item.canonical_name.casefold(), item.company_id))

    def delete_entity(self, company_id: str) -> bool:
        with self._lock:
            return self._entities.pop(company_id, None) is not None

    def save_profile(self, snapshot: ProfileSnapshot) -> ProfileSnapshot:
        with self._lock:
            self._profiles[snapshot.profile_key] = snapshot.model_copy(deep=True)
            return snapshot.model_copy(deep=True)

    def get_profile(self, profile_key: str) -> ProfileSnapshot | None:
        with self._lock:
            item = self._profiles.get(profile_key)
            return item.model_copy(deep=True) if item else None

    def list_profiles(self, company_id: str | None = None) -> list[ProfileSnapshot]:
        with self._lock:
            items = [item.model_copy(deep=True) for item in self._profiles.values()
                     if company_id is None or item.company_id == company_id]
        return sorted(items, key=lambda item: (item.company_id, item.profile_scope,
                                               item.role_family, item.round_family))

    def delete_profiles(self, company_ids: list[str] | None = None) -> int:
        with self._lock:
            keys = [key for key, item in self._profiles.items()
                    if company_ids is None or item.company_id in set(company_ids)]
            for key in keys:
                del self._profiles[key]
            return len(keys)
