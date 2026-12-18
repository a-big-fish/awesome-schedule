import Foundation

// Deterministic port of `app/service/schedule_nlp/temporal.py`.
//
// Every offset in this file is a Unicode scalar offset, matching the Python
// `re` offsets that the reference parser reports. Date arithmetic uses a
// Gregorian calendar pinned to UTC so that it never depends on the device
// time zone; wall-clock instants are built in the caller's zone.

// MARK: - Patterns

private let numberPattern = "[0-9零〇一二两三四五六七八九十]+"
private let periodPattern = "上午|下午|早上|早晨|凌晨|中午|傍晚|晚上|夜里"
private let rangePattern = "到|至|[-~～–—]"

private let rangeOnlyPattern = Regex(#"\s*(?:\#(rangePattern))\s*"#)
private let inlineRangePattern = Regex(#"\s*(?:开会|开个会|上课|培训|面试|笔试|值班|学习)\s*(到|至)\s*"#)
private let datePattern = Regex(
    #"(?<![\d第])(?:\d{4}\s*[-/]\s*\d{1,2}\s*[-/]\s*\d{1,2}(?!\d)"#
    + #"|\d{1,2}\s*/\s*\d{1,2}(?![\d/:])"#
    + #"|(?:\#(numberPattern)\s*年\s*)?\#(numberPattern)\s*月\s*\#(numberPattern)\s*[日号]"#
    + #"|大后天|后天|明天|明日|今天|今日|昨天|昨日|前天|今晚|明晚"#
    + #"|(?:下下|上上|本|这|下|上)?(?:周|星期|礼拜)[一二三四五六日天]"#
    + #"|(?<![一二两三四五六七八九十])\#(numberPattern)\s*[日号](?!\s*[楼门线院站座厅馆房桌车]))"#
)
// Groups: 1 = period, 2 = hour, 3 = minute, 4 = second, 5 = spoken,
// 6 = minute_word, 7 = abbreviated.
private let clockPattern = Regex(
    #"(?:(\#(periodPattern))\s*|(?<![\d一二两三四五六七八九十]))"#
    + #"(?:(\d{1,3})\s*:\s*(\d{1,2})(?:\s*:\s*(\d{2}))?(?!\d)"#
    + #"|(\#(numberPattern))\s*[点时](?![钟间])(半|一刻|三刻|(?:\#(numberPattern))\s*分)?(?:钟)?"#
    + #"|(\#(numberPattern))(?=\s*(?:\#(rangePattern))\s*(?:(?:\#(periodPattern))\s*)?(?:\#(numberPattern))\s*[点时]))"#
)
// Groups: 1 = amount, 2 = unit.
private let durationPattern = Regex(#"(?:持续|历时|时长[为:]?|为期)\s*(\#(numberPattern))\s*(?:个)?(小时|分钟|天)"#)
// Groups: 1 = amount, 2 = unit.
private let offsetPattern = Regex(#"(\#(numberPattern))\s*(?:个)?(小时|钟头|分钟|天)\s*(?:之)?后"#)
private let dayModePattern = Regex(#"全天|整天|全日"#)
private let nextDayPattern = Regex(#"次日|第二天|隔天"#)
private let soonPattern = Regex(#"等(?:一)?会(?:儿)?|过(?:一)?会(?:儿)?|待会(?:儿)?|稍等(?:一)?会(?:儿)?"#)
private let longRangePattern = Regex(#"(?:这|本)(?:个)?(?:周|星期|礼拜|月)\s*每(?:天|日)(?:都)?"#)
private let taskRangePattern = Regex(
    #"明(?:天\s*[、,，和]?\s*)?后天|这[两二2]天|(?:这|本)(?:个)?(?:周|星期|礼拜)(?![一二三四五六日天末])"#
)
private let fuzzyPeriodPattern = Regex(#"(?:\#(periodPattern))|傍晚|饭后|下班后|午休后|早些时候"#)
// Groups: 1 = prefix, 2 = weekday.
private let weekPattern = Regex(#"(下下|上上|本|这|下|上)?(?:周|星期|礼拜)([一二三四五六日天])"#)
private let fullDatePattern = Regex(#"\d{4}[-/]\d{1,2}[-/]\d{1,2}"#)
private let shortDatePattern = Regex(#"\d{1,2}/\d{1,2}"#)
// Groups: 1 = year, 2 = month, 3 = day.
private let monthDayPattern = Regex(#"(?:(\#(numberPattern))年)?(\#(numberPattern))月(\#(numberPattern))[日号]"#)
private let dayOnlyPattern = Regex(#"\#(numberPattern)\s*[日号]"#)
private let rangeConnectorPattern = Regex(#"\s*(?:\#(rangePattern))"#)
private let startPattern = Regex(#"\s*开始"#)
private let sentenceBreakPattern = Regex(#"[。！？；;]"#)
private let jioRelativePattern = Regex(
    #"大后天|后天|明天|明日|今天|今日|昨天|昨日|前天|今晚|明晚"#
    + #"|(?:下下|上上|本|这|下|上)?(?:周|星期|礼拜)[一二三四五六日天]"#
)

private let adjustVerbs = ["调", "高", "低", "多", "少", "大", "小", "早", "晚", "快", "慢", "好", "加", "改"]
private let amPeriods: Set<String> = ["上午", "早上", "早晨", "凌晨"]
private let pmPeriods: Set<String> = ["下午", "中午", "傍晚", "晚上", "夜里"]
private let weekdayIndex: [String: Int] = [
    "一": 0, "二": 1, "三": 2, "四": 3, "五": 4, "六": 5, "日": 6, "天": 6,
]
private let chineseDigits: [Character: Int] = [
    "零": 0, "〇": 0, "一": 1, "二": 2, "两": 2, "三": 3,
    "四": 4, "五": 5, "六": 6, "七": 7, "八": 8, "九": 9,
]

// MARK: - LocalDate

/// A calendar day without a time zone, mirroring Python's `datetime.date`.
struct LocalDate: Hashable, Comparable {
    let year: Int
    let month: Int
    let day: Int

    init(year: Int, month: Int, day: Int) {
        self.year = year
        self.month = month
        self.day = day
    }

    /// Rejects components that do not name a real Gregorian day.
    init?(validatingYear year: Int, month: Int, day: Int) {
        guard (1...9999).contains(year), (1...12).contains(month), (1...31).contains(day) else { return nil }
        self.year = year
        self.month = month
        self.day = day
        guard let date = utcDate else { return nil }
        let parts = LocalDate.utcCalendar.dateComponents([.year, .month, .day], from: date)
        guard parts.year == year, parts.month == month, parts.day == day else { return nil }
    }

    init(_ date: Date, in zone: TimeZone) {
        let parts = ISO8601.dateComponents(date, in: zone)
        self.year = parts.year ?? 1970
        self.month = parts.month ?? 1
        self.day = parts.day ?? 1
    }

    static func < (lhs: LocalDate, rhs: LocalDate) -> Bool {
        if lhs.year != rhs.year { return lhs.year < rhs.year }
        if lhs.month != rhs.month { return lhs.month < rhs.month }
        return lhs.day < rhs.day
    }

    private static let utcCalendar: Calendar = {
        var calendar = Calendar(identifier: .gregorian)
        calendar.timeZone = TimeZone(identifier: "UTC") ?? TimeZone(secondsFromGMT: 0) ?? .current
        return calendar
    }()

    private var utcDate: Date? {
        var components = DateComponents()
        components.year = year
        components.month = month
        components.day = day
        components.hour = 0
        components.minute = 0
        components.second = 0
        return LocalDate.utcCalendar.date(from: components)
    }

    /// Monday = 0 ... Sunday = 6.
    var weekday: Int {
        guard let date = utcDate else { return 0 }
        return (LocalDate.utcCalendar.component(.weekday, from: date) + 5) % 7
    }

    func adding(days: Int) -> LocalDate {
        guard let date = utcDate,
              let shifted = LocalDate.utcCalendar.date(byAdding: .day, value: days, to: date) else { return self }
        let parts = LocalDate.utcCalendar.dateComponents([.year, .month, .day], from: shifted)
        guard let year = parts.year, let month = parts.month, let day = parts.day else { return self }
        return LocalDate(year: year, month: month, day: day)
    }

    func days(until other: LocalDate) -> Int {
        guard let start = utcDate, let end = other.utcDate else { return 0 }
        return LocalDate.utcCalendar.dateComponents([.day], from: start, to: end).day ?? 0
    }

    func firstOfMonth() -> LocalDate {
        LocalDate(year: year, month: month, day: 1)
    }

    func nextMonthStart() -> LocalDate {
        month == 12
            ? LocalDate(year: year + 1, month: 1, day: 1)
            : LocalDate(year: year, month: month + 1, day: 1)
    }

    func replacing(day newDay: Int) -> LocalDate? {
        LocalDate(validatingYear: year, month: month, day: newDay)
    }

    func replacing(year newYear: Int) -> LocalDate? {
        LocalDate(validatingYear: newYear, month: month, day: day)
    }
}

// MARK: - Result types

struct Clock: Equatable {
    let span: Span
    let period: String?
    let hour: Int
    let minute: Int
    let second: Int
    let numeric: Bool
}

struct TimeResult: Equatable {
    let start: Date
    let end: Date
    let allDay: Bool
    let inferred: Bool
    let spans: [Span]
    let cleanup: [Span]
    let warnings: [ParseIssue]
}

// MARK: - Entity hints

/// Deterministic stand-in for the rule-based JioNLP time extractor.
///
/// The reference implementation delegates to `jionlp.ner.extract_time`; this
/// port recognises the relative date expressions that the resolver itself
/// understands, so the hints stay reproducible without an external model.
struct JioEntityExtractor: EntityExtracting {
    func extract(text: String, referenceTime: Date) -> [EntityHint] {
        jioRelativePattern.matches(in: text).map { match in
            EntityHint(entityType: "time", span: match.span, source: "jionlp")
        }
    }
}

// MARK: - Numerals

/// Parses ASCII digits and Chinese numerals the way `_number` does.
///
/// Returns nil where the Python helper would raise (`int("")`, a mixed
/// numeral such as `1二`, or a character outside the digit table).
private func number(_ value: String) -> Int? {
    if let parsed = Int(value) { return parsed }
    if value.contains("十") {
        guard let index = value.firstIndex(of: "十") else { return nil }
        let left = String(value[value.startIndex..<index])
        let right = String(value[value.index(after: index)...])
        let leftDigit = left.count == 1 ? (chineseDigits[left.first!] ?? 1) : 1
        let rightDigit = right.count == 1 ? (chineseDigits[right.first!] ?? 0) : 0
        return 10 * leftDigit + rightDigit
    }
    var digits = ""
    for character in value {
        guard let digit = chineseDigits[character] else { return nil }
        digits.append(String(digit))
    }
    return Int(digits)
}

private func duration(_ amount: String, _ unit: String) -> TimeInterval? {
    guard let value = number(amount) else { return nil }
    switch unit {
    case "分钟":
        return TimeInterval(value) * 60
    case "天":
        return TimeInterval(value) * 86400
    default:
        return TimeInterval(value) * 3600
    }
}

// MARK: - Dates

private func invalidDate() -> ParseFailure {
    ParseFailure(.rejected, "invalid_date", "日期无效，请核对年月日。")
}

/// Deterministic replacement for `jionlp.parse_time(..., strict=True)`.
func parseJio(_ value: String, _ reference: Date, _ zone: TimeZone) -> LocalDate? {
    let anchor = LocalDate(reference, in: zone)
    switch value {
    case "今天", "今日", "今晚":
        return anchor
    case "明天", "明日", "明晚":
        return anchor.adding(days: 1)
    case "后天":
        return anchor.adding(days: 2)
    case "大后天":
        return anchor.adding(days: 3)
    case "昨天", "昨日":
        return anchor.adding(days: -1)
    case "前天":
        return anchor.adding(days: -2)
    default:
        break
    }
    guard let week = weekPattern.fullMatch(in: value),
          let weekdayText = week.group(2),
          let target = weekdayIndex[weekdayText] else { return nil }
    let prefix = week.group(1)
    let offset: Int
    if prefix == nil || prefix == "本" || prefix == "这" {
        offset = 0
    } else if prefix == "下" {
        offset = 7
    } else if prefix == "上" {
        offset = -7
    } else if prefix == "下下" {
        offset = 14
    } else if prefix == "上上" {
        offset = -14
    } else {
        return nil
    }
    let monday = anchor.adding(days: -anchor.weekday)
    return monday.adding(days: offset + target)
}

private func day(_ match: Match, _ reference: Date, _ zone: TimeZone, after: LocalDate? = nil) throws -> LocalDate {
    var value = String(match.value.filter { !$0.isWhitespace })
    if fullDatePattern.fullMatch(in: value) != nil {
        let parts = value.split(whereSeparator: { $0 == "-" || $0 == "/" })
        guard parts.count == 3,
              let year = Int(parts[0]),
              let month = Int(parts[1]),
              let dayValue = Int(parts[2]),
              let result = LocalDate(validatingYear: year, month: month, day: dayValue)
        else { throw invalidDate() }
        return result
    }
    if value.contains("月") || shortDatePattern.fullMatch(in: value) != nil {
        if value.contains("/") {
            value = value.replacingOccurrences(of: "/", with: "月") + "日"
        }
        guard let parsed = monthDayPattern.fullMatch(in: value),
              let monthText = parsed.group(2),
              let dayText = parsed.group(3)
        else { throw invalidDate() }
        if let yearText = parsed.group(1), !yearText.isEmpty {
            guard let year = number(yearText),
                  let month = number(monthText),
                  let dayValue = number(dayText),
                  let result = LocalDate(validatingYear: year, month: month, day: dayValue)
            else { throw invalidDate() }
            return result
        }
        let anchor = after ?? LocalDate(reference, in: zone)
        guard let month = number(monthText),
              let dayValue = number(dayText),
              let candidate = LocalDate(validatingYear: anchor.year, month: month, day: dayValue)
        else { throw invalidDate() }
        if candidate < anchor {
            guard let rolled = candidate.replacing(year: anchor.year + 1) else { throw invalidDate() }
            return rolled
        }
        return candidate
    }
    if dayOnlyPattern.fullMatch(in: value) != nil {
        guard let dayValue = number(String(value.dropLast())), (1...31).contains(dayValue) else {
            throw invalidDate()
        }
        let anchor = after ?? LocalDate(reference, in: zone)
        var month = anchor.firstOfMonth()
        for _ in 0..<12 {
            if let candidate = month.replacing(day: dayValue), candidate >= anchor {
                return candidate
            }
            month = month.nextMonthStart()
        }
        throw invalidDate()
    }
    if value == "今晚" { return LocalDate(reference, in: zone) }
    if value == "明晚" { return LocalDate(reference, in: zone).adding(days: 1) }
    if let week = weekPattern.fullMatch(in: value),
       let prefix = week.group(1), prefix == "下下" || prefix == "上上",
       let weekdayText = week.group(2), let target = weekdayIndex[weekdayText] {
        let days = prefix == "下下" ? 14 : -14
        let anchor = LocalDate(reference, in: zone)
        return anchor.adding(days: days + target - anchor.weekday)
    }
    guard let parsed = parseJio(value, reference, zone) else { throw invalidDate() }
    return parsed
}

// MARK: - Clocks

private func clock(_ match: Match) throws -> Clock {
    let numeric = match.group(2) != nil
    let hourText = match.group(2) ?? match.group(5) ?? match.group(7) ?? ""
    guard let hour = number(hourText) else {
        throw ParseFailure(.rejected, "invalid_clock", "时刻无效，请核对小时和分钟。")
    }
    let modifier = (match.group(6) ?? "").trimmingCharacters(in: .whitespacesAndNewlines)
    let minute: Int
    if modifier == "半" {
        minute = 30
    } else if modifier == "一刻" {
        minute = 15
    } else if modifier == "三刻" {
        minute = 45
    } else if !modifier.isEmpty {
        var trimmed = modifier
        if trimmed.hasSuffix("分") { trimmed = String(trimmed.dropLast()) }
        trimmed = trimmed.trimmingCharacters(in: .whitespacesAndNewlines)
        guard let parsed = number(trimmed) else {
            throw ParseFailure(.rejected, "invalid_clock", "时刻无效，请核对小时和分钟。")
        }
        minute = parsed
    } else {
        minute = Int(match.group(3) ?? "0") ?? 0
    }
    let second = Int(match.group(4) ?? "0") ?? 0
    let period = match.group(1)
    if hour > 24 || minute > 59 || second > 59
        || (hour == 24 && (minute != 0 || second != 0 || period != nil)) {
        throw ParseFailure(.rejected, "invalid_clock", "时刻无效，请核对小时和分钟。")
    }
    return Clock(span: match.span, period: period, hour: hour, minute: minute, second: second, numeric: numeric)
}

private func hour(_ clock: Clock, _ config: ParserConfig, inherited: String? = nil) throws -> Int {
    let value = clock.hour
    let period: String?
    if let explicit = clock.period, !explicit.isEmpty {
        period = explicit
    } else if clock.numeric {
        period = nil
    } else {
        period = inherited
    }
    if let explicit = clock.period, amPeriods.contains(explicit), value > 12 {
        throw ParseFailure(.rejected, "invalid_clock", "上午或凌晨与所填小时不符。")
    }
    if let period = period, pmPeriods.contains(period), value < 12 {
        return value + 12
    }
    if period == "凌晨", value == 12 {
        return 0
    }
    if !clock.numeric, period == nil, (1...12).contains(value) {
        if config.clockPolicy == .strict {
            throw ParseFailure(.ambiguous, "ambiguous_clock", "请说明上午或下午，或输入 24 小时制时间。")
        }
        if config.clockPolicy == .pm, value < 12 {
            return value + 12
        }
    }
    return value
}

/// Resolves a spoken 12-hour value to the next matching wall time.
private func nearestClock(_ clock: Clock, _ reference: Date, _ zone: TimeZone, dateGiven: Bool) throws -> Date {
    let hours = [clock.hour % 12, clock.hour % 12 + 12]
    let anchor = LocalDate(reference, in: zone)
    let days = dateGiven ? [anchor] : [anchor, anchor.adding(days: 1)]
    for day in days {
        for hour in hours {
            let value = try wall(day, hour, clock.minute, clock.second, zone)
            if value > reference { return value }
        }
    }
    throw ParseFailure(.ambiguous, "soon_time_passed", "今天的这个时刻已过，请明确日期。")
}

/// Builds a wall-clock instant, rejecting gaps and reporting overlaps.
private func wall(_ day: LocalDate, _ hour: Int, _ minute: Int, _ second: Int, _ zone: TimeZone) throws -> Date {
    let shifted = day.adding(days: hour / 24)
    let hourOfDay = hour % 24
    guard let date = ISO8601.wallDate(
        year: shifted.year, month: shifted.month, day: shifted.day,
        hour: hourOfDay, minute: minute, second: second, in: zone
    ) else {
        throw ParseFailure(.rejected, "invalid_local_clock", "该时刻在所选时区不存在。")
    }
    if ISO8601.isAmbiguousWallTime(
        year: shifted.year, month: shifted.month, day: shifted.day,
        hour: hourOfDay, minute: minute, second: second, in: zone
    ) {
        throw ParseFailure(.ambiguous, "ambiguous_local_clock", "该时刻在所选时区出现两次，请选择其他时刻。")
    }
    return date
}

// MARK: - Spans

private func merge(_ parts: [Span], _ text: String, includeSpaces: Bool = false) -> [Span] {
    var merged: [Span] = []
    for span in parts.sorted(by: { $0.start < $1.start }) {
        if let last = merged.last,
           span.start <= last.end
            || (includeSpaces
                && scalarSubstring(text, last.end, span.start)
                    .trimmingCharacters(in: .whitespacesAndNewlines).isEmpty) {
            merged[merged.count - 1] = Span(start: last.start, end: max(last.end, span.end))
        } else {
            merged.append(span)
        }
    }
    return merged
}

// MARK: - Resolution

private func finish(
    start: Date,
    end: Date,
    allDay: Bool,
    inferred: Bool,
    spans: [Span],
    cleanup: [Span],
    warnings: [ParseIssue],
    zone: TimeZone
) throws -> TimeResult {
    let elapsed = end.timeIntervalSince(start)
    if elapsed <= 0 {
        throw ParseFailure(.rejected, "end_not_after_start", "结束时间必须晚于开始时间，请核对是否跨日。")
    }
    if allDay {
        if LocalDate(start, in: zone).days(until: LocalDate(end, in: zone)) > 31 {
            throw ParseFailure(.rejected, "range_too_long", "单条日程最多支持 31 天。")
        }
    } else if elapsed > 31 * 86400 {
        throw ParseFailure(.rejected, "range_too_long", "单条日程最多支持 31 天。")
    }
    return TimeResult(
        start: start, end: end, allDay: allDay, inferred: inferred,
        spans: spans, cleanup: cleanup, warnings: warnings
    )
}

func resolveTime(text: String, reference: Date, zone: TimeZone, config: ParserConfig) throws -> TimeResult {
    let longRangeMatch = longRangePattern.firstMatch(in: text)
    let taskMatch = longRangeMatch == nil ? taskRangePattern.firstMatch(in: text) : nil
    let dateMatches = datePattern.matches(in: text).filter { match in
        guard let task = taskMatch else { return true }
        return !task.span.overlaps(match.span)
    }
    var clocks: [Clock] = []
    for match in clockPattern.matches(in: text) {
        if taskMatch != nil, match.value == "一点" {
            let prefix = scalarSubstring(text, 0, match.start)
            if adjustVerbs.contains(where: { prefix.hasSuffix($0) }) { continue }
        }
        if dateMatches.contains(where: { $0.span.overlaps(match.span) }) { continue }
        clocks.append(try clock(match))
    }
    let durationMatches = durationPattern.matches(in: text)
    let offsetMatches = offsetPattern.matches(in: text)
    let modeMatch = dayModePattern.firstMatch(in: text)
    let soonMatch = soonPattern.firstMatch(in: text)
    var markers: [Span] = modeMatch.map { [$0.span] } ?? []
    var warnings: [ParseIssue] = []
    let anchor = LocalDate(reference, in: zone)
    var parts: [Span] = dateMatches.map { $0.span } + clocks.map { $0.span }

    if let task = taskMatch {
        if !dateMatches.isEmpty || !offsetMatches.isEmpty || !durationMatches.isEmpty
            || taskRangePattern.firstMatch(in: text, from: task.end) != nil {
            throw ParseFailure(.ambiguous, "conflicting_times", "请确认跨天任务的起止日期。")
        }
        if clocks.count == 1 || (!clocks.isEmpty && modeMatch != nil) {
            throw ParseFailure(.ambiguous, "conflicting_times", "请明确跨天任务的起止时刻。")
        }
    }

    if let longRange = longRangeMatch ?? taskMatch {
        if clocks.count > 2 {
            throw ParseFailure(.unsupported, "multiple_events", "一次只能录入一条日程，请分开输入。")
        }
        var startDay: LocalDate
        var endDay: LocalDate
        if let task = taskMatch {
            let tomorrow = task.value.hasPrefix("明")
            startDay = anchor.adding(days: tomorrow ? 1 : 0)
            endDay = startDay.adding(days: task.value.hasSuffix("天") ? 2 : 7 - anchor.weekday)
            if clocks.isEmpty && modeMatch == nil {
                let workStart = config.workdayStart
                let workEnd = config.workdayEnd
                return TimeResult(
                    start: try wall(startDay, workStart.hour, workStart.minute, 0, zone),
                    end: try wall(endDay.adding(days: -1), workEnd.hour, workEnd.minute, 0, zone),
                    allDay: false,
                    inferred: false,
                    spans: [task.span],
                    cleanup: [],
                    warnings: [ParseIssue(code: "long_task", message: "已按工作时段安排跨天任务。")]
                )
            }
        } else if longRange.value.contains("月") {
            startDay = anchor.firstOfMonth()
            endDay = startDay.nextMonthStart()
        } else {
            startDay = anchor.adding(days: -anchor.weekday)
            endDay = startDay.adding(days: 7)
        }
        let start: Date
        let end: Date
        let allDay: Bool
        if clocks.isEmpty {
            start = try wall(startDay, 0, 0, 0, zone)
            end = try wall(endDay, 0, 0, 0, zone)
            allDay = true
        } else {
            let first = clocks[0]
            let firstHour = try hour(first, config, inherited: first.period)
            if firstHour == 24 {
                throw ParseFailure(.rejected, "invalid_clock", "24:00 只能用于结束边界。")
            }
            start = try wall(startDay, firstHour, first.minute, first.second, zone)
            if clocks.count == 2 {
                let last = clocks[1]
                let lastHour = try hour(last, config, inherited: last.period)
                if lastHour == 24 {
                    throw ParseFailure(.rejected, "invalid_clock", "24:00 只能用于结束边界。")
                }
                end = try wall(endDay.adding(days: -1), lastHour, last.minute, last.second, zone)
            } else {
                end = try wall(endDay.adding(days: -1), firstHour, first.minute, first.second, zone)
                    .addingTimeInterval(config.defaultDuration)
            }
            allDay = false
        }
        return TimeResult(
            start: start,
            end: end,
            allDay: allDay,
            inferred: false,
            spans: [longRange.span] + clocks.map { $0.span },
            cleanup: [],
            warnings: [ParseIssue(code: "long_task", message: "已按多日任务处理。")]
        )
    }

    if dateMatches.count > 2 || clocks.count > 2 || offsetMatches.count > 1 {
        throw ParseFailure(.unsupported, "multiple_events", "一次只能录入一条日程，请分开输入。")
    }
    if let offset = offsetMatches.first {
        if !dateMatches.isEmpty || !clocks.isEmpty || !durationMatches.isEmpty || modeMatch != nil {
            throw ParseFailure(.ambiguous, "conflicting_times", "相对时间与其他时间条件冲突，请明确开始时间。")
        }
        guard let relative = duration(offset.group(1) ?? "", offset.group(2) ?? ""),
              relative > 0, relative <= 366 * 86400 else {
            throw ParseFailure(.rejected, "invalid_offset", "相对时间超出可解析范围。")
        }
        let start = reference.addingTimeInterval(relative)
        let end = start.addingTimeInterval(config.defaultDuration)
        warnings.append(ParseIssue(code: "end_inferred", message: "结束时间按默认时长推导。"))
        return TimeResult(
            start: start, end: end, allDay: false, inferred: true,
            spans: [offset.span], cleanup: [], warnings: warnings
        )
    }
    if dateMatches.isEmpty && clocks.isEmpty && modeMatch == nil {
        if fuzzyPeriodPattern.firstMatch(in: text) != nil || soonMatch != nil {
            throw ParseFailure(.ambiguous, "vague_time", "请给出明确的开始时间或全天日期。")
        }
        throw ParseFailure(.incomplete, "missing_time", "请补充日程日期或时间。")
    }
    var startDay: LocalDate
    if dateMatches.isEmpty {
        startDay = anchor
    } else {
        startDay = try day(dateMatches[0], reference, zone)
    }
    if let firstDate = dateMatches.first, dayOnlyPattern.fullMatch(in: firstDate.value) != nil {
        warnings.append(ParseIssue(code: "day_assumed", message: "未指定月份，取最近的该日期。"))
    }
    if dateMatches.count == 2 && clocks.count == 1 {
        throw ParseFailure(.ambiguous, "conflicting_times", "日期范围和单一时刻无法合并，请明确起止。")
    }
    if clocks.isEmpty {
        if fuzzyPeriodPattern.firstMatch(in: text) != nil || !durationMatches.isEmpty || soonMatch != nil {
            throw ParseFailure(.ambiguous, "vague_time", "请补充明确的时刻。")
        }
        if dateMatches.count == 2 {
            guard let join = rangeOnlyPattern.fullMatch(
                in: text, from: dateMatches[0].end, to: dateMatches[1].start
            ) else {
                throw ParseFailure(.unsupported, "multiple_events", "一次只能录入一条日程，请分开输入。")
            }
            parts.append(join.span)
        }
        let lastDay: LocalDate
        if dateMatches.count == 2 {
            lastDay = try day(dateMatches[1], reference, zone, after: startDay)
        } else {
            lastDay = startDay
        }
        if lastDay < startDay {
            throw ParseFailure(.rejected, "end_not_after_start", "结束日期早于开始日期。")
        }
        return try finish(
            start: wall(startDay, 0, 0, 0, zone),
            end: wall(lastDay.adding(days: 1), 0, 0, 0, zone),
            allDay: true,
            inferred: false,
            spans: merge(parts.isEmpty ? markers : parts, text, includeSpaces: true),
            cleanup: markers,
            warnings: warnings,
            zone: zone
        )
    }
    if modeMatch != nil {
        throw ParseFailure(.ambiguous, "conflicting_times", "全天与具体时刻冲突，请确认。")
    }
    if durationMatches.count > 1 || (!durationMatches.isEmpty && clocks.count > 1) {
        throw ParseFailure(.ambiguous, "conflicting_times", "时长与起止时间冲突，请确认。")
    }
    let first = clocks[0]
    if clocks.count == 2 {
        let gap = scalarSubstring(text, first.span.end, clocks[1].span.start)
        let connectorMatch = rangeConnectorPattern.firstMatch(in: gap)
        let connector = connectorMatch?.start == 0 ? connectorMatch : nil
        let inline = connector == nil ? inlineRangePattern.fullMatch(in: gap) : nil
        if connector == nil && inline == nil {
            throw ParseFailure(.unsupported, "multiple_events", "检测到多个独立时间，请分开录入或用“到”连接。")
        }
        if let inline = inline, let range = inline.groupRange(1) {
            parts.append(Span(start: first.span.end + range.0, end: first.span.end + range.1))
        } else if let connector = connector {
            parts.append(Span(start: first.span.end + connector.start, end: first.span.end + connector.end))
        }
    }
    var firstPeriod = first.period
    if firstPeriod == nil, let firstDate = dateMatches.first,
       firstDate.value == "今晚" || firstDate.value == "明晚" {
        firstPeriod = "晚上"
    }
    var soonBeforeClock = false
    if let soon = soonMatch, soon.end <= first.span.start {
        let between = scalarSubstring(text, soon.end, first.span.start)
        if sentenceBreakPattern.firstMatch(in: between) == nil, first.span.start - soon.end <= 16 {
            soonBeforeClock = true
        }
    }
    if soonBeforeClock, let soon = soonMatch {
        markers.append(soon.span)
    }
    let start: Date
    var firstHour: Int
    if soonBeforeClock, startDay == anchor, !first.numeric, firstPeriod == nil,
       (1...12).contains(first.hour) {
        let resolved = try nearestClock(first, reference, zone, dateGiven: !dateMatches.isEmpty)
        start = resolved
        startDay = LocalDate(resolved, in: zone)
        firstHour = ISO8601.dateComponents(resolved, in: zone).hour ?? 0
        firstPeriod = firstHour >= 12 ? "下午" : "上午"
        warnings.append(ParseIssue(code: "nearest_clock", message: "按最近尚未到的时刻理解，请核对。"))
    } else {
        firstHour = try hour(first, config, inherited: firstPeriod)
        if firstHour == 24 {
            throw ParseFailure(.rejected, "invalid_clock", "24:00 只能用于结束边界。")
        }
        start = try wall(startDay, firstHour, first.minute, first.second, zone)
    }
    var inferred = false
    let end: Date
    if clocks.count == 2 {
        let second = clocks[1]
        let relativeEnd = nextDayPattern.firstMatch(in: text, from: first.span.end, to: second.span.start)
        if let relativeEnd = relativeEnd {
            parts.append(relativeEnd.span)
        }
        if dateMatches.count == 2 {
            let ordered = dateMatches[0].end <= first.span.start
                && first.span.end <= dateMatches[1].start
                && dateMatches[1].start < second.span.start
            if !ordered {
                throw ParseFailure(.ambiguous, "conflicting_times", "请分别注明两个时刻对应的日期。")
            }
        }
        var lastDay: LocalDate
        if dateMatches.count == 2 {
            lastDay = try day(dateMatches[1], reference, zone, after: startDay)
        } else if relativeEnd != nil {
            lastDay = startDay.adding(days: 1)
        } else {
            lastDay = startDay
        }
        var lastHour = try hour(
            second,
            config,
            inherited: (relativeEnd == nil && dateMatches.count < 2) ? firstPeriod : nil
        )
        if config.allowNoonRollover, lastDay == startDay,
           (first.period == "上午" || first.period == "早上" || first.period == "早晨"),
           firstHour == 11, second.period == nil, !second.numeric,
           (1...3).contains(lastHour) {
            lastHour += 12
            warnings.append(ParseIssue(code: "noon_rollover", message: "按跨中午处理，结束时间使用下午时刻。"))
        }
        if lastDay == startDay, dateMatches.count < 2, relativeEnd == nil,
           second.period == "凌晨", firstHour >= 18, lastHour <= 6 {
            lastDay = lastDay.adding(days: 1)
        }
        end = try wall(lastDay, lastHour, second.minute, second.second, zone)
    } else if let durationMatch = durationMatches.first {
        guard let amount = duration(durationMatch.group(1) ?? "", durationMatch.group(2) ?? "") else {
            throw ParseFailure(.rejected, "invalid_offset", "相对时间超出可解析范围。")
        }
        parts.append(durationMatch.span)
        end = start.addingTimeInterval(amount)
        if let afterClock = startPattern.firstMatch(in: text, from: first.span.end),
           afterClock.start == first.span.end {
            markers.append(Span(start: first.span.end, end: afterClock.end))
        }
    } else {
        inferred = true
        end = start.addingTimeInterval(config.defaultDuration)
        warnings.append(ParseIssue(code: "end_inferred", message: "结束时间按默认时长推导。"))
    }
    return try finish(
        start: start,
        end: end,
        allDay: false,
        inferred: inferred,
        spans: merge(parts, text, includeSpaces: dateMatches.count == 2),
        cleanup: markers,
        warnings: warnings,
        zone: zone
    )
}
