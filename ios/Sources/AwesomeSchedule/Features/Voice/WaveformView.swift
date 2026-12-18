import SwiftUI

/// Rolling level history rendered as a row of bars. The bars are decorative:
/// the view exposes one accessibility element with a label and a percentage.
struct WaveformView: View {
    private let level: Float
    private let barCount: Int
    @Environment(\.accessibilityReduceMotion) private var reduceMotion
    @State private var history: [Float]

    init(level: Float, barCount: Int = 24) {
        let clamped = min(max(level, 0), 1)
        let count = max(1, barCount)
        self.level = clamped
        self.barCount = count
        _history = State(initialValue: Array(repeating: clamped, count: count))
    }

    var body: some View {
        HStack(alignment: .center, spacing: 2) {
            ForEach(history.indices, id: \.self) { index in
                Capsule()
                    .fill(AppColor.accent)
                    .frame(maxWidth: .infinity)
                    .frame(height: barHeight(history[index]))
            }
        }
        .frame(height: 44)
        .animation(reduceMotion ? nil : Motion.follow, value: history)
        .onChange(of: level) { _, newValue in
            var next = history
            if !next.isEmpty { next.removeFirst() }
            next.append(min(max(newValue, 0), 1))
            history = next
        }
        .accessibilityElement(children: .ignore)
        .accessibilityLabel(Text("录音音量"))
        .accessibilityValue(Text("\(Int((level * 100).rounded()))%"))
    }

    private func barHeight(_ value: Float) -> CGFloat {
        let clamped = CGFloat(min(max(value, 0), 1))
        return max(3, clamped * 44)
    }
}

#Preview("WaveformView") {
    VStack(spacing: Spacing.md) {
        WaveformView(level: 0.2)
        WaveformView(level: 0.6)
        WaveformView(level: 1)
    }
    .padding()
    .background(AppColor.groupedBackground)
}
