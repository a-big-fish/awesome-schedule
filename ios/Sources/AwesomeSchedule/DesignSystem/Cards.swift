import SwiftUI

/// Rounded surface for grouped content: 16pt radius, 16pt padding, card shadow.
struct Card<Content: View>: View {
    private let fill: Color
    private let padding: CGFloat
    private let content: () -> Content

    init(
        fill: Color = AppColor.secondaryBackground,
        padding: CGFloat = Spacing.md,
        @ViewBuilder content: @escaping () -> Content
    ) {
        self.fill = fill
        self.padding = padding
        self.content = content
    }

    var body: some View {
        content()
            .frame(maxWidth: .infinity, alignment: .leading)
            .padding(padding)
            .background(fill, in: RoundedRectangle(cornerRadius: Radius.card, style: .continuous))
            .appShadow(Shadow.card)
    }
}

/// Section title with an optional supporting line.
struct SectionHeader: View {
    private let title: String
    private let subtitle: String?

    init(title: String, subtitle: String? = nil) {
        self.title = title
        self.subtitle = subtitle
    }

    var body: some View {
        VStack(alignment: .leading, spacing: Spacing.xxs) {
            Text(title)
                .appTextStyle(.title3)
                .foregroundStyle(AppColor.textPrimary)
            if let subtitle {
                Text(subtitle)
                    .appTextStyle(.footnote)
                    .foregroundStyle(AppColor.textSecondary)
            }
        }
        .frame(maxWidth: .infinity, alignment: .leading)
        .accessibilityElement(children: .combine)
        .accessibilityAddTraits(.isHeader)
    }
}

/// Label + control row. Stacks vertically at accessibility text sizes.
struct FormRow<Content: View>: View {
    private let title: String
    private let content: () -> Content

    @Environment(\.dynamicTypeSize) private var dynamicTypeSize

    init(title: String, @ViewBuilder content: @escaping () -> Content) {
        self.title = title
        self.content = content
    }

    var body: some View {
        Group {
            if dynamicTypeSize.isAccessibilitySize {
                VStack(alignment: .leading, spacing: Spacing.xs) {
                    titleText
                    content()
                }
            } else {
                HStack(alignment: .firstTextBaseline, spacing: Spacing.sm) {
                    titleText
                    Spacer(minLength: Spacing.xs)
                    content()
                }
            }
        }
        .frame(minHeight: ControlHeight.settingsRow)
    }

    private var titleText: some View {
        Text(title)
            .appTextStyle(.body)
            .foregroundStyle(AppColor.textPrimary)
    }
}

#Preview("Card") {
    ScrollView {
        VStack(alignment: .leading, spacing: Spacing.md) {
            SectionHeader(title: "今天", subtitle: "3 条日程")
            Card {
                VStack(alignment: .leading, spacing: Spacing.xs) {
                    Text("产品评审")
                        .appTextStyle(.headline)
                    Text("14:00 – 15:00 · 会议室 A")
                        .appTextStyle(.footnote)
                        .foregroundStyle(AppColor.textSecondary)
                }
            }
            Card {
                FormRow(title: "提醒") {
                    Text("提前 10 分钟")
                        .appTextStyle(.body)
                        .foregroundStyle(AppColor.textSecondary)
                }
            }
        }
        .padding()
    }
    .background(AppColor.groupedBackground)
}
