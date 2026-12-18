import SwiftUI
import AwesomeScheduleCore

/// The schedule home: day header, sync banners, the day timeline and the
/// always-reachable voice bar (PRD §2.1, §2.5, §8.4).
struct ScheduleView: View {
    @Environment(AppModel.self) private var model
    @State private var scheduleModel = ScheduleModel()

    var body: some View {
        @Bindable var scheduleModel = scheduleModel
        NavigationStack {
            VStack(spacing: 0) {
                header
                ScheduleBannersView()
                content
            }
            .background(AppColor.groupedBackground)
            .navigationTitle("日程")
            .navigationBarTitleDisplayMode(.inline)
            .toolbar {
                ToolbarItem(placement: .topBarTrailing) {
                    Button {
                        scheduleModel.presentNewEvent(day: model.selectedDay, startMinute: 9 * 60)
                    } label: {
                        Image(systemName: "plus")
                    }
                    .accessibilityLabel(Text("新建日程"))
                    .accessibilityIdentifier("schedule-add-button")
                }
            }
            .safeAreaInset(edge: .bottom, spacing: 0) {
                VoiceBarView()
                    .padding(.horizontal, Spacing.md)
                    .padding(.bottom, Spacing.xs)
            }
            .sheet(isPresented: $scheduleModel.isShowingEditor) {
                editorSheet
            }
            .sheet(isPresented: $scheduleModel.isShowingDetail) {
                detailSheet
            }
        }
        .accessibilityIdentifier("schedule-screen")
        .onAppear { handlePendingRoute() }
        .onChange(of: model.pendingRoute) { _, _ in handlePendingRoute() }
    }

    // MARK: - Header

    private var header: some View {
        VStack(spacing: Spacing.xs) {
            HStack(spacing: Spacing.xs) {
                dayStepButton(
                    systemImage: "chevron.left",
                    label: "前一天",
                    identifier: "schedule-prev-day",
                    offset: -1
                )
                Spacer(minLength: 0)
                VStack(spacing: 2) {
                    Text(ScheduleFormat.dayTitle(model.selectedDay))
                        .appTextStyle(.title3)
                        .foregroundStyle(AppColor.textPrimary)
                        .accessibilityIdentifier("schedule-day-title")
                    Text(ScheduleFormat.relativeDayLabel(model.selectedDay))
                        .appTextStyle(.caption)
                        .foregroundStyle(AppColor.textSecondary)
                }
                Spacer(minLength: 0)
                dayStepButton(
                    systemImage: "chevron.right",
                    label: "后一天",
                    identifier: "schedule-next-day",
                    offset: 1
                )
            }
            HStack(spacing: Spacing.sm) {
                Button("今天") {
                    model.jumpToToday()
                }
                .buttonStyle(.plain)
                .appTextStyle(.subheadline)
                .foregroundStyle(AppColor.accent)
                .frame(minHeight: TouchTarget.minimum)
                .accessibilityIdentifier("schedule-today")
                DatePicker("选择日期", selection: dayBinding, displayedComponents: .date)
                    .labelsHidden()
                    .datePickerStyle(.compact)
                    .environment(\.timeZone, CalendarProjection.displayZone)
                    .accessibilityIdentifier("schedule-date-picker")
                Spacer(minLength: 0)
            }
        }
        .padding(.horizontal, Spacing.md)
        .padding(.vertical, Spacing.xs)
    }

    private func dayStepButton(
        systemImage: String,
        label: String,
        identifier: String,
        offset: Int
    ) -> some View {
        Button {
            let next = ISO8601.addDays(offset, to: model.selectedDay, in: CalendarProjection.displayZone)
            model.selectDay(next)
        } label: {
            Image(systemName: systemImage)
                .font(.system(.body, weight: .semibold))
                .foregroundStyle(AppColor.accent)
                .frame(width: TouchTarget.minimum, height: TouchTarget.minimum)
        }
        .buttonStyle(.plain)
        .accessibilityLabel(Text(label))
        .accessibilityIdentifier(identifier)
    }

    private var dayBinding: Binding<Date> {
        Binding(
            get: { model.selectedDay },
            set: { model.selectDay($0) }
        )
    }

    // MARK: - Content

