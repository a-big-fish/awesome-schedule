import SwiftUI
import AwesomeScheduleCore

/// Create/edit form for one event. Saving goes through the outbox via
/// `AppModel.createEvent` / `updateEvent`; conflicts ask before retrying and
/// failures keep the form open (PRD §8.2, §8.4).
struct EventEditorView: View {
    @Environment(AppModel.self) private var model
    @Environment(\.dismiss) private var dismiss

    let event: Event?
    let day: Date
    let startMinute: Int
    let scheduleModel: ScheduleModel

    @State private var input: EventEditorInput
    @State private var isSaving = false
    @State private var errorMessage: String?
    @State private var didApplyDefaults = false

    init(event: Event?, day: Date, startMinute: Int, scheduleModel: ScheduleModel) {
        self.event = event
        self.day = day
        self.startMinute = startMinute
        self.scheduleModel = scheduleModel
        if let event {
            _input = State(initialValue: EventEditorInput(event: event))
        } else {
            let start = ScheduleFormat.date(day: day, minute: startMinute)
            _input = State(initialValue: EventEditorInput(
                title: "",
                eventType: EventType.personal.rawValue,
                startAt: start,
                endAt: start.addingTimeInterval(3600),
                timezone: "Asia/Shanghai",
                allDay: false,
                workdayOnly: true,
                skipWeekends: false,
                priority: 10,
                reminderOffsetsMinutes: [10]
            ))
        }
    }

    var body: some View {
        @Bindable var scheduleModel = scheduleModel
        NavigationStack {
            Form {
                titleSection
                timeSection
                detailSection
                prioritySection
                reminderSection
                linkSection
                if let errorMessage {
                    Section {
                        ErrorBanner(
                            message: errorMessage,
                            accessibilityIdentifier: "event-editor-error"
                        )
                    }
                }
            }
            .navigationTitle(event == nil ? "新建日程" : "编辑日程")
            .navigationBarTitleDisplayMode(.inline)
            .toolbar {
                ToolbarItem(placement: .cancellationAction) {
                    Button("取消") { dismiss() }
                        .accessibilityIdentifier("event-editor-cancel")
                }
                ToolbarItem(placement: .confirmationAction) {
                    Button("保存") {
                        Task { await save() }
                    }
                    .disabled(isSaving)
                    .accessibilityIdentifier("event-editor-save")
                }
            }
            .alert("时间重叠", isPresented: $scheduleModel.isShowingConflict) {
                Button("确认重叠并保存") {
                    confirmConflict()
                }
                Button("取消", role: .cancel) {
                    scheduleModel.clearConflict()
                }
            } message: {
                Text(conflictMessage)
            }
        }
        .presentationDetents([.medium, .large])
        .presentationDragIndicator(.visible)
        .accessibilityIdentifier("event-editor")
        .onAppear { applyDefaultsIfNeeded() }
    }

    // MARK: - Sections

    private var titleSection: some View {
        Section("基本信息") {
            TextField("标题", text: $input.title)
                .accessibilityIdentifier("event-editor-title")
            Picker("类型", selection: $input.eventType) {
                ForEach(typeOptions, id: \.self) { type in
                    Text(ScheduleFormat.typeLabel(type)).tag(type)
                }
            }
            .accessibilityIdentifier("event-editor-type")
        }
    }

    private var timeSection: some View {
        Section("时间") {
            Toggle("全天", isOn: $input.allDay)
                .accessibilityIdentifier("event-editor-allday")
            DatePicker(
                "开始",
                selection: $input.startAt,
                displayedComponents: input.allDay ? [.date] : [.date, .hourAndMinute]
            )
            .environment(\.timeZone, eventZone)
            .accessibilityIdentifier("event-editor-start")
            DatePicker(
                "结束",
                selection: $input.endAt,
                displayedComponents: input.allDay ? [.date] : [.date, .hourAndMinute]
            )
            .environment(\.timeZone, eventZone)
            .accessibilityIdentifier("event-editor-end")
            Picker("时区", selection: $input.timezone) {
                ForEach(timezoneOptions, id: \.self) { zone in
                    Text(zone).tag(zone)
                }
            }
            .accessibilityIdentifier("event-editor-timezone")
            Toggle("仅工作时间", isOn: $input.workdayOnly)
                .accessibilityIdentifier("event-editor-workday")
            Toggle("跳过周末", isOn: $input.skipWeekends)
                .accessibilityIdentifier("event-editor-skipweekends")
        }
    }

