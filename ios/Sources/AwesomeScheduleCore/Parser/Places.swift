import Foundation

// Deterministic port of `app/service/schedule_nlp/places.py`.
//
// Every offset in this file is a Unicode scalar offset, matching the Python
// `re` offsets that the reference parser reports.

// MARK: - Patterns

// Shared with `PlacesScoring.swift`; prefixed to stay clear of the other
// parser files that are ported in parallel.
private let placeNumberPattern = #"[一二两三四五六七八九十零〇\d]+"#

let placePunctuationPattern = Regex(#"[,，。.!！?？;；\n]"#)
let placeAddressPartPattern = Regex(
    #"\#(placeNumberPattern)(?:街|路|巷|号楼|号门|号|楼|层|栋)|[A-Za-z0-9]+(?:座|栋|号厅|室)"#
    + #"|[A-Za-z][A-Za-z0-9-]*\s*会议室|会议室(?:\s*[A-Za-z0-9-]+)?"#
)
let placeActionPattern = Regex(#"(?:\#(alternation(Lexicon.eventVerbs)))(?!中[心]|室|地点|地址)"#)
let placeSuffixPattern = Regex(#"(?:\#(alternation(Lexicon.placeSuffixes)))(?:\s*[A-Za-z0-9-]+)?$"#)
let placeVaguePattern = Regex(alternation(Lexicon.vaguePlaces))
let placeExplicitPrefixes: Set<String> = ["会议地点是", "地点是", "地点", "地址是", "地址", "位于"]

private let prefixPattern = Regex(alternation(Lexicon.placePrefixes))
private let fillerPattern = Regex(#"\s*(?:我(?:们)?)?\s*(?:需要|要|准备|想)?\s*"#)
private let gapPattern = Regex(#"[\s的·-]{0,3}"#)
private let trimCharacters: Set<String> = Set(" \t\r\n:：,，。；;、".map { String($0) })
private let introducerGuardCharacters = "正现还赶拿达找所实"
private let arrivalGuardCharacters = "达收看找接"
private let introducerGuardValues: Set<String> = ["在", "去", "到"]

// MARK: - Helpers

/// Escapes and joins vocabulary values, longest first, matching `_alternation`.
private func alternation(_ values: [String]) -> String {
    let ordered = Array(Set(values)).sorted { lhs, rhs in
        let left = scalarCount(lhs)
        let right = scalarCount(rhs)
        if left != right { return left > right }
        return lhs < rhs
    }
    return ordered.map { NSRegularExpression.escapedPattern(for: $0) }.joined(separator: "|")
}

/// Preserves first-seen order, matching `dict.fromkeys`.
private func uniquePreservingOrder(_ values: [String]) -> [String] {
    var seen = Set<String>()
    var result: [String] = []
    for value in values where seen.insert(value).inserted {
        result.append(value)
    }
    return result
}

private func scalarCharacter(_ text: String, _ offset: Int) -> String {
    scalarSubstring(text, offset, offset + 1)
}

private func containsScalar(_ text: String, _ value: String) -> Bool {
    guard value.unicodeScalars.count == 1, let scalar = value.unicodeScalars.first else { return false }
    return text.unicodeScalars.contains(scalar)
}

/// Strips `_TRIM` characters from both ends, matching `_trim`.
private func trim(_ text: String, _ start: Int, _ end: Int) -> Span {
    var start = start
    var end = end
    while start < end, trimCharacters.contains(scalarCharacter(text, start)) { start += 1 }
    while end > start, trimCharacters.contains(scalarCharacter(text, end - 1)) { end -= 1 }
    return Span(start: start, end: end)
}

// MARK: - Result types

struct PlaceResult {
    let chosen: ParseCandidate?
    let span: Span?
    let prefix: Span?
    let candidates: [ParseCandidate]
}

/// A candidate span plus the evidence gathered for it, matching `_Proposal`.
struct PlaceProposal {
    let span: Span
    var sources: Set<String> = []
    var boundPrefix: Span?
}

// MARK: - Extraction

func extractPlace(
    normalized: Normalized,
    timeSpans: [Span],
    custom: [String],
    config: ParserConfig,
    hints: [EntityHint]
) throws -> PlaceResult {
    let text = normalized.text
    let count = scalarCount(text)
    let names = uniquePreservingOrder(custom + Lexicon.placeNames)
    let exactNames = Set(names.map { $0.lowercased() })
    let customNames = Set(custom.map { $0.lowercased() })
    let words = Regex(alternation(names), options: [.caseInsensitive])
    let actions = placeActionPattern.matches(in: text)
    let punctuation = placePunctuationPattern.matches(in: text)
    let introducers = prefixPattern.matches(in: text)
    let wordMatches = words.matches(in: text)
    let address = placeAddressPartPattern.matches(in: text)

    var proposals: [PlaceProposal] = []
    var indexBySpan: [Span: Int] = [:]

    func add(_ span: Span, _ source: String, prefix: Span? = nil) {
        guard span.start >= 0, span.start < span.end, span.end <= count else { return }
        let index: Int
        if let existing = indexBySpan[span] {
            index = existing
        } else {
            index = proposals.count
            indexBySpan[span] = index
            proposals.append(PlaceProposal(span: span))
        }
        proposals[index].sources.insert(source)
        if let prefix = prefix {
            if let bound = proposals[index].boundPrefix {
                if prefix.start < bound.start { proposals[index].boundPrefix = prefix }
            } else {
                proposals[index].boundPrefix = prefix
            }
        }
    }

    var guardValues = Set<Int>([count])
    guardValues.formUnion(punctuation.map(\.start))
    guardValues.formUnion(timeSpans.map(\.start))
    guardValues.formUnion(actions.map(\.start))
    let guards = guardValues.sorted()

    for match in wordMatches {
        add(match.span, "dictionary")
    }
    for match in address {
        add(match.span, "address_structure")
    }
    for match in introducers {
        let prefix = match.span
        if timeSpans.contains(where: { prefix.overlaps($0) }) { continue }
        let value = match.value
        if introducerGuardValues.contains(value), match.start > 0,
           containsScalar(introducerGuardCharacters, scalarCharacter(text, match.start - 1)) {
            continue
        }
        if value == "到", match.start > 0,
           containsScalar(arrivalGuardCharacters, scalarCharacter(text, match.start - 1)) {
            continue
        }
        let end = guards.first(where: { $0 >= match.end }) ?? count
        let span = trim(text, match.end, end)
        if span.start == span.end { continue }
        add(span, "introducer", prefix: prefix)
    }

    var startValues = Set<Int>([0])
    startValues.formUnion(punctuation.map(\.end))
    startValues.formUnion(timeSpans.map(\.end))
    let starts = startValues.sorted()
    for verb in actions {
        let start = starts.last(where: { $0 <= verb.start }) ?? 0
        var span = trim(text, start, verb.start)
        var raw = scalarSubstring(text, span.start, span.end)
        if placeSuffixPattern.firstMatch(in: raw) != nil || exactNames.contains(raw.lowercased()) {
            let fillerEnd = fillerPattern.firstMatch(in: raw).map { $0.start == 0 ? $0.end : 0 } ?? 0
            span = Span(start: span.start + fillerEnd, end: span.end)
            raw = scalarSubstring(text, span.start, span.end)
            if !raw.isEmpty, !Lexicon.placePrefixes.contains(where: { raw.hasPrefix($0) }) {
                add(span, "event_boundary")
            }
        }
    }

    var atomSpans = Set<Span>()
    atomSpans.formUnion(wordMatches.map(\.span))
    atomSpans.formUnion(address.map(\.span))
    let atoms = atomSpans.sorted { lhs, rhs in
        if lhs.start != rhs.start { return lhs.start < rhs.start }
        return lhs.end > rhs.end
    }
    if let first = atoms.first {
        var cluster = first
        var clusterCount = 1
        for atom in atoms.dropFirst() {
            if atom.start <= cluster.end
                || gapPattern.fullMatch(in: text, from: cluster.end, to: atom.start) != nil {
                cluster = Span(start: cluster.start, end: max(cluster.end, atom.end))
                clusterCount += 1
            } else {
                if clusterCount > 1 { add(cluster, "adjacent_parts") }
                cluster = atom
                clusterCount = 1
            }
        }
        if clusterCount > 1 { add(cluster, "adjacent_parts") }
    }
    for hint in hints where hint.entityType == "location" {
        add(hint.span, hint.source)
    }

    let scored = scorePlaceProposals(
        proposals,
        normalized: normalized,
        exactNames: exactNames,
        customNames: customNames,
        timeSpans: timeSpans,
        hints: hints,
        config: config
    )

    for hit in placeVaguePattern.matches(in: text) {
        let window = scalarSubstring(text, max(0, hit.start - 4), min(count, hit.end + 4))
        if !custom.contains(where: { window.contains($0) }) {
            throw ParseFailure(.rejected, "vague_location", "地点指代不明确，请填写具体地点。")
        }
    }

    var valid = scored.filter { !$0.0.rejected && $0.0.score >= config.placeThreshold }
    valid = valid.filter { entry in
        !valid.contains { other in
            other.1.span != entry.1.span
                && other.1.span.contains(entry.1.span)
                && other.0.features.contains("complete")
                && (other.1.boundPrefix != nil || other.0.features.contains("event_boundary"))
        }
    }
    valid.sort { lhs, rhs in
        if lhs.0.score != rhs.0.score { return lhs.0.score > rhs.0.score }
        let leftLength = lhs.1.span.end - lhs.1.span.start
        let rightLength = rhs.1.span.end - rhs.1.span.start
        if leftLength != rightLength { return leftLength > rightLength }
        return lhs.1.span.start < rhs.1.span.start
    }
    if valid.isEmpty {
        return PlaceResult(chosen: nil, span: nil, prefix: nil, candidates: scored.map { $0.0 })
    }
    let best = valid[0].0
    let bestProposal = valid[0].1
    var labels = Set<String>()
    for entry in valid {
        guard let prefix = entry.1.boundPrefix else { continue }
        if placeExplicitPrefixes.contains(scalarSubstring(text, prefix.start, prefix.end)) {
            labels.insert(entry.0.normalizedValue)
        }
    }
    if labels.count > 1 || (valid.count > 1 && best.score - valid[1].0.score < config.placeMinGap) {
        throw ParseFailure(
            .ambiguous,
            "ambiguous_location",
            "识别到多个可能的地点，请明确日程地点。",
            candidates: scored.map { $0.0 }
        )
    }
    return PlaceResult(
        chosen: best,
        span: bestProposal.span,
        prefix: bestProposal.boundPrefix,
        candidates: scored.map { $0.0 }
    )
}
