import SwiftUI
import AwesomeScheduleCore

/// Priority slider with the five quick presets. Shared by the editor form.
struct EditorPriorityField: View {
    @Binding var priority: Int

    private static let presets = [1, 5, 10, 15, 20]

    var body: some View {
        VStack(alignment: .leading, spacing: Spacing.sm) {
            HStack(spacing: Spacing.sm) {
                Slider(
                    value: Binding(
                        get: { Double(priority) },
                        set: { priority = CalendarPriority.clamp(Int($0.rounded())) }
                    ),
                    in: 1...20,
                    step: 1
                )
                .accessibilityLabel(Text("优先级"))
                .accessibilityValue(Text("\(priority)"))
                .accessibilityIdentifier("event-editor-priority")
                PriorityBadge(level: priority)
            }
            HStack(spacing: Spacing.xs) {
                ForEach(Self.presets, id: \.self) { preset in
                    Button {
                        priority = preset
                    } label: {
                        TagChip(text: "\(preset)", selected: priority == preset)
                    }
                    .buttonStyle(.plain)
                    .frame(minHeight: TouchTarget.minimum)
                    .accessibilityLabel(Text("优先级 \(preset)"))
                    .accessibilityIdentifier("event-editor-priority-\(preset)")
                }
            }
        }
    }
}

/// Multi-select reminder offsets limited to `NotificationPlanner.allowedOffsets`.
struct EditorReminderField: View {
    @Binding var offsets: [Int]

    var body: some View {
        LazyVGrid(
            columns: [GridItem(.adaptive(minimum: 96), spacing: Spacing.xs)],
            alignment: .leading,
            spacing: Spacing.xs
        ) {
            ForEach(NotificationPlanner.allowedOffsets, id: \.self) { offset in
                Button {
                    toggle(offset)
                } label: {
                    TagChip(
                        text: ScheduleFormat.reminderLabel(offset),
                        selected: offsets.contains(offset)
                    )
                }
                .buttonStyle(.plain)
                .frame(minHeight: TouchTarget.minimum)
                .accessibilityLabel(Text(ScheduleFormat.reminderLabel(offset)))
                .accessibilityAddTraits(offsets.contains(offset) ? .isSelected : [])
                .accessibilityIdentifier("event-editor-reminder-\(offset)")
            }
        }
    }

    private func toggle(_ offset: Int) {
        if let index = offsets.firstIndex(of: offset) {
            offsets.remove(at: index)
        } else {
            offsets.append(offset)
            offsets.sort()
        }
    }
}

/// Optional reference links: title + URL rows with add and remove.
struct EditorReferenceLinksField: View {
    @Binding var links: [ReferenceLink]

    var body: some View {
        VStack(alignment: .leading, spacing: Spacing.sm) {
            ForEach(links.indices, id: \.self) { index in
                VStack(alignment: .leading, spacing: Spacing.xs) {
                    TextField("链接标题", text: linkBinding(index).title)
                        .accessibilityIdentifier("event-editor-link-title-\(index)")
                    TextField("https://", text: linkBinding(index).url)
                        .keyboardType(.URL)
                        .textInputAutocapitalization(.never)
                        .autocorrectionDisabled()
                        .accessibilityIdentifier("event-editor-link-url-\(index)")
                    Button("删除链接", role: .destructive) {
                        removeLink(at: index)
                    }
                    .accessibilityIdentifier("event-editor-link-remove-\(index)")
                }
            }
            Button {
                links.append(ReferenceLink(title: "", url: ""))
            } label: {
                Label("添加链接", systemImage: "plus")
            }
            .accessibilityIdentifier("event-editor-link-add")
        }
    }

    private func linkBinding(_ index: Int) -> Binding<ReferenceLink> {
        Binding(
            get: { links.indices.contains(index) ? links[index] : ReferenceLink(url: "") },
            set: { newValue in
                if links.indices.contains(index) {
                    links[index] = newValue
                }
            }
        )
    }

    private func removeLink(at index: Int) {
        guard links.indices.contains(index) else { return }
        links.remove(at: index)
    }
}
