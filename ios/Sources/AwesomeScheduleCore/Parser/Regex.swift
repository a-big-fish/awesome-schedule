import Foundation

/// A small NSRegularExpression wrapper that reports offsets in Unicode scalars,
/// matching the Python `re` offsets used by the reference parser.
struct Regex {
    let expression: NSRegularExpression

    init(_ pattern: String, options: NSRegularExpression.Options = []) {
        // Patterns are authored in this module; a failure is a programming error.
        expression = try! NSRegularExpression(pattern: pattern, options: options)
    }

    func matches(in text: String) -> [Match] {
        let range = NSRange(text.startIndex..<text.endIndex, in: text)
        return expression.matches(in: text, options: [], range: range).map { makeMatch($0, in: text) }
    }

    func firstMatch(in text: String, from: Int = 0, to: Int? = nil) -> Match? {
        guard let range = nsRange(in: text, from: from, to: to) else { return nil }
        guard let result = expression.firstMatch(in: text, options: [], range: range) else { return nil }
        return makeMatch(result, in: text)
    }

    func fullMatch(in text: String, from: Int = 0, to: Int? = nil) -> Match? {
        guard let match = firstMatch(in: text, from: from, to: to) else { return nil }
        let end = to ?? text.unicodeScalars.count
        return match.start == from && match.end == end ? match : nil
    }

    func search(_ text: String) -> Bool {
        firstMatch(in: text) != nil
    }

    private func nsRange(in text: String, from: Int, to: Int?) -> NSRange? {
        let scalars = text.unicodeScalars
        let end = to ?? scalars.count
        guard from >= 0, end >= from, end <= scalars.count else { return nil }
        let startIndex = scalars.index(scalars.startIndex, offsetBy: from)
        let endIndex = scalars.index(scalars.startIndex, offsetBy: end)
        return NSRange(startIndex..<endIndex, in: text)
    }

    private func makeMatch(_ result: NSTextCheckingResult, in text: String) -> Match {
        var groups: [String?] = []
        var ranges: [(Int, Int)?] = []
        for index in 0..<result.numberOfRanges {
            let range = result.range(at: index)
            if range.location == NSNotFound {
                groups.append(nil)
                ranges.append(nil)
            } else if let swiftRange = Range(range, in: text) {
                groups.append(String(text[swiftRange]))
                ranges.append((
                    scalarOffset(swiftRange.lowerBound, in: text),
                    scalarOffset(swiftRange.upperBound, in: text)
                ))
            } else {
                groups.append(nil)
                ranges.append(nil)
            }
        }
        let full = ranges.first ?? nil
        return Match(
            text: text,
            start: full?.0 ?? 0,
            end: full?.1 ?? 0,
            groups: groups,
            groupRanges: ranges
        )
    }
}

struct Match {
    let text: String
    let start: Int
    let end: Int
    let groups: [String?]
    let groupRanges: [(Int, Int)?]

    var value: String { groups.first.flatMap { $0 } ?? "" }

    func group(_ index: Int) -> String? {
        guard index < groups.count else { return nil }
        return groups[index]
    }

    func groupRange(_ index: Int) -> (Int, Int)? {
        guard index < groupRanges.count else { return nil }
        return groupRanges[index]
    }

    var span: Span { Span(start: start, end: end) }
}

func scalarOffset(_ index: String.Index, in text: String) -> Int {
    text.unicodeScalars.distance(from: text.unicodeScalars.startIndex, to: index)
}

func scalarIndex(_ offset: Int, in text: String) -> String.Index {
    text.unicodeScalars.index(text.unicodeScalars.startIndex, offsetBy: offset)
}

func scalarSubstring(_ text: String, _ start: Int, _ end: Int) -> String {
    guard start >= 0, end >= start, end <= text.unicodeScalars.count else { return "" }
    let lower = scalarIndex(start, in: text)
    let upper = scalarIndex(end, in: text)
    return String(text[lower..<upper])
}

func scalarCount(_ text: String) -> Int {
    text.unicodeScalars.count
}
