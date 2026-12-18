import Foundation

// Deterministic port of `app/service/schedule_nlp/normalization.py`.
//
// Every offset in this file is a Unicode scalar offset, matching the Python
// `re` offsets that the reference parser reports. `Normalized` keeps a
// reversible map from normalized scalars back to the raw input so that
// homophone corrections can be reported against the original text.

// MARK: - Patterns

private let periodPattern = "上午|下午|早上|早晨|凌晨|中午|傍晚|晚上|夜里"

// Groups: 1 = the homophone that is replaced.
private let timeTypoPattern = Regex(
    #"(?:\#(periodPattern)|[点时分半刻]\s*[到至~–—-])\s*(吧)(?=[点时])"#
)
// Groups: 1 = the homophone that is replaced.
private let roomTypoPattern = Regex(#"(?:楼|层)的?\s*[A-Za-z][A-Za-z0-9-]*\s*(会是)(?=\s*开会)"#)

// MARK: - Normalized

/// Normalized text plus the map back to the raw input.
struct Normalized {
    let raw: String
    let text: String
    let offsets: [Int]
    let corrections: [ParseCorrection]

    /// Maps a span in `text` to the raw input.
    func originalSpan(_ span: Span) -> Span {
        Span(start: offsets[span.start], end: offsets[span.end - 1] + 1)
    }

    /// Raw text covered by a normalized span.
    func originalValue(_ span: Span) -> String {
        let rawSpan = originalSpan(span)
        return scalarSubstring(raw, rawSpan.start, rawSpan.end)
    }

    /// Raw text covered by a normalized span with homophone corrections applied.
    func correctedValue(_ span: Span) -> String {
        let rawSpan = originalSpan(span)
        var result = scalarSubstring(raw, rawSpan.start, rawSpan.end)
        for edit in corrections.reversed() {
            guard rawSpan.start <= edit.startOffset, edit.endOffset <= rawSpan.end else { continue }
            let left = edit.startOffset - rawSpan.start
            let right = edit.endOffset - rawSpan.start
            result = scalarSubstring(result, 0, left)
                + edit.replacement
                + scalarSubstring(result, right, scalarCount(result))
        }
        return result
    }
}

// MARK: - Normalization

private struct Edit {
    let start: Int
    let end: Int
    let correction: ParseCorrection
}

func normalize(_ raw: String) -> Normalized {
    var parts: [String] = []
    var offsets: [Int] = []
    for (index, scalar) in raw.unicodeScalars.enumerated() {
        // Full-width input shares the usual numeric grammar. Preserve other title characters.
        let item: String
        if (0xFF01...0xFF5E).contains(scalar.value) || scalar.value == 0x3000 {
            item = String(scalar).precomposedStringWithCompatibilityMapping
        } else {
            item = String(scalar)
        }
        parts.append(item)
        offsets.append(contentsOf: [Int](repeating: index, count: item.unicodeScalars.count))
    }
    var text = parts.joined()
    var edits: [Edit] = []
    for (pattern, replacement, reason) in [
        (timeTypoPattern, "八", "time_homophone"),
        (roomTypoPattern, "会议室", "room_homophone"),
    ] {
        for match in pattern.matches(in: text) {
            guard let range = match.groupRange(1) else { continue }
            let start = range.0
            let end = range.1
            let left = offsets[start]
            let right = offsets[end - 1] + 1
            edits.append(Edit(
                start: start,
                end: end,
                correction: ParseCorrection(
                    startOffset: left,
                    endOffset: right,
                    original: scalarSubstring(raw, left, right),
                    replacement: replacement,
                    reason: reason
                )
            ))
        }
    }
    for edit in edits.sorted(by: { ($0.start, $0.end) > ($1.start, $1.end) }) {
        text = scalarSubstring(text, 0, edit.start)
            + edit.correction.replacement
            + scalarSubstring(text, edit.end, scalarCount(text))
        let replacementCount = edit.correction.replacement.unicodeScalars.count
        offsets.replaceSubrange(
            edit.start..<edit.end,
            with: [Int](repeating: edit.correction.startOffset, count: replacementCount - 1)
                + [edit.correction.endOffset - 1]
        )
    }
    return Normalized(
        raw: raw,
        text: text,
        offsets: offsets,
        corrections: edits
            .map { $0.correction }
            .sorted { ($0.startOffset, $0.endOffset) < ($1.startOffset, $1.endOffset) }
    )
}
