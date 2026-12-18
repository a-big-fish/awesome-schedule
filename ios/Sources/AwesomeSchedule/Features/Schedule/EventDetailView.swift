import SwiftUI
import AwesomeScheduleCore

/// Read-only detail for one event plus the quick actions: complete/restore,
/// priority, edit and delete. Repeating instances only complete or restore the
/// occurrence; series editing is out of scope for the first release.
struct EventDetailView: View {
    @Environment(AppModel.self) private var model
    @Environment(\.dismiss) private var dismiss

    let event: Event
    let day: Date
    let scheduleModel: ScheduleModel

    @State private var priorityValue: Double = 10
    @State private var isShowingEditor = false

    private static let priorityPresets = [1, 5, 10, 15, 20]

    var body: some View {
        @Bindable var scheduleModel = scheduleModel
        NavigationStack {
            ScrollView {
                VStack(alignment: .leading, spacing: Spacing.md) {
                    header
                    EventDetailInfoView(
                        event: currentEvent,
                        isRepeatingInstance: isRepeatingInstance,
                        occurrenceDay: occurrenceDayText
                    )
                    if !isRepeatingInstance {
                        priorityCard
                    }
                    actions
                }
                .padding(Spacing.md)
            }
            .background(AppColor.groupedBackground)
            .navigationTitle("日程详情")
            .navigationBarTitleDisplayMode(.inline)
            .toolbar {
                ToolbarItem(placement: .cancellationAction) {
                    Button("关闭") { dismiss() }
                        .accessibilityIdentifier("event-detail-close")
                }
            }
            .confirmationDialog(
                "删除这条日程？",
                isPresented: $scheduleModel.isShowingDeleteConfirm,
                titleVisibility: .visible
            ) {
                Button("删除", role: .destructive) {
                    Task { await deleteEvent() }
                }
                Button("取消", role: .cancel) {}
            } message: {
                Text("删除后无法恢复。")
            }
            .alert("完成日程", isPresented: $scheduleModel.isShowingCompletionNote) {
                TextField("完成备注（可选）", text: $scheduleModel.completionNote)
                Button("确认完成") {
                    Task { await complete() }
                }
                Button("取消", role: .cancel) {}
            } message: {
                Text("可以补充一句完成说明，留空也可以。")
            }
            .sheet(isPresented: $isShowingEditor) {
                EventEditorView(
                    event: currentEvent,
                    day: day,
                    startMinute: 9 * 60,
                    scheduleModel: scheduleModel
                )
            }
        }
        .accessibilityIdentifier("event-detail")
        .onAppear {
            priorityValue = Double(CalendarPriority.base(currentEvent))
        }
        .onChange(of: currentEvent.priority) { _, newValue in
            priorityValue = Double(CalendarPriority.clamp(newValue))
        }
    }

    // MARK: - Current event

    /// Re-derives the displayed event from the model so completion and priority
    /// changes show up without reopening the sheet.
    private var currentEvent: Event {
        if let occurrenceDay = event.occurrenceDay {
            if let series = model.events.first(where: { $0.id == event.parentID }),
               let occurrence = CalendarProjection.occurrence(
                   event: series,
                   day: ISO8601.parseDate(occurrenceDay, timeZone: series.zone) ?? day,
                   in: series.zone
               ) {
                return occurrence
            }
            return event
        }
        return model.events.first(where: { $0.id == event.id }) ?? event
    }

    private var isRepeatingInstance: Bool {
        event.occurrenceDay != nil
    }

    // MARK: - Header

    private var header: some View {
        VStack(alignment: .leading, spacing: Spacing.xs) {
            HStack(alignment: .firstTextBaseline, spacing: Spacing.xs) {
                Text(currentEvent.title.isEmpty ? "未命名日程" : currentEvent.title)
                    .appTextStyle(.title2)
                    .foregroundStyle(AppColor.textPrimary)
                    .fixedSize(horizontal: false, vertical: true)
                if currentEvent.isCompleted {
                    Image(systemName: "checkmark.circle.fill")
                        .foregroundStyle(AppColor.green)
                        .accessibilityLabel(Text("已完成"))
                }
            }
            HStack(spacing: Spacing.xs) {
                PriorityBadge(level: CalendarPriority.base(currentEvent))
                TagChip(text: ScheduleFormat.typeLabel(currentEvent.type))
                if currentEvent.isCompleted {
                    TagChip(text: "已完成", selected: true)
                }
                if currentEvent.isCancelled {
                    TagChip(text: "已取消")
                }
            }
        }
    }

