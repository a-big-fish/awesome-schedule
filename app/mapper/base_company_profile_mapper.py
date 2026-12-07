"""Persistence boundary for company aliases and generated company profiles (B2)."""

from __future__ import annotations

from abc import ABC, abstractmethod

from app.model.company_profile import CompanyEntity, ProfileSnapshot


class BaseCompanyProfileMapper(ABC):
    """Stores the human-maintainable alias registry and profile snapshots.

    Profile snapshots are derived cache rows, not source data. They can always be
    deleted and rebuilt from public experiences plus the B1 analysis contract.
    """

    @abstractmethod
    def ensure_schema(self) -> None: ...

    @abstractmethod
    def save_entity(self, entity: CompanyEntity) -> CompanyEntity: ...

    @abstractmethod
    def get_entity(self, company_id: str) -> CompanyEntity | None: ...

    @abstractmethod
    def list_entities(self) -> list[CompanyEntity]: ...

    @abstractmethod
    def delete_entity(self, company_id: str) -> bool: ...

    @abstractmethod
    def save_profile(self, snapshot: ProfileSnapshot) -> ProfileSnapshot: ...

    @abstractmethod
    def get_profile(self, profile_key: str) -> ProfileSnapshot | None: ...

    @abstractmethod
    def list_profiles(self, company_id: str | None = None) -> list[ProfileSnapshot]: ...

    @abstractmethod
    def delete_profiles(self, company_ids: list[str] | None = None) -> int: ...
