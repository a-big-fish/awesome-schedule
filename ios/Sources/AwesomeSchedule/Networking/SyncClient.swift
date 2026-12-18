import Foundation
import AwesomeScheduleCore

public extension APIClient {
    /// Opens the calendar revision feed.
    ///
    /// The stream yields revision strings only; the caller compares each one
    /// with its cached revision and refetches the snapshot when they differ.
    /// The server closes the connection after 300 seconds, so the caller
    /// reconnects by calling `syncVersion()` and then reopening this stream.
    /// Cancelling the consuming task closes the connection.
    func syncEvents() -> AsyncThrowingStream<String, Error> {
        SSEStream(
            baseURL: environment.baseURL,
            session: urlSession,
            path: "/api/mobile/v1/sync/events"
        ).revisions()
    }
}
