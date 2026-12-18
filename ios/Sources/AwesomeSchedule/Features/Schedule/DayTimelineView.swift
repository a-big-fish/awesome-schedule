import SwiftUI
import AwesomeScheduleCore

/// 24-hour day timeline with overlap lanes, an all-day strip, a current-time
/// line and tap-to-create. At accessibility text sizes it falls back to a
/// start-time ordered list that keeps every action (PRD Q2).
struct DayTimelineView: View {
    @Environment(AppModel.self) private var model
    @Environment(\.dynamicTypeSize) private var dynamicTypeSize
    @ScaledMetric(relativeTo: .caption) private var hourHeight: CGFloat = 52
    @ScaledMetric(relativeTo: .caption) private var labelWidth: CGFloat = 52

    let onSelect: (CalendarSegment) -> Void
    let onCreate: (Int) -> Void

    var body: some View {
        if segments.isEmpty {
            emptyState
        } else if dynamicTypeSize.isAccessibilitySize {
            accessibleList
        } else {
            timeline
        }
    }

    // MARK: - Projection

    private var workStart: TimeOfDay {
        TimeOfDay.parse(model.settings.workdayStart) ?? TimeOfDay(hour: 8, minute: 0)
    }

    private var workEnd: TimeOfDay {
        TimeOfDay.parse(model.settings.workdayEnd) ?? TimeOfDay(hour: 18, minute: 0)
    }

    private var segments: [CalendarSegment] {
        CalendarProjection.forDay(
            events: model.events,
            day: model.selectedDay,
            workStart: workStart,
            workEnd: workEnd
        )
    }

    private var spanningSegments: [CalendarSegment] {
        segments.filter { $0.event.allDay || $0.before || $0.after }
    }

    private var timedSegments: [CalendarSegment] {
        segments.filter { !($0.event.allDay || $0.before || $0.after) }
    }

    // MARK: - Empty

    private var emptyState: some View {
        VStack(spacing: Spacing.md) {
            ContentStateView(
                state: .empty,
                emptyTitle: "这一天还没有日程",
                emptyMessage: "点按下方按钮新建，或直接说出你的安排。",
                emptySystemImage: "calendar.badge.plus",
                contentStateIdentifier: "schedule-day-empty"
            ) { EmptyView() }
            PrimaryButton(
                title: "新建日程",
                systemImage: "plus",
                accessibilityIdentifier: "schedule-day-add"
            ) {
                onCreate(9 * 60)
            }
            .padding(.horizontal, Spacing.lg)
            .padding(.bottom, Spacing.lg)
        }
    }

    // MARK: - Accessible list

    private var accessibleList: some View {
        ScrollView {
            LazyVStack(alignment: .leading, spacing: Spacing.sm) {
                ForEach(segments, id: \.event.id) { segment in
                    EventCardView(segment: segment, compact: false, onTap: { onSelect(segment) })
                }
                SecondaryButton(
                    title: "新建日程",
                    systemImage: "plus",
                    accessibilityIdentifier: "schedule-accessible-add"
                ) {
                    onCreate(9 * 60)
                }
            }
            .padding(.horizontal, Spacing.md)
            .padding(.vertical, Spacing.sm)
        }
    }

    // MARK: - Timeline

    private var timeline: some View {
        ScrollView {
            VStack(alignment: .leading, spacing: 0) {
                if !spanningSegments.isEmpty {
                    spanningSection
                }
                timelineContent
            }
        }
    }

    private var spanningSection: some View {
        VStack(alignment: .leading, spacing: Spacing.xs) {
            Text("全天 / 跨天")
                .appTextStyle(.footnote)
                .foregroundStyle(AppColor.textSecondary)
            ForEach(spanningSegments, id: \.event.id) { segment in
                EventCardView(segment: segment, compact: true, onTap: { onSelect(segment) })
            }
        }
        .padding(.horizontal, Spacing.md)
        .padding(.vertical, Spacing.xs)
        .accessibilityIdentifier("schedule-spanning-section")
    }

    private var timelineContent: some View {
        ZStack(alignment: .topLeading) {
            hourGrid
            eventOverlay
            currentTimeIndicator
        }
        .frame(maxWidth: .infinity, alignment: .topLeading)
        .padding(.bottom, Spacing.lg)
    }

