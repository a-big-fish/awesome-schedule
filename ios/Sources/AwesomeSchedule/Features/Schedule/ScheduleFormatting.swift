import SwiftUI
import AwesomeScheduleCore

/// Date, time and copy formatting shared by the schedule feature.
enum ScheduleFormat {
    static let displayZone = CalendarProjection.displayZone

    private static let weekdayNames = ["周一", "周二", "周三", "周四", "周五", "周六", "周日"]

    /// "12月15日 周一" in the display zone.
    static func dayTitle(_ date: Date) -> String {
        let parts = ISO8601.dateComponents(date, in: displayZone)
        let weekday = ISO8601.weekday(date, in: displayZone)
        let name = weekdayNames.indices.contains(weekday) ? weekdayNames[weekday] : ""
        return "\(parts.month ?? 1)月\(parts.day ?? 1)日 \(name)"
    }

    static func relativeDayLabel(_ date: Date, now: Date = Date()) -> String {
        let target = ISO8601.startOfDay(date, in: displayZone)
        let today = ISO8601.startOfDay(now, in: displayZone)
        let days = Int(target.timeIntervalSince(today) / 86_400)
        switch days {
        case 0: return "今天"
        case 1: return "明天"
        case -1: return "昨天"
        default: return ISO8601.formatDate(date, timeZone: displayZone)
        }
    }

    static func time(_ date: Date, in zone: TimeZone) -> String {
        let parts = ISO8601.dateComponents(date, in: zone)
        return String(format: "%02d:%02d", parts.hour ?? 0, parts.minute ?? 0)
    }

    static func timeRange(start: Date, end: Date, in zone: TimeZone) -> String {
        "\(time(start, in: zone)) – \(time(end, in: zone))"
    }

    static func reminderLabel(_ minutes: Int) -> String {
        switch minutes {
        case 0: return "开始时"
        case 1440: return "提前 1 天"
        case let value where value % 60 == 0: return "提前 \(value / 60) 小时"
        default: return "提前 \(minutes) 分钟"
        }
    }

    static func typeLabel(_ type: String) -> String {
        switch type {
        case "personal": return "个人"
        case "interview": return "面试"
        case "meeting": return "会议"
        case "exam": return "考试"
        case "course": return "课程"
        case "recruiting": return "招聘"
        default: return type
        }
    }

    static func sourceLabel(_ source: String?) -> String {
        guard let source, !source.isEmpty else { return "手动创建" }
        switch source {
        case "manual": return "手动创建"
        case "invitation": return "邀请导入"
        default: return source
        }
    }

    /// Builds the wall-clock instant for `minute` on `day` in the display zone.
    static func date(day: Date, minute: Int) -> Date {
        let parts = ISO8601.dateComponents(day, in: displayZone)
        let clamped = min(max(minute, 0), 24 * 60 - 1)
        return ISO8601.wallDate(
            year: parts.year ?? 1970,
            month: parts.month ?? 1,
            day: parts.day ?? 1,
            hour: clamped / 60,
            minute: clamped % 60,
            second: 0,
            in: displayZone
        ) ?? day
    }
}

/// Priority colors for one projected segment, following the shared palette.
struct EventPalette {
    let fill: Color
    let accent: Color
    let title: Color
    let secondary: Color

    static func make(segment: CalendarSegment, now: Date) -> EventPalette {
        let state = CalendarPriority.at(segment: segment, now: now)
        let inactive = segment.event.isCompleted || segment.event.isCancelled
        let palette = CalendarPalette.forEvent(state, inactive: inactive)
        return EventPalette(
            fill: color(palette.fill),
            accent: color(palette.accent),
            title: color(palette.title),
            secondary: color(palette.secondary)
        )
    }

    private static func color(_ argb: UInt32) -> Color {
        Color(
            red: Double((argb >> 16) & 0xFF) / 255,
            green: Double((argb >> 8) & 0xFF) / 255,
            blue: Double(argb & 0xFF) / 255
        )
    }
}

/// Synthetic data for the schedule previews. Never used at runtime.
enum SchedulePreviewData {
    static let day: Date = ScheduleFormat.date(day: Date(), minute: 0)

    static let events: [Event] = {
        let firstStart = ScheduleFormat.date(day: day, minute: 9 * 60)
        let firstEnd = ScheduleFormat.date(day: day, minute: 10 * 60)
        let secondStart = ScheduleFormat.date(day: day, minute: 9 * 60 + 30)
        let secondEnd = ScheduleFormat.date(day: day, minute: 11 * 60)
        let allDayStart = ScheduleFormat.date(day: day, minute: 0)
        let allDayEnd = ScheduleFormat.date(day: day, minute: 23 * 60 + 59)
        return [
            Event(
                id: "preview-1",
                title: "产品评审",
                priority: 12,
                startAt: firstStart,
                endAt: firstEnd,
                locationText: "会议室 A"
            ),
            Event(
                id: "preview-2",
                type: "interview",
                title: "面试：iOS 开发",
                priority: 18,
                startAt: secondStart,
                endAt: secondEnd,
                locationText: "线上"
            ),
            Event(
                id: "preview-3",
                title: "整理笔记",
                priority: 5,
                startAt: allDayStart,
                endAt: allDayEnd,
                allDay: true
            ),
        ]
    }()

    static let segment: CalendarSegment = {
        let event = events[0]
        return CalendarSegment(
            event: event,
            startMinute: 9 * 60,
            endMinute: 10 * 60,
            before: false,
            after: false,
            startsAt: event.startAt,
            endsAt: event.endAt
        )
    }()
}
