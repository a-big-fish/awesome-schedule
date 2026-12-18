import SwiftUI
import AwesomeScheduleCore

/// Editable form sections and bindings for `QuickRecordPreviewView`. Kept in a
/// separate file so each source file stays small.
extension QuickRecordPreviewView {
    // MARK: - Form cards

    var basicCard: some View {
        Card {
            VStack(alignment: .leading, spacing: Spacing.xs) {
                SectionHeader(title: "基本信息")
                FormRow(title: "标题") {
                    TextField("标题", text: draftBinding.title)
                        .multilineTextAlignment(.trailing)
                        .appTextStyle(.body)
                        .accessibilityIdentifier("quick-record-title")
                }
                FormRow(title: "类型") {
                    Picker("类型", selection: draftBinding.eventType) {
                        ForEach(typeOptions, id: \.self) { type in
                            Text(VoiceCopy.eventTypeLabel(type)).tag(type)
                        }
                    }
                    .pickerStyle(.menu)
                    .accessibilityIdentifier("quick-record-type")
                }
                FormRow(title: "时区") {
                    TextField("Asia/Shanghai", text: draftBinding.timezone)
                        .multilineTextAlignment(.trailing)
                        .appTextStyle(.body)
                        .autocorrectionDisabled()
                        .textInputAutocapitalization(.never)
                        .accessibilityIdentifier("quick-record-timezone")
                }
            }
        }
    }

    var timeCard: some View {
        Card {
            VStack(alignment: .leading, spacing: Spacing.xs) {
                SectionHeader(title: "时间")
                FormRow(title: "开始") {
                    DatePicker(
                        "开始",
                        selection: dateBinding(\.startAt, fallback: defaultStart),
                        displayedComponents: dateComponents
                    )
                    .labelsHidden()
                    .accessibilityIdentifier("quick-record-start")
                }
                FormRow(title: "结束") {
                    DatePicker(
                        "结束",
                        selection: dateBinding(\.endAt, fallback: defaultEnd),
                        displayedComponents: dateComponents
                    )
                    .labelsHidden()
                    .accessibilityIdentifier("quick-record-end")
                }
                FormRow(title: "全天") {
                    Toggle("全天", isOn: draftBinding.allDay)
                        .labelsHidden()
                        .accessibilityIdentifier("quick-record-allday")
                }
                FormRow(title: "仅工作时段") {
                    Toggle("仅工作时段", isOn: draftBinding.workdayOnly)
                        .labelsHidden()
                        .accessibilityIdentifier("quick-record-workday")
                }
                FormRow(title: "跳过周末") {
                    Toggle("跳过周末", isOn: draftBinding.skipWeekends)
                        .labelsHidden()
                        .accessibilityIdentifier("quick-record-skipweekends")
                }
            }
        }
    }

    var detailCard: some View {
        Card {
            VStack(alignment: .leading, spacing: Spacing.xs) {
                SectionHeader(title: "详情")
                FormRow(title: "地点") {
                    TextField("地点", text: stringBinding(\.locationText))
                        .multilineTextAlignment(.trailing)
                        .appTextStyle(.body)
                        .accessibilityIdentifier("quick-record-location")
                }
                FormRow(title: "岗位") {
                    TextField("岗位", text: stringBinding(\.position))
                        .multilineTextAlignment(.trailing)
                        .appTextStyle(.body)
                        .accessibilityIdentifier("quick-record-position")
                }
                VStack(alignment: .leading, spacing: Spacing.xs) {
                    Text("备注")
                        .appTextStyle(.body)
                        .foregroundStyle(AppColor.textPrimary)
                    TextField("备注", text: stringBinding(\.note), axis: .vertical)
                        .lineLimit(3...6)
                        .appTextStyle(.body)
                        .accessibilityIdentifier("quick-record-note")
                }
                .frame(minHeight: ControlHeight.settingsRow)
            }
        }
    }

