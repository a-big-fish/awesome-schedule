import SwiftUI

#Preview("Dynamic Type · AX5") {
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
            PrimaryButton(title: "保存日程", systemImage: "checkmark") {}
            SecondaryButton(title: "取消") {}
            HStack(spacing: Spacing.xs) {
                PriorityBadge(level: 12)
                TagChip(text: "面试", selected: true)
            }
            ToastView(message: "日程已保存", style: .success)
            ErrorBanner(message: "无法连接到服务器。", retry: {})
            OfflineBanner()
        }
        .padding()
    }
    .background(AppColor.groupedBackground)
    .environment(\.dynamicTypeSize, .accessibility5)
}

#Preview("Typography") {
    ScrollView {
        VStack(alignment: .leading, spacing: Spacing.sm) {
            ForEach(AppTextStyle.allCases, id: \.self) { style in
                Text(style.rawValue)
                    .appTextStyle(style)
            }
        }
        .padding()
    }
}
