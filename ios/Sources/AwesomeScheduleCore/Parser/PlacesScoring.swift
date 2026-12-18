import Foundation

// Evidence scoring for `Places.swift`, split out of the port of
// `app/service/schedule_nlp/places.py` to keep both files readable.
//
// Every offset in this file is a Unicode scalar offset, matching the Python
// `re` offsets that the reference parser reports.

private let placeTemporalClausePattern = Regex(
    #"(?:之前|之后|以后|期间|以前|完成.{0,25}后|结束.{0,25}前|测试.{0,25}后)"#
)
private let placeHelperPattern = Regex(#"^(?:我(?:们)?|需要|准备|将要|要|打算|请|想|和|跟|与)\s*$"#)

/// Index of the first non-whitespace scalar at or after `start`, matching `str.lstrip`.
private func firstNonWhitespace(_ text: String, from start: Int) -> Int {
    let scalars = text.unicodeScalars
    let total = scalars.count
    var index = start
    while index < total {
        let scalar = scalars[scalars.index(scalars.startIndex, offsetBy: index)]
        if !scalar.properties.isWhitespace { break }
        index += 1
    }
    return index
}

/// Turns every proposal into a scored candidate, matching the scoring loop in
/// `extract_place`. Rejection reasons are recorded on the candidate rather than
/// thrown; the caller decides which ones matter.
func scorePlaceProposals(
    _ proposals: [PlaceProposal],
    normalized: Normalized,
    exactNames: Set<String>,
    customNames: Set<String>,
    timeSpans: [Span],
    hints: [EntityHint],
    config: ParserConfig
) -> [(ParseCandidate, PlaceProposal)] {
    let text = normalized.text
    let count = scalarCount(text)
    var scored: [(ParseCandidate, PlaceProposal)] = []
    for proposal in proposals {
        let span = proposal.span
        let value = scalarSubstring(text, span.start, span.end)
        let spelled = value.lowercased()
        let exact = exactNames.contains(spelled)
        let partial = !exact && exactNames.contains(where: { spelled.contains($0) })
        let structural = placeSuffixPattern.firstMatch(in: value) != nil
            || placeAddressPartPattern.firstMatch(in: value) != nil
        let following = firstNonWhitespace(text, from: span.end)
        let boundary = placeActionPattern.firstMatch(in: text, from: following)
            .map { $0.start == following } ?? false
        let clause = following >= count
            || (placePunctuationPattern.firstMatch(in: text, from: following)
                .map { $0.start == following } ?? false)
        let prefixText = proposal.boundPrefix
            .map { scalarSubstring(text, $0.start, $0.end) } ?? ""
        let explicit = placeExplicitPrefixes.contains(prefixText)
        let complete = (structural && partial)
            || proposal.sources.contains("adjacent_parts")
            || (boundary && !prefixText.isEmpty)
        var features: [String] = []
        if exact { features.append("exact_dictionary") }
        if partial { features.append("partial_dictionary") }
        if !prefixText.isEmpty { features.append("introducer") }
        if structural { features.append("structure") }
        if boundary { features.append("event_boundary") }
        if clause { features.append("clause_boundary") }
        if complete { features.append("complete") }
        if !exact && !structural && !explicit { features.append("weak_structure") }
        if hints.contains(where: { $0.entityType == "location" && $0.span == span }) {
            features.append("external_hint")
        }
        var reason: String?
        if timeSpans.contains(where: { span.overlaps($0) }) {
            reason = "time_conflict"
        } else if placeVaguePattern.fullMatch(in: value) != nil && !customNames.contains(spelled) {
            reason = "vague_location"
        } else if placeTemporalClausePattern.firstMatch(in: value) != nil
            || placeHelperPattern.fullMatch(in: value) != nil {
            reason = "time_condition"
        } else if scalarCount(value) > 65 || placeActionPattern.firstMatch(in: value) != nil {
            reason = "contains_event"
        } else if prefixText.isEmpty && !boundary && !clause {
            reason = "incomplete_place"
        } else if !(exact || structural || explicit
            || (!prefixText.isEmpty && boundary && (2...16).contains(scalarCount(value)))) {
            reason = "unconfirmed_place"
        }
        if explicit && reason == nil, !features.contains("complete") {
            // An explicit label establishes the location even when its name is outside the vocabulary.
            features.append("complete")
        }
        let raw = normalized.originalSpan(span)
        let candidate = ParseCandidate(
            entityType: "location",
            rawText: normalized.originalValue(span),
            startOffset: raw.start,
            endOffset: raw.end,
            normalizedValue: normalized.correctedValue(span),
            sources: proposal.sources.sorted(),
            features: features,
            score: features.reduce(0) { $0 + (config.weights[$1] ?? 0) },
            evidence: features,
            rejected: reason != nil,
            rejectReason: reason
        )
        scored.append((candidate, proposal))
    }
    return scored
}
