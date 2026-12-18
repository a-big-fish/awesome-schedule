import SwiftUI
import AwesomeScheduleCore

/// One event on the day timeline, in the all-day strip or in the accessible
/// list. The priority fill follows `CalendarPriority` and `CalendarPalette`.
struct EventCardView: View {
    let segment: CalendarSegment
    var compact: Bool = false
    let onTap: () -> Void

    var body: some View {
        Button(action: onTap) {
            content
        }
        .buttonStyle(.plain)
        .accessibilityIdentifier("event-card-\(segment.event.id)")
        .accessibilityLabel(Text(accessibilityLabel))
        .accessibilityValue(Text(segment.event.isCompleted ? "已完成" : ""))
        .accessibilityAddTraits(.isButton)
    }

    private var palette: EventPalette {
        EventPalette.make(segment: segment, now: Date())
    }

    private var content: some View {
        HStack(alignment: .top, spacing: Spacing.xs) {
            RoundedRectangle(cornerRadius: 2, style: .continuous)
                .fill(palette.accent)
                .frame(width: 3)
                .accessibilityHidden(true)
            VStack(alignment: .leading, spacing: 2) {
                HStack(alignment: .firstTextBaseline, spacing: Spacing.xxs) {
                    Text(titleText)
                        .appTextStyle(compact ? .footnote : .headline)
                        .foregroundStyle(palette.title)
                        .lineLimit(compact ? 1 : 2)
                    if segment.event.isCompleted {
                        Image(systemName: "checkmark.circle.fill")
                            .font(.system(.caption, weight: .semibold))
                            .foregroundStyle(palette.accent)
                            .accessibilityHidden(true)
                    }
                }
                Text(timeText)
                    .appTextStyle(.caption)
                    .monospacedDigit()
                    .foregroundStyle(palette.secondary)
                    .lineLimit(1)
                if !compact, let location = segment.event.locationText, !location.isEmpty {
                    Text(location)
                        .appTextStyle(.caption)
                        .foregroundStyle(palette.secondary)
                        .lineLimit(1)
                }
            }
            Spacer(minLength: 0)
        }
        .padding(.horizontal, Spacing.xs)
        .padding(.vertical, compact ? Spacing.xxs : Spacing.xs)
        .frame(maxWidth: .infinity, alignment: .leading)
        .background(
            palette.fill,
            in: RoundedRectangle(cornerRadius: Radius.timelineCard, style: .continuous)
        )
        .overlay(
            RoundedRectangle(cornerRadius: Radius.timelineCard, style: .continuous)
                .strokeBorder(palette.accent.opacity(0.35), lineWidth: 1)
        )
    }

    private var titleText: String {
        let title = segment.event.title.trimmingCharacters(in: .whitespacesAndNewlines)
        return title.isEmpty ? "未命名日程" : title
    }

    private var timeText: String {
        if segment.event.allDay { return "全天" }
        let zone = segment.event.zone
        let start = ScheduleFormat.time(segment.startsAt, in: zone)
        let end = ScheduleFormat.time(segment.endsAt, in: zone)
        if segment.before && segment.after { return "跨天" }
        if segment.before { return "至 \(end)" }
        if segment.after { return "\(start) 起" }
        return "\(start) – \(end)"
    }

    private var accessibilityLabel: String {
        var parts = [titleText, timeText]
        if let location = segment.event.locationText, !location.isEmpty {
            parts.append(location)
        }
        if segment.event.isCompleted {
            parts.append("已完成")
        }
        return parts.joined(separator: "，")
    }
}

#Preview("EventCardView") {
    VStack(spacing: Spacing.sm) {
        EventCardView(segment: SchedulePreviewData.segment, onTap: {})
        EventCardView(segment: SchedulePreviewData.segment, compact: true, onTap: {})
    }
    .padding()
    .background(AppColor.groupedBackground)
}
