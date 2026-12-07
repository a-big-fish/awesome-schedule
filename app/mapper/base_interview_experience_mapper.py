"""Persistence boundary for a user's interview experiences and questions."""

from abc import ABC, abstractmethod
from datetime import date, datetime

from app.model.interview_experience import InterviewExperience, InterviewQuestion


class BaseInterviewExperienceMapper(ABC):
    @abstractmethod
    def save_experience(self, experience: InterviewExperience) -> InterviewExperience: ...

    @abstractmethod
    def insert_experience_once(self, experience: InterviewExperience) -> InterviewExperience: ...

    @abstractmethod
    def find_experience(self, experience_id: str, owner_id: str) -> InterviewExperience | None: ...

    @abstractmethod
    def list_experiences(self, owner_id: str) -> list[InterviewExperience]: ...

    def list_owned_summaries(self, owner_id: str, *, query: str = "", visibility: str = "all",
                             order: str = "newest", offset: int = 0,
                             limit: int = 20) -> tuple[list[dict], int]:
        """One filtered page of the owner's summaries plus the filtered total."""
        counts = self.count_questions_by_experience(owner_id)
        needle = query.strip().casefold()
        rows = []
        for item in self.list_experiences(owner_id):
            if visibility == "public" and not item.is_public:
                continue
            if visibility == "private" and item.is_public:
                continue
            if needle and needle not in " ".join(
                    filter(None, [item.title, item.company, item.position])).casefold():
                continue
            rows.append({"experience": item.model_copy(update={"raw_text_draft": "", "note_text": "", "feeling": None}),
                         "question_count": counts.get(item.id, 0)})
        rows.sort(key=lambda row: (row["experience"].updated_at, row["experience"].id),
                  reverse=order != "oldest")
        start = max(0, offset)
        return rows[start:start + max(1, limit)], len(rows)

    def list_event_experiences(self, owner_id: str, event_id: str) -> list[InterviewExperience]:
        return [item for item in self.list_experiences(owner_id) if item.linked_event_id == event_id]

    @abstractmethod
    def experience_counts_by_day(self) -> dict[date, tuple[int, int]]: ...

    @abstractmethod
    def list_public_experiences(self) -> list[InterviewExperience]: ...

    @abstractmethod
    def list_public_batch(self, company: str, order: str, offset: int,
                          limit: int, q: str = "", *, title: str = "", technology: str = "",
                          use_created_date: bool = False) -> tuple[list[dict], int]: ...

    @abstractmethod
    def find_public_experience(self, experience_id: str) -> InterviewExperience | None: ...

    @abstractmethod
    def list_public_questions(self, experience_id: str) -> list[InterviewQuestion]: ...

    def list_public_questions_bulk(
            self, experience_ids: list[str]) -> dict[str, list[InterviewQuestion]]:
        """Load public questions for several experiences in one boundary call.

        The default keeps memory/legacy implementations compatible; PostgreSQL
        overrides it with a single query so company aggregation does not issue one
        query per experience.
        """
        return {experience_id: self.list_public_questions(experience_id)
                for experience_id in experience_ids}

    @abstractmethod
    def count_public_questions(self) -> dict[str, int]: ...

    @abstractmethod
    def count_questions_by_experience(self, owner_id: str) -> dict[str, int]: ...

    @abstractmethod
    def delete_experience(self, experience_id: str, owner_id: str) -> bool: ...

    @abstractmethod
    def save_question(self, question: InterviewQuestion, owner_id: str) -> InterviewQuestion: ...

    @abstractmethod
    def find_question(self, question_id: str, owner_id: str) -> InterviewQuestion | None: ...

    @abstractmethod
    def list_questions(self, experience_id: str, owner_id: str) -> list[InterviewQuestion]: ...

    @abstractmethod
    def list_owned_questions(self, owner_id: str) -> list[InterviewQuestion]:
        """Load snapshot questions in one owner-scoped query."""
        ...

    @abstractmethod
    def delete_questions(self, question_ids: list[str], owner_id: str) -> None: ...

    @abstractmethod
    def replace_draft(self, experience_id: str, owner_id: str, expected_updated_at: datetime,
                      questions: list[InterviewQuestion], updated_at: datetime,
                      category_minutes: dict[str, int] | None = None,
                      total_minutes: int | None = None,
                      feeling: str | None = None,
                      raw_text_draft: str | None = None) -> InterviewExperience: ...
