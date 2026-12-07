"""Owner-scoped native calendar and full workspace projections."""

from app.mapper.postgres_workspace_reader import read_workspace, workspace_dsn
from app.service.interview_experience_service import InterviewExperienceService
from app.service.personal_idea_service import PersonalIdeaService
from app.service.personal_schedule_service import PersonalScheduleService
from app.service.personal_todo_service import PersonalTodoService


def mobile_workspace(
    schedule: PersonalScheduleService,
    todos: PersonalTodoService,
    ideas: PersonalIdeaService,
    experiences: InterviewExperienceService | None = None,
    *,
    variant: str | None = None,
    known_revision: str | None = None,
) -> tuple[dict | None, str | None]:
    """Return the fields common to native calendar refresh and full synchronization."""
    dsn = workspace_dsn(schedule, todos, ideas, experiences)
    revision = None
    if dsn is not None:
        rows, revision = read_workspace(
            dsn, schedule.owner_id, include_experiences=experiences is not None,
            variant=variant, known_revision=known_revision,
        )
        if rows is None:
            return None, revision
        events, tasks = rows["events"], rows["todos"]
        pending, shelved = ideas.split_by_status(rows["ideas"])
        notes = (experiences.format_snapshot(rows["experiences"], rows["questions"])
                 if experiences is not None else None)
    else:
        events, tasks = schedule.list_events(), todos.list_todos()
        pending, shelved = ideas.list_by_status()
        notes = experiences.snapshot_experiences() if experiences is not None else None

    arranged = ideas.arranged_event_ids(schedule, pending, known_event_ids={event.id for event in events})
    fields = {
        "events": [event.model_dump(mode="json", exclude={"raw_invitation"}) for event in events],
        "todos": [todo.model_dump(mode="json") for todo in tasks],
        "ideas": [{**item.model_dump(mode="json"), "arranged_event_id": arranged.get(item.id)}
                  for item in pending + shelved],
    }
    if notes is not None:
        fields["experiences"] = notes
    return fields, revision
