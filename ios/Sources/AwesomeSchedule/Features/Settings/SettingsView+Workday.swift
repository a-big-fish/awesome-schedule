import Foundation
import SwiftUI
import AwesomeScheduleCore

extension SettingsView {
    @ViewBuilder
    var workdaySection: some View {
        VStack(alignment: .leading, spacing: Spacing.sm) {
            SectionHeader(title: "工作时段与解析", subtitle: "用于本机规则解析的上下文")
            Card {
                VStack(alignment: .leading, spacing: Spacing.sm) {
                    FormRow(title: "上班时间") {
                        DatePicker(
                            "上班时间",
                            selection: workdayStartBinding,
                            displayedComponents: .hourAndMinute
                        )
                        .labelsHidden()
                        .accessibilityIdentifier("settings-workday-start")
                    }
                    FormRow(title: "下班时间") {
                        DatePicker(
                            "下班时间",
                            selection: workdayEndBinding,
                            displayedComponents: .hourAndMinute
                        )
                        .labelsHidden()
                        .accessibilityIdentifier("settings-workday-end")
                    }
                    Divider()
                    customLocationsContent
                    Divider()
                    FormRow(title: "默认类型") {
                        Picker("默认类型", selection: eventTypeBinding) {
                            ForEach(SettingsEventType.allCases) { option in
                                Text(option.title).tag(option.rawValue)
                            }
                        }
                        .pickerStyle(.menu)
                        .labelsHidden()
                        .accessibilityIdentifier("settings-default-event-type")
                    }
                    priorityContent
                    Divider()
                    reminderOffsetsContent
                }
            }
        }
    }

    private var workdayStartBinding: Binding<Date> {
        timeBinding(\.workdayStart)
    }

    private var workdayEndBinding: Binding<Date> {
        timeBinding(\.workdayEnd)
    }

    private func timeBinding(_ keyPath: WritableKeyPath<AppSettings, String>) -> Binding<Date> {
        Binding(
            get: { SettingsTime.date(from: model.settings[keyPath: keyPath]) },
            set: { newValue in
                let text = SettingsTime.string(from: newValue)
                Task { await model.updateSettings { $0[keyPath: keyPath] = text } }
            }
        )
    }

    private var eventTypeBinding: Binding<String> {
        Binding(
            get: { model.settings.defaultEventType },
            set: { newValue in
                Task { await model.updateSettings { $0.defaultEventType = newValue } }
            }
        )
    }

    private var priorityBinding: Binding<Double> {
        Binding(
            get: { Double(model.settings.defaultPriority) },
            set: { newValue in
                let level = Int(newValue.rounded())
                Task { await model.updateSettings { $0.defaultPriority = level } }
            }
        )
    }

    private var priorityContent: some View {
        VStack(alignment: .leading, spacing: Spacing.xs) {
            HStack {
                Text("默认优先级")
                    .appTextStyle(.body)
                    .foregroundStyle(AppColor.textPrimary)
                Spacer()
                PriorityBadge(level: model.settings.defaultPriority)
            }
            Slider(value: priorityBinding, in: 1...20, step: 1)
                .accessibilityIdentifier("settings-default-priority")
        }
    }

    @ViewBuilder
    private var customLocationsContent: some View {
        VStack(alignment: .leading, spacing: Spacing.xs) {
            Text("自定义地点")
                .appTextStyle(.body)
                .foregroundStyle(AppColor.textPrimary)
            Text("本机规则解析会优先识别这些地点。")
                .appTextStyle(.footnote)
                .foregroundStyle(AppColor.textSecondary)
            if model.settings.customLocations.isEmpty {
                Text("还没有自定义地点。")
                    .appTextStyle(.footnote)
                    .foregroundStyle(AppColor.textTertiary)
            } else {
                ForEach(model.settings.customLocations, id: \.self) { location in
                    HStack(spacing: Spacing.xs) {
                        Text(location)
                            .appTextStyle(.body)
                            .frame(maxWidth: .infinity, alignment: .leading)
                        Button {
                            removeLocation(location)
                        } label: {
                            Image(systemName: "minus.circle.fill")
                                .foregroundStyle(AppColor.red)
                                .frame(
                                    minWidth: TouchTarget.minimum,
                                    minHeight: TouchTarget.minimum
                                )
                        }
                        .buttonStyle(.plain)
                        .accessibilityLabel(Text("删除地点 \(location)"))
                        .accessibilityIdentifier("settings-location-remove-\(location)")
                    }
                }
            }
            HStack(spacing: Spacing.xs) {
                TextField("添加地点", text: $settingsModel.newLocationInput)
                    .textInputAutocapitalization(.never)
                    .autocorrectionDisabled()
                    .padding(.horizontal, Spacing.sm)
                    .frame(minHeight: ControlHeight.input)
                    .background(
                        AppColor.tertiaryBackground,
                        in: RoundedRectangle(cornerRadius: Radius.input, style: .continuous)
                    )
                    .accessibilityIdentifier("settings-location-field")
                Button {
                    addLocation()
                } label: {
                    Text("添加")
                        .appTextStyle(.subheadline)
                        .foregroundStyle(AppColor.accent)
                        .padding(.horizontal, Spacing.sm)
                        .frame(minHeight: TouchTarget.minimum)
                }
                .buttonStyle(.plain)
                .accessibilityIdentifier("settings-location-add")
            }
        }
    }

    @ViewBuilder
    private var reminderOffsetsContent: some View {
        VStack(alignment: .leading, spacing: Spacing.xs) {
            Text("提醒提前量")
                .appTextStyle(.body)
                .foregroundStyle(AppColor.textPrimary)
            Text("可多选，新建日程时默认使用。")
                .appTextStyle(.footnote)
                .foregroundStyle(AppColor.textSecondary)
            LazyVGrid(
                columns: [GridItem(.adaptive(minimum: 96), spacing: Spacing.xs)],
                alignment: .leading,
                spacing: Spacing.xs
            ) {
                ForEach(NotificationPlanner.allowedOffsets, id: \.self) { minutes in
                    Button {
                        toggleReminderOffset(minutes)
                    } label: {
                        TagChip(
                            text: SettingsCopy.reminderOffsetLabel(minutes),
                            selected: model.settings.reminderOffsetsMinutes.contains(minutes)
                        )
                        .frame(maxWidth: .infinity, minHeight: TouchTarget.minimum)
                    }
                    .buttonStyle(.plain)
                    .accessibilityIdentifier("settings-reminder-offset-\(minutes)")
                }
            }
        }
    }

    private func addLocation() {
        let value = settingsModel.newLocationInput.trimmingCharacters(in: .whitespacesAndNewlines)
        guard !value.isEmpty else { return }
        settingsModel.newLocationInput = ""
        guard !model.settings.customLocations.contains(value) else { return }
        Task {
            await model.updateSettings { $0.customLocations.append(value) }
        }
    }

    private func removeLocation(_ value: String) {
        Task {
            await model.updateSettings { settings in
                settings.customLocations.removeAll { $0 == value }
            }
        }
    }

    private func toggleReminderOffset(_ minutes: Int) {
        Task {
            await model.updateSettings { settings in
                if let index = settings.reminderOffsetsMinutes.firstIndex(of: minutes) {
                    settings.reminderOffsetsMinutes.remove(at: index)
                } else {
                    settings.reminderOffsetsMinutes.append(minutes)
                    settings.reminderOffsetsMinutes.sort()
                }
            }
        }
    }
}
