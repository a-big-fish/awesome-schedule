import Foundation

public struct SSEEvent: Equatable, Sendable {
    public var event: String?
    public var id: String?
    public var data: String

    public init(event: String? = nil, id: String? = nil, data: String) {
        self.event = event
        self.id = id
        self.data = data
    }
}

/// Incremental parser for the server's `text/event-stream` revision feed.
public struct SSEParser: Sendable {
    private var buffer = ""

    public init() {}

    public mutating func feed(_ text: String) -> [SSEEvent] {
        buffer += text.replacingOccurrences(of: "\r\n", with: "\n")
        var events: [SSEEvent] = []
        while let range = buffer.range(of: "\n\n") {
            let block = String(buffer[buffer.startIndex..<range.lowerBound])
            buffer.removeSubrange(buffer.startIndex..<range.upperBound)
            if let event = parse(block) {
                events.append(event)
            }
        }
        return events
    }

    private func parse(_ block: String) -> SSEEvent? {
        var event: String?
        var id: String?
        var data: [String] = []
        for line in block.split(separator: "\n", omittingEmptySubsequences: false) {
            if line.isEmpty || line.hasPrefix(":") { continue }
            guard let colon = line.firstIndex(of: ":") else { continue }
            let field = String(line[line.startIndex..<colon])
            var value = String(line[line.index(after: colon)...])
            if value.hasPrefix(" ") { value.removeFirst() }
            switch field {
            case "event": event = value
            case "id": id = value
            case "data": data.append(value)
            default: break
            }
        }
        guard !data.isEmpty else { return nil }
        return SSEEvent(event: event, id: id, data: data.joined(separator: "\n"))
    }
}
