import Foundation

// Port of `app/service/schedule_nlp/parser.py`.
//
// Every offset in this file is a Unicode scalar offset, matching the Python
// `re` offsets that the reference parser reports.

// MARK: - Patterns

private let vagueDatePattern = Regex(#"改天|哪天|某一天|有空(?:的时候|时)?|找个时间|到时候|择日"#)
private let recurrencePattern = Regex(#"每(?:天|周|星期|礼拜|月|年|隔|个工作日)|每逢|定期"#)
private let longRangePattern = Regex(#"(?:这|本)(?:个)?(?:周|星期|礼拜|月)\s*每(?:天|日)(?:都)?"#)
private let nonCreatePattern = Regex(
    #"^\s*(?:请\s*)?(?:帮我\s*)?(?:删除|修改|取消|查(?:询|看)|改期|推迟|改到|提醒我.{0,8}已有)"#
)
private let anotherPattern = Regex(#"[，,；;。]\s*(?:然后|之后|接着|另外|再安排)(?=\S)"#)
private let fillerPattern = Regex(
    #"^\s*(?:(?:请\s*)?帮我\s*(?:安排|添加|记一下)\s*|我(?:们)?\s+(?=\S))(?:需要|准备|要|打算|想)?\s*"#
)
private let fillerActionPattern = Regex(#"^\s*我(?:们)?\s*(?:需要|打算|准备|要|想)\s+(?=\S)"#)
private let scopeFillerPattern = Regex(#"^\s*(?:需要|准备|打算|将要|要|想|请)\s+(?=\S)"#)
private let trimTitlePattern = Regex(#"^[\s，,。；;：:、!?！？]+|[\s，,。；;：:、!?！？]+$"#)
private let timePrefixPattern = Regex(#"(?:从|于|在)\s*$"#)
private let gapPattern = Regex(#"\s{2,}"#)

/// Characters Python's `str.strip(" \t\r\n，,。；;：:、")` removes from a title chunk.
private let titleTrimScalars: Set<Unicode.Scalar> = [
    " ", "\t", "\r", "\n", "，", ",", "。", "；", ";", "：", ":", "、",
]
/// A time introducer directly after one of these is part of a word, not a prefix.
private let prefixBlockers: Set<String> = ["现", "正", "所", "还"]

// MARK: - Helpers

private func string(from scalars: [Unicode.Scalar]) -> String {
    String(String.UnicodeScalarView(scalars))
}

/// Replaces a span with spaces so that offsets stay aligned with the original text.
private func mask(_ characters: inout [Unicode.Scalar], _ span: Span) {
    let start = max(0, min(span.start, characters.count))
    let end = max(start, min(span.end, characters.count))
    guard start < end else { return }
    for index in start..<end {
        characters[index] = " "
    }
}

private func isASCIIAlphanumeric(_ scalar: Unicode.Scalar) -> Bool {
    guard scalar.isASCII else { return false }
    let value = scalar.value
    return (48...57).contains(value) || (65...90).contains(value) || (97...122).contains(value)
}

// MARK: - Title masking

/// Removes the spans already claimed by time and location, then returns the
/// remaining text as the title plus one candidate per surviving fragment.
private func maskedTitle(
    normalized: Normalized,
    masks: [Span],
    times: [Span]
) -> (String, [ParseCandidate]) {
    let raw = normalized.raw
    var characters = Array(raw.unicodeScalars)
    var selected = masks.map { normalized.originalSpan($0) }
    for time in times {
        let span = normalized.originalSpan(time)
        let head = scalarSubstring(raw, 0, span.start)
        guard let prefix = timePrefixPattern.firstMatch(in: head) else { continue }
        let before = prefix.start == 0 ? "" : scalarSubstring(raw, prefix.start - 1, prefix.start)
        if prefix.start == 0 || !prefixBlockers.contains(before) {
            selected.append(Span(start: prefix.start, end: span.start))
        }
    }
    for span in selected {
        mask(&characters, span)
    }
    for pattern in [fillerPattern, fillerActionPattern, scopeFillerPattern] {
        guard let match = pattern.firstMatch(in: string(from: characters)), match.start == 0 else { continue }
        mask(&characters, Span(start: match.start, end: match.end))
    }
    for match in trimTitlePattern.matches(in: string(from: characters)) {
        mask(&characters, Span(start: match.start, end: match.end))
    }
    let visible = string(from: characters)
    // Splitting only where a span was removed keeps normal word spaces and punctuation in the title.
    var chunks: [(Int, Int)] = []
    var offset = 0
    for match in gapPattern.matches(in: visible) {
        chunks.append((offset, match.start))
        offset = match.end
    }
    chunks.append((offset, characters.count))
    var title = ""
    var entities: [ParseCandidate] = []
    for (chunkStart, chunkEnd) in chunks {
        var left = chunkStart
        var right = chunkEnd
        while left < right && titleTrimScalars.contains(characters[left]) { left += 1 }
        while right > left && titleTrimScalars.contains(characters[right - 1]) { right -= 1 }
        if left >= right { continue }
        let value = string(from: Array(characters[left..<right]))
        let length = value.unicodeScalars.count
        if let last = title.unicodeScalars.last, let head = value.unicodeScalars.first,
           isASCIIAlphanumeric(last), isASCIIAlphanumeric(head) {
            title += " "
        }
        title += value
        entities.append(ParseCandidate(
            entityType: "title",
            rawText: scalarSubstring(raw, left, left + length),
            startOffset: left,
            endOffset: left + length,
            normalizedValue: value,
            sources: ["remaining_text"],
            evidence: ["original_fragment"]
        ))
    }
    return (title, entities)
}

// MARK: - Parser

public enum ScheduleParser {
    /// Resolves one human-entered schedule without accessing any external service.
    public static func parse(
        text: String,
        referenceTime: Date,
        timezone: String = "Asia/Shanghai",
        customLocations: [String] = [],
        config: ParserConfig? = nil,
        extractor: EntityExtracting? = nil
    ) -> ParseResult {
        let normalized = normalize(text)
        var entities: [ParseCandidate] = []
        var candidates: [ParseCandidate] = []
        let settings = config ?? ParserConfig()
        do {
            guard let zone = TimeZone(identifier: timezone) else {
                throw ParseFailure(.rejected, "invalid_timezone", "时区无效。")
            }
            if normalized.text.trimmingCharacters(in: .whitespacesAndNewlines).isEmpty {
                throw ParseFailure(.incomplete, "missing_text", "请提供日程原文。")
            }
            if nonCreatePattern.search(normalized.text) {
                throw ParseFailure(.unsupported, "non_create_command", "这里只能录入新日程。")
            }
            if recurrencePattern.search(normalized.text) && !longRangePattern.search(normalized.text) {
                throw ParseFailure(.unsupported, "recurring_event", "暂不支持通过自然语言录入重复日程。")
            }
            if anotherPattern.search(normalized.text) {
                throw ParseFailure(.unsupported, "multiple_events", "一次只能录入一条日程，请分开输入。")
            }
            if vagueDatePattern.search(normalized.text) {
                throw ParseFailure(.rejected, "vague_date", "日期不明确，请给出具体日期或相对时间。")
            }

            let hintSource = extractor ?? JioEntityExtractor()
            let hints = hintSource.extract(text: normalized.text, referenceTime: referenceTime)
            let instant = try resolveTime(
                text: normalized.text, reference: referenceTime, zone: zone, config: settings
            )
            let interval = "\(ISO8601.format(instant.start, timeZone: zone))/\(ISO8601.format(instant.end, timeZone: zone))"
            var timeEntities: [ParseCandidate] = []
            for span in instant.spans {
                let original = normalized.originalSpan(span)
                let sources = Set(
                    hints.filter { $0.entityType == "time" && $0.span.overlaps(span) }.map(\.source)
                )
                timeEntities.append(ParseCandidate(
                    entityType: "time",
                    rawText: scalarSubstring(text, original.start, original.end),
                    startOffset: original.start,
                    endOffset: original.end,
                    normalizedValue: interval,
                    sources: ["time_syntax"] + sources.sorted(),
                    evidence: ["validated_half_open_interval"]
                ))
            }
            entities = timeEntities

            var seenCustom = Set<String>()
            let custom = customLocations
                .map { $0.trimmingCharacters(in: .whitespacesAndNewlines) }
                .filter { !$0.isEmpty }
                .filter { seenCustom.insert($0).inserted }
            let location = try extractPlace(
                normalized: normalized,
                timeSpans: instant.spans,
                custom: custom,
                config: settings,
                hints: hints
            )
            candidates = location.candidates
            var masks = instant.spans + instant.cleanup
            if let chosen = location.chosen {
                if let span = location.span {
                    masks.append(span)
                }
                entities.append(chosen)
            }
            if let prefix = location.prefix {
                masks.append(prefix)
            }
            let (title, titleEntities) = maskedTitle(
                normalized: normalized, masks: masks, times: instant.spans
            )
            let hasLetter = title.unicodeScalars.contains { CharacterSet.letters.contains($0) }
            let trimmed = title.trimmingCharacters(in: .whitespacesAndNewlines)
            let allDigits = !trimmed.isEmpty && trimmed.allSatisfy { $0.isNumber }
            if !hasLetter && !allDigits {
                throw ParseFailure(.incomplete, "missing_title", "请补充事项标题。")
            }
            if title.isEmpty || title.unicodeScalars.count > 200 {
                throw ParseFailure(.incomplete, "missing_title", "请补充 1 至 200 字的事项标题。")
            }
            let data = ParsedSchedule(
                title: title,
                location: location.chosen?.normalizedValue,
                startTime: instant.start,
                endTime: instant.end,
                allDay: instant.allDay,
                endInferred: instant.inferred
            )
            return ParseResult(
                status: .success,
                originalText: text,
                data: data,
                entities: entities + titleEntities,
                candidates: candidates,
                warnings: instant.warnings,
                corrections: normalized.corrections
            )
        } catch let failure as ParseFailure {
            return ParseResult(
                status: failure.status,
                originalText: text,
                entities: entities,
                candidates: failure.candidates.isEmpty ? candidates : failure.candidates,
                errors: [failure.issue],
                corrections: normalized.corrections
            )
        } catch {
            return ParseResult(
                status: .rejected,
                originalText: text,
                entities: entities,
                candidates: candidates,
                errors: [ParseIssue(code: "invalid_time", message: "无法验证日期或时刻，请核对后重试。")],
                corrections: normalized.corrections
            )
        }
    }
}
