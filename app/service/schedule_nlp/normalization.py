"""Normalize symbols and retain a reversible map to original characters."""
import re
import unicodedata
from dataclasses import dataclass

from .models import Correction, Span

_PERIOD = "上午|下午|早上|早晨|凌晨|中午|傍晚|晚上|夜里"
_TIME_TYPO = re.compile(rf"(?:{_PERIOD}|[点时分半刻]\s*[到至~–—-])\s*(吧)(?=[点时])")
_ROOM_TYPO = re.compile(r"(?:楼|层)的?\s*[A-Za-z][A-Za-z0-9-]*\s*(会是)(?=\s*开会)")


@dataclass(frozen=True)
class Normalized:
    raw: str
    text: str
    offsets: tuple[int, ...]
    corrections: tuple[Correction, ...]

    def original_span(self, span: Span) -> Span:
        return Span(self.offsets[span.start], self.offsets[span.end - 1] + 1)

    def original_value(self, span: Span) -> str:
        raw = self.original_span(span)
        return self.raw[raw.start:raw.end]

    def corrected_value(self, span: Span) -> str:
        raw = self.original_span(span)
        result = self.raw[raw.start:raw.end]
        for edit in reversed(self.corrections):
            if raw.start <= edit.start_offset and edit.end_offset <= raw.end:
                left, right = edit.start_offset - raw.start, edit.end_offset - raw.start
                result = result[:left] + edit.replacement + result[right:]
        return result


def normalize(raw: str) -> Normalized:
    parts: list[str] = []
    offsets: list[int] = []
    for index, char in enumerate(raw):
        # Full-width input shares the usual numeric grammar. Preserve other title characters.
        item = unicodedata.normalize("NFKC", char) if "\uff01" <= char <= "\uff5e" or char == "\u3000" else char
        parts.append(item)
        offsets.extend([index] * len(item))
    text = "".join(parts)
    edits = []
    for regex, replacement, reason in (
        (_TIME_TYPO, "八", "time_homophone"), (_ROOM_TYPO, "会议室", "room_homophone"),
    ):
        for match in regex.finditer(text):
            start, end = match.span(1)
            left, right = offsets[start], offsets[end - 1] + 1
            edits.append((start, end, Correction(left, right, raw[left:right], replacement, reason)))
    for start, end, edit in sorted(edits, reverse=True):
        text = text[:start] + edit.replacement + text[end:]
        offsets[start:end] = [edit.start_offset] * (len(edit.replacement) - 1) + [edit.end_offset - 1]
    return Normalized(raw, text, tuple(offsets), tuple(item[2] for item in sorted(edits)))
