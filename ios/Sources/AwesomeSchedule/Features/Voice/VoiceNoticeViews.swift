import SwiftUI

/// Inline notice with an icon, used for fallback reasons and parse hints.
struct VoiceNoteBanner: View {
    let text: String
    let systemImage: String
    let tint: Color

    var body: some View {
        HStack(alignment: .firstTextBaseline, spacing: Spacing.xs) {
            Image(systemName: systemImage)
                .foregroundStyle(tint)
                .accessibilityHidden(true)
            Text(text)
                .appTextStyle(.footnote)
                .foregroundStyle(AppColor.textPrimary)
                .frame(maxWidth: .infinity, alignment: .leading)
        }
        .padding(Spacing.sm)
        .background(
            tint.opacity(0.12),
            in: RoundedRectangle(cornerRadius: Radius.input, style: .continuous)
        )
        .accessibilityElement(children: .combine)
    }
}

/// Card listing parse issues, assumptions or warnings.
struct VoiceIssueCard: View {
    let title: String
    let items: [String]
    let systemImage: String
    let tint: Color

    var body: some View {
        Card {
            VStack(alignment: .leading, spacing: Spacing.xs) {
                SectionHeader(title: title)
                ForEach(items, id: \.self) { item in
                    HStack(alignment: .firstTextBaseline, spacing: Spacing.xs) {
                        Image(systemName: systemImage)
                            .foregroundStyle(tint)
                            .accessibilityHidden(true)
                        Text(item)
                            .appTextStyle(.footnote)
                            .foregroundStyle(AppColor.textPrimary)
                            .frame(maxWidth: .infinity, alignment: .leading)
                    }
                }
            }
        }
    }
}
