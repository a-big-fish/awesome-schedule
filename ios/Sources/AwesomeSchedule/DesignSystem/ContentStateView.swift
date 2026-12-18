import SwiftUI

/// The five states every async or list screen must handle (PRD §5.5.4).
enum ContentState: Equatable, Sendable {
    case loading
    case empty
    case failed(String)
    case offline
    case loaded
}

/// Renders the matching state view and falls through to `content` when loaded.
struct ContentStateView<Content: View>: View {
    private let state: ContentState
    private let emptyTitle: String
    private let emptyMessage: String?
    private let emptySystemImage: String
    private let failedTitle: String
    private let offlineTitle: String
    private let offlineMessage: String
    private let retry: (() -> Void)?
    private let contentStateIdentifier: String
    private let content: () -> Content

    init(
        state: ContentState,
        emptyTitle: String = "暂无内容",
        emptyMessage: String? = nil,
        emptySystemImage: String = "tray",
        failedTitle: String = "加载失败",
        offlineTitle: String = "当前离线",
        offlineMessage: String = "请检查网络连接后重试。",
        retry: (() -> Void)? = nil,
        contentStateIdentifier: String = "contentState",
        @ViewBuilder content: @escaping () -> Content
    ) {
        self.state = state
        self.emptyTitle = emptyTitle
        self.emptyMessage = emptyMessage
        self.emptySystemImage = emptySystemImage
        self.failedTitle = failedTitle
        self.offlineTitle = offlineTitle
        self.offlineMessage = offlineMessage
        self.retry = retry
        self.contentStateIdentifier = contentStateIdentifier
        self.content = content
    }

    var body: some View {
        Group {
            switch state {
            case .loading:
                loadingView
            case .empty:
                emptyView
            case .failed(let message):
                failedView(message: message)
            case .offline:
                offlineView
            case .loaded:
                content()
            }
        }
    }

    private var loadingView: some View {
        ProgressView()
            .controlSize(.regular)
            .frame(maxWidth: .infinity, maxHeight: .infinity)
            .accessibilityLabel(Text("加载中"))
            .accessibilityIdentifier("\(contentStateIdentifier).loading")
    }

    private var emptyView: some View {
        ContentUnavailableView {
            Label(emptyTitle, systemImage: emptySystemImage)
        } description: {
            if let emptyMessage {
                Text(emptyMessage)
            }
        }
        .accessibilityIdentifier("\(contentStateIdentifier).empty")
    }

    private func failedView(message: String) -> some View {
        ContentUnavailableView {
            Label(failedTitle, systemImage: "exclamationmark.triangle")
        } description: {
            Text(message)
        } actions: {
            retryButton
        }
        .accessibilityIdentifier("\(contentStateIdentifier).failed")
    }

    private var offlineView: some View {
        ContentUnavailableView {
            Label(offlineTitle, systemImage: "wifi.slash")
        } description: {
            Text(offlineMessage)
        } actions: {
            retryButton
        }
        .accessibilityIdentifier("\(contentStateIdentifier).offline")
    }

    @ViewBuilder
    private var retryButton: some View {
        if let retry {
            Button("重试", action: retry)
                .buttonStyle(.bordered)
                .controlSize(.large)
                .tint(AppColor.accent)
                .accessibilityIdentifier("\(contentStateIdentifier).retry")
        }
    }
}

#Preview("ContentStateView · loading") {
    ContentStateView(state: .loading) { EmptyView() }
}

#Preview("ContentStateView · empty") {
    ContentStateView(
        state: .empty,
        emptyTitle: "还没有日程",
        emptyMessage: "点按 + 新建第一条日程。",
        emptySystemImage: "calendar.badge.plus"
    ) { EmptyView() }
}

#Preview("ContentStateView · failed") {
    ContentStateView(
        state: .failed("无法连接到服务器，请稍后重试。"),
        retry: {}
    ) { EmptyView() }
}

#Preview("ContentStateView · offline") {
    ContentStateView(state: .offline, retry: {}) { EmptyView() }
}

#Preview("ContentStateView · loaded") {
    ContentStateView(state: .loaded) {
        List {
            Text("日程内容")
        }
    }
}
