import Foundation
import SwiftUI

/// Sheet shown after a diagnostics export. The file is shared through the
/// system Share Sheet; the app never uploads it on its own.
struct DiagnosticsView: View {
    let url: URL
    @Environment(\.dismiss) private var dismiss

    var body: some View {
        NavigationStack {
            VStack(alignment: .leading, spacing: Spacing.md) {
                Text("诊断文件已生成")
                    .appTextStyle(.headline)
                    .foregroundStyle(AppColor.textPrimary)
                Text("文件不包含账号、日程原文、密钥、Cookie 或音频。")
                    .appTextStyle(.footnote)
                    .foregroundStyle(AppColor.textSecondary)
                    .fixedSize(horizontal: false, vertical: true)
                Text(url.lastPathComponent)
                    .appTextStyle(.footnote)
                    .foregroundStyle(AppColor.textTertiary)
                    .lineLimit(2)
                    .truncationMode(.middle)
                    .accessibilityIdentifier("diagnostics-file-name")
                ShareLink(item: url) {
                    Label("分享诊断文件", systemImage: "square.and.arrow.up")
                        .appTextStyle(.headline)
                        .frame(maxWidth: .infinity, minHeight: ControlHeight.button)
                }
                .accessibilityIdentifier("diagnostics-share")
                SecondaryButton(
                    title: "完成",
                    accessibilityIdentifier: "diagnostics-done"
                ) {
                    dismiss()
                }
            }
            .padding(Spacing.md)
            .navigationTitle("导出诊断")
            .navigationBarTitleDisplayMode(.inline)
        }
        .presentationDetents([.medium])
        .presentationDragIndicator(.visible)
    }
}

#Preview("DiagnosticsView") {
    DiagnosticsView(url: URL(fileURLWithPath: "/tmp/diagnostics.zip"))
}
