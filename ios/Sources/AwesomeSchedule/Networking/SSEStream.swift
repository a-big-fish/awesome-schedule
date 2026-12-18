import Foundation
import AwesomeScheduleCore

/// Reads a `text/event-stream` response into revision strings.
///
/// The server sends `event: calendar`, `id: <rev>` and `data: {"revision":"<rev>"}`,
/// plus `retry:` and `: heartbeat` lines that carry no revision. The stream
/// never sends calendar content, and `Last-Event-ID` is deliberately not read:
/// a reconnect compares revisions through `syncVersion()` instead.
struct SSEStream: Sendable {
    let baseURL: URL
    let session: URLSession
    let path: String

    /// Opens the feed and yields each revision until the server closes it.
    ///
    /// The server ends the connection after 300 seconds. A normal end finishes
    /// the stream; a transport or HTTP failure finishes it with the mapped
    /// `APIError`. Cancellation finishes it without an error.
    func revisions() -> AsyncThrowingStream<String, Error> {
        AsyncThrowingStream { continuation in
            let task = Task { [self] in
                do {
                    try await pump(into: continuation)
                    continuation.finish()
                } catch let error as APIError where error == .cancelled {
                    continuation.finish()
                } catch {
                    continuation.finish(throwing: error)
                }
            }
            continuation.onTermination = { _ in task.cancel() }
        }
    }

    private func pump(into continuation: AsyncThrowingStream<String, Error>.Continuation) async throws {
        do {
            try await read(into: continuation)
        } catch let error as URLError {
            throw APIError.from(error)
        } catch is CancellationError {
            throw APIError.cancelled
        }
    }

    private func read(into continuation: AsyncThrowingStream<String, Error>.Continuation) async throws {
        let request = try HTTPTransport.makeRequest(
            baseURL: baseURL,
            method: "GET",
            path: path,
            accept: HTTPHeader.eventStream
        )
        let (bytes, response) = try await session.bytes(for: request)
        guard let http = response as? HTTPURLResponse else { throw APIError.invalidResponse }
        guard (200..<300).contains(http.statusCode) else {
            var data = Data()
            for try await byte in bytes {
                data.append(byte)
            }
            throw HTTPTransport.businessError(status: http.statusCode, data: data, response: http)
        }
        var parser = SSEParser()
        for try await line in bytes.lines {
            for event in parser.feed(line + "\n") {
                if let revision = HTTPTransport.revision(from: event) {
                    continuation.yield(revision)
                }
            }
        }
    }
}