    private var hourGrid: some View {
        VStack(spacing: 0) {
            ForEach(0..<24, id: \.self) { hour in
                hourRow(hour)
            }
        }
        .contentShape(Rectangle())
        .gesture(
            SpatialTapGesture()
                .onEnded { value in
                    onCreate(minute(for: value.location.y))
                }
        )
        .accessibilityIdentifier("schedule-timeline")
    }

    private func hourRow(_ hour: Int) -> some View {
        HStack(alignment: .top, spacing: Spacing.xs) {
            Text(String(format: "%02d:00", hour))
                .appTextStyle(.caption)
                .monospacedDigit()
                .foregroundStyle(AppColor.textSecondary)
                .frame(width: labelWidth, alignment: .trailing)
            Rectangle()
                .fill(AppColor.separator)
                .frame(height: 1)
        }
        .frame(height: hourHeight, alignment: .top)
        .accessibilityHidden(true)
    }

    private var eventOverlay: some View {
        let groups = DayTimelineLayout.groups(for: timedSegments)
        return ZStack(alignment: .topLeading) {
            ForEach(groups) { group in
                HStack(alignment: .top, spacing: 2) {
                    ForEach(Array(group.lanes.enumerated()), id: \.offset) { _, lane in
                        ZStack(alignment: .topLeading) {
                            ForEach(lane, id: \.event.id) { segment in
                                EventCardView(
                                    segment: segment,
                                    compact: true,
                                    onTap: { onSelect(segment) }
                                )
                                .frame(height: cardHeight(for: segment), alignment: .top)
                                .clipped()
                                .offset(y: yOffset(for: segment.startMinute))
                            }
                        }
                        .frame(maxWidth: .infinity, alignment: .topLeading)
                    }
                }
                .padding(.leading, labelWidth)
                .frame(maxWidth: .infinity, alignment: .topLeading)
            }
        }
    }

    private var currentTimeIndicator: some View {
        TimelineView(.periodic(from: .now, by: 60)) { context in
            if isSameDay(context.date, model.selectedDay) {
                currentTimeLine(at: context.date)
            }
        }
    }

    private func currentTimeLine(at date: Date) -> some View {
        HStack(spacing: 0) {
            Circle()
                .fill(AppColor.currentTimeLine)
                .frame(width: 8, height: 8)
            Rectangle()
                .fill(AppColor.currentTimeLine)
                .frame(height: 2)
        }
        .frame(maxWidth: .infinity, alignment: .leading)
        .padding(.leading, labelWidth - 4)
        .offset(y: yOffset(for: minuteOfDay(date)) - 4)
        .accessibilityHidden(true)
    }

    // MARK: - Geometry helpers

    private func yOffset(for minute: Int) -> CGFloat {
        CGFloat(minute) / 60 * hourHeight
    }

    private func cardHeight(for segment: CalendarSegment) -> CGFloat {
        let duration = max(segment.endMinute - segment.startMinute, 15)
        return max(28, CGFloat(duration) / 60 * hourHeight - 2)
    }

    /// Rounds the tapped y position down to the nearest 15 minutes.
    private func minute(for y: CGFloat) -> Int {
        let raw = Int((y / hourHeight) * 60)
        let clamped = min(max(raw, 0), 23 * 60 + 45)
        return (clamped / 15) * 15
    }

    private func minuteOfDay(_ date: Date) -> Int {
        let parts = ISO8601.dateComponents(date, in: CalendarProjection.displayZone)
        return (parts.hour ?? 0) * 60 + (parts.minute ?? 0)
    }

    private func isSameDay(_ lhs: Date, _ rhs: Date) -> Bool {
        ISO8601.formatDate(lhs, timeZone: CalendarProjection.displayZone)
            == ISO8601.formatDate(rhs, timeZone: CalendarProjection.displayZone)
    }
}

#Preview("DayTimelineView") {
    DayTimelineView(onSelect: { _ in }, onCreate: { _ in })
        .environment(AppModel(dependencies: Dependencies.make()))
}
