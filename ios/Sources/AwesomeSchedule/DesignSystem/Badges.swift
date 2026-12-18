import SwiftUI
import AwesomeScheduleCore

/// Priority badge showing the 1–20 level in the shared priority scale.
struct PriorityBadge: View {
    private let level: Int

    init(level: Int) {
        self.level = level
    }

    var body: some View {
        Text("\(CalendarPriority.clamp(level))")
            .appTextStyle(.caption)
            .monospacedDigit()
            .foregroundStyle(AppColor.priorityTitle(level))
            .padding(.horizontal, Spacing.xs)
            .padding(.vertical, Spacing.xxs)
            .frame(minWidth: TouchTarget.compact, minHeight: TouchTarget.compact)
            .background(
                AppColor.priorityFill(level),
                in: RoundedRectangle(cornerRadius: Radius.chip, style: .continuous)
            )
            .overlay(
                RoundedRectangle(cornerRadius: Radius.chip, style: .continuous)
                    .strokeBorder(AppColor.priorityAccent(level), lineWidth: 1)
            )
            .accessibilityElement(children: .ignore)
            .accessibilityLabel(Text("优先级 \(CalendarPriority.clamp(level))"))
    }
}

/// Selectable tag chip. Display-only: wrap it in a `Button` and give the
/// button a 44pt hit area when it needs to be tappable.
struct TagChip: View {
    private let text: String
    private let selected: Bool

    init(text: String, selected: Bool = false) {
        self.text = text
        self.selected = selected
    }

    var body: some View {
        HStack(spacing: Spacing.xxs) {
            if selected {
                Image(systemName: "checkmark")
                    .font(.system(.caption2, weight: .semibold))
                    .accessibilityHidden(true)
            }
            Text(text)
                .appTextStyle(.footnote)
        }
        .foregroundStyle(AppColor.textPrimary)
        .padding(.horizontal, Spacing.sm)
        .padding(.vertical, Spacing.xxs)
        .frame(minHeight: TouchTarget.compact)
        .background(
            selected ? AppColor.accentTint : AppColor.tertiaryBackground,
            in: RoundedRectangle(cornerRadius: Radius.chip, style: .continuous)
        )
        .overlay(
            RoundedRectangle(cornerRadius: Radius.chip, style: .continuous)
                .strokeBorder(selected ? AppColor.accent : AppColor.separator, lineWidth: 1)
        )
        .accessibilityElement(children: .combine)
        .accessibilityAddTraits(selected ? .isSelected : [])
    }
}

#Preview("PriorityBadge") {
    LazyVGrid(columns: [GridItem(.adaptive(minimum: 44))], spacing: Spacing.xs) {
        ForEach(1...20, id: \.self) { level in
            PriorityBadge(level: level)
        }
    }
    .padding()
}

#Preview("TagChip") {
    HStack(spacing: Spacing.xs) {
        TagChip(text: "工作")
        TagChip(text: "面试", selected: true)
    }
    .padding()
}
