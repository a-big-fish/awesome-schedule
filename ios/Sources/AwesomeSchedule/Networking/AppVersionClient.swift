import Foundation
import AwesomeScheduleCore

public extension APIClient {
    /// Reads the minimum supported version and the cloud capability switches.
    ///
    /// A 404 means the server has not shipped the endpoint yet; the caller
    /// treats it as "configuration unavailable" and keeps local paths working.
    /// The switches may only turn off cloud features, never enable a transfer
    /// the user has not authorized (PRD §6).
    func appVersion(
        platform: String = "ios",
        channel: String = "testflight"
    ) async throws -> AppVersionInfo {
        let request = try HTTPTransport.makeRequest(
            baseURL: environment.baseURL,
            method: "GET",
            path: "/api/mobile/v1/app/version",
            query: [
                URLQueryItem(name: "platform", value: platform),
                URLQueryItem(name: "channel", value: channel),
            ]
        )
        let (data, response) = try await HTTPTransport.perform(request, using: urlSession)
        try HTTPTransport.requireSuccess(data: data, response: response)
        return try HTTPTransport.decode(AppVersionInfo.self, from: data)
    }
}