    private var detailSection: some View {
        Section("地点与备注") {
            TextField("地点", text: locationBinding)
                .accessibilityIdentifier("event-editor-location")
            TextField("职位", text: positionBinding)
                .accessibilityIdentifier("event-editor-position")
            TextField("备注", text: noteBinding, axis: .vertical)
                .lineLimit(3...6)
                .accessibilityIdentifier("event-editor-note")
        }
    }

    private var prioritySection: some View {
        Section("优先级") {
            EditorPriorityField(priority: $input.priority)
        }
    }

    private var reminderSection: some View {
        Section("提醒") {
            EditorReminderField(offsets: $input.reminderOffsetsMinutes)
        }
    }

    private var linkSection: some View {
        Section("参考链接") {
            EditorReferenceLinksField(links: $input.referenceLinks)
        }
    }

    // MARK: - Options

    private var eventZone: TimeZone {
        TimeZone(identifier: input.timezone) ?? CalendarProjection.displayZone
    }

    private var typeOptions: [String] {
        var options = ["personal", "interview", "meeting"]
        if !options.contains(input.eventType) {
            options.append(input.eventType)
        }
        return options
    }

    private var timezoneOptions: [String] {
        var options = [
            "Asia/Shanghai", "Asia/Tokyo", "Asia/Singapore",
            "Europe/London", "America/New_York", "America/Los_Angeles", "UTC",
        ]
        if !options.contains(input.timezone) {
            options.insert(input.timezone, at: 0)
        }
        return options
    }

    private var locationBinding: Binding<String> {
        Binding(
            get: { input.locationText ?? "" },
            set: { input.locationText = $0.isEmpty ? nil : $0 }
        )
    }

    private var positionBinding: Binding<String> {
        Binding(
            get: { input.position ?? "" },
            set: { input.position = $0.isEmpty ? nil : $0 }
        )
    }

    private var noteBinding: Binding<String> {
        Binding(
            get: { input.note ?? "" },
            set: { input.note = $0.isEmpty ? nil : $0 }
        )
    }

    private var conflictMessage: String {
        AppCopy.conflictMessage(scheduleModel.conflictTitles)
    }

    // MARK: - Saving

    private func applyDefaultsIfNeeded() {
        guard event == nil, !didApplyDefaults else { return }
        didApplyDefaults = true
        input.eventType = model.settings.defaultEventType
        input.priority = CalendarPriority.clamp(model.settings.defaultPriority)
        let allowed = model.settings.reminderOffsetsMinutes.filter {
            NotificationPlanner.allowedOffsets.contains($0)
        }
        if !allowed.isEmpty {
            input.reminderOffsetsMinutes = allowed
        }
    }

    private func save() async {
        guard !isSaving else { return }
        let title = input.title.trimmingCharacters(in: .whitespacesAndNewlines)
        guard !title.isEmpty else {
            errorMessage = "请输入日程标题"
            return
        }
        guard title.count <= 200 else {
            errorMessage = "标题不能超过 200 字"
            return
        }
        guard input.endAt > input.startAt else {
            errorMessage = "结束时间必须晚于开始时间"
            return
        }
        isSaving = true
        errorMessage = nil
        var payload = input
        payload.title = title
        let outcome: SaveOutcome
        if let event {
            outcome = await model.updateEvent(event, input: payload)
        } else {
            outcome = await model.createEvent(payload)
        }
        isSaving = false
        switch outcome {
        case .saved:
            model.toast = ToastMessage(text: "日程已保存", style: .success)
            dismiss()
        case .queued:
            model.toast = ToastMessage(text: "已离线保存，联网后自动同步", style: .info)
            dismiss()
        case .conflict(let titles, let operationID):
            scheduleModel.presentConflict(titles: titles, operationID: operationID)
        case .failed(let message):
            errorMessage = message
        }
    }

    private func confirmConflict() {
        guard let operationID = scheduleModel.conflictOperationID else {
            scheduleModel.clearConflict()
            return
        }
        Task {
            await model.confirmOverlapAndRetry(operationID: operationID)
            scheduleModel.clearConflict()
            dismiss()
        }
    }
}

#Preview("EventEditorView") {
    EventEditorView(
        event: nil,
        day: SchedulePreviewData.day,
        startMinute: 9 * 60,
        scheduleModel: ScheduleModel()
    )
    .environment(AppModel(dependencies: Dependencies.make()))
}
