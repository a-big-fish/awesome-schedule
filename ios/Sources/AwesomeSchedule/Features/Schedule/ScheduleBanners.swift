import SwiftUI

/// Sync banners above the day timeline: session expiry, offline, sync failure
/// and the pending-operation count (PRD §8.4).
struct ScheduleBannersView: View {
    @Environment(AppModel.self) private var model

    var body: some View {
        if model.sessionExpired || !model.isOnline || hasSyncFailure || model.pendingCount > 0 {
            VStack(spacing: Spacing.xs) {
                if model.sessionExpired {
                    sessionExpiredBanner
                }
                if !model.isOnline {
                    OfflineBanner(accessibilityIdentifier: "schedule-offline-banner")
                }
                if case .failed(let message) = model.syncState {
                    ErrorBanner(
                        message: message,
                        retry: { retrySync() },
                        accessibilityIdentifier: "schedule-error-banner"
                    )
                }
                if model.pendingCount > 0 {
                    pendingBadge
                }
            }
            .padding(.horizontal, Spacing.md)
            .padding(.bottom, Spacing.xs)
        }
    }

    private var hasSyncFailure: Bool {
        if case .failed = model.syncState { return true }
        return false
    }

    private var sessionExpiredBanner: some View {
        HStack(alignment: .center, spacing: Spacing.sm) {
            Image(systemName: "person.crop.circle.badge.exclamationmark")
                .foregroundStyle(AppColor.orange)
                .accessibilityHidden(true)
            Text("登录已过期，请到「我的」重新登录。")
                .appTextStyle(.footnote)
                .foregroundStyle(AppColor.textPrimary)
                .frame(maxWidth: .infinity, alignment: .leading)
        }
        .padding(.horizontal, Spacing.md)
        .padding(.vertical, Spacing.sm)
        .background(
            AppColor.orange.opacity(0.15),
            in: RoundedRectangle(cornerRadius: Radius.input, style: .continuous)
        )
        .accessibilityElement(children: .combine)
        .accessibilityIdentifier("schedule-session-expired")
    }

    private var pendingBadge: some View {
        HStack(spacing: Spacing.xs) {
            Image(systemName: "arrow.triangle.2.circlepath")
                .foregroundStyle(AppColor.accent)
                .accessibilityHidden(true)
            Text("\(model.pendingCount) 条更改待同步")
                .appTextStyle(.footnote)
                .foregroundStyle(AppColor.textPrimary)
            Spacer(minLength: 0)
        }
        .padding(.horizontal, Spacing.md)
        .padding(.vertical, Spacing.xs)
        .background(
            AppColor.accentTint,
            in: RoundedRectangle(cornerRadius: Radius.input, style: .continuous)
        )
        .accessibilityElement(children: .combine)
        .accessibilityIdentifier("schedule-pending-badge")
    }

    private func retrySync() {
        Task { await model.retrySync() }
    }
}
