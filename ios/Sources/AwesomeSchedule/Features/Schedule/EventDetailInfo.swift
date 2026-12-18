import SwiftUI
import AwesomeScheduleCore

/// Read-only facts for one event: time, zone, location, note, reminders and
/// source. Repeating instances also show the occurrence day.
struct EventDetailInfoView: View {
    let event: Event
    let isRepeatingInstance: Bool
    let occurrenceDay: String?

    var body: some View {
        Card {
            VStack(alignment: .leading, spacing: Spacing.sm) {
                detailRow("时间", value: timeText)
                detailRow("时区", value: event.timezone)
                if event.allDay {
                    detailRow("全天", value: "是")
                }
                if let location = event.locationText, !location.isEmpty {
                    detailRow("地点", value: location)
                }
                if let position = event.position, !position.isEmpty {
                    detailRow("职位", value: position)
                }
                if let note = event.note, !note.isEmpty {
                    detailRow("备注", value: note)
                }
                if let completionNote = event.completionNote, !completionNote.isEmpty {
                    detailRow("完成备注", value: completionNote)
                }
                detailRow("提醒", value: reminderText)
                detailRow("来源", value: ScheduleFormat.sourceLabel(event.source))
                if isRepeatingInstance, let occurrenceDay {
                    detailRow("重复实例", value: occurrenceDay)
                }
            }
        }
    }

    private func detailRow(_ title: String, value: String) -> some View {
        VStack(alignment: .leading, spacing: 2) {
            Text(title)
                .appTextStyle(.caption)
                .foregroundStyle(AppColor.textSecondary)
            Text(value)
                .appTextStyle(.body)
                .foregroundStyle(AppColor.textPrimary)
                .fixedSize(horizontal: false, vertical: true)
        }
        .frame(maxWidth: .infinity, alignment: .leading)
        .accessibilityElement(children: .combine)
    }

    private var timeText: String {
        let zone = event.zone
        let startDay = ISO8601.formatDate(event.startAt, timeZone: zone)
        let endDay = ISO8601.formatDate(event.endAt, timeZone: zone)
        if event.allDay {
            return startDay == endDay ? "\(startDay) 全天" : "\(startDay) – \(endDay) 全天"
        }
        let start = ScheduleFormat.time(event.startAt, in: zone)
        let end = ScheduleFormat.time(event.endAt, in: zone)
        if startDay == endDay {
            return "\(startDay) \(start) – \(end)"
        }
        return "\(startDay) \(start) – \(endDay) \(end)"
    }

    private var reminderText: String {
        let offsets = event.reminderOffsetsMinutes
        if offsets.isEmpty { return "无" }
        return offsets.sorted().map { ScheduleFormat.reminderLabel($0) }.joined(separator: "、")
    }
}