    var priorityCard: some View {
        Card {
            VStack(alignment: .leading, spacing: Spacing.xs) {
                HStack(alignment: .center) {
                    SectionHeader(title: "优先级")
                    Spacer(minLength: 0)
                    PriorityBadge(level: voiceModel.draft?.priority ?? 10)
                }
                Slider(value: priorityBinding, in: 1...20, step: 1)
                    .tint(AppColor.accent)
                    .accessibilityLabel(Text("优先级"))
                    .accessibilityValue(Text("\(voiceModel.draft?.priority ?? 10)"))
                    .accessibilityIdentifier("quick-record-priority")
                HStack(spacing: Spacing.xs) {
                    ForEach(priorityPresets, id: \.self) { level in
                        Button {
                            voiceModel.draft?.priority = level
                        } label: {
                            TagChip(
                                text: "\(level)",
                                selected: (voiceModel.draft?.priority ?? 10) == level
                            )
                        }
                        .buttonStyle(.plain)
                        .accessibilityLabel(Text("优先级 \(level)"))
                    }
                }
            }
        }
    }

    var reminderCard: some View {
        Card {
            VStack(alignment: .leading, spacing: Spacing.xs) {
                SectionHeader(title: "提醒", subtitle: "提前量，可多选")
                LazyVGrid(
                    columns: [GridItem(.adaptive(minimum: 100), spacing: Spacing.xs)],
                    alignment: .leading,
                    spacing: Spacing.xs
                ) {
                    ForEach(reminderPresets, id: \.self) { minutes in
                        Button {
                            toggleReminder(minutes)
                        } label: {
                            TagChip(
                                text: VoiceCopy.reminderLabel(minutes),
                                selected: isReminderSelected(minutes)
                            )
                        }
                        .buttonStyle(.plain)
                        .accessibilityLabel(Text(VoiceCopy.reminderLabel(minutes)))
                        .accessibilityAddTraits(
                            isReminderSelected(minutes) ? .isSelected : []
                        )
                    }
                }
            }
        }
    }

    // MARK: - Bindings

    var draftBinding: Binding<EventDraft> {
        Binding(
            get: { voiceModel.draft ?? EventDraft(title: "") },
            set: { voiceModel.draft = $0 }
        )
    }

    func dateBinding(
        _ keyPath: WritableKeyPath<EventDraft, Date?>,
        fallback: Date
    ) -> Binding<Date> {
        Binding(
            get: { voiceModel.draft?[keyPath: keyPath] ?? fallback },
            set: { newValue in
                guard var draft = voiceModel.draft else { return }
                draft[keyPath: keyPath] = newValue
                voiceModel.draft = draft
            }
        )
    }

    func stringBinding(
        _ keyPath: WritableKeyPath<EventDraft, String?>
    ) -> Binding<String> {
        Binding(
            get: { voiceModel.draft?[keyPath: keyPath] ?? "" },
            set: { newValue in
                guard var draft = voiceModel.draft else { return }
                draft[keyPath: keyPath] = newValue.isEmpty ? nil : newValue
                voiceModel.draft = draft
            }
        )
    }

    var priorityBinding: Binding<Double> {
        Binding(
            get: { Double(voiceModel.draft?.priority ?? 10) },
            set: { newValue in
                voiceModel.draft?.priority = CalendarPriority.clamp(Int(newValue.rounded()))
            }
        )
    }

    // MARK: - Derived values

    var typeOptions: [String] {
        var options = [
            EventType.personal.rawValue,
            EventType.interview.rawValue,
            EventType.meeting.rawValue,
        ]
        let current = voiceModel.draft?.eventType ?? EventType.personal.rawValue
        if !options.contains(current) {
            options.append(current)
        }
        return options
    }

    var dateComponents: DatePickerComponents {
        (voiceModel.draft?.allDay ?? false) ? .date : [.date, .hourAndMinute]
    }

    var defaultStart: Date {
        Date().addingTimeInterval(3600)
    }

    var defaultEnd: Date {
        Date().addingTimeInterval(7200)
    }

    // MARK: - Reminder editing

    func toggleReminder(_ minutes: Int) {
        guard var draft = voiceModel.draft else { return }
        if let index = draft.reminderOffsetsMinutes.firstIndex(of: minutes) {
            draft.reminderOffsetsMinutes.remove(at: index)
        } else {
            draft.reminderOffsetsMinutes.append(minutes)
            draft.reminderOffsetsMinutes.sort()
        }
        voiceModel.draft = draft
    }

    func isReminderSelected(_ minutes: Int) -> Bool {
        voiceModel.draft?.reminderOffsetsMinutes.contains(minutes) ?? false
    }
}
