import Foundation
import SwiftUI

/// Login sheet. Credentials are passed straight to `AppModel.login` and are
/// never logged or stored by the view.
struct LoginView: View {
    @Environment(AppModel.self) private var model
    @Environment(\.dismiss) private var dismiss
    @State private var identifier = ""
    @State private var password = ""
    @State private var isSubmitting = false
    @State private var errorMessage: String?

    var body: some View {
        NavigationStack {
            ScrollView {
                VStack(alignment: .leading, spacing: Spacing.md) {
                    Text("登录后可跨端同步日程，并使用云端语音与解析。")
                        .appTextStyle(.footnote)
                        .foregroundStyle(AppColor.textSecondary)
                    field(title: "账号") {
                        TextField("邮箱或账号", text: $identifier)
                            .textContentType(.username)
                            .textInputAutocapitalization(.never)
                            .autocorrectionDisabled()
                            .accessibilityIdentifier("login-identifier")
                    }
                    field(title: "密码") {
                        SecureField("密码", text: $password)
                            .textContentType(.password)
                            .accessibilityIdentifier("login-password")
                    }
                    if let errorMessage {
                        ErrorBanner(
                            message: errorMessage,
                            accessibilityIdentifier: "login-error"
                        )
                    }
                    PrimaryButton(
                        title: "登录",
                        systemImage: "arrow.right.circle",
                        isLoading: isSubmitting,
                        accessibilityIdentifier: "login-submit"
                    ) {
                        submit()
                    }
                    .disabled(!canSubmit)
                }
                .padding(Spacing.md)
            }
            .background(AppColor.groupedBackground)
            .navigationTitle("登录")
            .navigationBarTitleDisplayMode(.inline)
            .toolbar {
                ToolbarItem(placement: .cancellationAction) {
                    Button("取消") { dismiss() }
                        .accessibilityIdentifier("login-cancel")
                }
            }
        }
        .presentationDetents([.medium, .large])
        .presentationDragIndicator(.visible)
    }

    private var canSubmit: Bool {
        !identifier.trimmingCharacters(in: .whitespacesAndNewlines).isEmpty && !password.isEmpty
    }

    private func field<Content: View>(
        title: String,
        @ViewBuilder content: () -> Content
    ) -> some View {
        VStack(alignment: .leading, spacing: Spacing.xs) {
            Text(title)
                .appTextStyle(.subheadline)
                .foregroundStyle(AppColor.textSecondary)
            content()
                .padding(.horizontal, Spacing.sm)
                .frame(minHeight: ControlHeight.input)
                .background(
                    AppColor.tertiaryBackground,
                    in: RoundedRectangle(cornerRadius: Radius.input, style: .continuous)
                )
        }
    }

    private func submit() {
        guard !isSubmitting, canSubmit else { return }
        let trimmed = identifier.trimmingCharacters(in: .whitespacesAndNewlines)
        isSubmitting = true
        errorMessage = nil
        Task {
            do {
                try await model.login(identifier: trimmed, password: password)
                isSubmitting = false
                dismiss()
            } catch {
                isSubmitting = false
                errorMessage = LoginErrorCopy.message(for: error)
            }
        }
    }
}

#Preview("LoginView") {
    LoginView()
        .environment(AppModel(dependencies: Dependencies.make()))
}