    private var content: some View {
        ContentStateView(
            state: contentState,
            emptyTitle: emptyTitle,
            emptyMessage: emptyMessage,
            emptySystemImage: "calendar.badge.plus",
            failedTitle: "加载失败",
            offlineTitle: "当前离线",
            offlineMessage: "请检查网络连接后重试。",
            retry: { refresh() },
            contentStateIdentifier: "schedule-content"
        ) {
            DayTimelineView(
                onSelect: { segment in
                    scheduleModel.presentDetail(event: segment.event, day: model.selectedDay)
                },
                onCreate: { minute in
                    scheduleModel.presentNewEvent(day: model.selectedDay, startMinute: minute)
                }
            )
        }
        .overlay(alignment: .bottom) {
            if contentState == .empty {
                PrimaryButton(
                    title: "新建日程",
                    systemImage: "plus",
                    accessibilityIdentifier: "schedule-empty-add"
                ) {
                    scheduleModel.presentNewEvent(day: model.selectedDay, startMinute: 9 * 60)
                }
                .padding(.horizontal, Spacing.lg)
                .padding(.bottom, Spacing.lg)
            }
        }
    }

    private var contentState: ContentState {
        if !model.isBootstrapped { return .loading }
        if model.events.isEmpty {
            if !model.isOnline || model.syncState == .offline { return .offline }
            if case .failed(let message) = model.syncState { return .failed(message) }
            if model.syncState == .syncing { return .loading }
            return .empty
        }
        return .loaded
    }

    private var emptyTitle: String {
        model.isSignedIn && !model.sessionExpired ? "还没有日程" : "还没有登录"
    }

    private var emptyMessage: String {
        model.isSignedIn && !model.sessionExpired
            ? "点按下方按钮新建第一条日程，或直接说出你的安排。"
            : "请到「我的」登录后查看日程。"
    }

    // MARK: - Sheets

    @ViewBuilder
    private var editorSheet: some View {
        switch scheduleModel.editorMode {
        case .new(let day, let startMinute):
            EventEditorView(
                event: nil,
                day: day,
                startMinute: startMinute,
                scheduleModel: scheduleModel
            )
        case .edit(let event):
            EventEditorView(
                event: event,
                day: model.selectedDay,
                startMinute: 9 * 60,
                scheduleModel: scheduleModel
            )
        }
    }

    @ViewBuilder
    private var detailSheet: some View {
        if let event = scheduleModel.selectedEvent {
            EventDetailView(
                event: event,
                day: scheduleModel.selectedEventDay,
                scheduleModel: scheduleModel
            )
        }
    }

    // MARK: - Routing

    private func refresh() {
        Task { await model.refresh() }
    }

    private func handlePendingRoute() {
        guard let route = model.pendingRoute else { return }
        switch route {
        case .day(let dayString):
            if let day = ISO8601.parseDate(dayString, timeZone: CalendarProjection.displayZone) {
                model.selectDay(day)
            }
            model.clearRoute()
        case .event(let id, let dayString):
            let routeDay = dayString.flatMap {
                ISO8601.parseDate($0, timeZone: CalendarProjection.displayZone)
            }
            if let routeDay {
                model.selectDay(routeDay)
            }
            if let resolved = resolveEvent(id: id, day: routeDay ?? model.selectedDay) {
                scheduleModel.presentDetail(event: resolved.event, day: resolved.day)
            }
            model.clearRoute()
        }
    }

    /// Resolves a route id that may be a plain event, a series or a projected
    /// occurrence (`parent~YYYY-MM-DD`).
    private func resolveEvent(id: String, day: Date) -> (event: Event, day: Date)? {
        if let event = model.events.first(where: { $0.id == id }) {
            if event.isRepeating,
               let occurrence = CalendarProjection.occurrence(event: event, day: day, in: event.zone) {
                return (occurrence, day)
            }
            return (event, day)
        }
        if let tilde = id.firstIndex(of: "~") {
            let baseID = String(id[..<tilde])
            let dayPart = String(id[id.index(after: tilde)...])
            let occurrenceDay = ISO8601.parseDate(dayPart, timeZone: CalendarProjection.displayZone) ?? day
            if let series = model.events.first(where: { $0.id == baseID }),
               let occurrence = CalendarProjection.occurrence(
                   event: series,
                   day: occurrenceDay,
                   in: series.zone
               ) {
                return (occurrence, occurrenceDay)
            }
        }
        return nil
    }
}

#Preview("ScheduleView") {
    ScheduleView()
        .environment(AppModel(dependencies: Dependencies.make()))
}
