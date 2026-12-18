import SwiftUI

/// Bottom navigation from PRD §2.5: 日程 / 添加 / 我的.
enum AppTab: Hashable {
    case schedule
    case voice
    case settings
}

struct RootView: View {
    @Environment(AppModel.self) private var model
    @Environment(\.accessibilityReduceMotion) private var reduceMotion
    @State private var selectedTab: AppTab = .schedule

    var body: some View {
        TabView(selection: $selectedTab) {
            ScheduleView()
                .tabItem { Label("日程", systemImage: "calendar") }
                .tag(AppTab.schedule)
                .accessibilityIdentifier("tab-schedule")

            QuickRecordView()
                .tabItem { Label("添加", systemImage: "mic.fill") }
                .tag(AppTab.voice)
                .accessibilityIdentifier("tab-voice")

            SettingsView()
                .tabItem { Label("我的", systemImage: "person.crop.circle") }
                .tag(AppTab.settings)
                .accessibilityIdentifier("tab-settings")
        }
        .accessibilityIdentifier("root-view")
        .overlay(alignment: .top) { toastOverlay }
        .animation(
            Motion.animation(Motion.emerge, reduceMotion: reduceMotion),
            value: model.toast
        )
        .onChange(of: model.pendingRoute) { _, newRoute in
            // ScheduleView consumes `pendingRoute`; the shell only makes sure
            // the schedule tab is the one on screen.
            if newRoute != nil {
                selectedTab = .schedule
            }
        }
    }

    @ViewBuilder
    private var toastOverlay: some View {
        if let toast = model.toast {
            ToastView(message: toast.text, style: toastViewStyle(toast.style))
                .onTapGesture { model.dismissToast() }
                .padding(.horizontal, Spacing.md)
                .padding(.top, Spacing.xs)
                .frame(maxWidth: .infinity, maxHeight: .infinity, alignment: .top)
                .transition(.move(edge: .top).combined(with: .opacity))
        }
    }

    /// Maps the model's toast style onto the design-system toast style.
    private func toastViewStyle(_ style: ToastStyle) -> ToastView.Style {
        switch style {
        case .success: .success
        case .error: .error
        case .info: .info
        }
    }
}

#Preview("RootView") {
    RootView()
        .environment(AppModel(dependencies: Dependencies.make()))
}
