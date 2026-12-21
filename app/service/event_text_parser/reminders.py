"""Resolve the default and explicitly requested reminders for new drafts."""
import re

from app.model.personal_event import REMINDER_OFFSETS_MINUTES

NO_REMINDER = re.compile(r"(?:不(?:要|用|需要|必|设置|设)?|无需|关闭|取消)提醒")
START_REMINDER = re.compile(r"(?:开始时|开始的时候|开始即|到点|准时)提醒")
ADVANCE_REMINDER = re.compile(r"提前\s*(半\s*小时|(\d+)\s*(分钟|分|小时|钟头|天))\s*提醒")


def reminder_request(text: str) -> tuple[str, list[int]]:
    """Remove reminder clauses from the time parser input and preserve their choices."""
    no_reminder = NO_REMINDER.search(text) is not None
    offsets = [0] if START_REMINDER.search(text) else []
    for match in ADVANCE_REMINDER.finditer(text):
        if match.group(1).replace(" ", "") == "半小时":
            minutes = 30
        else:
            unit = match.group(3)
            minutes = int(match.group(2)) * (1440 if unit == "天" else 60 if unit in {"小时", "钟头"} else 1)
        offsets.append(min(REMINDER_OFFSETS_MINUTES, key=lambda value: (abs(value - minutes), value)))
    cleaned = ADVANCE_REMINDER.sub("", START_REMINDER.sub("", NO_REMINDER.sub("", text)))
    return (cleaned.strip(" ，,。；;") if cleaned != text else text,
            [] if no_reminder else sorted(set(offsets or [0])))
