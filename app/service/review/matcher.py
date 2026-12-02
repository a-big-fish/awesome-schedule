"""Match the user's own and public interview notes by company + position."""

import re
from dataclasses import dataclass
from typing import Literal

from app.model.interview_experience import InterviewExperience
from app.service.interview_experience_service import InterviewExperienceService

MatchSource = Literal["own", "plaza"]


def _normalize(value: str | None) -> str:
    return re.sub(r"[\s\u3000·•,，。.、/\\|（）()\-_]+", "", (value or "").casefold())


def _hits(haystack: str | None, needle: str) -> bool:
    haystack, needle = _normalize(haystack), _normalize(needle)
    return bool(haystack and needle and (needle in haystack or haystack in needle))


@dataclass(frozen=True)
class MatchedExperience:
    id: str
    company: str
    position: str
    round: str
    questions: tuple[str, ...]
    source: MatchSource


class ExperienceMatcher:
    def __init__(self, service: InterviewExperienceService) -> None:
        self.service = service

    def _keep(self, item: InterviewExperience, company: str, role: str) -> bool:
        if company and not _hits(item.company, company):
            return False
        if role and not _hits(item.position, role):
            return False
        return bool(company or role)

    def match(self, *, company: str = "", role: str = "", own_limit: int = 5,
              plaza_limit: int = 3) -> list[MatchedExperience]:
        matches: list[MatchedExperience] = []
        own_seen: set[str] = set()
        for item in sorted(self.service.list_experiences(), key=lambda row: row.updated_at, reverse=True):
            if not self._keep(item, company, role):
                continue
            questions = tuple(
                question.question_text.strip()
                for row in self.service.numbered_questions(item.id)
                if (question := row.get("question")) is not None and question.question_text.strip()
            )
            if not questions:
                continue
            matches.append(MatchedExperience(item.id, item.company or "", item.position or "",
                                             item.interview_round or "", questions, "own"))
            own_seen.add(item.id)
            if sum(1 for row in matches if row.source == "own") >= own_limit:
                break

        if plaza_limit:
            rows, _ = self.service.list_plaza(company=company, page=1, page_size=max(20, plaza_limit * 4))
            for row in rows:
                item = row["experience"]
                if item.id in own_seen or not self._keep(item, company, role):
                    continue
                questions = tuple(question.question_text for question in
                                   self.service.mapper.list_public_questions(item.id))
                if not questions:
                    continue
                matches.append(MatchedExperience(item.id, item.company or "", item.position or "",
                                                 item.interview_round or "", questions, "plaza"))
                if sum(1 for row in matches if row.source == "plaza") >= plaza_limit:
                    break
        return matches