    private var occurrenceDayText: String {
        event.occurrenceDay ?? ISO8601.formatDate(day, timeZone: currentEvent.zone)
    }

    // MARK: - Priority

    private var priorityCard: some View {
        Card {
            VStack(alignment: .leading, spacing: Spacing.sm) {
                SectionHeader(title: "优先级", subtitle: "1–20，数值越大越紧急")
                HStack(spacing: Spacing.sm) {
                    Slider(
                        value: $priorityValue,
                        in: 1...20,
                        step: 1,
                        onEditingChanged: { editing in
                            if !editing { commitPriority() }
                        }
                    )
                    .accessibilityLabel(Text("优先级"))
                    .accessibilityValue(Text("\(Int(priorityValue))"))
                    .accessibilityIdentifier("event-detail-priority")
                    PriorityBadge(level: Int(priorityValue))
                }
                HStack(spacing: Spacing.xs) {
                    ForEach(Self.priorityPresets, id: \.self) { preset in
                        Button {
                            priorityValue = Double(preset)
                            commitPriority()
                        } label: {
                            TagChip(text: "\(preset)", selected: Int(priorityValue) == preset)
                        }
                        .buttonStyle(.plain)
                        .frame(minHeight: TouchTarget.minimum)
                        .accessibilityLabel(Text("优先级 \(preset)"))
                        .accessibilityIdentifier("event-detail-priority-\(preset)")
                    }
                }
            }
        }
    }

    private func commitPriority() {
        let level = CalendarPriority.clamp(Int(priorityValue.rounded()))
        guard level != CalendarPriority.base(currentEvent) else { return }
        Task { await model.setPriority(currentEvent, priority: level) }
    }

    // MARK: - Actions

    private var actions: some View {
        VStack(spacing: Spacing.sm) {
            if currentEvent.isCompleted {
                SecondaryButton(
                    title: "恢复为未完成",
                    systemImage: "arrow.uturn.backward",
                    accessibilityIdentifier: "event-detail-restore"
                ) {
                    Task { await restore() }
                }
            } else {
                PrimaryButton(
                    title: "标记完成",
                    systemImage: "checkmark.circle",
                    accessibilityIdentifier: "event-detail-complete"
                ) {
                    scheduleModel.completionNote = ""
                    scheduleModel.isShowingCompletionNote = true
                }
            }
            if isRepeatingInstance {
                Text("重复日程的系列编辑暂不支持，可在此完成或恢复本次实例。")
                    .appTextStyle(.footnote)
                    .foregroundStyle(AppColor.textSecondary)
                    .frame(maxWidth: .infinity, alignment: .leading)
            } else {
                SecondaryButton(
                    title: "编辑",
                    systemImage: "pencil",
                    accessibilityIdentifier: "event-detail-edit"
                ) {
                    isShowingEditor = true
                }
                SecondaryButton(
                    title: "删除",
                    systemImage: "trash",
                    accessibilityIdentifier: "event-detail-delete"
                ) {
                    scheduleModel.isShowingDeleteConfirm = true
                }
            }
        }
    }

    private func complete() async {
        let note = scheduleModel.completionNote.trimmingCharacters(in: .whitespacesAndNewlines)
        await model.setCompleted(currentEvent, completed: true, note: note.isEmpty ? nil : note)
        scheduleModel.completionNote = ""
    }

    private func restore() async {
        await model.setCompleted(currentEvent, completed: false, note: nil)
    }

    private func deleteEvent() async {
        await model.deleteEvent(currentEvent)
        dismiss()
    }
}

#Preview("EventDetailView") {
    EventDetailView(
        event: SchedulePreviewData.events[0],
        day: SchedulePreviewData.day,
        scheduleModel: ScheduleModel()
    )
    .environment(AppModel(dependencies: Dependencies.make()))
}
